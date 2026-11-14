# Corpus summary

> UPPER BOUND: until the engine publishes its real acceptance rules, `compiled` counts overstate what can be played. The engine rejects every card whose type set is not exactly Creature, Land, Instant or Sorcery, and the compiler does not check that. `typeLineCheck` below counts from `type_line` (front face) to show the size of the overcount; it does not change any status.

Oracle: `precon-oracle.json` sha256 `80e0a73b7318c6e91b3c3818e71f2b17e4fc899008688cca1c782fc7c072c518`  
Fetched: 2026-11-13  Schema: 0.5  Engine: 0.2.19

## Overall (647 distinct non-basic cards)

- compiled: 5
- compiled-but-engine-unsupported: 5
- failed-validation: 0
- unparseable: 637
- excluded: 0
- compiler-error: 0

## Type-line check (counted from type_line (front face), not engine-verified)

| type set | all cards | of which compiled |
|---|---|---|
| accepted-set | 488 | 5 |
| Artifact | 101 | 0 |
| Enchantment | 52 | 0 |
| Planeswalker | 6 | 0 |
| other | 0 | 0 |

## Decks

| deck | commander | non-basic | playable | unsupported | invalid | unparseable | excluded | basics (copies) |
|---|---|---|---|---|---|---|---|---|
| animated-army | Bello, Bard of the Brambles | 82 | 1 | 1 | 0 | 80 | 0 | 18 |
| built-from-scratch | Daretti, Scrap Savant | 71 | 0 | 3 | 0 | 68 | 0 | 29 |
| chishiro | Chishiro, the Shattered Blade | 73 | 0 | 0 | 0 | 73 | 0 | 27 |
| draconic-rage | Vrondiss, Rage of Ancients | 73 | 0 | 0 | 0 | 73 | 0 | 27 |
| elven-council | Galadriel, Elven-Queen | 74 | 1 | 0 | 0 | 73 | 0 | 26 |
| forged-in-stone | Nahiri, the Lithomancer | 68 | 1 | 0 | 0 | 67 | 0 | 32 |
| mirror-mastery | Riku of Two Reflections | 72 | 0 | 1 | 0 | 71 | 0 | 28 |
| peer-through-time | Teferi, Temporal Archmage | 69 | 1 | 0 | 0 | 68 | 0 | 31 |
| planar-portal | Prosper, Tome-Bound | 73 | 0 | 0 | 0 | 73 | 0 | 27 |
| reap-the-tides | Aesi, Tyrant of Gyre Strait | 70 | 2 | 0 | 0 | 68 | 0 | 30 |
| sworn-to-darkness | Ob Nixilis of the Black Oath | 68 | 0 | 0 | 0 | 68 | 0 | 32 |

## Top blockers (by distinct cards affected; top 25)

| blocker | cards | only blocker for | decks |
|---|---|---|---|
| missing: unmatched_text | 444 | 444 | 11 |
| missing: variable_x | 71 | 59 | 11 |
| missing: effect_tutor | 31 | 27 | 10 |
| missing: keyword_equip | 20 | 17 | 10 |
| missing: cost_sacrifice | 17 | 13 | 6 |
| missing: keyword_enchant | 17 | 13 | 6 |
| missing: replacement_effect | 11 | 8 | 9 |
| missing: effect_tap | 10 | 10 | 6 |
| missing: modal_modes | 8 | 6 | 6 |
| missing: additional_cost_kicker | 6 | 3 | 5 |
| missing: cost_discard | 6 | 4 | 6 |
| missing: effect_destroy_all | 6 | 6 | 5 |
| missing: keyword_protection | 3 | 2 | 3 |
| engine: card type set ['Artifact', 'Land'] not implemented (cardTypes: Creature, Instant, Land, Sorcery; single type only) | 2 | 2 | 1 |
| missing: condition_commander | 2 | 2 | 2 |
| missing: effect_exile_all | 2 | 2 | 2 |
| missing: effect_fight | 2 | 1 | 2 |
| missing: effect_single_pump | 2 | 1 | 2 |
| engine: card type set ['Artifact'] not implemented (cardTypes: Creature, Instant, Land, Sorcery; single type only) | 1 | 1 | 1 |
| engine: layout 'adventure' defined but not implemented | 1 | 1 | 1 |
| engine: layout 'split' defined but not implemented | 1 | 1 | 1 |
| missing: cost_payLife | 1 | 0 | 1 |
