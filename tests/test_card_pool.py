"""Ruling COMPILER-2026-12-10-unset-ban: Un-set cards ("funny" set_type) are out of the pool, except 33 names."""

import gzip
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import corpus_line as cl  # noqa: E402
from mtg_compiler.card_pool import EXCEPTIONS_FILE, in_card_pool, unset_ban_reason, unset_exceptions  # noqa: E402
from mtg_compiler.normalize import is_playable  # noqa: E402

RULING_NAMES = {
    "Atomwheel Acrobats", "Attempted Murder", "Bamboozling Beeble", "Boing!", "Captain Rex Nebula",
    "Celebr-8000", "Centaur of Attention", "Circuits Act", "Clown Car", "Clowning Around",
    "Comet, Stellar Pup", "Dissatisfied Customer", "Eelectrocute", "Embiggen", "Exchange of Words",
    "Magar of the Magic Strings", "Monoxa, Midway Manager", "Night Shift of the Living Dead",
    "Non-Human Cannonball", "One-Clown Band", "Pair o' Dice Lost", "Priority Boarding", "Resolute Veggiesaur",
    "Saw in Half", "Six-Sided Die", "Slight Malfunction", "Space Beleren", "Starlight Spectacular",
    "Strength-Testing Hammer", "The Space Family Goblinson", "Vedalken Squirrel-Whacker",
    "Vegetation Abomination", "Xenosquirrels",
}


@pytest.fixture(scope="module")
def by_name():
    with gzip.open(cl.ORACLE_FILE, "rt", encoding="utf-8") as f:
        return {c["name"]: c for c in (json.loads(line) for line in f if line.strip())}


def test_the_exception_list_is_exactly_the_ruling_s_33_names():
    data = json.loads(EXCEPTIONS_FILE.read_text(encoding="utf-8"))
    assert data["ruling"] == "COMPILER-2026-12-10-unset-ban.md"
    assert len(data["allowed"]) == len(set(data["allowed"])) == 33
    assert unset_exceptions() == RULING_NAMES


def test_every_exception_is_a_commander_legal_funny_card_in_the_oracle_file(by_name):
    """A stale list (a name the file lacks, or no longer holds in a funny set) fails here, never silently."""
    for name in sorted(unset_exceptions()):
        card = by_name.get(name)
        assert card is not None, name
        assert card["set_type"] == "funny" and card["legalities"]["commander"] == "legal", name


def test_a_banned_un_card_is_out_and_each_exception_is_in(by_name):
    for name in ("Myra the Magnificent", "Notorious Sliver War", "Sword-Swallowing Seraph"):  # not listed
        card = by_name[name]
        assert card["set_type"] == "funny" and card["legalities"]["commander"] == "legal", name
        assert not in_card_pool(card) and "un-set ban" in unset_ban_reason(card)
        assert is_playable(card)[0] is False
    for name in unset_exceptions():
        assert in_card_pool(by_name[name]) and unset_ban_reason(by_name[name]) is None


def test_a_normal_card_is_unaffected(by_name):
    assert in_card_pool(by_name["Lightning Bolt"]) and is_playable(by_name["Lightning Bolt"])[0]
    assert in_card_pool({"name": "Embiggen", "set_type": "expansion"})


def test_the_universe_drops_exactly_the_banned_funny_cards_and_keeps_the_33(by_name):
    legal = [c for c in by_name.values() if c["legalities"].get("commander") == "legal"]
    universe = {c["name"] for c in cl.universe_of(list(by_name.values()))}
    funny = {c["name"] for c in legal if c["set_type"] == "funny"}
    assert len(funny) == 174
    assert funny & universe == unset_exceptions()
    assert universe == {c["name"] for c in legal} - (funny - unset_exceptions())


def test_the_ban_matches_names_in_nfc():
    assert in_card_pool({"name": "Comet, Stellar Pup", "set_type": "funny"})
    assert not in_card_pool({"name": "Comet, Stellar Pup!", "set_type": "funny"})
