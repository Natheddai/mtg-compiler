# MTG card compiler — State

Replaced each slice, not appended. Finished items move to `reports/` (this repo's report history is its CHANGELOG).

## Version and head
- Engine pin: `0.3.15` (manifest `capabilities-0.3.15.json`, engine commit `ef50cc4`), schema v0.14. 0.3.15 adds intrinsic land mana (`v06.intrinsicLandMana`): a basic-typed land gets its mana from the type, and the compiler emits no ability for the reminder text. A land with no basic type that would lose a reminder-text `{T}:` ability stays unsupported. 0.3.14 added Adventure (`layout: "adventure"` plus an `adventure` object, DSL 0.13+) and the three shapes of P046–P048 (0.14). Not vendored, because nothing reads them: schema v0.13 and the v012–v013 / v013–v014 schema diffs (also still no v0.11 schema).
- Engine accepts DSL v0.1–v0.14. Live emission stays v0.5 (every recogniser added since is gated `since: 0.6` or later and the live pipeline parses at dsl="0.5").
- Equip and "equipped creature" statics load only from v0.6+ files; v0.5 gains only the `Artifact` card type.
- v0.6-style files (intake, oracle corpus, `tools/deck_report.py`) are stamped **0.14** and judged schema-first against `schema/card-dsl.v0.14.json` (the stamp follows the schema — see C6 in `docs/INVARIANTS.md`). Only `tools/deck_report.py`'s `compile_card` compiles Adventure cards; the live path does not.
- A permanent card with a top-level `spell` is unparseable on both paths. Hand overrides and external intake translations are not compiled, so the guard does not run on them.
- `examples-v06/expected.json` is the engine's own verdicts (30/30 agree); no pack since has shipped a new one.
- Oldest vendored capabilities copy, kept only for its frozen tests: `capabilities-0.2.0.json` (frozen v0.1 tests).
- **Engine checker, vendored for R-5:** `tools/engine-checkcard/` is `engine-checkcard-0.3.15` (engine `ef50cc4`), vendored byte-exact from `Natheddai/mtg-reviewer` `relay/engine-checkcard-0.3.15/` and pinned by `tests/test_engine_checkcard.py` against its own `SHA256SUMS`. Run as `dotnet MtgEngine.Tests.dll check-card <file.json>` (needs the .NET 8 runtime, installed in CI by `actions/setup-dotnet`; `mtg_compiler.engine_checkcard.checker_available()` gates every caller so a missing runtime is a loud CI failure, never a silent local guess — C4, C1). It runs a real smoke scenario per card, not a static check. `KNOWN_ENGINE_DISAGREEMENTS` is empty.

## Current ruling
`rulings/2026-11-27-2b10b4d.md` — 2b10b4d **approved**. This slice: re-pin to 0.3.15, lift O-10, a pre-push sequence that stops on the first failure. Done, awaiting review.
Decks (compiler + engine checker): **Dain 11/79, Frodo 10/76, Vrondiss 10/77** (was 9/79, 10/76, 9/77). Report: `reports/2026-11-27-6ac3eef.md`.
Pre-push: `bash tools/prepush.sh && git push origin HEAD:main` (needs the .NET 8 runtime).

## This slice touches
`rulings/2026-11-27-2b10b4d.md` (new); the vendored 0.3.15 files (manifest, `schema/COMPILER_README.md`, hash lists, `tools/engine-checkcard/`); `mtg_compiler/{version,normalize,pipeline,oracle_v06}.py`; `tools/{deck_report,blocker_triage}.py`, `tools/prepush.sh` (new); `data/blocker_triage.json`; `docs/PERCHANCE_JOB.md`; `tests/` (new: `test_intrinsic_land_mana.py`, `test_oracle_basic_type_removal.py`, `test_prepush.py`); `.github/workflows/ci.yml`, `pyproject.toml`, `README.md`, `CLAUDE.md`, regenerated `output/`, `HANDOFF.md`, the report.

## Open items
- **O-1 — Next engine slice.** Re-opens the next time the engine ships a new contract (then the reviewer rules a re-pin).
- **O-2 — Parked drafts D01a–D05** (X, kicker, protection, fight, tap): stay isolated under C7 until the manifest declares the exact capability. v0.5 has no X shape and no manifest declares variable amounts, so D01a/D01b stay parked specifically.
- **O-3 — Engine verdicts file.** `schema/oracle/verdicts-random-2000.jsonl` (now the 0.3.14 pack copy) is the engine's own sample; it still does not match our generated 2000 files by index (1574 differ), so no cross-check is possible from this pack alone.
- **O-4 — Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
- **O-5 — Faces and modes.** Adventure is now declared and compiled on the v0.6 path. `engine_check.py` still compares `layout == "normal"`, and `compile_card` still treats every other multi-face layout (and the live path every multi-face card) as not compiled.

## Next
Wait for the reviewer's ruling on this slice.
