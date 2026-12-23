# Compiler ruling — C8b: re-pin to engine 0.3.53, ten deck cards, and chosen targets in triggers

Date: 2026-12-23 · **Builder model: Sonnet. Reviewer model: Sonnet.** Walkthrough: no (START §10.5). Milestone 3 plan row C8; compiler half of engine E7a. **Starts after C8a merges** (it builds on C8a's re-pin and lords).

**In plain terms:** the engine can now play ten more of your deck cards (Path to Exile, Sword of Fire and Ice, Hero's Blade and others). This slice teaches the compiler to write them, and the same sentences on a few hundred other cards. Nothing is needed from you.

## 1. Re-pin 0.3.52 → 0.3.53, DSL 0.35 → 0.36
Vendor from `relay/engine-contract-0.3.53/` and `relay/engine-checkcard-0.3.53/` (only what code or tests read, unchanged, sums checked). Read `COMPILER_README.md` "Engine 0.3.53" first. Schema change: one enum value (`search.library: targetController`). New manifest keys to read, not copy (C3): `triggerListTarget`, `attachTriggerObject`, `qualifiedTarget`, `activatedGroups`, `effectLists.searchTargets`. Nonlegendary lords and Keymaster Rogue / Storm Sculptor should now pass the checker (engine F1, F3): report the counts C8a left failing.

## 2. The ten deck cards (every shape passes the 0.3.53 checker; the engine's shape files are in its report's card table)
| Card | Unread text | Shape |
|---|---|---|
| Hero's Blade (Frodo, Samurai) | "you may attach ~ to it" | triggered `attach`, `attachment` self, `to` `{of: permanent, ref: triggerObject}`, optional |
| Hammer of Nazahn (Frodo) | "Whenever ~ or another Equipment you control enters, you may attach that Equipment to target creature you control" | one trigger on Equipment you control; `attachment` the trigger object, `to` a chosen target, optional |
| Imperial Subduer, Kitsune Dawnblade (Samurai) | "[you may] tap target creature [you don't control]" | triggered `tap`; "you don't control" is `controller: opponent` |
| Sword of Fire and Ice (Frodo) | "deals 2 damage to any target and you draw a card" | triggered list: `damage` on the target, `draw` |
| Selfless Samurai (Samurai) | "Sacrifice ~: Another target creature you control gains indestructible ..." | activated `grantKeyword`, target `other: true` |
| The Lonely Mountain (Dain) | token ability (was refused as `Slot`) | activated `createToken` with `costModifier` and `timing: sorcery`. Reviewer probed the whole card: pass |
| Abandoned Air Temple (Dain) | "Put a +1/+1 counter on each creature you control" | activated `addCounters`, `mode: each`. Whole card probed: pass |
| Chain Reaction (Vrondiss) | "X damage to each creature, where X is the number of creatures on the battlefield" | spell `damage`, `amount` a `count`, `mode: each` |
| Path to Exile (Frodo, Samurai) | "Its controller may search their library for a basic land card, put that card onto the battlefield tapped, then shuffle" | list: `moveZone` to exile, then `search` with `library: targetController`, `optional: true` |

## 3. The same sentences on other cards (single-blocker counts from `card-status.tsv` at `054fcc0`; recount after C8a)
- **Trigger with one chosen target,** any trigger the compiler already reads: +1/+1 counters 73, pump 60, keyword 56, damage 52, tap 49. Alone, or with untargeted draw, gain or lose life around it. "Another target", "you control", "an opponent controls" and subtypes are selector fields.
- **Activated ability on a qualified target creature** (pump, keyword) 131, tap 27; **activated token** 37; **counters on each** 12.
- **Spell damage to each creature,** plain or filtered: up to 44; take only the filters the manifest lists.

The counts are phrase matches, so some cards need other things too. Refuse by name what the manifest doesn't take: "up to one target", two different targets, "gets +N/+N **and gains** [keyword]" on one chosen target in a trigger (20 cards; an engine ask, already carried), stun counters, "can't be blocked". Then stop; no further ranking in this slice.

## 4. Rules
C3, C4, C8 as always: one test per shape and per named refusal. Regenerate `output/v06/`, deck reports, corpus line and `card-status.tsv`. **Pass bar, on top of C8a's result:** Dain +2, Frodo +4 (Hero's Blade, Hammer, Sword, Path), Samurai +5 (Hero's Blade, Subduer, Dawnblade, Selfless Samurai, Path), Vrondiss +1; a named card that misses is reported with the checker's reason.

## Process
Fresh branch from `origin/main`, this ruling verbatim as the first commit. `bash tools/prepush.sh` before each push; tests print a summary plus failures only. Push work in progress about hourly with what's left in `HANDOFF.md`; at about 150k tokens of context do that and stop. If sections 1–2 are done and section 3 won't fit, open the PR with what is done and list the rest. One PR, one report (CI run URL, corpus and deck lines before and after, status changes with reasons, a random sample of 20 newly supported cards with their Oracle text, engine findings), then stop. Never merge.

## 5. From the C8a review (`COMPILER-2026-12-23-6710e4b-review.md`)
- Start figures: Dain 48, Frodo 53, Samurai 37, Vrondiss 48; corpus **3924**/32502, precon 147, own 168. C8a's HANDOFF and report say 3901; write the right figure in the new HANDOFF.
- Expected: 63 of the failing lords pass on the 0.3.53 checker (reviewer ran them). Sachi and Seshiro the Anointed still fail: report the checker's reason, don't work around it.
