#!/usr/bin/env bash
# Run on the committed tree before every push:   bash tools/prepush.sh && git push origin HEAD:main
# Stops at the first failing step and exits non-zero (ruling 2026-11-27-2b10b4d item 3).
# Mirrors the `test` and `corpus-line` jobs in .github/workflows/ci.yml, plus docs-lint. Needs the .NET 8 runtime.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v dotnet >/dev/null || { echo "prepush: no dotnet runtime, so the engine checker cannot run" >&2; exit 1; }
export CI=1  # a missing checker fails the tests instead of skipping them

python tools/deck_report.py >/dev/null
python tools/unlock_ranking.py >/dev/null
python tools/blocker_triage.py >/dev/null
python tools/corpus_line.py  # all Commander-legal cards, about 5 minutes

# Nothing may differ from what is committed: stale output (C5) or an uncommitted edit.
changed=$(git status --porcelain)
[[ -z "$changed" ]] || { printf 'prepush: tree differs from the commit:\n%s\n' "$changed" >&2; exit 1; }

python tools/docs_lint.py
python -m pytest  # includes the real-checker cross-check (tests/test_r5_cross_check.py)
echo "prepush: all steps passed"
