# Compiler ruling — C8c: re-pin to engine 0.3.54, nine deck cards with chosen types, counters and counted bonuses

Date: 2026-12-23 · **Builder model: Sonnet. Reviewer model: Sonnet.** Walkthrough: no (START §10.5). Milestone 3 plan row C8; compiler half of engine E7b. **Starts after C8b merges** (it builds on C8b's re-pin).

**In plain terms:** the engine can now play nine more of your deck cards (the three banners, Shadowspear, Storm-Kiln Artist and others). This slice teaches the compiler to write them, and the same sentences on other cards. Nothing is needed from you.

## 1. Re-pin 0.3.53 → 0.3.54, DSL 0.36 → 0.37
Vendor from `relay/engine-contract-0.3.54/` and `relay/engine-checkcard-0.3.54/` (only what code or tests read, unchanged, sums checked). Read `COMPILER_README.md` "Engine 0.3.54" first: it gives the JSON for every shape below. New manifest keys to read, not copy (C3): `selector.chosen.positionsSince`, `namedCounters`, `removeKeywordGroup`, trigger field `orCopied`, amount kinds `countersOn`, `attachedTo`, `sharesType`.

## 2. The nine deck cards (all pass the 0.3.54 checker whole)
| Card | Unread text | Shape |
|---|---|---|
| Patchwork Banner (Vrondiss) | "Creatures you control of the chosen type get +1/+1" | `subtypes: [{chosen: creatureType}]` in the static's `affected`, plus the "as this enters, choose" replacement |
| Chronicle of Victory (Samurai) | the same with "and have first strike and trample"; "Whenever you cast a spell of the chosen type, draw a card" | one static per bonus or keyword; `castSpell` with the chosen type in `source` |
| Vanquisher's Banner (Samurai) | the same; "a **creature** spell of the chosen type" | `source` also has `types: [Creature]` |
| Door of Destinies (Samurai) | "put a charge counter on ~"; "get +1/+1 for each charge counter on ~" | triggered `addCounters`, `kind: charge`; amount `countersOn` |
| Dragon's Hoard (Vrondiss) | "put a gold counter on ~"; "{T}, Remove a gold counter from ~: Draw a card" | the same; cost `removeCounters`, `kind: gold` |
| Thran Power Suit (Frodo) | "gets +1/+1 for each Aura and Equipment attached to it and has ward {2}" | amount `attachedTo`, `anySubtypes`; ward as its own grant |
| Stoneforge Masterwork (Samurai) | "for each other creature you control that shares a creature type with it" | amount `sharesType`; the engine leaves the creature itself out |
| Shadowspear (Dain, Frodo) | "Permanents your opponents control lose hexproof and indestructible until end of turn" | activated `removeKeyword`, `mode: each` |
| Storm-Kiln Artist (Dain) | "Whenever you cast or copy an instant or sorcery spell"; "+1/+0 for each artifact you control" | `castSpell` with `orCopied: true`; amount `count` |

## 3. The same sentences on other cards (cards with only such text left, `card-status.tsv` at `6710e4b`; recount after C8b)
- **Cast or copy** 14 (Archmage Emeritus, Clever Lumimancer, Leonin Lightscribe): any effect the compiler already reads in a cast trigger.
- **Named counters:** put by a trigger 35, counted by a static 12, removed as a cost 7. Many also need something else.
- **Aura and Equipment counts** 17 (Champion of the Flame, Goblin Gaveleer, Golem-Skin Gauntlets, Graceblade Artisan). "Attached to **~**" on a creature that boosts itself is the same shape; Armament Master (others get it by what is attached to **it**) is not: refuse it.
- **Chosen-type groups** 10 (Rally the Ranks, Instruments of War; "all creatures" has no `controller`); **shares a type** 5 (Coat of Arms); **a group loses keywords** (Bonds of Mortality; not one target, a spell or a trigger).

The counts are phrase matches. Refuse by name what the manifest doesn't take: a named counter put by an activated ability or a spell, counters with rules of their own (stun, shield, loyalty), "lose" on one target, X counters as a cost, the chosen type in a trigger other than `castSpell`. Then stop; no further ranking in this slice.

**Known checker fault:** a **creature** that gives its whole team a counted bonus is refused with "7c delta +0/+0 not reflected on the buddy", though the engine is right (fix carried to engine E8a). List such cards in the report; don't work around it.

## 4. Rules
C3, C4, C8 as always: one test per shape and per named refusal. Regenerate `output/v06/`, deck reports, corpus line and `card-status.tsv`. **Pass bar, on top of C8b's result:** Dain +2, Frodo +2, Samurai +4, Vrondiss +2; a named card that misses is reported with the checker's reason.

## Process
Fresh branch from `origin/main`, this ruling verbatim as the first commit. `bash tools/prepush.sh` before each push; tests print a summary plus failures only. Push work in progress about hourly with what's left in `HANDOFF.md`; at about 150k tokens of context do that and stop. If sections 1–2 are done and section 3 won't fit, open the PR with what is done and list the rest. One PR, one report (CI run URL, corpus and deck lines before and after, status changes with reasons, a random sample of 20 newly supported cards with their Oracle text, engine findings), then stop. Never merge.

## 5. From the C8b review (`COMPILER-2026-12-23-4f32d15-review.md`)
- Start figures: Dain 50, Frodo 57, Samurai 42, Vrondiss 49; corpus 4068/32502, precon 148, own 178.
- `HANDOFF.md` O-1 says 10 cards are "checker-unsupported"; `corpus-line.md` shows 0. Correct the line.
- Put the CI run URL in the report.
- C8b's section 3 is parked (`notes/parked-c8b-section3.md`); don't take it up here.
