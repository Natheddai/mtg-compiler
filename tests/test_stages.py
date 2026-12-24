"""Stage tests: normalise, keywords, and what the frozen schema files accept."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mtg_compiler.normalize import (
    is_playable, parse_type_line)
from mtg_compiler.keywords import extract_keywords
from mtg_compiler.validate import validate_against_schema
import json


def _schema():
    p = Path(__file__).resolve().parents[1] / "schema" / "card-dsl.v0.1.json"
    if not p.exists():
        # fallback: workspace copy injected by the report viewer setup
        alt = Path(__file__).resolve().parents[2] / "schema" / "card-dsl.v0.1.json"
        p = alt if alt.exists() else p
    return json.loads(p.read_text(encoding="utf-8"))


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
        "id": "x", "oracleId": "x", "name": "Made-up Spy Spell", "types": ["Sorcery"],
        "spell": {"targets": "none",
                  "effects": [{"node": "invented", "target": "you"}]}}]}
    assert validate_against_schema(file, schema) != []


def _schema02():
    root = Path(__file__).resolve().parents[1]
    return json.loads((root / "schema" / "card-dsl.v0.2.json").read_text(encoding="utf-8"))


def _wrath_card():
    return {
        "id": "wrath", "oracleId": "w", "name": "Made-up Wrath",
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
