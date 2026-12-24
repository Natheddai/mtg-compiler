"""Ruling 2026-11-27-2b10b4d item 3: the pre-push sequence stops at the first failing step, so a failed
regeneration can't be followed by a push (`803dd35`, `27532e1`). The script runs here with stub `python`,
`git` and `dotnet` commands that only log their calls."""

import os
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "prepush.sh"


def _run(tmp_path, fail_on: str = "", dirty: str = "", dotnet: bool = True):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "calls.log"
    stubs = {
        "python": 'echo "python $* CI=${CI:-}" >> "$LOG"\n[[ -n "$FAIL_ON" && "$*" == *"$FAIL_ON"* ]] && exit 1\nexit 0\n',
        "git": 'echo "git $*" >> "$LOG"\n[[ "$1" == status ]] && printf %s "$DIRTY"\nexit 0\n',
    }
    if dotnet:
        stubs["dotnet"] = "exit 0\n"
    for name, body in stubs.items():
        path = bin_dir / name
        path.write_text("#!/bin/bash\n" + body)
        path.chmod(path.stat().st_mode | stat.S_IEXEC)
    for tool in ("bash", "sed", "dirname"):
        os.symlink(f"/usr/bin/{tool}", bin_dir / tool)
    env = {"PATH": str(bin_dir), "LOG": str(log), "FAIL_ON": fail_on, "DIRTY": dirty}
    proc = subprocess.run(["/usr/bin/bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=60)
    return proc, log.read_text() if log.exists() else ""


@pytest.mark.skipif(os.name != "posix", reason="bash script")
class TestPrepush:
    def test_a_clean_run_runs_every_step_and_exits_zero(self, tmp_path):
        proc, calls = _run(tmp_path)
        assert proc.returncode == 0, proc.stderr
        for step in ("tools/deck_report.py",
                     "tools/blocker_triage.py", "tools/corpus_line.py", "tools/text_check.py",
                     "tools/docs_lint.py"):
            assert step in calls, step
        assert "tools/corpus_line.py CI=1" in calls  # a missing checker fails instead of skipping
        assert "-m pytest" not in calls  # builders test what they changed; CI runs everything
        assert "git push" not in calls

    def test_a_failed_regeneration_stops_everything_after_it(self, tmp_path):
        proc, calls = _run(tmp_path, fail_on="tools/blocker_triage.py")
        assert proc.returncode != 0
        assert "tools/corpus_line.py" not in calls

    def test_uncommitted_or_stale_files_fail_the_run(self, tmp_path):
        proc, calls = _run(tmp_path, dirty=" M output/v06/deck-report.md")
        assert proc.returncode != 0
        assert "tools/docs_lint.py" not in calls

    def test_no_dotnet_runtime_fails_before_any_step(self, tmp_path):
        proc, calls = _run(tmp_path, dotnet=False)
        assert proc.returncode != 0
        assert "python" not in calls
