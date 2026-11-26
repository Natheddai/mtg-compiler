# Compiler ruling — 2bbcbf5..bf9b05e (short names, subtype plurals)

Reviewer model: Claude Opus 5.5 · Date: 2026-11-26 · **Builder model: Sonnet.**

## 0. Access test first, before any other work
1. Run the access checklist (overhaul v2.3, steps 1–4): attach this repo (push) and `Natheddai/mtg-reviewer` (read), fetch, and dry-run the push to `main`.
2. **Real test push:** commit this ruling verbatim to `rulings/` as its own commit and **push it immediately**, before anything else.
3. Post the evidence line: the pushed commit hash, `git ls-remote origin main` equal to it, whether the GitHub plugin was needed. Then **stop and wait** for the user to say "go".
4. If any step fails: stop, and tell the user the repo name, the step and the exact error. Do not work around it.

## Verdict
**Approved.** CI green on `bf9b05e`. Removing `Sloth` from the irregular table instead of guessing was the right call.

## Asks
1. **Finding 1, your reading is confirmed.**
2. **Finding 2:** no-comma short forms ("Dáin") stay blocked. Too easy to over-match.
3. **Next items:** the engine's next slices are C (self enters-tapped incl. `unless`), Commander basics, Treasure, multi-face. Nothing to do on your side until they ship.

## This slice: session-start overhaul (docs only)
Apply `Natheddai/mtg-reviewer` `proposals/2026-11-26-session-start-overhaul-v2.md` (**v2.3, approved by the user**) to this repo:
1. **CLAUDE.md = Start:** the access checklist first (steps 1–6, builder version, CI workflow name `test`), then the hard rules as one-liners that **exactly match** headings in `docs/INVARIANTS.md`, then commands and pointers. **No version numbers or hashes.**
2. **New `docs/INVARIANTS.md`:** C1–C8, each heading = its one-liner, the full text, and its test names; any invariant without a test is listed as owed.
3. **HANDOFF.md = State:** the last code commit described, engine pin, current ruling, "this slice touches", open items with IDs (`O-n`), next. Finished items go to the report history.
4. **Docs lint** as its own workflow on every push (v2.3 patterns).
5. **Drop nothing:** the reviewer runs the removed-lines script on your diff.
Push, CI green (both workflows), stop. Then the user runs the fresh-chat acceptance test.
