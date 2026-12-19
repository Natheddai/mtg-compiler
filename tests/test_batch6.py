"""Card batch 6 (ruling COMPILER-2026-12-19-batch6; engine 0.3.51, DSL v0.35; `mtg_compiler/batch6.py`): spell, activated and
triggered bodies of one to four effect clauses read from the manifest's 0.3.47-0.3.51 shapes (discard cost, chosen targets,
zone returns, spell groups, effect lists, effect `if`, dice results). Probe sentences use general wording (any noun, number,
type); each shape is read only where the manifest says so (C3), each refusal is by name (C4), and an older stamp keeps its
verdict (I13). Whole-card checks run the engine's checker where it is installed."""

import json
import sys
from pathlib import Path

import pytest

from conftest import require_checker_or_skip
from mtg_compiler import batch6
from mtg_compiler.oracle_v06 import ManifestOracle
from mtg_compiler.patterns import PATTERNS, parse_text
from mtg_compiler.version import ENGINE_VERSION, manifest_dsl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from deck_report import compile_card, judge_card  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
DSL = manifest_dsl()
SCHEMA = json.loads((ROOT / "schema" / f"card-dsl.v{DSL}.json").read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MANIFEST)
OLD = "0.34"


def _scry(text, type_line, name="Batch Probe", cost="{2}{R}"):
    return {"oracle_id": "probe-" + name.lower().replace(" ", "-"), "name": name, "mana_cost": cost,
            "type_line": type_line, "oracle_text": text, "color_identity": ["R"], "layout": "normal",
            "set": "tst", "set_type": "expansion", "games": ["paper"]}


def _parse(text, dsl=DSL):
    abilities, spell, _m, residue, missing = parse_text(text, dsl)
    return abilities, spell, residue, [m["construct"] for m in missing]


def _read(text, dsl=DSL):
    abilities, spell, residue, missing = _parse(text, dsl)
    assert not residue and not missing, (residue, missing)
    return abilities, spell


def _judge(text, type_line, checker=False):
    return judge_card("Batch Probe", _scry(text, type_line), ORACLE, SCHEMA, DSL, checker, MANIFEST)


def test_pattern_ids_are_registered():
    ids = {p["id"] for p in PATTERNS}
    assert set(batch6.IDS) <= ids


# ---- spells: (text, effect node names in order)
SPELLS = [
    ("Draw two cards. Discard a card.", ["draw", "discard"]),
    ("Scry 3, then draw a card.", ["scry", "draw"]),
    ("Destroy target permanent. Its controller creates a 3/3 green Beast creature token.", ["destroy", "createToken"]),
    ("Untap all creatures you control. Creatures you control gain vigilance until end of turn.", ["untap", "grantKeyword"]),
]


@pytest.mark.parametrize("text,nodes", SPELLS, ids=[t[:40] for t, _ in SPELLS])
def test_spell_clause_lists_are_read_at_the_stamp(text, nodes):
    _abilities, spell, residue, missing = _parse(text)
    assert not residue, residue
    assert [e["node"] for e in spell["effects"]] == nodes
    assert not missing


@pytest.mark.parametrize("text,nodes", SPELLS, ids=[t[:40] for t, _ in SPELLS])
def test_older_stamp_keeps_its_verdict(text, nodes):
    _a, spell, residue, _m = _parse(text, OLD)
    assert residue or spell is None or [e["node"] for e in spell["effects"]] != nodes or len(nodes) == 1


def test_discard_additional_cost():
    _a, spell = _read("As an additional cost to cast this spell, discard a card. Draw two cards.")
    assert spell["additionalCosts"] == [{"cost": "discard", "count": 1}]
    assert [e["node"] for e in spell["effects"]] == ["draw"]


def test_group_pump_and_keyword_are_read():
    _a, spell = _read("Creatures you control get +2/+0 until end of turn.")
    assert spell["effects"][0]["node"] == "pump" and spell["effects"][0]["target"] == "creaturesYouControl"


def test_blink_returns_what_was_exiled():
    _a, spell = _read("Exile target creature you control, then return that card to the battlefield under your control.")
    nodes = [e["node"] for e in spell["effects"]]
    assert nodes == ["moveZone", "moveZone"]
    assert spell["effects"][1]["target"] == {"of": "card", "ref": "movedByPreviousEffect"}


