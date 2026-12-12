# Compiler review — PR 11 (`05d35bd`): the compiler-only side job — **approved**, merged `a01f63c`

Date: 2026-12-12 · Reviewer: a separate review thread (not the builder) · Builder: the side-job builder thread (report names Opus; the ruling allowed Sonnet) · Ruling built: `COMPILER-2026-12-12-87975a7-compiler-only.md` · Roadmap: milestone 3 (the compiler side of 12 deck cards) and the corpus line.

**In plain terms:** approved and merged. The compiler now reads "add one mana of any color", two-symbol mana like {R}{R} or {B}{G}, "enters tapped unless you control a Mountain" (or a basic land, or an Equipment), and "activate only as a sorcery / only once each turn". 108 more Commander cards are fully supported (2567 → 2675), such as Birds of Paradise, City of Brass, Lotus Petal and Manalith; no card lost support. As expected, your four decks' counts don't change yet: each of the 12 deck cards still needs an engine piece. The builder's two questions are settled below. Nothing is needed from you.

## What was checked
- **Commits:** `a9374bb` rulings: both files equal `mtg-reviewer` `main` byte for byte · `d40992e` P076–P077 (`mtg_compiler/mana_timing.py`), P075 "a/an", restriction binding, tests, regenerated `output/` · `05d35bd` report + HANDOFF.
- **CI on `05d35bd`:** `test (3.10)`, `test (3.13)`, `corpus-line` success on both the push and pull-request runs, `lint` success; nothing failed.
- **Tests:** `tests/test_mana_timing.py` 55 passed locally (6 checker witnesses skipped here, no .NET; they ran in CI). **Reviewer ablation:** making "Activate only once each turn." bind as sorcery timing fails `test_a_restriction_joins_the_activated_ability_on_its_line[Activate only once each turn.-fields1]`.
- **No card lost support (compiler side):** reviewer parsed every Commander-legal Oracle text (`relay/oracle/oracle-cards-20261127.jsonl.gz`, 31,797 cards) with `parse_text(..., "0.26")` on `origin/main` and on the PR head: 108 newly parse fully, 0 lost. The checker side is the report's §5 (one residue → checker-fail, Chromatic Star) and CI's byte-stable corpus line.
- **Oracle reads:** a random 20 of the 108 (seed 12): Geothermal Crevice, Cutthroat Contender, Lotus Petal, Great Forest Druid, Utopia Tree, Desolation Prowler, Bog Wreckage, Dwarven Ruins, Abandoned Outpost, Drake Hatchling, Lightning Wolf, Frilled Oculus, Irrigation Ditch, City of Brass, Havenwood Battleground, Nomadic Elf, Putrid Leech, Fire Drake, Manalith, Castle Embereth. Every compiled ability matches its Oracle text (any colour is W + U, B, R, G, never C; {A}{A} is one `addMana` amount 2; {A}{B} two `addMana`; once-each-turn and sorcery land on their own line's ability).
- **Spend restrictions stay refused** (ruling item 5): Haven of the Spirit Dragon and Fíli and Kíli stay unsupported, tested; their deck `blocker` now names the restriction.
- **Deck files:** `dain.json` and `vrondiss.json` changed only in five unsupported cards' `blocker` text (the next unread line); no `status` or compiled card changed. Deck line unchanged (Dain 32/79, Frodo 32/76, Slow Samurai 25/73, Vrondiss 26/77), as the ruling expected.

## The builder's two questions
- **Q1, Mountain and Equipment written as the subtype alone:** accepted, no change. CR 205.3d: an object can't have a subtype that doesn't go with one of its types, so "subtype Mountain" already means a land and "subtype Equipment" already means an artifact; the noun parser is the one P075 already used, and the checker passes Castle Embereth. "Basic land" is `supertypes` Basic + `types` Land, as ruled.
- **Q2, Chromatic Star stuck in the checker:** an engine checker finding (the 0.3.37 smoke stops on a `ManaChoiceRequest` for "{1}, {T}, Sacrifice: Add one mana of any color" plus a graveyard draw trigger, while Lotus Petal and Manalith pass). Not a deck card. Added to card batch 3's engine half as checker item **K5** in `ENGINE-2026-12-12-41a321a-double-strike.md` (amended in place: the batch 3 builder hasn't committed it). Batch 3 already reworks mana choices and the checker.

## Findings (none blocks)
- **K6 (deviation, accepted):** "Activate only as a sorcery." keeps its `activate-timing` triage label: its three deck hosts each have another gap first.
- The report's own bug (deck files not republished on the first run) was caught by the suite and fixed before the push; reported, as asked.

## Merge and next
**Merged by this review thread** as `a01f63c` (merge commit, guarded on head `05d35bd`), under the standing merge rule. The order rule of the side-job ruling is met: batch 3's compiler half may start once batch 3's engine half merges. Corpus line: all **2675/32502**, precon 90/652 (Prophetic Prism), own 100/280.
