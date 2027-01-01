"""Manifest oracle: is this exact DSL v0.6 card supported? (C3)

A port of the engine's reference implementation,
``schema/oracle/ManifestOracle.cs.txt`` (engine 0.3.1, sha256 in the
VENDORED-engine hash list). The verdict is a pure function of the vendored
manifest: every vocabulary, slot, position, constraint and limit is read from
``capabilities-<engine>.json`` (top-level keys plus ``v06``). The constraint
grammar (implies / forbids over {path, op, value}) is evaluated as data; this
module names no constraint.

The port mirrors the reference method by method (same names in snake_case,
same traversal order), so ``causes`` lists the failures in the same order the
reference collects them. ``cause`` is the lowest-ranked failure in the order of
the manifest's ``rejectionCauses``.

Engine 0.3.2/0.3.3 rules (schema/COMPILER_README.md, "Engine 0.3.2 / DSL 0.7"
and "Engine 0.3.3 / DSL 0.8") were first ported from the README prose; the
0.3.3 C# (schema/oracle/ManifestOracle.cs.txt) is now vendored and is the
reference. Each is read from a manifest key and is a no-op when the key is absent:
- ``since`` on a ``v06.effects`` node (Vocabulary) or slot (Structure): the
  entry exists only in files stamped that version or later.
- ``implementedEffectsMax`` (1..max effects load) and ``maxTargetedEffects``
  (at most that many effects whose target word starts with ``target``, counted
  among effects that pass their own checks; each one over is Unimplemented).
- ``v06.cardFields``: any other card-level key is Structure.
- ``activatedTargets.addMana``: a mana ability with any cost list (0.3.2). The
  0.3.3 C# reads only activatedTargets for every activated node; the top-level
  ``activatedShapes`` is no longer read by the oracle.
- ``layout`` is matched exactly (``"NORMAL"`` is Vocabulary); before 0.3.3 the
  reference compared it case-insensitively.

Known, deliberate divergences from the C# text (listed so a cross-check
mismatch can be traced). One is reachable with ordinary JSON, on purpose: a card's own
``manaCost`` must match ``v06.manaPattern`` (the loader checks it; the C# does not, O-14).
The rest are not reachable through the manifest's tables with ordinary JSON:
- Strings and numbers are compared by decoded value, as the engine does since
  0.3.3 (``"\\u0070layer"`` is ``"player"``; ``1``, ``1.0`` and ``1E0`` are one
  number). Python parses a non-integer literal to a float first, so a literal
  with more digits than a double holds can compare differently than .NET's
  28-29 digit decimal.
- A JSON object with a duplicated key keeps its last value here (Python's
  ``json``); ``System.Text.Json`` exposes both.
- Keywords are lower-cased with ``str.lower`` (reference: ``ToLowerInvariant``);
  the two differ only on a few non-ASCII letters, none of which lower to a
  listed keyword.
- A manifest the reference would crash on (an enum spec without ``values``, an
  unknown constraint op) raises here too, as ``OracleManifestError``.
"""

from __future__ import annotations

import copy
import json

from .version import dsl_at_least, dsl_tuple
from .oracle_abilities import AbilityRules
from .oracle_amounts import AmountRules
from .oracle_card import CardRules
from .oracle_costs import CostRules
from .oracle_composed import ComposedRules
from .oracle_described import DescribedRules
from .oracle_effect_lists import EffectListRules
from .oracle_effects import EffectRules
from .oracle_grouped import GroupedRules
from .oracle_json import OracleScopeError, Result, _MISSING, _canon, _get, _holds, _prop, _str, type_set_refusal
from .oracle_node_fields import FieldRules
from .oracle_replacements import ReplacementRules
from .oracle_statics import StaticRules
from .oracle_targets import TargetRules
from .oracle_triggers import TriggerRules
from .oracle_zone_returns import ZoneReturnRules

# Read elsewhere under this module's name.
from .oracle_json import OracleManifestError, _kind, _walk  # noqa: F401