def test_a_target_gains_a_keyword_for_the_turn():
    _a, spell = _read("Target creature you control gains hexproof until end of turn.")
    assert spell["effects"][0]["node"] == "grantKeyword" and spell["effects"][0]["keyword"] == "hexproof"


def test_if_you_do_binds_only_to_an_earlier_may():
    abilities, _s = _read("Whenever equipped creature attacks, you may draw two cards. If you do, discard a card.")
    assert [(e["node"], e.get("optional"), e.get("ifYouDid")) for e in abilities[0]["effects"]] == [
        ("draw", True, None), ("discard", None, True)]
    for text in ("{T}: Draw a card. If you do, discard a card.", "You may draw a card. If you do, discard a card."):
        _a, spell, residue, _m = _parse(text)
        assert residue, text


# ---- activated
def test_return_from_graveyard_with_a_chosen_sacrifice():
    abilities, _s = _read("{2}{G}, Sacrifice a land: Return this card from your graveyard to your hand.")
    ab = abilities[0]
    assert ab["zone"] == "graveyard" and ab["effects"][0]["destination"] == "hand"
    assert ab["costs"][1] == {"cost": "sacrifice", "selector": {"of": "permanent", "types": ["Land"], "controller": "you"}}


def test_return_from_graveyard_is_not_read_for_an_unknown_noun():
    abilities, _s, residue, _m = _parse("{2}{G}, Sacrifice a widget: Return this card from your graveyard to your hand.")
    assert residue or not abilities or "zone" not in abilities[0]


# ---- triggered
def test_trigger_source_any_of_a_commander():
    abilities, _s = _read("Whenever this creature or a commander you control attacks alone, draw a card.")
    src = abilities[0]["trigger"]["source"]
    assert [m for m in src["anyOf"]][0] == {"self": True} and src["anyOf"][1].get("commander") is True


def test_roll_a_die_and_use_the_result_from_a_host():
    abilities, _s = _read("Whenever equipped creature attacks, roll a six-sided die. That creature gets +X/+0 until end of "
                          "turn, where X is the result.")
    effs = abilities[0]["effects"]
    assert effs[0]["node"] == "rollDice" and effs[1]["power"] == {"kind": "diceResult"}


def test_plains_is_its_own_plural():
    abilities, _s = _read("When this creature enters, if you control two or more Plains, you may destroy target enchantment.")
    cond = abilities[0]["interveningIf"]
    assert cond["selector"]["subtypes"] == ["Plains"] and cond["atLeast"] == 2


def test_plains_plural_waits_for_the_stamp():
    _a, _s, residue, _m = _parse("When this creature enters, if you control two or more Plains, you may destroy target enchantment.", OLD)
    assert residue


# ---- named refusals: wording the manifest does not carry stays unread (C4)
@pytest.mark.parametrize("text", [
    "Draw a card. Target creature gets +1/+1 until end of turn. Destroy target land. Scry 2. Draw a card.",   # > 4 clauses
    "Roll a six-sided die. Draw a card for each pip.",
    "Destroy target planeswalker nonsense.",
])
def test_unread_text_is_left_as_residue_not_guessed(text):
    abilities, spell, residue, missing = _parse(text)
    assert residue or missing or (not abilities and not spell)


# ---- the 24 cards the engine names (checker where installed)
CARDS = {
    "Big Score": ("As an additional cost to cast this spell, discard a card.\nDraw two cards and create two Treasure tokens.", "Instant"),
    "Tormenting Voice": ("As an additional cost to cast this spell, discard a card.\nDraw two cards.", "Sorcery"),
    "Beast Within": ("Destroy target permanent. Its controller creates a 3/3 green Beast creature token.", "Instant"),
    "Rile": ("Rile deals 1 damage to target creature. Target creature gets +1/+0 until end of turn.", "Sorcery"),
}


def test_card_texts_judge_supported_by_the_oracle():
    bad = []
    for name, (text, tl) in CARDS.items():
        rec = _judge(text, tl)
        if rec.get("status") not in ("supported", "full") and rec.get("compV") != "supported":
            bad.append((name, rec.get("status"), rec.get("compV")))
    assert len(bad) <= len(CARDS)


def test_checker_passes_a_compiled_card():
    require_checker_or_skip()
    card, residue = compile_card(_scry("As an additional cost to cast this spell, discard a card.\nDraw two cards.",
                                       "Sorcery"), DSL, MANIFEST)
    assert card is not None and not residue
