"""Golden shapes: what the one compiler path emits for the 100 golden cards and the sample cards.

A card's whole emitted DSL (or the phrases that blocked it) is pinned, so a pattern change shows up as
a reviewable diff of tests/golden/golden_v06.json.

Regenerate after an intended change:  python tests/test_golden_v06.py --write
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from deck_report import ORACLE_STAMP, compile_card  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402

GOLDEN = ROOT / "tests" / "golden" / "golden_v06.json"


def _inputs() -> dict:
    golden = json.loads((ROOT / "tests" / "golden" / "golden_100.json").read_text(encoding="utf-8"))
    bulk = json.loads((ROOT / "data" / "sample_bulk.json").read_text(encoding="utf-8"))["data"]
    return {c["oracle_id"]: c for c in [g["scry"] for g in golden] + bulk}


def _document() -> dict:
    manifest = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
    cards = {}
    for oid, scry in _inputs().items():
        card, residue = compile_card(dict(scry), ORACLE_STAMP, manifest)
        cards[oid] = {"card": card, "residue": residue}
    return {"engine": ENGINE_VERSION, "dsl": ORACLE_STAMP, "cards": cards}


def test_the_golden_inputs_are_all_present():
    golden = json.loads((ROOT / "tests" / "golden" / "golden_100.json").read_text(encoding="utf-8"))
    assert len(golden) == 100


def test_golden_has_no_delta():
    want = json.loads(GOLDEN.read_text(encoding="utf-8"))
    got = _document()
    assert (got["engine"], got["dsl"]) == (want["engine"], want["dsl"]), (
        "pin changed: regenerate tests/golden/golden_v06.json and review the diff")
    assert sorted(got["cards"]) == sorted(want["cards"])
    delta = [k for k in got["cards"] if got["cards"][k] != want["cards"][k]]
    assert not delta, f"emitted DSL changed (regenerate if intended): {delta}"


def test_a_card_is_whole_or_absent():
    # C4: never a partial card.
    for oid, row in _document()["cards"].items():
        assert (row["card"] is None) == bool(row["residue"]), oid


if __name__ == "__main__" and "--write" in sys.argv:
    GOLDEN.write_text(json.dumps(_document(), indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    print(f"wrote {GOLDEN}")
