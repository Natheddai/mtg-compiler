#!/usr/bin/env bash
# Session start, and again after a resume:   bash tools/session_start.sh
# Prints one line: heads, State fresh or stale, push dry-run, CI. Exits non-zero when something needs a closer look
# (CLAUDE.md "Session start"). Uses git and `gh api` only.
set -uo pipefail
cd "$(dirname "$0")/.."
repo=Natheddai/mtg-compiler
bad=0
branch=$(git rev-parse --abbrev-ref HEAD)

git fetch -q --depth=50 origin main || { echo "session: fetch of main refused"; exit 1; }
main=$(git rev-parse origin/main)

# State is fresh when every commit after the last one that touched HANDOFF.md is docs only.
anchor=$(git log -1 --format=%H origin/main -- HANDOFF.md)
if ! git rev-parse -q --verify "$anchor^" >/dev/null; then
  state="stale (anchor at the clone's edge: fetch deeper)"; bad=1
elif git diff --name-only "$anchor..origin/main" | grep -qvE '(\.md$|^reports/|^rulings/)'; then
  state="stale (code after ${anchor:0:7})"; bad=1
else
  state=fresh
fi

if [[ "$branch" == main || "$branch" == HEAD ]]; then
  push="not on a working branch"; bad=1
elif git push -q --dry-run origin "HEAD:$branch" 2>/dev/null; then
  push=ok
else
  push=refused; bad=1
fi

ci() {  # $1 = commit
  local runs
  runs=$(gh api "repos/$repo/commits/$1/check-runs?per_page=100" \
         --jq '.check_runs[] | "\(.name)\t\(.conclusion // "running")"' 2>/dev/null) || { echo "unreadable"; return 1; }
  if [[ -z "$runs" ]]; then echo "not run yet"; return 0; fi
  local failed
  failed=$(awk -F'\t' '$2!="success" && $2!="skipped" && $2!="running" {print $1}' <<<"$runs" | sort -u | paste -sd,)
  if [[ -n "$failed" ]]; then echo "FAILED ($failed)"; return 1; fi
  if grep -qP '\trunning$' <<<"$runs"; then echo "running"; return 0; fi
  if ! grep -q '^test' <<<"$runs" || ! grep -q '^corpus-line' <<<"$runs"; then echo "not run yet"; return 0; fi
  echo "success"
}

main_ci=$(ci "$main") || bad=1
line="session: main ${main:0:7} (CI $main_ci), state $state, branch $branch"
if head=$(git ls-remote --heads origin "$branch" 2>/dev/null | cut -f1) && [[ -n "$head" && "$branch" != main ]]; then
  head_ci=$(ci "$head") || bad=1
  line+=" at ${head:0:7} (CI $head_ci)"
fi
echo "$line, push dry-run $push"
exit $bad
