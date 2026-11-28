# MTG card compiler — State

Replaced each slice, not appended. Finished items move to `reports/` (this repo's report history is its CHANGELOG).

## Version and head
- Engine pin: `0.3.15` (manifest `capabilities-0.3.15.json`, engine commit `ef50cc4`), schema v0.14. 0.3.15 adds intrinsic land mana (`v06.intrinsicLandMana`): a basic-typed land gets its mana from the type, and the compiler emits no ability for the reminder text. A land with no basic type that would lose a reminder-text `{T}:` ability stays unsupported. 0.3.14 added Adventure (`layout: "adventure"` plus an `adventure` object, DSL 0.13+) and the three shapes of P046–P048 (0.14). Not vendored, because nothing reads them: schema v0.13 and the v012–v013 / v013–v014 schema diffs (also still no v0.11 schema).
- Engine accepts DSL v0.1–v0.14. There is one compile path, stamped at the manifest's `dsl` (the v0.5 live path is retired; inventory in the current report).
- Compiled and intake files are stamped **0.14** and judged schema-first against `schema/card-dsl.v0.14.json` (the stamp follows the schema — see C6 in `docs/INVARIANTS.md`). One-face cards compile only for the layouts in `SINGLE_FACE_LAYOUTS` (`tools/deck_report.py`); Adventure has its own path.
- A permanent card with a top-level `spell` is unparseable. Hand overrides and external intake translations are not compiled, so the guard does not run on them.
- All-cards oracle file: `data/oracle/oracle-cards-20261127.jsonl.gz` (relayed, vendored unchanged). `output/v06/corpus-cards.jsonl` is gitignored.
- `examples-v06/expected.json` is the engine's own verdicts (30/30 agree); no pack since has shipped a new one.
- **Engine checker, vendored for R-5:** `tools/engine-checkcard/` is `engine-checkcard-0.3.15` (engine `ef50cc4`), vendored byte-exact from `Natheddai/mtg-reviewer` `relay/engine-checkcard-0.3.15/` and pinned by `tests/test_engine_checkcard.py` against its own `SHA256SUMS`. Run as `dotnet MtgEngine.Tests.dll check-card <file.json>` (needs the .NET 8 runtime, installed in CI by `actions/setup-dotnet`; `mtg_compiler.engine_checkcard.checker_available()` gates every caller so a missing runtime is a loud CI failure, never a silent local guess — C4, C1). It runs a real smoke scenario per card, not a static check. `KNOWN_ENGINE_DISAGREEMENTS` is empty.

## Current ruling
`rulings/2026-11-27-4537aa8.md` — 4537aa8 **approved**. This slice: the all-cards corpus line, and the v0.5 live path retired. Done, awaiting review.
Corpus (distinct cards fully supported, compiler + engine checker): **all Commander-legal 934/31597, precon 39/652, own 30/220**.
Decks: **Dain 11/79, Frodo 10/76, Vrondiss 10/77** (unchanged). Report: `reports/2026-11-27-69f2bcf.md`.
Standing rule from this ruling: new patterns read general wording; a pattern that fits only one card's exact sentence is said so in the report, with the general form proposed.
Pre-push: `bash tools/prepush.sh && git push origin HEAD:main` (needs the .NET 8 runtime; about 7 minutes with the corpus line).

## This slice touches
`rulings/2026-11-27-4537aa8.md` (new); `tools/corpus_line.py` (new) and `data/oracle/oracle-cards-20261127.*`; `output/v06/corpus-line.*`; removal of the v0.5 live path (full list in the report); `mtg_compiler/`, `tools/{deck_report,blocker_triage}.py`, `tools/prepush.sh`, `tests/`, `.github/workflows/ci.yml`, `.gitignore`, `README.md`, `DESIGN_NOTE.md`, `CLAUDE.md`, `docs/{INVARIANTS,V06_INTAKE}.md`, `overrides/README.md`, `HANDOFF.md`, the report.

## Open items
- **O-1 — Next engine slice.** Re-opens the next time the engine ships a new contract (then the reviewer rules a re-pin).
- **O-2 — Parked drafts D01a–D05** (X, kicker, protection, fight, tap): stay isolated under C7 until the manifest declares the exact capability. No manifest declares variable amounts, so D01a/D01b stay parked specifically.
- **O-3 — Engine verdicts file.** `schema/oracle/verdicts-random-2000.jsonl` (now the 0.3.14 pack copy) is the engine's own sample; it still does not match our generated 2000 files by index (1574 differ), so no cross-check is possible from this pack alone.
- **O-4 — Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
- **O-5 — Faces and modes.** Only Adventure is compiled among multi-face layouts.
- **O-14 — Hybrid and Phyrexian mana:** 26 corpus cards the compiler calls supported fail to load in the engine (`unknown mana symbol`). The compiler should reject them itself.
- **O-15 — Checker smoke pool (relay to engine):** 263 corpus cards fail only because the smoke scenario cannot pay their cost.
- **O-16 — Paper filter (reviewer):** the ruled `games` filter drops 1,046 Commander-legal entries from the universe.
- **O-17 — Protections not carried over** from the retired path (report, list of 7): reviewer to accept or rule.

## Next
Wait for the reviewer's ruling on this slice.
