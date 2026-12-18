# Compiler ruling — card batch 4 compiler half: re-pin to engine 0.3.42 (DSL v0.28) + the batch's patterns

Date: 2026-12-18. No model named (Duet, REVIEWER_START §10.1). No written walkthrough (§10.5). A fresh compiler thread. Milestone 3 plan `notes/milestone-3-plan.md` row C4; REVIEWER_STATUS "Next 3 slices" item 1. Engine half approved and merged: `rulings/engine/ENGINE-2026-12-18-0585d5a-review.md` (merge `af50d1e`).

**In plain terms:** the engine now plays batch 4 (damage that grows, moves or is capped; attack costs; can't-cast and block rules; extra combat; myriad). This slice teaches the compiler to write those cards so they count in the decks. Target: **all 17**.

## Process
1. Fetch this ruling from `mtg-reviewer` `main`. Branch from the compiler's `origin/main`; never push to `main`, never merge your own pull request.
2. **First commit:** this ruling, verbatim, in `rulings/`.
3. Then the re-pin, the patterns, `HANDOFF.md` and the report, in one pull request. `bash tools/prepush.sh` on the committed tree, push, open the PR, check CI on its head once when it finishes (no polling). If checks still fail late in a long session, stop, write down what is left in `HANDOFF.md`, and say so: a fresh session picks it up.

## The re-pin
1. Vendor from `relay/engine-contract-0.3.42/` and `relay/engine-checkcard-0.3.42/` (only what code or tests read, each file unchanged, sums checked). `ENGINE_VERSION` 0.3.42; stamp `dsl` **0.28** (`card-dsl.v0.28.json`, `schema-diff-v027-v028.json` versionOk). Regenerate `output/v06/` and the deck files.
2. **What the manifest adds:** `COMPILER_README.md` "Engine 0.3.42" has the exact shapes: effect nodes `additionalCombatPhase`, `attackingCopies`, `cantCast`, `castFromGraveyard`, `chooseSource`, `mustBlock`, `reflexive`, `untap`; instead nodes `addDamage` and `lifeFloor` with `replaces.source`; keyword `myriad`; conditions `firstCombatPhase`, `step`; selector states `attacking`, `blocking`; trigger `amountAtLeast`; `{C/P}` costs.
3. **Read the manifest, never a list of your own (C3); each recogniser is data with tests (C8)**, one test per shape and per named refusal, in general wording. Say so where a pattern fits only one card.
4. **Card text:** work from the Oracle text in `relay/oracle/` (the batch-3 review's answer stands: there are no card files to copy).

## Cards (the engine's 17)
Torbran, Thane of Red Fell; Opal-Eye, Konda's Yojimbo; Worship; Dragonborn Champion; Ghostly Prison; Norn's Annex; Grappling Hook; Rule of Law; Silence; Genji Glove; Norika (as named in the engine's ruling); Eiganjo, Seat of the Empire; Desert; Goldspan Dragon; Reliquary Tower; Blade of Selves; Thorin (as named in the engine's ruling). Refuse by name, if met: The Reaver Cleaver (E5, computed amounts) and Lorehold Archivist // Restore Relic (E8, prepare).

## Carried
- Engine findings from batch 3 (Mox Jasper's checker gate, Sun-Spider's hybrid main): the engine fixed both in 0.3.42 (`879f370`, `88fe134`). Run the 0.3.42 checker on both and say in the report whether they now pass.

## Report
Usual template: `git log -3 --oneline`, `git status --short`; CI links; gates line; corpus line (was 2899); deck line before and after; coverage delta per status; the status-change list with the reason for each card that didn't make it; the four deck files' SHA-256s (Play takes them through the relay); the state-budget check's result on `HANDOFF.md`; **"Magic scenarios to check"** for two or three of the batch's cards in plain words.
