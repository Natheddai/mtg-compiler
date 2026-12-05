# Report: Start doc to branch + pull request (ruling COMPILER-2026-12-05-start-docs)

**Summary (Verified):** `CLAUDE.md` and the `tools/prepush.sh` comment now describe the real process: branch and PR, coordinator-run threads, reviewer relays engine gaps. No code, card, deck or corpus output changed. Model: ruling names Sonnet; this thread runs Sonnet. No mistakes found in my own work.

## Start of slice
`git log -3 --oneline` (before the report commit): see PR; first commit is the two rulings verbatim (`58f6497`). Working tree clean at start.

## Removed `CLAUDE.md` clauses and where the replacement is
| Removed | Replacement |
|---|---|
| "relay anything you need from it through the user" (intro) | "write up anything you need from it in your report; the reviewer relays it" (intro) |
| Step 3 `HEAD:main` | Step 3 `HEAD:<branch>`, never `main` |
| Step 4 (CI on pushed SHA only) | Step 4 adds latest `main` SHA and any open PR head; both push and pull_request runs count |
| Step 6 "push dry-run ok to main" | "ok to <branch>" |
| "The reviewer is a separate chat and reads GitHub only: the repo, CI and reports/" | Threads-in-one-project wording, separate review thread, user relays nothing (How work is done, bullet 1) |
| `git push origin HEAD:main` | New "Branch and pull request" bullet, then `git push -u origin HEAD:<branch>` |
| "pushed <SHA>, CI green, report in reports/" | "PR <link>, CI green at <SHA>, report in reports/" |
| "When the user says new ruling" | "When your thread is started with a ruling" |
| "report for the user to relay" | "report; the reviewer relays it" |

Left as is on purpose: "Never force-push `main`; never rewrite pushed history" (consistent with the new bullet), Perchance steps (real user task), `rulings/`, `reports/`, CHANGELOG (history). Searched `README.md`, `DESIGN_NOTE.md`, `docs/`, `HANDOFF.md`: no other live instruction says push to `main`, user relays/pastes rulings, or separate reviewer chat. HANDOFF line about the re-pin awaiting review was replaced.

## Gates
- `python tools/docs_lint.py`: ok. `bash tools/prepush.sh`: all steps passed, 2054 passed (pytest), deck and corpus byte-stability checks included.
- CI on the PR head: see the PR checks (Windows/Linux matrix per repo CI).
- Deck line and corpus line: unchanged (no code changed).
- Magic scenarios: none; nothing in play changed.
