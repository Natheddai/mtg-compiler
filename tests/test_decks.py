"""Deck parser: every form in data/decks/, and the hard-error cases."""

import unicodedata
from pathlib import Path

import pytest

from mtg_compiler.decks import DeckError, load_deck, load_decks, parse_deck_text

ROOT = Path(__file__).resolve().parents[1]
DECKS = ROOT / "data" / "decks"
# For counting in tests only; the corpus decides "basic" from oracle data.
BASIC_NAMES = {"Plains", "Island", "Swamp", "Mountain", "Forest", "Wastes"}


def _parse(text):
    return parse_deck_text(text, source="t.txt", slug="t")


# --- the three real decks ----------------------------------------------------

@pytest.mark.parametrize("slug,lines,unique_nonbasic,basics,commander", [
    ("dain", 81, 79, 21, "Dáin of the Ancient Halls"),
    ("frodo", 77, 76, 24, "Frodo, Determined Hero"),
    ("vrondiss", 79, 77, 23, "Vrondiss, Rage of Ancients"),
    ("slow_samurai", 74, 73, 27, "Konda, Lord of Eiganjo"),     # an Archidekt export: section headers, see below
])
def test_real_decks_parse(slug, lines, unique_nonbasic, basics, commander):
    deck = load_deck(DECKS / f"{slug}.txt")
    assert deck.slug == slug
    assert len(deck.lines) == lines
    assert deck.total == 100
    assert len([n for n in deck.names if n not in BASIC_NAMES]) == unique_nonbasic
    assert sum(l.qty for l in deck.lines if l.name in BASIC_NAMES) == basics
    assert deck.commander.name == commander
    assert all(unicodedata.is_normalized("NFC", n) for n in deck.names)


def test_load_decks_sorted_and_counts_match_reviewer():
    decks = load_decks(DECKS)
    assert [d.slug for d in decks] == ["dain", "frodo", "slow_samurai", "vrondiss"]
    sets = {d.slug: {n for n in d.names if n not in BASIC_NAMES} for d in decks}   # the first three reviewer decks
    assert len(sets["dain"] | sets["frodo"] | sets["vrondiss"]) == 218   # 217 before Frodo v2
    assert len(sets["dain"] & sets["frodo"]) == 11   # 12 before Frodo v2
    assert len(sets["dain"] & sets["vrondiss"]) == 2
    assert len(sets["frodo"] & sets["vrondiss"]) == 2


def test_archidekt_section_headers_are_ignored_and_nothing_else_is():
    deck = _parse("Commander\n1x Boss (afc) 4 [Commander{top}]\n\nMainboard\n1x Card (cmr) 1 [Ramp]\n")
    assert [l.name for l in deck.lines] == ["Boss", "Card"] and deck.commander.name == "Boss"
    for header in ("mainboard", "Sideboard", "Maybeboard"):
        with pytest.raises(DeckError, match=r"not a deck line"):
            _parse(f"1x Boss (afc) 4 [Commander]\n{header}\n1x Card (cmr) 1\n")


def test_both_commander_tag_forms():
    by = {d.slug: d.commander for d in load_decks(DECKS)}
    assert by["dain"].categories == "Commander"
    assert by["frodo"].categories == "Commander{top}"
    assert by["vrondiss"].categories == "Commander{top}"


def test_double_faced_names_kept_whole():
    names = set().union(*(d.names for d in load_decks(DECKS)))
    for n in ("Bofur, Reliable Guardian // Concerted Care",
              "Glóin the Mighty // Easy Pickings",
              "Lorehold Archivist // Restore Relic",
              "Path of Mettle // Metzali, Tower of Triumph"):
        assert n in names


def test_non_ascii_names_exact_never_folded():
    names = set().union(*(d.names for d in load_decks(DECKS)))
    for n in ("Dáin of the Ancient Halls", "Fíli the Pathfinder",
              "Kíli the Resourceful", "Glóin, Dwarf Emissary", "Dúnedain Blade"):
        assert n in names
    assert "Dain of the Ancient Halls" not in names


def test_list_collector_numbers_foil_and_categories():
    frodo = {l.name: l for l in load_deck(DECKS / "frodo.txt").lines}
    feat = frodo["Feat of Resistance"]
    assert (feat.set_code, feat.collector, feat.finish,
            feat.categories) == ("plst", "KTK-10", None, "Protection")
    law = frodo["Rule of Law"]                     # added by hand: no printing chosen
    assert (law.set_code, law.collector, law.finish, law.categories) == (None, None, None, "Stax")
    vr = {l.name: l for l in load_deck(DECKS / "vrondiss.txt").lines}
    assert vr["Klauth, Unrivaled Ancient"].finish == "F"
    assert vr["Vrondiss, Rage of Ancients"].finish == "F"
    assert vr["Vrondiss, Rage of Ancients"].is_commander
    dain = {l.name: l for l in load_deck(DECKS / "dain.txt").lines}
    assert dain["Aerial Responder"].collector == "E01-2"
    assert dain["Mountain"].qty == 10


