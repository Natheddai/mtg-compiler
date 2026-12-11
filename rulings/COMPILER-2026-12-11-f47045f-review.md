# Compiler review — PR 9 (`f47045f`): re-pin to engine 0.3.36 (DSL 0.25) + card batch 1 patterns — **approved**, merged `e676466`

Date: 2026-12-11 · Reviewer model: Opus · Builder: Opus 5.5 (the batch 1 builder thread, as ruled) · Rulings built: `COMPILER-2026-12-11-f8029c7-batch1.md`, `COMPILER-2026-12-11-batch1-r5.md` · Roadmap: milestone 3, `notes/card-push-plan.md` batch 1.

**In plain terms:** approved and merged. 11 batch cards now count for your decks: Dain 18 → 20, Frodo 17 → 24, Slow Samurai 16 → 18, Vrondiss 19 → 20; across all Commander cards 1766 → 1914, and no card lost support. Eight more batch cards are written correctly but wait on engine fixes in batch 2. Nothing is needed from you.

## What was checked
- **Commits:** `34f69f4` and `a08c27c` rulings: all three files equal `mtg-reviewer` `main` byte for byte · `5171edd` re-pin + patterns P066–P073 · `f47045f` report + HANDOFF. The builder's slip (a first ruling commit that also staged the 0.3.35 contract deletion) was rebuilt before push; the pushed history is clean.
- **Ruling r5:** `KNOWN_ENGINE_DISAGREEMENTS` holds exactly the four named cards, each with its engine defect and the ruling; `fullySupported` still needs the checker, so the four are not counted (deck report: `checkerVerdict` fail, `fullySupported` false for Commander's Plate). Anger, Celestial Armor, Silver Shroud Costume and Nagao are refused by the manifest with the missing key named (C3, no workaround).
- **Compiled cards read against Oracle text** (`output/decks/`): Champion's Helm (+2/+2; hexproof `while host` legendary), Mirror Shield (+0/+2, hexproof, granted trigger blocks/becomes blocked with a deathtouch `partner` → destroy `triggerObject`), Quick-Draw Katana (`while turn you`, +2/+0 and first strike), Wrench (+1/+1, vigilance, granted "{3}, {T}: tap target creature", printed "{2}, sacrifice: draw", equip {2}), Akroma's Memorial (five keywords + protection from B and R on creatures you control; the engine splits it into two grants, 702.16g), Hand of Honor (protection from black, bushido 1). All match.
- **The 45 "does not apply to the buddy" checker failures** (corpus, not deck cards): reviewer read the engine's `CheckCard.AssertStaticsLive` at `f8029c7`: it asserts every static of the card applies to a buddy copy, which is wrong for `affected` self (a static that affects only its own object). Smoke-harness defect, as the builder says; the compiled cards are not wrong.
- **Coverage:** corpus fully supported 1766 → 1914, precon 65 → 68, own 60 → 71; decks as above. No card lost support (builder compared card by card against the old corpus). 58 corpus cards are checker-fail (not counted), 26 compiler-unsupported by the manifest.
- **CI on `f47045f`:** `test (3.10)`, `test (3.13)`, `corpus-line` success on both runs (push and pull_request), `lint` success; nothing failed.

## Findings (none blocks; batch 2 engine must-fix list grows)
- **A1 widened:** the 11 "no legal target you could pay for" checker failures include "Tap target creature" on lands and artifacts (Ceremonial Groundbreaker, Trip Noose, Thinking Cap…), not only equip qualities. Batch 2 fixes the smoke for both.
- **A2 widened:** the self-static smoke (45 cards, plus Konda's count) and Spider-Girl, Legacy Hero's `no live entry for static grantKeyword/asLongAs`.
- The deck files' SHA-256s are in the report for a later Play relay; no Play re-pin until the user asks.

## Merge and next
**Merged by this review thread** as `e676466` (merge commit, guarded on head `f47045f`), under the standing merge rule. Next: card batch 2 (engine ruling with H1–H4 of `ENGINE-2026-12-11-522e9a2-review.md` and A1/A2/B1/C1 of `COMPILER-2026-12-11-batch1-r5.md` as widened here); the batch 2 re-pin drops the four R-5 entries.
