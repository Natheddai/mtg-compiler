"""Thin subprocess wrapper around the vendored engine card checker (R-5, `tools/engine-checkcard/`).

The checker is the engine's own `check-card` CLI, a framework-dependent `dotnet publish` of
`src/MtgEngine.Tests` (see `tools/engine-checkcard/README.md` and `SOURCE.txt`). This module runs it
and never reads or changes it (CLAUDE.md): `tests/test_engine_checkcard.py` pins its vendored bytes
against the engine's own `SHA256SUMS` separately.

Needs the .NET 8 runtime (`dotnet` on PATH). `checker_available()` says whether that's true here;
every caller (the deck-report tool, the R-5 cross-check test, `test_engine_checkcard.py`'s own
smoke test) checks it first and skips/omits with a visible reason rather than guessing a verdict
when it is not (CLAUDE.md: "never guess, never emit partial abilities" -- C4 -- applies here too:
no verdict is better than an invented one). CI installs the runtime (ruling item 2), so the real
cross-check always runs there even when it skips in a local sandbox without network access (C1).
"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKER_DLL = ROOT / "tools" / "engine-checkcard" / "MtgEngine.Tests.dll"

# From tools/engine-checkcard/README.md: "exits 0 when every card passes, 2 when at least one card
# is unsupported ... and none fails, 1 when any card fails or the file cannot be read."
EXIT_PASS = 0
EXIT_UNSUPPORTED = 2
EXIT_FAIL = 1


def checker_available() -> bool:
    """True when the .NET runtime needed to run the vendored checker is on PATH."""
    return shutil.which("dotnet") is not None and CHECKER_DLL.exists()


@dataclass(frozen=True)
class CheckerResult:
    exit_code: int
    stdout: str
    stderr: str
    report: dict | list | None  # parsed JSON stdout, or None if it didn't parse as JSON

    @property
    def status(self) -> str:
        return {EXIT_PASS: "pass", EXIT_UNSUPPORTED: "unsupported", EXIT_FAIL: "fail"}.get(
            self.exit_code, f"exit {self.exit_code}")


def run_checker(file_path: str | Path, *, timeout: float = 30.0) -> CheckerResult:
    """Run the vendored checker on one card-dsl JSON file. Raises RuntimeError if the checker is
    not available (callers should check `checker_available()` first and skip/omit instead of
    calling this blind -- see module docstring)."""
    if not checker_available():
        raise RuntimeError("engine checker unavailable: no .NET runtime on PATH, or the vendored "
                           f"DLL is missing ({CHECKER_DLL})")
    proc = subprocess.run(
        ["dotnet", str(CHECKER_DLL), "check-card", str(file_path)],
        capture_output=True, text=True, timeout=timeout,
    )
    report = None
    try:
        report = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        pass
    return CheckerResult(exit_code=proc.returncode, stdout=proc.stdout, stderr=proc.stderr, report=report)