# The DSL minor whose ``v06`` manifest table this oracle reads. Not an engine
# version (C3): the engine version only ever comes from the manifest.
ORACLE_DSL = "0.6"


class ManifestOracle(
        CardRules, AbilityRules, TriggerRules, ReplacementRules, StaticRules,
        AmountRules, CostRules, FieldRules, TargetRules, EffectListRules,
        EffectRules, ComposedRules, GroupedRules, DescribedRules, ZoneReturnRules):
    """``ManifestOracle(manifest).check(card)`` -> Result. Reads only ``manifest``."""

    def __init__(self, manifest: dict):
        self.M = copy.deepcopy(manifest)
        self.V = _get(self.M, "v06")
        self.ranks = [str(x) for x in _get(self.M, "rejectionCauses")]
        self.word_of: dict[str, dict[str, str]] = {}
        self._build_words()
        self.bad: list[str] = []
        self.last_word: str | None = None
        self.as_mode = False     # this card is one mode of another (`v06.modes`): its spell is judged as an effect list
        self.dsl = ORACLE_DSL

    # ------------------------------------------------------------ entry points
    def check(self, card, dsl: str = ORACLE_DSL) -> Result:
        """Verdict for one v0.6+ card object (already parsed), as if in a file
        stamped ``dsl`` (only ``since`` entries depend on it)."""
        dsl_tuple(str(dsl))  # a malformed stamp raises, never defaults
        self.bad = []
        self.details: list[str] = []
        self.last_word = None
        self.dsl = str(dsl)
        # 0.3.38 (C# Check): a dfc card is judged face by face
        if not self._cast_ways(card) and not self._modes(card) and not self._dfc(card):
            self._card(card)
        self._x_amounts(card)          # D96
        if not self.bad:
            return Result(True, None, ())
        rank = {c: i for i, c in reversed(list(enumerate(self.ranks)))}
        top = min(self.bad, key=lambda c: rank.get(c, -1))  # IndexOf: -1 sorts first
        return Result(False, top, tuple(self.bad), tuple(self.details))

    def check_json(self, text: str, dsl: str = ORACLE_DSL) -> Result:
        return self.check(loads_strict(text), dsl)

    def check_file(self, doc: dict) -> list[Result]:
        """Manifest verdicts for a whole DSL file, assuming it is schema-valid
        (use ``schema_first_verdicts`` for the loader's full order). A file stamped 0.6 or later (and listed
        in dslAccepted) is in scope: the engine reads 0.6 to 0.9 files with
        the same checker. An earlier file is lowered by the engine, and the
        lowering is not part of the manifest, so no verdict is given for it."""
        stamp = doc.get("schemaVersion") if isinstance(doc, dict) else None
        try:
            in_scope = dsl_at_least(str(stamp), ORACLE_DSL)
        except ValueError:
            in_scope = False
        if not in_scope:
            raise OracleScopeError(f"schemaVersion {stamp!r} is not a {ORACLE_DSL}+ file")
        accepted = {".".join(map(str, dsl_tuple(a))) for a in _get(self.M, "dslAccepted")}
        if ".".join(map(str, dsl_tuple(str(stamp)))) not in accepted:
            raise OracleScopeError(f"manifest dslAccepted does not list {stamp!r}")
        cards = doc.get("cards")
        if not isinstance(cards, list):
            raise OracleScopeError("file has no cards array")
        return [self.check(c, str(stamp)) for c in cards]

    # ------------------------------------------------------------ setup
    def _build_words(self) -> None:
        shorthands = _get(_get(self.V, "selector"), "shorthands")
        for pos, words in shorthands.items():
            self.word_of[pos] = {_canon(json.loads(sel)): word for word, sel in words.items()}
        # Engine 0.3.5 key `selector.v06OnlyShorthands` (position -> words): shorthand words the
        # v0.1-v0.5 rewrite does not apply. Optional (absent before 0.3.5). The reference C# does not
        # read it, so it changes no verdict here (this oracle judges 0.6+ files only); it is read for
        # `shorthand_applies`.
        listed = _prop(_get(self.V, "selector"), "v06OnlyShorthands")
        self.v06_only: dict[str, frozenset] = (
            {} if listed is _MISSING else {pos: frozenset(words) for pos, words in listed.items()})

    def shorthand_applies(self, pos: str, word: str, dsl: str) -> bool:
        """Whether the shorthand `word` is available in a file stamped `dsl`: a v0.6-only word is not
        applied by the rewrite of a v0.1-v0.5 file."""
        return word not in self.v06_only.get(pos, ()) or dsl_at_least(dsl, ORACLE_DSL)

    def _bad(self, cause: str) -> None:
        self.bad.append(cause)

    @property
    def _subtypes(self):
        return _get(self.V, "subtypes")

    def _norm_sub(self, s: str) -> str:
        m = _prop(self.V, "subtypeNormalize")
        if m is not _MISSING:
            for a, b in m.items():
                s = s.replace(a, b)
        return s

    def _type_set(self, types: list) -> None:
        why = type_set_refusal(types, self.V)
        if why is not None:
            self._bad("Unimplemented")
            self.details.append(why)

    # ------------------------------------------------------------ replacements (O-11)
    # The manifest marks replacement bodies `passthrough` (no v06 field list), but it declares them in
    # top-level tables. Only what those tables list is checked (C3): per-node params other than the entry
    # nodes', and `while` on non-entry replacements, have no table and are not judged.
    def _reject(self, cause: str, why: str) -> None:
        self._bad(cause)
        self.details.append(why)

    # ------------------------------------------------------------ constraint grammar (data)
    def _constraints(self, scope, obj) -> None:
        for c in _get(self.V, "constraints"):
            if _str(c, "scope") != scope:
                continue
            every = all(_holds(m, obj) for m in _get(c, "if"))
            if _str(c, "kind") == "forbids":
                violated = every
            else:
                violated = every and not all(_holds(m, obj) for m in _get(c, "then"))
            # 0.3.42 (v0.28): `except` lifts the constraint from `exceptSince` on when all its matchers hold.
            es = _str(c, "exceptSince")
            if violated and es is not None and int(es.split(".")[1]) <= self._minor \
                    and all(_holds(m, obj) for m in _get(c, "except")):
                violated = False
            if violated:
                self._bad("Constraint")


