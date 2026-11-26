# MTG card compiler — State

Replaced each slice, not appended. Finished items move to `reports/` (this repo's report history is its CHANGELOG).

## Version and head
- Engine pin: `0.3.8` (manifest `capabilities-0.3.8.json`) — E2 attacks and combat damage, schema v0.10; the pack is "changed files only", so the other vendored schemas are still the 0.3.3 copies.
- Engine accepts DSL v0.1–v0.10. Live emission stays v0.5 (schemas v0.8, v0.9 and v0.10 also vendored; v0.7 not vendored).
- Equip and "equipped creature" statics load only from v0.6+ files; v0.5 gains only the `Artifact` card type.
- v0.6-style files (intake, oracle corpus) are stamped 0.10 and judged schema-first against `schema/card-dsl.v0.10.json` (the intake's default `--schema`; the stamp follows the schema — see C6 in `docs/INVARIANTS.md`).
- `examples-v06/expected.json` is the engine's own verdicts (30/30 agree).
- Oldest vendored capabilities copy, kept only for its frozen tests: `capabilities-0.2.0.json` (frozen v0.1 tests).

## Current ruling
`rulings/2026-11-26-a4af883.md` (reviewer: Claude Opus 5.5 · builder: Sonnet).

**Verdict:** Approved, with doc fixes (Fixes 1–5; 3–5 from the Second Opinion's read-only check). CI green on `a4af883` (`test (3.10)`, `test (3.13)`, `lint`).

**Asks:** (1) Owed tests (C2, C8): done this slice. (2) The old `HANDOFF.md` items 2, 4, 4a, 4b, 4c are working rules, not history — moved to `DESIGN_NOTE.md`. (3) Acceptance test: the user runs it after this slice.

**This slice:** the two owed tests (C2 missing-nodes report content, C8 pattern-audit loop), move the old blocked-on-purpose recogniser rules from `HANDOFF.md` into `DESIGN_NOTE.md`, five Start-doc fixes (checklist steps 2/4/6, relay route, docs-lint reverse check). No card output changed.

## This slice touches
`CLAUDE.md`, `HANDOFF.md`, `DESIGN_NOTE.md`, `docs/INVARIANTS.md`, `tests/test_pipeline.py`, `tests/test_pattern_audit.py`, `tools/docs_lint.py`, `rulings/2026-11-26-a4af883.md` (new), `reports/<date>-<head>.md` (new). No code in `mtg_compiler/` changed; `output/` is untouched.

## Open items
- **O-1 — Next engine slice.** Idle until the engine ships a new contract; then the reviewer rules a re-pin and a re-run of `python tools/unlock_ranking.py --capabilities capabilities-<engine>.json`.
- **O-2 — Parked drafts D01a–D05** (X, kicker, protection, fight, tap): stay isolated under C7 until the manifest declares the exact capability. v0.5 has no X shape and no manifest declares variable amounts, so D01a/D01b stay parked specifically.
- **O-3 — Engine verdicts file.** `schema/oracle/verdicts-random-2000.jsonl` is the engine's own sample; it does not match our generated 2000 files by index (1556 of 2000 rows differed at 0.3.3 already), so no cross-check is possible from this pack alone.
- **O-4 — Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
- **O-5 — Engine gap to relay:** the manifest has no key for faces/modes, so `engine_check.py` still compares `layout == "normal"` for those. (The 0.3.6 oracle fix, reading the chosen target by selector position, closed the old `attach` gap.)

## Next
Push this slice, confirm CI green on both the `test` and `docs-lint` workflows, then stop.
