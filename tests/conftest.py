"""Shared pytest path bootstrap (namespace package, no __init__.py)."""

import os
import sys
from pathlib import Path

import pytest

COMPILER_ROOT = Path(__file__).resolve().parents[1]
if str(COMPILER_ROOT) not in sys.path:
    sys.path.insert(0, str(COMPILER_ROOT))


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
