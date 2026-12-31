"""The compiler stays readable in parts (ruling COMPILER-2026-12-31-groundwork section 3): no very big file, and
docs/CODE_MAP.md names every module."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAP = ROOT / "docs" / "CODE_MAP.md"
MODULES = sorted([*(ROOT / "mtg_compiler").glob("*.py"), *(ROOT / "tools").glob("*.py")])


def test_no_python_file_is_over_60_kb():
    assert MODULES and [p.name for p in MODULES if p.stat().st_size > 60_000] == []


def test_the_code_map_names_every_module_once_and_stays_short():
    text = MAP.read_text(encoding="utf-8")
    named = [n for line in re.findall(r"^- ([a-z0-9_, ]+):", text, re.M) for n in line.split(", ")]
    assert sorted(named) == sorted(p.stem for p in MODULES)
    assert len(text.encode("utf-8")) <= 4096
