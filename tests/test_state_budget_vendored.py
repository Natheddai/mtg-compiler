"""The vendored state-budget check is byte-for-byte the relay's (credit-rules ruling §3)."""
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "tools" / "state-budget"


def test_state_budget_matches_its_sha256sums():
    lines = (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    assert lines, "SHA256SUMS is empty"
    for line in lines:
        digest, name = line.split(None, 1)
        data = (ROOT / name.strip().lstrip("*")).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest, name
