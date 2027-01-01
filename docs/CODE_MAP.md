# Code map
One line per module: what it reads. Open the one you need; find a pattern row with `grep -n P053 mtg_compiler/pattern_table.py`.

## Card text to nodes (`mtg_compiler/`)
- normalize: faces, reminder text, `~`
- keywords: keyword lines
- patterns: a card's text, modes, joins
- pattern_sentences: one sentence
- pattern_table: the rows, in order
- pattern_build: matched row to nodes
- pattern_costs: activation costs
- pattern_words: number and type words
- pattern_missing: what the schema lacks
- pipeline: assembles the card
- activated_extras: activation limits, targets never offered
- amounts: computed amounts
- attack_duty: must attack, Chaos Dragon
- attack_goad: unblocked, goad, historic
- auras: Auras
- batch2: triggers, counters
- batch3: lands, entering
- batch4: damage, combat, casting rules
- batch5: amounts, lists, watchers
- batch6: spell lists, scry, discard
- batch7: common phrases
- batch8: group bonuses
- batch9: chosen targets
- batch10: chosen type, named counters
- batch11: 0.38 shapes
- batch12: look at the top cards
- batch13: equip and cast costs, mass effects
- batch14: kept and counted mana
- choices: bulleted modes, gift
- chosen_destroy: destroy the chosen
- class_levels: Classes
- cost_modifiers: costs more or less
- creature_grants: riot, uncounterable
- dice: dice
- events: combat and damage triggers
- exile_play: exile, then play
- grants: granted keywords and abilities
- group_bonus: bonus to a named group
- joined_parts: an ability taken apart, known parts joined
- library_top: top card, hideaway
- mana_timing: mana and turn wordings
- mixed_mana: mana in any combination
- monarch_sneak: monarch, graveyard casts
- object_phrases: "target nonland permanent"
- optional: "you may", "if you do"
- other_casts: other ways to cast
- pay_reveal: pay X, reveal X
- planeswalkers: loyalty
- plurals: subtype plurals
- prepared: prepare spells
- prevention: prevent damage to itself
- sagas: Sagas
- search: library searches
- spell_targets: spell on a creature
- stack_copies: copies on the stack
- token_copy: copy tokens
- tokens: tokens
- trigger_targets: attach targets
- watchers: others entering
- x_costs: X spells
- draft_patterns: parked (C7)

## The engine's rules on a card (`ManifestOracle`)
- oracle_v06: entry point, constraints
- oracle_json: values, matchers
- oracle_card: faces, casts, enchant
- oracle_abilities: abilities, modes
- oracle_triggers: triggers
- oracle_replacements: entering, "unless"
- oracle_statics: statics
- oracle_amounts: amounts, X, conditions
- oracle_costs: costs, mana symbols
- oracle_node_fields: fields and values
- oracle_targets: selectors, targets
- oracle_effects: single effects
- oracle_effect_lists: effect lists, dice
- oracle_zone_returns: zone returns

## Data and translations
- card_pool, corpus, decks, oracle_fields: cards, names, lists
- cli, intake_split, intake_v06: translations
- roundtrip_v06: compare with the text
- roundtrip_render, roundtrip_selectors: nodes to English
- engine_checkcard, validate, version: checker, schema, pin

## Tools (`tools/`)
- deck_report: compile and judge a card
- corpus_line: every card, checker too
- compare_cards: every card, before and after
- text_check: supported cards against their text
- render_check: the printed side
- render_words, render_objects, render_costs, render_effect, render_abilities: its wordings
- play_cards: scripted games
- publish_decks, blocker_triage: decks, blockers
- perchance_batch, perchance_roundtrip, perchance_vocab: translation jobs
- docs_lint, fetch_oracle, oracle_from_bulk: docs, card data
