<!-- budget total=10000 preamble=300 -->
# MTG card compiler — State

Replaced each slice, not appended. Finished items move to `reports/` (this repo's report history is its CHANGELOG).

## Version and head <!-- budget 600 -->
- Engine pin `0.3.46` (`capabilities-0.3.46.json`); DSL stamp `0.30`, schema `schema/card-dsl.v0.30.json` (C6). One compile path.
- Checker: `tools/engine-checkcard/` (0.3.46 pack), pinned by `tests/test_engine_checkcard.py`; `KNOWN_ENGINE_DISAGREEMENTS`: none.
- Branch protection: ruleset on `main` (PR required, no force-push, no deletion).
- Full text: archive block "2026-12-17, from 25ce404 — Version and head".

## Current ruling <!-- budget 900 -->
`rulings/COMPILER-2026-12-18-card-status-list.md` (C6; batch 5 `rulings/COMPILER-2026-12-18-batch5.md`; credit rules `rulings/COMPILER-2026-12-17-credit-rules.md` stand); report `reports/2026-12-18-card-status.md`. `corpus_line.py` also writes `output/v06/card-status.tsv` (+ `.header.md`): per card status, pass, blockers, checker reason, decks. After merge the reviewer copies both to `relay/compiler-card-status-<sha>/`; this repo never writes to mtg-reviewer.

Corpus (compiler + engine checker): **all Commander-legal 2998/32502, precon 110/652, own 139/280**.
Decks (basics excluded): **Dain 45/79, Frodo 42/76, Slow Samurai 34/73, Vrondiss 36/77**.
Standing rules, triage, published decks and pre-push: archive block "2026-12-17, from 25ce404 — Current ruling".

## This slice touches <!-- budget 1200 -->
C6: `tools/corpus_line.py` (`status_rows`, `render_tsv`, `deck_membership`), CI `corpus-line` byte check, `tests/test_corpus_line.py`, `output/v06/card-status.*`. No pattern or pin change. (Older line below is batch 5.)
Re-pin to 0.3.46 (manifest, schemas 0.29/0.30, checker pack, examples, `oracle_v06.py` ported to 0.3.43-0.3.46, `roundtrip_v06.py`); `mtg_compiler/batch5.py` (P098 static for-each, P099 Exile + life, trigger pieces, self-or-another marker, Planeswalker-condition and keyword-filter refusals), hooks in `batch2.py`, `batch4.py` (Torbran via `replacementSource`), `patterns.py`, `grants.py`, `tools/deck_report.py`; `data/blocker_triage.json` (13 phrases and `checker-probe` out); `tests/test_batch5.py`; `output/`.

## Open items <!-- budget 5000 -->
- **O-1 — Engine findings for relay** (report 2026-12-18-batch5): the 0.3.46 checker fails a `dealsDamage` watcher on "a creature you control" (Old Gnawbone: never placed, probe grizzly); a Destroy-first effect list (Destroy + gain life/draw) fails its smoke ("no Destroy resolution in log") though `effectLists` lists it, so P099 reads Exile only; Planeswalker is in selector `types` but not `cardTypes`, so conditions that need one fail; a keyword filter works on `attacks`/`entersBattlefield` only (manifest silent); the C# oracle's list fallback lacks the DeclaredSequence exemption (O-31). `addDamage` has no smoke probe.
- **O-2 — Parked drafts D01a-D05** (X, kicker, protection, fight, tap): stay isolated under C7 until the manifest declares the exact capability. No manifest declares variable amounts, so D01a/D01b stay parked specifically.
- **O-4 — Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
- **O-5 — Faces and modes.** Adventure and transforming double-faced cards (`dfc`) are compiled; modal DFCs, `prepare` (Lorehold Archivist, batch 5) and other layouts stay refused by layout name.
- **O-18 — Left over:** about 19 one-turn team-pump instants ("Creatures you control get +N/+M until end of turn") are compiler-unsupported: since 0.3.35 the manifest has a spell `pump`, but only on target creature (`spellTriples`; the group form is `Constraint`, relay to the engine). Left: "gets +N/+M and gains <keyword>", negative pumps, modal spells with the new rows (Go Forth, Professor's Warning: `Unimplemented`), and hybrid/Phyrexian costs (Mutagenic Growth, Double Cleave: `Parameter`). (The two-type cards that waited here are supported since the 0.3.33 re-pin.) Still not loadable: Kindred (not in `cardTypes`), an Artifact Creature token (`createToken` `types` takes one entry), and 205.1a "becomes a [type]" (no node; leave Unimplemented).
- **O-19 — Not done:** `named` filters (card name not passed to the builder), shuffle `none`. Watcher `stats` are read from 0.26 (`watcherSource.fieldsSince`). Still unread: dies/leaves watchers beyond P074's heads.
- **O-20 — Cost modifiers, not done:** "that target ..." on spells, "from your graveyard", "the first ... each turn" (unread); the "can't reduce ... to less than" floor, conditions, coloured reductions (refused by name); a second "This ability costs" sentence on one host (Plate Armor).
- **O-22 — Computed amounts, not done:** pump `+X/+0` amounts, `statOf` of `triggerObject` (read only in P095's reflexive damage), X in a mana cost, "this way", "its controller gains" ("that much damage" is read in P074 as `eventAmount`). Die results are not in the engine (its O-32): refused by name (`dice_result`).
- **O-26 — Dice, not done:** "roll a six-sided die", X dice, "whenever you roll a die" (each die, not each instruction), an opponent's roll, Attractions, a spell's roll, a roll as a cost, an upkeep head that rolls; everything that depends on a result (engine O-32).
- **O-25 — Optional wording, not done:** "you may" in a spell, over more than one effect, in front of a cost ("you may pay {1}. When you do ..."), or as "you may have <self> deal ..." to anything but itself (54 residue lines); "If you do" after a trigger (the engine's O-31) and "If you don't". An ability word in front of an activated ability is not dropped (Boast carries its restriction in reminder text the normaliser removes; Tymora's Invoker's "Sleight of Hand" is a plain label): a later ruling could allow it from a list of the plain labels.

- **O-27, O-28, O-29 — moved whole to `docs/archive/handoff-archive.md`, block "2026-12-18, batch 5 trim".**
- **O-30 — Batch 4 left over:** "target creature blocks it" after a self-trigger head: unread; "or planeswalkers" reads as "you" until `cardTypes` has Planeswalker. (Torbran, Reaver Cleaver, Dragonborn Champion, Opal-Eye: done in batch 5.)
- **O-31 — Declared approximations (batch 5):** `oracle_v06` keeps the DeclaredSequence exemption in the 0.3.46 list fallback (Celestial Armor, Genji Glove, Silver Shroud Costume pass the real checker); keyword filters on watchers only for `attacks`/`entersBattlefield`; "as long as/unless you control a planeswalker" unread until `cardTypes` has it; "this creature or another X" is a marker resolved against the card's own types (C4). Drop each when the manifest says so.

## Next <!-- budget 1500 -->
Wait for the review (the review thread merges once approved and CI is green). Next three slices (one-line goals; none passes the next milestone):
1. Engine batch 6a (E6a) and 6b (E6b), per their rulings.
2. Compiler batch 6 after its engine half merges.
No Play re-pin until the user asks (decks changed: see the report's hashes).
