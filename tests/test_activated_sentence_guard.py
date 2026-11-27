"""O-12 (ruling 2026-11-27-9665132 item 2): a sentence that follows an activated ability on the same
oracle line is part of that ability's effect, or it is residue. It is never a separate ability or spell."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import deck_report as dr  # noqa: E402
from mtg_compiler.normalize import mark_after_activated, normalize_card, split_sentences  # noqa: E402
from mtg_compiler.patterns import parse_text  # noqa: E402

BY_NAME = dr._oracle_by_name([ROOT / "data/oracle/corpus-oracle.json", ROOT / "data/oracle/precon-oracle.json"])


def _text(name):
    """The card's oracle text from the local data, normalised as the compile path does it."""
    return normalize_card(BY_NAME[name])["faces"][0]["oracle_text"]


def test_pristine_talisman_second_sentence_is_residue_not_a_spell():
    abilities, spell, modes, residue, _missing = parse_text(_text("Pristine Talisman"), "0.12")
    assert spell is None and modes is None
    assert residue == ["You gain 1 life."]
    assert [a["kind"] for a in abilities] == ["activated"]


def test_two_separate_lines_still_give_two_abilities():
    abilities, spell, _modes, residue, missing = parse_text(_text("Hedron Archive"), "0.12")
    assert (spell, residue, missing) == (None, [], [])
    assert [a["kind"] for a in abilities] == ["activated", "activated"]


@pytest.mark.parametrize("text", [
    "{T}: Add {C}. Creatures you control get +1/+1.",           # would be a separate static
    "{1}, {T}: Draw a card. Draw a card.",                      # would be a spell
    "{1}: Frobnicate. Draw a card.",                            # first sentence unrecognised: still bound
    "{T}: Add {C}. You gain 1 life. Draw a card.",              # every later sentence
])
def test_no_later_sentence_on_an_activated_line_is_parsed_on_its_own(text):
    abilities, spell, _modes, residue, _missing = parse_text(text, "0.12")
    later = split_sentences(text)[1:]
    assert spell is None and len(abilities) <= 1
    assert [r for r in residue if r in later] == later


def test_residue_keeps_text_order():
    text = "{T}: Add {C}. You gain 1 life.\nFrobnicate."
    assert parse_text(text, "0.12")[3] == ["You gain 1 life.", "Frobnicate."]


def test_a_repeated_residue_sentence_keeps_each_of_its_places():
    text = "Frobnicate.\nZap.\nFrobnicate."
    assert parse_text(text, "0.12")[3] == ["Frobnicate.", "Zap.", "Frobnicate."]


def test_a_sentence_before_the_activated_one_and_the_next_line_are_not_bound():
    assert mark_after_activated("A. {T}: B. C.\nD.") == [
        ("A.", False), ("{T}: B.", False), ("C.", True), ("D.", False)]


def test_a_colon_inside_quotes_does_not_bind():
    assert mark_after_activated('Creatures have "x: y" now. D.') == [
        ('Creatures have "x: y" now.', False), ("D.", False)]


def test_marking_splits_exactly_like_split_sentences_on_every_local_card():
    texts = {n: c["oracle_text"] for n, c in BY_NAME.items() if c.get("oracle_text")}
    assert len(texts) > 700
    assert [n for n, t in texts.items() if [s for s, _ in mark_after_activated(t)] != split_sentences(t)] == []
