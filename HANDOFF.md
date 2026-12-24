<!-- budget total=10000 preamble=300 -->
# MTG card compiler — State

Replaced each slice, not appended. Finished items move to `reports/` (this repo's report history is its CHANGELOG).

## Version and head <!-- budget 600 -->
- Engine pin `0.3.67` (`capabilities-0.3.67.json`); DSL stamp `0.44`, schema `schema/card-dsl.v0.44.json` (C6; C12 freezes it). One compile path.
- Checker: `tools/engine-checkcard/` (0.3.67 pack), pinned by `tests/test_engine_checkcard.py`; `KNOWN_ENGINE_DISAGREEMENTS`: none.
- Branch protection: ruleset on `main` (PR required, no force-push, no deletion).
- Full text of older heads: archive block "2026-12-17, from 25ce404 — Version and head".

## Current ruling <!-- budget 900 -->
C12: `rulings/compiler/COMPILER-2026-12-24-c12-v044.md` + `CHECKLIST.md` in `mtg-reviewer`; report `reports/2026-12-24-c12.md`. Long-tail order: `rulings/COMPILER-2026-12-19-long-tail-ordering.md`; card-status list `rulings/COMPILER-2026-12-18-card-status-list.md`; credit rules `rulings/COMPILER-2026-12-17-credit-rules.md` stand. `corpus_line.py` also writes `output/v06/card-status.tsv` (+ `.header.md`). After merge the reviewer copies it and the decks to `relay/`; never write to mtg-reviewer.

Corpus (compiler + engine checker): **all Commander-legal 4443/32502, precon 165/652, own 250/280**.
Decks (basics excluded): **Dain 70/79, Frodo 73/76, Slow Samurai 64/73, Vrondiss 67/77**.
Standing rules, triage, published decks and pre-push: archive block "2026-12-17, from 25ce404 — Current ruling".

## This slice touches <!-- budget 1200 -->
C12, branch `claude/project-thread-ux87n2`, PR open for review. New: `mtg_compiler/other_casts.py` (P176-P179), castFree/castWays in `oracle_v06.py` and `tools/render_check.py`. CI limits are now 35 min (`corpus-line`) and 40 min (`test`); both jobs still grow with every slice. A new shorthand word can change what an older reader picks for the same selector (`batch2.py`): compare `card-status.tsv` after the re-pin alone. The memory-limit trial did not run here.

## Open items <!-- budget 5000 -->
- **O-1 — Engine findings for relay** (report 2026-12-23-c8b): Sachi (grantAbility does not apply to its affected helper) and Steel Wrecking Ball fail; Seshiro the Anointed and Old Gnawbone pass at 0.3.65; no card is checker-unsupported (`corpus-line.md`).
- **O-2 — Parked drafts D01a-D05** (X, kicker, protection, fight, tap): stay isolated under C7 until the manifest declares the exact capability. No manifest declares variable amounts, so D01a/D01b stay parked specifically.
- **O-4 — Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
- **O-5 — Faces and modes.** Adventure and transforming double-faced cards (`dfc`) are compiled; modal DFCs, `prepare` (Lorehold Archivist, batch 5) and other layouts stay refused by layout name.
- **O-18 — Left over:** group pump and keyword spells are read (spell groups, 0.3.49); read: the C11 "Choose one" shapes only; not read: other modal spells (Go Forth, Professor's Warning), hybrid/Phyrexian costs (Mutagenic Growth, Double Cleave), Kindred, an Artifact Creature token, 205.1a "becomes a [type]". Engine leftovers not worked around: Forge Anew (O-54), Flawless Maneuver (E7a), Barbarian Class (E8). A token in an activated ability is read but the manifest has no such effect (The Lonely Mountain: compiler-unsupported, Slot). Earlier O-18 text: archive block "2026-12-19, batch 6 trim".
- **O-19 — Not done:** `named` filters (card name not passed to the builder), shuffle `none`. Watcher `stats` are read from 0.26 (`watcherSource.fieldsSince`). Still unread: dies/leaves watchers beyond P074's heads.
- **O-20 — Cost modifiers, not done:** "that target ..." on spells, "from your graveyard", "the first ... each turn" (unread); the "can't reduce ... to less than" floor, conditions, coloured reductions (refused by name); a second "This ability costs" sentence on one host (Plate Armor).
- **O-22 — Computed amounts, not done:** pump `+X/+0` amounts, `statOf` of `triggerObject` (read only in P095's reflexive damage), X in a mana cost outside C11's listed shapes, "this way", "its controller gains" ("that much damage" is read in P074 as `eventAmount`). Die results are read only in the listed 0.42 shapes (C10); any other stays refused (`dice_result`).
- **O-26 — Dice:** "roll a six-sided die" with a trigger-object result is read (Strength-Testing Hammer); not read: X dice, "whenever you roll a die", an opponent's roll, Attractions, a roll as a cost, results tables other than the listed counter rows.
- **O-25 — Optional wording, not done:** "you may" in a spell, over more than one effect, in front of a cost ("you may pay {1}. When you do ..."), or as "you may have <self> deal ..." to anything but itself (54 residue lines); "If you do" after a trigger (the engine's O-31) and "If you don't". An ability word in front of an activated ability is not dropped (Boast carries its restriction in reminder text the normaliser removes; Tymora's Invoker's "Sleight of Hand" is a plain label): a later ruling could allow it from a list of the plain labels.

- **O-27, O-28, O-29 — moved whole to `docs/archive/handoff-archive.md`, block "2026-12-18, batch 5 trim".**
- **O-30 — Batch 4 left over:** "target creature blocks it" after a self-trigger head: unread; "or planeswalkers" reads as "you" until `cardTypes` has Planeswalker. (Torbran, Reaver Cleaver, Dragonborn Champion, Opal-Eye: done in batch 5.)
- **O-31 — Declared approximations (batch 5):** `oracle_v06` keeps the DeclaredSequence exemption in the 0.3.46 list fallback (Celestial Armor, Genji Glove, Silver Shroud Costume pass the real checker); keyword filters on watchers only for `attacks`/`entersBattlefield`; "as long as/unless you control a planeswalker" unread until `cardTypes` has it; "this creature or another X" (not for keyword, stat or `anySubtypes` filters, nor on a `dies` trigger with a power, toughness, keyword or legendary filter: engine ask, ruling E10) is a marker resolved against the card's own types (C4); a card that is the noun, with a filter it passes itself (Loran, "legendary"), keeps the one-selector shape, as the checker cannot drive its targeted trigger, and so misses a nonlegendary copy of itself. Drop each when the manifest says so.
- **O-32 — Engine asks of batch 7** (report 2026-12-19-batch7, ordered by precon then all cards): cycling, evoke, morph, flashback, prowess, crew, regenerate, surveil, exalted, `untap`/`counter` in spell effect lists, `pump`/`grantKeyword` with a chosen target in a trigger, target word land, modes and Auras beyond C11's shapes, multi-face layouts (split 123, modal_dfc 98, prepare 67, flip 19). The reviewer relays.
- **O-33:** Shattered Angel passes at 0.3.65. Spells with a target per sentence (Agony Warp) stay refused.
- **O-34 — Engine ask (C11):** `destroy` and exile on the word `targetArtifactOrEnchantment` are built only for "destroy up to X" (28 cards, compiler-unsupported; Disenchant, Naturalize).
- **O-35 — Checker asks (C12):** the checker fails six non-deck cards with flashback: it casts the spell again with no legal target (Ancient Grudge, Bash to Bits, Ray of Revelation), with too little mana (Fervent Denial), taps a summoning-sick creature for an ability (Omnispell Adept), or offers Orc Sureshot's trigger no opposing creature (603.3d).

## Next <!-- budget 1500 -->
1. Reviewer: C12 PR.