# --- each form, synthetic ------------------------------------------------------

def test_forms():
    deck = _parse(
        "1x Sol Ring (cmr) 263 [Ramp]\n"
        "1 Sol Talisman (mh3) 7\n"                   # no 'x', no category
        "1x Foil Card (afc) 50 *F* [Ramp]\n"
        "1x Etched Card (cmr) 600 *E*\n"
        "1x A // B (hob) 6 [Creature]\n"
        "1x Some Card (plst) MM2-8 [Equipment Support]\n"
        "\n"
        "12x Forest (dsk) 286 [Land]\n"
        "1x Boss (afc) 4 [Commander]\n")
    by = {l.name: l for l in deck.lines}
    assert by["Sol Talisman"].categories is None
    assert by["Foil Card"].finish == "F" and by["Etched Card"].finish == "E"
    assert "A // B" in by and by["Some Card"].collector == "MM2-8"
    assert by["Some Card"].categories == "Equipment Support"
    assert by["Forest"].qty == 12 and deck.total == 19  # 7 singles + 12
    assert deck.commander.name == "Boss"
    assert by["Forest"].lineno == 8  # blank line counted, not skipped silently


def test_a_line_may_leave_out_the_printing():
    deck = _parse("1x Boss [Commander{top}]\n1x Rule of Law [Stax]\n1 Sol Ring\n"
                  "1x Card (cmr) 1 [Ramp]\n1x Dawn's Truce\n")
    by = {l.name: l for l in deck.lines}
    assert deck.commander.name == "Boss" and deck.total == 5
    assert (by["Rule of Law"].set_code, by["Rule of Law"].collector, by["Rule of Law"].categories) == (None, None, "Stax")
    assert by["Sol Ring"].set_code is None and by["Sol Ring"].categories is None
    assert "Dawn's Truce" in by
    assert (by["Card"].set_code, by["Card"].collector) == ("cmr", "1")   # a printing is still read when present


def test_nfd_input_is_nfc_normalized():
    nfd = unicodedata.normalize("NFD", "Dáin of the Ancient Halls")
    assert nfd != "Dáin of the Ancient Halls"
    deck = _parse(f"1x {nfd} (hoc) 104 [Commander]\n")
    assert deck.commander.name == "Dáin of the Ancient Halls"


# --- hard errors ---------------------------------------------------------------

@pytest.mark.parametrize("text,match", [
    ("1x Boss (afc) 4 [Commander]\nSideboard:\n", r"t\.txt:2: not a deck line"),
    ("1x Boss (afc) 4 [Commander]\n1x Card [Ramp] (cmr) 1\n", r"t\.txt:2: not a deck line"),
    ("1x Boss (afc) 4 [Commander]\n0x Card (cmr) 1\n", r"t\.txt:2: quantity must be at least 1"),
    ("1x Boss (afc) 4 [Commander]\n1x Card (cmr) 1\n1x Card (m21) 2\n",
     r"t\.txt:3: 'Card' already listed on line 2"),
    ("1x Card (cmr) 1 [Ramp]\n", r"expected exactly one \[Commander\] line, found 0: none"),
    ("1x A (afc) 1 [Commander]\n1x B (afc) 2 [Commander{top}]\n",
     r"found 2: 'A' \(line 1\), 'B' \(line 2\)"),
    ("1x Boss (afc) 4 [Commander, Ramp]\n", r"found 0"),   # mixed tag: not guessed
    ("\n\n", r"no cards"),
])
def test_hard_errors(text, match):
    with pytest.raises(DeckError, match=match):
        _parse(text)


def test_non_utf8_file_is_an_error(tmp_path):
    p = tmp_path / "bad.txt"
    p.write_bytes("1x Dáin of the Ancient Halls (hoc) 104 [Commander]\n".encode("latin-1"))
    with pytest.raises(DeckError, match="bad.txt: not valid UTF-8"):
        load_deck(p)


def test_empty_decks_dir_is_an_error(tmp_path):
    with pytest.raises(DeckError, match="no \\*.txt decklists"):
        load_decks(tmp_path)
