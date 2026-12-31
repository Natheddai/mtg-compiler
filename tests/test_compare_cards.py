"""tools/compare_cards.py (ruling COMPILER-2026-12-31-groundwork section 2): the quick all-card comparison."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import compare_cards as cc  # noqa: E402


def _row(**over):
    rec = {"card": {"id": "a", "power": 3}, "residue": [], "compilerVerdict": "supported", "compilerReason": None,
           "strippedCostText": []}
    return json.dumps({**rec, **over}, sort_keys=True, ensure_ascii=False)


def test_the_same_result_is_no_difference():
    assert cc.differences({"A": _row()}, {"A": _row()}) == []


def test_card_data_unread_phrases_and_verdict_are_each_compared():
    before = {n: _row() for n in "ABCDE"}
    after = {"A": _row(card={"id": "a", "power": 4}), "B": _row(residue=["Scry 2."]),
             "C": _row(compilerVerdict="unsupported", compilerReason="Structure"), "D": _row(), "F": _row()}
    assert cc.differences(before, after) == [
        ("A", "card"), ("B", "residue"), ("C", "compilerVerdict, compilerReason"), ("E", "only before"),
        ("F", "only after")]


def test_a_saved_run_reads_back_unchanged(tmp_path):
    rows = {"Lim-Dûl's Vault": _row(residue=["one\u2028two", "tab\there"]), "A": _row()}
    cc.save(tmp_path / "run.jsonl", rows)
    assert cc.read_saved(tmp_path / "run.jsonl") == rows


def test_the_judged_record_has_every_compared_field():
    """A field the record lost would compare as None on both sides and hide a change."""
    cc._load(str(ROOT))
    line = cc._ctx["line"]
    bolt = {"name": "Lightning Bolt", "mana_cost": "{R}", "type_line": "Instant", "layout": "normal", "colors": ["R"],
            "oracle_text": "Lightning Bolt deals 3 damage to any target."}
    rec = line.judge_card(bolt["name"], bolt, cc._ctx["oracle"], cc._ctx["schema"], line.ORACLE_STAMP, False,
                          cc._ctx["manifest"])
    assert set(cc.FIELDS) <= set(rec) and rec["compilerVerdict"] == "supported"
