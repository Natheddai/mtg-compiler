"""Sagas and Summon: Yojimbo (ruling COMPILER-2026-12-26-yojimbo-lorehold): `mtg_compiler/sagas.py`, P225-P228."""

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mtg_compiler import patterns, sagas  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.search import Refused  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402
from deck_report import compile_card  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
DSL = MANIFEST["dsl"]
YOU = {"controller": "you", "of": "player"}  # as written by P226-P228; other readers leave the "you" shorthand
REMINDER = "(As this Saga enters and after your draw step, add a lore counter. Sacrifice after {last}.)\n"


def parsed(text, dsl=DSL):
    a, _, _, residue, missing = patterns.parse_text(text, dsl)
    return a, residue, [m["construct"] for m in missing]


def only(text):
    a, residue, missing = parsed(text)
    assert residue == [] and missing == [], (residue, missing)
    return a


def saga(body, last="III", **extra):
    return {"name": "Test Saga", "layout": "saga", "oracle_id": "t", "mana_cost": "{1}{W}", "colors": ["W"],
            "color_identity": ["W"], "type_line": "Enchantment — Saga", "oracle_text": REMINDER.format(last=last) + body,
            "keywords": [], **extra}


def test_chapters_keep_their_numbers_and_take_triggered_effects():
    a = only("I — Draw two cards.\nII, III — You gain 3 life.")
    assert [x["chapters"] for x in a] == [[1], [2, 3]]
    assert [x["kind"] for x in a] == ["chapter", "chapter"]
    assert a[0]["effects"] == [{"node": "draw", "count": 2, "target": "you"}]
    assert a[1]["effects"] == [{"node": "gainLife", "amount": 3, "target": "you"}]


@pytest.mark.parametrize("text,construct", [
    ("I — Draw a card.\nIII — Draw a card.", "saga_order"),
    ("II — Draw a card.", "saga_order"),
    ("Read ahead (Choose a chapter.)\nI — Draw a card.", "saga_read_ahead"),
    ("I — Draw a card.\nII — Put a lore counter on target Saga you control.", "saga_lore"),
    ("I — Draw a card.\nII — Frobnicate the moon.", "saga_chapter"),
])
def test_a_saga_is_refused_whole_and_by_name(text, construct):
    a, residue, missing = parsed(text)
    assert a == [] and residue and construct in missing


def test_one_unread_chapter_emits_no_ability_at_all():
    a, residue, _ = parsed("I — Draw a card.\nII — Frobnicate the moon.\nIII — You gain 1 life.")
    assert a == [] and residue == ["II — Frobnicate the moon."]


def test_the_reminder_must_sacrifice_after_the_last_chapter():
    good = compile_card(saga("I — Draw a card.\nII — You gain 1 life.", "II"), DSL, MANIFEST)
    bad = compile_card(saga("I — Draw a card.\nII — You gain 1 life.", "III"), DSL, MANIFEST)
    assert good[0] and good[1] == []
    assert bad[0] is None and "sacrifices after III" in bad[1][0]


def test_a_saga_with_another_face_is_refused_by_name():
    faces = [{"name": "Front", "type_line": "Creature — Human", "mana_cost": "{W}", "power": "1", "toughness": "1",
              "oracle_text": "{T}: Draw a card."},
             {"name": "Back", "type_line": "Enchantment — Saga", "mana_cost": "",
              "oracle_text": REMINDER.format(last="I") + "I — Draw a card."}]
    card, phrases = compile_card(saga("", layout="transform", name="Front // Back", type_line="Creature // Enchantment",
                                      card_faces=faces), DSL, MANIFEST)
    assert card is None and any("Saga" in p for p in phrases), phrases


