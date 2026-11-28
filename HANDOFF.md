# MTG card compiler — State

Replaced each slice, not appended. Finished items move to `reports/` (this repo's report history is its CHANGELOG).

## Version and head
- Engine pin: `0.3.19` (manifest `capabilities-0.3.19.json`, engine commit `2d60a72`), schema v0.15 (unchanged since 0.3.16; the 0.3.19 and 0.3.18 manifests differ from 0.3.16 only in their `engine` string). 0.3.15 adds intrinsic land mana (`v06.intrinsicLandMana`): a basic-typed land gets its mana from the type, and the compiler emits no ability for the reminder text. A land with no basic type that would lose a reminder-text `{T}:` ability stays unsupported. 0.3.14 added Adventure (`layout: "adventure"` plus an `adventure` object, DSL 0.13+) and the three shapes of P046–P048 (0.14). Not vendored, because nothing reads them: schema v0.13 and the v012–v013 / v013–v014 schema diffs (also still no v0.11 schema).
- Engine accepts DSL v0.1–v0.15. There is one compile path, stamped at the manifest's `dsl` (the v0.5 live path is retired; inventory in the current report).
- Compiled and intake files are stamped **0.15** and judged schema-first against `schema/card-dsl.v0.15.json` (the stamp follows the schema — see C6 in `docs/INVARIANTS.md`). One-face cards compile only for the layouts in `SINGLE_FACE_LAYOUTS` (`tools/deck_report.py`); Adventure has its own path.
- A permanent card with a top-level `spell` is unparseable. Hand overrides and external intake translations are not compiled, so the guard does not run on them.
- All-cards oracle file: `data/oracle/oracle-cards-20261127.jsonl.gz` (relayed, vendored unchanged). `output/v06/corpus-cards.jsonl` is gitignored.
- `examples-v06/expected.json` is the engine's own verdicts (30/30 agree); no pack since has shipped a new one.
- **Engine checker, vendored for R-5:** `tools/engine-checkcard/` is `engine-checkcard-0.3.19` (engine `2d60a72`; its smoke stage pays the card's own cost, and an artifact ability's other colours), vendored byte-exact from `Natheddai/mtg-reviewer` `relay/engine-checkcard-0.3.19/` and pinned by `tests/test_engine_checkcard.py` against its own `SHA256SUMS`. Run as `dotnet MtgEngine.Tests.dll check-card <file.json>` (needs the .NET 8 runtime, installed in CI by `actions/setup-dotnet`; `mtg_compiler.engine_checkcard.checker_available()` gates every caller so a missing runtime is a loud CI failure, never a silent local guess — C4, C1). It runs a real smoke scenario per card, not a static check. `KNOWN_ENGINE_DISAGREEMENTS` is empty.

## Current ruling
`rulings/2026-11-28-726f174.md` — 726f174 approved; this slice: re-pin to 0.3.19, O-19 "enters" watchers (P052, `mtg_compiler/watchers.py`). Done, awaiting review.
Corpus (distinct cards fully supported, compiler + engine checker): **all Commander-legal 1404/32643, precon 50/652, own 37/220**.
Decks: **Dain 13/79, Frodo 12/76, Vrondiss 13/77**. Report: `reports/2026-11-28-d0d590d.md`.
Standing rules: new patterns read general wording; a pattern that fits only one card's exact sentence is said so in the report, with the general form proposed. A search is refused (`search_multiple_battlefield`) only when the pinned manifest declares `v06.searchLimits.maxBattlefieldCards`. Pattern builders may still write a pre-0.6 static `target` word, `pump` or trigger `scope` word; `_v06ify_shapes` (`tools/deck_report.py`) spells them the v0.6 way from the manifest tables. A watcher (P052) is gated on `v06.watcherSource` and `triggerShapes`; what they cannot say is refused by name (`trigger_watcher_field` / `_event` / `_effect`), any unread word leaves residue.
Pre-push: `bash tools/prepush.sh && git push origin HEAD:main` (needs the .NET 8 runtime, see CLAUDE.md Commands; about 7 minutes with the corpus line).

## This slice touches
`rulings/2026-11-28-726f174.md` (new); vendored 0.3.19 pack and checker; `mtg_compiler/{watchers,patterns,version}.py`; `data/blocker_triage.json`; `tests/`; `output/v06/`; `HANDOFF.md`, the report.

## Open items
- **O-1 — Next engine slice.** Re-opens the next time the engine ships a new contract (then the reviewer rules a re-pin).
- **O-2 — Parked drafts D01a–D05** (X, kicker, protection, fight, tap): stay isolated under C7 until the manifest declares the exact capability. No manifest declares variable amounts, so D01a/D01b stay parked specifically.
- **O-3 — Engine verdicts file.** `schema/oracle/verdicts-random-2000.jsonl` (now the 0.3.14 pack copy) is the engine's own sample; it still does not match our generated 2000 files by index (1574 differ), so no cross-check is possible from this pack alone.
- **O-4 — Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
- **O-5 — Faces and modes.** Only Adventure is compiled among multi-face layouts.
- **O-15 — Checker smoke pool:** remaining checker failures among compiler-supported cards (2, engine items): Force of Savagery and Kongming ("did not enter"). Leonin Sun Standard passes since checker 0.3.19.
- **O-18 — closed** by this slice. Left over, not fixed: Wild-Field Scarecrow (two-type artifact creature, Unimplemented); about 19 one-turn team-pump instants ("Creatures you control get +N/+M until end of turn") are compiler-unsupported because the manifest lists no spell `pump` (relay to the engine).
- **O-19 — Not done:** `named` filters (card name not passed to the builder), shuffle `none`. The "enters" watcher part is done (P052); still unread there: "you may", effects beyond the six read, watcher `stats` (not a `watcherSource` field: relay), dies/leaves/attacks watchers.

## Next
Wait for the reviewer's ruling on this slice.
