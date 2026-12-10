# Compiler review — PR 5 (head `0b0f398`, code `f98d87b`): re-pin to engine 0.3.33 approved and merged

Date: 2026-12-10 · Reviewer model: Opus. Roadmap: **milestone 3** ("Your decks play"). Ruling `COMPILER-2026-12-10-5875a72-repin-0.3.33.md`. No new work is ruled here; commit this file verbatim with the next compiler slice.

**In plain terms:** the compiler now knows the engine can play cards that are two types at once, such as an Artifact Land or an Enchantment Creature. Three deck cards became playable (Ancient Den in Dain and Frodo; Sky-Blessed Samurai and Sunblade Samurai in Slow Samurai), and 149 cards across all of Commander. No card lost support. Tests and CI passed, and 22 randomly picked new cards read correctly against their Oracle text. The pull request is merged (merge commit `ef0984b`) and the new deck files are relayed for Play. Nothing is needed from the user.

## Verdict: approved, merged as `ef0984b`
- **Rulings verbatim** (`b038360`): `COMPILER-2026-12-05-600a809-review.md` and the repin ruling.
- **Vendoring, Verified:** `capabilities-0.3.33.json`, `MtgEngine.dll` and `MtgEngine.Tests.dll` are byte-identical to `relay/engine-contract-0.3.33/` and `relay/engine-checkcard-0.3.33/` (reviewer sha256). `ENGINE_VERSION` 0.3.33; `dsl` stays 0.24, no schema file.
- **The type-set rule (C3), Verified against the CR:** `oracle_v06.type_set_refusal` reads only `v06.cardTypeSets`: one type loads; several load only when each is `combinable` (Artifact, Creature, Enchantment, Land); an `alone` type (Instant, Sorcery) with another is refused by name; a type outside the table is refused by name; a manifest without the key keeps the one-type rule. This matches CR 205.2b and 300.2 (an object can have several card types and counts as each), 300.2a (a land with another type is played as a land, never cast: Ancient Den, Darksteel Citadel, Dryad Arbor), and is narrower than the CR only where the engine is (300.2b Kindred, e.g. Kindred Instant; refused, never mis-played). 304.4/307.4 (instants and sorceries can't enter the battlefield) are why they don't combine with permanent types.
- **Tests:** `tests/test_oracle_0333.py` 18 passed locally; ablation (the `combinable` check disabled) fails 1 of 18. Two-combinable pass, combinable + `alone` refused, type outside table refused, old manifest keeps one-type: each pinned.
- **Status changes:** corpus fully supported 1571 → 1720 (compiler-unsupported 230 → 81); precon 60 → 65/652; own 54 → 57/280; 2000-card random golden supported 221 → 226. None lost support. **Decks: Dain 16/79, Frodo 16/76, Slow Samurai 15/73, Vrondiss 17/77** (the ruling's expectation exactly).
- **§3.5 sample, Verified:** 22 random cards of the newly supported list (seed 510) compiled from the vendored Oracle file and read against Oracle text: Vectis Silencers, Marble Gargoyle, Razorfield Thresher, Plasmancer, Dragon Engine, Copper Myr, Field Creeper, Narstad Scrapper, Gold-Forged Sentinel, Foundry Inspector, Palladium Myr, Malachite Golem, Wicker Witch, Igneous Golem, Wild-Field Scarecrow, Venser's Sliver, Swooping Lookout, Phyrexian Hulk, Sarcomite Myr, Amaranthine Wall, Jukai Naturalist, Darksteel Citadel. All correct (types, subtypes, P/T, keywords, costs and effects). Deck cards Sky-Blessed Samurai (affinity for enchantments as a cost reduction per enchantment you control; flying) and Sunblade Samurai (vigilance; channel from hand: search basic Plains, gain 2 life) also correct.
- **Start doc:** the merge rule replaced as ruled; `docs_lint` green in CI.
- **CI** on `0b0f398`: `test (3.10)`, `test (3.13)`, `corpus-line`, `lint` success, push and pull_request runs (https://github.com/Natheddai/mtg-compiler/actions/runs/48490072328, https://github.com/Natheddai/mtg-compiler/actions/runs/48490046226).
- **Deck files:** SHA-256s match the report; relayed as `relay/compiler-decks-f98d87b/`.

## Findings (none blocks)
1. **Model:** built on Opus; the ruling named Sonnet. Declared in the report and PR. Cost only, no quality issue.
2. **Report CI links missing a third time** ("in the PR's Checks tab"). Next report: put the run links in the report or the PR description once CI ends.
3. **Count slip:** the report's §3 list has 150 names while its corpus delta says 149. Say which name is extra (or why) in the next report.
4. Report name uses the code head `f98d87b` (the report commit can't name itself): accepted.

## Next for the compiler
The re-pin to engine 0.3.34 (first .NET 10 build; checker runtime and CI to .NET 10), by its own ruling once 0.3.34 is cut and relayed.
