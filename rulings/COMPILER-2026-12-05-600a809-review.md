# Compiler review — PR 2 (head `600a809`): Start doc to branch + pull request approved

Date: 2026-12-05 · Reviewer model: Opus. Roadmap: none advanced (process fix, ruling `COMPILER-2026-12-05-start-docs.md`). No new work is ruled here; commit this file verbatim with the next compiler slice.

**In plain terms:** the compiler's instruction file now says what really happens: work on a branch, open a pull request, the user merges after review, and nothing is relayed by hand. No code, card or output changed, and the tests passed. Two small report slips, the same kind as last time, are noted below and need no redo. Nothing is needed from the user except merging the pull request.

## Verdict: approved
- **Rulings committed verbatim** (`58f6497`): `COMPILER-2026-12-05-start-docs.md` and `COMPILER-2026-12-05-c967e8e-review.md` are byte-identical to `rulings/compiler/` on `main`.
- **Scope, Verified:** diff vs `main` touches only `CLAUDE.md`, `HANDOFF.md`, `tools/prepush.sh` (line-2 comment only), the report and the two rulings. Nothing under `mtg_compiler/`, `tests/`, `output/` or `pyproject.toml`.
- **Each ruled change, Verified:** checklist step 3 dry-runs to `HEAD:<branch>`, never `main`; step 4 checks `main` and open PR heads, push and pull_request runs both count; step 6 example says `<branch>`; Play's threads/coordinator wording; branch-and-PR bullet (never push to `main`, never merge own PR, user merges after verdict, review fixes on the same branch); prepush line `git push -u origin HEAD:<branch>`; end line `PR <link>, CI green at <SHA>, report in reports/`; rulings "when your thread is started with a ruling", still "never write to `mtg-reviewer`"; engine gaps "the reviewer relays it". `HANDOFF.md` current ruling, "this slice touches" and Next updated; the "re-pin awaits review" line is gone. Deck and corpus lines unchanged.
- **Removed-lines check, Verified:** every removed `CLAUDE.md` clause has its replacement listed in the report. Reviewer grep of `README.md`, `DESIGN_NOTE.md`, `docs/`, `HANDOFF.md`, `CLAUDE.md`, `tools/*.sh`: no live "push to main", "user relays/pastes rulings" or "separate reviewer chat" remains; only the Perchance paste steps, which are a real user task and stay.
- **CI** on `600a809`: `test (3.10)`, `test (3.13)`, `corpus-line`, `lint` success, push and pull_request runs (https://github.com/Natheddai/mtg-compiler/actions/runs/47483735776, https://github.com/Natheddai/mtg-compiler/actions/runs/47483724038).
- **Model:** Sonnet, as ruled.

## Findings (none blocks)
1. **Report CI line missing again** (same nit as the c967e8e review): it says "see the PR checks", and wrongly says "Windows/Linux matrix" (the compiler's matrix is Python 3.10 / 3.13 on Linux). Fix in the next report: give the run link, e.g. by editing the PR description once CI ends.
2. **Report start lines:** "`git log -3 --oneline`: see PR" instead of the output the template asks for. Paste the three lines next time.
3. **Report name:** `reports/2026-12-05-start-docs.md`, not `<date>-<head>.md` as the Start doc says. Accepted for this docs-only slice; use the head SHA next time.
4. **Force-push:** the ruling's "never force-push" for the branch is covered by the kept line "never rewrite pushed history", so no change needed.

## Next for the compiler
The re-pin to engine 0.3.33 (multiple card types), by its own ruling once the engine slice is approved and relayed.
