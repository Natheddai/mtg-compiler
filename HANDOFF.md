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
`rulings/2026-11-26-b15944c.md` (reviewer: Claude Opus 5.5 · builder: Sonnet).

**Verdict:** Approved. CI green on `b15944c` (`test (3.10)`, `test (3.13)`, `lint`); the prior slice's `output/` unchanged, 1087 → 1089.

**Finding (C8 audit, from the reviewer):** the prior slice's `_PATTERNS_WITH_NEGATIVE_CASE` allowlist checked bookkeeping, not that a negative case exists or runs — deleting a compile-level test still passed it. Fixed this slice: negative cases are now a data table (`NEGATIVE_CASES`) with a parametrized test running every one through `match_pattern()`.

**This slice:** replaced the hand-written C8 allowlist with `NEGATIVE_CASES` (every one of the 28 patterns gets a real-Magic-style near-miss sentence; allowlist ends empty — no over-matches found). Fixed two stale lines in `docs/V06_INTAKE.md` (pinned schema-version wording → "the schema named in `HANDOFF.md`"; uncheckable "2,000/2,000" wording → "the R-5 cross-check runs in CI"). No card output changed.

## This slice touches
`HANDOFF.md`, `docs/V06_INTAKE.md`, `tests/test_pattern_audit.py`, `rulings/2026-11-26-b15944c.md` (new), `reports/<date>-<head>.md` (new). No code in `mtg_compiler/` changed; `output/` is untouched.

## Open items
- **O-1 — Next engine slice.** Idle until the engine ships a new contract; then the reviewer rules a re-pin and a re-run of `python tools/unlock_ranking.py --capabilities capabilities-<engine>.json`.
- **O-2 — Parked drafts D01a–D05** (X, kicker, protection, fight, tap): stay isolated under C7 until the manifest declares the exact capability. v0.5 has no X shape and no manifest declares variable amounts, so D01a/D01b stay parked specifically.
- **O-3 — Engine verdicts file.** `schema/oracle/verdicts-random-2000.jsonl` is the engine's own sample; it does not match our generated 2000 files by index (1556 of 2000 rows differed at 0.3.3 already), so no cross-check is possible from this pack alone.
- **O-4 — Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
- **O-5 — Engine gap to relay:** the manifest has no key for faces/modes, so `engine_check.py` still compares `layout == "normal"` for those. (The 0.3.6 oracle fix, reading the chosen target by selector position, closed the old `attach` gap.)

## Next
Push this slice, confirm CI green on both the `test` and `docs-lint` workflows, then stop. Idle until the engine ships a new contract (O-1) unless the reviewer rules otherwise.
