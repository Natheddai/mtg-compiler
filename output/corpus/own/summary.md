# Corpus summary

> UPPER BOUND: until the engine publishes its real acceptance rules, `compiled` counts overstate what can be played. The engine rejects every card whose type set is not exactly Creature, Land, Instant or Sorcery, and the compiler does not check that. `typeLineCheck` below counts from `type_line` (front face) to show the size of the overcount; it does not change any status.

Oracle: `corpus-oracle.json` sha256 `940c9f65e3ca2494e68e8f58a37c8b0b86bf6b2fe2899bb4522638fd5b586c0d`  
Fetched: 2026-11-13  Schema: 0.5  Engine: 0.3.5

## Overall (217 distinct non-basic cards)

- compiled: 3
- compiled-but-engine-unsupported: 4
- failed-validation: 0
- unparseable: 209
- excluded: 1
- compiler-error: 0

## Type-line check (counted from type_line (front face), not engine-verified)

| type set | all cards | of which compiled |
|---|---|---|
| accepted-set | 135 | 3 |
| Artifact | 64 | 0 |
| Enchantment | 18 | 0 |
| Planeswalker | 0 | 0 |
| other | 0 | 0 |

## Decks

| deck | commander | non-basic | playable | unsupported | invalid | unparseable | excluded | basics (copies) |
|---|---|---|---|---|---|---|---|---|
| dain | Dáin of the Ancient Halls | 79 | 3 | 4 | 0 | 72 | 0 | 21 |
| frodo | Frodo, Determined Hero | 76 | 0 | 1 | 0 | 75 | 0 | 24 |
| vrondiss | Vrondiss, Rage of Ancients | 77 | 0 | 0 | 0 | 76 | 1 | 23 |

## Top blockers (by distinct cards affected; top 25)

| blocker | cards | only blocker for | decks |
|---|---|---|---|
| missing: unmatched_text | 115 | 115 | 3 |
| missing: keyword_equip | 46 | 41 | 3 |
| missing: variable_x | 17 | 13 | 3 |
| missing: effect_tutor | 9 | 8 | 3 |
| missing: cost_discard | 7 | 5 | 3 |
| missing: keyword_protection | 5 | 4 | 2 |
| missing: replacement_effect | 4 | 3 | 3 |
| missing: cost_sacrifice | 3 | 2 | 3 |
| missing: keyword_enchant | 3 | 3 | 1 |
| engine: layout 'adventure' defined but not implemented | 2 | 2 | 1 |
| missing: cost_payLife | 2 | 2 | 2 |
| missing: effect_tap | 2 | 1 | 2 |
| missing: modal_modes | 2 | 2 | 1 |
| engine: card type set ['Artifact', 'Land'] not implemented (cardTypes: Artifact, Creature, Instant, Land, Sorcery; single type only) | 1 | 1 | 2 |
| engine: card type set ['Enchantment'] not implemented (cardTypes: Artifact, Creature, Instant, Land, Sorcery; single type only) | 1 | 0 | 1 |
| engine: layout 'dfc' defined but not implemented | 1 | 0 | 1 |
| missing: effect_destroy_all | 1 | 1 | 1 |
| missing: layout_prepare | 1 | 1 | 1 |
