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
import decimal
import json
import re
from dataclasses import dataclass, field

from .version import dsl_at_least, dsl_tuple

# The DSL minor whose ``v06`` manifest table this oracle reads. Not an engine
# version (C3): the engine version only ever comes from the manifest.
ORACLE_DSL = "0.6"


class OracleManifestError(Exception):
    """The manifest lacks something the reference algorithm dereferences."""


class OracleScopeError(Exception):
    """The input is not a v0.6+ file, so the oracle gives no verdict."""


@dataclass(frozen=True)
class Result:
    supported: bool
    cause: str | None
    causes: tuple[str, ...] = field(default_factory=tuple)
    # Named reasons, today only from the replacement check. Not part of as_dict: the C# comparison is on causes.
    details: tuple[str, ...] = field(default_factory=tuple)

    def as_dict(self) -> dict:
        return {"supported": self.supported, "cause": self.cause, "causes": list(self.causes)}


# ---------------------------------------------------------------- JSON kinds
# System.Text.Json's JsonValueKind, for parsed Python values.

def _kind(x) -> str:
    if x is _MISSING:
        return "Undefined"  # default(JsonElement): an absent property
    if x is None:
        return "Null"
    if x is True:
        return "True"
    if x is False:
        return "False"
    if isinstance(x, str):
        return "String"
    if isinstance(x, (int, float)):
        return "Number"
    if isinstance(x, list):
        return "Array"
    if isinstance(x, dict):
        return "Object"
    raise TypeError(f"not a JSON value: {type(x).__name__}")


def _is_int32(x) -> bool:
    """JsonElement.TryGetInt32: an integer literal that fits in int32."""
    return _kind(x) == "Number" and isinstance(x, int) and -2**31 <= x < 2**31


def _ordinal(s: str) -> bytes:
    """StringComparer.Ordinal sorts by UTF-16 code unit."""
    return s.encode("utf-16-be", "surrogatepass")


