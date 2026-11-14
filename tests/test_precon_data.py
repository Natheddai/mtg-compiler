"""The committed precon oracle data matches data/decks-precon/ and the reviewer's recorded hash."""

import hashlib
import json
import unicodedata
from pathlib import Path

from mtg_compiler.decks import load_decks

ROOT = Path(__file__).resolve().parents[1]
ORACLE = ROOT / "data" / "oracle" / "precon-oracle.json"
SHA256 = "80e0a73b7318c6e91b3c3818e71f2b17e4fc899008688cca1c782fc7c072c518"  # from the reviewer's ruling


def test_sha256_matches_the_ruling():
    assert hashlib.sha256(ORACLE.read_bytes()).hexdigest() == SHA256


def test_eleven_decks_of_100_cards():
    decks = load_decks(ROOT / "data" / "decks-precon")
    assert len(decks) == 11 and all(d.total == 100 for d in decks)


def test_oracle_names_equal_deck_names_exactly():
    data = json.loads(ORACLE.read_text(encoding="utf-8"))
    have = [c["name"] for c in data["data"]]
    assert len(have) == len(set(have)) == 652, "duplicate names or wrong count"
    want = {unicodedata.normalize("NFC", n) for d in load_decks(ROOT / "data" / "decks-precon") for n in d.names}
    assert set(have) == want, (sorted(want - set(have)), sorted(set(have) - want))


def test_oracle_header_says_what_it_is():
    data = json.loads(ORACLE.read_text(encoding="utf-8"))
    assert data["fetchedAt"] == "2026-11-13"
    assert "oracle-cards-20261113220158" in data["source"]
