"""Live golden: status of every golden_100 card under the live pin.

golden_100.json pins the frozen 0.1 contract (test_golden.py). This file pins
what the same 100 cards come out as under the live schema + engine manifest,
so a re-pin shows up as a reviewable diff of tests/golden/golden_live.json.

Regenerate after an intended change:  python tests/test_golden_live.py --write
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtg_compiler.pipeline import compile_one  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION, SCHEMA_VERSION  # noqa: E402

LIVE = ROOT / "tests" / "golden" / "golden_live.json"


def _statuses() -> dict:
    schema = json.loads((ROOT / "schema" / f"card-dsl.v{SCHEMA_VERSION}.json").read_text(encoding="utf-8"))
    caps = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
    golden = json.loads((ROOT / "tests" / "golden" / "golden_100.json").read_text(encoding="utf-8"))
    return {g["oracle_id"]: compile_one(dict(g["scry"]), schema, caps)["status"] for g in golden}


def _document() -> dict:
    return {"engine": ENGINE_VERSION, "schema": SCHEMA_VERSION, "statuses": _statuses()}


def test_live_golden_has_no_delta():
    want = json.loads(LIVE.read_text(encoding="utf-8"))
    got = _document()
    assert (got["engine"], got["schema"]) == (want["engine"], want["schema"]), (
        "live pin changed: regenerate tests/golden/golden_live.json and review the diff")
    delta = [f"{k}: {want['statuses'].get(k)} -> {v}"
             for k, v in got["statuses"].items() if want["statuses"].get(k) != v]
    delta += [f"{k}: removed" for k in want["statuses"] if k not in got["statuses"]]
    assert not delta, "live status delta (regenerate golden_live.json if intended):\n" + "\n".join(delta)


if __name__ == "__main__" and "--write" in sys.argv:
    LIVE.write_text(json.dumps(_document(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {LIVE}")
