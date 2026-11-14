"""Golden test: 100 diverse cards with expected DSL/status."""

import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mtg_compiler.pipeline import compile_one
from mtg_compiler.validate import load_schema
from mtg_compiler.engine_check import load_capabilities


def _load():
    root = Path(__file__).resolve().parents[1]
    schema = json.loads((root / "schema" / "card-dsl.v0.1.json").read_text(encoding="utf-8"))
    caps = json.loads((root / "capabilities-0.2.0.json").read_text(encoding="utf-8"))
    # The 0.2.0 manifest predates unsupportedCardKeys; the frozen
    # expectations encode contract rule 3 (faces/modes load unsupported).
    caps["unsupportedCardKeys"] = ["faces", "modes"]
    golden = json.loads((root / "tests" / "golden" / "golden_100.json").read_text(encoding="utf-8"))
    return schema, caps, golden


def test_golden_count():
    _, _, golden = _load()
    assert len(golden) == 100, f"golden set must hold 100 cards, has {len(golden)}"


def test_golden_statuses():
    schema, caps, golden = _load()
    bad = []
    for g in golden:
        r = compile_one(dict(g["scry"]), schema, caps)
        if r["status"] != g["expected_status"]:
            bad.append(f"{g['oracle_id']}: got {r['status']} want {g['expected_status']} "
                       f"reasons={r.get('reasons')}")
    assert not bad, "golden mismatches:\n" + "\n".join(bad[:20])


def test_golden_dsl_spot_checks():
    schema, caps, golden = _load()
    for g in golden:
        if g["expected_status"] not in ("compiled", "compiled-but-engine-unsupported"):
            continue
        r = compile_one(dict(g["scry"]), schema, caps)
        card = r.get("card") or {}
        if g.get("expected_node"):
            blob = json.dumps(card, sort_keys=True)
            assert g["expected_node"] in blob, f"{g['oracle_id']} missing node {g['expected_node']}"
        if g.get("expected_keyword"):
            assert g["expected_keyword"] in card.get("keywords", []), \
                f"{g['oracle_id']} missing keyword {g['expected_keyword']}"
        if g.get("expected_missing"):
            assert any(g["expected_missing"] in m.get("construct", "")
                       for m in r.get("missing", [])), \
                f"{g['oracle_id']} missing construct {g['expected_missing']} not recorded"