def _raw(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def _permanent_card_in_graveyard(v) -> bool:
    """Manifest $permanentCardInGraveyard: a targeted card in a graveyard, artifact or creature (`types` with one of
    the two, or `anyTypes` with both), optionally yours or an opponent's."""
    if _str(v, "of") != "card" or _str(v, "zone") != "graveyard" or _str(v, "mode") != "target":
        return False
    if any(f not in ("of", "zone", "mode", "types", "anyTypes") and not (f == "controller" and v[f] in ("you", "opponent"))
           for f in v):
        return False
    one, both = _prop(v, "types"), _prop(v, "anyTypes")
    if (one is _MISSING) == (both is _MISSING):
        return False
    names = one if one is not _MISSING else both
    return (_kind(names) == "Array" and all(n in ("Artifact", "Creature") for n in names)
            and len(set(names)) == len(names) == (1 if one is not _MISSING else 2))


def _retarget_rows(v) -> bool:
    """Manifest $retargetRows: in order, without overlap, not bound by the die (a number is added to it)."""
    on = '"target":{"mode":"target","of":"spellOrAbility","withTargets":true}}'
    change = '{"node":"chooseNewTargets",' + on
    copy = '{"newTargets":"choose","node":"copySpell",' + on
    if _kind(v) != "Array" or not v:
        return False
    low = 1
    for i, r in enumerate(v):
        if _kind(r) != "Object" or any(f not in ("min", "max", "effects") for f in r):
            return False
        mn, mx, ef = _prop(r, "min"), _prop(r, "max"), _prop(r, "effects")
        if mn is _MISSING or not (_is_int32(mn) and mn >= low):
            return False
        if mx is not _MISSING:
            if not (_is_int32(mx) and mn <= mx < 2**31 - 1):
                return False
            low = mx + 1
        elif i != len(v) - 1:
            return False
        if ef is _MISSING or _canon(ef) not in (f"[{change}]", f"[{change},{copy}]"):
            return False
    return True


def _canon(e) -> str:
    k = _kind(e)
    if k == "Object":
        return "{" + ",".join(json.dumps(n) + ":" + _canon(e[n])
                              for n in sorted(e, key=_ordinal)) + "}"
    if k == "Array":
        items = [_canon(x) for x in e]
        if all(_kind(x) in ("String", "Number") for x in e):
            items.sort(key=_ordinal)
        return "[" + ",".join(items) + "]"
    return _scalar(e)


_DECIMAL_MAX = decimal.Decimal("79228162514264337593543950335")  # System.Decimal.MaxValue


def _scalar(e) -> str:
    """C# Scalar (0.3.3, F5): a scalar by its decoded value. A number is its
    decimal value (TryGetDecimal + "G29"), so 1, 1.0 and 1E0 are one value;
    past decimal range, its double. The text form differs from .NET's, but only
    equality and a consistent sort order are ever used, and both hold."""
    if _kind(e) != "Number":
        return _raw(e)
    try:
        d = decimal.Decimal(e) if isinstance(e, int) else decimal.Decimal(repr(e))
    except (decimal.InvalidOperation, ValueError):
        return repr(float(e))
    if abs(d) > _DECIMAL_MAX:
        try:
            return repr(float(e))
        except OverflowError:
            return "inf" if e > 0 else "-inf"
    return "0" if d == 0 else format(d.normalize(), "f")


def _same(a, b) -> bool:
    """C# Same (0.3.3): same JSON kind and same canonical form (object keys and
    scalar arrays sorted, scalars decoded)."""
    ka, kb = _kind(a), _kind(b)
    return ka == kb and (ka in ("True", "False") or _canon(a) == _canon(b))


def _is_white(s: str) -> bool:
    """string.IsNullOrWhiteSpace (Char.IsWhiteSpace; Python's isspace also
    counts U+001C..U+001F, which .NET does not)."""
    return all(ch.isspace() and ch not in "\x1c\x1d\x1e\x1f" for ch in s)


# ---------------------------------------------------------------- small readers

_MISSING = object()


def _has(arr, s) -> bool:
    return isinstance(arr, list) and any(isinstance(x, str) and x == s for x in arr)


def _prop(o, n):
    if isinstance(o, dict) and n in o:
        return o[n]
    return _MISSING


def _str(o, n):
    v = _prop(o, n)
    return v if isinstance(v, str) else None


def _flag(o, n) -> bool:
    return _prop(o, n) is True


def _get(o, n):
    """JsonElement.GetProperty: the reference throws when it is absent."""
    if not isinstance(o, dict) or n not in o:
        raise OracleManifestError(f"manifest has no {n!r}")
    return o[n]


def _json_same(x, y) -> bool:
    """C# JsonSame: objects by key set and value, anything else by its JSON text (so `true` is not `1`)."""
    if isinstance(x, dict) and isinstance(y, dict):
        return len(x) == len(y) and all(k in x and _json_same(x[k], v) for k, v in y.items())
    return json.dumps(x) == json.dumps(y)


def _also_slot(e, name, tt) -> bool:
    """0.3.35 (C# AlsoSlot): slot ``name`` of effect ``e`` is ``triggerTarget.implementsAlso[node].slot`` and every slot
    named in its ``with`` holds that value."""
    node = _prop(e, "node")
    if not isinstance(e, dict) or not isinstance(node, str):
        return False
    a = _prop(_prop(tt, "implementsAlso"), node)
    if a is _MISSING or _str(a, "slot") != name:
        return False
    return all(_prop(e, k) is not _MISSING and _json_same(_prop(e, k), v) for k, v in _get(a, "with").items())


def type_set_refusal(types, v06) -> str | None:
    """Why this set of card types (each already in `cardTypes`) does not load, or None when it does (CR 300.2).

    Read only from the manifest (C3). Engine 0.3.33 (`v06.cardTypeSets`): a set loads when every type in it
    is `combinable`, or when it is exactly one type; the list is a set (a type written twice counts once).
    An `alone` type with any other type, or a type outside `combinable`, is refused with that type named.
    Never looser than the engine's own oracle (which checks only the `alone` rule). A manifest without the
    key (before 0.3.33) keeps the single-type rule."""
    distinct = list(dict.fromkeys(types))
    if len(distinct) == 1:
        return None
    sets = _prop(v06, "cardTypeSets")
    if sets is _MISSING:
        return f"types {distinct}: this manifest loads one card type only"
    combinable, alone = _get(sets, "combinable"), _get(sets, "alone")
    for t in distinct:
        if _has(alone, t):
            return f"type {t!r} loads only alone (v06.cardTypeSets.alone), not with {distinct}"
    for t in distinct:
        if not _has(combinable, t):
            return f"type {t!r} is not in v06.cardTypeSets.combinable"
    return None

def _fields_text(e) -> str:
    """E9a (C# E9aO): a condition as text: its fields in name order, "k=v" joined by ","."""
    if _kind(e) != "Object":
        return "?"
    return ",".join(f"{n}={e[n] if isinstance(e[n], str) else _raw(e[n])}" for n in sorted(e, key=_ordinal))


def _unchosen(card) -> bool:
    """E9a (C# Unchosen): some {"chosen": kind} has no earlier `choose` in its list and no entry choice on its card."""
    abs_ = _prop(card, "abilities")
    entry = [_str(a["instead"], "choose") for a in abs_
             if _str(a, "kind") == "replacement" and _str(_prop(a, "instead"), "node") == "choose"] \
        if _kind(abs_) == "Array" else []

    def loose(x, known) -> bool:
        if _kind(x) == "Array":
            return any([loose(e, known + [_str(y, "choice") for y in x[:n] if _str(y, "node") == "choose"])
                        for n, e in enumerate(x)])
        if _kind(x) != "Object":
            return False
        k = _str(x, "chosen")
        if k is not None:
            return k not in known
        return any(_unchosen(x) if n == "abilities" else loose(v, known) for n, v in x.items())

    return any(loose(v, entry) for v in card.values())


class ManifestOracle:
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

    # ------------------------------------------------------------ card
    def _attach_only_to(self, c) -> None:
        """D103 (manifest `v06.attachOnlyTo`): a selector of these word lists, on a card with the subtype."""
        aos = self._on("attachOnlyTo")
        if aos is None:
            return
        ao = _prop(c, _str(aos, "field"))
        if ao is _MISSING:
            return
        if _kind(ao) != "Object":
            self._bad("Structure")
            return
        sub = _prop(c, "subtypes")
        if not (_kind(sub) == "Array" and all(isinstance(x, str) for x in sub) and _has(sub, _str(aos, "cardSubtype"))):
            self._bad("Constraint")
            return

        def known(name, t) -> bool:
            if name == "types":
                return _has(_get(self.M, "cardTypes"), t)
            if name == "supertypes":
                return _has(_get(self.M, "supertypes"), t)
            return _has(self._subtypes, t)

        if _str(ao, "of") != _str(aos, "of") or len(ao) < 2 or not all(
                k == "of" or (_has(_get(aos, "lists"), k) and _kind(v) == "Array"
                              and all(isinstance(t, str) and known(k, t) for t in v)) for k, v in ao.items()):
            self._bad("Unimplemented")

    def _saga_card(self, c):
        """D118 (manifest v06.sagas): a Saga is judged as the card in which each chapter is `judgedAs` with its
        effects, and without the Saga subtype. None: refused here."""
        m = self._on("sagas")
        if m is None or _kind(c) != "Object":
            return c

        def chapter(a) -> bool:
            return _kind(a) == "Object" and _str(a, "kind") == _str(m, "kind")

        def is_saga(x) -> bool:
            return isinstance(x, str) and self._norm_sub(x) == _str(m, "subtype")

        st, ab = _prop(c, "subtypes"), _prop(c, "abilities")
        saga = st is not _MISSING and _kind(st) == "Array" and any(is_saga(x) for x in st)
        abs_ = ab if ab is not _MISSING and _kind(ab) == "Array" else []
        if not saga and not any(chapter(a) for a in abs_):
            return c

        def no(cause):
            self._bad(cause)
            return None

        if not saga:
            return no("Constraint")
        if not any(chapter(a) for a in abs_):
            return no("Unimplemented")
        flat, expected = [], _get(m, "firstChapter")
        for a in abs_:
            if not chapter(a):
                flat.append(a)
                continue
            if any(not _has(_get(m, "fields"), f) for f in a):
                return no("Structure")
            ns, ef = _prop(a, _str(m, "numbers")), _prop(a, "effects")
            if ns is _MISSING or _kind(ns) != "Array" or len(ns) == 0:
                return no("Structure")
            if ef is _MISSING or _kind(ef) != "Array":
                return no("Structure")
            for n in ns:
                if not _is_int32(n) or n != expected:
                    return no("Parameter")
                expected += 1
            judged = copy.deepcopy(_get(m, "judgedAs"))
            judged["effects"] = copy.deepcopy(ef)
            flat.append(judged)
        return {**c, "abilities": flat, "subtypes": [x for x in st if not is_saga(x)]}

    def _class_card(self, c):
        """D109 (manifest v06.classLevels): a Class is judged as the card with the abilities of every level, each level
        bar replaced by `judgedAs` with its cost, and without the Class subtype. None: refused here."""
        m = self._on("classLevels")
        if m is None or _kind(c) != "Object":
            return c

        def bar(a) -> bool:
            return _kind(a) == "Object" and _str(a, "kind") == _str(m, "kind")

        def is_class(x) -> bool:
            return isinstance(x, str) and self._norm_sub(x) == _str(m, "subtype")

        st, ab = _prop(c, "subtypes"), _prop(c, "abilities")
        cls = st is not _MISSING and _kind(st) == "Array" and any(is_class(x) for x in st)
        abs_ = ab if ab is not _MISSING and _kind(ab) == "Array" else []
        if not cls and not any(bar(a) for a in abs_):
            return c
        if not cls:
            self._bad("Constraint")
            return None
        if not any(bar(a) for a in abs_):
            self._bad("Unimplemented")
            return None

        def no(cause):
            self._bad(cause)
            return None

        flat, level, under = [], _get(m, "firstLevel"), False
        for a in abs_:
            if not bar(a):
                if under:
                    return no("Structure")
                flat.append(a)
                continue
            under = True
            if any(not _has(_get(m, "fields"), f) for f in a):
                return no("Structure")
            lv = _prop(a, "level")
            if lv is _MISSING or not _is_int32(lv) or lv != level:
                return no("Parameter")
            level += 1
            cost, lst = _str(a, "cost"), _prop(a, "abilities")
            if cost is None or lst is _MISSING or _kind(lst) != "Array" or len(lst) == 0:
                return no("Structure")
            judged = copy.deepcopy(_get(m, "judgedAs"))
            for co in judged["costs"]:
                if co.get("amount") == "$cost":
                    co["amount"] = cost
            flat.append(judged)
            for u in lst:
                uk = _str(u, "kind") if _kind(u) == "Object" else None
                if uk is None or not _has(_get(m, "kinds"), uk) \
                        or any(_prop(u, f) is not _MISSING for f in _get(m, "notUnder")) \
                        or (uk == "static" and _str(u, "duration") != _str(m, "staticDuration")):
                    return no("Unimplemented")
                flat.append(u)
        out = dict(c)
        out["abilities"] = flat
        out["subtypes"] = [x for x in st if not is_class(x)]
        return out

    def _card_needs(self, c) -> None:
        """D110 (manifest v06.cardNeeds): this ability only on a card with that one."""
        cn, abs_ = self._on("cardNeeds"), _prop(c, "abilities")
        if cn is None or abs_ is _MISSING or _kind(abs_) != "Array":
            return

        def has(what, name) -> bool:
            for a in abs_:
                if _kind(a) != "Object":
                    continue
                if what == "static":
                    if _str(a, "static") == name:
                        return True
                    continue
                ef = _prop(a, "effects")
                if ef is _MISSING:
                    continue
                sh = [x for x in _get(_get(self.V, "abilityShapes"), "shapes") if _str(x, "name") == name]
                if _str(a, "kind") == _str(sh[0], "kind") and self._fits(_get(sh[0], "effects"), ef, ef):
                    return True
            return False

        for n in _get(cn, "needs"):
            what = "static" if _str(n, "static") is not None else "shape"
            if has(what, _str(n, what)) and not has(what, _str(n, "withStatic" if what == "static" else "withShape")):
                self._bad("Unimplemented")

    def _planeswalker_ok(self, c, pw, types) -> bool:
        """D107: the type and its number go together; a loyalty cost is the one cost of an activated ability such a card
        has itself, without the fields named."""
        field, cost = _str(pw, "field"), _str(pw, "cost")
        one, n = types is not None and _str(pw, "type") in types, _prop(c, field)
        has = n is not _MISSING
        if one != has or (has and not (_is_int32(n) and n >= _get(pw, "loyaltyMin"))):
            return False

        def costs(a) -> bool:
            cs = _prop(a, "costs") if _kind(a) == "Object" else _MISSING
            return cs is not _MISSING and _kind(cs) == "Array" and any(
                _kind(k) == "Object" and _str(k, "cost") == cost for k in cs)

        abs_ = _prop(c, "abilities")
        if abs_ is _MISSING or _kind(abs_) != "Array":
            return True
        return all(not (_prop(a, "ability") is not _MISSING and costs(_prop(a, "ability")))
                   and (not costs(a) or (one and _str(a, "kind") == "activated" and len(a["costs"]) == 1
                                         and not any(_prop(a, f) is not _MISSING for f in _get(pw, "costNotWith"))))
                   for a in abs_ if _kind(a) == "Object")

    def _card(self, c) -> None:
        M = self.M
        c = self._class_card(c)
        if c is None:
            return
        c = self._saga_card(c)
        if c is None:
            return
        if _kind(c) == "Object":
            self._card_needs(c)
        if _kind(c) != "Object":
            self._bad("Structure")
            return
        card_types = _get(M, "cardTypes")
        types = self._strings(c, "types", True)
        if types is not None:
            if len(types) == 0:
                self._bad("Structure")
            pws = self._on("planeswalkers")     # D107: one more card type from its version on

            def known(t) -> bool:
                return _has(card_types, t) or (pws is not None and _str(pws, "type") == t)

            for t in types:
                if not known(t):
                    self._bad("Vocabulary")
                    self.details.append(f"type {t!r} is not in the manifest's cardTypes")
            if types and all(known(t) for t in types):
                self._type_set(types)
        # 0.3.6: a plain Enchantment is loadable; these subtypes (Aura, Saga, ...) are not. The key is
        # absent from older manifests, which list no Enchantment type either. The reference C# reads it
        # from the manifest root (`M.GetProperty`), but the 0.3.6 manifest carries it under `v06`; read
        # `v06` first and the root second (finding in reports/ for 0.3.6).
        unimpl = _prop(self.V, "unimplementedSubtypes")
        if unimpl is _MISSING:
            unimpl = _prop(M, "unimplementedSubtypes")
        if types is not None and "Enchantment" in types and unimpl is not _MISSING:
            for s in self._strings(c, "subtypes", False) or []:
                since = _prop(self.V, "subtypesImplementedSince")
                if _has(unimpl, self._norm_sub(s)) and not (since is not _MISSING
                                                            and _prop(since, self._norm_sub(s)) is not _MISSING
                                                            and self._since(_prop(since, self._norm_sub(s)))):
                    self._bad("Unimplemented")
        for s in self._strings(c, "supertypes", False) or []:
            if not _has(_get(M, "supertypes"), s):
                self._bad("Vocabulary")
        for s in self._strings(c, "subtypes", False) or []:
            if not _has(self._subtypes, self._norm_sub(s)):
                self._bad("Vocabulary")
        for k in self._strings(c, "keywords", False) or []:
            kn = k.lower().replace("-", "_")
            # 0.3.37 (H3; manifest keywordsSince): a keyword legal from a later MINOR is Vocabulary before it (from 0.6).
            ksv = _prop(_prop(M, "keywordsSince"), kn)
            if not _has(_get(M, "keywords"), kn) or (
                    self._minor >= 6 and ksv is not _MISSING and int(str(ksv).split(".")[1]) > self._minor):
                self._bad("Vocabulary")
        lay = _prop(c, "layout")
        if lay is not _MISSING:
            if not isinstance(lay, str):
                self._bad("Structure")
            elif not _has(_get(M, "layouts"), lay):
                self._bad("Unimplemented" if _has(_get(M, "layoutsDefinedNotImplemented"), lay) else "Vocabulary")
            else:
                # 0.3.13: the adventure layout is implemented from the adventure spec's `since`.
                adv = _prop(self.V, "adventure")
                pre = _prop(self.V, "prepare")
                if adv is not _MISSING and _str(adv, "layout") == lay and not self._in_version(adv):
                    self._bad("Unimplemented")
                elif pre is not _MISSING and _str(pre, "layout") == lay and not self._in_version(pre):
                    self._bad("Vocabulary")          # D119: unknown to the older schemas
                else:
                    # 0.3.38: the dfc layout is implemented from the dfc spec's `since`.
                    dfc = _prop(self.V, "dfc")
                    if dfc is not _MISSING and _str(dfc, "layout") == lay and not self._in_version(dfc):
                        self._bad("Unimplemented")
        # C# line 102: unknown card keys after layout. The C# requires cardFields;
        # here a manifest without it (before 0.3.3) skips the check.
        fields = _prop(self.V, "cardFields")
        if fields is not _MISSING:
            # 0.3.13: `cardFieldsSince` makes a field unknown in a file from before its MINOR.
            since = _prop(self.V, "cardFieldsSince")
            for k in c:
                newer = since is not _MISSING and k in since and not dsl_at_least(self.dsl, str(since[k]))
                if not _has(fields, k) or newer:
                    self._bad("Structure")
        self._attach_only_to(c)
        for k in _get(M, "unsupportedCardKeys"):
            if _prop(c, k) is not _MISSING:
                self._bad("Unimplemented")
        self._mana_cost_symbols(c)
        self._printed_colors(c)
        alts, alt = _prop(self.V, "alternativeCost"), _prop(c, "alternativeCost")   # E9a
        if alts is not _MISSING and self._in_version(alts) and alt is not _MISSING:
            if _kind(alt) != "Object":
                self._bad("Structure")
            elif len(alt) != 2 or _str(alt, "mana") != _str(alts, "mana") or _prop(alt, "if") is _MISSING \
                    or _fields_text(alt["if"]) != _fields_text(_get(alts, "if")):
                self._bad("Unimplemented")
        snk, sneak = _prop(self.V, "sneak"), _prop(c, "sneak")   # D114 (manifest v06.sneak)
        if snk is not _MISSING and self._in_version(snk) and sneak is not _MISSING:
            if _kind(sneak) != "String":
                self._bad("Structure")
            elif not re.search(_get(snk, "manaPattern"), sneak) \
                    or any(_prop(c, f) is not _MISSING for f in _get(snk, "notBeside")) \
                    or not (_kind(types) == "Array" and _has(types, _str(snk, "type"))):
                self._bad("Unimplemented")
        # 0.3.21: the card's self cost modifier (manifest `v06.selfCostModifier`), from its `since`.
        scs = _prop(self.V, "selfCostModifier")
        scm = _prop(c, "costModifier")
        if scs is not _MISSING and self._in_version(scs) and scm is not _MISSING:
            if _kind(scm) != "Object":
                self._bad("Structure")
            else:
                self._fields(scm, _get(scs, "fields"), "costModifier", None, scm, None)
                self._cost_modifier_rules(scm, True)
        self._constraints("card", c)
        pw = self._on("planeswalkers")     # D107
        if pw is not None and not self._planeswalker_ok(c, pw, types):
            self._bad("Unimplemented")
        wards = 0
        abs_ = _prop(c, "abilities")
        if abs_ is not _MISSING:
            if _kind(abs_) != "Array":
                self._bad("Structure")
            else:
                for a in abs_:
                    if _str(a, "kind") == "ward":
                        wards += 1
                    self._ability(a, 0)
        if wards > _get(_get(M, "ward"), "maxPerCard"):
            self._bad("Unimplemented")
        cw = _prop(_prop(M, "entryReplacements"), "chooseWord")     # D99
        if cw is not _MISSING and self._since(_get(cw, "since")) and not self._chosen_words(c, cw):
            self._bad("Unimplemented")
        self._not_also_on_entry(c)
        sp = _prop(c, "spell")
        if sp is not _MISSING:
            if _kind(sp) != "Object":
                self._bad("Structure")
            else:
                self._body(sp, "spell")
        self._mana_cost(c)
        self._adventure(c, types or [])
        self._prepare(c, types or [])
        self._enchant(c)
        chosen = _prop(_prop(_prop(self.V, "selector"), "chosen"), "needsChoice")   # E9a (607.2d)
        if not self.bad and chosen is True and _unchosen(c):
            self._bad("Constraint")

    def _printed_colors(self, c) -> None:
        """0.3.22 (C# Card, manifest `v06.printedColors.colorsSince`): the colour indicator `colors` is an array
        of strings (Structure), non-empty with no colour twice (Parameter), each a colour (Vocabulary)."""
        spec = _prop(self.V, "printedColors")
        if spec is _MISSING:
            return
        since = _prop(spec, "colorsSince")
        ci = _prop(c, "colors")
        if since is _MISSING or ci is _MISSING or not dsl_at_least(self.dsl, str(since)):
            return
        if _kind(ci) != "Array" or any(not isinstance(x, str) for x in ci):
            self._bad("Structure")
            return
        if len(ci) == 0:
            self._bad("Parameter")
        for x in ci:
            if x not in ("B", "G", "R", "U", "W"):
                self._bad("Vocabulary")
        if len(set(ci)) != len(ci):
            self._bad("Parameter")

    def _mana_cost(self, obj) -> None:
        """Divergence from the C# reference, ruling COMPILER-2026-11-27-b0e43da item 3b (O-14): the reference
        applies `manaPattern` only to mana-typed slots, but the engine's loader applies it to a card's own
        `manaCost` ("Unknown mana symbol": hybrid and Phyrexian symbols). The manifest declares the pattern
        (`v06.manaPattern`, "the regex a mana cost string must match"), so the oracle reads it here too (C3).
        An absent or empty cost (a land) is not a cost string and is left alone."""
        pattern = _prop(self.V, "manaPattern")
        cost = _prop(obj, "manaCost")
        if pattern is _MISSING or not isinstance(cost, str) or cost == "":
            return
        # 0.3.38: a hybrid cost reads from `manaPatternHybrid`'s `since`; a symbol `_name_symbols` named is already its cause.
        if self._x_ok(cost, "manaCost"):          # D96
            return
        if not re.search(pattern, cost) and not self._hybrid_ok(cost) and not self._phyrexian_ok(cost, "manaCost") \
                and not self._unknown_symbols(cost, "manaCost"):
            self._bad("Parameter")

    def _adventure(self, c, types) -> None:
        """0.3.13 (CR 716, C# Adventure): the card field and the layout go together; the card is a nonland
        permanent card; the object has only `fields`, all of `required`, types one of `types`, subtypes
        exactly `subtypes`, and a spell."""
        spec = _prop(self.V, "adventure")
        if spec is _MISSING or not self._in_version(spec):
            return
        layout_adventure = _str(c, "layout") == _str(spec, "layout")
        a = _prop(c, "adventure")
        if a is _MISSING:
            if layout_adventure:
                self._bad("Structure")
            return
        if not layout_adventure:
            self._bad("Structure")
        if any(_has(_get(spec, "types"), t) for t in types):
            self._bad("Structure")
        elif "Land" in types:
            self._bad("Unimplemented")
        if _kind(a) != "Object":
            self._bad("Structure")
            return
        self._mana_cost_symbols(a)
        for key in a:
            if not _has(_get(spec, "fields"), key):
                self._bad("Structure")
        for key in _get(spec, "required"):
            if key not in a:
                self._bad("Structure")
        for key in ("name", "manaCost", "text"):
            if key in a and not isinstance(a[key], str):
                self._bad("Structure")
        self._mana_cost(a)
        if "types" in a:
            own = self._strings(a, "types", True)
            if own is not None and not (len(own) == 1 and _has(_get(spec, "types"), own[0])):
                self._bad("Structure")
        if "subtypes" in a:
            subtypes = self._strings(a, "subtypes", True)
            if subtypes is not None and subtypes != _get(spec, "subtypes"):
                self._bad("Structure")
        if "spell" in a:
            if _kind(a["spell"]) != "Object":
                self._bad("Structure")
            else:
                self._body(a["spell"], "spell")

    def _prepare(self, c, types) -> None:
        """D119 (CR 723, manifest v06.prepare): the card field and the layout go together; the card has one of
        `cardTypes` and none of `notCardTypes`; the object has only `fields`, all of `required`, types one of
        `types`, no `notCostSymbol` in its cost, and a spell."""
        spec = _prop(self.V, "prepare")
        if spec is _MISSING or not self._in_version(spec):
            return
        layout = _str(c, "layout") == _str(spec, "layout")
        a = _prop(c, "prepare")
        if a is _MISSING:
            if layout:
                self._bad("Structure")
            return
        if not layout:
            self._bad("Structure")
        if not any(_has(_get(spec, "cardTypes"), t) for t in types) \
                or any(_has(_get(spec, "notCardTypes"), t) for t in types):
            self._bad("Unimplemented")
        if _kind(a) != "Object":
            self._bad("Structure")
            return
        self._mana_cost_symbols(a)
        for key in a:
            if not _has(_get(spec, "fields"), key):
                self._bad("Structure")
        for key in _get(spec, "required"):
            if key not in a:
                self._bad("Structure")
        for key in ("name", "manaCost", "text"):
            if key in a and not isinstance(a[key], str):
                self._bad("Structure")
        cost = _str(a, "manaCost")
        if cost is not None and _str(spec, "notCostSymbol") in cost:
            self._bad("Unimplemented")
        if "types" in a:
            own = self._strings(a, "types", True)
            if own is not None and not (len(own) == 1 and _has(_get(spec, "types"), own[0])):
                self._bad("Structure")
        if "spell" in a:
            if _kind(a["spell"]) != "Object":
                self._bad("Structure")
            else:
                self._body(a["spell"], "spell")

    def _condition_shape(self, cn, v) -> bool:
        """D119 (manifest v06.conditionShapes): the listed members exactly and at most one of `oneOf` (different
        card types), or an `of` that is refused."""
        spec = _prop(_prop(self.V, "conditionShapes"), cn)
        sel = _prop(v, "selector")
        if spec is _MISSING or sel is _MISSING or _kind(sel) != "Object":
            return True
        not_of = _prop(spec, "notOf")
        if not_of is not _MISSING:
            of = _str(sel, "of")
            return of is None or not _has(not_of, of)
        fixed, one_of = _get(spec, "selector"), _get(spec, "oneOf")
        lists = [sel[f] for f in sel if _has(one_of, f)]
        return (all(_str(sel, k) == x for k, x in fixed.items())
                and all(f in fixed or _has(one_of, f) for f in sel)
                and len(lists) <= 1
                and all(_kind(x) == "Array" and x and all(isinstance(s, str) for s in x) and len(set(x)) == len(x)
                        and all(_has(_get(self.M, "cardTypes"), s) for s in x) for x in lists))

    def _strings(self, o, n, required):
        a = _prop(o, n)
        if a is _MISSING:
            if required:
                self._bad("Structure")
            return None if required else []
        if _kind(a) != "Array":
            self._bad("Structure")
            return None
        out = []
        for e in a:
            if not isinstance(e, str):
                self._bad("Structure")
            else:
                out.append(e)
        return out

    # ------------------------------------------------------------ abilities
    def _ability(self, a, depth: int) -> None:
        if _kind(a) != "Object":
            self._bad("Structure")
            return
        kind = _str(a, "kind")
        if kind is None:
            self._bad("Structure")
            return
        spec = _prop(_get(self.V, "abilityKinds"), kind)
        if spec is _MISSING or not self._in_version(spec):  # 0.3.21: a kind's `since`
            self._bad("Vocabulary")
            return
        if not _flag(spec, "supported"):
            self._bad("Unimplemented")
            return
        if kind == "replacement":
            self._replacement(a)
        if _flag(spec, "passthrough"):
            self._replacement_fields(a)
            self._prevention(a)
            self._entry_rules(a)     # 0.3.38 (C# EntryRules)
            return
        self._body(a, kind)
        if depth == 0 and self._written_out_equip(a):   # E9a (depth 1: the keyword's own expansion)
            self._bad("Unimplemented")
        if kind == "activated":
            self._zr_activated(a)   # 0.3.49 (manifest v06.zoneReturns)
        self._exile_self_cost(a)
        if kind == "triggered":
            self._delayed(a)
        tl = _prop(self.V, "triggerLimit")   # E9a (603.2d)
        if kind == "triggered" and _prop(a, "limit") is not _MISSING and tl is not _MISSING and self._in_version(tl):
            tr = _prop(a, "trigger")
            ts = _prop(tr, "source")
            also = _prop(tl, "also")
            also_ok = depth == 0 and also is not _MISSING and self._in_version(also) and tr is not _MISSING \
                and _str(tr, "on") == _str(also, "event") and _prop(tr, "orOn") is _MISSING \
                and ts is not _MISSING and _str(ts, "of") == _str(also, "sourceOf")
            if ((depth > 0 and not _flag(tl, "granted")) or tr is _MISSING or _str(tr, "on") != _str(tl, "event")
                    or _prop(tr, "orOn") is not _MISSING or ts is _MISSING or _str(ts, "of") != _str(tl, "sourceOf")) \
                    and not also_ok:
                self._bad("Unimplemented")
        if kind == "keyword":
            self._protection_from(a)
        if kind == "keyword" and depth == 0:
            self._expand(a)

    def _exile_self_cost(self, a) -> None:
        """D109 (manifest v06.exileSelfCost): the cost "exile this" is not with these fields or effects."""
        xc, cs = self._on("exileSelfCost"), _prop(a, "costs")
        if xc is None or cs is _MISSING or _kind(cs) != "Array" or not any(
                _kind(c) == "Object" and _str(c, "cost") == _str(xc, "cost") for c in cs):
            return
        es = _prop(a, "effects")
        if any(_prop(a, f) is not _MISSING for f in _get(xc, "notWithFields")) or (
                es is not _MISSING and _kind(es) == "Array" and any(
                    _kind(e) == "Object" and _str(e, "node") is not None and _has(_get(xc, "notWithEffects"), _str(e, "node"))
                    for e in es)):
            self._bad("Unimplemented")

    def _protection_from(self, a) -> None:
        """Review f4da175 F2: a protection keyword (its own or granted by a static) names `from`, with exactly one of
        colors/quality."""
        if _str(a, "keyword") != "protection":
            return
        frm = _prop(a, "from")
        if frm is _MISSING:
            self._bad("Slot")
        elif _kind(frm) == "Object" and (_prop(frm, "colors") is not _MISSING) == (_prop(frm, "quality") is not _MISSING):
            self._bad("Parameter")

    # 0.3.31 (manifest `prevention`; C# `Prevention`): a replacement body is the loader's own shape and passes through,
    # except what the manifest states: the amount word "all" and the `turn` gate exist from `since`, and the gate only
    # on `turnGateEvents`.
    def _prevention(self, a) -> None:
        pv = _prop(self.M, "prevention")
        if pv is _MISSING:
            return
        since = int(str(_get(pv, "since")).split(".")[1])
        w = _prop(a, "while")
        turn = w is not _MISSING and _str(w, "condition") == "turn"
        ins = _prop(a, "instead")
        am = _prop(ins, "amount") if ins is not _MISSING else _MISSING
        all_ = isinstance(am, str) and _has(_get(pv, "amountWords"), am)
        if (turn or all_) and self._minor < since:
            self._reject("Unimplemented", "replacement: 'all' and the turn gate need a 0.24 stamp (prevention.since)")
            return
        if turn:
            r = _prop(a, "replaces")
            ev = _str(r, "event") if r is not _MISSING else None
            if ev is None or not _has(_get(pv, "turnGateEvents"), ev):
                self._reject("Unimplemented", "replacement: the turn gate is declared for prevention.turnGateEvents only")

    # 0.3.31 (manifest `delayedTriggers`; C# `Delayed`): a delayed trigger cannot carry these effects or flags yet.
    def _delayed(self, a) -> None:
        dt = _prop(self.M, "delayedTriggers")
        effs = _prop(a, "effects")
        if _prop(a, "delayUntil") is _MISSING or dt is _MISSING or not isinstance(effs, list):
            return
        for e in effs:
            n = _str(e, "node")
            if n is not None and _has(_get(dt, "effectsNotImplemented"), n):
                self._reject("Unimplemented", f"delayed trigger: effect {n!r} is not implemented there")
            for f in _get(dt, "flagsNotImplemented"):
                if isinstance(f, str) and _prop(e, f) is True:
                    self._reject("Unimplemented", f"delayed trigger: flag {f!r} is not implemented there")

    # ------------------------------------------------------------ replacements (O-11)
    # The manifest marks replacement bodies `passthrough` (no v06 field list), but it declares them in
    # top-level tables. Only what those tables list is checked (C3): per-node params other than the entry
    # nodes', and `while` on non-entry replacements, have no table and are not judged.
    def _reject(self, cause: str, why: str) -> None:
        self._bad(cause)
        self.details.append(why)

    def _replacement(self, a) -> None:
        replaces, instead = a.get("replaces"), a.get("instead")
        for name, val in (("replaces", replaces), ("instead", instead)):
            if _kind(val) != "Object":
                self._reject("Structure", f"replacement: {name} is missing or not an object")
                return
        event, node = _str(replaces, "event"), _str(instead, "node")
        if event not in _get(self.M, "replacesEvents"):
            self._reject("Vocabulary", f"replacement: event {event!r} is not in replacesEvents")
            return
        if node not in _get(self.M, "insteadNodes"):
            self._reject("Vocabulary", f"replacement: node {node!r} is not in insteadNodes")
            return
        modes = _get(self.M, "insteadPairings").get(node, {}).get(event)
        if modes is None:
            self._reject("Unimplemented", f"replacement: {node!r} on {event!r} is not in insteadPairings")
            return
        if "mode" in instead and instead["mode"] not in modes:
            self._reject("Unimplemented", f"replacement: mode {instead['mode']!r} is not listed for "
                                          f"{node!r} on {event!r}")
        if "target" in instead and instead["target"] not in _get(self.M, "insteadTargets"):
            self._reject("Unimplemented", f"replacement: target {instead['target']!r} is not in insteadTargets")
        if "damageScope" in replaces and replaces["damageScope"] not in _get(self.M, "damageScopes"):
            self._reject("Vocabulary", f"replacement: damageScope {replaces['damageScope']!r} is not in damageScopes")
        if a.get("duration") not in _get(self.M, "durations"):
            self._reject("Vocabulary", f"replacement: duration {a.get('duration')!r} is not in durations")
        entry = _prop(self.M, "entryReplacements")
        if entry is not _MISSING and event == _str(entry, "event"):
            self._entry_replacement(a, replaces, instead, node, entry)
        elif "unless" in a:
            self._reject("Unimplemented", "replacement: 'unless' is declared for entry replacements only")

    def _entry_replacement(self, a, replaces, instead, node, table) -> None:
        if not self._in_version(table):
            self._reject("Vocabulary", f"replacement: entry replacements need a {_str(table, 'since')} stamp")
        if node not in _get(table, "nodes"):
            self._reject("Unimplemented", f"replacement: node {node!r} is not in entryReplacements.nodes")
        if replaces.get("scope") not in _get(table, "scopes"):
            self._reject("Unimplemented", f"replacement: scope {replaces.get('scope')!r} is not in "
                                          "entryReplacements.scopes")
        scope = replaces.get("scope")
        for key in replaces:
            if key not in ("event", "scope") and not (key == "affected" and scope == "other"):
                self._reject("Unimplemented", f"replacement: entry replaces key {key!r} is not declared")
        # 0.3.38 (DSL 0.27): the other scope names the entering permanents in `affected` (affectedFields, position
        # entryAffected) and takes `otherScopeNodes` only.
        if scope == "other":
            self._entry_selector(replaces.get("affected"), _prop(table, "affectedFields"), "entryAffected", "affected")
            osn = _prop(table, "otherScopeNodes")
            if osn is not _MISSING and node not in osn:
                self._reject("Unimplemented", f"replacement: node {node!r} is not in entryReplacements.otherScopeNodes")
        only = _prop(table, "otherScopeOnlyNodes")     # D106
        if scope != "other" and only is not _MISSING and _has(only, node):
            self._reject("Unimplemented", f"replacement: node {node!r} takes only the other scope")
        if node == "enterAsCopy":
            for key in instead:
                if key not in ("node", "of", "optional"):
                    self._reject("Structure", f"replacement: enterAsCopy key {key!r} is not declared")
            if "optional" in instead and not isinstance(instead["optional"], bool):
                self._reject("Structure", "replacement: enterAsCopy optional must be a boolean")
            self._entry_selector(instead.get("of"), _prop(table, "copySourceFields"), "copySource", "enterAsCopy of")
        word = _prop(table, "chooseWord")          # D99: a word choice carries its `options`
        is_word = (word is not _MISSING and dsl_at_least(self.dsl, str(_get(word, "since"))) and instead.get("choose") == _get(word, "choose"))
        if node == "choose":
            for key in instead:
                if key not in ("node", "choose") and not (is_word and key == "options"):
                    self._reject("Structure", f"replacement: choose key {key!r} is not declared")
            if not is_word and instead.get("choose") not in _get(table, "chooseKinds"):
                self._reject("Vocabulary", f"replacement: choose {instead.get('choose')!r} is not in "
                                           "entryReplacements.chooseKinds")
        if "optionalCost" in a:
            self._entry_optional_cost(a["optionalCost"], _get(table, "optionalCost"))
        if a.get("duration") not in _get(table, "durations"):
            self._reject("Unimplemented", f"replacement: duration {a.get('duration')!r} is not in "
                                          "entryReplacements.durations")
        if "while" in a:
            self._reject("Unimplemented", "replacement: 'while' is not declared for entry replacements")
        if node == "enterWithCounters":
            counted = _prop(table, "counted")     # D103: a named counter and a counted amount
            counted = counted if counted is not _MISSING and self._in_version(counted) \
                and _str(counted, "node") == node else None
            ck = instead.get("kind")
            if ck not in _get(table, "counterKinds") and not (
                    counted is not None and _flag(counted, "namedCounters") and isinstance(ck, str)
                    and self._named_counter(ck) is True):
                self._reject("Vocabulary", f"replacement: counter kind {ck!r} is not in "
                                           "entryReplacements.counterKinds")
            amount = instead.get("amount")
            if isinstance(amount, dict) and counted is not None and _str(amount, "kind") == _str(counted, "amountKind") \
                    and len(amount) == 2 and "of" in amount and self._own_permanents(amount["of"]):
                pass
            elif not _is_int32(amount):
                self._reject("Unimplemented", "replacement: only a fixed integer amount is declared (amountKinds)")
            elif amount < 1:
                self._reject("Parameter", "replacement: amount must be at least 1")
        if "unless" in a:
            self._unless(a["unless"], _get(table, "unless"))

    def _entry_selector(self, sel, fields, position, where) -> None:
        """0.3.38: an entry replacement's selector (`affected`, `enterAsCopy.of`, `optionalCost.card`): an object whose
        fields are in the table's list, then judged by v06.selector at ``position``."""
        if _kind(sel) != "Object":
            self._reject("Structure", f"replacement: {where} needs a selector object")
            return
        extra = [k for k in sel if fields is _MISSING or k not in fields]
        for key in extra:
            self._reject("Unimplemented", f"replacement: {where} field {key!r} is not declared")
        if not extra:
            before = len(self.bad)
            self._selector(sel, position)
            if len(self.bad) != before:
                self.details.append(f"replacement: {where} rejected by v06.selector")

    def _entry_optional_cost(self, oc, spec) -> None:
        """0.3.38: `optionalCost` {"kind", "from", "card"} on an entry replacement (manifest entryReplacements.optionalCost;
        `_entry_rules` judges kind, since and node)."""
        if _kind(oc) != "Object":
            self._reject("Structure", "replacement: optionalCost must be an object")
            return
        for key in oc:
            if key not in ("kind", "from", "card", "amount"):
                self._reject("Structure", f"replacement: optionalCost key {key!r} is not declared")
        if oc.get("kind") == "reveal":
            if oc.get("from") not in _get(spec, "from"):
                self._reject("Vocabulary", f"replacement: optionalCost from {oc.get('from')!r} is not declared")
            card = oc.get("card")
            if _kind(card) != "Object":
                self._reject("Structure", "replacement: a reveal cost needs a card selector")
            else:
                for key in card:
                    if key not in _get(spec, "cardFields"):
                        self._reject("Unimplemented", f"replacement: optionalCost card field {key!r} is not declared")

    def _unless(self, cond, table) -> None:
        where = "replacement unless"
        if _kind(cond) != "Object":
            self._reject("Structure", f"{where}: a condition must be an object")
            return
        name = _str(cond, "condition")
        if name not in _get(table, "conditions"):
            self._reject("Vocabulary", f"{where}: condition {name!r} is not in entryReplacements.unless.conditions")
            return
        keys = {"controls": ("condition", "selector", "atLeast"),
                "opponents": ("condition", "atLeast")}.get(name, ("condition", "of"))
        for key in cond:
            if key not in keys:
                self._reject("Structure", f"{where}: key {key!r} does not belong to condition {name!r}")
        if name == "any":
            parts = cond.get("of")
            if _kind(parts) != "Array":
                self._reject("Structure", f"{where}: 'any' needs a list in 'of'")
            elif not parts:
                self._reject("Parameter", f"{where}: 'any' needs at least one condition")
            else:
                for part in parts:
                    self._unless(part, table)
        elif name == "not":
            self._unless(cond.get("of"), table)
        elif name == "opponents":
            # 0.3.38: "unless you have two or more opponents" (manifest unlessConditionsSince.opponents).
            if not _is_int32(cond.get("atLeast")):
                self._reject("Structure", f"{where}: 'opponents' needs an integer atLeast")
            elif cond["atLeast"] < 1:
                self._reject("Parameter", f"{where}: atLeast must be at least 1")
        else:
            if "atLeast" in cond:
                if not _is_int32(cond["atLeast"]):
                    self._reject("Structure", f"{where}: atLeast must be an integer")
                elif cond["atLeast"] < 1:
                    self._reject("Parameter", f"{where}: atLeast must be at least 1")
            self._unless_selector(cond.get("selector"), table)

    def _unless_selector(self, sel, table) -> None:
        where = "replacement unless"
        if _kind(sel) != "Object":
            self._reject("Structure", f"{where}: 'controls' needs a selector object")
            return
        extra = [k for k in sel if k not in _get(table, "selectorFields")]
        for key in extra:
            self._reject("Unimplemented", f"{where}: selector field {key!r} is not in "
                                          "entryReplacements.unless.selectorFields")
        if sel.get("of") not in _get(table, "selectorOf"):
            self._reject("Unimplemented", f"{where}: selector of {sel.get('of')!r} is not in "
                                          "entryReplacements.unless.selectorOf")
        elif not extra:
            before = len(self.bad)
            self._selector(sel, "conditionObject")      # field types and values, from v06.selector
            if len(self.bad) != before:
                self.details.append(f"{where}: selector rejected by v06.selector")

    def _body(self, obj, kind: str) -> None:
        spec = _get(_get(self.V, "abilityKinds"), kind)
        self._fields(obj, _get(spec, "fields"), kind, None, obj, "kind")
        self._constraints("ability", obj)
        if kind == "static":
            self._static_rules(obj)
        if kind == "costModifier":
            self._cost_modifier_rules(obj)
        # 0.3.22 (manifest `v06.costModifier.abilitySelfSince`): an activated ability's own cost modifier
        # follows the same rules.
        own = _prop(obj, "costModifier")
        if kind == "activated" and _kind(own) == "Object":
            spec = _prop(self.V, "costModifier")
            since = _prop(spec, "abilitySelfSince") if spec is not _MISSING else _MISSING
            if since is not _MISSING and dsl_at_least(self.dsl, str(since)):
                self._cost_modifier_rules(own)
        if kind == "keyword" and _kind(own) == "Object":   # D112 (manifest `v06.costModifier.keywordSelfSince`)
            spec = _prop(self.V, "costModifier")
            since = _prop(spec, "keywordSelfSince") if spec is not _MISSING else _MISSING
            if since is not _MISSING and dsl_at_least(self.dsl, str(since)):
                self._cost_modifier_rules(own)

    def _counted_amount_rules(self, amount, spec, of_card: bool = False) -> None:
        """0.3.22 (C# CostModifierRules, manifest `countFields`, `countOf`): a counted amount is {mana, per} or
        {totalManaValue} (else Parameter); its selector's `of` must be `countOf` and its fields among
        `countFields` (any other known selector field is Unimplemented)."""
        count_fields = _prop(spec, "countFields")
        if _kind(amount) != "Object" or count_fields is _MISSING:
            return
        per, total = _prop(amount, "per"), _prop(amount, "totalManaValue")
        if total is not _MISSING and (per is not _MISSING or _prop(amount, "mana") is not _MISSING):
            self._bad("Parameter")
        known = _get(_get(self.V, "selector"), "fields")
        gc = _prop(spec, "graveyardCount")
        for sel, is_per in ((per, True), (total, False)):
            if _kind(sel) != "Object":
                continue
            if gc is not _MISSING and self._in_version(gc):   # E9a (manifest graveyardCount, historic)
                hs, opt = _get(spec, "historic"), _get(gc, "optional")
                if _str(sel, "of") == _str(gc, "of") and is_per and of_card and _str(sel, "zone") == _str(gc, "zone") \
                        and _str(sel, "controller") == _str(gc, "controller") \
                        and all(x in ("of", "zone", "controller") or _has(opt, x) for x in sel):
                    continue
                if _prop(sel, _str(hs, "field")) is not _MISSING and (is_per or not _flag(sel, "historic")):
                    self._bad("Unimplemented")
            if _str(sel, "of") != _str(spec, "countOf"):
                self._bad("Unimplemented")
            for name in sel:
                if not _has(count_fields, name) and name in known:
                    self._bad("Unimplemented")

    def _cost_modifier_rules(self, a, of_card: bool = False) -> None:
        """0.3.21 (C# CostModifierRules, manifest `v06.costModifier.reductionGenericOnly`): a reduction whose
        mana amount has a coloured or colorless symbol is Unimplemented. Only for a well-formed amount
        (the pattern `v06.manaPattern`)."""
        spec = _prop(self.V, "costModifier")
        if spec is _MISSING:
            return
        am = _prop(a, "amount")
        self._counted_amount_rules(am, spec, of_card)
        if not _flag(spec, "reductionGenericOnly"):
            return
        if _str(a, "direction") != "reduce" or _kind(am) != "Object":
            return
        m = _str(am, "mana")
        if m is None or not re.search(_get(self.V, "manaPattern"), m):
            return
        if re.search(r"\{[WUBRGC]\}", m):
            self._bad("Unimplemented")

    def _mana_cost_symbols(self, o) -> None:
        """0.3.21 (C# ManaCostSymbols, manifest `v06.manaCostUnimplementedSymbols`, 107.3a): a mana cost
        holding one of these symbols is Unimplemented."""
        syms = _prop(self.V, "manaCostUnimplementedSymbols")
        mc = _str(o, "manaCost")
        if syms is _MISSING or mc is None:
            return
        if self._x_ok(mc, "manaCost"):             # D96 (manifest manaPatternX)
            return
        if not self._x_read():
            for sym in syms:
                if "{" + str(sym) + "}" in mc:
                    self._bad("Unimplemented")
        self._name_symbols(mc, "manaCost", x_ok=self._x_read())

    def _hybrid_in_version(self) -> bool:
        h = _prop(self.V, "manaPatternHybrid")
        return h is not _MISSING and self._in_version(h)

    def _hybrid_ok(self, text: str) -> bool:
        return self._hybrid_in_version() and isinstance(text, str) and re.search(_get(_get(self.V, "manaPatternHybrid"), "pattern"), text) is not None

    def _phyrexian_where(self, where) -> dict | None:
        """0.3.42 (manifest `v06.manaPatternPhyrexian`, 107.4f): its spec when ``where`` is one of its `where` places and
        the stamp is at its `since`. Divergence from the C# reference, which does not read the key (O-14's reasoning:
        the manifest declares where the loader accepts the symbol, C3)."""
        ph = _prop(self.V, "manaPatternPhyrexian")
        if ph is _MISSING or where is None or not self._in_version(ph) or not _has(_get(ph, "where"), where):
            return None
        return ph

    def _phyrexian_ok(self, text, where) -> bool:
        ph = self._phyrexian_where(where)
        return ph is not None and isinstance(text, str) and re.search(_get(ph, "pattern"), text) is not None

    def _unknown_symbols(self, text: str, where: str | None = None, x_ok: bool = False) -> list[str]:
        """0.3.38 (C# NameSymbols, manifest `v06.manaSymbolUnknown`, F1): the symbols of ``text`` that neither
        `manaPattern` nor (from its `since`) `manaPatternHybrid` reads, and that `manaCostUnimplementedSymbols` doesn't
        already name."""
        if _prop(self.V, "manaSymbolUnknown") is _MISSING or _prop(self.V, "manaPattern") is _MISSING:
            return []
        us = _prop(self.V, "manaCostUnimplementedSymbols")
        known = {str(x) for x in us} if us is not _MISSING else set()
        if not x_ok and self._x_read():
            known = set()                          # D96: {X} anywhere else is named too
        out = []
        for m in re.finditer(r"\{([^}]*)\}", text):
            tok = m.group(1).strip().upper()
            sym = "{" + tok + "}"
            if not tok or tok in known or re.search(_get(self.V, "manaPattern"), sym):
                continue
            if self._hybrid_in_version() and re.search(_get(_get(self.V, "manaPatternHybrid"), "pattern"), sym):
                continue
            if self._phyrexian_ok(sym, where):  # 0.3.42: Phyrexian symbols, only where the manifest lists
                continue
            out.append(sym)
        return out

    def _name_symbols(self, text: str, where: str | None = None, x_ok: bool = False) -> bool:
        """Each unknown symbol is the cause `manaSymbolUnknown` names. True when one was named."""
        named = self._unknown_symbols(text, where, x_ok)
        for _ in named:
            self._bad(str(_get(self.V, "manaSymbolUnknown")))
        return bool(named)

    def _static_rules(self, a) -> None:
        node = _str(a, "static")
        rule = _prop(_get(self.V, "staticNodes"), node) if node is not None else _MISSING
        if rule is _MISSING:
            return
        per = _prop(a, "per")   # E10: the token $yourPermanents (abilityShapes.tokens)
        if node == "attackCost" and per is not _MISSING and not self._own_permanents(per):
            self._bad("Unimplemented")
        # 0.3.45 (manifest v06.staticAmountNodes): an amount object in power/toughness only on these nodes.
        san = _prop(self.V, "staticAmountNodes")
        if san is not _MISSING and not _has(_get(san, "nodes"), node):
            for pf in ("power", "toughness"):
                if _kind(_prop(a, pf)) == "Object":
                    self._bad("Unimplemented")
        # 0.3.55 (manifest v06.ruleStaticWhile): these nodes' `while` is one of the listed conditions, from `since`.
        rsw = _prop(self.V, "ruleStaticWhile")
        if rsw is not _MISSING and _has(_get(rsw, "nodes"), node):
            rsc = _prop(a, "while")
            if rsc is not _MISSING:
                rcc = _str(rsc, "condition")
                if not (self._in_version(rsw) and rcc is not None and _has(_get(rsw, "conditions"), rcc)):
                    self._bad("Unimplemented")
        eqs = _prop(self.V, "equipStatics")   # E9a
        eqw = _prop(_prop(eqs, "whiles"), node)
        if eqs is not _MISSING and self._in_version(eqs) and eqw is not _MISSING:
            wv = _prop(a, "while")
            w = "" if wv is _MISSING else _fields_text(wv)
            if _str(a, "players") != _str(eqs, "players") or not _has(eqw, w) \
                    or _str(a, "duration") != _get(eqs, "durations")[0 if w == "" else 1] \
                    or _prop(a, "zone") is not _MISSING or _prop(a, "affected") is not _MISSING:
                self._bad("Unimplemented")
        # 0.3.55 (manifest v06.ruleStaticPlayers): a rule static's players, durations, and the fields it does not take.
        rsp = _prop(self.V, "ruleStaticPlayers")
        if rsp is not _MISSING and self._in_version(rsp):
            players = _prop(_get(rsp, "players"), node)
            rpv = _str(a, "players")
            if players is not _MISSING and rpv is not None and not _has(players, rpv):
                self._bad("Unimplemented")
            spells = _prop(a, "spells")
            if players is not _MISSING and _kind(spells) == "Object" and _str(spells, "of") != _str(rsp, "spellsOf"):
                self._bad("Unimplemented")
            durations = _prop(_get(rsp, "durations"), node)
            rdv = _str(a, "duration")
            if durations is not _MISSING and rdv is not None and not _has(durations, rdv):
                self._bad("Unimplemented")
            without = _prop(_get(rsp, "without"), node)
            if without is not _MISSING and any(_prop(a, f) is not _MISSING for f in without):
                self._bad("Unimplemented")
        whs = self._on("wholeStatics")     # D108
        whf = _prop(_get(whs, "forms"), node) if whs is not None else _MISSING
        later = _prop(_get(whs, "laterSince"), node) if whs is not None and _prop(whs, "laterSince") is not _MISSING else _MISSING
        if whf is not _MISSING and not (later is not _MISSING and not self._since(later)) and not self._fits(whf, a, a):
            self._bad("Unimplemented")
        lra = self._on("legendRuleAffected")     # D104
        if lra is not None and _has(_get(lra, "nodes"), node):
            laf = _prop(a, "affected")
            if laf is _MISSING or not self._legend_group(a, laf):
                self._bad("Unimplemented")
        if node == "grantKeyword" and _str(a, "keyword") == "ward" and _prop(a, "cost") is _MISSING:
            self._bad("Slot")   # 0.3.36: a granted ward names its cost
        if node == "grantKeyword":
            self._protection_from(a)
        allowed, required = _get(rule, "allowed"), _get(rule, "required")
        for f in _get(_get(_get(self.V, "abilityKinds"), "static"), "fields"):
            if f == "static":
                continue
            # 0.3.37 (manifest v06.staticCommonFields, B1): fields every node takes (`zone` among them) are not node
            # parameters.
            common = _prop(self.V, "staticCommonFields")
            if (_has(common, f) if common is not _MISSING else f in ("affected", "duration", "while")):
                continue
            if _prop(a, f) is not _MISSING and not _has(allowed, f):
                self._bad("Slot")
        for r in required:
            v = _prop(a, r)
            if v is _MISSING:
                self._bad("Slot")
            elif _kind(v) == "Array" and len(v) == 0:
                self._bad("Parameter")
        if _flag(rule, "anyOf") and not any(
                _kind(_prop(a, f)) == "Array" and len(a[f]) > 0
                for f in allowed if _prop(a, f) is not _MISSING):
            self._bad("Slot")
        # 0.3.15 slice H1 (COMPILER_README): removing a basic land type is CR 305.7's "set" form, not
        # implemented. Only where the manifest declares intrinsic land mana (C3).
        removed = _prop(a, "removeSubtypes")
        intrinsic = _prop(self.V, "intrinsicLandMana")
        if node == "changeTypes" and intrinsic is not _MISSING and _kind(removed) == "Array":
            basics = _get(intrinsic, "basicLandTypes")
            if any(isinstance(t, str) and t in basics for t in removed):
                self._bad("Unimplemented")
        # AE (manifest staticNodes.<node>.hostAffected, written only when true): a `relation` in
        # `affected` is implemented only where the node says so.
        aff = _prop(a, "affected")
        has = _prop(rule, "hostAffectedSince")  # 0.3.36: the host relation on this node from a later MINOR
        if _kind(aff) == "Object" and "relation" in aff and (
                not _flag(rule, "hostAffected")
                or (has is not _MISSING and int(str(has).split(".")[1]) > self._minor)):
            self._bad("Unimplemented")

    def _legend_group(self, owner, v) -> bool:
        """D104 (manifest v06.legendRuleAffected): the one form of these nodes' `affected`."""
        lg = self._on("legendRuleAffected")
        n = _str(owner, "static")
        return lg is not None and n is not None and _has(_get(lg, "nodes"), n) and _kind(v) == "Object" \
            and all(_str(v, f) == _str(lg, f) for f in ("of", "mode", "controller")) and all(
                f in ("of", "mode", "controller") or (_has(_get(lg, "optional"), f) and (
                    isinstance(x, bool) or (_kind(x) == "Array" and len(x) > 0 and all(isinstance(t, str) for t in x))))
                for f, x in v.items())

    def _expand(self, kw) -> None:
        k = _str(kw, "keyword")
        t = _prop(_get(self.V, "keywordExpansions"), k) if k is not None else _MISSING
        if t is _MISSING:
            return
        psk = _prop(_prop(_prop(self.V, "grantedKeywordAbility"), "printedSince"), k)   # E9b: a printed myriad
        if psk is not _MISSING and self._since(psk):
            return
        # 0.3.26: a keyword value from a later MINOR (keyword.fields.keyword.valuesSince) is not expanded in an older file.
        kvs = _prop(_prop(_prop(_get(_get(self.V, "abilityKinds"), "keyword"), "fields"), "keyword"), "valuesSince")
        kv = _prop(kvs, k)
        if kv is not _MISSING and int(str(kv).split(".")[1]) > self._minor:
            return
        c = _prop(kw, "costs")
        costs = _raw(c) if c is not _MISSING else "[]"
        # 0.3.26: $n is the keyword's number (bushido N; 0 when absent).
        nv = _prop(kw, "n")
        n = _raw(nv) if isinstance(nv, (int, float)) and not isinstance(nv, bool) else "0"
        for a in json.loads(t.replace('"$costs"', costs).replace('"$n"', n)):
            self._ability(a, 1)

    # ------------------------------------------------------------ fields
    def _fields(self, obj, specs, kind, cond_pos, owner, skip) -> None:
        # C# Fields (lines 181-186): a slot newer than the file is as if undefined.
        # A present one is flagged with the unknown keys (document order); an absent
        # one is skipped, even if it is required.
        for name in obj:
            if name != skip and (name not in specs or not self._in_version(specs[name])):
                self._bad("Structure")
        for name in sorted(specs, key=_ordinal):
            s = specs[name]
            if not self._in_version(s):
                continue
            # 0.3.55 (`creatureOnlySince`): neither needed nor allowed when the sibling `types` has no Creature.
            cos, types = _prop(s, "creatureOnlySince"), _prop(obj, "types")
            noncreature = (cos is not _MISSING and self._since(cos) and _kind(types) == "Array"
                           and "Creature" not in types)
            if name not in obj:
                # 0.3.11 (schema 0.12): "requiredUnless" excuses a required field when the
                # named sibling is present (and in version) -- e.g. a Treasure token's fixed
                # shape excuses the fields a predefined token doesn't need.
                ru = _str(s, "requiredUnless")
                # 0.3.38: the value may list several siblings with '|' (addMana color: couldProduce|combinations).
                excused = ru is not None and any(u in obj and u in specs and self._in_version(specs[u])
                                                 for u in ru.split("|"))
                if _flag(s, "required") and not excused and not noncreature:
                    self._bad("Structure")
                continue
            if noncreature:
                self._bad("Unimplemented")
            self._value(name, s, obj[name], kind, cond_pos, obj)

    @property
    def _minor(self) -> int:
        return dsl_tuple(self.dsl)[1]

    def _in_version(self, entry) -> bool:
        since = _prop(entry, "since")
        return since is _MISSING or dsl_at_least(self.dsl, str(since))

    def _since(self, v) -> bool:
        return int(str(v).split(".")[1]) <= self._minor

    def _named_counter(self, s: str) -> bool | None:
        """Batch 7b (C# NamedCounter; manifest `v06.namedCounters`): a counter name without a rule of its own; None:
        not a name at all; False: it has rules."""
        nc = _prop(self.V, "namedCounters")
        if nc is _MISSING:
            return None
        if _has(_get(nc, "ruled"), s):
            return False
        return True if re.search(str(_get(nc, "pattern")), s) else None

    def _named_counter_on(self) -> bool:
        nc = _prop(self.V, "namedCounters")
        return nc is not _MISSING and self._since(_get(nc, "since"))

    def _value_set(self, spec):
        if _str(spec, "valuesFrom") == "subtypes":
            return [str(x) for x in self._subtypes]
        v = _prop(spec, "values")
        if v is _MISSING:
            return None
        if not isinstance(v, list):
            raise OracleManifestError(f"spec values is not an array: {v!r}")
        return [x for x in v]

    def _value(self, name, spec, v, kind, cond_pos, owner) -> None:
        if v is None:
            self._bad("Structure")
            return
        typ = _str(spec, "type")
        impl = _prop(spec, "implemented")
        mn = _prop(spec, "min")
        mn = mn if mn is not _MISSING else None
        if typ == "enum":
            if not isinstance(v, str):
                self._bad("Structure")
                return
            values = self._value_set(spec)
            if values is None:
                raise OracleManifestError(f"enum spec for {name!r} has no values")
            nms = _prop(spec, "namedSince")   # batch 7b
            if nms is not _MISSING and self._since(nms) and v not in values:
                plain = self._named_counter(v)
                if plain is not None:
                    if not plain:
                        self._bad("Unimplemented")
                    return
            # 0.3.14: `valuesSince` gates one value of an enum to a later schema MINOR.
            first = _prop(spec, "valuesSince")
            newer = first is not _MISSING and v in first and not dsl_at_least(self.dsl, str(first[v]))
            if v not in values or newer:
                self._bad("Vocabulary")
            elif isinstance(impl, list) and not _has(impl, v) \
                    and not (_prop(_prop(spec, "implementedSince"), v) is not _MISSING
                             and int(str(_prop(_prop(spec, "implementedSince"), v)).split(".")[1]) <= self._minor):
                self._bad("Unimplemented")   # 0.3.46: implementedSince
        elif typ == "int":
            oxs = _prop(spec, "orXSince")    # D102
            if oxs is not _MISSING and self._since(oxs) and self._plain_x(v):
                return
            elif not _is_int32(v):
                self._bad("Structure")
                return
            if mn is not None and v < mn:
                self._bad("Parameter")
        elif typ == "bool":
            if not isinstance(v, bool):
                self._bad("Structure")
        elif typ == "string":
            if not isinstance(v, str):
                self._bad("Structure")
            elif _is_white(v):
                self._bad("Parameter")
        elif typ == "mana":
            if not isinstance(v, str):
                self._bad("Structure")
            else:
                # 0.3.42: `manaPatternPhyrexian.where` names a mana field by its static node, e.g. `attackCost.cost`.
                where = f"{_str(owner, 'static')}.{name}" if _str(owner, "static") is not None else None
                if name == "amount" and self._x_ok(v, "amount"):     # D96
                    pass
                elif not re.search(_get(self.V, "manaPattern"), v) and not self._name_symbols(v, where) \
                        and not self._hybrid_ok(v) and not self._phyrexian_ok(v, where):
                    self._bad("Parameter")
        elif typ == "chosenColors":
            # 0.3.56 (manifest field type "chosenColors"): exactly one {"chosen": "color"}.
            if _kind(v) != "Array" or len(v) == 0:
                self._bad("Structure")
                return
            for cc in v:
                if isinstance(cc, str):
                    if not _has(_get(spec, "values"), cc):
                        self._bad("Vocabulary")
                elif not (_kind(cc) == "Object" and len(cc) == 1 and _str(cc, "chosen") == "color"):
                    self._bad("Structure")
            if len(v) != 1 or isinstance(v[0], str):
                self._bad("Unimplemented")
        elif typ == "colorCombos":
            # 0.3.38 (manifest field type "colorCombos"): a non-empty array of equal-length, non-empty lists of `values`.
            if _kind(v) != "Array":
                self._bad("Structure")
                return
            allowed = self._value_set(spec)
            nc, width = 0, -1
            for combo in v:
                nc += 1
                if _kind(combo) != "Array":
                    self._bad("Structure")
                    continue
                w = 0
                for c in combo:
                    w += 1
                    if not isinstance(c, str):
                        self._bad("Structure")
                    elif allowed is not None and c not in allowed:
                        self._bad("Vocabulary")
                if w == 0 or (width >= 0 and w != width):
                    self._bad("Parameter")
                width = w
            if nc == 0:
                self._bad("Parameter")
        elif typ == "strlist":
            if _kind(v) != "Array":
                self._bad("Structure")
                return
            values = self._value_set(spec)
            subs = _str(spec, "valuesFrom") == "subtypes"
            n, every = 0, True
            for e in v:
                n += 1
                if not isinstance(e, str):
                    self._bad("Structure")
                    every = False
                    continue
                if values is not None and ((self._norm_sub(e) if subs else e) not in values
                                           or self._value_later(spec, e)):  # 0.3.37: valuesSince
                    self._bad("Vocabulary")
                elif isinstance(impl, list) and not _has(impl, e) and not self._implemented_since(spec, e):
                    self._bad("Unimplemented")
            if every and _flag(spec, "nonEmpty") and n == 0:
                self._bad("Parameter")
            il = _prop(spec, "implLen")
            if every and il is not _MISSING and n > 0 and n != il:
                self._bad("Unimplemented")
        elif typ == "object":
            if _kind(v) != "Object":
                self._bad("Structure")
                return
            nested = _prop(spec, "fields")
            if nested is not _MISSING:
                self._fields(v, nested, kind, cond_pos, v, None)
            if nested is not _MISSING and _prop(nested, "spentOn") is not _MISSING and "effects" in v \
                    and any(w in v for w in _get(_get(self.V, "riderEffects"), "without")):
                self._bad("Unimplemented")           # D97
        elif typ == "riderEffects":                  # D97 (manifest v06.riderEffects)
            if _kind(v) != "Array":
                self._bad("Structure")
                return
            spec_ = _get(self.V, "riderEffects")

            def one(x) -> bool:
                if _kind(x) != "Object" or _str(x, "node") is None or len(x) != 3:
                    return False
                num = _prop(_get(spec_, "effects"), _str(x, "node"))
                if num is _MISSING:
                    return False
                cnt, tg = _prop(x, num), _prop(x, "target")
                return (cnt is not _MISSING and _is_int32(cnt) and cnt >= 1 and tg is not _MISSING
                        and _kind(tg) == "Object" and len(tg) == 2 and _str(tg, "of") == "player"
                        and _str(tg, "controller") == _str(spec_, "target"))

            if len(v) < _get(spec_, "least") or len(v) > _get(spec_, "most") or not all(one(x) for x in v):
                self._bad("Unimplemented")
        elif typ == "selector":
            pos = _str(spec, "position")
            # 0.3.49 (manifest v06.zoneReturns): "this creature or a commander you control", and a zone return's target, ride whole.
            zr = self._zr_on()
            other = self._self_or_another(v, pos, owner)
            if other is not None:
                self._selector(other, pos)
                return
            lg = _prop(self.V, "leavesGraveyard")
            if pos == "triggerSource" and lg is not _MISSING and self._in_version(lg) and _str(owner, "on") == _str(lg, "event"):
                # E9a (manifest leavesGraveyard): judged whole, the zone taken out before the fields are checked
                if _kind(v) != "Object" or any(_str(v, f) != _str(lg, f) for f in ("of", "zone", "controller")) \
                        or not all(x in ("of", "zone", "controller") or _has(_get(lg, "optional"), x) for x in v) \
                        or not _flag(owner, "oneOrMore") or _prop(owner, "orOn") is not _MISSING:
                    self._bad("Unimplemented")
                else:
                    self._selector({x: y for x, y in v.items() if x != "zone"}, pos)
                return
            if pos == "triggerSource" and zr is not None and self._zr_self_or_commander(v, zr):
                return
            if pos == "target" and kind is not None and _str(owner, "node") == "moveZone" and zr is not None:
                zk = self._zr_target_kind(v, kind, owner, zr)
                if zk is not None:
                    self.last_word = self._zr_word(v, zr) if zk == "word" else None
                    return
            for key in ("perOpponentTarget", "playerSacrifice"):   # E9b: exactly that target object, whole
                whole = _prop(self.V, key)
                if pos == "target" and kind is not None and whole is not _MISSING and self._in_version(whole) \
                        and _has(_get(whole, "kinds"), kind) and _str(owner, "node") == _str(whole, "node") \
                        and _canon(v) == _canon(_get(whole, "target")):
                    self.last_word = None
                    return
            w, ok = self._selector(v, pos)
            # 0.3.21: a selector slot whose `implemented` list is empty is defined but not implemented
            # (cost modifier amounts, part 2).
            if ok and isinstance(impl, list) and len(impl) == 0:
                self._bad("Unimplemented")
                return
            # 0.3.53 (triggerListTarget, attachTriggerObject, qualifiedTarget, activatedGroups).
            if ok and self._e7a_target(v, owner, name, pos, kind, w):
                return
            # 0.3.35 (C# alsoTarget, triggerTarget.implementsAlso): the node's other slot holds the chosen target
            # when the named slot is {self: true}; it needs no word and sets none.
            if ok and self._also_target(v, name, kind, owner):
                return
            if ok and pos == "target" and kind is not None and self._destroy_group(v, _str(owner, "node"), kind):   # E9b
                self.last_word = "group"
                return
            # Batch 7b (manifest v06.removeKeywordGroup): "[group] lose [keywords]".
            rkg = _prop(self.V, "removeKeywordGroup")
            if ok and pos == "target" and kind is not None and rkg is not _MISSING and _str(owner, "node") == "removeKeyword" \
                    and self._since(_get(rkg, "since")) and _has(_get(rkg, "kinds"), kind) and _str(v, "of") == "permanent" \
                    and _str(v, "mode") == "each" and all(_has(_get(rkg, "fields"), k) for k in v):
                return
            # 0.3.37 (C# GroupTarget; manifest v06.triggerGroups, B1): a triggered effect's group target needs no word.
            if ok and pos == "target" and kind == "triggered" and self._group_target(v, owner):
                return
            # 0.3.51 (manifest v06.spellGroups): a spell's group target; its list word is spellGroups.word.
            if ok and pos == "target" and kind == "spell" and self._spell_group(v, _str(owner, "node")):
                self.last_word = _get(_get(self.V, "spellGroups"), "word")
                return
            # 0.3.37 (manifest v06.triggerTargetAny): a chosen target of any controller for the listed nodes.
            if ok and w is None and pos == "target" and kind == "triggered" and self._trigger_target_any(v, owner):
                return
            # 0.3.38 (manifest v06.eachTarget / randomTarget): damage to each [selector], a [selector] chosen at random.
            if ok and pos == "target" and kind is not None and self._mode_target(v, owner, kind):
                return
            # 0.3.42 (manifest v06.combatTarget): an attacking / blocking creature chosen as a target of these nodes.
            if ok and pos == "target" and kind is not None and self._combat_target(v, owner, kind):
                return
            # 0.3.42 (manifest v06.triggerTarget.graveyardCard): a triggered node's chosen card in your graveyard.
            if ok and pos == "target" and kind == "triggered" and self._graveyard_card(v, owner):
                return
            # 0.3.42 (manifest v06.grantAffected): a grantAbility static's affected subtype selector.
            if ok and w is None and pos == "staticAffected" and self._legend_group(owner, v):   # D104
                return
            if ok and w is None and pos == "staticAffected" and self._grant_affected(v, owner):
                return
            # 0.3.42 (manifest v06.playerAffected): a rule static's affected "you" for the listed nodes.
            if ok and w is None and pos == "staticAffected" and self._player_affected(v, owner):
                return
            # 0.3.45 (manifest v06.filteredAffected): a modifyPT / grantKeyword / grantAbility static's filtered group.
            if ok and w is None and pos == "staticAffected" and self._filtered_affected(v, owner):
                return
            # 0.3.46 (manifest v06.playerOrPlaneswalker): a dealsDamage recipient "a player or planeswalker".
            if ok and w is None and pos == "damageRecipient" and self._player_or_planeswalker(v, pos):
                return
            ams = _prop(self.V, "amountSource")   # E9b: dealsDamage's "a source [you / an opponent] control(s)"
            amount_source = (pos == "triggerSource" and ams is not _MISSING and self._in_version(ams)
                             and _str(owner, "on") == _str(ams, "event") and _prop(owner, "amountAtLeast") is not _MISSING
                             and _str(v, "of") == _str(ams, "of") and all(_has(_get(ams, "fields"), x) for x in v))
            if ok and w is None and not amount_source and not self._watcher(v, pos) and not self._trigger_target(v, pos, kind) \
                    and pos in ("target", "staticAffected", "triggerSource", "attachment", "damageRecipient",
                                "effectSource"):
                self._bad("Unimplemented")
            # 0.3.6 (C# T1): the chosen target is the slot at selector POSITION `target`, not the field
            # named `target` (`attach` names its chosen target `to`), so activatedTargets.attach is read.
            if ok and w is not None and pos == "target" and kind is not None:
                self.last_word = w
        elif typ == "amount":
            self._amount(v, spec, mn)
        elif typ == "condition":
            p = _str(spec, "position")
            self._condition(v, cond_pos if p == "nested" else p)
        elif typ == "conditions":
            if _kind(v) != "Array":
                self._bad("Structure")
            else:
                for e in v:
                    self._condition(e, cond_pos)
        elif typ == "costs":
            self._costs(v, kind)
        elif typ == "additionalCosts":
            self._additional_costs(v)   # 0.3.48 (manifest v06.spellAdditionalCosts)
        elif typ == "effects":
            self._effects(v, kind, owner)
        elif typ == "results":
            keep = self.last_word       # 0.3.51 (manifest v06.diceResults)
            self._dice_results(v, kind, owner)
            self.last_word = keep
        elif typ == "abilities":
            # 0.3.27 (manifest type "abilities"): a token's own abilities, judged as a card's.
            if _kind(v) != "Array":
                self._bad("Structure")
            else:
                keep = self.last_word
                for ab in v:
                    self._ability(ab, 0)
                self.last_word = keep
                self._constraints("card", owner)   # 0.3.55: the token loads like a card (equip needs Equipment)
        elif typ == "ability":
            # 0.3.36 (manifest type "ability", static grantAbility; COMPILER_README "Engine 0.3.36"): one whole activated
            # or triggered ability, judged as a card's (C# case "ability" since 0.3.37, C1). The compiler is stricter
            # than the reference: a mana ability or a hand ability inside it is Unimplemented (C4).
            if _kind(v) != "Object":
                self._bad("Structure")
            else:
                k = _str(v, "kind")
                effects = _prop(v, "effects")
                mana = _kind(effects) == "Array" and any(_str(e, "node") == "addMana" for e in effects
                                                         if _kind(e) == "Object")
                # 0.3.42 (manifest v06.grantedKeywordAbility): a keyword ability in `keywords` from `since`.
                gka = _prop(self.V, "grantedKeywordAbility")
                gkw = (k == "keyword" and gka is not _MISSING and self._in_version(gka)
                       and _has(_prop(gka, "keywords"), _str(v, "keyword")))
                if gkw:
                    gksv = _prop(_prop(gka, "keywordsSince"), _str(v, "keyword"))   # E9a
                    gkw = gksv is _MISSING or self._since(gksv)
                if gkw and _str(v, "keyword") == "equip":   # E9a: only for [Equipment] you control
                    gst = _prop(_prop(owner, "affected"), "subtypes")
                    if not (_kind(gst) == "Array" and _get(gka, "equipNeedsAffectedSubtype") in gst):
                        self._bad("Unimplemented")
                        return
                if gkw and _prop(v, "costModifier") is not _MISSING:   # D112: not on a granted equip
                    self._bad("Unimplemented")
                    return
                # 0.3.42 (manifest v06.grantedManaAbility): a granted activated ability whose every effect adds mana
                # (605.1a) from `since`. The compiler stays stricter than the reference otherwise: an activated ability
                # that mixes mana and other effects is still Unimplemented (C4).
                gma = _prop(self.V, "grantedManaAbility")
                all_mana = (k == "activated" and _kind(effects) == "Array" and len(effects) > 0
                            and all(_str(e, "node") == "addMana" for e in effects))
                mana_ok = all_mana and gma is not _MISSING and self._in_version(gma)
                if (not gkw and k not in ("activated", "triggered")) or (mana and not mana_ok) \
                        or _str(v, "zone") == "hand":
                    self._bad("Unimplemented")
                keep = self.last_word
                self._ability(v, 1)
                if self._written_out_equip(v):
                    self._bad("Unimplemented")
                self.last_word = keep
        else:
            self._bad("Structure")

    # ------------------------------------------------------------ selector
    def _mode_target(self, v, owner, kind) -> bool:
        """0.3.38 (C# ModeTarget; manifest `v06.eachTarget` / `randomTarget`): ``v`` is that spec's selector (of, mode,
        fields) on one of its nodes for this ability kind, from its `since`."""
        node = _str(owner, "node")
        for key in ("eachTarget", "randomTarget", "chosenObjects"):  # 0.3.48: chosenObjects (608.2c), its `destinations` too
            sp = _prop(self.V, key)
            if sp is _MISSING or not self._in_version(sp) or node is None:
                continue
            kinds = _prop(_get(sp, "nodes"), node)
            if kinds is _MISSING or not _has(kinds, kind):
                continue
            dests = _prop(sp, "destinations")
            if dests is not _MISSING and not (_str(owner, "destination") is not None and _has(dests, _str(owner, "destination"))):
                continue
            if _str(v, "of") == _str(sp, "of") and _str(v, "mode") == _str(sp, "mode") \
                    and all(_has(_get(sp, "fields"), x) for x in v):
                return True
        return False

    def _combat_target(self, v, owner, kind) -> bool:
        """0.3.42 (C# CombatTarget; manifest `v06.combatTarget`, 506.4): of, mode and types as given, fields among
        `fields`, and exactly one more field: `state` of `states` values, or `anyOf` of at least two members, each
        ``{state: [one of states]}``."""
        ct = _prop(self.V, "combatTarget")
        node = _str(owner, "node")
        if ct is _MISSING or not self._in_version(ct) or node is None or _kind(v) != "Object":
            return False
        kinds = _prop(_get(ct, "nodes"), node)
        if kinds is _MISSING or not _has(kinds, kind):
            return False
        if _str(v, "of") != _str(ct, "of") or _str(v, "mode") != _str(ct, "mode") \
                or not all(_has(_get(ct, "fields"), x) for x in v):
            return False
        if "types" not in v or _canon(v["types"]) != _canon(_get(ct, "types")):
            return False
        states = _get(ct, "states")
        st, an = "state" in v, "anyOf" in v
        if st == an:
            return False
        if st:
            sv = v["state"]
            return isinstance(sv, list) and len(sv) > 0 and all(isinstance(x, str) and _has(states, x) for x in sv)
        av = v["anyOf"]
        return isinstance(av, list) and len(av) >= 2 and all(
            isinstance(m, dict) and len(m) == 1 and isinstance(m.get("state"), list) and len(m["state"]) == 1
            and isinstance(m["state"][0], str) and _has(states, m["state"][0]) for m in av)

    def _attach_then_reflexive(self, effects, kind) -> bool:
        """0.3.42 (C# AttachThenReflexive; manifest `v06.attachThenReflexive`, 603.12): the whole two-effect shape:
        attach target permanents (of, mode, controller as given, fields among `fields`, a quantity of a listed kind with
        n absent or at least 1) to a triggerTarget-shaped `to`, then a reflexive node whose `when` is a listed key with
        exactly `atLeast`, whose ability is one damage with the given source and amount and a target with of, mode,
        fields as given and exactly that quantity."""
        m = _prop(self.V, "attachThenReflexive")
        if m is _MISSING or not self._in_version(m) or not _has(_get(m, "kinds"), kind):
            return False
        if not isinstance(effects, list) or len(effects) != 2:
            return False

        def only(o, *ks):
            return isinstance(o, dict) and len(o) == len(ks) and all(k in o for k in ks)

        def str_list(o, k):
            a = o.get(k, _MISSING)
            return a is _MISSING or (isinstance(a, list) and len(a) > 0 and all(isinstance(x, str) for x in a))

        at, rf = effects
        if not only(at, "node", "attachment", "to") or _str(at, "node") != "attach":
            return False
        ms, am = _get(m, "attachment"), at["attachment"]
        if not isinstance(am, dict) or _str(am, "of") != _str(ms, "of") or _str(am, "mode") != _str(ms, "mode") \
                or _str(am, "controller") != _str(ms, "controller") \
                or not all(_has(_get(ms, "fields"), x) for x in am) or not str_list(am, "subtypes") \
                or not str_list(am, "types"):
            return False
        aq = am.get("quantity", _MISSING)
        if not isinstance(aq, dict) or not isinstance(aq.get("kind"), str) or not _has(_get(ms, "quantity"), aq["kind"]) \
                or any(x not in ("kind", "n") for x in aq):
            return False
        if "n" in aq and not (_is_int32(aq["n"]) and aq["n"] >= 1):
            return False
        if _str(m, "to") != "triggerTarget" or not self._trigger_target_shape(at["to"], _get(self.V, "triggerTarget")):
            return False
        if not only(rf, "node", "when", "ability") or _str(rf, "node") != "reflexive":
            return False
        wh = rf["when"]
        if not isinstance(wh, dict) or len(wh) != 1:
            return False
        (wk, wv), = wh.items()
        if not _has(_get(m, "when"), wk) or not only(wv, "atLeast") or _canon(wv["atLeast"]) != _canon(_get(m, "atLeast")):
            return False
        ab = rf["ability"]
        if not only(ab, "effects") or not isinstance(ab["effects"], list) or len(ab["effects"]) != 1:
            return False
        d, ds = ab["effects"][0], _get(m, "damage")
        if not only(d, "node", "source", "amount", "target") or _str(d, "node") != "damage":
            return False
        if _canon(d["source"]) != _canon(_get(ds, "source")) or _canon(d["amount"]) != _canon(_get(ds, "amount")):
            return False
        t, ts = d["target"], _get(ds, "target")
        return (isinstance(t, dict) and _str(t, "of") == _str(ts, "of") and _str(t, "mode") == _str(ts, "mode")
                and all(_has(_get(ts, "fields"), x) for x in t) and str_list(t, "subtypes") and str_list(t, "types")
                and "quantity" in t and _canon(t["quantity"]) == _canon(_get(ts, "quantity")))

    def _grant_affected(self, v, owner) -> bool:
        """0.3.42 (C# GrantAffected; manifest `v06.grantAffected`): a grantAbility static's `affected` selector: of, mode
        and controller as given, fields among `fields`, every `required` field present (subtypes: a non-empty array of
        strings)."""
        ga = _prop(self.V, "grantAffected")
        st = _str(owner, "static")
        if ga is _MISSING or not self._in_version(ga) or st is None or not _has(_get(ga, "nodes"), st) \
                or _kind(v) != "Object":
            return False
        if _str(v, "of") != _str(ga, "of") or _str(v, "mode") != _str(ga, "mode") \
                or _str(v, "controller") != _str(ga, "controller"):
            return False
        if not all(_has(_get(ga, "fields"), x) for x in v) or not all(r in v for r in _get(ga, "required")):
            return False
        su = v.get("subtypes")
        return isinstance(su, list) and len(su) > 0 and all(isinstance(x, str) for x in su)

    def _player_affected(self, v, owner) -> bool:
        """0.3.42 (manifest `v06.playerAffected`): a rule static's affected "you": exactly of + controller as given, for
        the listed nodes."""
        pa = _prop(self.V, "playerAffected")
        st = _str(owner, "static")
        return (pa is not _MISSING and self._in_version(pa) and st is not None and _has(_get(pa, "nodes"), st)
                and _kind(v) == "Object" and _str(v, "of") == _str(pa, "of")
                and _str(v, "controller") == _str(pa, "controller") and all(_has(_get(pa, "fields"), x) for x in v))

    def _filtered_affected(self, v, owner) -> bool:
        """0.3.45 (manifest `v06.filteredAffected`): a modifyPT / grantKeyword / grantAbility static's group "other Samurai
        creatures you control": of and mode as given, only `fields`, at least one of `requiredOneOf` non-empty; no word."""
        fa = _prop(self.V, "filteredAffected")
        st = _str(owner, "static")
        return (fa is not _MISSING and self._in_version(fa) and st is not None and _has(_get(fa, "nodes"), st)
                and _kind(v) == "Object" and _str(v, "of") == _str(fa, "of") and _str(v, "mode") == _str(fa, "mode")
                and all(_has(_get(fa, "fields"), x)
                        or (_prop(_prop(fa, "fieldsSince"), x) is not _MISSING
                            and self._since(_prop(_prop(fa, "fieldsSince"), x))) for x in v)
                and any(_kind(_prop(v, r)) == "Array" and len(_prop(v, r)) > 0 for r in _get(fa, "requiredOneOf"))
                and ("sharesWithHost" not in v or _has(_get(fa, "hostNodes"), st))     # D103
                and ("state" not in v or (_has(_get(fa, "stateNodes"), st) and _kind(v["state"]) == "Array"
                                          and len(v["state"]) == 1 and isinstance(v["state"][0], str)
                                          and _has(_get(fa, "states"), v["state"][0]))))     # D97

    def _implemented_since(self, spec, value) -> bool:
        since = _prop(_prop(spec, "implementedSince"), value)
        return since is not _MISSING and self._since(since)

    def _self_or_another(self, v, pos, owner):
        """0.3.55 (manifest `v06.selfOrAnother`): exactly {self: true} and a watcher source with other: true, on the
        listed events alone. Returns that other member, or None."""
        soa = _prop(self.V, "selfOrAnother")
        if (pos != "triggerSource" or soa is _MISSING or not self._in_version(soa)
                or not _has(_get(soa, "events"), _str(owner, "on") or "") or _prop(owner, "orOn") is not _MISSING
                or _kind(v) != "Object" or len(v) != 1):
            return None
        som = _prop(v, "anyOf")
        if _kind(som) != "Array" or len(som) != 2:
            return None
        if sum(1 for m in som if _kind(m) == "Object" and len(m) == 1 and _flag(m, "self")) != 1:
            return None
        if not any(_kind(m) == "Object" and _str(m, "of") == "permanent" and _flag(m, "other")
                   and all(_has(_get(soa, "fields"), x) for x in m) for m in som):
            return None
        return next(m for m in som if _flag(m, "other"))

    def _player_or_planeswalker(self, v, pos) -> bool:
        """0.3.46 (manifest `v06.playerOrPlaneswalker`): a dealsDamage recipient "a player or planeswalker", exactly that
        selector."""
        pp = _prop(self.V, "playerOrPlaneswalker")
        return (pp is not _MISSING and self._in_version(pp) and _str(pp, "position") == pos
                and _same(v, _get(pp, "selector")))

    def _graveyard_card(self, v, owner) -> bool:
        """0.3.42 (C# GraveyardCard; manifest `v06.triggerTarget.graveyardCard`): of, mode, controller and zone as
        given, fields among `fields`, on a listed node, from `since`."""
        g = _prop(_prop(self.V, "triggerTarget"), "graveyardCard")
        node = _str(owner, "node")
        if g is _MISSING or not self._in_version(g) or node is None or not _has(_get(g, "nodes"), node) \
                or _kind(v) != "Object":
            return False
        if any(_str(v, k) != _str(g, k) for k in ("of", "mode", "controller", "zone")):
            return False
        return all(_has(_get(g, "fields"), x) for x in v)

    def _chosen_entry(self, e, field, position, sel) -> None:
        """0.3.38 (C# ChosenEntry; manifest `v06.selector.chosen`): a `{"chosen": kind}` list entry: Vocabulary before
        `since`, Structure when it isn't exactly that, Parameter for a kind the field doesn't hold, Unimplemented outside
        `positions`."""
        ch = _prop(_get(self.V, "selector"), "chosen")
        if ch is _MISSING or not self._in_version(ch):
            self._bad("Vocabulary")
            return
        if len(e) != 1 or not isinstance(_prop(e, "chosen"), str):
            self._bad("Structure")
            return
        want = _prop(_get(ch, "fields"), field)
        if want is _MISSING or want != e["chosen"]:
            self._bad("Parameter")
            return
        since = _prop(_prop(ch, "positionsSince"), position)   # batch 7b
        if since is not _MISSING and self._since(since) \
                and (position != "triggerSource" or _str(sel, "of") == _str(ch, "triggerSourceOf")):
            return
        if not _has(_get(ch, "positions"), position):
            self._bad("Unimplemented")

    # ------------------------------------------------------------ modes (C# Modes)
    def _cast_ways(self, c) -> bool:
        """D101 (manifest `v06.castWays`): a spell with `overload` or `flashback` is judged as the card without it, and an
        overloaded one once more with "each" for "target". False: neither, or an older file."""
        w = _prop(self.V, "castWays")
        if w is _MISSING or not self._in_version(w) or _kind(c) != "Object":
            return False
        sp = _prop(c, "spell")
        if sp is _MISSING or _kind(sp) != "Object":
            return False
        has = [f for f in _get(w, "fields") if f in sp]
        if not has:
            return False
        if len(has) > _get(w, "perCard") or any(f in sp for f in _get(w, "notBeside")) \
                or "{X}" in (_str(c, "manaCost") or ""):
            self._bad("Unimplemented")
            return True
        ty = _prop(c, "types")
        if not (ty is not _MISSING and _kind(ty) == "Array"
                and any(isinstance(t, str) and _has(_get(w, "types"), t) for t in ty)):
            self._bad("Structure")
            return True

        def mana(v):
            if not isinstance(v, str):
                return "Structure"
            return None if re.search(_str(w, "manaPattern"), v) else "Unimplemented"

        def copied():
            o = copy.deepcopy(c)
            del o["spell"][has[0]]
            return o

        judged = [(copied(), False)]
        cost = sp[has[0]]
        if has[0] == "overload":
            why = mana(cost)
            if why:
                self._bad(why)
                return True
            how, o, n = _get(w, "overloaded"), copied(), 0
            fx = o["spell"].get("effects")
            for e in fx if isinstance(fx, list) else []:
                t = e.get("target") if isinstance(e, dict) else None
                if isinstance(t, dict) and t.get(_str(how, "without")) is None and t.get("mode") == _str(how, "was"):
                    t["mode"] = _str(how, "mode")
                    n += 1
            if n == 0:
                self._bad("Unimplemented")
                return True
            o["spell"]["targets"] = _str(how, "targets")
            judged.append((o, True))
        else:
            rule = _get(w, "tap")
            if _kind(cost) != "Object" or len(cost) != 1:
                self._bad("Structure")
                return True
            (name, value), = cost.items()

            def words(v, ok) -> bool:
                return isinstance(v, list) and len(v) > 0 and all(isinstance(x, str) and ok(x) for x in v)

            def fits(f, v) -> bool:
                if f in ("of", "controller"):
                    return True
                if f == "types":
                    return words(v, lambda x: _has(_get(self.M, "cardTypes"), x))
                if f == "colors":
                    return words(v, lambda x: len(x) == 1 and x in "WUBRG")
                return words(v, lambda x: len(x) > 0)

            kw = _prop(c, "keywords")
            tap = name == "tap" and _kind(value) == "Object" and _str(value, "of") == _str(rule, "of") \
                and _str(value, "controller") == _str(rule, "controller") \
                and all(_has(_get(rule, "fields"), f) and fits(f, v) for f, v in value.items()) \
                and not (kw is not _MISSING and _kind(kw) == "Array"
                         and any(isinstance(k, str) and _has(_get(rule, "notKeywords"), k) for k in kw))
            if not (name == "mana" and mana(value) is None) and not tap:
                self._bad("Unimplemented")
                return True
        for card, mode in judged:
            one = ManifestOracle(self.M)
            one.dsl, one.details, one.as_mode, one.bad = self.dsl, self.details, mode, []
            one.last_word = None
            if (mode or not one._modes(card)) and not one._dfc(card):
                one._card(card)
            one._x_amounts(card)
            self.bad += one.bad
        return True

    def _modes(self, c) -> bool:
        """Manifest `v06.modes`: a card with `modes` on its spell or one activated ability, or a spell with `gift`, is
        judged as one ordinary card for each mode. False: neither, or an older file."""
        mm = _prop(self.V, "modes")
        if mm is _MISSING or not self._in_version(mm) or _kind(c) != "Object":
            return False
        sp = _prop(c, "spell")
        is_spell = sp is not _MISSING and _kind(sp) == "Object"
        has_gift = is_spell and "gift" in sp
        hosts = [("spell", -1, sp)] if is_spell and "modes" in sp else []
        abs_ = _prop(c, "abilities")
        if abs_ is not _MISSING and _kind(abs_) == "Array":
            hosts += [(_str(a, "kind") or "", i, a) for i, a in enumerate(abs_) if _kind(a) == "Object" and "modes" in a]

        def conditions(v):
            if _kind(v) == "Array":
                return [x for e in v for x in conditions(e)]
            if _kind(v) != "Object":
                return []
            return [x for k, e in v.items() for x in ([e] if k == "condition" and isinstance(e, str) else conditions(e))]

        promised = is_spell and _str(mm, "giftCondition") in conditions(sp)
        if not hosts and not has_gift and not promised:
            return False
        if not has_gift and promised:
            self._bad("Constraint")
            return True
        if has_gift and _str(sp, "gift") is None:
            self._bad("Structure")
            return True
        if has_gift and not _has(_get(mm, "gifts"), _str(sp, "gift")):
            self._bad("Unimplemented")
            return True
        if len(hosts) > _get(mm, "perCard"):
            self._bad("Unimplemented")
            return True

        def fresh():
            o = copy.deepcopy(c)
            if is_spell:
                o["spell"].pop("gift", None)
            return o

        cards = []
        if not hosts:
            cards.append(fresh())
        else:
            kind, at, host = hosts[0]
            if not _has(_get(mm, "kinds"), kind):
                self._bad("Unimplemented" if kind == "triggered" else "Structure")
                return True

            def known(o, fields) -> bool:
                for f in o:
                    if _prop(_get(mm, "refused"), f) is not _MISSING:
                        self._bad("Unimplemented")
                        return False
                    if not _has(fields, f):
                        self._bad("Structure")
                        return False
                return True

            if (any(not _has(_get(mm, "besideSpellModes"), f) for f in host) if kind == "spell" else "effects" in host):
                self._bad("Structure")
                return True
            ms = host["modes"]
            if _kind(ms) != "Object":
                self._bad("Structure")
                return True
            if not known(ms, _get(mm, "fields")):
                return True
            listed = _prop(ms, "list")
            if listed is _MISSING or _kind(listed) != "Array" or len(listed) < 2:
                self._bad("Structure")
                return True

            def n(o, f):
                v = _prop(o, f)
                return v if v is not _MISSING and _is_int32(v) else 0

            least, most, count = n(ms, "least"), n(ms, "most"), len(listed)
            if least < 1 or most < least or most > count:
                self._bad("Parameter")
                return True
            mi = _prop(ms, "mostIf")
            higher = mi is not _MISSING
            if higher:
                if _kind(mi) != "Object" or any(f not in ("most", "if") for f in mi) or n(mi, "most") <= most \
                        or n(mi, "most") > count:
                    self._bad("Parameter")
                    return True
                cond = _prop(mi, "if")
                if cond is _MISSING or _kind(cond) != "Object" or len(cond) != 1 or _str(cond, "condition") is None \
                        or not _has(_get(mm, "mostIfConditions"), _str(cond, "condition")):
                    self._bad("Unimplemented")
                    return True
            if kind == "activated" and (least != 1 or most != _get(mm, "activatedLeastMost") or higher):
                self._bad("Unimplemented")
                return True
            for m in listed:
                if _kind(m) != "Object":
                    self._bad("Structure")
                    return True
                if not known(m, _get(mm, kind + "ModeFields")):
                    return True
                if "name" in m and not isinstance(m["name"], str):
                    self._bad("Structure")
                    return True
                o = fresh()
                h = o["spell"] if kind == "spell" else o["abilities"][at]
                del h["modes"]
                for f in ("targets", "effects"):
                    if f in m:
                        h[f] = copy.deepcopy(m[f])
                cards.append(o)
        found: list[str] = []
        for card in cards:
            one = ManifestOracle(self.M)
            one.dsl, one.details, one.as_mode = self.dsl, self.details, True
            if not one._dfc(card):
                one._card(card)
            one._x_amounts(card)
            found += one.bad
        self.bad += found
        return True

    @staticmethod
    def _plain_x(v) -> bool:
        return isinstance(v, dict) and len(v) == 1 and v.get("kind") == "x"

    def _x_amounts(self, card) -> None:
        """D96 (manifest `xAmounts`, 107.3i-m): the amount kind x stands only in the spell of a card, or in an activated
        ability, whose own cost has {X}; what `ownCosts` names never shares it."""
        xa = _prop(self.V, "xAmounts")
        if xa is _MISSING or not self._in_version(xa):
            return
        sym = _str(xa, "symbol")

        def has_x(v, chosen) -> bool:
            if _kind(v) == "Array":
                return any(has_x(e, chosen) for e in v)
            if _kind(v) != "Object":
                return False
            if not chosen and _str(v, "kind") == _str(xa, "kind"):
                return True
            return any(has_x(x, chosen and not _has(_get(xa, "ownCosts"), k)) for k, x in v.items())

        cc = _prop(xa, "countersCost")     # D102: "remove X counters" chooses X too
        cc = cc if cc is not _MISSING and self._in_version(cc) else None

        def counters(k) -> bool:
            if cc is None or _str(k, "cost") != _str(cc, "cost"):
                return False
            n = _prop(k, _str(cc, "field"))
            return n is not _MISSING and self._plain_x(n)

        def pays(costs) -> bool:
            return costs is not _MISSING and _kind(costs) == "Array" \
                and any(sym in (_str(k, "amount") or "") or counters(k) for k in costs)

        pm = _prop(xa, "payment")          # D103 (107.3f): "you may pay {X}" as a triggered ability resolves

        def payment(a) -> bool:
            if pm is _MISSING or not self._in_version(pm) or _str(a, "kind") != _str(pm, "kind"):
                return False
            fx = _prop(a, "effects")
            return _kind(fx) == "Array" and any(
                _str(e, "node") == _str(pm, "node") and sym in (_str(e, _str(pm, "field")) or "") for e in fx)

        def face(c) -> bool:
            if _kind(c) == "Array":
                return any(face(e) for e in c)
            if _kind(c) != "Object":
                return False
            for k, v in c.items():
                if k == "spell":
                    hit = has_x(v, sym in (_str(c, "manaCost") or ""))
                elif k == "abilities" and _kind(v) == "Array":
                    hit = any(has_x(a, (_str(a, "kind") == "activated" and pays(_prop(a, "costs"))) or payment(a)) for a in v)
                elif _has(_get(xa, "faces"), k):
                    hit = face(v)
                else:
                    hit = has_x(v, False)
                if hit:
                    return True
            return False

        def elsewhere(v) -> bool:
            if _kind(v) == "Array":
                return any(elsewhere(e) for e in v)
            return _kind(v) == "Object" and (
                (pays(_prop(v, "costs")) and _str(v, "kind") != _str(xa, "symbolInCostsOf"))
                or any(elsewhere(x) for x in v.values()))

        if elsewhere(card) or face(card):
            self._bad("Unimplemented")

    def _replacement_fields(self, a) -> None:
        """Manifest `v06.replacementFields`: the fields a replacement ability takes, at each level."""
        for level, fields in (_prop(self.V, "replacementFields") or {}).items() \
                if _prop(self.V, "replacementFields") is not _MISSING else []:
            at = a if level == "ability" else _prop(a, level)
            if at is not _MISSING and _kind(at) == "Object" and any(not _has(fields, f) for f in at):
                self._bad("Structure")

    def _chosen_words(self, c, spec) -> bool:
        """D99 (manifest entryReplacements.chooseWord): one word choice, `ifChosen` on the card's own abilities of
        `kinds` with an offered word, every word used."""
        if _kind(c) != "Object":
            return True
        field = _str(spec, "field")

        def deep(x) -> int:
            if _kind(x) == "Array":
                return sum(deep(e) for e in x)
            if _kind(x) == "Object":
                return sum((k == field) + deep(v) for k, v in x.items())
            return 0

        ab = _prop(c, "abilities")
        own = [a for a in ab if _kind(a) == "Object"] if ab is not _MISSING and _kind(ab) == "Array" else []
        offers = [a for a in own if _str(a, "kind") == "replacement" and _kind(_prop(a, "instead")) == "Object"
                  and _str(a["instead"], "node") == "choose" and _str(a["instead"], "choose") == _str(spec, "choose")]
        gated = [a for a in own if field in a]
        if len(offers) > _get(spec, "maxPerCard") or len(gated) != deep(c) \
                or any(not _has(_get(spec, "kinds"), _str(a, "kind") or "") for a in gated):
            return False
        if not offers:
            return not gated
        words = _prop(offers[0]["instead"], "options")
        if words is _MISSING or _kind(words) != "Array" or len(words) < 2 \
                or any(not isinstance(w, str) or _is_white(w) for w in words) or len(set(words)) != len(words):
            return False
        return all(_str(a, field) in words for a in gated) and all(any(_str(a, field) == w for a in gated) for w in words)

    def _enchant(self, c) -> None:
        """D98 (manifest `v06.enchant`): an Aura and its one enchant ability."""
        spec = _prop(self.V, "enchant")
        if spec is _MISSING or not self._in_version(spec) or _kind(c) != "Object":
            return
        word, field, sub = _str(spec, "keyword"), _str(spec, "field"), _str(spec, "subtype")

        def has_in(o, key, x) -> bool:
            listed = _prop(o, key)
            return listed is not _MISSING and _kind(listed) == "Array" and x in [e for e in listed if isinstance(e, str)]

        everywhere = 0

        def walk(x) -> None:
            nonlocal everywhere
            if _kind(x) == "Array":
                for e in x:
                    walk(e)
            if _kind(x) != "Object":
                return
            if _str(x, "kind") == "keyword":
                it = _str(x, "keyword") == word
                everywhere += it
                if (field in x) != it:
                    self._bad("Slot")
                if it and any(f in x for f in _get(spec, "withoutFields")):
                    self._bad("Slot")
            for name, key in _get(spec, "notMadeBy").items():
                if (_str(x, "node") == name or _str(x, "static") == name) and has_in(x, key, sub):
                    self._bad("Unimplemented")
            for v in x.values():
                walk(v)

        walk(c)
        own = self._own_enchants(c, word)
        if _flag(spec, "ownAbilitiesOnly") and everywhere != len(own):
            self._bad("Unimplemented")
        aura = has_in(c, "types", _str(spec, "type")) and has_in(c, "subtypes", sub)
        if aura != bool(own):
            self._bad("Constraint")
        if len(own) > _get(spec, "maxPerCard"):
            self._bad("Unimplemented")
        if not aura:
            return
        if any(has_in(c, "types", x) for x in _get(spec, "notWithTypes")):
            self._bad("Unimplemented")
        if _str(c, "layout") is not None and _has(_get(spec, "notWithLayouts"), _str(c, "layout")):
            self._bad("Unimplemented")
        htc = _get(spec, "hostTypesChange")
        for e in own:
            sel = _prop(e, field)
            if sel is not _MISSING and _kind(sel) == "Object":
                if _str(sel, "of") != _str(spec, "of"):
                    self._bad("Unimplemented")
                if not has_in(sel, "types", _str(htc, "needsType")) and any(
                        _str(a, "static") == _str(htc, "static") and _str(_prop(a, "affected"), "relation") == "host"
                        for a in c["abilities"]):
                    self._bad("Unimplemented")

    @staticmethod
    def _own_enchants(c, word) -> list:
        abs_ = _prop(c, "abilities")
        if abs_ is _MISSING or _kind(abs_) != "Array":
            return []
        return [a for a in abs_ if _str(a, "kind") == "keyword" and _str(a, "keyword") == word]

    def _delayed_shape(self, e, spec) -> bool:
        """D99 (manifest delayedAfterExile): the delayed ability, exactly in its one shape."""
        def only(o, *names) -> bool:
            return _kind(o) == "Object" and sorted(o) == sorted(names)

        fx = _get(spec, "effect")
        ft = _get(fx, "target")
        if not only(e, "node", "at", "ability") or not only(e["ability"], "effects"):
            return False
        listed = e["ability"]["effects"]
        if _kind(listed) != "Array" or len(listed) != 1 or not only(listed[0], "node", "amount", "target") \
                or _str(listed[0], "node") != _str(fx, "node"):
            return False
        am, to = listed[0]["amount"], listed[0]["target"]
        return (only(am, "kind", "times") and _str(am, "kind") == _str(fx, "amountKind") and _is_int32(am["times"])
                and am["times"] >= 1 and only(to, *ft) and all(_str(to, k) == v for k, v in ft.items()))

    def _x_ok(self, text: str, where: str) -> bool:
        """D96 (manifest `manaPatternX`): {X} is read here (`where`), from its `since`."""
        x = _prop(self.V, "manaPatternX")
        return x is not _MISSING and self._in_version(x) and _has(_get(x, "where"), where) \
            and re.search(_get(x, "pattern"), text) is not None

    def _x_read(self) -> bool:
        x = _prop(self.V, "manaPatternX")
        return x is not _MISSING and self._in_version(x)

    def _dfc(self, c) -> bool:
        """0.3.38 (C# Dfc; manifest `v06.dfc`, since 0.27): a dfc card's shape, then each face judged as a card. False:
        not a dfc card here."""
        spec = _prop(self.V, "dfc")
        if spec is _MISSING or not self._in_version(spec) or _kind(c) != "Object" or _str(c, "layout") != _str(spec, "layout"):
            return False
        if any(not _has(_get(spec, "cardFields"), k) for k in c) \
                or any(_prop(c, r) is _MISSING for r in _get(spec, "required")) \
                or _str(c, "id") is None or _str(c, "oracleId") is None:
            self._bad("Structure")
            return True
        faces = c["faces"]
        ens = _prop(self.V, "enchant")                               # D98
        if ens is not _MISSING and self._in_version(ens) and _has(_get(ens, "notWithLayouts"), _str(spec, "layout")) \
                and _kind(faces) == "Array" and any(self._own_enchants(f, _str(ens, "keyword")) for f in faces):
            self._bad("Unimplemented")
        sgs = self._on("sagas")                                      # D118
        if sgs is not None and not _flag(sgs, "dfcFace") and _kind(faces) == "Array" and any(
                _kind(_prop(f, "subtypes")) == "Array"
                and any(isinstance(s, str) and self._norm_sub(s) == _str(sgs, "subtype") for s in f["subtypes"])
                or _kind(_prop(f, "abilities")) == "Array"
                and any(_str(a, "kind") == _str(sgs, "kind") for a in f["abilities"])
                for f in faces if _kind(f) == "Object"):
            self._bad("Unimplemented")
        pws = self._on("planeswalkers")                              # D107
        if pws is not None and not _flag(pws, "dfcFace") and _kind(faces) == "Array" and any(
                _kind(_prop(f, "types")) == "Array" and _has(f["types"], _str(pws, "type")) for f in faces
                if _kind(f) == "Object" and _prop(f, "types") is not _MISSING):
            self._bad("Unimplemented")
        if _kind(faces) != "Array" or len(faces) != _get(spec, "faces") or any(_kind(f) != "Object" for f in faces):
            self._bad("Structure")
            return True
        if any(_prop(f, k) is not _MISSING for f in faces for k in _get(spec, "faceForbidden")):
            self._bad("Structure")
            return True
        if _get(spec, "backManaCost") is False and _prop(faces[1], "manaCost") is not _MISSING:
            self._bad("Structure")
            return True
        front, back = copy.deepcopy(faces[0]), copy.deepcopy(faces[1])
        front["id"], front["oracleId"] = c["id"], c["oracleId"]
        if _prop(c, "colorIdentity") is not _MISSING:
            front["colorIdentity"] = copy.deepcopy(c["colorIdentity"])
        sfx = str(_get(spec, "backIdSuffix"))
        back["id"], back["oracleId"], back["manaCost"] = c["id"] + sfx, c["oracleId"] + sfx, ""
        for face in (front, back):
            self._card(face)
        return True

    def _entry_rules(self, a) -> None:
        """0.3.38 (C# EntryRules; manifest `entryReplacements`): an entersBattlefield replacement before `since` is
        Unimplemented, and so is each batch 3 part before its own MINOR (nodesSince, scopesSince, unlessConditionsSince,
        optionalCost.since); the other scope takes `otherScopeNodes` only, and optionalCost takes its `kinds` (a `defined`
        kind is Unimplemented, any other Vocabulary)."""
        er = _prop(self.M, "entryReplacements")
        r = _prop(a, "replaces")
        if er is _MISSING or _kind(r) != "Object" or _str(r, "event") != _str(er, "event"):
            return

        def within(spec, key) -> bool:
            sv = _prop(spec, key)
            return sv is _MISSING or int(str(sv).split(".")[1]) <= self._minor

        if not within(er, "since"):
            self._bad("Unimplemented")
            return
        scope = _str(r, "scope") or "self"
        ins = _prop(a, "instead")
        node = (_str(ins, "node") or "") if _kind(ins) == "Object" else ""
        if not _has(_get(er, "scopes"), scope):
            self._bad("Vocabulary")
        elif _prop(er, "scopesSince") is not _MISSING and not within(er["scopesSince"], scope):
            self._bad("Unimplemented")
        if not _has(_get(er, "nodes"), node):
            self._bad("Vocabulary")
        elif _prop(er, "nodesSince") is not _MISSING and not within(er["nodesSince"], node):
            self._bad("Unimplemented")
        osn = _prop(er, "otherScopeNodes")
        if scope == "other" and osn is not _MISSING and not _has(osn, node):
            self._bad("Unimplemented")
        u = _prop(a, "unless")
        uc = _str(u, "condition") if _kind(u) == "Object" else None
        ucs = _prop(er, "unlessConditionsSince")
        if uc is not None and ucs is not _MISSING and not within(ucs, uc):
            self._bad("Unimplemented")
        oc, ocs = _prop(a, "optionalCost"), _prop(er, "optionalCost")
        if oc is not _MISSING and ocs is not _MISSING:
            k = _str(oc, "kind") if _kind(oc) == "Object" else None
            if not within(ocs, "since"):
                self._bad("Unimplemented")
            elif k is None or not _has(_get(ocs, "kinds"), k):
                self._bad("Unimplemented" if k is not None and _has(_get(ocs, "defined"), k) else "Vocabulary")
            elif not _has(_get(ocs, "nodes"), node):
                self._bad("Unimplemented")

    def _watcher(self, v, pos) -> bool:
        """0.3.7 (C# E1): at ``triggerSource`` a selector of the watched kind (``v06.watcherSource.of``) that uses
        only ``v06.watcherSource.fields`` needs no shorthand word. A manifest without the key has no watchers."""
        ws = _prop(self.V, "watcherSource")
        if pos != "triggerSource" or ws is _MISSING or _kind(v) != "Object":
            return False
        of = _prop(v, "of")
        fs = _prop(ws, "fieldsSince")
        watcher = isinstance(of, str) and of == _str(ws, "of") and all(
            _has(_get(ws, "fields"), k)
            or (_prop(fs, k) is not _MISSING and int(str(_prop(fs, k)).split(".")[1]) <= self._minor)  # 0.3.37
            for k in v)
        # 0.3.37 (manifest v06.castSource): castSpell's source, a selector over the spell (of, fields, since).
        cs = _prop(self.V, "castSource")
        if not watcher and cs is not _MISSING and int(str(_str(cs, "since")).split(".")[1]) <= self._minor:
            watcher = _str(v, "of") == _str(cs, "of") and all(_has(_get(cs, "fields"), k) for k in v)
        return watcher

    def _value_later(self, spec, value) -> bool:
        """0.3.37: ``valuesSince[value]`` names a later MINOR than this file's."""
        vs = _prop(_prop(spec, "valuesSince"), value) if isinstance(value, str) else _MISSING
        return vs is not _MISSING and int(str(vs).split(".")[1]) > self._minor

    def _group_target(self, v, owner) -> bool:
        """0.3.37 (C# GroupTarget; manifest v06.triggerGroups): ``v`` is a group target of ``owner``'s node (of, mode,
        fields, the node's MINOR)."""
        g = _prop(self.V, "triggerGroups")
        node = _str(owner, "node")
        if g is _MISSING or node is None or _kind(v) != "Object":
            return False
        since = _prop(_get(g, "nodes"), node)
        if since is _MISSING or int(str(since).split(".")[1]) > self._minor:
            return False
        return _str(v, "of") == _str(g, "of") and _str(v, "mode") == _str(g, "mode") \
            and all(_has(_get(g, "fields"), k) for k in v)

    def _trigger_target_any(self, v, owner) -> bool:
        """0.3.37 (manifest v06.triggerTargetAny): a chosen target of any controller for the listed nodes."""
        tta = _prop(self.V, "triggerTargetAny")
        if tta is _MISSING or _kind(v) != "Object" or int(str(_str(tta, "since")).split(".")[1]) > self._minor:
            return False
        node, of = _str(owner, "node"), _str(v, "of")
        return (node is not None and _has(_get(tta, "nodes"), node) and of is not None and _has(_get(tta, "of"), of)
                and _str(v, "mode") == _str(tta, "mode") and all(_has(_get(tta, "fields"), k) for k in v))

    def _declared_sequence(self, effects) -> bool:
        """0.3.37 (C# DeclaredSequence; manifest v06.triggerEffectSequences): the effects' nodes, in order, are a
        declared sequence from this MINOR on."""
        seqs = _prop(self.V, "triggerEffectSequences")
        if seqs is _MISSING:
            return False
        nodes = [_str(e, "node") for e in effects]
        return any(int(str(_str(q, "since")).split(".")[1]) <= self._minor and list(_get(q, "effects")) == nodes
                   for q in seqs)

    def _trigger_target_shape(self, v, tt) -> bool:
        """0.3.28 (C# TriggerTargetShape): a selector of v06.triggerTarget's shape: ``of``, ``mode`` and ``controller``
        as given, and only the listed fields."""
        if _kind(v) != "Object":
            return False
        return all(isinstance(_prop(v, k), str) and _prop(v, k) == _str(tt, k) for k in ("of", "mode", "controller")) \
            and all(_has(_get(tt, "fields"), k) for k in v)

    def _also_target(self, v, name, kind, owner) -> bool:
        """0.3.35 (C# alsoTarget): in a kind ``v06.triggerTarget`` lists, slot ``name`` of effect ``owner`` is
        ``triggerTarget.implementsAlso[node].slot``, holds a selector of triggerTarget's shape, and every slot its
        ``with`` names holds exactly that value (``AlsoSlot``). A manifest without the key has none."""
        tt = _prop(self.V, "triggerTarget")
        if tt is _MISSING or kind is None or not _has(_get(tt, "kinds"), kind):
            return False
        return (int(str(_str(tt, "since")).split(".")[1]) <= self._minor and self._trigger_target_shape(v, tt)
                and _also_slot(owner, name, tt))

    def _trigger_target(self, v, pos, kind) -> bool:
        """0.3.28 (C#): a triggered ability's chosen target needs no word (``v06.triggerTarget``: positions, kinds,
        ``since``, shape). A manifest without the key has none."""
        tt = _prop(self.V, "triggerTarget")
        if tt is _MISSING or kind is None:
            return False
        return (_has(_get(tt, "positions"), pos) and _has(_get(tt, "kinds"), kind)
                and int(str(_str(tt, "since")).split(".")[1]) <= self._minor
                and self._trigger_target_shape(v, tt))

    def _selector(self, s, position):
        if _kind(s) != "Object":
            self._bad("Structure")
            return None, False
        before = len(self.bad)
        fields = _get(_get(self.V, "selector"), "fields")
        for name, val in s.items():
            f = _prop(fields, name)
            if f is _MISSING or not self._in_version(f):       # 0.3.7: a selector field with `since` (token, 0.9)
                self._bad("Vocabulary")
                continue
            # 0.3.28: selector.fields.<f>.positionsSince: a position the field joined at a later MINOR is Position before it.
            psv = _prop(_prop(f, "positionsSince"), position)
            if (not _has(_get(f, "positions"), position)
                    or (psv is not _MISSING and int(str(psv).split(".")[1]) > self._minor)):
                self._bad("Position")
                continue
            t = _str(f, "type")
            subs = _str(f, "valuesFrom") == "subtypes"
            if subs:
                vset = [str(x) for x in self._subtypes]
            else:
                vs = _prop(f, "values")
                vset = list(vs) if isinstance(vs, list) else None
            if t == "bool":
                if not isinstance(val, bool):
                    self._bad("Structure")
            elif t == "string":
                if not isinstance(val, str):
                    self._bad("Structure")
                elif _is_white(val):
                    self._bad("Parameter")
            elif t == "enum":
                if not isinstance(val, str):
                    self._bad("Structure")
                else:
                    if vset is None:
                        raise OracleManifestError(f"selector enum {name!r} has no values")
                    if val not in vset or self._value_later(f, val):  # 0.3.37: valuesSince
                        self._bad("Vocabulary")
            elif t == "selector":  # 0.3.37 (selector.fields.<f>.sub.position): a nested selector
                self._nested_sel(val, _get(_get(f, "sub"), "position")[0])
            elif t == "selectors":
                if _kind(val) != "Array" or len(val) < 2:
                    self._bad("Structure")
                    continue
                for e in val:
                    self._nested_sel(e, _get(_get(f, "sub"), "position")[0])
                for e in val:     # D110: `colorless`, over spells only
                    for m in (e if _kind(e) == "Object" else ()):
                        at = _prop(_prop(_prop(fields, m), "sub"), "inAnyOfAt")
                        if at is not _MISSING and not _has(at, position):
                            self._bad("Unimplemented")
                ist = _prop(_prop(_prop(fields, "stats"), "sub"), "inAnyOfStat")   # D113: no mana value of spells
                if ist is not _MISSING:
                    for e in val:
                        st = _prop(e, "stats") if _kind(e) == "Object" else _MISSING
                        if _kind(st) == "Array" and any(_str(x, "stat") == "manaValue" and not _has(ist, "manaValue")
                                                        for x in st):
                            self._bad("Unimplemented")
            elif t == "enumlist":
                if _kind(val) != "Array":
                    self._bad("Structure")
                    continue
                if len(val) == 0:
                    self._bad("Parameter")
                for e in val:
                    if _kind(e) == "Object" and _prop(e, "chosen") is not _MISSING:
                        self._chosen_entry(e, name, position, s)   # 0.3.38
                    elif not isinstance(e, str):
                        self._bad("Structure")
                    else:
                        if vset is None:
                            raise OracleManifestError(f"selector enumlist {name!r} has no values")
                        if (self._norm_sub(e) if subs else e) not in vset or self._value_later(f, e):  # 0.3.37
                            self._bad("Vocabulary")
            elif t == "stats":
                if _kind(val) != "Array":
                    self._bad("Structure")
                    continue
                if len(val) == 0:
                    self._bad("Parameter")
                sub = _get(f, "sub")
                for e in val:
                    if _kind(e) != "Object":
                        self._bad("Structure")
                        continue
                    for q in e:
                        if q not in ("stat", "op", "value"):
                            self._bad("Structure")
                    self._sub_enum(e, "stat", _get(sub, "stat"))
                    self._sub_enum(e, "op", _get(sub, "op"))
                    if not _is_int32(_prop(e, "value")):
                        self._bad("Structure")
            elif t == "quantity":
                if _kind(val) != "Object":
                    self._bad("Structure")
                    continue
                for q in val:
                    if q not in ("kind", "n"):
                        self._bad("Structure")
                self._sub_enum(val, "kind", _get(_get(f, "sub"), "kind"))
                nn = _prop(val, "n")
                if nn is not _MISSING:
                    if not _is_int32(nn):
                        self._bad("Structure")
                    elif nn < 1:
                        self._bad("Parameter")
        # 0.3.37 (selector.nestedPositions): a nested selector needs neither `of` nor `self`.
        nested = _has(_prop(_get(self.V, "selector"), "nestedPositions"), position)
        if not nested and _prop(s, "of") is _MISSING and _prop(s, "self") is _MISSING:
            self._bad("Structure")
        if len(self.bad) != before:
            return None, False
        self._constraints("selector", s)
        if len(self.bad) != before:
            return None, False
        w = self.word_of.get(position, {}).get(_canon(s))
        if w is None:
            return None, True
        # 0.3.47 (manifest v06.targetWordsSince): a word from a later MINOR is no word before it.
        tws = _prop(_prop(self.V, "targetWordsSince"), w)
        return (None if tws is not _MISSING and int(str(tws).split(".")[1]) > self._minor else w), True

    def _nested_sel(self, v, position) -> None:
        if _kind(v) != "Object" or len(v) == 0:
            self._bad("Structure")
            return
        self._selector(v, position)

    def _sub_enum(self, o, n, values) -> None:
        v = _str(o, n)
        if v is None:
            self._bad("Structure")
        elif not _has(values, v):
            self._bad("Vocabulary")

    # ------------------------------------------------------------ amount / costs / conditions
    def _amount(self, v, spec, mn) -> None:
        if _kind(v) == "Number":
            if not _is_int32(v):
                self._bad("Structure")
            elif mn is not None and v < mn:
                self._bad("Parameter")
            return
        if _kind(v) != "Object":
            self._bad("Structure")
            return
        aos = _prop(spec, "amountObjectSince")            # 0.3.25: a slot that takes an amount object from a MINOR
        if aos is not _MISSING and int(str(aos).split(".")[1]) > self._minor:
            self._bad("Structure")
            return
        k = _str(v, "kind")
        if k is None:
            self._bad("Structure")
            return
        kind = _prop(_get(_get(self.V, "amount"), "kinds"), k)
        if kind is _MISSING or not self._in_version(kind):
            self._bad("Vocabulary")
            return
        if not _has(_get(kind, "positions"), _str(spec, "position")):
            self._bad("Position")
            return
        ps = _prop(kind, "params")
        self._fields(v, ps if ps is not _MISSING else {}, "amount", None, v, "kind")
        nv = _prop(v, "n")
        if k == "fixed" and _is_int32(nv) and mn is not None and nv < mn:
            self._bad("Parameter")
        # 0.3.25 (manifest kinds[k].countFields/countOf): a counted kind's selector `of` and fields (others Unimplemented).
        cf = _prop(kind, "countFields")
        sel = _prop(v, "of")
        if cf is not _MISSING and sel is not _MISSING and _kind(sel) == "Object":
            if _str(sel, "of") != _str(kind, "countOf"):
                self._bad("Unimplemented")
            known = _get(_get(self.V, "selector"), "fields")
            more = _prop(_get(self.V, "amount"), "effectCountFieldsSince")   # D99: only as an effect is applied
            for pname in sel:
                mfs = _MISSING if more is _MISSING else _prop(more, pname)
                if not _has(cf, pname) and not (_str(spec, "position") == "effect" and mfs is not _MISSING
                                                and self._since(mfs)) and _prop(known, pname) is not _MISSING:
                    self._bad("Unimplemented")
        # 0.3.25: `supportedSince` turns a defined kind on from that MINOR; `implementedPositions` limits where.
        ss = _prop(kind, "supportedSince")
        supported = _flag(kind, "supported") or (ss is not _MISSING and int(str(ss).split(".")[1]) <= self._minor)
        if not supported:
            self._bad("Unimplemented")
        else:
            ip = _prop(kind, "implementedPositions")
            ips = _prop(_prop(kind, "implementedPositionsSince"), _str(spec, "position"))   # 0.3.45
            if ip is not _MISSING and not _has(ip, _str(spec, "position")) \
                    and not (ips is not _MISSING and int(str(ips).split(".")[1]) <= self._minor):
                self._bad("Unimplemented")

    def _computed_amounts(self, kind, effects, has_target) -> None:
        """0.3.25 (manifest `v06.amount.computedSlots`, `computedOwners`): a computed amount (kind not `fixed`) only
        in those slots of those owners (else Unimplemented); `statOf` `of: target` needs a targeted effect or spell
        targets (else Constraint)."""
        am = _get(self.V, "amount")
        slots_by_node = _prop(am, "computedSlots")
        if slots_by_node is _MISSING:
            return
        for e in effects:
            node = _str(e, "node")
            en = _prop(_get(self.V, "effects"), node) if node is not None else _MISSING
            if en is _MISSING:
                continue
            slots = _get(en, "slots")
            for sname in sorted(slots, key=lambda s: s.encode("utf-16-be")):
                sl = slots[sname]
                if _str(sl, "type") != "amount":
                    continue
                v = _prop(e, sname)
                if v is _MISSING or _kind(v) != "Object":
                    continue
                k = _str(v, "kind")
                if k is None or k == "fixed":
                    continue
                kd = _prop(_get(am, "kinds"), k)
                if kd is _MISSING or not self._in_version(kd):
                    continue
                kss = _prop(kd, "supportedSince")
                if not (_flag(kd, "supported") or (kss is not _MISSING and int(str(kss).split(".")[1]) <= self._minor)):
                    continue            # only a kind this file's MINOR implements (an earlier file keeps its verdict)
                sls = _prop(slots_by_node, node)
                if not _has(_get(am, "computedOwners"), kind) or sls is _MISSING or not _has(sls, sname):
                    self._bad("Unimplemented")
                elif k == "statOf" and _str(v, "of") == "target" and not has_target:
                    self._bad("Constraint")

    def _costs(self, v, kind) -> None:
        if _kind(v) != "Array":
            self._bad("Structure")
            return
        spec = _get(_get(self.V, "abilityKinds"), kind)
        cost_kinds = _get(_get(self.V, "costs"), "kinds")
        n, all_impl, seen = 0, True, set()
        for c in v:
            n += 1
            if _kind(c) != "Object":
                self._bad("Structure")
                all_impl = False
                continue
            cn = _str(c, "cost")
            if cn is None:
                self._bad("Structure")
                all_impl = False
                continue
            ck = _prop(cost_kinds, cn)
            if ck is _MISSING or not self._in_version(ck):
                self._bad("Vocabulary")
                all_impl = False
                continue
            cpos = "activated" if kind == "keyword" else kind
            slot_costs = _get(spec, "costs")
            if not _has(_get(ck, "positions"), cpos) or (len(slot_costs) > 0 and not _has(slot_costs, cn)):
                self._bad("Slot")
                all_impl = False
                continue
            before = len(self.bad)
            self._fields(c, _get(ck, "params"), "cost", None, c, "cost")
            cs = _prop(c, "selector")
            zrc = self._zr_on()
            if len(_get(ck, "objectScope")) > 0 and _kind(cs) == "Object" \
                    and len(self.bad) == before and _canon(cs) != '{"self":true}' \
                    and not (cn == "sacrifice" and kind == "activated" and zrc is not None
                             and self._zr_sacrifice_chosen(cs, zrc)):   # 0.3.49: "Sacrifice a land"
                self._bad("Constraint")
            if not _has(_get(spec, "costsImplemented"), cn):
                all_impl = False
            first = cn not in seen
            seen.add(cn)
            if not first and _prop(spec, "implementedCostsMax") is not _MISSING:
                all_impl = False
        if n == 0:
            self._bad("Structure")
        else:
            mx = _prop(spec, "implementedCostsMax")
            too_many = n > mx if mx is not _MISSING else n != _get(spec, "implementedCosts")
            if not all_impl or too_many:
                self._bad("Unimplemented")

    def _condition(self, v, pos) -> None:
        if _kind(v) != "Object":
            self._bad("Structure")
            return
        cn = _str(v, "condition")
        if cn is None:
            self._bad("Structure")
            return
        kind = _prop(_get(_get(self.V, "conditions"), "kinds"), cn)
        if kind is _MISSING or not self._in_version(kind):  # 0.3.36: a kind's `since`
            self._bad("Vocabulary")
            return

        # 0.3.36: positionsSince / supportedSince / anySelectorSince are per-position MINORs.
        def at_pos(key):
            m = _prop(kind, key)
            if pos is None or _kind(m) != "Object":
                return False
            mv = _prop(m, pos)
            return mv is not _MISSING and int(str(mv).split(".")[1]) <= self._minor

        ps = _prop(kind, "positionsSince")
        pos_later = (pos is not None and _kind(ps) == "Object" and _prop(ps, pos) is not _MISSING
                     and not at_pos("positionsSince"))
        if pos is not None and (not _has(_get(kind, "positions"), pos) or pos_later):
            self._bad("Position")
            return
        before = len(self.bad)
        self._fields(v, _get(kind, "params"), "condition", pos, v, "condition")
        if not _flag(kind, "supported") and not at_pos("supportedSince"):
            self._bad("Unimplemented")
            return
        if len(self.bad) == before and not self._condition_shape(cn, v):   # D119
            self._bad("Unimplemented")
            return
        if cn == "controls" and len(self.bad) == before:
            al = _prop(v, "atLeast")
            at_least = al is _MISSING or (_is_int32(al) and al == 1) or at_pos("atLeastSince")  # 0.3.37
            sel = _prop(v, "selector")
            shape = _kind(sel) == "Object" and len(sel) == 2 \
                and _str(sel, "of") == "permanent" and _str(sel, "definition") is not None
            shape = shape or (_kind(sel) == "Object" and at_pos("anySelectorSince"))
            if not at_least or not shape:
                self._bad("Unimplemented")

    # ------------------------------------------------------------ E10: whole effect lists and event references
    def _ability_shape(self, v, kind, owner) -> bool:
        sh = _prop(self.V, "abilityShapes")
        return sh is not _MISSING and any(
            self._in_version(s) and _str(s, "kind") == kind
            and (kind != "spell" or _str(s, "targets") == (_str(owner, "targets") or "none"))
            and (self.as_mode or not _flag(s, "modeOnly")) and self._fits(_get(s, "effects"), v, v)
            for s in _get(sh, "shapes"))

    def _fits(self, p, v, whole) -> bool:
        """C# Fits: exactly the same fields, arrays element by element, a "$..." string by the token's meaning."""
        if isinstance(p, str) and p.startswith("$"):
            five = ("W", "U", "B", "R", "G")

            def number(least):
                return _is_int32(v) and v >= least

            def strings():
                ok = _kind(v) == "Array" and len(v) > 0 and all(isinstance(x, str) for x in v)
                return list(v) if ok else None

            def is_x() -> bool:
                return _kind(v) == "Object" and _str(v, "kind") == "x" and all(
                    f == "kind" or (f in ("plus", "times") and _is_int32(x) and x >= 1) for f, x in v.items())

            def listed_in(x, key) -> bool:
                return all(_has(_get(self.M, key), e) for e in x)

            def str_list(x) -> bool:
                return _kind(x) == "Array" and len(x) > 0 and all(isinstance(e, str) for e in x)

            if p == "$x":
                return is_x()
            if p == "$amount":
                return number(1) or is_x()
            if p == "$cardFilters":
                return _kind(v) == "Array" and len(v) > 0 and all(
                    _str(f, "of") == "card" and len(f) >= 2 and all(
                        k == "of" or (str_list(x) and ((k == "types" and listed_in(x, "cardTypes"))
                                                       or (k == "subtypes" and all(e for e in x))))
                        for k, x in f.items()) for f in v)
            if p == "$damageEachAnyOf":
                any_ = _prop(v, "anyOf")
                return _str(v, "of") == "permanent" and _str(v, "mode") == "each" and len(v) == 3 \
                    and any_ is not _MISSING and _kind(any_) == "Array" and len(any_) >= 2 and all(
                        _kind(m) == "Object" and m and all(str_list(x) and (
                            (k == "types" and all(e == "Planeswalker" or _has(_get(self.M, "cardTypes"), e) for e in x))
                            or (k == "subtypes" and all(e for e in x))
                            or (k in ("keywords", "notKeywords") and listed_in(x, "keywords")))
                            for k, x in m.items()) for m in any_)
            if p == "$damageEach":
                return _kind(v) == "Object" and self._mode_target(v, {"node": "damage"}, "spell") \
                    and _str(v, "mode") == "each" and not any(_kind(x) == "Array" and not x for x in v.values())
            if p == "$graveyardCard":
                return _str(v, "of") == "card" and _str(v, "zone") == "graveyard" and _str(v, "mode") == "target" and all(
                    f in ("of", "zone", "mode") or (f == "controller" and x in ("you", "opponent"))
                    or (f == "types" and str_list(x) and listed_in(x, "cardTypes")) for f, x in v.items())
            def plain_keyword(k) -> bool:
                own = _prop(self.M, "ownKeywords")
                return _has(_get(self.M, "keywords"), k) and not (own is not _MISSING and _has(own, k)) \
                    and ":" not in k and k not in ("ward", "protection", "landwalk")

            if p == "$keyword":
                return isinstance(v, str) and plain_keyword(v)
            if p == "$keywords":
                ks = strings()
                return ks is not None and len(set(ks)) == len(ks) and all(plain_keyword(k) for k in ks)
            if p == "$creatureTypes":     # D106
                # DECLARED DEVIATION: the CR 205.3m creature-type table is inside the engine, not in the manifest, so any
                # subtype passes here; the pinned checker (the judge of support) refuses one that is no creature type.
                ts = strings()
                return ts is not None and len(set(ts)) == len(ts) and all(
                    _has(self._subtypes, self._norm_sub(t)) for t in ts)
            if p == "$cardTypes":     # D108
                ts = strings()
                return ts is not None and len(set(ts)) == len(ts) and all(
                    t not in ("Instant", "Sorcery") and (t == "Planeswalker" or _has(_get(self.M, "cardTypes"), t))
                    for t in ts)
            if p == "$name":
                return isinstance(v, str) and v.strip() != ""
            if p == "$copied":     # D104
                return _canon(v) == '{"self":true}' or (_str(v, "of") == "permanent" and len(v) == 2
                                                       and (_str(v, "relation") == "host"
                                                            or _str(v, "ref") == "triggerObject"))
            if p == "$mana":
                return isinstance(v, str) and re.search(
                    _get(_get(self.V, "resolutionPayment"), "pattern"), v) is not None
            if p == "$leaves":
                return v in ("sacrifice", "exile")
            if p == "$n":
                return number(1)
            if p == "$nat":
                return number(0)
            if p == "$die":
                return number(2)
            if p == "$generic":
                return number(1) or (_kind(v) == "Object" and len(v) == 3 and _str(v, "kind") == "statOf"
                                     and _str(v, "of") == "source"
                                     and _str(v, "stat") in ("power", "toughness", "manaValue"))
            if p == "$color":
                return isinstance(v, str) and v in five
            if p == "$colors":
                cs = strings()
                return cs is not None and all(c == "C" or c in five for c in cs)
            if p == "$otherColors":
                cs = strings()
                return cs is not None and all(c in five for c in cs) and len(set(cs)) == len(cs)
            if p == "$counter":
                return isinstance(v, str) and (v == "p1p1" or self._named_counter(v) is True)
            if p == "$yourPermanents":
                return self._own_permanents(v)
            if p == "$namedCounter":
                return isinstance(v, str) and self._named_counter(v) is True
            if p == "$mixColors":                                # D102
                cs = strings()
                return cs is not None and len(cs) >= 2 and all(c in five for c in cs) and len(set(cs)) == len(cs)
            if p == "$mixAmount":
                return number(1) or self._mix_amount(v)
            if p == "$spendOnly":
                if _kind(v) != "Object":
                    return False
                words = ("types", "anyTypes", "subtypes", "anySubtypes")
                cast = _prop(v, "cast")
                return cast is not _MISSING and self._only_of(cast, "spell", words) and all(
                    f == "cast" or (f == "activate" and self._only_of(x, "permanent", words)) for f, x in v.items())
            if p == "$counterRows":
                return self._counter_rows(v, whole[0])
            if p == "$retargetRows":     # D116
                return _retarget_rows(v)
            if p == "$permanentCardInGraveyard":     # D119
                return _permanent_card_in_graveyard(v)
            return False
        if _kind(p) != _kind(v):
            return False
        if _kind(p) == "Object":
            return len(p) == len(v) and all(f in v and self._fits(p[f], v[f], whole) for f in p)
        if _kind(p) == "Array":
            return len(p) == len(v) and all(self._fits(a, b, whole) for a, b in zip(p, v))
        return _canon(p) == _canon(v)

    def _only_of(self, v, of, fields) -> bool:
        """$spendOnly's selectors: only these words, each a non-empty array of names (card types: of the manifest's)."""
        return _str(v, "of") == of and all(
            f == "of" or (f in fields and _kind(x) == "Array" and x and all(
                isinstance(t, str) and (t != "" if f.endswith("ubtypes") else _has(_get(self.M, "cardTypes"), t))
                for t in x)) for f, x in v.items())

    def _mix_amount(self, v) -> bool:
        kind = _str(v, "kind")
        if kind == "x":
            return all(f == "kind" or (f in ("plus", "times") and _is_int32(x) and x >= 1) for f, x in v.items())
        of = _prop(v, "of")
        if kind == "count":
            return len(v) == 2 and of is not _MISSING and self._own_permanents(of)
        if kind != "total" or len(v) != 3 or _str(v, "stat") not in ("power", "toughness", "manaValue") \
                or of is _MISSING or _str(of, "of") != "permanent":
            return False
        for f, x in of.items():
            strs = _kind(x) == "Array" and all(isinstance(t, str) for t in x)
            ok = f == "of" or (f == "types" and strs and all(_has(_get(self.M, "cardTypes"), t) for t in x)) \
                or (f == "subtypes" and strs and all(x)) or (f == "controller" and x in ("you", "opponent")) \
                or (f == "attacking" and x is True)
            if not ok:
                return False
        return True

    def _own_permanents(self, v) -> bool:
        if _str(v, "of") != "permanent" or _str(v, "controller") != "you":
            return False
        for name, val in v.items():
            if name in ("of", "controller"):
                continue
            if name == "types":
                if not (_kind(val) == "Array" and val and all(isinstance(t, str) for t in val)
                        and all(_has(_get(self.M, "cardTypes"), t) for t in val)):
                    return False
            elif name == "subtypes":
                if not (_kind(val) == "Array" and val and all(
                        x != "" if isinstance(x, str) else
                        _kind(x) == "Object" and len(x) == 1 and _str(x, "chosen") == "creatureType" for x in val)):
                    return False
            else:
                return False
        return True

    def _counter_rows(self, v, roll) -> bool:
        sides = _prop(roll, "sides")
        if _kind(v) != "Array" or not v or sides is _MISSING or not (_is_int32(sides) and sides >= 2):
            return False
        nxt = 1
        for i, r in enumerate(v):
            if _kind(r) != "Object" or any(f not in ("min", "max", "effects") for f in r):
                return False
            mn = _prop(r, "min")
            if mn is _MISSING or not (_is_int32(mn) and nxt <= mn <= sides):
                return False
            to, mx = sides, _prop(r, "max")
            if mx is not _MISSING:
                if not (_is_int32(mx) and mn <= mx <= sides):
                    return False
                to = mx
            elif i != len(v) - 1:
                return False
            nxt = to + 1
            ef = _prop(r, "effects")
            if _kind(ef) != "Array" or len(ef) != 1 or _kind(ef[0]) != "Object" or len(ef[0]) != 4:
                return False
            e = ef[0]
            k, n, tg = _str(e, "kind"), _prop(e, "count"), _prop(e, "target")
            if _str(e, "node") != "addCounters" or k is None or not (k == "p1p1" or self._named_counter(k) is True) \
                    or n is _MISSING or not (_is_int32(n) and n >= 1) or tg is _MISSING or _canon(tg) != '{"self":true}':
                return False
        return True

    def _event_references(self, effects, kind, owner) -> None:
        """"that much" and "it" (and "that player") only where the trigger's event supplies them, in every version."""
        er = _prop(self.V, "eventReferences")
        if er is _MISSING:
            return
        found = set()

        def walk(x):
            if _kind(x) == "Array":
                for y in x:
                    walk(y)
            if _kind(x) != "Object":
                return
            if _str(x, "kind") == "eventAmount":
                found.add("much")
            if _str(x, "player") == "triggerPlayer":
                found.add("payer")
            if _str(x, "ref") == "triggerObject" or (self._minor >= 30 and _str(x, "kind") == "statOf"
                                                     and _str(x, "of") == "triggerObject"):
                found.add("it")
            for name, val in x.items():
                if name != "ability":
                    walk(val)

        walk(effects)
        if not found:
            return
        if kind != "triggered":
            self._bad("Constraint")
            return
        tr = _prop(owner, "trigger")
        on = _str(tr, "on") if tr is not _MISSING else None
        if on is None:
            return
        events = [on]
        or_on = _prop(tr, "orOn")
        if _kind(or_on) == "Array":
            events += [x for x in or_on if isinstance(x, str)]
        src = _prop(tr, "source")
        other = _prop(tr, "partner") is not _MISSING or (_kind(src) == "Object" and _prop(src, "self") is _MISSING)
        pe = _prop(er, "playerEvents")
        if "payer" in found and any(pe is _MISSING or not _has(pe, x) for x in events):
            self._bad("Constraint")
            return
        if ("much" in found and any(not _has(_get(er, "amountEvents"), x) for x in events)) or (
                "it" in found and (not other or any(not _has(_get(er, "objectEvents"), x) for x in events))):
            self._bad("Constraint")

    # ------------------------------------------------------------ effects
    def _effects(self, v, kind, owner) -> None:
        self._event_references(v, kind, owner)
        if _kind(v) != "Array":
            self._bad("Structure")
            return
        M, V = self.M, self.V
        ak = _get(_get(V, "abilityKinds"), kind)
        count = len(v)
        if count == 0:
            self._bad("Structure")
            return
        if self._ability_shape(v, kind, owner):   # E10 (manifest abilityShapes): judged whole
            return
        tam = _prop(V, "triggerAddManaNot")
        if kind == "triggered" and tam is not _MISSING \
                and any(_str(e, "node") == "addMana" and any(_has(tam, f) for f in e) for e in v):
            self._bad("Unimplemented")   # E10
        cte = _prop(V, "counterThenExile")   # E9b: whole, of exactly that trigger
        if cte is not _MISSING and self._in_version(cte) and _has(_get(cte, "kinds"), kind) \
                and _canon(v) == _canon(_get(cte, "effects")):
            tr = _prop(owner, "trigger")
            if tr is _MISSING or _canon(tr) != _canon(_get(cte, "trigger")):
                self._bad("Unimplemented")
            return
        if self._attach_then_reflexive(v, kind):  # 0.3.42 (manifest v06.attachThenReflexive): the pair is checked whole
            return
        imax = _prop(ak, "implementedEffectsMax")
        # 0.3.46 (manifest v06.effectLists): a spell's or triggered ability's list, each effect a listed node.word (checked per
        # effect below, with the spell targets its word needs); the count rules give way to the list's.
        el = _prop(V, "effectLists")
        lshapes = _prop(_prop(el, "shapes"), kind) if el is not _MISSING and self._in_version(el) else _MISSING
        # 0.3.51 (v0.35, E6b): lengths by MINOR (lengthsSince), and a one-effect spell of a `singles` shape is a list of one.
        is_list = lshapes is not _MISSING and (2 <= count <= self._list_max_at(el)
                                               or (count == 1 and ((self.as_mode and kind == "spell")
                                                                   or self._list_single(el, kind, v[0]))))
        lss = _prop(el, "shapesSince") if el is not _MISSING else _MISSING

        def l_shape(key) -> bool:
            if lshapes is _MISSING or not _has(lshapes, key):
                return False
            sv = _prop(lss, f"{kind}:{key}")   # 0.3.56: a per-kind entry wins
            sv = _prop(lss, key) if sv is _MISSING else sv
            return not (sv is not _MISSING and int(str(sv).split(".")[1]) > self._minor)

        true_list = is_list and all(
            _kind(x) == "Object" and _str(x, "node") is not None
            and self._effect_word(_str(x, "node"), x, kind) is not None
            and l_shape(f"{_str(x, 'node')}.{self._effect_word(_str(x, 'node'), x, kind)}") for x in v)
        if self.as_mode and kind == "spell" and not true_list:
            self._bad("Unimplemented")
            return
        tlm = self._on("triggerListTarget")     # one chosen target in a list (maxPerList)
        if true_list and kind == "triggered" and tlm is not None and sum(
                1 for x in v if self._effect_word(_str(x, "node"), x, kind) == _str(tlm, "word")) > _get(tlm, "maxPerList"):
            self._bad("Unimplemented")
        index = 0
        shared_seen: set = set()
        after_table = False
        list_words: list = []
        if is_list:
            pass
        elif count > _get(ak, "maxEffects"):
            self._bad("Constraint")
        elif (count > imax if imax is not _MISSING else count != _get(ak, "implementedEffects")) \
                and not (kind == "triggered" and self._declared_sequence(v)):  # 0.3.37: v06.triggerEffectSequences
            self._bad("Unimplemented")
        targeted = 0
        has_target = False
        saw_optional = False
        spell_targets = _str(owner, "targets")
        for e in v:
            if _kind(e) != "Object":
                self._bad("Structure")
                continue
            node = _str(e, "node")
            if node is None:
                self._bad("Structure")
                continue
            en = _prop(_get(V, "effects"), node)
            if en is _MISSING or not self._in_version(en):
                self._bad("Vocabulary")
                continue
            # 0.3.26 (manifest abilityKinds.<kind>.effectsSince): a node legal in this kind from a later MINOR is Slot before it.
            esv = _prop(_prop(ak, "effectsSince"), node)
            if (not _has(_get(ak, "effects"), node)
                    or (esv is not _MISSING and int(str(esv).split(".")[1]) > self._minor)):
                self._bad("Slot")
                continue
            if self._put_back(e, node, kind):   # 0.3.56 (E8b)
                continue
            before = len(self.bad)
            self.last_word = None
            self._fields(e, _get(en, "slots"), kind, None, e, "node")
            # 0.3.53 (manifest v06.triggerListTarget): the ability's one chosen target; in a list its word is `word`.
            ce = self._chosen_target(e, node) if kind == "triggered" and len(self.bad) == before else None
            if ce is not None:
                tl = _get(V, "triggerListTarget")
                if is_list:
                    self.last_word = _str(tl, "word") if self._trigger_list_target_ok(e, node, ce, tl) else None
                if is_list or _has(_get(tl, "singleNodes"), node):
                    has_target = True
            if kind == "spell" and is_list and node == "search" and self._e7a_on():
                self.last_word = _str(e, "library")                  # 0.3.53 (effectLists.searchTargets)
            # Review f4da175 F2: a search looks for cards and says once where they go (destination or destinations).
            if node == "search":
                sfo = _str(_prop(e, "filter"), "of")
                if (sfo is not None and sfo != "card") \
                        or (_prop(e, "destination") is not _MISSING) == (_prop(e, "destinations") is not _MISSING):
                    self._bad("Unimplemented")
            if node == "search" and _str(e, "library") == "targetController" and len(self.bad) == before \
                    and not (is_list and index > 0 and spell_targets is not None
                             and _has(_prop(el, "searchTargets"), spell_targets)):
                self._bad("Unimplemented")
            index += 1
            # 0.3.29 (manifest v06.optionalEffects): kinds implementing each flag; an `ifYouDid` needs an earlier `optional`.
            oe = _prop(V, "optionalEffects")
            if oe is not _MISSING:
                opt = _prop(e, "optional") is True
                iyd = _prop(e, "ifYouDid") is True
                iydn = _prop(e, "ifYouDidNot") is True
                oek = _get(oe, "kinds")

                def flag_ok(f, oek=oek, oe=oe) -> bool:
                    # 0.3.46 (kindsSince): more kinds from a later MINOR; a spell's flags only inside an effect list.
                    fk = _prop(oek, f)
                    if fk is not _MISSING and _has(fk, kind):
                        return True
                    ks = _prop(oe, "kindsSince")
                    return ks is not _MISSING and any(
                        int(x.split(".")[1]) <= self._minor and _prop(xv, f) is not _MISSING
                        and _has(_prop(xv, f), kind) and (kind != "spell" or is_list) for x, xv in ks.items())

                if opt and not flag_ok("optional"):
                    self._bad("Unimplemented")
                if iyd and not saw_optional:
                    self._bad("Constraint")
                elif iyd and not flag_ok("ifYouDid"):
                    self._bad("Unimplemented")
                if iydn and not saw_optional:
                    self._bad("Constraint")
                elif iydn and iyd:
                    self._bad("Constraint")
                elif iydn and not flag_ok("ifYouDidNot"):
                    self._bad("Unimplemented")
                if opt:
                    saw_optional = True
            # 0.3.37 (manifest v06.counterKindsImplemented, v06.effectSlotKinds): kinds a counter kind or an effect slot
            # is implemented in.
            ckv = _prop(_prop(V, "counterKindsImplemented"), _str(e, "kind")) if node == "addCounters" and \
                isinstance(_prop(e, "kind"), str) else _MISSING
            if ckv is not _MISSING and not _has(_get(ckv, "kinds"), kind or ""):
                self._bad("Unimplemented")
                continue
            if node == "addCounters" and isinstance(_prop(e, "kind"), str) and self._named_counter_on() \
                    and self._named_counter(_str(e, "kind")) is True \
                    and not _has(_get(_get(V, "namedCounters"), "kinds"), kind or ""):
                self._bad("Unimplemented")   # batch 7b
                continue
            eskn = _prop(_prop(V, "effectSlotKinds"), node)
            if eskn is not _MISSING and any(_prop(e, x) is not _MISSING and not _has(xv, kind or "")
                                            for x, xv in eskn.items()):
                self._bad("Unimplemented")
                continue
            # 0.3.56 (E8b): resolutionPayment, whenPaid, lookTop and resolutionChoice.grant.
            rp = self._on("resolutionPayment")
            if len(self.bad) == before and rp is not None and node == _str(rp, "node") \
                    and not (_flag(e, _str(rp, "needs"))
                             and re.search(_str(rp, "pattern"), _str(e, _str(rp, "field")) or "")):
                self._bad("Unimplemented")
                continue
            cf = self._on("castFree")            # D100
            if len(self.bad) == before and cf is not None and node == _str(cf, "node") and not (
                    _flag(e, _str(cf, "needs"))
                    and len({_prop(e, f) is not _MISSING for f in _get(cf, "together")}) == 1):
                self._bad("Unimplemented")
                continue
            wp = self._on("whenPaid")
            if is_list and len(self.bad) == before and wp is not None and node == _str(wp, "node") \
                    and not self._when_paid(e, wp) and not (
                        self._on("whenCreated") is not None
                        and _canon(e) == _canon(_get(self._on("whenCreated"), "whole"))):
                self._bad("Unimplemented")
                continue
            dax = self._on("delayedAfterExile")     # D99
            if len(self.bad) == before and dax is not None and node == _str(dax, "node") \
                    and not self._delayed_shape(e, dax):
                self._bad("Unimplemented")
                continue
            lt = self._on("lookTop")
            if len(self.bad) == before and lt is not None and node == _str(lt, "node"):
                tk = e["take"]
                if tk["upTo"] > _get(lt, "maxTake") or _str(tk["filter"], "of") != _str(lt, "of") \
                        or (_has(_get(lt, "restsOneCard"), _str(e, "rest")) and e["count"] > 1):
                    self._bad("Unimplemented")
                    continue
            rc = self._on("resolutionChoice")
            if len(self.bad) == before and rc is not None and node == _str(_get(rc, "grant"), "node"):
                g = _get(rc, "grant")
                chosen = _str(e, "keyword") == _str(g, "keyword")
                if chosen != (_prop(e, _str(g, "param")) is not _MISSING):
                    self._bad("Slot")
                    continue
                if chosen and (not is_list or _prop(e, "keywords") is not _MISSING):
                    self._bad("Unimplemented")
                    continue
            # 0.3.49 (manifest v06.zoneReturns): a zone return is judged whole; its later slots exist only there.
            zre = self._zr_on()
            if node == "moveZone" and len(self.bad) == before and zre is not None:
                zrv = self._zr_shape(e, kind, is_list, owner, v, zre)
                if zrv is not None:
                    if is_list:
                        list_words.append(self.last_word if zrv else None)
                    zt = _prop(e, "target")
                    if zrv and zt is not _MISSING and (self._zr_target_kind(zt, kind, e, zre) in ("graveyardCard", "exileUntil")
                                                       or self._zr_word(zt, zre) == self._zr_after_word(zre)):
                        has_target = True
                        zmt = _prop(ak, "maxTargetedEffects")
                        targeted += 1
                        if zmt is not _MISSING and targeted > zmt:
                            self._bad("Unimplemented")
                    continue
            if node == "moveZone" and len(self.bad) == before and zre is not None and (
                    _prop(e, "under") is not _MISSING or _prop(e, "until") is not _MISSING
                    or _prop(e, "delayUntil") is not _MISSING):
                self._bad("Unimplemented")
                continue
            # 0.3.27 (abilityKinds.<kind>.effectsImplementedSince): implemented only from a later MINOR is Unimplemented before it.
            eis = _prop(_prop(ak, "effectsImplementedSince"), node)
            if ((not is_list and not _has(_get(ak, "effectsImplemented"), node))   # 0.3.48: a list effect is judged by its listed shape
                    or (eis is not _MISSING and int(str(eis).split(".")[1]) > self._minor)):
                self._bad("Unimplemented")
                continue
            # 0.3.28 (manifest triggerTarget.implements): in those kinds, the node needs a chosen target
            # (triggerTarget's shape) in the named slot.
            tt = _prop(V, "triggerTarget")
            if tt is not _MISSING and kind is not None and _has(_get(tt, "kinds"), kind):
                tslot = _prop(_get(tt, "implements"), node)
                # 0.3.35 (C# alsoOk): or the implementsAlso slot holds the chosen target, the `with` slots their values.
                iaa = _prop(_prop(tt, "implementsAlso"), node)
                also_ok = (iaa is not _MISSING and _prop(e, str(_str(iaa, "slot"))) is not _MISSING
                           and self._trigger_target_shape(_prop(e, str(_str(iaa, "slot"))), tt)
                           and _also_slot(e, str(_str(iaa, "slot")), tt))
                also_ok = also_ok or self._attach_trigger_object(e, kind) is not None
                if tslot is not _MISSING and not (_prop(e, str(tslot)) is not _MISSING
                                                  and self._trigger_target_shape(_prop(e, str(tslot)), tt)) and not also_ok:
                    self._bad("Unimplemented")
                    continue
            if is_list:
                w = self._wordless(node)   # 0.3.56: `choose` and the like have no target
                list_words.append(None if len(self.bad) != before else (self.last_word if w is None else w))
            if len(self.bad) == before:
                self._effect_if(e, kind, true_list, spell_targets)   # 0.3.51 (manifest v06.effectIf)
            iyd2 = _prop(e, "ifYouDid") is True
            iydn2 = _prop(e, "ifYouDidNot") is True
            if len(self.bad) == before and after_table and ((iyd2 and self._after_table_forbids("ifYouDid"))
                                                            or (iydn2 and self._after_table_forbids("ifYouDidNot"))):
                self._bad("Constraint")                              # 0.3.51 (diceResults.afterTableForbids)
            after_table = node == "rollDice" and _prop(e, "results") is not _MISSING
            if len(self.bad) != before or self.last_word is None:
                continue
            w = self.last_word
            # C# line 430: an effect whose target word starts with "target" (targetCreature,
            # targetPlayer, ...) counts, once it has passed every check above; each one past
            # maxTargetedEffects is Unimplemented.
            tmax = _prop(ak, "maxTargetedEffects")
            # 0.3.51 (manifest effectLists.sameTargetSince): list effects naming the spell's `targets` word share its one target.
            sts = _prop(el, "sameTargetSince") if el is not _MISSING else _MISSING
            shares_target = False
            if true_list and kind == "spell" and sts is not _MISSING and int(str(sts).split(".")[1]) <= self._minor \
                    and w == spell_targets:
                shares_target = w in shared_seen
                shared_seen.add(w)
            if w.startswith("target") and not shares_target and tmax is not _MISSING:
                targeted += 1
                if targeted > tmax:
                    self._bad("Unimplemented")
            if is_list:
                shape = self._list_shape(el, lshapes, node, w, spell_targets)
            elif kind == "spell":
                want = spell_targets if spell_targets is not None else "none"
                shape = any(_str(t, "node") == node and _str(t, "target") == w and _str(t, "targets") == want
                            for t in _get(M, "spellTriples"))
            elif kind == "triggered":
                ws = _prop(_get(V, "triggerShapes"), node)
                # 0.3.30: triggerShapesSince["<node>.<word>"]: a word that joined a node's list at a later MINOR is
                # Constraint before it (C# line 623).
                tsv = _prop(_prop(V, "triggerShapesSince"), f"{node}.{w}")
                shape = (ws is not _MISSING and _has(ws, w)
                         and not (tsv is not _MISSING and int(str(tsv).split(".")[1]) > self._minor))
            elif kind == "activated":
                aws = _prop(_get(V, "activatedTargets"), node)
                shape = aws is not _MISSING and _has(aws, w)
            else:
                shape = True
            if not shape:
                self._bad("Constraint")
            if w.startswith("target"):
                has_target = True
        # 0.3.46: not every effect a listed shape: the ordinary count rules apply after all.
        if is_list and (len(list_words) != count or any(x is None for x in list_words)
                        or any(not l_shape(f"{_str(e, 'node')}.{lw}") for e, lw in zip(v, list_words))):
            if count > _get(ak, "maxEffects"):
                self._bad("Constraint")
            elif (count > imax if imax is not _MISSING else count != _get(ak, "implementedEffects")) \
                    and not (kind == "triggered" and self._declared_sequence(v)):
                # DECLARED DEVIATION from the relayed C# (O-31): its 0.3.46 fallback lacks the DeclaredSequence exemption its
                # first count rule has, which would refuse Celestial Armor / Genji Glove / Silver Shroud Costume that the real
                # 0.3.46 checker passes. Drop this exemption and test_declared_sequence_triggers_survive_the_effect_list_fallback fails.
                self._bad("Unimplemented")
        self._computed_amounts(kind, v, has_target or (spell_targets is not None and spell_targets != "none"))
        self._dice_result_amounts(v, False)   # 0.3.51 (manifest v06.diceResults.amount)
        rp = self._on("resolutionPayment")    # 0.3.56 (E8b)
        if rp is not None and sum(1 for x in v if _kind(x) == "Object"
                                  and _str(x, "node") == _str(rp, "node")) > _get(rp, "maxPerList"):
            self._bad("Unimplemented")
        cf = self._on("castFree")             # D100
        if cf is not None and sum(1 for x in v if _kind(x) == "Object"
                                  and _str(x, "node") == _str(cf, "node")) > _get(cf, "maxPerList"):
            self._bad("Unimplemented")
        if self._on("resolutionChoice") is not None:
            self._resolution_choices(v, kind)
        dal = self._on("delayedAfterExile")
        if dal is not None:                          # D99: an exile earlier in the list
            took = lone = False
            for e in v:
                took |= _str(e, "node") == _str(dal, "after")
                lone |= _str(e, "node") == _str(dal, "node") and not took
            if lone:
                self._bad("Unimplemented")
        wp = self._on("whenPaid")
        if is_list and wp is not None:        # a payment earlier in the list
            made = self._on("whenCreated")     # D105: right after the making of one such token

            def created(x) -> bool:
                if made is None or _kind(x) != "Object" or _str(x, "node") != _str(made, "node"):
                    return False
                cw = _prop(x, "when")
                return cw is not _MISSING and _prop(cw, _str(made, "when")) is not _MISSING

            for k, x in enumerate(v):
                if not created(x):
                    continue
                before = v[k - 1] if k else None
                ok = before is not None and _kind(before) == "Object" and _str(before, "node") == _str(made, "after") \
                    and _prop(before, "optional") is _MISSING
                if ok:
                    tc, ts = _prop(before, "count"), _prop(before, "subtypes")
                    ok = (tc is _MISSING or _canon(tc) == _canon(_get(made, "count"))) and ts is not _MISSING \
                        and _kind(ts) == "Array" and _str(made, "subtype") in ts
                if not ok:
                    self._bad("Unimplemented")
            nodes = [_str(x, "node") if _kind(x) == "Object" and not created(x) else None for x in v]
            after = _str(wp, "after")
            if _str(wp, "node") in nodes and (after not in nodes or nodes.index(after) > nodes.index(_str(wp, "node"))):
                self._bad("Unimplemented")

    @staticmethod
    def _list_shape(el, shapes, node, w, spell_targets) -> bool:
        """0.3.46 (manifest v06.effectLists): a list effect's node.word is listed, and a targeted word needs the spell's
        `targets` the manifest names for it (`spellTargets`); an untargeted word needs none."""
        key = f"{node}.{w}"
        if not _has(shapes, key):
            return True                         # judged by the count rules after the loop
        if node == "search" or w == "target":
            return True                         # 0.3.53: judged above (effectLists.searchTargets, triggerListTarget)
        st = _prop(el, "spellTargets")
        need = _prop(st, key) if st is not _MISSING else _MISSING
        if need is not _MISSING:
            return spell_targets == need
        return not w.startswith("target")

    # ------------------------------------------------------------ 0.3.51 (v0.35, E6b): lists, `if`, results tables
    def _list_max_at(self, el) -> int:
        """manifest effectLists.lengthsSince: the longest list at this MINOR (maxEffects when the key is absent)."""
        ls = _prop(el, "lengthsSince")
        if ls is _MISSING:
            return _get(el, "maxEffects")
        return max([int(k) for k, x in ls.items() if int(str(x).split(".")[1]) <= self._minor] or [0])

    def _list_single(self, el, kind, e) -> bool:
        """manifest effectLists.singles: a one-effect list of a listed node.word, from singlesSince."""
        sg = _prop(el, "singles")
        sk = _prop(sg, kind)
        ssn = _prop(el, "singlesSince")
        if sg is _MISSING or sk is _MISSING or ssn is _MISSING or int(str(ssn).split(".")[1]) > self._minor:
            return False
        if _kind(e) != "Object" or _str(e, "node") is None or _prop(e, "target") is _MISSING:
            return False
        w = self._list_word(_str(e, "node"), _prop(e, "target"), kind)
        return w is not None and _has(sk, f"{_str(e, 'node')}.{w}")

    # ------------------------------------------------------------ 0.3.53 (v0.36, E7a, D87)
    def _e7a_on(self) -> bool:
        tl = _prop(self.V, "triggerListTarget")
        return tl is not _MISSING and self._in_version(tl)

    def _chosen_target(self, e, node, slot: str = "target"):
        """manifest triggerListTarget: the selector (a word's own, too) of a triggered effect's chosen target, or None."""
        if not self._e7a_on() or _kind(e) != "Object":
            return None
        tl = self.V["triggerListTarget"]
        t = _prop(e, slot)
        if t is _MISSING or (slot == "target" and not _has(_get(tl, "listNodes"), node)):
            return None
        if isinstance(t, str):
            canon = next((c for c, w in self.word_of.get("target", {}).items() if w == t), None)
            if canon is None:
                return None
            t = json.loads(canon)
        if (_kind(t) == "Object" and _str(t, "mode") == _str(tl, "mode") and _has(_get(tl, "damageOf"), _str(t, "of"))
                and all(_has(_get(tl, "fields"), k) for k in t)):
            return t
        return None

    @staticmethod
    def _trigger_list_target_ok(e, node, t, tl) -> bool:
        if node != "damage" and not _has(_get(tl, "of"), _str(t, "of")):
            return False
        if node == "damage" and (_prop(e, "source") is not _MISSING
                                 or _str(_prop(e, "amount"), "kind") == "eventAmount"):
            return False
        if node == "addCounters" and not _has(_get(tl, "listCounterKinds"), _str(e, "kind")):
            return False
        return (node not in ("pump", "grantKeyword") or _prop(e, "duration") is _MISSING
                or _has(_get(tl, "listDurations"), _str(e, "duration")))

    def _attach_trigger_object(self, e, kind):
        """manifest attachTriggerObject: the slot that names the trigger object ("to" or "attachment"), or None."""
        m = _prop(self.V, "attachTriggerObject")
        if m is _MISSING or not self._in_version(m) or not _has(_get(m, "kinds"), kind) or _kind(e) != "Object" \
                or _str(e, "node") != "attach" or _prop(e, "attachment") is _MISSING or _prop(e, "to") is _MISSING:
            return None
        a, to = e["attachment"], e["to"]

        def obj(s) -> bool:
            return s == "triggerObject" if isinstance(s, str) else (
                _kind(s) == "Object" and len(s) == 2 and _str(s, "of") == "permanent" and _str(s, "ref") == "triggerObject")

        is_self = a == "self" if isinstance(a, str) else (_kind(a) == "Object" and len(a) == 1 and _prop(a, "self") is True)
        if is_self and obj(to):
            return "to"
        t = self._chosen_target(e, "attach", "to")
        return "attachment" if obj(a) and t is not None and _str(t, "of") == "permanent" else None

    def _e7a_target(self, v, owner, name, pos, kind, w) -> bool:
        """A 0.36 target or group that needs no word at this slot; sets last_word where the shape tables still judge it."""
        node = _str(owner, "node")
        if node is None or not self._e7a_on():
            return False
        if kind == "triggered" and node == "attach" and name in ("attachment", "to"):
            slot = self._attach_trigger_object(owner, kind)
            return slot is not None and (slot == "attachment" or name == "to")
        if pos != "target" or name != "target":
            return False
        if kind == "triggered":
            t = self._chosen_target(owner, node)
            ws = _prop(_prop(self.V, "triggerShapes"), node)
            if t is not None and not (w is not None and _has(ws, w)):
                tl = self.V["triggerListTarget"]
                single = _has(_get(tl, "singleNodes"), node)
                if w is None and not single:
                    return False                        # the older triggerTargetAny judges it
                if (node != "damage" and not _has(_get(tl, "of"), _str(t, "of"))) \
                        or (single and not self._trigger_list_target_ok(owner, node, t, tl)):
                    self._bad("Unimplemented")
                return True
        if kind != "activated" or _kind(v) != "Object":
            return False
        g = _get(self.V, "activatedGroups")
        if _has(_get(g, "nodes"), node) and _str(v, "of") == _str(g, "of") and _str(v, "mode") == _str(g, "mode") \
                and all(_has(_get(g, "fields"), k) for k in v):
            return True
        q = _get(self.V, "qualifiedTarget")
        ty = _prop(v, "types")
        aws = _prop(_prop(self.V, "activatedTargets"), node)
        if (not _has(_get(q, "nodes"), node) or _str(v, "of") != _str(q, "of") or _str(v, "mode") != _str(q, "mode")
                or _kind(ty) != "Array" or _canon(ty) != _canon(_get(q, "types")) or len(v) <= 3
                or not all(_has(_get(q, "fields"), k) for k in v) or (w is not None and _has(aws, w))):
            return False
        self.last_word = "targetCreature"
        return True

    def _effect_word(self, node, e, kind):
        """A whole effect's list word: a triggered chosen target's, a search's `library`, else its target's."""
        w = self._wordless(node)                              # 0.3.56 (E8b)
        if w is not None:
            return w
        if self._e7a_on():
            if kind == "spell" and node == "search":
                return _str(e, "library")
            if kind == "triggered":
                t = self._chosen_target(e, node)
                if t is not None:
                    tl = self.V["triggerListTarget"]
                    return _str(tl, "word") if self._trigger_list_target_ok(e, node, t, tl) else None
        x = _prop(e, "target")
        return None if x is _MISSING else self._list_word(node, x, kind)

    def _on(self, key):
        """The v06.<key> entry when the file's version has it, else None."""
        e = _prop(self.V, key)
        return e if e is not _MISSING and self._in_version(e) else None

    def _wordless(self, node):
        """0.3.56 (C# Wordless): the list word of a node without a target (resolutionChoice, lookTop, ...), or None."""
        for k in ("resolutionChoice", "lookTop", "resolutionPayment", "whenPaid", "delayedAfterExile"):
            m = self._on(k)
            if m is not None and node == _str(m, "node"):
                return _str(m, "word")
        return None

    def _put_back(self, e, node, kind) -> bool:
        """0.3.56 (manifest v06.putBack): the one shape of putting cards from hand on the library, judged whole."""
        m = self._on("putBack")
        if m is None or node != _str(m, "node") or not _has(_get(m, "kinds"), kind) or len(e) != 4 \
                or _str(e, "destination") != _str(m, "destination"):
            return False
        n, t = _prop(e, "count"), _prop(e, "target")
        return (n is not _MISSING and _is_int32(n) and 1 <= int(n) <= _get(m, "maxCount")
                and t is not _MISSING and _kind(t) == "Object" and len(t) == 4
                and all(_str(t, k) == v for k, v in _get(m, "target").items()))

    def _when_paid(self, e, m) -> bool:
        """0.3.56 (C# WhenPaidO; 603.12): exactly `when: {paid: true}` and an ability of one effect: attach this to
        the trigger object."""
        def exactly(o, *ks) -> bool:
            return _kind(o) == "Object" and sorted(o) == sorted(ks)

        if not exactly(e, "node", "when", "ability"):
            return False
        fx, flag = _get(m, "effect"), _str(m, "when")
        if not exactly(e["when"], flag) or not _flag(e["when"], flag) or not exactly(e["ability"], "effects"):
            return False
        lst, own = e["ability"]["effects"], _str(fx, "attachment")
        if _kind(lst) != "Array" or len(lst) != 1 or not exactly(lst[0], "node", "attachment", "to") \
                or _str(lst[0], "node") != _str(fx, "node"):
            return False
        a, t = lst[0]["attachment"], lst[0]["to"]
        return (exactly(a, own) and _flag(a, own) and exactly(t, "of", "ref")
                and _str(t, "of") == "permanent" and _str(t, "ref") == _str(fx, "to"))

    def _not_also_on_entry(self, c) -> None:
        """0.3.56 (607.2d; manifest resolutionChoice.notAlsoOnEntry): the kind chosen as the card enters is not chosen
        again in an effect list."""
        rc, abs_ = self._on("resolutionChoice"), _prop(c, "abilities")
        if rc is None or not _flag(rc, "notAlsoOnEntry") or _kind(abs_) != "Array":
            return
        on_entry = {_str(a["instead"], "choose") for a in abs_
                    if _kind(a) == "Object" and _str(a, "kind") == "replacement"
                    and _kind(_prop(a, "instead")) == "Object" and _str(a["instead"], "node") == "choose"}

        def again(x) -> bool:
            if _kind(x) == "Array":
                return any(again(y) for y in x)
            if _kind(x) != "Object":
                return False
            k = _str(x, _str(rc, "field"))
            return ((_str(x, "node") == _str(rc, "node") and k is not None and k in on_entry)
                    or any(n not in ("ability", "abilities") and again(y) for n, y in x.items()))

        if again(abs_) or again(c):
            self._bad("Unimplemented")

    def _resolution_choices(self, effects, kind) -> None:
        """0.3.56 (C# ResolutionChoiceO): every {"chosen": kind} has one earlier `choose` of its kind in the list;
        no kind twice."""
        lt, rc = _get(self.V, "lookTop"), _get(self.V, "resolutionChoice")
        seen: set = set()

        def nested(x, test) -> bool:
            if _kind(x) == "Array":
                return any(test(y) for y in x)
            return _kind(x) == "Object" and any(
                k not in ("ability", "abilities") and test(y) for k, y in x.items())

        def any_chosen(x) -> bool:
            return (_kind(x) == "Object" and "chosen" in x) or nested(x, any_chosen)

        def aimed(x) -> bool:
            if _kind(x) == "Object" and _str(x, "mode") == "target":
                return any_chosen(x)
            return nested(x, aimed)

        def unbound(x) -> bool:
            if _kind(x) == "Object" and len(x) == 1 and _str(x, "chosen") is not None:
                return x["chosen"] not in seen
            return nested(x, unbound)

        for e in effects:
            is_obj = _kind(e) == "Object"
            bad = aimed(e) or (unbound(e) and not (is_obj and _str(e, "node") == _str(lt, "node")
                                                   and _has(_get(lt, "entryChoiceKinds"), kind)))
            if not bad and is_obj and _str(e, "node") == _str(rc, "node"):
                c = _str(e, _str(rc, "field"))
                if c is not None:
                    bad = c in seen
                    seen.add(c)
            if bad:
                self._bad("Unimplemented")
                return

    def _list_word(self, node, t, kind):
        """A list effect's word: a spell's group (manifest spellGroups) is its `word`; a string is itself; a selector,
        its target word."""
        if kind == "spell" and self._spell_group(t, node):
            return _get(_get(self.V, "spellGroups"), "word")
        if self._destroy_group(t, node, kind):   # E9b
            return "group"
        if isinstance(t, str):
            return t
        if _kind(t) != "Object":
            return None
        zr = self._zr_on()
        if zr is not None:
            return self._zr_word(t, zr)
        w = self.word_of.get("target", {}).get(_canon(t))
        if w is None:
            return None
        tws = _prop(_prop(self.V, "targetWordsSince"), w)
        return None if tws is not _MISSING and int(str(tws).split(".")[1]) > self._minor else w

    def _destroy_group(self, t, node, kind) -> bool:
        """E9b (manifest destroyGroup): a triggered `destroy` of a group: of, mode as given; only `fields`."""
        g = _prop(self.V, "destroyGroup")
        return (node == "destroy" and kind is not None and g is not _MISSING and self._in_version(g)
                and _has(_get(g, "kinds"), kind) and _kind(t) == "Object" and _str(t, "of") == "permanent"
                and _str(t, "mode") == "each" and all(_has(_get(g, "fields"), x) for x in t))

    def _written_out_equip(self, a) -> bool:
        """E9a (manifest writtenOutEquip, 702.6a)."""
        w = _prop(self.V, "writtenOutEquip")
        if _str(a, "kind") != "activated" or w is _MISSING or not self._in_version(w):
            return False
        es = _prop(a, "effects")
        if _str(a, "timing") != _str(w, "timing") or _kind(es) != "Array" or len(es) != 1 \
                or _str(es[0], "node") != _str(w, "node"):
            return False
        to, ts = _prop(es[0], "to"), _get(w, "to")
        types = _prop(to, "types")
        return (_flag(_prop(es[0], "attachment"), _str(w, "attachment")) and to is not _MISSING
                and all(_str(to, k) == _str(ts, k) for k in ("mode", "of", "controller"))
                and _has(types, _str(ts, "type")) and len(types) == 1)

    def _spell_group(self, t, node) -> bool:
        """manifest spellGroups: a spell's node in `nodes` on a group (of, mode as given; only `fields`), from `since`."""
        g = _prop(self.V, "spellGroups")
        return (g is not _MISSING and self._in_version(g) and node is not None and _has(_get(g, "nodes"), node)
                and _kind(t) == "Object" and _str(t, "of") == _str(g, "of") and _str(t, "mode") == _str(g, "mode")
                and all(_has(_get(g, "fields"), x) for x in t))

    def _after_table_forbids(self, flag) -> bool:
        dr = _prop(self.V, "diceResults")
        return dr is not _MISSING and self._in_version(dr) and _has(_prop(dr, "afterTableForbids"), flag)

    def _effect_if(self, e, kind, true_list, spell_targets) -> None:
        """manifest effectIf: an effect's `if` in a list of these kinds only; each condition's required and forbidden
        fields; `is` with needsSpellTargets wants a spell with targets."""
        c = _prop(e, "if")
        if c is _MISSING or _kind(c) != "Object":
            return
        ei = _get(self.V, "effectIf")
        if not _has(_get(ei, "kinds"), kind) or (_flag(ei, "listOnly") and not true_list):
            self._bad("Unimplemented")
            return
        cs = _prop(_get(ei, "conditions"), _str(c, "condition") or "")
        if cs is _MISSING:
            self._bad("Structure")
            return
        if any(_prop(c, f) is _MISSING for f in _get(cs, "required")) or any(_prop(c, f) is not _MISSING for f in _get(cs, "forbidden")):
            self._bad("Structure")
            return
        if _flag(cs, "needsSpellTargets") and (kind != "spell" or spell_targets is None or spell_targets == "none"):
            self._bad("Constraint")

    def _dice_results(self, v, kind, owner) -> None:
        """manifest diceResults: a rollDice `results` table (the checker's order: the first failure decides)."""
        if _kind(v) != "Array" or len(v) == 0:
            self._bad("Structure")
            return
        dr = _get(self.V, "diceResults")
        if kind is None or not _has(_get(dr, "kinds"), kind):
            self._bad("Unimplemented")
            return
        sd = _prop(owner, "sides")
        sides = sd if _is_int32(sd) else 0
        cn = _prop(owner, "count")
        if _is_int32(cn) and cn > _get(dr, "maxDice"):
            self._bad("Unimplemented")
            return
        row_spec = _get(_get(_get(_get(_get(self.V, "effects"), "rollDice"), "slots"), "results"), "fields")
        ak = _get(_get(self.V, "abilityKinds"), kind)
        lsh = _get(_get(_get(self.V, "effectLists"), "shapes"), kind)
        ranges: list = []
        for row in v:
            if _kind(row) != "Object":
                self._bad("Structure")
                return
            if any(_prop(row_spec, k) is _MISSING for k in row):
                self._bad("Structure")
                return
            mn, ef = _prop(row, "min"), _prop(row, "effects")
            if not _is_int32(mn) or _kind(ef) != "Array":
                self._bad("Structure")
                return
            lo = mn
            mx = _prop(row, "max")
            hi_v = None if mx is _MISSING else (mx if _is_int32(mx) else -1)
            if lo < 1 or (hi_v is not None and hi_v < 1):
                self._bad("Parameter")
                return
            if hi_v is not None and hi_v < lo:
                self._bad("Constraint")
                return
            if lo > sides or (hi_v is not None and hi_v > sides):
                self._bad("Constraint")
                return
            hi = hi_v if hi_v is not None else 2**31 - 1
            if any(lo <= r1 and r0 <= hi for r0, r1 in ranges):
                self._bad("Constraint")
                return
            ranges.append((lo, hi))
            n = len(ef)
            if n == 0 or n > _get(dr, "maxRowEffects"):
                self._bad("Unimplemented")
                return
            for e in ef:
                node = _str(e, "node") if _kind(e) == "Object" else None
                if node is None:
                    self._bad("Structure")
                    return
                en = _prop(_get(self.V, "effects"), node)
                if en is _MISSING or not self._in_version(en):
                    self._bad("Vocabulary")
                    return
                if not _has(_get(ak, "effects"), node):
                    self._bad("Slot")
                    return
                b = len(self.bad)
                keep = self.last_word
                self._fields(e, _get(en, "slots"), kind, None, e, "node")
                self.last_word = keep
                if len(self.bad) != b:
                    return
                if node == "rollDice":
                    self._bad("Unimplemented")
                    return
                if any(k in ("ifYouDid", "ifYouDidNot", "if") and not _has(_get(dr, "rowFlags"), k) for k in e):
                    self._bad("Unimplemented")
                    return
                t = _prop(e, "target")
                w = self._list_word(node, t, kind) if t is not _MISSING else None
                lsince = _prop(_get(self.V, "effectLists"), "shapesSince")
                ls_since = _prop(lsince, f"{kind}:{node}.{w}")
                ls_since = _prop(lsince, f"{node}.{w}") if ls_since is _MISSING else ls_since
                listed = (w is not None and _has(lsh, f"{node}.{w}")
                          and not (ls_since is not _MISSING and int(str(ls_since).split(".")[1]) > self._minor))
                if w is None or (_str(dr, "rowTargets") == "none" and w.startswith("target")) or not listed:
                    self._bad("Unimplemented")
                    return
            self._computed_amounts(kind, ef, False)
            self._dice_result_amounts(ef, True)

    def _dice_result_amounts(self, effects, in_row) -> None:
        """manifest diceResults.amount (706.2): that amount kind needs a roll of one die before it in the same effects,
        or the table's row it is in."""
        dg = _prop(self.V, "destroyGroup")   # E9b: that amount kind needs an earlier destroy of a group
        if dg is not _MISSING and self._in_version(dg):
            did = False
            for e in effects:
                if _kind(e) != "Object":
                    continue
                if not did and any(_str(x, "kind") == _str(dg, "amount") for x in e.values()):
                    self._bad("Constraint")
                if _prop(e, "target") is not _MISSING and self._destroy_group(e["target"], _str(e, "node"), "triggered"):
                    did = True
        dr = _prop(self.V, "diceResults")
        if dr is _MISSING or not self._in_version(dr):
            return
        k = _get(dr, "amount")
        max_dice = _get(dr, "maxDice")

        def is_k(x) -> bool:
            return _kind(x) == "Object" and _str(x, "kind") == k

        rolled = in_row
        for e in effects:
            if _kind(e) != "Object":
                continue
            c = _prop(e, "if")
            uses = any(is_k(x) for x in e.values()) or (_kind(c) == "Object" and any(is_k(x) for x in c.values()))
            if uses and not rolled:
                self._bad("Constraint")
            if _str(e, "node") == "rollDice":
                cn = _prop(e, "count")
                rolled = not (_is_int32(cn) and cn > max_dice)

    def _additional_costs(self, v) -> None:
        """0.3.48 (manifest v06.spellAdditionalCosts): a spell's additional costs, each a known cost with its params;
        implemented when its kind is in `costs`, its fields are among `fields` (plus `cost`), and there are at most `max`."""
        if _kind(v) != "Array" or len(v) == 0:
            self._bad("Structure")
            return
        sac = _get(self.V, "spellAdditionalCosts")
        for c in v:
            cn = _str(c, "cost") if _kind(c) == "Object" else None
            if cn is None:
                self._bad("Structure")
                return
            ck = _prop(_get(_get(self.V, "costs"), "kinds"), cn)
            if ck is not _MISSING and not self._in_version(ck):
                ck = _MISSING
            if ck is _MISSING:
                self._bad("Vocabulary")
                return
            before = len(self.bad)
            self._fields(c, _get(ck, "params"), "cost", None, c, "cost")
            if len(self.bad) != before:
                return
            if not _has(_get(sac, "costs"), cn) or any(x != "cost" and not _has(_get(sac, "fields"), x) for x in c):
                self._bad("Unimplemented")
                return
        if len(v) > _get(sac, "max"):
            self._bad("Unimplemented")

    # ------------------------------------------------------------ 0.3.49 (manifest v06.zoneReturns, D84): zone returns
    def _zr_on(self):
        zr = _prop(self.V, "zoneReturns")
        return zr if zr is not _MISSING and self._in_version(zr) else None

    @staticmethod
    def _zr_after_word(zr) -> str:
        return _str(_get(zr, "returnMoved"), "after").split(".")[1]

    @staticmethod
    def _zr_moved_word(zr) -> str:
        return _str(_get(zr, "returnMoved"), "shape").split(".")[1]

    @staticmethod
    def _zr_any_number(q, zr) -> bool:
        """"any number": a quantity of exactly {kind: k}, k listed in targetQuantity.kinds (no `n`)."""
        return (_kind(q) == "Object" and len(q) == 1 and _str(q, "kind") is not None
                and _has(_get(_get(zr, "targetQuantity"), "kinds"), _str(q, "kind")))

    def _zr_word(self, t, zr):
        """The target word of a selector, an "any number" quantity left out (the word a spell's list names)."""
        if _kind(t) != "Object":
            return None
        c = _canon(t)
        q = _prop(t, "quantity")
        if q is not _MISSING and self._zr_any_number(q, zr):
            c = _canon({k: x for k, x in t.items() if k != "quantity"})
        w = self.word_of.get("target", {}).get(c)
        if w is None:
            return None
        tws = _prop(_prop(self.V, "targetWordsSince"), w)
        return None if tws is not _MISSING and int(str(tws).split(".")[1]) > self._minor else w

    def _zr_graveyard_card(self, t, zr) -> bool:
        """A card in your graveyard (the entry graveyardCard.shape names), with an optional `anyOf` of at least two
        non-empty members over anyOfMemberFields."""
        gc = _get(zr, "graveyardCard")
        g = self.V
        for part in _str(gc, "shape").split("."):
            g = _get(g, part)
        if _kind(t) != "Object":
            return False
        for k in ("of", "mode", "controller", "zone"):
            if _str(t, k) != _str(g, k):
                return False
        for name, val in t.items():
            if _has(_get(g, "fields"), name):
                continue
            if name != "anyOf" or _kind(val) != "Array" or len(val) < 2:
                return False
            if not all(_kind(mm) == "Object" and len(mm) > 0 and all(_has(_get(gc, "anyOfMemberFields"), x) for x in mm)
                       for mm in val):
                return False
        return True

    def _zr_of_mode_fields(self, t, spec) -> bool:
        since = _prop(spec, "fieldsSince")
        return (_kind(t) == "Object" and _str(t, "of") == _str(spec, "of")
                and not (since is not _MISSING and any(
                    _prop(since, x) is not _MISSING and not self._since(_prop(since, x)) for x in t))
                and (_prop(spec, "mode") is _MISSING or _str(t, "mode") == _str(spec, "mode"))
                and (_prop(spec, "controller") is _MISSING or _str(t, "controller") == _str(spec, "controller"))
                and all(_has(_get(spec, "fields"), x) for x in t))

    def _zr_sacrifice_chosen(self, sel, zr) -> bool:
        return self._zr_of_mode_fields(sel, _get(zr, "sacrificeChosen"))

    @staticmethod
    def _zr_self_or_commander(v, zr) -> bool:
        want = _get(_get(zr, "triggerSourceAnyOf"), "members")
        ao = _prop(v, "anyOf")
        if _kind(v) != "Object" or len(v) != 1 or _kind(ao) != "Array" or len(ao) != len(want):
            return False
        return sorted((_canon(x) for x in ao), key=_ordinal) == sorted((_canon(x) for x in want), key=_ordinal)

    def _zr_target_kind(self, t, kind, effect, zr):
        """Which zone-return target this is: graveyardCard, self, word (the blink's two words) or exileUntil; None: none."""
        if _kind(t) != "Object":
            return None
        if self._zr_graveyard_card(t, zr):
            return "graveyardCard"
        sfg = _get(zr, "selfFromGraveyard")
        if kind == _str(sfg, "kind") and _canon(t) == _canon(_get(sfg, "target")):
            return "self"
        if kind == "spell":
            w = self._zr_word(t, zr)
            if w is not None and (w == self._zr_after_word(zr) or w == self._zr_moved_word(zr)):
                return "word"
        dc = _prop(zr, "diedCard")   # 0.3.55
        if dc is not _MISSING and self._in_version(dc) and kind == _str(dc, "kind") \
                and _canon(t) == _canon(_get(dc, "target")):
            return "diedCard"
        db = _prop(zr, "diedCardToBattlefield")   # E9b
        if db is not _MISSING and self._in_version(db) and kind == _str(db, "kind"):
            also, want = _str(db, "targetAlso"), _get(db, "target")
            st = _prop(t, also)
            if _kind(st) == "Array" and len(st) > 0 and all(isinstance(x, str) and x != "" for x in st) \
                    and len(t) == len(want) + 1 and all(n in t and _canon(t[n]) == _canon(x) for n, x in want.items()):
                return "diedCardToBattlefield"
        eh = _prop(zr, "exileHost")   # E9b
        if eh is not _MISSING and self._in_version(eh) and kind == _str(eh, "kind") \
                and _canon(t) == _canon(_get(_get(eh, "effect"), "target")):
            return "exileHost"
        eu = _get(zr, "exileUntil")
        if kind == _str(eu, "kind") and _prop(effect, "until") is not _MISSING \
                and self._zr_of_mode_fields(t, _get(eu, "target")):
            return "exileUntil"
        return None

    def _zr_shape(self, e, kind, is_list, owner, lst, zr):
        """A moveZone that is a zone return: True (implemented), False (a zone-return target with a fault: Unimplemented),
        None (not one)."""
        t = _prop(e, "target")
        if t is _MISSING:
            return None
        tk = self._zr_target_kind(t, kind, e, zr)
        if tk is None:
            return None
        dest, under, until, delay = _str(e, "destination"), _str(e, "under"), _str(e, "until"), _str(e, "delayUntil")
        flags = (_prop(e, "optional") is not _MISSING or _prop(e, "ifYouDid") is not _MISSING
                 or _prop(e, "ifYouDidNot") is not _MISSING)

        def no():
            self._bad("Unimplemented")
            return False

        w = self._zr_word(t, zr) if tk == "word" else tk
        if w == "graveyardCard":
            gc = _get(zr, "graveyardCard")
            gd = _prop(_get(_get(gc, "nodes"), "moveZone"), kind)
            if gd is _MISSING or dest is None or not _has(gd, dest):
                return no()
            if until is not None or delay is not None or under is not None or flags:
                return no()
            if kind == "activated" and _str(owner, "zone") == _str(gc, "notFromZone"):
                return no()
            return True
        if w == "self":
            sfg = _get(zr, "selfFromGraveyard")
            if _str(owner, "zone") != _str(sfg, "zone") or dest is None or not _has(_get(sfg, "destinations"), dest):
                return no()
            if until is not None or delay is not None or under is not None or flags:
                return no()
            return True
        if w == "exileHost":
            eh = _get(zr, "exileHost")
            ht = _prop(owner, "trigger")
            if not is_list and ht is not _MISSING and _canon(ht) == _canon(_get(eh, "trigger")) \
                    and _canon(e) == _canon(_get(eh, "effect")):
                return True
            return no()
        if w == "diedCardToBattlefield":
            db, like = _get(zr, "diedCardToBattlefield"), _get(zr, "diedCard")
            tr = _prop(owner, "trigger")
            ts = _prop(tr, "source")
            if (not is_list and tr is not _MISSING and _str(tr, "on") == _str(like, "event")
                    and _prop(tr, "orOn") is _MISSING and _prop(tr, "oneOrMore") is _MISSING
                    and ts is not _MISSING and _str(ts, "of") == _str(like, "sourceOf")
                    and dest == _str(db, "destination") and under == _str(db, "under")
                    and all(x in ("node", "destination", "target", "under") for x in e)):
                return True
            return no()
        if w == "diedCard":
            dc = _get(zr, "diedCard")
            tr = _prop(owner, "trigger")
            ts = _prop(tr, "source")
            if (not is_list and tr is not _MISSING and _str(tr, "on") == _str(dc, "event")
                    and _prop(tr, "orOn") is _MISSING and _prop(tr, "oneOrMore") is _MISSING
                    and ts is not _MISSING and _str(ts, "of") == _str(dc, "sourceOf")
                    and dest is not None and _has(_get(dc, "destinations"), dest)
                    and all(x in ("node", "destination", "target") for x in e)):
                return True
            return no()
        if w == "exileUntil":
            eu = _get(zr, "exileUntil")
            if kind != _str(eu, "kind") or dest != _str(eu, "destination") or until is None \
                    or not _has(_get(eu, "until"), until):
                return no()
            if delay is not None or under is not None or flags:
                return no()
            return True
        rm = _get(zr, "returnMoved")
        if kind != "spell" or not is_list:
            return no()
        first, second = lst[0], lst[1]
        ft, st2 = _prop(first, "target"), _prop(second, "target")
        first_ok = (_str(first, "node") == "moveZone" and ft is not _MISSING
                    and self._zr_word(ft, zr) == self._zr_after_word(zr)
                    and _str(first, "destination") == _str(rm, "afterDestination"))
        second_ok = (_str(second, "node") == "moveZone" and st2 is not _MISSING
                     and self._zr_word(st2, zr) == self._zr_moved_word(zr))
        if not first_ok or not second_ok or _str(owner, "targets") != self._zr_after_word(zr) or flags:
            return no()
        if w == self._zr_after_word(zr):
            if under is not None or until is not None or delay is not None:
                return no()
            q = _prop(t, "quantity")
            if q is not _MISSING and not self._zr_any_number(q, zr):
                return no()
            return True
        if dest != _str(rm, "destination") or under is None or until is not None:
            return no()
        return True

    def _zr_activated(self, a) -> None:
        """An activated ability: a sacrifice-a-[selector] cost not with a mana effect (sacrificeChosen.notWithEffects);
        with `zone` graveyard, exactly selfFromGraveyard.effects effect(s), the moveZone of the self target, and none
        of the costs listed."""
        zr = self._zr_on()
        if zr is None:
            return
        cs, es = _prop(a, "costs"), _prop(a, "effects")
        costs = [c for c in cs if _kind(c) == "Object"] if _kind(cs) == "Array" else []
        effs = list(es) if _kind(es) == "Array" else []
        sc = _get(zr, "sacrificeChosen")
        if any(_str(c, "cost") == "sacrifice" and _prop(c, "selector") is not _MISSING
               and self._zr_sacrifice_chosen(_prop(c, "selector"), zr) for c in costs) \
                and any(_str(e, "node") is not None and _has(_get(sc, "notWithEffects"), _str(e, "node")) for e in effs):
            self._bad("Unimplemented")
        if _prop(sc, "countOnlyCost") is not _MISSING:   # 0.3.55
            for c in costs:
                ct = _prop(c, "count")
                if _str(c, "cost") != "sacrifice" or ct is _MISSING:
                    continue
                sl = _prop(c, "selector")
                if not (sl is not _MISSING and self._zr_sacrifice_chosen(sl, zr)) \
                        or (_is_int32(ct) and ct > 1 and len(costs) > 1):
                    self._bad("Unimplemented")
                    break
        sfg = _get(zr, "selfFromGraveyard")
        if _str(a, "zone") != _str(sfg, "zone"):
            return

        def self_sel(c) -> bool:
            sl = _prop(c, "selector")
            return sl is not _MISSING and _canon(sl) == '{"self":true}'

        t0 = _prop(effs[0], "target") if effs else _MISSING
        if (len(effs) != _get(sfg, "effects") or _str(effs[0], "node") != _str(sfg, "node") or t0 is _MISSING
                or _canon(t0) != _canon(_get(sfg, "target"))
                or any(_str(c, "cost") is not None and (_has(_get(sfg, "costsNot"), _str(c, "cost"))
                                                      or (_has(_get(sfg, "selfCostsNot"), _str(c, "cost")) and self_sel(c)))
                       for c in costs)):
            self._bad("Unimplemented")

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


def _holds(m, root) -> bool:
    vals = _walk(root, _str(m, "path"))
    want = _prop(m, "value")
    op = _str(m, "op")
    if op == "present":
        return len(vals) > 0
    if op == "absent":
        return len(vals) == 0
    if op == "eq":
        return any(_same(x, want) for x in vals)
    if op == "ne":
        return any(not _same(x, want) for x in vals)
    if op == "in":
        if not isinstance(want, list):
            raise OracleManifestError(f"'in' needs an array value: {m!r}")
        return any(_same(x, y) for x in vals for y in want)
    raise OracleManifestError(f"unknown op {op!r}")


_SEG = re.compile(r"^([^\[]*)(?:\[(.*)\])?$")


def _walk(root, path: str) -> list:
    if path is None:
        raise OracleManifestError("constraint match has no path")
    cur = [root]
    for seg in path.split("."):
        br = seg.find("[")
        name, idx = (seg, None) if br < 0 else (seg[:br], seg[br + 1:-1])
        nxt = []
        for e in cur:
            ch = _prop(e, name)
            if ch is _MISSING or ch is None:
                continue
            if idx is None:
                nxt.append(ch)
            elif isinstance(ch, list):
                if idx == "*":
                    nxt.extend(ch)
                elif re.fullmatch(r"[+-]?\d+", idx.strip()) and 0 <= int(idx) < len(ch):
                    nxt.append(ch[int(idx)])
        cur = nxt
    return cur


def _reject_constant(name):
    raise ValueError(f"not JSON: {name}")


def loads_strict(text: str):
    """json.loads without NaN/Infinity (System.Text.Json rejects them)."""
    return json.loads(text, parse_constant=_reject_constant)
