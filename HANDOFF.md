# MTG card compiler — State

Replaced each slice, not appended. Finished items move to `reports/` (this repo's report history is its CHANGELOG).

## Version and head
- Last **code** commit this file describes: `bf9b05e` (`compiler 0.3.8: report 6bac796..0e372c6`). Latest state beyond this commit: `git log -5` and `reports/`.
- Engine pin: `0.3.8` (manifest `capabilities-0.3.8.json`) — E2 attacks and combat damage, schema v0.10; the pack is "changed files only", so the other vendored schemas are still the 0.3.3 copies.
- Engine accepts DSL v0.1–v0.10. Live emission stays v0.5 (schemas v0.8, v0.9 and v0.10 also vendored; v0.7 not vendored).
- Equip and "equipped creature" statics load only from v0.6+ files; v0.5 gains only the `Artifact` card type.
- v0.6-style files (intake, oracle corpus) are stamped 0.10 and judged schema-first against `schema/card-dsl.v0.10.json` (the intake's default `--schema`; the stamp follows the schema — see C6 in `docs/INVARIANTS.md`).
- `examples-v06/expected.json` is the engine's own verdicts (30/30 agree).
- Oldest vendored capabilities copy, kept only for its frozen tests: `capabilities-0.2.0.json` (frozen v0.1 tests).

## Current ruling
`rulings/2026-11-26-bf9b05e.md` (reviewer: Claude Opus 5.5 · builder: Sonnet).

**Verdict:** Approved. CI green on `bf9b05e`. Removing `Sloth` from the irregular table instead of guessing was the right call.

**Asks:** (1) Finding 1 (the "isn't a full word of another card in the same line" reading) confirmed. (2) Finding 2: no-comma short forms ("Dáin") stay blocked — too easy to over-match. (3) Next items: the engine's next slices are C (self enters-tapped incl. `unless`), Commander basics, Treasure, multi-face — nothing to do on the compiler side until they ship.

**This slice:** apply `Natheddai/mtg-reviewer` `proposals/2026-11-26-session-start-overhaul-v2.md` (v2.3, approved by the user) to this repo — session-start overhaul, docs only.

## This slice touches
`CLAUDE.md`, `HANDOFF.md`, `docs/INVARIANTS.md` (new), `.github/workflows/docs-lint.yml` (new), `tools/docs_lint.py` (new). No code changed; `output/` is untouched.

## Open items
- **O-1 — Next engine slice.** Idle until the engine ships a new contract; then the reviewer rules a re-pin and a re-run of `python tools/unlock_ranking.py --capabilities capabilities-<engine>.json`.
- **O-2 — Parked drafts D01a–D05** (X, kicker, protection, fight, tap): stay isolated under C7 until the manifest declares the exact capability. v0.5 has no X shape and no manifest declares variable amounts, so D01a/D01b stay parked specifically.
- **O-3 — Engine verdicts file.** `schema/oracle/verdicts-random-2000.jsonl` is the engine's own sample; it does not match our generated 2000 files by index (1556 of 2000 rows differed at 0.3.3 already), so no cross-check is possible from this pack alone.
- **O-4 — Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
- **O-5 — Engine gap to relay:** the manifest has no key for faces/modes, so `engine_check.py` still compares `layout == "normal"` for those. (The 0.3.6 oracle fix, reading the chosen target by selector position, closed the old `attach` gap.)

## Next
Push this slice, confirm CI green on both the `test` and `docs-lint` workflows, then stop. The user then runs the fresh-chat acceptance test — paste "start", expect the connect-and-verify evidence line (checklist step 6) and the current ruling named unprompted — twice: once now, after this docs slice, and again after the first real slice that follows it.
