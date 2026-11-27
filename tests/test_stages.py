"""Stage tests: normalise, keywords, validate, engine check, llm cache."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mtg_compiler.normalize import (
    normalize_card, dedupe_by_oracle_id, is_playable, parse_type_line)
from mtg_compiler.keywords import extract_keywords
from mtg_compiler.validate import validate_against_schema, semantic_checks
from mtg_compiler.engine_check import check_card
import json


def _schema():
    p = Path(__file__).resolve().parents[1] / "schema" / "card-dsl.v0.1.json"
    if not p.exists():
        # fallback: workspace copy injected by the report viewer setup
        alt = Path(__file__).resolve().parents[2] / "schema" / "card-dsl.v0.1.json"
        p = alt if alt.exists() else p
    return json.loads(p.read_text(encoding="utf-8"))


def _caps():
    p = Path(__file__).resolve().parents[1] / "capabilities-0.2.0.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"effectNodes": ["draw", "destroy", "counter", "gainLife", "addMana"],
            "keywords": ["flying", "ward"], "triggerEvents": ["entersBattlefield"],
            "costs": ["tap", "mana"], "conditions": ["controls"],
            "steps": ["upkeep", "endStep"], "durations": ["indefinite", "untilEndOfTurn"],
            "staticEffects": ["pump"], "spellTargets": ["none", "targetCreature", "targetSpell"]}


def test_dedupe_keeps_first():
    cards = [{"oracle_id": "a", "oracle_text": "Draw a card.", "name": "X"},
             {"oracle_id": "a", "oracle_text": "Draw a card.", "name": "X"}]
    ded, n, _ = dedupe_by_oracle_id(cards)
    assert len(ded) == 1 and n == 1


def test_excludes_tokens_and_unsets():
    ok, _ = is_playable({"layout": "normal", "type_line": "Creature — Bear", "set_type": "expansion"})
    assert ok
    ok2, reason = is_playable({"layout": "token", "type_line": "Token Creature — Bear"})
    assert not ok2 and "token" in reason.lower()


def test_type_line_parse():
    sup, typ, sub = parse_type_line("Legendary Creature — Giant")
    assert sup == ["Legendary"] and typ == ["Creature"] and sub == ["Giant"]


def test_keyword_extract_with_ward():
    kws, ward, rem, miss = extract_keywords(["Ward {2}."])
    assert kws == ["ward"] and ward[0]["costs"][0]["amount"] == "{2}" and not rem


def test_keyword_comma_list():
    kws, _, rem, _ = extract_keywords(["Flying, haste"])
    assert kws == ["flying", "haste"] and rem == []


def test_schema_accepts_draw_spell():
    schema = _schema()
    file = {"schemaVersion": "0.1", "cards": [{
        "id": "div", "oracleId": "x", "name": "Divination",
        "types": ["Sorcery"],
        "spell": {"targets": "none",
                  "effects": [{"node": "draw", "target": "you", "count": 2}]}}]}
    assert validate_against_schema(file, schema) == []


def test_schema_rejects_unknown_node():
    schema = _schema()
    file = {"schemaVersion": "0.1", "cards": [{
        "id": "x", "oracleId": "x", "name": "X", "types": ["Sorcery"],
        "spell": {"targets": "none",
                  "effects": [{"node": "invented", "target": "you"}]}}]}
    assert validate_against_schema(file, schema) != []


def test_semantic_rejects_bad_target_combo():
    errs = semantic_checks({
        "id": "x", "oracleId": "x", "name": "X", "types": ["Sorcery"],
        "spell": {"targets": "none",
                  "effects": [{"node": "draw", "target": "targetCreature", "count": 1}]}})
    assert any("targets:none" in e for e in errs)


def test_semantic_checks_does_not_crash_on_v06_object_target():
    # 0.3.11 (D1): addManaIdentity's target is a v06-selector object ({"controller": ...,
    # "of": ...}), the first ever produced here -- semantic_checks' effect-target vocabulary
    # check (a legacy bare-string-only set) must skip it rather than crash hashing a dict.
    errs = semantic_checks({
        "id": "x2", "oracleId": "x2", "name": "X2", "types": ["Artifact"],
        "abilities": [{"kind": "activated", "costs": [{"cost": "tap"}],
                       "effects": [{"node": "addManaIdentity",
                                    "target": {"controller": "you", "of": "player"}}]}]})
    assert errs == []


def test_engine_marks_damage_unsupported():
    caps = _caps()
    status, reasons = check_card({
        "id": "x", "oracleId": "x", "name": "X", "types": ["Sorcery"],
        "spell": {"targets": "none",
                  "effects": [{"node": "damage", "target": "targetCreature", "amount": 3}]}},
        {**caps, "effectNodes": ["draw"]}, dsl="0.2")
    assert status == "unsupported" and any("damage" in r for r in reasons)


def test_engine_effect_targets_dimension():
    caps = _caps()
    caps22 = {**caps, "effectTargets": ["targetCreature", "targetPermanent",
                                       "targetSpell", "you"],
              "triggerScopes": ["each", "self", "you"],
              "staticTargets": ["otherCreaturesYouControl"]}
    lose_each = {
        "id": "x", "oracleId": "x", "name": "X", "types": ["Sorcery"],
        "spell": {"targets": "none",
                  "effects": [{"node": "loseLife", "target": "eachOpponent",
                               "amount": 2}]}}
    # Old manifests predate the key: dimension skipped, node rules decide.
    st_old, _ = check_card(lose_each, {**caps, "effectNodes": ["loseLife"]}, dsl="0.2")
    assert st_old == "pass"
    # 0.2.2 manifest: eachOpponent outside effectTargets -> unsupported.
    st_new, rs_new = check_card(
        lose_each, {**caps22, "effectNodes": caps22.get("effectNodes", []) + ["loseLife"]}, dsl="0.2")
    assert st_new == "unsupported" and any("eachOpponent" in r for r in rs_new)
    # Listed targets still pass.
    st_ok, _ = check_card({
        "id": "x", "oracleId": "x", "name": "X", "types": ["Sorcery"],
        "spell": {"targets": "targetCreature",
                  "effects": [{"node": "destroy", "target": "targetCreature"}]}},
        {**caps22, "effectNodes": ["destroy"]}, dsl="0.2")
    assert st_ok == "pass"


def test_llm_cache_no_api_call_on_hit(tmp_path):
    from mtg_compiler.llm import translate_with_llm, cache_key
    from mtg_compiler.version import SCHEMA_VERSION, PROMPT_VERSION, LLM_MODEL
    schema: dict = {"$id": "https://x/card-dsl.v0.5.json", "$defs": {}}
    oracle = "Draw two cards."
    key = cache_key(oracle, SCHEMA_VERSION, PROMPT_VERSION, LLM_MODEL)
    (tmp_path).mkdir(parents=True, exist_ok=True)
    (tmp_path / f"{key}.json").write_text(
        json.dumps({"result": {"targets": "none",
                               "effects": [{"node": "draw", "target": "you", "count": 2}]}}))

    def _boom(prompt, temperature=0):
        raise AssertionError("API must not be called on cache hit")

    res, src = translate_with_llm(oracle, schema, cache_dir=tmp_path, api_fn=_boom)
    assert src == "cache-hit" and res["effects"][0]["count"] == 2


def test_llm_failures_not_cached(tmp_path):
    from mtg_compiler.llm import translate_with_llm
    res, src = translate_with_llm("Draw two cards.", {"$id": "https://x/card-dsl.v0.1.json", "$defs": {}},
                                  cache_dir=tmp_path,
                                  api_fn=lambda p, temperature=0: "not json {{{")
    assert res is None and src == "api-malformed"
    assert list(tmp_path.glob("*.json")) == []


def _schema02():
    root = Path(__file__).resolve().parents[1]
    return json.loads((root / "schema" / "card-dsl.v0.2.json").read_text(encoding="utf-8"))


def _caps023():
    root = Path(__file__).resolve().parents[1]
    return json.loads((root / "capabilities-0.2.3.json").read_text(encoding="utf-8"))


def _caps025():
    root = Path(__file__).resolve().parents[1]
    return json.loads((root / "capabilities-0.2.5.json").read_text(encoding="utf-8"))


def _caps0213():
    root = Path(__file__).resolve().parents[1]
    return json.loads((root / "capabilities-0.2.13.json").read_text(encoding="utf-8"))


def _wrath_card():
    return {
        "id": "wrath", "oracleId": "w", "name": "Wrath of God",
        "types": ["Sorcery"],
        "spell": {"targets": "none",
                  "effects": [{"node": "destroyAll", "target": "eachCreature"}]}}


def _commander_trigger_card():
    return {
        "id": "fc", "oracleId": "fc", "name": "Fierce Cub",
        "types": ["Creature"], "power": 2, "toughness": 2,
        "abilities": [{
            "kind": "triggered",
            "trigger": {"on": "entersBattlefield", "scope": "self"},
            "interveningIf": {"condition": "controlsCommander"},
            "effects": [{"node": "draw", "target": "you", "count": 1}]}]}


def test_schema02_accepts_wrath_and_commander_shapes():
    schema = _schema02()
    assert validate_against_schema(
        {"schemaVersion": "0.2", "cards": [_wrath_card()]}, schema) == []
    assert validate_against_schema(
        {"schemaVersion": "0.2", "cards": [_commander_trigger_card()]}, schema) == []


def test_fallback_mirrors_02_vocabulary():
    from mtg_compiler.validate import _fallback_validate
    good02 = {"schemaVersion": "0.2",
              "cards": [_wrath_card(), _commander_trigger_card()]}
    assert _fallback_validate(good02) == []
    # The same shapes are unknown on the frozen 0.1 contract.
    bad01 = {"schemaVersion": "0.1", "cards": [_wrath_card()]}
    assert _fallback_validate(bad01) != []
    # Any 0.N (N >= 1) stamp is accepted and checked on the 0.2 vocabulary:
    # MINOR bumps only add, so later stamps get the same shapes...
    assert _fallback_validate({"schemaVersion": "0.5",
                               "cards": [_wrath_card(), _commander_trigger_card()]}) == []
    # ...while malformed, 0.0 and other-major stamps are still rejected.
    for bad in ("0.0", "1.0", "0.x", "", None):
        assert _fallback_validate({"schemaVersion": bad, "cards": []}) != [], bad
    bolt02 = {"schemaVersion": "0.2", "cards": [{
        "id": "b", "oracleId": "b", "name": "B", "types": ["Instant"],
        "spell": {"targets": "targetAny",
                  "effects": [{"node": "damage", "target": "targetAny", "amount": 3}]}}]}
    assert _fallback_validate(bolt02) == []
    bolt01 = {"schemaVersion": "0.1", "cards": [bolt02["cards"][0]]}
    assert _fallback_validate(bolt01) != []


def test_semantic_allows_commander_without_permanent():
    assert semantic_checks(_commander_trigger_card()) == []
    bare_controls = _commander_trigger_card()
    bare_controls["abilities"][0]["interveningIf"] = {"condition": "controls"}
    assert any("permanent" in e for e in semantic_checks(bare_controls))


def test_engine02_wrath_compiled_commander_supported():
    from mtg_compiler.patterns import match_pattern, build_from_match
    caps = _caps023()
    st_c, _ = check_card(_commander_trigger_card(), caps, dsl="0.2")
    assert st_c == "pass"
    # Wrath: the emitted shape matches the handoff's worked example exactly
    # (spell targets none + destroyAll/eachCreature), and the engine check
    # passes it — `eachCreature` is a schema-const target for `destroyAll`
    # (no selection arms involved), so the manifest's effectTargets list
    # does not gate it (see SCHEMA_CONST_TARGETS).
    pat, m = match_pattern("Destroy all creatures.", dsl="0.2")
    assert pat and pat["id"] == "P025_destroy_all"
    frag = build_from_match("P025_destroy_all", m, "Destroy all creatures.", dsl="0.2")
    assert frag["spell"] == {
        "targets": "none",
        "effects": [{"node": "destroyAll", "target": "eachCreature"}]}
    assert check_card(_wrath_card(), caps, dsl="0.2")[0] == "pass"


def test_engine02_spell_envelope_agreement():
    caps = _caps023()
    agree = {"id": "x", "oracleId": "x", "name": "X", "types": ["Instant"],
             "spell": {"targets": "targetAny",
                       "effects": [{"node": "damage", "target": "targetAny",
                                    "amount": 3}]}}
    assert check_card(agree, caps, dsl="0.2")[0] == "pass"
    mismatch = {"id": "x", "oracleId": "x", "name": "X", "types": ["Instant"],
                "spell": {"targets": "none",
                          "effects": [{"node": "damage", "target": "targetAny",
                                       "amount": 3}]}}
    st, rs = check_card(mismatch, caps, dsl="0.2")
    assert st == "unsupported" and any("disagree" in r for r in rs)
    # The rule is keyed on the CARD's DSL version, not the manifest's `dsl`.
    # A manifest naming a later DSL (engine 0.2.16 declares "0.5") must not
    # switch it off for a 0.2 card...
    later_manifest = {**caps, "dsl": "0.5"}
    st, rs = check_card(mismatch, later_manifest, dsl="0.2")
    assert st == "unsupported" and any("disagree" in r for r in rs)
    # ...and it applies to every later MINOR the card may be written in.
    st, rs = check_card(mismatch, caps, dsl="0.5")
    assert st == "unsupported" and any("disagree" in r for r in rs)
    # A 0.1 card predates the rule: same shape, node/target rules only.
    assert check_card(mismatch, caps, dsl="0.1")[0] == "pass"


def test_engine025_static_duration_slice():
    pump_eot = {
        "id": "x", "oracleId": "x", "name": "X", "types": ["Enchantment"],
        "abilities": [{
            "kind": "static", "static": "pump",
            "target": "creaturesYouControl",
            "power": 1, "toughness": 1,
            "duration": "untilEndOfTurn"}]}
    # 0.2.3 manifest lists indefinite only: duration dimension gates it.
    st_old, _ = check_card(pump_eot, _caps023(), dsl="0.2")
    assert st_old == "unsupported"
    # 0.2.5 manifest lists the durations slice, so the same shape passes.
    assert check_card(pump_eot, _caps025(), dsl="0.2")[0] == "pass"
    # 0.2.0 predates the staticTargets dimension: the target fallback gates
    # it there (duration itself is manifest-listed, so no duration reason).
    st_020, rs_020 = check_card(pump_eot, _caps(), dsl="0.2")
    assert st_020 == "unsupported"
    assert any("static target" in r for r in rs_020)


def _regen_card():
    return {
        "id": "regen", "oracleId": "regen-001", "name": "Regenerate Shape",
        "types": ["Instant"],
        "abilities": [{
            "kind": "replacement",
            "replaces": {"event": "dies", "scope": "self"},
            "instead": {"node": "moveZone", "destination": "exile"},
            "duration": "indefinite"}]}


def test_schema02_accepts_replacement_and_copy_shapes():
    schema = _schema02()
    assert validate_against_schema(
        {"schemaVersion": "0.2", "cards": [_regen_card()]}, schema) == []
    clone = {"id": "c", "oracleId": "c", "name": "C", "types": ["Creature"],
             "spell": {"targets": "targetCreature",
                       "effects": [{"node": "copyPermanent",
                                    "target": "targetCreature"}]}}
    assert validate_against_schema(
        {"schemaVersion": "0.2", "cards": [clone]}, schema) == []
    twincast = {"id": "t", "oracleId": "t", "name": "T", "types": ["Instant"],
                "spell": {"targets": "targetSpell",
                          "effects": [{"node": "copySpell",
                                       "target": "targetSpell",
                                       "newTargets": "same"}]}}
    assert validate_against_schema(
        {"schemaVersion": "0.2", "cards": [twincast]}, schema) == []


def test_fallback_mirrors_replacement_and_copy_vocabulary():
    from mtg_compiler.validate import _fallback_validate, _validate_effect
    good02 = {"schemaVersion": "0.2", "cards": [_regen_card()]}
    assert _fallback_validate(good02) == []
    # The same shape is unknown on the frozen 0.1 contract.
    bad01 = {"schemaVersion": "0.1", "cards": [_regen_card()]}
    assert _fallback_validate(bad01) != []
    copy02 = {"schemaVersion": "0.2", "cards": [{
        "id": "c", "oracleId": "c", "name": "C", "types": ["Creature"],
        "spell": {"targets": "targetCreature",
                  "effects": [{"node": "copyPermanent",
                               "target": "targetCreature"}]}}]}
    assert _fallback_validate(copy02) == []
    assert _validate_effect({"node": "copySpell", "target": "targetSpell",
                             "newTargets": "choose"}, "e", "0.2") == []
    assert _validate_effect({"node": "copySpell", "target": "targetSpell",
                             "newTargets": "bogus"}, "e", "0.2") != []


def test_semantic_ignores_replacement_abilities():
    from mtg_compiler.validate import semantic_checks
    assert semantic_checks(_regen_card()) == []


def test_engine0213_replacement_hook():
    from mtg_compiler.patterns import match_pattern, build_from_match
    caps = _caps0213()
    # The handoff's worked example shape passes.
    assert check_card(_regen_card(), caps, dsl="0.2")[0] == "pass"
    # Fog-shield prevention shape passes too.
    fog = {"id": "f", "oracleId": "f", "name": "F", "types": ["Creature"],
           "abilities": [{
               "kind": "replacement",
               "replaces": {"event": "damage", "scope": "you"},
               "instead": {"node": "preventDamage", "amount": 3,
                           "target": "you"},
               "duration": "indefinite"}]}
    assert check_card(fog, caps, dsl="0.2")[0] == "pass"
    # Unknown instead nodes stay unsupported, with the manifest named.
    bad = {"id": "b", "oracleId": "b", "name": "B", "types": ["Creature"],
           "abilities": [{
               "kind": "replacement",
               "replaces": {"event": "dies", "scope": "each"},
               "instead": {"node": "bounceIt"},
               "duration": "indefinite"}]}
    st, rs = check_card(bad, caps, dsl="0.2")
    assert st == "unsupported" and any("instead node" in r for r in rs)
    # Engines predating the hook lack both manifest keys: unsupported,
    # never a false pass.
    st_old, rs_old = check_card(_regen_card(), _caps025(), dsl="0.2")
    assert st_old == "unsupported"
    assert any("replacement hook" in r for r in rs_old)
    # Pattern end to end: the emitted shape is the worked-example shape.
    pat, m = match_pattern("If ~ would die, exile it instead.", dsl="0.2")
    assert pat and pat["id"] == "P027_replacement_dies_exile"
    frag = build_from_match("P027_replacement_dies_exile", m,
                            "If ~ would die, exile it instead.", dsl="0.2")
    assert frag["ability"] == _regen_card()["abilities"][0]


def test_engine0213_pump_spelling_alias():
    symmetric = {
        "id": "a", "oracleId": "a", "name": "A", "types": ["Enchantment"],
        "abilities": [{
            "kind": "static", "static": "pump",
            "target": "otherCreaturesYouControl",
            "power": 1, "toughness": 1, "duration": "indefinite"}]}
    # Manifests listing pump pass it as before.
    assert check_card(symmetric, _caps025(), dsl="0.2")[0] == "pass"
    # 0.2.13 dropped the pump name (loader normalizes to modifyPT):
    # symmetric pump still passes, asymmetric pump does not.
    assert check_card(symmetric, _caps0213(), dsl="0.2")[0] == "pass"
    asymmetric = {"id": "a", "oracleId": "a", "name": "A",
                  "types": ["Enchantment"],
                  "abilities": [{
                      "kind": "static", "static": "pump",
                      "target": "otherCreaturesYouControl",
                      "power": 2, "toughness": 0,
                      "duration": "indefinite"}]}
    st, rs = check_card(asymmetric, _caps0213(), dsl="0.2")
    assert st == "unsupported" and any("asymmetric" in r for r in rs)


def test_fallback_validator_missing_schema_version_is_an_error():
    # C4: no implied "0.1" vocabulary for an unstamped file.
    from mtg_compiler.validate import _fallback_validate
    assert _fallback_validate({"cards": [_wrath_card()]}) == ["schemaVersion: missing"]


def test_fallback_validator_malformed_schema_version_stops():
    # C4: an unsupported stamp gives exactly one error and no vocabulary
    # checks. Previously it also ran the 0.1 checks (e.g. "bad destroyAll").
    from mtg_compiler.validate import _fallback_validate
    cards = [_wrath_card(), _commander_trigger_card()]
    for bad in ("1.0", "0.x"):
        assert _fallback_validate({"schemaVersion": bad, "cards": cards}) == \
            [f"schemaVersion: '{bad}' is not a supported version"]
