# Compiler ruling — C6: batch 6 compiler half (re-pin to engine 0.3.51, DSL v0.35) and the card-status list

Date: 2026-12-19. **Builder model: Sonnet.** **Reviewer model: Sonnet.** No written walkthrough (START §10.5). Milestone 3 plan `notes/milestone-3-plan.md` row C6; REVIEWER_STATUS "Next 3 slices" item 1. Engine halves approved and merged: E6a parts 1–4 (engine PRs 22–25, `ENGINE-2026-12-19-7e440ac-review.md` for the last) and E6b (PR 27, `ENGINE-2026-12-19-747db9e-review.md`). The card-status slice (`COMPILER-2026-12-18-card-status-list.md`) is merged; this slice keeps that list current.

**In plain terms:** the engine now plays the cards of batches 6a and 6b (zone returns and blinks, new costs and activations, scry, draw and discard, "until end of turn" spell effects, dice tables). This slice re-pins the compiler to that engine and teaches it to write those cards, so they count in the four decks. Target: **every card the 0.3.51 checker accepts**; a card it refuses is reported with the checker's reason, not worked around (C4).

## Process
1. Fetch this ruling from `mtg-reviewer` `main`. Branch from the compiler's `origin/main`; never push to `main`, never merge your own pull request.
2. **First commit:** this ruling, verbatim, in `rulings/`.
3. Then the re-pin, the patterns, `HANDOFF.md` and the report, in one pull request. `bash tools/prepush.sh` on the committed tree before every push; open the PR; check CI on its head once when it finishes (no polling). If CI fails on several pushes in a row, stop and write down what is left in `HANDOFF.md`.

## The re-pin (0.3.46 → 0.3.51, one step)
1. Vendor from `relay/engine-contract-0.3.51/` and `relay/engine-checkcard-0.3.51/` (only what code or tests read, each file unchanged, sums checked). `ENGINE_VERSION` 0.3.51; stamp `dsl` **0.35** (`card-dsl.v0.35.json`; the schema-diffs v030→v031 … v034→v035 are all versionOk). Regenerate `output/v06/`, the deck reports, the corpus line and `card-status.tsv`.
2. **What the manifest adds:** `COMPILER_README.md` sections "Engine 0.3.47" to "Engine 0.3.51" have the exact shapes (zone returns and blinks, additional costs, new activated costs and effects, destroy for any permanent type, scry, spell `pump`/`grantKeyword` on a target and on a group until end of turn, `rollDice` with a results table, "X is the result" as a computed amount, the `if` rider on spell effects).
3. **Read the manifest, never a list of your own (C3); each recogniser is data with tests (C8)**, one test per shape and per named refusal, in general wording. Say so where a pattern fits only one card.
4. **Card text:** the Oracle text in `relay/oracle/`.

## Cards
All four decks' cards the 0.3.51 checker passes at least once the shapes exist. Named by the engine reviews: Heroic Intervention, Loran's Escape, Blacksmith's Skill, Call to Glory, Rile, Strength-Testing Hammer, Component Pouch (E6b); Big Score, Seize the Spoils, Thrill of Possibility, Tormenting Voice, Mask of Memory, Beast Within, Gruul Turf, Duergar Hedge-Mage, Argentum Armor, Hoard-Smelter Dragon, Imperial Oath, Cloudshift and Banishing Light (E6a). Start from the card-status list: take the cards whose only blockers are the shapes above; list every deck card still failing with its blocker or the checker's reason, and the engine slice that would take it. Known engine leftovers, not to be worked around: Forge Anew's second ability (engine O-54), Path of Ancestry (O-55), Mask of Memory's open item (O-52), Flawless Maneuver's free cast (alternative cost, E7a), Barbarian Class (class levels, E8).
Also close the compiler's own O-1 and O-18 items where the new manifest allows (team-pump instants now exist as spell group `pump`; report each O-n you close or leave).

## Report
Usual template: `git log -3 --oneline`, `git status --short`; CI links; gates line; corpus line (was 2998) and deck line before and after (was Dain 45/79, Frodo 42/76, Slow Samurai 34/73, Vrondiss 36/77); coverage delta per status; the status-change list with the reason for each card that didn't make it; the four deck files' SHA-256s and `card-status.tsv`'s; the engine's findings for relay (engine cards the checker refuses that the manifest says it accepts). After merge the reviewer relays the decks and the status file; do not write to `mtg-reviewer`.
