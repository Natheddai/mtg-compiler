# Compiler ruling — card batch 3 compiler half: re-pin to engine 0.3.38 (DSL v0.27) + the batch's patterns

Date: 2026-12-17 · **Builder model: Sonnet. Reviewer model: Sonnet** (START §10.1: compiler work). No written walkthrough (§10.5). A fresh compiler thread. Roadmap: milestone 3, `notes/card-push-plan.md` batch 3; REVIEWER_STATUS "Next 3 slices" item 2. Engine half approved and merged: `rulings/engine/ENGINE-2026-12-12-8b49347-review.md` (merge `d4d8d32`).

**In plain terms:** the engine already plays batch 3 (lands and entering: reveal lands, "unless you have two or more opponents", Authority of the Consuls, Masterwork of Ingenuity, Urza's Incubator, mana with strings attached, hybrid mana, Temple of the False God, Path of Mettle). This slice teaches the compiler to write those cards so they count in the decks. Target: **15 of the 16** (Lorehold Archivist waits for batch 5). What could go wrong: a card needs one more piece than the batch gave; the report names it and why. Nothing is needed from the user.

## Process
1. Fetch this ruling from `mtg-reviewer` `main`. Branch from the compiler's `origin/main` (the branch your session is given); never push to `main`, never merge your own pull request.
2. **First commit**, verbatim from `mtg-reviewer` `main` `rulings/compiler/`: `COMPILER-2026-12-17-credit-rules.md` and this ruling.
3. **Second commit:** the credit-rules ruling's §1–§3 (Start doc lines, `HANDOFF.md` into the budgeted layout as its own no-decision commit, the vendored state-budget check). Then the re-pin, the patterns, `HANDOFF.md` and the report, in one pull request. Skills by the Start doc: `superpowers:systematic-debugging` when a test fails, `superpowers:verification-before-completion` before opening the PR. `bash tools/prepush.sh` on the committed tree, push, open the PR, wait for CI on its head (every `test` matrix entry, `corpus-line`, `docs-lint`). Then stop for one review.

## The re-pin
1. Vendor from `relay/engine-contract-0.3.38/` and `relay/engine-checkcard-0.3.38/` (only what code or tests read, each file unchanged, sums checked). `ENGINE_VERSION` 0.3.38; stamp `dsl` **0.27** (`card-dsl.v0.27.json`, `schema-diff-v026-v027.json` versionOk). Regenerate `output/v06/` and the deck files.
2. **Why 0.3.38 and not 0.3.40:** the engine's own contract says 0.3.39 and 0.3.40 change neither the schema nor the manifest nor any `check-card` verdict (only the manifest's `engine` string and `describe` wording). Re-pinning to 0.3.38 gives the same cards with no new relay; the next compiler re-pin takes whatever is newest then.
3. **What the manifest adds:** read `COMPILER_README.md`'s "Engine 0.3.38" section for the exact shapes, and copy the engine's `b3-card-*.json` shape files it names as test fixtures. In short: choices as a permanent enters (`choose` creatureType or color, read back by `{"chosen": ...}` in selectors), `enterAsCopy` with `of` and `optional`, `optionalCost` reveal on `enterTapped`, `unless` opponents `atLeast`, other-scope entry replacements (`enterTapped` only), mana spend restrictions and spend riders, "could produce" mana, hybrid in mana and activation costs, `addMana` fixed combinations, `activateIf` with `anyOf` subtypes and `controls atLeast`, transforming double-faced cards, damage to each `[selector]`, random choice among a selector.
4. **Read the manifest, never a list of your own (C3); each recogniser is data with tests (C8),** one test per shape and per named refusal, in general wording (any creature type, any colour, any land subtype, any selector the manifest allows). Say so where a pattern fits only one card.
5. **Refuse by name:** Lorehold Archivist // Restore Relic (counts cards in a graveyard, a token copy of a card in exile, preparation: batch 5); a token that would need entry choices (engine O-47: a token gets none); "enters as a copy" of anything the manifest's `copySourceFields` can't select.

## Carried
- **Chromatic Star** (review `COMPILER-2026-12-12-05d35bd` Q2): run the 0.3.38 checker on it again; say in the report whether it still gets stuck. Not a deck card; no fix here.
- Engine L2 (the affordability check doesn't plan Fíli and Kíli's restricted mana) is an engine matter: the card still compiles and passes `check-card`; note it under the card in the report.

## Expected (not targets)
Spectator Seating, Spire Garden, Furycalm Snarl, Game Trail, Authority of the Consuls, Masterwork of Ingenuity, Urza's Incubator, Fíli and Kíli, Joyous, Carnelian Orb of Dragonkind, Exotic Orchard, Rugged Prairie, Dwalin, Weaponmaster (if not already counted), Sunbillow Verge, Temple of the False God, Path of Mettle // Metzali, Tower of Triumph. Not expected: Lorehold Archivist // Restore Relic.

## Report
Usual template: `git log -3 --oneline`, `git status --short`; CI links; gates line; corpus line (was all 2675/32502); deck line (was Dain 32/79, Frodo 32/76, Slow Samurai 25/73, Vrondiss 26/77); coverage delta per status; the status-change list with the reason for each card that didn't make it; the four deck files' SHA-256s (Play takes them through the relay); `tools/card_push_plan.py` re-run with batch counts; the state-budget check's result on `HANDOFF.md`; **"Magic scenarios to check"**, e.g. "Furycalm Snarl with a Mountain in hand: the player is asked to reveal; no reveal, it enters tapped."
