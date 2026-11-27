"""Validation: JSON Schema check + semantic checks + round-trip gate.

Stage order: schema shape -> semantic (targets exist, costs payable,
params in range) -> round-trip divergence flag. Anything failing is
blocked from play (failed-validation), never silently emitted.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .version import dsl_at_least

MANA_AMOUNT_RE = re.compile(r"^(\{[^}]*\})+$")

VALID_PLAYER_TARGETS = {"you", "targetPlayer", "targetOpponent", "eachOpponent", "eachPlayer"}
VALID_OBJECT_TARGETS = {"self", "targetCreature", "targetPermanent", "eachCreature"}
VALID_SPELL_TARGETS = {"none", "targetCreature", "targetSpell"}
# v0.2 additions (MINOR bump vocabulary; shapes the 0.2 pipeline emits).
VALID_PLAYER_TARGETS_02 = VALID_PLAYER_TARGETS | {"targetAny"}
VALID_OBJECT_TARGETS_02 = VALID_OBJECT_TARGETS | {"targetAny"}
VALID_SPELL_TARGETS_02 = VALID_SPELL_TARGETS | {"targetAny", "targetPlayer", "targetOpponent"}


def load_schema(schema_path: str | Path) -> dict:
    return json.loads(Path(schema_path).read_text(encoding="utf-8"))


def validate_against_schema(card_file: dict, schema: dict, *,
                            allow_fallback: bool = False) -> list[str]:
    """Validate a full file ({schemaVersion, cards:[...]}) against the schema.

    Uses the `jsonschema` package (draft 2020-12). Without it this raises
    RuntimeError, so a missing dependency can never pass cards quietly. The
    hand-written check (closed enums, required fields, additionalProperties:
    false, numeric ranges, regexes) runs only with allow_fallback=True.
    The returned list holds human-readable errors (empty = valid).
    """
    try:
        import jsonschema  # type: ignore
        from jsonschema import Draft202012Validator  # type: ignore

        errors = sorted(
            Draft202012Validator(schema).iter_errors(card_file),
            key=lambda e: list(e.path),
        )
        return [f"{'/'.join(str(p) for p in e.path)}: {e.message}" for e in errors]
    except ImportError as e:
        if not allow_fallback:
            raise RuntimeError("jsonschema is not installed; install it "
                               "(pip install -r requirements.txt)") from e
        return _fallback_validate(card_file)


def _fallback_validate(card_file: dict) -> list[str]:
    errs: list[str] = []
    if "schemaVersion" not in card_file:
        # C4: no implied version. Without a stamp there is no vocabulary to
        # check against, so stop here rather than guess one.
        return ["schemaVersion: missing"]
    dsl = card_file["schemaVersion"]
    # Any 0.N stamp with N >= 1 is accepted; 0.2+ files are checked against
    # the 0.2 vocabulary below. MINOR bumps only add vocabulary, so a later
    # file is never checked more loosely than 0.2, and shapes added after
    # 0.2 are rejected here (fail-safe) until this fallback learns them.
    try:
        dsl_ok = dsl_at_least(dsl, "0.1")
    except ValueError:
        dsl_ok = False
    if not dsl_ok:
        # C4: a stamp that is not a supported 0.N names no vocabulary, so
        # stop here rather than check against a guessed one.
        return [f"schemaVersion: '{dsl}' is not a supported version"]
    cards = card_file.get("cards")
    if not isinstance(cards, list):
        return errs + ["cards: expected array"]
    allowed_top = {"id", "oracleId", "name", "manaCost", "supertypes", "types",
                   "subtypes", "colorIdentity", "power", "toughness", "loyalty",
                   "text", "entersTapped", "keywords", "abilities", "spell",
                   "layout", "faces", "modes"}
    for i, c in enumerate(cards):
        where = f"cards[{i}]"
        if not isinstance(c, dict):
            errs.append(f"{where}: expected object")
            continue
        for k in c:
            if k not in allowed_top:
                errs.append(f"{where}.{k}: additional property not allowed")
        for req in ("id", "oracleId", "name", "types"):
            if req not in c:
                errs.append(f"{where}: missing required '{req}'")
        if "manaCost" in c and c["manaCost"] not in (None, ""):
            if not re.match(r"^(\{[^}]*\})*$", str(c["manaCost"])):
                errs.append(f"{where}.manaCost: bad braces notation")
        if "types" in c and (not isinstance(c["types"], list) or not c["types"]):
            errs.append(f"{where}.types: minItems 1")
        for ab in c.get("abilities", []):
            errs.extend(_validate_ability(ab, where, dsl))
        if "spell" in c:
            errs.extend(_validate_spell(c["spell"], where + ".spell", dsl))
        if "modes" in c:
            errs.extend(_validate_modes(c["modes"], where + ".modes", dsl))
    return errs


def _validate_ability(ab: dict, where: str, dsl: str = "0.1") -> list[str]:
    errs: list[str] = []
    kind = ab.get("kind")
    if kind not in ("static", "activated", "triggered", "replacement", "ward"):
        return [f"{where}: unknown ability kind {kind!r}"]
    extra_allowed = {
        "static": {"kind", "static", "target", "power", "toughness", "duration",
                   "player", "colors", "keyword", "addTypes", "removeTypes",
                   "addSubtypes", "removeSubtypes", "while"},
        "activated": {"kind", "costs", "effects"},
        "triggered": {"kind", "trigger", "interveningIf", "delayUntil", "effects"},
        "replacement": {"kind", "replaces", "instead", "duration", "while"},
        "ward": {"kind", "costs"},
    }[kind]
    for k in ab:
        if k not in extra_allowed:
            errs.append(f"{where}: additional ability property {k!r}")
    if kind == "static":
        if dsl_at_least(dsl, "0.2"):
            if ab.get("static") not in ("pump", "setController", "changeTypes",
                                        "changeColors", "grantKeyword", "removeKeyword",
                                        "removeAllAbilities", "definePT", "setPT",
                                        "modifyPT"):
                errs.append(f"{where}.static: bad static {ab.get('static')!r}")
            if ab.get("target") not in ("otherCreaturesYouControl", "creaturesYouControl",
                                        "you", "eachCreature", "enchantedCreature"):
                errs.append(f"{where}.target: bad teamTarget {ab.get('target')!r}")
            if ab.get("duration") not in ("indefinite", "untilEndOfTurn",
                                          "whileSourceRemains", "asLongAs"):
                errs.append(f"{where}.duration: bad duration {ab.get('duration')!r}")
        else:
            if ab.get("static") != "pump":
                errs.append(f"{where}.static: only 'pump' in v0.1")
            if ab.get("target") not in ("otherCreaturesYouControl", "creaturesYouControl"):
                errs.append(f"{where}.target: bad teamTarget {ab.get('target')!r}")
            if ab.get("duration") not in ("indefinite", "untilEndOfTurn"):
                errs.append(f"{where}.duration: bad duration {ab.get('duration')!r}")
    if kind == "activated":
        if not ab.get("costs") or not ab.get("effects"):
            errs.append(f"{where}: activated needs costs[1..] and effects[1..]")
        for c in ab.get("costs", []):
            errs.extend(_validate_cost(c, where))
        for e in ab.get("effects", []):
            errs.extend(_validate_effect(e, where, dsl))
    if kind == "triggered":
        trig = ab.get("trigger", {})
        if trig.get("on") not in ("entersBattlefield", "dies", "leavesBattlefield",
                                   "attacks", "dealsDamage", "upkeep", "endStep", "draw"):
            errs.append(f"{where}.trigger.on: bad event {trig.get('on')!r}")
        if trig.get("scope", "self") not in ("self", "you", "each"):
            errs.append(f"{where}.trigger.scope: bad scope")
        if not ab.get("effects"):
            errs.append(f"{where}: triggered needs effects[1..]")
        for e in ab.get("effects", []):
            errs.extend(_validate_effect(e, where, dsl))
        if "interveningIf" in ab:
            ci = ab["interveningIf"]
            ok_controls = ci.get("condition") == "controls" and ci.get("permanent")
            ok_commander = dsl_at_least(dsl, "0.2") and ci.get("condition") == "controlsCommander" \
                and "permanent" not in ci
            if not (ok_controls or ok_commander):
                errs.append(f"{where}.interveningIf: only controls+permanent in v0.1"
                            + ("; controlsCommander bare in v0.2" if dsl_at_least(dsl, "0.2") else ""))
        if "delayUntil" in ab and ab["delayUntil"] not in ("upkeep", "endStep"):
            errs.append(f"{where}.delayUntil: bad step")
    if kind == "ward":
        if not ab.get("costs"):
            errs.append(f"{where}: ward needs costs[1..]")
        for c in ab.get("costs", []):
            errs.extend(_validate_cost(c, where))
    if kind == "replacement":
        errs.extend(_validate_replacement(ab, where, dsl))
    return errs


def _validate_replacement(ab: dict, where: str, dsl: str = "0.1") -> list[str]:
    """Fallback check for kind: replacement (schema v0.2 and later)."""
    if not dsl_at_least(dsl, "0.2"):
        return [f"{where}: replacement abilities need schema 0.2+"]
    errs: list[str] = []
    rep = ab.get("replaces", {})
    if rep.get("event") not in ("draw", "damage", "dies", "zoneChange",
                                "lifeGain", "lifeLoss"):
        errs.append(f"{where}.replaces.event: bad event {rep.get('event')!r}")
    if rep.get("scope") not in ("you", "each", "self"):
        errs.append(f"{where}.replaces.scope: bad scope {rep.get('scope')!r}")
    instead = ab.get("instead", {})
    if instead.get("node") not in ("skip", "moveZone", "preventDamage",
                                   "draw", "gainLife"):
        errs.append(f"{where}.instead.node: bad node {instead.get('node')!r}")
    if ab.get("duration") not in ("indefinite", "untilEndOfTurn",
                                  "whileSourceRemains", "asLongAs"):
        errs.append(f"{where}.duration: bad duration {ab.get('duration')!r}")
    return errs


def _validate_cost(c: dict, where: str) -> list[str]:
    if c.get("cost") == "tap":
        if set(c) != {"cost"}:
            return [f"{where}: tap cost takes no extra fields"]
        return []
    if c.get("cost") == "mana":
        if not MANA_AMOUNT_RE.match(str(c.get("amount", ""))):
            return [f"{where}: bad mana amount {c.get('amount')!r}"]
        return []
    return [f"{where}: unknown cost {c!r}"]


def _validate_effect(e: dict, where: str, dsl: str = "0.1") -> list[str]:
    node = e.get("node")
    players = VALID_PLAYER_TARGETS_02 if dsl_at_least(dsl, "0.2") else VALID_PLAYER_TARGETS
    objects = VALID_OBJECT_TARGETS_02 if dsl_at_least(dsl, "0.2") else VALID_OBJECT_TARGETS
    if node == "draw":
        if e.get("target") not in players or not isinstance(e.get("count"), int) or e["count"] < 1:
            return [f"{where}: bad draw {e!r}"]
    elif node == "destroy":
        if e.get("target") not in objects:
            return [f"{where}: bad destroy target {e!r}"]
    elif node == "destroyAll":
        if not dsl_at_least(dsl, "0.2") or e.get("target") != "eachCreature":
            return [f"{where}: bad destroyAll {e!r}"]
    elif node == "damage":
        if not isinstance(e.get("amount"), int) or e["amount"] < 1:
            return [f"{where}: bad damage amount {e!r}"]
    elif node in ("gainLife", "loseLife"):
        if e.get("target") not in players or not isinstance(e.get("amount"), int) or e["amount"] < 0:
            return [f"{where}: bad {node} {e!r}"]
    elif node == "counter":
        if e.get("target") != "targetSpell":
            return [f"{where}: counter targets targetSpell only"]
    elif node == "addMana":
        if e.get("color") not in ("W", "U", "B", "R", "G", "C") or not isinstance(e.get("amount"), int) or e["amount"] < 1:
            return [f"{where}: bad addMana {e!r}"]
        if e.get("target") not in players:
            return [f"{where}: bad addMana target {e!r}"]
    elif node == "createToken":
        for req in ("name", "power", "toughness"):
            if req not in e:
                return [f"{where}: createToken missing {req}"]
    elif node == "addCounters":
        if e.get("kind") not in ("p1p1", "poison") or not isinstance(e.get("count"), int) or e["count"] < 1:
            return [f"{where}: bad addCounters {e!r}"]
    elif node == "moveZone":
        if e.get("target") not in objects or e.get("destination") not in (
                "hand", "graveyard", "exile", "libraryTop", "libraryBottom", "battlefield"):
            return [f"{where}: bad moveZone {e!r}"]
    elif node == "copyPermanent":
        if not dsl_at_least(dsl, "0.2") or e.get("target") != "targetCreature":
            return [f"{where}: bad copyPermanent {e!r}"]
        pc = e.get("plusCounters", {})
        if pc and (not isinstance(pc.get("count"), int) or pc["count"] < 1):
            return [f"{where}: bad copyPermanent plusCounters {e!r}"]
    elif node == "copySpell":
        if not dsl_at_least(dsl, "0.2") or e.get("target") != "targetSpell":
            return [f"{where}: bad copySpell {e!r}"]
        if "newTargets" in e and e.get("newTargets") not in ("choose", "same"):
            return [f"{where}: bad copySpell newTargets {e!r}"]
    else:
        return [f"{where}: unknown effect node {node!r}"]
    return []


def _validate_spell(sp: dict, where: str, dsl: str = "0.1") -> list[str]:
    errs: list[str] = []
    allowed = VALID_SPELL_TARGETS_02 if dsl_at_least(dsl, "0.2") else VALID_SPELL_TARGETS
    if sp.get("targets") not in allowed:
        errs.append(f"{where}.targets: bad spellTarget {sp.get('targets')!r}")
    for e in sp.get("effects", []):
        errs.extend(_validate_effect(e, where, dsl))
    return errs


def _validate_modes(mo: dict, where: str, dsl: str = "0.1") -> list[str]:
    errs: list[str] = []
    if not isinstance(mo.get("choose"), int) or mo["choose"] < 1:
        errs.append(f"{where}.choose: minimum 1")
    opts = mo.get("options", [])
    if len(opts) < 2:
        errs.append(f"{where}.options: minItems 2")
    for j, o in enumerate(opts):
        for e in o.get("effects", []):
            errs.extend(_validate_effect(e, f"{where}.options[{j}]", dsl))
    return errs


def semantic_checks(card: dict) -> list[str]:
    """Semantic checks beyond shape: targets exist, costs payable, ranges."""
    errs: list[str] = []
    # Costs payable: mana amounts parse, tap only meaningful on permanents.
    for ab in card.get("abilities", []):
        if ab.get("kind") == "activated":
            has_tap = any(c.get("cost") == "tap" for c in ab.get("costs", []))
            if has_tap and card.get("types") and "Creature" not in card["types"] and "Land" not in card["types"] and "Artifact" not in card["types"]:
                errs.append("tap cost on non-permanent with no tap reason")
            for c in ab.get("costs", []):
                if c.get("cost") == "mana" and not MANA_AMOUNT_RE.match(str(c.get("amount", ""))):
                    errs.append(f"unpayable mana cost {c.get('amount')!r}")
        # Targets referenced must be known vocabulary (0.2 adds targetAny). Since 0.12 (D1,
        # addManaIdentity) a target can be a v06-selector object ({"controller":..., "of":...})
        # instead of one of the legacy bare-string names this vocabulary set enumerates; the
        # schema itself (Draft202012Validator, the normal path) already constrains that object's
        # shape, so this legacy check only applies to (and only ever ran against) string targets.
        for e in ab.get("effects", []):
            t = e.get("target")
            if isinstance(t, str) and t not in (VALID_PLAYER_TARGETS_02 | VALID_OBJECT_TARGETS_02 | {"targetSpell"}):
                errs.append(f"unknown effect target {t!r}")
        ii = ab.get("interveningIf")
        if ii is not None and not ii.get("permanent") \
                and ii.get("condition") != "controlsCommander":
            errs.append("interveningIf.permanent must name a permanent")
    sp = card.get("spell")
    if sp:
        if sp.get("targets") == "none":
            for e in sp.get("effects", []):
                if e.get("target") in ("targetCreature", "targetPermanent", "targetSpell"):
                    errs.append(f"spell declares targets:none but effect targets {e['target']}")
        # Node parameters in range (duplicates schema minima with clear messages).
        for e in sp.get("effects", []):
            if e.get("node") == "draw" and e.get("count", 0) < 1:
                errs.append("draw count must be >= 1")
            if e.get("node") == "damage" and e.get("amount", 0) < 1:
                errs.append("damage amount must be >= 1")
    # Creatures need P/T.
    if "Creature" in card.get("types", []) and (
            not isinstance(card.get("power"), int) or not isinstance(card.get("toughness"), int)):
        errs.append("creature missing integer power/toughness")
    return errs
