<!-- budget total=10000 preamble=300 -->
# MTG card compiler — State

Replaced each slice, not appended. Finished items move to `reports/` (this repo's report history is its CHANGELOG).

## Version and head <!-- budget 600 -->
- Engine pin `0.3.51` (`capabilities-0.3.51.json`); DSL stamp `0.35`, schema `schema/card-dsl.v0.35.json` (C6). One compile path.
- Checker: `tools/engine-checkcard/` (0.3.51 pack), pinned by `tests/test_engine_checkcard.py`; `KNOWN_ENGINE_DISAGREEMENTS`: none.
- Branch protection: ruleset on `main` (PR required, no force-push, no deletion).
- Full text of older heads: archive block "2026-12-17, from 25ce404 — Version and head".

## Current ruling <!-- budget 900 -->
`rulings/COMPILER-2026-12-19-batch6.md` (C6: re-pin to 0.3.51, 24 cards of engine 6a/6b); report `reports/2026-12-19-batch6.md`. Earlier: batch 5 `rulings/COMPILER-2026-12-18-batch5.md`, card-status list `rulings/COMPILER-2026-12-18-card-status-list.md`; credit rules `rulings/COMPILER-2026-12-17-credit-rules.md` stand. `corpus_line.py` also writes `output/v06/card-status.tsv` (+ `.header.md`): per card status, pass, blockers, checker reason, decks. After merge the reviewer copies it and the decks to `relay/`; never write to mtg-reviewer.

Corpus (compiler + engine checker): **all Commander-legal 3346/32502, precon 129/652, own 163/280**.
Decks (basics excluded): **Dain 46/79, Frodo 50/76, Slow Samurai 37/73, Vrondiss 48/77**.
Standing rules, triage, published decks and pre-push: archive block "2026-12-17, from 25ce404 — Current ruling".

## This slice touches <!-- budget 1200 -->
C6 batch 6: re-pin to 0.3.51 (manifest, schemas 0.31-0.35 and diffs, checker pack, examples, `oracle_v06.py` ported to 0.3.47-0.3.51, `roundtrip_v06.py`); `mtg_compiler/batch6.py` (P102 spell, P103 activated, P104 triggered clause lists: discard cost, chosen targets, zone returns, spell groups, effect lists, effect `if`, dice results), hooks in `batch2.py` (`triggerSourceAnyOf`, "two or more Plains", no watcher gate for it), `patterns.py`, `dice.py`; `data/blocker_triage.json`; `tests/test_batch6.py`; `output/`.

## Open items <!-- budget 5000 -->
- **O-1 — Engine findings for relay** (report 2026-12-19-batch6): spell `scry` is in `effects` but not `effectsImplemented` (7 cards: Opt, Preordain, Deliberate, Foresee, Introduction to Prophecy, Tamiyo's Epiphany, Sand Augury; checker "node 'scry' unknown"); the smoke cannot cast a destroy spell with no target in play (Shatter, Smelt, Demystify, Verdigris, Quiet Purity, Battle Display) or activate Skull of Orm, Protomatter Powder, Phyrexian Reclamation; "draw N then discard N" fails the hand-count check (Careful Study, Prying Eyes, Thoughtflare); "return a creature you control" on enter makes the probe creature bounce itself ("did not enter": Keymaster Rogue, Shrieking Drake, Storm Sculptor, Whitemane Lion); Old Gnawbone's `dealsDamage` watcher and Steel Wrecking Ball unchanged. Earlier O-1 text: archive block "2026-12-19, batch 6 trim".
- **O-2 — Parked drafts D01a-D05** (X, kicker, protection, fight, tap): stay isolated under C7 until the manifest declares the exact capability. No manifest declares variable amounts, so D01a/D01b stay parked specifically.
- **O-4 — Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
- **O-5 — Faces and modes.** Adventure and transforming double-faced cards (`dfc`) are compiled; modal DFCs, `prepare` (Lorehold Archivist, batch 5) and other layouts stay refused by layout name.
- **O-18 — Left over:** group pump and keyword spells are read (spell groups, 0.3.49); not read: "gets +N/+M and gains <keyword>" in one clause, negative pumps, modal spells (Go Forth, Professor's Warning), hybrid/Phyrexian costs (Mutagenic Growth, Double Cleave), Kindred, an Artifact Creature token, 205.1a "becomes a [type]". Engine leftovers not worked around: Forge Anew (O-54), Path of Ancestry (O-55), Flawless Maneuver (E7a), Barbarian Class (E8), Component Pouch's table in an activated ability. A token in an activated ability is read but the manifest has no such effect (The Lonely Mountain: compiler-unsupported, Slot). Earlier O-18 text: archive block "2026-12-19, batch 6 trim".
- **O-19 — Not done:** `named` filters (card name not passed to the builder), shuffle `none`. Watcher `stats` are read from 0.26 (`watcherSource.fieldsSince`). Still unread: dies/leaves watchers beyond P074's heads.
- **O-20 — Cost modifiers, not done:** "that target ..." on spells, "from your graveyard", "the first ... each turn" (unread); the "can't reduce ... to less than" floor, conditions, coloured reductions (refused by name); a second "This ability costs" sentence on one host (Plate Armor).
- **O-22 — Computed amounts, not done:** pump `+X/+0` amounts, `statOf` of `triggerObject` (read only in P095's reflexive damage), X in a mana cost, "this way", "its controller gains" ("that much damage" is read in P074 as `eventAmount`). Die results are not in the engine (its O-32): refused by name (`dice_result`).
- **O-26 — Dice:** "roll a six-sided die" with a trigger-object result is read (Strength-Testing Hammer); not read: X dice, "whenever you roll a die", an opponent's roll, Attractions, a roll as a cost, results tables (Component Pouch).
- **O-25 — Optional wording, not done:** "you may" in a spell, over more than one effect, in front of a cost ("you may pay {1}. When you do ..."), or as "you may have <self> deal ..." to anything but itself (54 residue lines); "If you do" after a trigger (the engine's O-31) and "If you don't". An ability word in front of an activated ability is not dropped (Boast carries its restriction in reminder text the normaliser removes; Tymora's Invoker's "Sleight of Hand" is a plain label): a later ruling could allow it from a list of the plain labels.

- **O-27, O-28, O-29 — moved whole to `docs/archive/handoff-archive.md`, block "2026-12-18, batch 5 trim".**
- **O-30 — Batch 4 left over:** "target creature blocks it" after a self-trigger head: unread; "or planeswalkers" reads as "you" until `cardTypes` has Planeswalker. (Torbran, Reaver Cleaver, Dragonborn Champion, Opal-Eye: done in batch 5.)
- **O-31 — Declared approximations (batch 5):** `oracle_v06` keeps the DeclaredSequence exemption in the 0.3.46 list fallback (Celestial Armor, Genji Glove, Silver Shroud Costume pass the real checker); keyword filters on watchers only for `attacks`/`entersBattlefield`; "as long as/unless you control a planeswalker" unread until `cardTypes` has it; "this creature or another X" is a marker resolved against the card's own types (C4). Drop each when the manifest says so.

## Next <!-- budget 1500 -->
Wait for the review (the review thread merges once approved and CI is green). Then, per the roadmap: compiler batch 7 once engine E7a lands; mechanic-bucket ordering from the card-status list (`mtg-management` proposals).
No Play re-pin until the user asks (decks changed: see the report's hashes).
