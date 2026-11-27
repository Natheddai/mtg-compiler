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


# --- C3: no engine version literal in the package -----------------------------

import ast  # noqa: E402
import re  # noqa: E402

_ENGINE_LITERAL = re.compile(r"^\d+\.\d+\.\d+$")


def _engine_literals(source: str, filename: str) -> list[str]:
    """Every string constant that is a whole engine version ("0.2.0"),
    except the pin itself: `ENGINE_VERSION = "..."` (checked against the
    vendored manifest by test_pinned_manifest_matches_engine_version)."""
    tree = ast.parse(source, filename)
    pin = {id(n.value) for n in ast.walk(tree)
           if isinstance(n, ast.Assign) and len(n.targets) == 1
           and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "ENGINE_VERSION"}
    return [f"{filename}:{n.lineno}: {n.value!r}" for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and _ENGINE_LITERAL.match(n.value) and id(n) not in pin]


def test_engine_literal_guard_detects():
    for snippet in ('v = caps.get("engine", "0.2.0")', 'x = f"{c.get(\'e\', \'0.2.0\')}"',
                    'if engine == "0.2.13": pass', 'FLOOR = "0.2.5"'):
        assert _engine_literals(snippet, "<s>"), snippet
    for snippet in ('ENGINE_VERSION = "0.2.16"', 'x = "0.5"', '"""docs: 0.2.1"""'):
        assert not _engine_literals(snippet, "<s>"), snippet


def test_no_engine_version_literal_in_package():
    hits = []
    for path in sorted((ROOT / "mtg_compiler").glob("*.py")):
        hits += _engine_literals(path.read_text(encoding="utf-8"), str(path.relative_to(ROOT)))
    assert hits == [], "C3: engine version comes only from the manifest:\n" + "\n".join(hits)


def test_no_manifest_means_no_engine_version(tmp_path):
    from mtg_compiler.pipeline import run_compiler, write_outputs
    bulk = json.loads((ROOT / "data" / "sample_bulk.json").read_text(encoding="utf-8"))["data"]
    schema = json.loads((ROOT / "schema" / "card-dsl.v0.5.json").read_text(encoding="utf-8"))
    run = run_compiler(bulk[:3], schema, None)
    assert run["coverage"]["engineVersion"] is None
    write_outputs(run, tmp_path)
    cov = json.loads((tmp_path / "coverage.json").read_text(encoding="utf-8"))
    assert "engineVersion" in cov and cov["engineVersion"] is None
    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "Engine: none (no capabilities manifest; engine support not checked)" in report
    assert "0.2.0" not in report


def test_manifest_without_engine_field_is_an_error():
    from mtg_compiler.pipeline import run_compiler
    bulk = json.loads((ROOT / "data" / "sample_bulk.json").read_text(encoding="utf-8"))["data"]
    schema = json.loads((ROOT / "schema" / "card-dsl.v0.5.json").read_text(encoding="utf-8"))
    caps = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
    del caps["engine"]
    with pytest.raises(ValueError, match="no 'engine' field"):
        run_compiler(bulk[:3], schema, caps)


def test_pyproject_version_matches_engine_pin():
    # The compiler's version is the engine version it pins (commit messages
    # use `compiler <ENGINE_VERSION>: ...`). Regex, not tomllib: 3.10 floor.
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    project = text.split("[project]", 1)[1].split("\n[", 1)[0]
    m = re.search(r'^version\s*=\s*"([^"]+)"\s*$', project, re.M)
    assert m, "no version in [project]"
    assert m.group(1) == ENGINE_VERSION


# The engine's own hash lists for the packs (contract-SHA256SUMS-<engine>, from
# 0.3.3 v2 on). Every file we vendor from a pack must carry the engine's hash.
# A "changed files only" pack (0.3.5) lists just what changed, so the lists are
# read oldest to newest and a newer entry replaces an older one.
def _pack_sums_files() -> list[Path]:
    key = lambda p: tuple(int(x) for x in p.name.rsplit("-", 1)[1].split("."))
    return sorted(ROOT.glob("contract-SHA256SUMS-*"), key=key)


def _pack_to_repo(p: str) -> str:
    p = p.removeprefix("./")
    if p.startswith("oracle/") or p.startswith("card-dsl.") or p == "COMPILER_README.md":
        return f"schema/{p}"
    return p


def test_vendored_files_carry_the_engines_pack_hashes():
    pack = {}
    for sums in _pack_sums_files():
        for line in sums.read_text(encoding="utf-8").splitlines():
            digest, path = line.split(maxsplit=1)
            if path.removeprefix("./") == "SHA256SUMS":
                continue  # a sums file cannot list itself
            pack[_pack_to_repo(path)] = digest
    recorded = dict((p, d) for d, p in _recorded())
    from_pack = {p for p in recorded if p in pack}
    # what we vendor from this pack: the manifest, the v0.12 schema, the README, oracle/, examples-v06/.
    # verdicts-random-2000.jsonl is not in the 0.3.11 pack (unchanged since 0.3.8, so not re-vendored --
    # "changed files only"); it stays pinned to its 0.3.8 hash.
    assert {f"capabilities-{ENGINE_VERSION}.json", "schema/card-dsl.v0.14.json", "schema/COMPILER_README.md",
            "schema/oracle/ManifestOracle.cs.txt"} <= from_pack
    assert {p for p in recorded if p.startswith("examples-v06/")} <= from_pack
    assert [p for p in from_pack if recorded[p] != pack[p]] == []
