"""Engine 0.3.35 (ruling COMPILER-2026-12-10-26360b0-repin-0.3.35 item 4): Equipment that attaches itself by a trigger
(P064, `v06.triggerTarget.implementsAlso`) and a one-turn spell on target creature (P065, two `spellTriples` rows).
Each shape is read only where the manifest says it is implemented (C3); one test per shape, one per refusal (C8)."""

import copy
import json
import re
import sys
from pathlib import Path

import pytest

from conftest import require_checker_or_skip
from mtg_compiler import spell_targets, trigger_targets
from mtg_compiler.oracle_v06 import ManifestOracle, schema_first_verdicts
from mtg_compiler.patterns import grantable_keyword_tokens
from mtg_compiler.search import Refused
from mtg_compiler.version import ENGINE_VERSION, manifest_dsl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from deck_report import compile_card, judge_card, parse_text  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
DSL = manifest_dsl()
SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.52.json").read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MANIFEST)
EQUIPMENT = "Artifact — Equipment"
YOURS = {"of": "permanent", "controller": "you", "mode": "target", "types": ["Creature"]}


def _scry(text, type_line, name="Repin Probe", cost="{2}{W}"):
    return {"oracle_id": "probe-" + name.lower().replace(" ", "-"), "name": name, "mana_cost": cost,
            "type_line": type_line, "oracle_text": text, "color_identity": ["W"], "layout": "normal",
            "set": "tst", "set_type": "expansion", "games": ["paper"]}


def _compile(text, type_line):
    card, residue = compile_card(_scry(text, type_line), DSL, MANIFEST)
    assert card is not None, residue
    return card


def _supported(card, oracle=ORACLE):
    return schema_first_verdicts(oracle, {"schemaVersion": DSL, "cards": [card]}, SCHEMA)[1][0]


def _without_also():
    m = copy.deepcopy(MANIFEST)
    del m["v06"]["triggerTarget"]["implementsAlso"]
    return m


# ------------------------------------------------------------------------------------------------- P064
@pytest.mark.parametrize("text,trigger,to", [
    ("When this Equipment enters, attach it to target creature you control.",
     {"on": "entersBattlefield", "source": {"self": True}}, YOURS),
    ("When Repin Probe enters, attach it to target legendary creature you control.",
     {"on": "entersBattlefield", "source": {"self": True}}, {**YOURS, "supertypes": ["Legendary"]}),
    ("Whenever equipped creature dies, attach this Equipment to target creature you control.",
     {"on": "dies", "source": {"of": "permanent", "relation": "host"}}, YOURS),
])
def test_an_equipment_attaching_itself_is_a_triggered_attach_of_self(text, trigger, to):
    card = _compile(text, EQUIPMENT)
    a = card["abilities"][0]
    assert a["trigger"] == trigger
    assert a["effects"] == [{"node": "attach", "attachment": {"self": True}, "to": to}]
    assert _supported(card).supported


def test_the_manifest_declares_the_attach_self_row():
    assert MANIFEST["v06"]["triggerTarget"]["implementsAlso"]["attach"]["slot"] == "to"
    assert MANIFEST["v06"]["triggerTarget"]["implementsAlso"]["attach"]["with"] == {"attachment": {"self": True}}
    assert "supertypes" in MANIFEST["v06"]["triggerTarget"]["fields"]


def test_without_implements_also_the_attach_self_is_refused_by_name():
    m = re.match(trigger_targets.ATTACH_SELF_REGEX, "When this Equipment enters, attach it to target creature you control.",
                 re.IGNORECASE)
    built = trigger_targets.build_attach_self(m, _without_also(), DSL)
    assert isinstance(built, Refused) and built.construct == "trigger_attach_self"
    # and the oracle, read from that manifest, does not take the shape either
    assert not _supported(_compile(m.group(0), EQUIPMENT), ManifestOracle(_without_also())).supported


def test_without_supertypes_a_legendary_target_is_refused_by_name():
    m = copy.deepcopy(MANIFEST)
    m["v06"]["triggerTarget"]["fields"].remove("supertypes")
    mt = re.match(trigger_targets.ATTACH_SELF_REGEX,
                  "When ~ enters, attach it to target legendary creature you control.", re.IGNORECASE)
    built = trigger_targets.build_attach_self(mt, m, DSL)
    assert isinstance(built, Refused) and built.construct == "trigger_attach_target"


