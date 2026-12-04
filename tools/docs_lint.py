#!/usr/bin/env python3
"""Docs lint (session-start overhaul v2.3): two rules on CLAUDE.md (Start).

1. CLAUDE.md contains no version number (``\\d+\\.\\d+\\.\\d+`` or ``v\\d+\\.\\d+``)
   and no commit hash (7-40 hex characters, at least one digit and one
   letter, as a standalone token) on any line, unless that line ends with
   the literal marker ``<!-- lint-ok -->``.
2. Every "Hard rules" one-liner in CLAUDE.md exactly matches a heading in
   docs/INVARIANTS.md, and that heading is not marked Superseded/Retired.
3. The reverse of 2: every non-retired "C<n> — ..." heading in
   docs/INVARIANTS.md has a matching one-liner under "Hard rules" in
   CLAUDE.md. Without this, a new invariant added to the Reference doc
   without a Start pointer passes silently.
4. Every ``tests/<file>.py::<name>`` cited in docs/INVARIANTS.md exists: the
   file is there and defines ``<name>``. A bare ``::<name>`` continues the
   file cited before it on the same line. A renamed or deleted test must
   not leave a citation behind.

Run offline, no network, no third-party deps (stdlib only) — this is CI
tooling, not part of the compiler package, so it is exempt from C1 by
construction (nothing here is imported by mtg_compiler/ or tests/).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / "CLAUDE.md"
REFERENCE = ROOT / "docs" / "INVARIANTS.md"
LINT_OK = "<!-- lint-ok -->"

VERSION_RE = re.compile(r"\b\d+\.\d+\.\d+\b|\bv\d+\.\d+\b")
# Standalone token: at least one digit, at least one letter, all hex chars.
HASH_RE = re.compile(
    r"\b(?=[0-9a-fA-F]*\d)(?=[0-9a-fA-F]*[a-fA-F])[0-9a-fA-F]{7,40}\b"
)
HEADING_RE = re.compile(r"^##\s+(.+?)\s*$")
RULE_RE = re.compile(r"^-\s+(.+?)\s*$")
C_HEADING_RE = re.compile(r"^C\d+\s+—\s+")


def check_no_version_or_hash(text: str) -> list[str]:
    problems = []
    for i, line in enumerate(text.splitlines(), start=1):
        if line.rstrip().endswith(LINT_OK):
            continue
        if VERSION_RE.search(line):
            problems.append(f"CLAUDE.md:{i}: looks like a version number: {line.strip()!r}")
        if HASH_RE.search(line):
            problems.append(f"CLAUDE.md:{i}: looks like a commit hash: {line.strip()!r}")
    return problems


def hard_rule_one_liners(text: str) -> list[str]:
    lines = text.splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if l.strip() == "## Hard rules")
    except StopIteration:
        return []
    out = []
    for line in lines[start + 1 :]:
        if line.startswith("## "):
            break
        m = RULE_RE.match(line.strip())
        if m:
            out.append(m.group(1))
    return out


def reference_headings(text: str) -> dict[str, bool]:
    """heading text -> True if marked Superseded/Retired on the next line."""
    lines = text.splitlines()
    headings: dict[str, bool] = {}
    for i, line in enumerate(lines):
        m = HEADING_RE.match(line)
        if not m:
            continue
        heading = m.group(1)
        retired = False
        if i + 1 < len(lines):
            nxt = lines[i + 1].strip()
            if nxt.startswith("Superseded by") or nxt.startswith("Retired:"):
                retired = True
        headings[heading] = retired
    return headings


def check_one_liners_match(start_text: str, reference_text: str) -> list[str]:
    problems = []
    rules = hard_rule_one_liners(start_text)
    if not rules:
        return ["CLAUDE.md: no '## Hard rules' section with '- ' one-liners found"]
    headings = reference_headings(reference_text)
    for rule in rules:
        if rule not in headings:
            problems.append(
                f"CLAUDE.md hard rule has no matching docs/INVARIANTS.md heading: {rule!r}"
            )
        elif headings[rule]:
            problems.append(
                f"CLAUDE.md hard rule points at a retired/superseded heading: {rule!r}"
            )
    return problems


def reference_rule_headings(text: str) -> dict[str, bool]:
    """reference_headings(), restricted to 'C<n> — ...' invariant headings
    (excludes non-rule headings like 'Index' or 'Retiring a rule')."""
    return {h: retired for h, retired in reference_headings(text).items() if C_HEADING_RE.match(h)}


def check_reference_headings_have_one_liner(start_text: str, reference_text: str) -> list[str]:
    """Reverse of check_one_liners_match: every non-retired C<n> heading in
    docs/INVARIANTS.md must have a matching CLAUDE.md Hard rules one-liner."""
    problems = []
    rules = set(hard_rule_one_liners(start_text))
    for heading, retired in reference_rule_headings(reference_text).items():
        if retired:
            continue
        if heading not in rules:
            problems.append(
                f"docs/INVARIANTS.md heading has no CLAUDE.md Hard rules one-liner: {heading!r}"
            )
    return problems


TEST_FILE_RE = re.compile(r"tests/(\w+)\.py")
TEST_REF_RE = re.compile(r"tests/(?P<file>\w+)\.py|::(?P<name>test_\w+)")


def check_cited_tests_exist(reference_text: str, root: Path = ROOT) -> list[str]:
    """Every `tests/<file>.py::<name>` of the Reference doc (and every bare `::<name>` after a file on the same line)."""
    problems = []
    for i, line in enumerate(reference_text.splitlines(), start=1):
        current: str | None = None
        for m in TEST_REF_RE.finditer(line):
            if m.group("file"):
                current = m.group("file")
                if not (root / "tests" / f"{current}.py").is_file():
                    problems.append(f"docs/INVARIANTS.md:{i}: cites a test file that does not exist: tests/{current}.py")
                    current = None
            elif current is not None:
                src = root / "tests" / f"{current}.py"
                if not re.search(rf"^def {re.escape(m.group('name'))}\b", src.read_text(encoding="utf-8"), re.M):
                    problems.append(f"docs/INVARIANTS.md:{i}: tests/{current}.py has no test {m.group('name')}")
    return problems


def main() -> int:
    if not START.exists():
        print(f"docs lint: {START} not found")
        return 1
    if not REFERENCE.exists():
        print(f"docs lint: {REFERENCE} not found")
        return 1
    start_text = START.read_text(encoding="utf-8")
    reference_text = REFERENCE.read_text(encoding="utf-8")
    problems = (
        check_no_version_or_hash(start_text)
        + check_one_liners_match(start_text, reference_text)
        + check_reference_headings_have_one_liner(start_text, reference_text)
        + check_cited_tests_exist(reference_text)
    )
    if problems:
        print("docs lint failed:")
        for p in problems:
            print(f"  - {p}")
        return 1
    print(
        "docs lint ok: no version/hash in CLAUDE.md; "
        "Hard rules one-liners and docs/INVARIANTS.md headings match both ways; every cited test exists"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
