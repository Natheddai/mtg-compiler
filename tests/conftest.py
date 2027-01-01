"""Shared pytest path bootstrap (namespace package, no __init__.py), and one checker run per card file."""

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

COMPILER_ROOT = Path(__file__).resolve().parents[1]
if str(COMPILER_ROOT) not in sys.path:
    sys.path.insert(0, str(COMPILER_ROOT))

from mtg_compiler import engine_checkcard  # noqa: E402

_CHECKED: dict[tuple, subprocess.CompletedProcess] = {}


def _check_once(cmd, **kwargs):
    """The deck tests ask the vendored checker about the same cards four times over, at about a second a card.
    Within one test run, the same checker on the same file bytes answers once. Anything that is not a verdict
    (a crash, a timeout) is asked again. The tools and CI's byte-stability steps run outside pytest, uncached."""
    key = (cmd[1], cmd[2], Path(cmd[3]).read_bytes())
    if key not in _CHECKED:
        done = subprocess.run(cmd, **kwargs)
        if done.returncode not in (engine_checkcard.EXIT_PASS, engine_checkcard.EXIT_UNSUPPORTED,
                                   engine_checkcard.EXIT_FAIL):
            return done
        _CHECKED[key] = done
    return _CHECKED[key]


engine_checkcard.subprocess = SimpleNamespace(run=_check_once)


# ---------------------------------------------------------------- the suite in parts (CI runs them side by side)
def parts_of(files: list[str], count: int) -> list[list[str]]:
    """The test files dealt out over `count` parts, the slowest first, each to the lightest part so far. Every file is in
    exactly one part; one that `tests/durations.json` doesn't know yet counts as 20 seconds."""
    seconds = json.loads((COMPILER_ROOT / "tests" / "durations.json").read_text(encoding="utf-8"))
    parts: list[list[str]] = [[] for _ in range(count)]
    load = [0.0] * count
    for name in sorted(files, key=lambda f: (-seconds.get(f, 20), f)):
        lightest = load.index(min(load))
        parts[lightest].append(name)
        load[lightest] += seconds.get(name, 20)
    return parts


def pytest_ignore_collect(collection_path, config):
    """TEST_PART="2/4" runs the second of four parts; without it every file runs."""
    part = os.environ.get("TEST_PART")
    if not part or not (collection_path.name.startswith("test_") and collection_path.suffix == ".py"):
        return None
    at, count = (int(x) for x in part.split("/"))
    mine = parts_of(sorted(p.name for p in collection_path.parent.glob("test_*.py")), count)[at - 1]
    return True if collection_path.name not in mine else None


def require_checker_or_skip() -> None:
    """R-5: a test that needs the vendored engine checker (`mtg_compiler.engine_checkcard`) must
    actually run in CI -- a skip there is a failure (ruling item 2), never a quiet pass. Locally
    (no `CI` env var, the GitHub Actions default) it skips with a visible reason instead, since the
    .NET runtime is not expected to be on PATH in every dev sandbox (C1: offline by default)."""
    from mtg_compiler.engine_checkcard import checker_available
    if checker_available():
        return
    if os.environ.get("CI"):
        pytest.fail("engine checker unavailable in CI (R-5: a skip here is a failure) -- check the "
                   "actions/setup-dotnet step and tools/engine-checkcard/MtgEngine.Tests.dll")
    pytest.skip("no .NET runtime on PATH (CI installs one; R-5)")
