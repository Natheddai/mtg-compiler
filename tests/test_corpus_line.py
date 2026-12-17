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


def test_universe_is_every_commander_legal_entry(entries):
    """Ruling b0e43da 3a: no `games` filter. `games` describes one printing, so it dropped 1,046 entries."""
    universe = cl.universe_of(entries)
    assert len(universe) == len({c["name"] for c in universe}) == 32502   # 32643 legal - 141 Un-set ban
    assert all(c["legalities"]["commander"] == "legal" for c in universe)
    assert sum("paper" not in c["games"] for c in universe) == 1045     # kept now (1046 before the Un-set ban took one)
    assert {"Plateau", "Sylvan Tutor"} <= {c["name"] for c in universe}


def test_two_supported_cards_with_one_id_are_reported_with_their_names():
    assert cl.duplicate_ids({"Aether Vial": "aether_vial", "Æther Vial": "aether_vial", "Sol Ring": "sol_ring"}) \
        == {"aether_vial": ["Aether Vial", "Æther Vial"]}
    assert cl.duplicate_ids({"A": "a", "B": "b"}) == {}


def test_the_real_ids_of_supported_cards_are_slugs_of_their_names(entries):
    ctx = cl.load_context()
    cards = {c["name"]: c for c in _pick(entries, "Rampant Growth", "Cultivate", "Sol Ring")}
    recs = {n: {"compilerVerdict": "supported"} for n in cards}
    assert cl.supported_ids(cards, recs, ctx) == {"Rampant Growth": "rampant_growth", "Cultivate": "cultivate",
                                                  "Sol Ring": "sol_ring"}
    recs["Cultivate"] = {"compilerVerdict": None}              # not supported: not asked for an id
    assert "Cultivate" not in cl.supported_ids(cards, recs, ctx)


def test_deck_denominators_are_distinct_cards_basics_included():
    assert len(cl.deck_names(ROOT / "data" / "decks")) == 280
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
    cards = _pick(cl.universe_of(entries), "Storm Crow", "Boros Recruit", "Mutagenic Growth", "Lightning Bolt")
    records = cl.judge_all(cards, cl.load_context(), jobs=2)
    assert cl.status_of("Storm Crow", records["Storm Crow"]) == "fully-supported"
    # A hybrid mana cost is in the manifest since DSL 0.27 (`manaPatternHybrid`, engine 0.3.38).
    assert cl.status_of("Boros Recruit", records["Boros Recruit"]) == "fully-supported"
    # A Phyrexian cost is still the oracle's to reject (O-14); the engine loader would refuse it too.
    assert cl.status_of("Mutagenic Growth", records["Mutagenic Growth"]) == "compiler-unsupported"


def test_each_worker_thread_judges_with_its_own_oracle(entries, monkeypatch):
    # ManifestOracle.check keeps its findings on the instance: a shared one lets two threads mix verdicts (C5).
    import threading
    seen: dict[int, set[int]] = {}

    def fake(name, card, oracle, *_args):
        seen.setdefault(id(oracle), set()).add(threading.get_ident())
        return {"name": name}

    monkeypatch.setattr(cl, "judge_card", fake)
    cards = cl.universe_of(entries)[:200]
    ctx = cl.load_context()
    cl.judge_all(cards, ctx, jobs=4)
    assert id(ctx["oracle"]) not in seen
    assert all(len(threads) == 1 for threads in seen.values())


def test_committed_summary_was_built_from_the_committed_inputs():
    s = json.loads(SUMMARY.read_text(encoding="utf-8"))
    assert s["inputs"] == cl.input_record(ORACLE)
    assert sum(s["byStatus"].values()) == s["line"]["all"][1] == 32502   # after the Un-set ban
