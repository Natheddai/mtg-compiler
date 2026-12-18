<!-- budget total=10000 preamble=300 -->
# MTG card compiler — State

Replaced each slice, not appended. Finished items move to `reports/` (this repo's report history is its CHANGELOG).

## Version and head <!-- budget 600 -->
- Engine pin `0.3.42` (`capabilities-0.3.42.json`); DSL stamp `0.28`, schema `schema/card-dsl.v0.28.json` (C6). One compile path.
- Checker: `tools/engine-checkcard/` (0.3.42 pack), pinned by `tests/test_engine_checkcard.py`; `KNOWN_ENGINE_DISAGREEMENTS`: Dragonborn Champion (O-1).
- Branch protection: ruleset on `main` (PR required, no force-push, no deletion).
- Full text: archive block "2026-12-17, from 25ce404 — Version and head".

## Current ruling <!-- budget 900 -->
`rulings/COMPILER-2026-12-18-batch4.md` (credit rules `rulings/COMPILER-2026-12-17-credit-rules.md` stand); report `reports/2026-12-18-c91dca8.md`.

Corpus (compiler + engine checker): **all Commander-legal 2962/32502, precon 106/652, own 129/280**.
Decks (basics excluded): **Dain 43/79, Frodo 40/76, Slow Samurai 31/73, Vrondiss 32/77**.
Standing rules, triage, published decks and pre-push: archive block "2026-12-17, from 25ce404 — Current ruling".

## This slice touches <!-- budget 1200 -->
Re-pin to 0.3.42 (manifest, schema 0.28, checker pack, examples, `oracle_v06.py` with `manaPatternPhyrexian`, `roundtrip_v06.py`, `tools/state-budget/` re-vendored); `mtg_compiler/batch4.py` (P087-P097), `patterns.py` (audit, fallback, joins, follow, M03 excepts); `data/blocker_triage.json` (21 stale phrases out, `checker-probe` in); `tests/test_batch4.py` and re-pin test updates; `output/`; `DESIGN_NOTE.md`.

## Open items <!-- budget 5000 -->
- **O-1 — Engine findings for relay** (report 2026-12-18): the 0.3.42 checker fails **Dragonborn Champion** (`dealsDamage` watcher never placed) and **Opal-Eye** (defender with bushido: "game over before declarations"). `addDamage` has no smoke probe; the loader takes `replaces.source.colors` but `amountSource.fields` doesn't list it. The C# oracle doesn't read `manaPatternPhyrexian`. Mox Jasper and Sun-Spider pass on 0.3.42.
- **O-2 — Parked drafts D01a-D05** (X, kicker, protection, fight, tap): stay isolated under C7 until the manifest declares the exact capability. No manifest declares variable amounts, so D01a/D01b stay parked specifically.
- **O-4 — Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
- **O-5 — Faces and modes.** Adventure and transforming double-faced cards (`dfc`) are compiled; modal DFCs, `prepare` (Lorehold Archivist, batch 5) and other layouts stay refused by layout name.
- **O-18 — Left over:** about 19 one-turn team-pump instants ("Creatures you control get +N/+M until end of turn") are compiler-unsupported: since 0.3.35 the manifest has a spell `pump`, but only on target creature (`spellTriples`; the group form is `Constraint`, relay to the engine). Left: "gets +N/+M and gains <keyword>", negative pumps, modal spells with the new rows (Go Forth, Professor's Warning: `Unimplemented`), and hybrid/Phyrexian costs (Mutagenic Growth, Double Cleave: `Parameter`). (The two-type cards that waited here are supported since the 0.3.33 re-pin.) Still not loadable: Kindred (not in `cardTypes`), an Artifact Creature token (`createToken` `types` takes one entry), and 205.1a "becomes a [type]" (no node; leave Unimplemented).
- **O-19 — Not done:** `named` filters (card name not passed to the builder), shuffle `none`. Watcher `stats` are read from 0.26 (`watcherSource.fieldsSince`). Still unread: dies/leaves watchers beyond P074's heads.
- **O-20 — Cost modifiers, not done:** "that target ..." on spells, "from your graveyard", "the first ... each turn" (unread); the "can't reduce ... to less than" floor, conditions, coloured reductions (refused by name); a second "This ability costs" sentence on one host (Plate Armor).
- **O-22 — Computed amounts, not done:** pump `+X/+0` amounts, `statOf` of `triggerObject` (read only in P095's reflexive damage), X in a mana cost, "this way", "its controller gains" ("that much damage" is read in P074 as `eventAmount`). Die results are not in the engine (its O-32): refused by name (`dice_result`).
- **O-27 — Triage follow-ups, done** (ruling 03b91df): affinity, Channel and the second activated effect are built; the old labels are in line (`multi-effect` 20 cards, `tap-untap` 4). Left: two-effect triggers were not checked for `multi-effect`; Tyvar's Stand, Heroic Intervention, Cloudshift and Eerie Interlude are untagged on purpose (report §4). Slow Samurai's oracle file is built offline by `tools/oracle_from_bulk.py`; `fetch_oracle.py` would rebuild `corpus-oracle.json` for all four decks (network, by the user).
- **O-26 — Dice, not done:** "roll a six-sided die", X dice, "whenever you roll a die" (each die, not each instruction), an opponent's roll, Attractions, a spell's roll, a roll as a cost, an upkeep head that rolls; everything that depends on a result (engine O-32).
- **O-25 — Optional wording, not done:** "you may" in a spell, over more than one effect, in front of a cost ("you may pay {1}. When you do ..."), or as "you may have <self> deal ..." to anything but itself (54 residue lines); "If you do" after a trigger (the engine's O-31) and "If you don't". An ability word in front of an activated ability is not dropped (Boast carries its restriction in reminder text the normaliser removes; Tymora's Invoker's "Sleight of Hand" is a plain label): a later ruling could allow it from a list of the plain labels.

- **O-28 — Side job left over** (report `2026-12-12-d40992e` §7): selector for a land or artifact subtype is `subtypes` alone (declared deviation); Chromatic Star passes the 0.3.38 checker. Read since batch 3: "Activate only if you control/have", spend restrictions and riders, fixed mana combinations. Read since batch 4: "Activate only during the end of combat step", granted mana abilities. Still unread: other "Activate only during/as an instant", three or more mana symbols in one `{A}{B}{C}`.
- **O-30 — Batch 4 left over:** Torbran (`damage_source_quality`, O-1); The Reaver Cleaver (`amount_that_many`, E5); "target creature blocks it" after a self-trigger head: unread; "or planeswalkers" reads as "you" until `cardTypes` has Planeswalker.
- **O-29 — Batch 3 left over:** entry choices on tokens (engine O-47, `token_entry_choice`); an "other" entry group of two types (`entry_other`); copies of anything but a permanent (`entry_copy_source`); the engine's `b3-card-*.json` shape files were not in the relay, so the tests' expected shapes are written from COMPILER_README.

## Next <!-- budget 1500 -->
Wait for the review (the review thread merges once approved and CI is green). Next three slices (one-line goals; none passes the next milestone):
1. Engine batch 5 (computed amounts, The Reaver Cleaver): change write-up, then reviewer go-ahead.
2. Compiler batch 5 after its engine half merges.
3. Engine batch 6a/6b, one at a time (milestone 3 plan).
No Play re-pin until the user asks.
