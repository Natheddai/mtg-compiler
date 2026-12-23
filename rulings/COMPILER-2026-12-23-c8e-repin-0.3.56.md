# Compiler ruling — C8e: re-pin to engine 0.3.56, nine deck cards that look, pay and choose

Date: 2026-12-23 · **Builder model: Sonnet. Reviewer model: Sonnet.** Walkthrough: no (START §10.5). Milestone 3; compiler half of engine E8b. **Starts after C8d merges.**

**In plain terms:** the engine can now play nine more of your deck cards. This slice teaches the compiler to write them. Nothing is needed from you.

## 1. Re-pin 0.3.55 → 0.3.56, DSL 0.38 → 0.39
Vendor from `relay/engine-contract-0.3.56/` and `relay/engine-checkcard-0.3.56/` (only what code or tests read, unchanged, sums checked). `COMPILER_README.md` "0.3.56" gives the JSON; where it and this table differ, it wins. Read the new manifest tables, don't copy them (C3): `lookTop`, `resolutionPayment`, `whenPaid`, `putBack`, `resolutionChoice`.

## 2. The nine deck cards
| Card | Shape |
|---|---|
| Dáin's Company | `lookTop` four, take a Dwarf or Equipment, rest to the bottom at random |
| Herald's Horn | type chosen on entry; cost reduction; `lookTop` one at upkeep |
| Gathering Stone | type chosen on entry; cost reduction; `lookTop` one, two triggers |
| Dawn of Hope | trigger `gainsLife`; `pay`, if you do |
| Ancestral Katana | `pay`, when you do (reflexive) |
| Brave the Elements | `choose` a colour; protection for a group |
| Feat of Resistance | counter, `choose` a colour, protection on the same target |
| Brainstone | draw, then put cards from hand on top in any order |
| Orcrist, Goblin-cleaver | `choose` a creature type; one Treasure for each |

## 3. The same sentences on other cards
Recount from `card-status.tsv` after C8d and take those these shapes cover whole. Refuse by name what the manifest doesn't take, among them a payment that isn't optional or has X or hybrid mana, and a look that takes more than one card.

**Engine gap:** the checker passes a card that reads "the chosen type" without choosing one on entry. The compiler must refuse that itself, with a test (C4).

## 4. Rules and pass bar
C3, C4, C8: one test per shape and per named refusal. Stamp 0.39 (C6). Regenerate `output/v06/`, deck reports, corpus line and `card-status.tsv`. **Pass bar:** all nine cards supported in every deck that holds them, on top of C8d's result: Dain +2, Frodo +2, Samurai +5, Vrondiss +1; a card that misses is reported with the checker's reason.

## 5. Carried from the C8d review (`COMPILER-2026-12-23-125a93e-review.md`)
Do these after section 2; they don't move the pass bar.
- Triggered +1/+1 counters on "[another] target creature you control" and other qualified creature targets: manifest `triggerListTarget` allows them, the compiler still refuses them.
- O-31, "this or another X" left over: `dies` triggers (Headless Rider, Mycoid Shepherd) and keyword, stat or `anySubtypes` filters can't use `selfOrAnother`; name the engine ask in the report. Loran, Disciple of History still misses a nonlegendary copy of itself because the checker can't drive the `anyOf` shape for it: same, name the ask.

## Process
As in `COMPILER-2026-12-23-c8c-repin-0.3.54.md`, "Process". **Install .NET first:** without it the card tests skip the engine checker and still pass; the report states that none were skipped. Check the last CI run before opening the PR and name any failing test in the PR and the report.
