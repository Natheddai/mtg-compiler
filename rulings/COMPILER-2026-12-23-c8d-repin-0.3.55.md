# Compiler ruling — C8d: re-pin to engine 0.3.55, nine deck cards with stories, statics and permissions

Date: 2026-12-23 · **Builder model: Sonnet. Reviewer model: Sonnet.** Walkthrough: no (START §10.5). Milestone 3 plan row C8; compiler half of engine E8a. **Starts after C8c merges.**

**In plain terms:** the engine can now play nine more of your deck cards. This slice teaches the compiler to write them. Nothing is needed from you.

## 1. Re-pin 0.3.54 → 0.3.55, DSL 0.37 → 0.38
Vendor from `relay/engine-contract-0.3.55/` and `relay/engine-checkcard-0.3.55/` (only what code or tests read, unchanged, sums checked). `COMPILER_README.md` "0.3.55" gives the JSON; where it and this table differ, it wins. New manifest keys to read, not copy (C3): `selfOrAnother`, `ruleStaticPlayers`, `ruleStaticWhile`, `zoneReturns.diedCard`, the 0.38 entries of `staticAffected`.

## 2. The nine deck cards
| Card | Shape |
|---|---|
| Fíli the Pathfinder | keyword `storied`; team bonus with `while: enduringStory`; "~ or another nontoken Dwarf" trigger (`selfOrAnother`) |
| Dáin, Lord of the Iron Hills | `attackCost` with `while: enduringStory` |
| Thorin Oakenshield | gated ward on artifacts and creatures (`anyTypes`) |
| Koll, the Forgemaster | group of enchanted or equipped tokens (`token`, `attachedBy`); dies trigger that returns the card to hand |
| Magda, Brazen Outlaw | cost: sacrifice with `count: 5`; `search` with `anyOf` |
| Sigarda's Aid | `castAsThoughFlash` |
| Explore | `additionalLand` |
| Iron Hills Blacksmith | artifact token with its own abilities |
| Bifur, Melodic Rider | `extraTrigger` |

## 3. The same sentences on other cards
Recount from `card-status.tsv` after C8c and take those these shapes cover whole. Refuse by name what the manifest doesn't take: a sacrifice count above 1 beside another cost, flash permission for anyone but you or with a condition, a died card that returns anywhere but to hand.

**Schema fault:** the 0.38 JSON schema accepts Koll, Magda and Blacksmith stamped 0.37; the checker refuses them. Stamp 0.38 (C6).

## 4. Rules and pass bar
C3, C4, C8: one test per shape and per named refusal. Regenerate `output/v06/`, deck reports, corpus line and `card-status.tsv`. **Pass bar:** all nine cards supported in every deck that holds them, on top of C8c's result: Dain +7, Vrondiss +1 (Explore), Frodo +1 (Sigarda's Aid); a card that misses is reported with the checker's reason.

## Process
As in `COMPILER-2026-12-23-c8c-repin-0.3.54.md`, "Process". Check the last CI run before opening the PR and name any failing test in the PR and the report.
