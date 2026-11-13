"""Vendored engine contract: unchanged, consistent with the pin, and usable.

The compiler only consumes the engine through the vendored contract pack.
These tests pin that the files are byte-for-byte what the engine published
(no hand edits — the manifest is generated, never hand-edited), that the
recorded pin matches the vendored manifest, and that every example card in
the pack is valid against the schema version it is stamped with.
"""

import hashlib
import json
from pathlib import Path

import pytest

from mtg_compiler.validate import semantic_checks, validate_against_schema
from mtg_compiler.version import ENGINE_VERSION, dsl_tuple

ROOT = Path(__file__).resolve().parents[1]
HASHES = ROOT / f"VENDORED-engine-{ENGINE_VERSION}.sha256"


def _recorded() -> list[tuple[str, str]]:
    rows = []
    for line in HASHES.read_text(encoding="utf-8").splitlines():
        digest, path = line.split(maxsplit=1)
        rows.append((digest, path.lstrip("*")))
    return rows


def test_vendored_files_match_recorded_hashes():
    rows = _recorded()
    assert rows, "hash record is empty"
    bad = [p for d, p in rows
           if hashlib.sha256((ROOT / p).read_bytes()).hexdigest() != d]
    assert bad == [], f"vendored files changed since vendoring: {bad}"


def test_pinned_manifest_matches_engine_version():
    path = ROOT / f"capabilities-{ENGINE_VERSION}.json"
    assert any(p == path.name for _, p in _recorded()), "pinned manifest not in hash record"
    assert json.loads(path.read_text(encoding="utf-8"))["engine"] == ENGINE_VERSION


EXAMPLES = sorted((ROOT / "examples").glob("*.json"))


def test_examples_are_vendored():
    assert len(EXAMPLES) == 30
    recorded = {p for _, p in _recorded()}
    assert {f"examples/{e.name}" for e in EXAMPLES} <= recorded


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.stem)
def test_example_valid_against_its_own_schema(path):
    # Shape only. The pack does not publish per-example engine verdicts, and
    # the compiler's engine check is coarser than the engine loader (it does
    # not model instead.mode or newTargets), so a check-card verdict here
    # would pin the compiler's opinion, not the engine's.
    data = json.loads(path.read_text(encoding="utf-8"))
    stamp = data["schemaVersion"]
    major, minor = dsl_tuple(stamp)
    schema = json.loads((ROOT / "schema" / f"card-dsl.v{major}.{minor}.json")
                        .read_text(encoding="utf-8"))
    cards = data.get("cards") or [{k: v for k, v in data.items() if k != "schemaVersion"}]
    assert validate_against_schema({"schemaVersion": stamp, "cards": cards}, schema) == []
    for card in cards:
        assert semantic_checks(card) == []
