# MTG card compiler — State

Replaced each slice, not appended. Finished items move to `reports/` (this repo's report history is its CHANGELOG).

## Version and head
- Engine pin: `0.3.25` (manifest `capabilities-0.3.25.json`), schema v0.18 (0.3.25: computed amounts `v06.amount`: count, greatest, total, statOf at damage / gainLife / loseLife `amount` and draw / addCounters / createToken `count`, owners spell / triggered / activated). Before that, 0.3.24 (engine commit `9571415`, code `5f7cf77`), schema v0.17 (0.3.23 makes selector `token` legal at `effectCount`; 0.3.24: 63 or more replacement abilities load unsupported; card field `colors` from the colour indicator; cost modifiers part 2: counted amounts `per` / `totalManaValue`, an activated ability's own `costModifier`, `appliesTo: activated` with `keywordAbility` / `targeting`). 0.3.21 added cost modifiers part 1 (ability kind and card field `costModifier`, selector fields `colors` / `anyColors` at `costAffected`, `{X}` in a mana cost Unimplemented by name). 0.3.15 adds intrinsic land mana (`v06.intrinsicLandMana`): a basic-typed land gets its mana from the type, and the compiler emits no ability for the reminder text. A land with no basic type that would lose a reminder-text `{T}:` ability stays unsupported. 0.3.14 added Adventure (`layout: "adventure"` plus an `adventure` object, DSL 0.13+) and the three shapes of P046–P048 (0.14). Not vendored, because nothing reads them: schema v0.13 and the v012–v013 / v013–v014 schema diffs (also still no v0.11 schema).
- Engine accepts DSL v0.1–v0.18. There is one compile path, stamped at the manifest's `dsl`.
- Compiled and intake files are stamped **0.18** and judged schema-first against `schema/card-dsl.v0.18.json` (the stamp follows the schema — see C6 in `docs/INVARIANTS.md`). One-face cards compile only for the layouts in `SINGLE_FACE_LAYOUTS` (`tools/deck_report.py`); Adventure has its own path.
- A permanent card with a top-level `spell` is unparseable. Hand overrides and external intake translations are not compiled, so the guard does not run on them.
- All-cards oracle file: `data/oracle/oracle-cards-20261127.jsonl.gz` (relayed, vendored unchanged). `output/v06/corpus-cards.jsonl` is gitignored.
- `examples-v06/expected.json` is the engine's own verdicts (30/30 agree); no pack since has shipped a new one.
- **Engine checker, vendored for R-5:** `tools/engine-checkcard/` is the 0.3.25 checker (checker `8c02061`; before it, `engine-checkcard-0.3.24`, engine `9571415`; its smoke stage stocks the engine's total cost, `Costs.SpellTotal`), vendored byte-exact from `Natheddai/mtg-reviewer` `relay/engine-checkcard-0.3.24/` and pinned by `tests/test_engine_checkcard.py` against its own `SHA256SUMS`. Run as `dotnet MtgEngine.Tests.dll check-card <file.json>` (needs the .NET 8 runtime, installed in CI by `actions/setup-dotnet`; `mtg_compiler.engine_checkcard.checker_available()` gates every caller so a missing runtime is a loud CI failure, never a silent local guess — C4, C1). It runs a real smoke scenario per card, not a static check. `KNOWN_ENGINE_DISAGREEMENTS` is empty.

## Current ruling
`rulings/2026-11-29-4e19593.md` — re-pin to 0.3.25, computed amounts (P054–P056), ability words of any capitalisation. Done, awaiting review.
Corpus (distinct cards fully supported, compiler + engine checker): **all Commander-legal 1464/32643, precon 56/652, own 44/220**.
Decks: **Dain 15/79, Frodo 14/76, Vrondiss 16/77** (re-read from `output/v06/deck-report.md`). Report: see `reports/` (newest file).
Standing rules: new patterns read general wording; a pattern that fits only one card's exact sentence is said so in the report, with the general form proposed. A search is refused (`search_multiple_battlefield`) only when the pinned manifest declares `v06.searchLimits.maxBattlefieldCards`. Pattern builders may still write a pre-0.6 static `target` word, `pump` or trigger `scope` word; `_v06ify_shapes` (`tools/deck_report.py`) spells them the v0.6 way from the manifest tables. A watcher (P052) is gated on `v06.watcherSource` and `triggerShapes`; a cost modifier (P053) on `costModifiers`, the `costAffected` positions and, for counts and activated abilities, `v06.costModifier`; what they cannot say is refused by name, any unread word leaves residue. The self cost modifier travels as the marker `_selfCostModifier` in the abilities list until `pipeline.build_card_dsl` moves it to the card field. A "This ability costs" sentence is attached to its host ability by `_bind_ability_costs` (`DESIGN_NOTE.md`).
Pre-push: `bash tools/prepush.sh && git push origin HEAD:main` (needs the .NET 8 runtime, see CLAUDE.md Commands; about 7 minutes with the corpus line).

## This slice touches
`rulings/2026-11-29-4e19593.md` (new); vendored 0.3.25 pack and checker; new `mtg_compiler/amounts.py`; `mtg_compiler/{patterns,normalize,cost_modifiers,oracle_v06,roundtrip_v06,intake_v06,version}.py`; `data/blocker_triage.json`; `DESIGN_NOTE.md`, `docs/PERCHANCE_JOB.md`; `tests/`; `output/v06/`; `HANDOFF.md`, the report.

## Open items
- **O-1 — Next engine slice.** Re-opens the next time the engine ships a new contract (then the reviewer rules a re-pin).
- **O-2 — Parked drafts D01a–D05** (X, kicker, protection, fight, tap): stay isolated under C7 until the manifest declares the exact capability. No manifest declares variable amounts, so D01a/D01b stay parked specifically.
- **O-3 — Engine verdicts file.** `schema/oracle/verdicts-random-2000.jsonl` (now the 0.3.14 pack copy) is the engine's own sample; it still does not match our generated 2000 files by index, so no cross-check is possible from this pack alone.
- **O-4 — Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
- **O-5 — Faces and modes.** Only Adventure is compiled among multi-face layouts.
- **O-15 — Checker smoke pool:** remaining checker failures among compiler-supported cards (2, engine items): Force of Savagery and Kongming ("did not enter").
- **O-18 — Left over:** Wild-Field Scarecrow (two-type artifact creature, Unimplemented); about 19 one-turn team-pump instants ("Creatures you control get +N/+M until end of turn") are compiler-unsupported because the manifest lists no spell `pump` (relay to the engine). Nine cost-modifier cards now compile and wait only on two-type support (report Finding 3).
- **O-19 — Not done:** `named` filters (card name not passed to the builder), shuffle `none`. Still unread in the "enters" watcher: "you may", effects beyond the six read, watcher `stats` (not a `watcherSource` field: relay), dies/leaves/attacks watchers.
- **O-20 — Cost modifiers, not done:** "that target ..." on spells, "from your graveyard", "the first ... each turn" (unread); the "can't reduce ... to less than" floor, conditions, coloured reductions (refused by name); a second "This ability costs" sentence on one host (Plate Armor). (Ability words of any capitalisation are now stripped when the rest of the line is read in full.)

- **O-21 — Computed amounts, engine item:** the checker's smoke stage fails the 27 spell cards that now compile with a computed amount (the spell stage does not handle them; a test pins it). Relay to the engine. Those 27 are compiler-supported but not fully supported, so they are not in the corpus count.
- **O-22 — Computed amounts, not done:** pump `+X/+0` amounts, `statOf` of `triggerObject`, X in a mana cost, die results, "this way", "that much damage", "its controller gains". Slow Samurai Archidekt export: none given, so not added.

## Next
Wait for the reviewer's ruling on this slice.
