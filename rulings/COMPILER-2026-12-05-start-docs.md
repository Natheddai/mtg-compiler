# Compiler ruling — Start doc to the current process (branch + pull request, coordinator-run threads)

Date: 2026-12-05 · **Builder model: Sonnet** (docs and one script comment; no compiler code, no output change). Fresh thread. Roadmap: none advanced directly; process fix asked by the user (Second Opinion audit 2026-12-05, item 3, `Natheddai/mtg-management` `reports/2026-12-05-builder-project-audit.md` finding 6). The compiler's next card work (re-pin to engine 0.3.33) follows when the engine's multi-type cards are approved and relayed.

**In plain terms:** the compiler's instruction file still describes the old way of working: pushing straight to `main`, the user pasting rulings and relaying messages, and a reviewer in a separate chat. The builder already works on branches, so this only makes the file say what really happens, the same change the Play builder's file got. It costs one short Sonnet session and changes no card. What could go wrong: a docs-lint failure, which CI catches. Nothing is needed from the user except merging the pull request after the review.

## Process
1. Fetch this ruling from `mtg-reviewer` `main`; if it isn't there, stop and say so. Work on the branch your session is given, based on `origin/main`. Never push to `main`, never merge your own pull request.
2. **First commit:** `rulings/COMPILER-2026-12-05-c967e8e-review.md` (the approval of PR 1, waiting to be committed) and this ruling, both verbatim from `mtg-reviewer` `main` `rulings/compiler/`.
3. Then the changes below, `HANDOFF.md` (current ruling; "this slice touches"; drop the line that says the re-pin awaits review), and the report. Run `bash tools/prepush.sh` on the committed tree, push the branch, open a pull request against `main`, and wait for CI on its head (`test` on every matrix entry, `corpus-line`, `lint`/`docs-lint`).

## Changes to `CLAUDE.md` (Start), modelled on Play's (`mtg-reviewer` `rulings/play/CLAUDE.start.md`)
- **Checklist step 3:** `git push --dry-run origin HEAD:<branch>` (your working branch, never `main`).
- **Checklist step 4:** CI on the latest SHA of `main` **and** on the head of any open pull request of yours (same job list as now). CI runs on both `push` and `pull_request`, so a PR head has two runs; both count.
- **Checklist step 6:** the example says `push dry-run ok to <branch>`.
- **"How work is done here":**
  - Replace "The reviewer is a separate chat and reads GitHub only" with Play's wording: work runs as threads in one claude.ai project; its coordinator starts your thread with a ruling and starts a separate review thread when you open a pull request; the reviewer reads GitHub only (pull requests, commits, CI, `reports/`); the user relays nothing and is asked only Magic or direction questions.
  - A **branch and pull request** bullet as Play's: branch from `origin/main`, push it, open a PR against `main`; never push to `main`, never merge your own PR; the user merges after the review verdict; fixes asked in review go on the same branch; never force-push.
  - Pre-push: `bash tools/prepush.sh && git push -u origin HEAD:<branch>` (not `HEAD:main`). Never push after it fails.
  - End-of-slice line: `PR <link>, CI green at <SHA>, report in reports/` (replaces `pushed <SHA>, CI green, report in reports/`).
  - Rulings: "When your thread is started with a ruling (`new ruling <file>`)" instead of "When the user says". Keep "never write to `mtg-reviewer`".
  - Engine gaps: "write it up in the report; the reviewer relays it" instead of "for the user to relay". Engine files still reach you only through `mtg-reviewer` `relay/`, placed by the reviewer and named in a ruling.
- `tools/prepush.sh` line 2 comment: `git push -u origin HEAD:<branch>`. Comment only; the script's checks are unchanged.
- Look for the same old wording in `README.md`, `HANDOFF.md` and `docs/` (not `rulings/`, `reports/` or the CHANGELOG, which are history) and fix any live instruction that says push to `main`, the user relays or pastes rulings, or a separate reviewer chat. The Perchance steps (the user pastes a batch into Perchance) are a real user task and stay.
- `python tools/docs_lint.py` stays green: no version number or hash enters `CLAUDE.md`.

## Report
The usual template, short: gates line (pytest, prepush), CI link on the PR head, the removed-lines check (`mtg-reviewer` `tools/removed_lines.py` is the reviewer's; just list each removed `CLAUDE.md` clause and where its replacement is), deck line and corpus line (unchanged: no code changed), and no "Magic scenarios" (nothing in play changed; say so).

## What comes next (not this slice)
The re-pin to engine 0.3.33 (multiple card types), its own ruling once the engine slice is approved and relayed. Expected movers: Ancient Den, Sky-Blessed Samurai, Sunblade Samurai, Wild-Field Scarecrow and the eight "you may search" artifact creatures (compiler O-18).
