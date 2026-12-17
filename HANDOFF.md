<!-- budget total=10000 preamble=300 -->
# MTG card compiler — State

Replaced each slice, not appended. Finished items move to `reports/` (this repo's report history is its CHANGELOG).

## Version and head <!-- budget 600 -->
- Engine pin `0.3.37` (`capabilities-0.3.37.json`); DSL stamp `0.26`, schema `schema/card-dsl.v0.26.json` (C6). One compile path.
- Checker: `tools/engine-checkcard/` (0.3.37 pack), pinned by `tests/test_engine_checkcard.py`; `KNOWN_ENGINE_DISAGREEMENTS` empty.
- Branch protection: ruleset on `main` (PR required, no force-push, no deletion).
- Full text: archive block "2026-12-17, from 25ce404 — Version and head".

## Current ruling <!-- budget 900 -->
`rulings/COMPILER-2026-12-12-ci-hardening.md` with `rulings/COMPILER-2026-12-12-05d35bd-review.md`; report `reports/2026-12-12-383f8e2.md`.

Corpus (compiler + engine checker): **all Commander-legal 2675/32502, precon 90/652, own 100/280**.
Decks (basics excluded): **Dain 32/79, Frodo 32/76, Slow Samurai 25/73, Vrondiss 26/77**.
Standing rules, triage, published decks and pre-push: archive block "2026-12-17, from 25ce404 — Current ruling".

## This slice touches <!-- budget 1200 -->
`.github/workflows/ci.yml`, `.github/workflows/docs-lint.yml`, `requirements.txt`, `tests/test_hardening.py`. Nothing under `mtg_compiler/`, `output/` or `schema/`.

## Open items <!-- budget 5000 -->
- **O-1 — Engine findings for relay** (report `2026-12-11-c3d5d66` §8): the 0.3.37 checker never puts a self `becomesTapped` or a `becomesTarget` trigger on the stack (24 corpus cards), nor a watcher `becomesTapped` (1); its smoke blocks a menace attacker with one creature and casts a sorcery off-phase; `triggerTargetAny` excludes a chosen target with a shorthand word (triggered damage to `target creature`/`any target`); no hybrid mana (13 cards incl. Dwalin); Sejiri Merfolk and Summit Apes still fail the self-static smoke. Re-opens the next time the engine ships a new contract.
- **O-2 — Parked drafts D01a-D05** (X, kicker, protection, fight, tap): stay isolated under C7 until the manifest declares the exact capability. No manifest declares variable amounts, so D01a/D01b stay parked specifically.
- **O-4 — Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
- **O-5 — Faces and modes.** Only Adventure is compiled among multi-face layouts.
- **O-18 — Left over:** about 19 one-turn team-pump instants ("Creatures you control get +N/+M until end of turn") are compiler-unsupported: since 0.3.35 the manifest has a spell `pump`, but only on target creature (`spellTriples`; the group form is `Constraint`, relay to the engine). Left: "gets +N/+M and gains <keyword>", negative pumps, modal spells with the new rows (Go Forth, Professor's Warning: `Unimplemented`), and hybrid/Phyrexian costs (Mutagenic Growth, Double Cleave: `Parameter`). (The two-type cards that waited here are supported since the 0.3.33 re-pin.) Still not loadable: Kindred (not in `cardTypes`), an Artifact Creature token (`createToken` `types` takes one entry), and 205.1a "becomes a [type]" (no node; leave Unimplemented).
- **O-19 — Not done:** `named` filters (card name not passed to the builder), shuffle `none`. Watcher `stats` are read from 0.26 (`watcherSource.fieldsSince`). Still unread: dies/leaves watchers beyond P074's heads.
- **O-20 — Cost modifiers, not done:** "that target ..." on spells, "from your graveyard", "the first ... each turn" (unread); the "can't reduce ... to less than" floor, conditions, coloured reductions (refused by name); a second "This ability costs" sentence on one host (Plate Armor).
- **O-22 — Computed amounts, not done:** pump `+X/+0` amounts, `statOf` of `triggerObject`, X in a mana cost, "this way", "its controller gains" ("that much damage" is read in P074 as `eventAmount`). Die results are not in the engine (its O-32): refused by name (`dice_result`).
- **O-27 — Triage follow-ups, done** (ruling 03b91df): affinity, Channel and the second activated effect are built; the old labels are in line (`multi-effect` 20 cards, `tap-untap` 4). Left: two-effect triggers were not checked for `multi-effect`; Tyvar's Stand, Heroic Intervention, Cloudshift and Eerie Interlude are untagged on purpose (report §4). Slow Samurai's oracle file is built offline by `tools/oracle_from_bulk.py`; `fetch_oracle.py` would rebuild `corpus-oracle.json` for all four decks (network, by the user).
- **O-26 — Dice, not done:** "roll a six-sided die", X dice, "whenever you roll a die" (each die, not each instruction), an opponent's roll, Attractions, a spell's roll, a roll as a cost, an upkeep head that rolls; everything that depends on a result (engine O-32).
- **O-25 — Optional wording, not done:** "you may" in a spell, over more than one effect, in front of a cost ("you may pay {1}. When you do ..."), or as "you may have <self> deal ..." to anything but itself (54 residue lines); "If you do" after a trigger (the engine's O-31) and "If you don't". An ability word in front of an activated ability is not dropped (Boast carries its restriction in reminder text the normaliser removes; Tymora's Invoker's "Sleight of Hand" is a plain label): a later ruling could allow it from a list of the plain labels.

- **O-28 — Side job left over** (report `2026-12-12-d40992e` §7): selector for a land or artifact subtype is `subtypes` alone (declared deviation); the 0.3.37 checker gets stuck on Chromatic Star's `ManaChoiceRequest` (engine finding for relay); "Activate only if/during/as an instant", spend restrictions, three or more mana symbols and granted mana abilities stay unread or refused by name.

## Next <!-- budget 1500 -->
Wait for the review (the review thread merges once approved and CI is green). Then batch 3's compiler half (lands and entering; re-pin 0.3.38) per `notes/card-push-plan.md` in mtg-reviewer, after the batch 3 engine merge; the O-1 findings and the Chromatic Star finding (O-28) go to its engine half. No Play re-pin until the user asks.
