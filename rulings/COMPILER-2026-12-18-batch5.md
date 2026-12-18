# Compiler ruling — card batch 5 compiler half: re-pin to engine 0.3.46 (DSL v0.30) + the batch's patterns

Date: 2026-12-18. **Builder model: Sonnet** (Claude Code session the user starts; START §10.1). **Reviewer model: Sonnet.** No written walkthrough (§10.5). Milestone 3 plan `notes/milestone-3-plan.md` row C5; REVIEWER_STATUS "Next 3 slices" item 1. Engine half approved and merged: `rulings/engine/ENGINE-2026-12-18-13a79f7-review.md` (part 1) and `ENGINE-2026-12-18-7047dfb-review.md` (part 2).

**In plain terms:** the engine now plays batch 5. This slice teaches the compiler to write those cards so they count in the decks, plus the three cards C4 held back. Target: **all 10**.

## Process
1. Fetch this ruling from `mtg-reviewer` `main`. Branch from the compiler's `origin/main`; never push to `main`, never merge your own pull request.
2. **First commit:** this ruling, verbatim, in `rulings/`.
3. Then the re-pin, the patterns, `HANDOFF.md` and the report, in one pull request. `bash tools/prepush.sh` on the committed tree before every push; open the PR; check CI on its head once when it finishes (no polling). If CI fails on several pushes in a row, stop and write down what is left in `HANDOFF.md`.

## The re-pin
1. Vendor from `relay/engine-contract-0.3.46/` and `relay/engine-checkcard-0.3.46/` (only what code or tests read, each file unchanged, sums checked). `ENGINE_VERSION` 0.3.46; stamp `dsl` **0.30** (`card-dsl.v0.30.json`; the schema-diffs v028→v029 and v029→v030 are versionOk). Regenerate `output/v06/` and the deck reports.
2. **What the manifest adds:** `COMPILER_README.md` sections "Engine 0.3.44" to "Engine 0.3.46" have the exact shapes (616.1f order choice for draws, life and moves; static computed amounts; `replacementSource` with colours; two-effect lists; "if you do / if you don't" per choice).
3. **Read the manifest, never a list of your own (C3); each recogniser is data with tests (C8)**, one test per shape and per named refusal, in general wording. Say so where a pattern fits only one card.
4. **Card text:** the Oracle text in `relay/oracle/`.

## Cards (the engine's 10)
Blackblade Reforged; Takeno, Samurai General; Swords to Plowshares; The Reaver Cleaver; Scourge of Valkas; Warstorm Surge; Dragon Tempest; and C4's held-back three: Torbran, Thane of Red Fell; Dragonborn Champion; Opal-Eye, Konda's Yojimbo. A card the 0.3.46 checker still rejects is reported with the checker's reason, not worked around (C4).

## Report
Usual template: `git log -3 --oneline`, `git status --short`; CI links; gates line; corpus line (was 2962); deck line before and after; coverage delta per status; the status-change list with the reason for each card that didn't make it; the four deck files' SHA-256s.
