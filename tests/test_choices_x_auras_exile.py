"""C11 (ruling COMPILER-2026-12-24-c11): the seventeen deck cards, their new shapes, and the named refusals."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import deck_report  # noqa: E402
from mtg_compiler import auras, choices, events, exile_play, keywords, x_costs  # noqa: E402
from mtg_compiler.batch14 import parse_costs  # noqa: E402
from mtg_compiler.engine_checkcard import checker_available  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.patterns import parse_text  # noqa: E402
from mtg_compiler.search import Refused  # noqa: E402
from mtg_compiler.version import manifest_dsl  # noqa: E402
from text_check import judge, oracle_entries  # noqa: E402

DSL = manifest_dsl()
MAN = events._manifest()
REAL = oracle_entries()
CARDS = ["Return to Nature", "You Look Upon the Tarrasque", "Umezawa's Jitte", "Dawn's Truce", "Magmaquake",
         "Tyvar's Stand", "Klauth's Will", "Green Sun's Twilight", "Obelisk of Urd", "The Wandering Rescuer",
         "Path of Ancestry", "Ethereal Armor", "All That Glitters", "Ossification", "Cori Mountain Monastery",
         "Outpost Siege", "Dragonhawk, Fate's Tempest"]


@pytest.fixture(scope="module")
def judged():
    schema = json.loads((ROOT / f"schema/card-dsl.v{DSL}.json").read_text(encoding="utf-8"))
    oracle = ManifestOracle(MAN)
    return {n: deck_report.judge_card(n, REAL[n], oracle, schema, DSL, checker_available(), MAN) for n in CARDS}


def written(name: str) -> dict:
    card, residue = deck_report.compile_card(REAL[name], DSL, MAN)
    assert residue == []
    return card


@pytest.mark.parametrize("name", CARDS)
def test_deck_card_compiles_passes_and_reads_back_as_its_text(judged, name):
    rec = judged[name]
    assert (rec["residue"], rec["compilerVerdict"]) == ([], "supported"), rec["compilerReason"]
    if checker_available():
        assert rec["fullySupported"], rec["checkerReport"]
    assert judge(written(name), REAL[name])[0] == "match"


def test_balin_counts_its_own_entry_whether_or_not_it_is_a_dwarf():
    """603.2: "Balin or another Dwarf you control" is two sources."""
    source = written("Balin, Loremaster")["abilities"][0]["trigger"]["source"]
    assert source == {"anyOf": [{"self": True},
                                {"of": "permanent", "controller": "you", "subtypes": ["Dwarf"], "other": True}]}


def test_the_shapes():
    nature = written("Return to Nature")["spell"]["modes"]
    assert (nature["least"], nature["most"], [m["targets"] for m in nature["list"]]) == (
        1, 1, ["targetArtifact", "targetEnchantment", "targetCardInGraveyard"])
    assert written("Klauth's Will")["spell"]["modes"]["mostIf"] == {"most": 2, "if": {"condition": "controlsCommander"}}
    jitte = written("Umezawa's Jitte")["abilities"][1]
    assert "effects" not in jitte and [set(m) for m in jitte["modes"]["list"]] == [{"effects"}] * 3
    assert written("Dawn's Truce")["spell"]["gift"] == "card"
    assert written("Magmaquake")["spell"]["effects"][0]["amount"] == {"kind": "x"}
    twilight = written("Green Sun's Twilight")["spell"]["effects"][0]
    assert twilight["count"] == {"kind": "x", "plus": 1} and twilight["alternative"]["if"]["right"] == 5
    assert written("Obelisk of Urd")["keywords"] == ["convoke"]
    assert written("The Wandering Rescuer")["abilities"][0]["affected"]["state"] == ["tapped"]
    rider = written("Path of Ancestry")["abilities"][1]["effects"][0]["rider"]
    assert rider["spentOn"]["sharesTypeWith"] == "commander" and [e["node"] for e in rider["effects"]] == ["scry"]
    armor = written("Ethereal Armor")["abilities"]
    assert armor[0]["selector"] == {"of": "permanent", "types": ["Creature"]}
    assert written("All That Glitters")["abilities"][1]["power"]["of"]["anyTypes"] == ["Artifact", "Enchantment"]
    oss = written("Ossification")["abilities"]
    assert oss[0]["selector"] == {"of": "permanent", "types": ["Land"], "supertypes": ["Basic"], "controller": "you"}
    assert oss[1]["effects"][0]["until"] == "sourceLeaves"
    assert written("Cori Mountain Monastery")["abilities"][2]["effects"][0]["play"] == "untilEndOfYourNextTurn"
    assert [a.get("ifChosen") for a in written("Outpost Siege")["abilities"]] == [None, "Khans", "Dragons"]
    hawk = written("Dragonhawk, Fate's Tempest")["abilities"][0]["effects"]
    assert hawk[0]["count"]["of"]["stats"] == [{"stat": "power", "op": ">=", "value": 4}]
    assert hawk[1]["ability"]["effects"][0]["amount"] == {"kind": "stillExiled", "times": 2}


def test_an_x_amount_needs_an_x_in_the_cost():
    card, residue = deck_report.compile_card({**REAL["Magmaquake"], "mana_cost": "{R}{R}"}, DSL, MAN)
    assert card is None and residue == ["an amount is X but the mana cost has no {X}"]


def _without(path: str) -> dict:
    man = copy.deepcopy(MAN)
    node = man
    *head, last = path.split(".")
    for key in head:
        node = node[key]
    del node[last]
    return man


def _text(name: str) -> str:
    from mtg_compiler.normalize import normalize_card
    return normalize_card(REAL[name])["faces"][0]["oracle_text"]


@pytest.mark.parametrize("name, path, construct", [
    ("Return to Nature", "v06.modes", "modal_modes"),
    ("Dawn's Truce", "v06.modes", "gift"),
    ("Outpost Siege", "entryReplacements.chooseWord", "choose_word"),
])
def test_a_choice_the_manifest_does_not_list_is_refused_by_name(name, path, construct):
    got = choices.read_text(_text(name), _without(path), DSL, parse_text)
    assert [m["construct"] for m in got[4]] == [construct] and got[3]


@pytest.mark.parametrize("sentence, path, construct", [
    ("~ deals X damage to each creature without flying and each planeswalker.", "v06.xAmounts", "variable_x"),
    ("Destroy up to X target artifacts and/or enchantments.", "v06.xAmounts", "variable_x"),
])
def test_an_x_text_is_refused_by_name(sentence, path, construct):
    got = x_costs.spell_body(sentence, _without(path), DSL, parse_text)
    assert isinstance(got, Refused) and got.construct == construct


@pytest.mark.parametrize("sentence, path, construct", [
    ("{3}{R}, {T}: Exile the top card of your library. Until the end of your next turn, you may play that card.",
     "v06.effects.exileTop", "exile_top"),
    ("Whenever ~ enters or attacks, exile the top X cards of your library, where X is the number of creatures you "
     "control with power 4 or greater. You may play those cards until your next end step. At the beginning of your "
     "next end step, ~ deals 2 damage to each opponent for each of those cards that are still exiled.",
     "v06.delayedAfterExile", "delayed_after_exile"),
])
def test_an_exile_text_is_refused_by_name(sentence, path, construct):
    got = exile_play.read(sentence, _without(path), DSL, parse_costs)
    assert isinstance(got, Refused) and got.construct == construct


@pytest.mark.parametrize("sentence, path, construct", [
    ("Enchant creature.", "v06.enchant", "keyword_enchant"),
    ("Enchanted creature gets +1/+1 for each enchantment you control.", "v06.enchant", "keyword_enchant"),
    ("Other tapped creatures you control have hexproof.", "v06.filteredAffected.fieldsSince.state",
     "filtered_affected"),
    ("{T}: Add one mana of any color in your commander's color identity. When that mana is spent to cast a creature "
     "spell that shares a creature type with your commander, scry 1.", "v06.riderEffects", "mana_rider"),
])
def test_an_aura_static_or_rider_text_is_refused_by_name(sentence, path, construct):
    got = auras.read(sentence, _without(path), DSL, lambda t: (None, {}))
    assert isinstance(got, Refused) and got.construct == construct


def test_nothing_new_is_read_before_its_dsl():
    assert auras.read("Enchant creature.", MAN, "0.42", None) is None
    assert choices.read_text(_text("Return to Nature"), MAN, "0.42", parse_text) is None
    assert keywords.extract_keywords(["Convoke."], "0.42")[0] == []


def test_a_noun_card_with_a_targeted_trigger_keeps_the_one_selector():
    """O-31: the checker cannot drive a targeted two-part trigger, so Loran (itself legendary) stays as it was."""
    source = written("Loran, Disciple of History")["abilities"][0]["trigger"]["source"]
    assert "anyOf" not in source


def test_every_shape_new_in_dsl_043_is_read():
    nodes = []
    for name in CARDS:
        card = written(name)
        bodies = card.get("abilities", []) + [card.get("spell") or {}]
        bodies += [m for b in bodies for m in (b.get("modes") or {}).get("list", [])]
        nodes += [[e["node"] for e in b.get("effects", [])] for b in bodies]
    for row in MAN["v06"]["abilityShapes"]["shapes"]:
        if row["since"] == "0.43":
            want = [e["node"] for e in row["effects"]]
            assert any(n[i:i + len(want)] == want for n in nodes for i in range(len(n))), row["name"]


@pytest.mark.parametrize("bonus, power, toughness", [("+1/+0", 1, 0), ("+0/+2", 0, 2), ("+2/+2", 2, 2)])
def test_an_enchanted_bonus_reads_each_half_as_printed(bonus, power, toughness):
    """A zero half stays 0 (C4): "+1/+0 for each" is not +1/+1."""
    text = f"Enchant creature\nEnchanted creature gets {bonus} for each artifact you control."
    entry = {**REAL["All That Glitters"], "oracle_text": text}
    card, residue = deck_report.compile_card(entry, DSL, MAN)
    assert residue == [] and judge(card, entry)[0] == "match"
    static = next(a for a in card["abilities"] if a.get("static") == "modifyPT")
    for key, n in (("power", power), ("toughness", toughness)):
        got = static[key]
        assert got == 0 if n == 0 else (got["kind"], got.get("times", 1)) == ("count", n)
