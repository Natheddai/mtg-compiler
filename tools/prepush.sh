#!/usr/bin/env bash
# Run on the committed tree before every push:   bash tools/prepush.sh && git push -u origin HEAD:<branch>
# Stops at the first failing step and exits non-zero (ruling 2026-11-27-2b10b4d item 3).
# Regenerates the outputs and runs the docs lint. Not the tests: builders run those of what they changed, and CI runs
# every one (ruling COMPILER-2026-12-23-c9a section 6). Needs the .NET 10 runtime.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v dotnet >/dev/null || { echo "prepush: no dotnet runtime, so the engine checker cannot run" >&2; exit 1; }
export CI=1  # a missing checker fails the run instead of skipping it

python tools/deck_report.py >/dev/null
python tools/publish_decks.py
python tools/blocker_triage.py >/dev/null
python tools/corpus_line.py  # all Commander-legal cards, 20 minutes or more
python tools/text_check.py

# Nothing may differ from what is committed: stale output (C5) or an uncommitted edit.
changed=$(git status --porcelain)
[[ -z "$changed" ]] || { printf 'prepush: tree differs from the commit:\n%s\n' "$changed" >&2; exit 1; }

python tools/docs_lint.py
echo "prepush: all steps passed"
