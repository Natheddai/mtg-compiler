<!-- budget total=10000 preamble=300 -->
# MTG card compiler — State

Replaced each slice, not appended. Finished items move to `reports/` (this repo's report history is its CHANGELOG).

## Version and head <!-- budget 600 -->
- Engine pin `0.3.38` (`capabilities-0.3.38.json`); DSL stamp `0.27`, schema `schema/card-dsl.v0.27.json` (C6). One compile path.
- Checker: `tools/engine-checkcard/` (0.3.38 pack), pinned by `tests/test_engine_checkcard.py`; `KNOWN_ENGINE_DISAGREEMENTS` empty.
- Branch protection: ruleset on `main` (PR required, no force-push, no deletion).
- Full text: archive block "2026-12-17, from 25ce404 — Version and head".

## Current ruling <!-- budget 900 -->
`rulings/COMPILER-2026-12-17-batch3.md` with `rulings/COMPILER-2026-12-17-credit-rules.md`; report `reports/2026-12-17-5ed55b0.md`.

Corpus (compiler + engine checker): **all Commander-legal 2899/32502, precon 102/652, own 115/280**.
Decks (basics excluded): **Dain 40/79, Frodo 33/76, Slow Samurai 27/73, Vrondiss 30/77**.
Standing rules, triage, published decks and pre-push: archive block "2026-12-17, from 25ce404 — Current ruling".

## This slice touches <!-- budget 1200 -->
Re-pin to 0.3.38 (manifest, schema 0.27, checker pack, examples, `oracle_v06.py`, `roundtrip_v06.py`); `mtg_compiler/batch3.py` (P078-P086), `patterns.py` (audit, fallback, joins, `_bind_activation_restriction`); `tools/deck_report.py` (`dfc`); `data/blocker_triage.json` (20 stale phrases out); `tests/test_batch3.py` and re-pin test updates; `output/`; `DESIGN_NOTE.md`; credit rules (`CLAUDE.md`, `tools/state-budget/`, `docs-lint.yml`).

## Open items <!-- budget 5000 -->
- **O-1 — Engine findings for relay** (reports `2026-12-11-c3d5d66` §8 and 2026-12-17): the 0.3.38 checker fails Mox Jasper ("Activate only if you control a Dragon": its smoke activates without one, 602.5) and Sun-Spider, Nimble Webber (`GoToMainFor(0)` ends at turn 36); the older findings (self `becomesTapped`/`becomesTarget` triggers, menace smoke, shorthand chosen targets, Sejiri Merfolk, Summit Apes) are not re-checked here. Hybrid mana is in 0.3.38.
- **O-2 — Parked drafts D01a-D05** (X, kicker, protection, fight, tap): stay isolated under C7 until the manifest declares the exact capability. No manifest declares variable amounts, so D01a/D01b stay parked specifically.
- **O-4 — Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
- **O-5 — Faces and modes.** Adventure and transforming double-faced cards (`dfc`) are compiled; modal DFCs, `prepare` (Lorehold Archivist, batch 5) and other layouts stay refused by layout name.
- **O-18 — Left over:** about 19 one-turn team-pump instants ("Creatures you control get +N/+M until end of turn") are compiler-unsupported: since 0.3.35 the manifest has a spell `pump`, but only on target creature (`spellTriples`; the group form is `Constraint`, relay to the engine). Left: "gets +N/+M and gains <keyword>", negative pumps, modal spells with the new rows (Go Forth, Professor's Warning: `Unimplemented`), and hybrid/Phyrexian costs (Mutagenic Growth, Double Cleave: `Parameter`). (The two-type cards that waited here are supported since the 0.3.33 re-pin.) Still not loadable: Kindred (not in `cardTypes`), an Artifact Creature token (`createToken` `types` takes one entry), and 205.1a "becomes a [type]" (no node; leave Unimplemented).
- **O-19 — Not done:** `named` filters (card name not passed to the builder), shuffle `none`. Watcher `stats` are read from 0.26 (`watcherSource.fieldsSince`). Still unread: dies/leaves watchers beyond P074's heads.
- **O-20 — Cost modifiers, not done:** "that target ..." on spells, "from your graveyard", "the first ... each turn" (unread); the "can't reduce ... to less than" floor, conditions, coloured reductions (refused by name); a second "This ability costs" sentence on one host (Plate Armor).
- **O-22 — Computed amounts, not done:** pump `+X/+0` amounts, `statOf` of `triggerObject`, X in a mana cost, "this way", "its controller gains" ("that much damage" is read in P074 as `eventAmount`). Die results are not in the engine (its O-32): refused by name (`dice_result`).
- **O-27 — Triage follow-ups, done** (ruling 03b91df): affinity, Channel and the second activated effect are built; the old labels are in line (`multi-effect` 20 cards, `tap-untap` 4). Left: two-effect triggers were not checked for `multi-effect`; Tyvar's Stand, Heroic Intervention, Cloudshift and Eerie Interlude are untagged on purpose (report §4). Slow Samurai's oracle file is built offline by `tools/oracle_from_bulk.py`; `fetch_oracle.py` would rebuild `corpus-oracle.json` for all four decks (network, by the user).
- **O-26 — Dice, not done:** "roll a six-sided die", X dice, "whenever you roll a die" (each die, not each instruction), an opponent's roll, Attractions, a spell's roll, a roll as a cost, an upkeep head that rolls; everything that depends on a result (engine O-32).
- **O-25 — Optional wording, not done:** "you may" in a spell, over more than one effect, in front of a cost ("you may pay {1}. When you do ..."), or as "you may have <self> deal ..." to anything but itself (54 residue lines); "If you do" after a trigger (the engine's O-31) and "If you don't". An ability word in front of an activated ability is not dropped (Boast carries its restriction in reminder text the normaliser removes; Tymora's Invoker's "Sleight of Hand" is a plain label): a later ruling could allow it from a list of the plain labels.

- **O-28 — Side job left over** (report `2026-12-12-d40992e` §7): selector for a land or artifact subtype is `subtypes` alone (declared deviation); Chromatic Star passes the 0.3.38 checker. Read since batch 3: "Activate only if you control/have", spend restrictions and riders, fixed mana combinations. Still unread: "Activate only during/as an instant", three or more mana symbols in one `{A}{B}{C}`, granted mana abilities.
- **O-29 — Batch 3 left over:** entry choices on tokens (engine O-47, `token_entry_choice`); an "other" entry group of two types (`entry_other`); copies of anything but a permanent (`entry_copy_source`); the engine's `b3-card-*.json` shape files were not in the relay, so the tests' expected shapes are written from COMPILER_README.

## Next <!-- budget 1500 -->
Wait for the review (the review thread merges once approved and CI is green). Next three slices (one-line goals; none passes the next milestone):
1. Play part B + bot v1 step 2a (Play builder): open the PR, then review.
2. Engine combat preview (Opus): change write-up, then reviewer go-ahead.
3. Compiler batch 4 after its engine half merges (damage and rules changes, 15 deck cards by `card_push_plan.py`).
No Play re-pin until the user asks.
