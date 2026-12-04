"""docs-lint rule 4 (ruling COMPILER-2026-12-03-1b350c1 item 5): every test cited in docs/INVARIANTS.md exists."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import docs_lint  # noqa: E402


def _root(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text("def test_one():\n    pass\n\n\ndef test_two():\n    pass\n", encoding="utf-8")
    return tmp_path


def test_the_committed_invariants_cite_only_tests_that_exist():
    text = (ROOT / "docs" / "INVARIANTS.md").read_text(encoding="utf-8")
    assert docs_lint.check_cited_tests_exist(text) == []


def test_a_cited_test_that_exists_passes(tmp_path):
    text = "**Tests:** `tests/test_a.py::test_one` and `::test_two`."
    assert docs_lint.check_cited_tests_exist(text, _root(tmp_path)) == []


def test_a_deleted_test_file_is_reported(tmp_path):
    problems = docs_lint.check_cited_tests_exist("`tests/test_unlock_ranking.py::test_x`", _root(tmp_path))
    assert len(problems) == 1 and "tests/test_unlock_ranking.py" in problems[0]


def test_a_renamed_test_is_reported(tmp_path):
    problems = docs_lint.check_cited_tests_exist("`tests/test_a.py::test_gone`", _root(tmp_path))
    assert len(problems) == 1 and "test_gone" in problems[0]


def test_a_bare_continuation_is_checked_against_the_file_before_it(tmp_path):
    problems = docs_lint.check_cited_tests_exist("`tests/test_a.py::test_one` and `::test_missing`", _root(tmp_path))
    assert len(problems) == 1 and "test_missing" in problems[0]
