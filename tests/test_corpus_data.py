"""The committed corpus oracle data matches data/decks/ and its recorded hash."""

import hashlib
import json
import unicodedata
from pathlib import Path

from mtg_compiler.decks import load_decks

ROOT = Path(__file__).resolve().parents[1]
ORACLE = ROOT / "data" / "oracle" / "corpus-oracle.json"


def test_sha256_is_recorded_and_matches():
    want, rel = (ROOT / "data" / "oracle" / "corpus-oracle.sha256").read_text().split()
    assert rel == "data/oracle/corpus-oracle.json"
    assert hashlib.sha256(ORACLE.read_bytes()).hexdigest() == want


def test_oracle_names_equal_deck_names_exactly():
    data = json.loads(ORACLE.read_text(encoding="utf-8"))
    have = [c["name"] for c in data["data"]]
    assert len(have) == len(set(have)), "duplicate names in oracle data"
    # corpus-oracle.json was built by the reviewer for the first three decks; later decks have their own oracle file
    want = {unicodedata.normalize("NFC", n) for d in load_decks(ROOT / "data" / "decks")
            if d.slug in ("dain", "frodo", "vrondiss") for n in d.names}
    assert set(have) == want, (sorted(want - set(have)), sorted(set(have) - want))


def test_slow_samurai_oracle_equals_its_deck_names_and_has_the_bulk_files_text():
    import gzip
    data = json.loads((ROOT / "data" / "oracle" / "slow-samurai-oracle.json").read_text(encoding="utf-8"))
    deck = next(d for d in load_decks(ROOT / "data" / "decks") if d.slug == "slow_samurai")
    assert sorted(c["name"] for c in data["data"]) == sorted({unicodedata.normalize("NFC", n) for n in deck.names})
    bulk = next((ROOT / "data" / "oracle").glob("oracle-cards-*.jsonl.gz"))
    konda = next(r for r in map(json.loads, gzip.open(bulk, "rt", encoding="utf-8"))
                 if r["name"] == "Konda, Lord of Eiganjo")
    assert next(c for c in data["data"] if c["name"].startswith("Konda, Lord"))["oracle_text"] == konda["oracle_text"]


def test_oracle_header_says_what_it_is():
    data = json.loads(ORACLE.read_text(encoding="utf-8"))
    assert data["fetchedAt"] == "2026-11-13"
    assert "oracle-cards-20261113220158" in data["source"]
