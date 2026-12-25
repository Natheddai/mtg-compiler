"""Ruling 2026-11-25: a legendary card's short name (the part before the comma) is a self-reference.

Substituted only when the card is legendary, and not when the short form is part of another card's name in the same
line. A non-legendary card with a comma name stays literal.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import ranking_blockers as ur  # noqa: E402
from mtg_compiler.normalize import normalize_card, substitute_tilde  # noqa: E402
from mtg_compiler.roundtrip_v06 import Vocabulary, oracle_clean, roundtrip  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
NAME = "Dwalin, Weaponmaster"
LEG = "Legendary Creature — Dwarf"


def sub(text, legendary=True, name=NAME):
    return substitute_tilde(text, name, legendary=legendary)


def test_a_legendary_short_name_becomes_a_self_reference():
    assert sub("Whenever Dwalin enters or attacks, draw a card.") == "Whenever ~ enters or attacks, draw a card."
    assert sub("Dwalin's power is 2.") == "~'s power is 2."
    assert sub("Whenever Dwalin attacks, Dwalin gets +1/+0.") == "Whenever ~ attacks, ~ gets +1/+0."


def test_the_full_name_is_still_substituted_first():
    assert sub("Whenever Dwalin, Weaponmaster attacks, draw a card.") == "Whenever ~ attacks, draw a card."
    assert sub("Whenever Dwalin, Weaponmaster attacks, Dwalin gets +1/+0.") == "Whenever ~ attacks, ~ gets +1/+0."


def test_a_non_legendary_card_with_a_comma_name_stays_literal():
    text = "Whenever Dwalin enters or attacks, draw a card."
    assert sub(text, legendary=False) == text
    assert substitute_tilde(text, NAME) == text                      # the default is the old behaviour


def test_a_name_without_a_comma_has_no_short_form():
    assert sub("Rune gets +1/+0.", name="Rune Mare") == "Rune gets +1/+0."
    # CR 201.5c: a trigger about the card does name it by its first name ("When Dáin enters", Dáin Ironfoot)
    assert sub("Whenever Rune enters, draw a card.", name="Rune Mare") == "Whenever ~ enters, draw a card."
    assert sub("When Rune Mare enters, draw.", name="Rune Mare") == "When ~ enters, draw."


def test_the_short_form_is_not_substituted_inside_another_cards_name():
    for text in ("Search for a card named Dwalin Ironfist.", 'Create a copy of a card named "Dwalin".',
                 "Whenever Dwalinesque creatures attack, draw a card.", "Whenever dwalin attacks, draw a card."):
        assert "~" not in sub(text), text
    # the guard is per occurrence: the self-reference in the same line is still substituted
    assert sub("Dwalin gets +1/+0 for each card named Dwalin Ironfist.") == "~ gets +1/+0 for each card named Dwalin Ironfist."


def test_normalize_card_uses_the_type_line():
    def card(type_line):
        return {"name": NAME, "type_line": type_line, "oracle_text": "Whenever Dwalin attacks, draw a card.", "mana_cost": "{1}{R}"}
    assert "~" in json.dumps(normalize_card(card(LEG)), ensure_ascii=False)
    assert "Dwalin attacks" in json.dumps(normalize_card(card("Creature — Dwarf")), ensure_ascii=False)


def test_oracle_clean_and_the_round_trip_take_the_type_line():
    text = "Whenever Dwalin attacks, draw a card."
    assert oracle_clean(text, NAME, type_line=LEG) == "Whenever ~ attacks, draw a card."
    assert oracle_clean(text, NAME, type_line="Creature — Dwarf") == text
    assert oracle_clean(text, NAME) == text
    vocab = Vocabulary(MANIFEST)
    card = {"name": NAME, "abilities": [{"kind": "triggered", "trigger": {"on": "attacks", "source": {"self": True}},
                                         "effects": [{"node": "draw", "target": {"controller": "you", "of": "player"}, "count": 1}]}]}
    assert roundtrip(card, text, vocab, type_line=LEG)["hard"] == []


def test_the_ranking_reads_a_legendary_short_name_as_tilde_and_names_nothing_for_it():
    text = "Whenever Dwalin enters or attacks, draw a card."
    assert ur.blockers(text, NAME, LEG, MANIFEST, ()) == frozenset()
    got = ur.blockers(text, NAME, "Creature — Dwarf", MANIFEST, ())          # non-legendary: stays literal, blocked
    assert got and "name:short-reference" not in got