@pytest.mark.parametrize("text,effects", [
    ("I — Exile target artifact, enchantment, or tapped creature an opponent controls.",
     [{"node": "moveZone", "destination": "exile", "target": {
         "mode": "target", "of": "permanent", "controller": "opponent",
         "anyOf": [{"types": ["Artifact"]}, {"types": ["Enchantment"]},
                   {"types": ["Creature"], "state": ["tapped"]}]}}]),
    ("I — Until your next turn, creatures can't attack you unless their controller pays {3} for each of those "
     "creatures.",
     [{"node": "attackCost", "cost": "{3}", "target": YOU, "duration": "untilYourNextTurn"}]),
    ("I — Create X Treasure tokens, where X is the number of opponents who control a creature with power 7 or greater.",
     [{"node": "createToken", "predefined": "Treasure", "count": {"kind": "opponentsWhoControl", "of": {
         "of": "permanent", "types": ["Creature"], "stats": [{"stat": "power", "op": ">=", "value": 7}]}},
       "target": YOU}]),
])
def test_yojimbos_effects_take_their_numbers_from_the_text(text, effects):
    a, = only(text)
    assert a["effects"] == effects
    assert parsed(text, "0.48")[1], "read before DSL 0.49"


def test_the_same_effects_are_read_under_another_trigger_head():
    a, = only("Whenever ~ attacks, until your next turn, creatures can't attack you unless their controller pays {1} "
              "for each of those creatures.")
    assert a["kind"] == "triggered" and a["trigger"]["on"] == "attacks" and a["effects"][0]["cost"] == "{1}"


@pytest.mark.parametrize("text", [
    "I — Exile target artifact, enchantment, or creature an opponent controls.",
    "I — Exile target artifact, enchantment, or tapped creature you control.",
    "I — Create X Treasure tokens, where X is the number of creatures with power 4 or greater your opponents control.",
])
def test_a_near_wording_is_not_taken_for_yojimbos(text):
    a, residue, missing = parsed(text)
    assert a == [] and (residue or missing)


@pytest.mark.parametrize("name,text", [
    ("exileOpponentsArtifactEnchantmentOrTappedCreature",
     "When ~ enters, exile target artifact, enchantment, or tapped creature an opponent controls."),
    ("attackCostUntilYourNextTurn", "When ~ enters, until your next turn, creatures can't attack you unless their "
                                    "controller pays {2} for each of those creatures."),
])
def test_without_its_manifest_shape_an_effect_is_refused(name, text):
    man = copy.deepcopy(MANIFEST)
    shapes = man["v06"]["abilityShapes"]["shapes"]
    man["v06"]["abilityShapes"]["shapes"] = [s for s in shapes if s["name"] != name]
    got = sagas.read(text, man, DSL, lambda t: patterns._read_sentence(t, DSL)[1])
    assert isinstance(got, Refused), got


def test_without_the_saga_table_no_chapter_is_read():
    man = copy.deepcopy(MANIFEST)
    del man["v06"]["sagas"]
    assert sagas.read_text("I — Draw a card.", man, DSL, patterns.parse_text) is None


def test_yojimbo_compiles_whole_and_the_oracle_supports_it():
    scry = next(c for c in json.loads((ROOT / "data" / "oracle" / "slow-samurai-oracle.json").read_text("utf-8"))["data"]
                if c["name"] == "Summon: Yojimbo")
    card, phrases = compile_card(scry, DSL, MANIFEST)
    assert phrases == []
    assert card["keywords"] == ["vigilance"]
    assert [a["chapters"] for a in card["abilities"]] == [[1], [2, 3], [4]]
    assert ManifestOracle(MANIFEST).check(card, "0.49").supported


def test_the_text_check_reads_chapters_and_flags_a_wrong_one():
    import text_check
    scry = text_check.oracle_entries()["Summon: Yojimbo"]
    card, _ = compile_card(scry, DSL, MANIFEST)
    assert text_check.judge(card, scry) == ("match", [], [])
    wrong = copy.deepcopy(card)
    wrong["abilities"][1]["chapters"] = [2]
    assert text_check.judge(wrong, scry)[0] == "flag"
