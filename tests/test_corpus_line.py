"""tools/corpus_line.py: the all-cards progress line (ruling 2026-11-27-4537aa8 item 1)."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import corpus_line as cl  # noqa: E402
from conftest import require_checker_or_skip  # noqa: E402

ORACLE = ROOT / "data" / "oracle" / "oracle-cards-20261127.jsonl.gz"
SUMMARY = ROOT / "output" / "v06" / "corpus-line.json"


@pytest.fixture(scope="module")
def entries():
    return cl.read_oracle(ORACLE)


def _pick(entries, *names):
    return [c for c in entries if c["name"] in names]


def test_vendored_oracle_file_matches_the_relayed_hash():
    want = (ORACLE.parent / "oracle-cards-20261127.SHA256SUMS").read_text().split()[0]
    assert hashlib.sha256(ORACLE.read_bytes()).hexdigest() == want


def test_universe_is_commander_legal_paper_cards(entries):
    universe = cl.universe_of(entries)
    assert len(universe) == len({c["name"] for c in universe}) == 31597
    assert all(c["legalities"]["commander"] == "legal" and "paper" in c["games"] for c in universe)


def test_deck_denominators_are_distinct_cards_basics_included():
    assert len(cl.deck_names(ROOT / "data" / "decks")) == 220
    assert len(cl.deck_names(ROOT / "data" / "decks-precon")) == 652


def test_summary_counts_each_outcome_once_and_ranks_residue():
    records = {
        "A": {"compilerVerdict": None, "checkerVerdict": None, "fullySupported": False,
              "residue": ["Draw 2 cards.", "Draw 3 cards."]},
        "B": {"compilerVerdict": None, "checkerVerdict": None, "fullySupported": False,
              "residue": ["Draw 7 cards."]},
        "C": {"compilerVerdict": "unsupported", "checkerVerdict": None, "fullySupported": False,
              "residue": []},
        "D": {"compilerVerdict": "supported", "checkerVerdict": "fail", "fullySupported": False,
              "residue": [], "checkerReport": {"results": [{"reason": "load: bad manaCost"}]}},
        "E": {"compilerVerdict": "supported", "checkerVerdict": "pass", "fullySupported": True,
              "residue": []},
    }
    s = cl.summarise(records, universe=["A", "B", "C", "D", "E"],
                     decks={"precon": ["A", "E"], "own": ["E", "D"]})
    assert s["byStatus"] == {"residue": 2, "compiler-unsupported": 1, "checker-unsupported": 0,
                             "checker-fail": 1, "fully-supported": 1}
    assert s["line"] == {"all": [1, 5], "precon": [1, 2], "own": [1, 2]}
    # One count per card, however many of its sentences share the template.
    assert s["topResidue"] == [{"phrase": "draw N cards", "cards": 2}]
    assert s["checkerRejections"] == [{"reason": "load: bad manaCost", "cards": 1}]


def test_a_deck_card_with_no_record_is_an_error_not_a_miss():
    with pytest.raises(KeyError):
        cl.summarise({}, universe=[], decks={"precon": ["Nope"], "own": []})


def test_a_checker_run_with_no_report_stops_the_run():
    rec = {"compilerVerdict": "supported", "checkerVerdict": "exit 134", "fullySupported": False,
           "residue": [], "checkerReport": ""}
    with pytest.raises(RuntimeError):
        cl.status_of("A", rec)


def test_real_cards_end_to_end(entries):
    require_checker_or_skip()
    cards = _pick(cl.universe_of(entries), "Storm Crow", "Boros Recruit", "Lightning Bolt")
    records = cl.judge_all(cards, cl.load_context(), jobs=2)
    assert cl.status_of("Storm Crow", records["Storm Crow"]) == "fully-supported"
    assert cl.status_of("Boros Recruit", records["Boros Recruit"]) == "checker-fail"


def test_committed_summary_was_built_from_the_committed_inputs():
    s = json.loads(SUMMARY.read_text(encoding="utf-8"))
    assert s["inputs"] == cl.input_record(ORACLE)
    assert sum(s["byStatus"].values()) == s["line"]["all"][1] == 31597
