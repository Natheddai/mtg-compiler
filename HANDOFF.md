# MTG card compiler — State

Replaced each slice, not appended. Finished items move to `reports/` (this repo's report history is its CHANGELOG).

## Version and head
- Engine pin: `0.3.29` (manifest `capabilities-0.3.29.json`); DSL stamp `0.22`, the manifest's `dsl`, and the schema `schema/card-dsl.v0.22.json` (C6). The engine accepts DSL v0.1-v0.22. There is one compile path.
- Engine checker, vendored for R-5: `tools/engine-checkcard/`, the `engine-checkcard-0.3.29` pack byte-exact, pinned by `tests/test_engine_checkcard.py` against its own `SHA256SUMS`. Run as `dotnet MtgEngine.Tests.dll check-card <file.json>` (needs the .NET 8 runtime); `mtg_compiler.engine_checkcard.checker_available()` gates every caller, so a missing runtime is a loud CI failure, never a silent local guess (C4, C1). `KNOWN_ENGINE_DISAGREEMENTS` is empty.
- Vendored contract files are listed with their hashes in `VENDORED-engine-0.3.29.sha256`; the engine's own hash list is `contract-SHA256SUMS-0.3.29`. `examples-v06/expected.json` is the engine's own verdicts (30/30 agree). All-cards oracle file: `data/oracle/oracle-cards-20261127.jsonl.gz` (relayed, vendored unchanged). `output/v06/corpus-cards.jsonl` is gitignored.
- One-face cards compile only for the layouts in `SINGLE_FACE_LAYOUTS` (`tools/deck_report.py`); Adventure has its own path. Earlier pins and what each added: `reports/`.

## Current ruling
`rulings/2026-12-03-1b350c1.md`: re-pin to 0.3.29; "you may" / "If you do"; a chosen target in a triggered attach; ability words before a trigger; four doc fixes. Done, awaiting review. Report: `reports/2026-12-03-9692efe.md`.
Corpus (distinct cards fully supported, compiler + engine checker): **all Commander-legal 1555/32643, precon 58/652, own 52/280**.
Decks (basics excluded): **Dain 15/79, Frodo 14/76, Slow Samurai 13/73, Vrondiss 16/77** (from `output/v06/deck-report.md`).
Standing rules: new patterns read general wording; a pattern that fits only one card's exact sentence is said so in the report, with the general form proposed. A search is refused (`search_multiple_battlefield`) only when the pinned manifest declares `v06.searchLimits.maxBattlefieldCards`. A watcher (P052) is gated on `v06.watcherSource` and `triggerShapes`; a cost modifier (P053) on `costModifiers`, the `costAffected` positions and, for counts and activated abilities, `v06.costModifier`; "you may" on `v06.optionalEffects` and the node's `optional` slot; a triggered attach on `v06.triggerTarget`; what they cannot say is refused by name, any unread word leaves residue. The self cost modifier travels as the marker `_selfCostModifier` in the abilities list until `pipeline.build_card_dsl` moves it to the card field. A "This ability costs" sentence is attached to its host ability by `_bind_ability_costs`, and an "If you do" sentence by `_bind_if_you_do` (`DESIGN_NOTE.md`).
Pre-push: `bash tools/prepush.sh && git push origin HEAD:main` (needs the .NET 8 runtime, see CLAUDE.md Commands; about 7 minutes with the corpus line).

## This slice touches
`rulings/2026-12-03-1b350c1.md` (new); the vendored 0.3.29 pack and checker; new `mtg_compiler/{optional,trigger_targets}.py`; `mtg_compiler/{patterns,events,oracle_v06,roundtrip_v06,watchers,version}.py`; `tools/docs_lint.py`; `tests/` (new `test_optional.py`, `test_docs_lint_tests_exist.py`); `data/blocker_triage.json`; `docs/{INVARIANTS,PERCHANCE_JOB}.md`, `DESIGN_NOTE.md`; `output/v06/`; `HANDOFF.md`, the report.

## Open items
- **O-1 — Next engine slice.** Re-opens the next time the engine ships a new contract (then the reviewer rules a re-pin).
- **O-2 — Parked drafts D01a-D05** (X, kicker, protection, fight, tap): stay isolated under C7 until the manifest declares the exact capability. No manifest declares variable amounts, so D01a/D01b stay parked specifically.
- **O-4 — Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
- **O-5 — Faces and modes.** Only Adventure is compiled among multi-face layouts.
- **O-15 — Checker smoke pool:** remaining checker failures among compiler-supported cards (2, engine items): Force of Savagery and Kongming ("did not enter"). Araba Mothrider and Mothrider Samurai pass since 0.3.28.
- **O-18 — Left over:** Wild-Field Scarecrow (two-type artifact creature, Unimplemented); about 19 one-turn team-pump instants ("Creatures you control get +N/+M until end of turn") are compiler-unsupported because the manifest lists no spell `pump` (relay to the engine). Nine cost-modifier cards and eight "you may search" artifact creatures (Campus Guide, Myr Kinsmith, Pilgrim's Eye, Plasmancer, Self-Assembler, Shrine Steward, Skittering Surveyor, Spider-Bot) now compile and wait only on two-type support.
- **O-19 — Not done:** `named` filters (card name not passed to the builder), shuffle `none`. Still unread in the "enters" watcher: effects beyond the six read, watcher `stats` (not a `watcherSource` field: relay), dies/leaves/attacks watchers.
- **O-20 — Cost modifiers, not done:** "that target ..." on spells, "from your graveyard", "the first ... each turn" (unread); the "can't reduce ... to less than" floor, conditions, coloured reductions (refused by name); a second "This ability costs" sentence on one host (Plate Armor).
- **O-22 — Computed amounts, not done:** pump `+X/+0` amounts, `statOf` of `triggerObject`, X in a mana cost, die results, "this way", "that much damage", "its controller gains".
- **O-23 — Slow Samurai is not triaged:** `data/blocker_triage.json` has a `decks` scope (Dain, Frodo, Vrondiss); the 94 new blocker phrases of Slow Samurai are not classified (a later ruling). Its oracle file is built offline from the bulk file by `tools/oracle_from_bulk.py`; `fetch_oracle.py` would rebuild `corpus-oracle.json` for all four decks (network, by the user).
- **O-24 — Vrondiss and Frodo, what still blocks them (engine work):** Vrondiss: "Whenever you roll one or more dice, you may have ~ deal 1 damage to itself." Frodo: "During your turn, prevent all damage that would be dealt to ~." Every other line of both cards compiles.
- **O-25 — Optional wording, not done:** "you may" in a spell, over more than one effect, in front of a cost ("you may pay {1}. When you do ..."), or as "you may have ~ deal ..."; "If you do" after a trigger (the engine's O-31) and "If you don't". An ability word in front of an activated ability is not dropped (Boast carries its restriction in reminder text the normaliser removes; Tymora's Invoker's "Sleight of Hand" is a plain label): a later ruling could allow it from a list of the plain labels.

## Next
Wait for the reviewer's ruling on this slice. Candidates the report names: the dice trigger, prevention, a plain-label list for ability words in front of activated abilities, "you may" before a cost, a second spell-level `createToken` target.
