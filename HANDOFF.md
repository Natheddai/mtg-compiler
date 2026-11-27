# MTG card compiler — State

Replaced each slice, not appended. Finished items move to `reports/` (this repo's report history is its CHANGELOG).

## Version and head
- Engine pin: `0.3.11` (manifest `capabilities-0.3.11.json`) — D1 commander-color-identity mana (`addManaIdentity`), D2 predefined tokens (`createToken predefined`), C1 entry replacements (`enterTapped`/`enterUntapped`/`enterWithCounters`, `unless`); schema v0.12. The pack is "changed files only": schemas v0.8/v0.9/v0.10 stay the 0.3.8 copies, v0.11 is not vendored (no test reads it), and `schema/oracle/verdicts-random-2000.jsonl` stays pinned to its 0.3.8 hash (O-3).
- Engine accepts DSL v0.1–v0.12. Live emission stays v0.5 (every recogniser added since the pin is gated `since: 0.6` or later and the live pipeline parses at dsl="0.5").
- Equip and "equipped creature" statics load only from v0.6+ files; v0.5 gains only the `Artifact` card type.
- v0.6-style files (intake, oracle corpus, `tools/deck_report.py`) are stamped **0.12** and judged schema-first against `schema/card-dsl.v0.12.json` (the stamp follows the schema — see C6 in `docs/INVARIANTS.md`).
- `examples-v06/expected.json` is the engine's own verdicts (30/30 agree).
- Oldest vendored capabilities copy, kept only for its frozen tests: `capabilities-0.2.0.json` (frozen v0.1 tests).
- **Engine checker, vendored for R-5:** `tools/engine-checkcard/` is `engine-checkcard-0.3.11` (engine commit `fa224d1`), a framework-dependent `dotnet publish` of the engine's own `src/MtgEngine.Tests`, vendored byte-exact from `Natheddai/mtg-reviewer` `relay/engine-checkcard-0.3.11/` and pinned by `tests/test_engine_checkcard.py` against its own `SHA256SUMS`. Run as `dotnet MtgEngine.Tests.dll check-card <file.json>` (needs the .NET 8 runtime, installed in CI by `actions/setup-dotnet`; `mtg_compiler.engine_checkcard.checker_available()` gates every caller so a missing runtime is a loud CI failure, never a silent local guess — C4, C1). Its `check-card` subcommand runs a real smoke scenario per card ("cast, activate; state valid" on pass) — not a static check — which is what surfaced O-9 below.

## Current ruling
`rulings/2026-11-27-9665132.md` — 9665132 **approved**. This slice: close O-11 (`ManifestOracle` checks replacement bodies) and O-12 (activated-ability sentence guard).
Decks (compiler + engine checker, unchanged): **Dain 7/79, Frodo 9/76, Vrondiss 9/77**. Report: `reports/2026-11-27-f411d5e.md`.

## This slice touches
`rulings/2026-11-27-9665132.md` (new), `mtg_compiler/{oracle_v06,normalize,patterns}.py`, `tools/blocker_triage.py`, `tests/test_oracle_replacement.py` and `tests/test_activated_sentence_guard.py` (new), `tests/test_blocker_triage.py`, `tests/golden/oracle_v06_random.meta.json`, `output/corpus/precon/{summary.json,summary.md,templates.md}`, `output/corpus/templates-combined.md`, `HANDOFF.md`, the report.

## Open items
- **O-1 — Next engine slice.** Re-opens the next time the engine ships a new contract (then the reviewer rules a re-pin).
- **O-2 — Parked drafts D01a–D05** (X, kicker, protection, fight, tap): stay isolated under C7 until the manifest declares the exact capability. v0.5 has no X shape and no manifest declares variable amounts, so D01a/D01b stay parked specifically.
- **O-3 — Engine verdicts file.** `schema/oracle/verdicts-random-2000.jsonl` is the engine's own sample; it does not match our generated 2000 files by index, so no cross-check is possible from this pack alone. Still pinned to its 0.3.8 hash.
- **O-4 — Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
- **O-5 — Engine gap to relay:** the manifest has no key for faces/modes, so `engine_check.py` still compares `layout == "normal"` for those; `tools/deck_report.py`'s `compile_card` treats any multi-face card as not-compiled for the same reason.
- **O-9 — Engine checker bug on Kor Halberd, confirmed by ruling a81c4fc (engine G2).** Keep the `KNOWN_ENGINE_DISAGREEMENTS` entry in `tests/test_r5_cross_check.py`; delete it only in the re-pin that vendors the fixed checker, and show Kor Halberd passing. Writeup: `reports/2026-11-27-bd7a5ec.md`.
- **O-10 — Basic-typed lands with no explicit mana ability** (CR 305.6) stay unsupported until the manifest declares intrinsic land mana (engine slice G3). Never emit the reminder text as an ability.
- **O-13 — `Sacrifice this Equipment` is not read as a self-sacrifice cost** on the v0.6 path (Wrench: `{2}, Sacrifice this Equipment: Draw a card.`), so P041–P043 leave it as residue. No wrong output. Wrench also has an engine-gap line. Found after the a81c4fc report; not in the 9665132 ruling.

## Next
Wait. The next compiler slice is the re-pin to the engine release that ships G (Adventure, Bofur, Glóin, fixed checker) and H (intrinsic land mana); it deletes the Kor Halberd exception (O-9) and revisits O-10.
