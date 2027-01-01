"""CI runs the tests in parts: no file is left out and none runs twice."""

import re
from pathlib import Path

from conftest import parts_of

ROOT = Path(__file__).resolve().parents[1]
FILES = sorted(p.name for p in (ROOT / "tests").glob("test_*.py"))


def test_every_file_is_in_exactly_one_part():
    for count in (1, 2, 3, 4, 7):
        parts = parts_of(FILES, count)
        assert sorted(f for part in parts for f in part) == FILES and all(parts)


def test_the_workflow_runs_every_part():
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    listed = re.search(r"part: \[([\d, ]+)\]", text)[1].split(", ")
    count = re.search(r"TEST_PART: \$\{\{ matrix\.part \}\}/(\d+)", text)[1]
    assert listed == [str(i) for i in range(1, int(count) + 1)]
    assert text.count("run: python -m pytest") == 1
