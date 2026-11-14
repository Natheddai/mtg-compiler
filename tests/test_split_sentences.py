"""split_sentences: every newline is a paragraph boundary."""
from mtg_compiler.keywords import extract_keywords
from mtg_compiler.normalize import split_sentences


def test_keyword_line_is_split_from_next_paragraph():
    assert split_sentences("Flying\nWhenever ~ attacks, draw a card.") == [
        "Flying.", "Whenever ~ attacks, draw a card."]
    kws, _, remaining, _ = extract_keywords(split_sentences("Flying\nWhenever ~ attacks, draw a card."))
    assert "flying" in kws and remaining == ["Whenever ~ attacks, draw a card."]


def test_line_without_period_before_a_paragraph():
    assert split_sentences("Enchant creature\nEnchanted creature gets +1/+1.") == [
        "Enchant creature.", "Enchanted creature gets +1/+1."]
    assert split_sentences("{1}{R}: Level 2\nCreatures you control have haste.") == [
        "{1}{R}: Level 2.", "Creatures you control have haste."]


def test_negative_things_that_must_not_split():
    # Period-ended lines already split before the fix; they still give the same result.
    assert split_sentences("{T}: Add {G}.\nDraw a card.") == ["{T}: Add {G}.", "Draw a card."]
    # No newline, no split: a colon ability and a quoted ability stay whole.
    assert split_sentences("{T}: Add {G}.") == ["{T}: Add {G}."]
    # (a trailing period is appended after the closing quote, as before this fix)
    assert split_sentences('Creatures you control have "{T}: Add {G}."') == [
        'Creatures you control have "{T}: Add {G}.".']
    # Bullet modes still split on bullets, header stays its own sentence.
    assert split_sentences("Choose one —\n• Draw a card.\n• Gain 2 life.") == [
        "Choose one —.", "Draw a card.", "Gain 2 life."]
    assert split_sentences("") == []