@pytest.mark.parametrize("text", [
    "Whenever equipped creature dies, attach it to target creature you control.",   # "it" is the creature there
    "When this Equipment enters, attach it to target creature.",                     # not "you control"
    "When this Equipment enters, attach it to target creature an opponent controls.",
])
def test_neighbours_of_the_attach_self_are_not_read(text):
    m = re.match(trigger_targets.ATTACH_SELF_REGEX, text, re.IGNORECASE)
    assert m is None or trigger_targets.build_attach_self(m, MANIFEST, DSL) is None


# ------------------------------------------------------------------------------------------------- P065
def test_target_creature_gets_is_a_spell_pump():
    card = _compile("Target creature gets +3/+3 until end of turn.", "Instant")
    assert card["spell"] == {"targets": "targetCreature", "effects": [
        {"node": "pump", "target": {"mode": "target", "of": "permanent", "types": ["Creature"]}, "power": 3,
         "toughness": 3, "duration": "untilEndOfTurn"}]}
    assert _supported(card).supported


def test_target_creature_gains_is_a_spell_grant_keyword():
    card = _compile("Target creature gains indestructible until end of turn.", "Instant")
    assert card["spell"] == {"targets": "targetCreature", "effects": [
        {"node": "grantKeyword", "keywords": ["indestructible"], "duration": "untilEndOfTurn",
         "target": {"mode": "target", "of": "permanent", "types": ["Creature"]}}]}
    assert _supported(card).supported


@pytest.mark.parametrize("node,text", [("pump", "Target creature gets +2/+2 until end of turn."),
                                       ("grantKeyword", "Target creature gains flying until end of turn.")])
def test_without_the_spell_row_it_is_refused_by_name(node, text):
    m = copy.deepcopy(MANIFEST)
    m["spellTriples"] = [r for r in m["spellTriples"] if not (r["node"] == node and r["target"] == "targetCreature")]
    built = spell_targets.build(re.match(spell_targets.REGEX, text, re.IGNORECASE), m, grantable_keyword_tokens)
    assert isinstance(built, Refused) and built.construct == "spell_target_creature"


def test_a_computed_pump_is_refused_by_name():
    _, spell, _, residue, missing = parse_text(
        "Target creature gets +X/+X until end of turn, where X is the number of creatures you control.", DSL)
    assert spell is None and residue and [x["construct"] for x in missing] == ["variable_x"]


def test_a_group_pump_is_supported_from_the_spell_groups_entry():
    # P023 builds it. Engine 0.3.35 to 0.3.50: `spellTriples` had no group row for `pump`, so the oracle named it
    # Constraint. Engine 0.3.51 (DSL 0.35, `v06.spellGroups`, C6 batch 6) reads the group form: supported; with the entry
    # removed the old verdict comes back (ablation).
    card = _compile("Creatures you control get +1/+1 until end of turn.", "Instant")
    assert _supported(card).supported
    m = copy.deepcopy(MANIFEST)
    del m["v06"]["spellGroups"], m["v06"]["describedGroups"]     # from 0.52 the second table takes it too
    v = _supported(card, ManifestOracle(m))
    assert not v.supported and v.cause == "Constraint"


# ------------------------------------------------------------------------------------------------- R-5
@pytest.mark.parametrize("text,type_line", [
    ("When this Equipment enters, attach it to target creature you control.", EQUIPMENT),
    ("When Repin Probe enters, attach it to target legendary creature you control.", EQUIPMENT),
    ("Whenever equipped creature dies, attach this Equipment to target creature you control.", EQUIPMENT),
    ("Target creature gets +3/+3 until end of turn.", "Instant"),
    ("Target creature gains indestructible until end of turn.", "Instant"),
])
def test_the_engine_checker_accepts_the_new_shapes(text, type_line):
    require_checker_or_skip()
    rec = judge_card("Repin Probe", _scry(text, type_line), ORACLE, SCHEMA, DSL, True, MANIFEST)
    assert rec["fullySupported"], rec
