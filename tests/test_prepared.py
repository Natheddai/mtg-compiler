"""Prepare spells and Lorehold Archivist (ruling COMPILER-2026-12-26-yojimbo-lorehold): `mtg_compiler/prepared.py`,
P229-P230."""

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mtg_compiler import patterns, prepared  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.search import Refused  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402
from deck_report import compile_card  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
DSL = MANIFEST["dsl"]
UPKEEP = ("At the beginning of your upkeep, if there are {n} or more {of}cards in your graveyard, this creature "
          "becomes prepared.")
COPY = "Exile target {of} card from your graveyard. Create a token that's a copy of it."


def parsed(text, dsl=DSL):
    a, spell, _, residue, missing = patterns.parse_text(text, dsl)
    return a, spell, residue, [m["construct"] for m in missing]


def card(creature="", spell=None, **extra):
    front = {"name": "Front", "type_line": "Creature — Dwarf", "mana_cost": "{1}{W}", "power": "2", "toughness": "1",
             "oracle_text": creature or UPKEEP.format(n="two", of="creature "), **extra}
    back = {"name": "Back", "type_line": "Sorcery", "mana_cost": "{2}{W}",
            "oracle_text": spell or COPY.format(of="creature")}
    return {"name": "Front // Back", "layout": "prepare", "oracle_id": "t", "color_identity": ["W"],
            "type_line": front["type_line"] + " // " + back["type_line"], "card_faces": [front, back], "keywords": []}


@pytest.mark.parametrize("n,of,selector,count", [
    ("three", "artifact and/or creature ", {"anyTypes": ["Artifact", "Creature"]}, 3),
    ("five", "creature ", {"types": ["Creature"]}, 5),
    ("two", "", {}, 2),
])
def test_the_graveyard_count_and_its_cards_come_from_the_text(n, of, selector, count):
    a, _, residue, missing = parsed(UPKEEP.format(n=n, of=of))
    assert residue == [] and missing == []
    ability, = a
    assert ability["trigger"] == {"on": "upkeep", "source": {"controller": "you", "of": "any"}}
    assert ability["effects"] == [{"node": "becomePrepared", "target": {"self": True}}]
    assert ability["interveningIf"] == {"condition": "graveyardCount", "atLeast": count, "selector": {
        "of": "card", "zone": "graveyard", "controller": "you", **selector}}


@pytest.mark.parametrize("of,selector", [("artifact or creature", {"anyTypes": ["Artifact", "Creature"]}),
                                         ("creature", {"types": ["Creature"]})])
def test_the_spell_copies_the_card_it_exiles(of, selector):
    _, spell, residue, missing = parsed(COPY.format(of=of))
    assert residue == [] and missing == []
    assert spell["targets"] == "targetCardInGraveyard"
    assert spell["effects"] == [
        {"node": "moveZone", "destination": "exile", "target": {
            "of": "card", "zone": "graveyard", "mode": "target", "controller": "you", **selector}},
        {"node": "copyPermanent", "target": {"of": "card", "ref": "movedByPreviousEffect"}}]


@pytest.mark.parametrize("text", [
    "This creature enters prepared.",
    "At the beginning of your upkeep, this creature becomes unprepared.",
    "At the beginning of your upkeep, if you control a Dwarf, this creature becomes prepared.",
])
def test_other_ways_of_being_prepared_stay_unread(text):
    a, _, residue, missing = parsed(text)
    assert a == [] and (residue or missing)


@pytest.mark.parametrize("name", ["becomePrepared", "exileCardThenCopy"])
def test_without_its_manifest_shape_a_half_is_refused(name):
    man = copy.deepcopy(MANIFEST)
    shapes = man["v06"]["abilityShapes"]["shapes"]
    man["v06"]["abilityShapes"]["shapes"] = [s for s in shapes if s["name"] != name]
    text = UPKEEP.format(n="two", of="") if name == "becomePrepared" else COPY.format(of="creature")
    got = prepared.read(text, man, DSL, lambda t: patterns._read_sentence(t, DSL)[1])
    assert isinstance(got, Refused), got


def test_a_prepare_card_keeps_both_halves():
    got, phrases = compile_card(card(), DSL, MANIFEST)
    assert phrases == []
    assert got["layout"] == "prepare" and got["manaCost"] == "{1}{W}" and (got["power"], got["toughness"]) == (2, 1)
    assert got["prepare"]["name"] == "Back" and got["prepare"]["manaCost"] == "{2}{W}"
    assert got["prepare"]["types"] == ["Sorcery"] and got["prepare"]["spell"]["effects"]
    assert ManifestOracle(MANIFEST).check(got, "0.49").supported


@pytest.mark.parametrize("args,said", [
    ({"spell": "Frobnicate the moon."}, "Frobnicate"),
    ({"creature": "Frobnicate the moon."}, "Frobnicate"),
    ({"creature": "{T}: Draw a card."}, "nothing on the card makes it prepared"),
])
def test_half_a_prepare_card_is_no_card(args, said):
    got, phrases = compile_card(card(**args), DSL, MANIFEST)
    assert got is None and any(said.lower() in p.lower() for p in phrases), phrases


def test_without_the_prepare_table_the_layout_is_refused_by_name():
    man = copy.deepcopy(MANIFEST)
    del man["v06"]["prepare"]
    got, phrases = compile_card(card(), DSL, man)
    assert got is None and "layout 'prepare'" in phrases[0]


def test_lorehold_archivist_compiles_whole():
    scry = next(c for c in json.loads((ROOT / "data" / "oracle" / "corpus-oracle.json").read_text("utf-8"))["data"]
                if c["name"].startswith("Lorehold Archivist"))
    got, phrases = compile_card(scry, DSL, MANIFEST)
    assert phrases == []
    assert got["keywords"] == ["first_strike"] and got["colorIdentity"] == ["R", "W"]
    assert got["abilities"][0]["interveningIf"]["atLeast"] == 3


def test_the_text_check_reads_both_halves_and_flags_a_wrong_count():
    import text_check
    scry = text_check.oracle_entries()["Lorehold Archivist // Restore Relic"]
    card, _ = compile_card(scry, DSL, MANIFEST)
    assert text_check.judge(card, scry) == ("match", [], [])
    wrong = json.loads(json.dumps(card))
    wrong["abilities"][0]["interveningIf"]["atLeast"] = 2
    assert text_check.judge(wrong, scry)[0] == "flag"