STRUCTURE = Result(False, "Structure", ("Structure",))


def schema_first_verdicts(oracle: ManifestOracle, doc: dict, schema: dict) -> tuple[bool, list[Result]]:
    """The loader's order (engine 0.3.3, ruling 9be8fc7 F3): validate the file
    against the schema of its own version first; a schema-invalid file gets
    ``Structure`` for every card, because the oracle assumes schema-valid input
    and its verdict on anything else means nothing. Returns (schemaValid, verdicts).

    ``schema`` must be the stamp's own version (C6): a 0.6 file judged against
    the v0.9 schema would fail on ``schemaVersion`` alone, so a mismatch raises.
    """
    from .validate import validate_against_schema
    from .version import schema_version_for

    stamp = doc.get("schemaVersion") if isinstance(doc, dict) else None
    sv = schema_version_for(schema)
    try:
        same = dsl_tuple(str(stamp)) == dsl_tuple(sv)
    except ValueError:
        same = False
    if not same:
        raise OracleScopeError(f"schemaVersion {stamp!r} judged against the v{sv} schema")
    if validate_against_schema(doc, schema):
        cards = doc.get("cards")
        return False, [STRUCTURE] * (len(cards) if isinstance(cards, list) else 1)
    return True, oracle.check_file(doc)


def _reject_constant(name):
    raise ValueError(f"not JSON: {name}")


def loads_strict(text: str):
    """json.loads without NaN/Infinity (System.Text.Json rejects them)."""
    return json.loads(text, parse_constant=_reject_constant)
