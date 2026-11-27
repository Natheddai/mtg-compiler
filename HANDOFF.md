# MTG card compiler — State

Replaced each slice, not appended. Finished items move to `reports/` (this repo's report history is its CHANGELOG).

## Version and head
- Engine pin: `0.3.11` (manifest `capabilities-0.3.11.json`) — D1 commander-color-identity mana (`addManaIdentity`), D2 predefined tokens (`createToken predefined`), C1 entry replacements (`enterTapped`/`enterUntapped`/`enterWithCounters`, `unless`); schema v0.12. The pack is "changed files only": schemas v0.8/v0.9/v0.10 stay the 0.3.8 copies, v0.11 is not vendored (no test reads it), and `schema/oracle/verdicts-random-2000.jsonl` stays pinned to its 0.3.8 hash (O-3).
- Engine accepts DSL v0.1–v0.12. Live emission stays v0.5 (unaffected by this pin — confirmed by an empty `git diff output/` both at the re-pin and after adding this slice's recognisers, since every new pattern is gated `since: 0.11`/`0.12` and the live pipeline parses at dsl="0.5").
- Equip and "equipped creature" statics load only from v0.6+ files; v0.5 gains only the `Artifact` card type.
- v0.6-style files (intake, oracle corpus) are stamped **0.12** and judged schema-first against `schema/card-dsl.v0.12.json` (the intake's default `--schema`; the stamp follows the schema — see C6 in `docs/INVARIANTS.md`).
- `examples-v06/expected.json` is the engine's own verdicts (30/30 agree).
- Oldest vendored capabilities copy, kept only for its frozen tests: `capabilities-0.2.0.json` (frozen v0.1 tests).

## Current ruling
`rulings/2026-11-26-ed6c0e2.md` (reviewer: Claude Opus 5.5 · builder: Sonnet).

**Verdict:** Approved. CI green on `ed6c0e2` (`test (3.10)`, `test (3.13)`, `lint`); 1089 → 1123 (prior slice).

**This slice:** re-pinned to engine 0.3.11 (DSL v0.12) as its own commit (coverage delta: none — `output/` byte-identical, every golden/fixture stamp-migration fix accounted for in the report). Then added 7 new C1/D1/D2 recognisers to `patterns.py` (`P029_enters_tapped` .. `P035_treasure_token`: plain enters-tapped, battle lands, checklands, fastlands, fixed-N enters-with-counters, commander-color-identity mana, fixed-N Treasure tokens), each with a `NEGATIVE_CASES` near-miss (including the ruling's required shockland, X-counters, different-counter-kind and narrowest-match cases) and a real-card or clearly-labelled-synthetic golden verified against the 0.3.11 manifest. Fixed two latent crashes this slice's own patterns were the first to trigger: `validate.py`'s `semantic_checks()` and `engine_check.py`'s `check_card()` both assumed every effect `target` is a hashable bare string; `addManaIdentity`/`createToken predefined`'s v06-selector-object target (`{"controller":..., "of":...}`) crashed both (`TypeError: unhashable type: 'dict'`) until fixed (regression tests added in `test_stages.py`/`test_engine_keys.py`). See `reports/<date>-<head>.md` for the coverage delta, the per-card detail and why the "Decks" ranking numbers do not move this slice.

## This slice touches
`HANDOFF.md`, `mtg_compiler/patterns.py`, `mtg_compiler/validate.py`, `mtg_compiler/engine_check.py`, `tests/test_patterns.py`, `tests/test_pattern_audit.py`, `tests/test_stages.py`, `tests/test_engine_keys.py`, plus the full re-pin file list in the report (schema/manifest/README/oracle vendoring, `tests/golden/`, `output/`, `docs/PERCHANCE_JOB.md`). `rulings/2026-11-26-ed6c0e2.md` (already committed), `reports/<date>-<head>.md` (new).

## Open items
- **O-1 — Next engine slice.** Closed by this slice's re-pin to 0.3.11; re-opens the next time the engine ships a new contract (then the reviewer rules a re-pin and a re-run of `python tools/unlock_ranking.py --capabilities capabilities-<engine>.json`).
- **O-2 — Parked drafts D01a–D05** (X, kicker, protection, fight, tap): stay isolated under C7 until the manifest declares the exact capability. v0.5 has no X shape and no manifest declares variable amounts, so D01a/D01b stay parked specifically.
- **O-3 — Engine verdicts file.** `schema/oracle/verdicts-random-2000.jsonl` is the engine's own sample; it does not match our generated 2000 files by index (1556 of 2000 rows differed at 0.3.3 already), so no cross-check is possible from this pack alone. Still pinned to its 0.3.8 hash after this re-pin (not in the "changed files" pack).
- **O-4 — Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
- **O-5 — Engine gap to relay:** the manifest has no key for faces/modes, so `engine_check.py` still compares `layout == "normal"` for those. (The 0.3.6 oracle fix, reading the chosen target by selector position, closed the old `attach` gap.)
- **O-6 — `activatedShapes`/`spellTriples` are narrow exact-match tables, not the capability source of truth.** `addManaIdentity` (D1) and `createToken predefined` (D2) are both listed in the broader `effectNodes`/schema vocabulary and pass `ManifestOracle`/schema-first validation at 0.12, but neither has an entry in `activatedShapes`/`spellTriples`, so `engine_check.py`'s `check-card` reports them "unsupported" via that narrower, pre-0.6-era mechanism. This is a real (if narrow) manifest-table gap, not a compiler bug — relayed for the user to pass on, not something this repo can fix (C3).
- **O-7 — `tools/unlock_ranking.py`/`perchance_batch.py` are a heuristic, independent of `patterns.py` by design.** Their own module docstring: "a card it calls uncovered may still be expressible... This is a heuristic." Confirmed this slice: adding 7 new `patterns.py` recognisers left `output/v06/unlock-ranking.md`'s numbers completely unchanged (still 12/217; dain 4/79, frodo 7/76, vrondiss 3/77), because neither tool imports or calls `patterns.py` at all — their oracle-phrasing classification is separately hand-maintained. Extending that classification for the new C1/D1/D2 shapes is out of this slice's scope (not asked by the ruling) but would be the next step to make the "Decks" dashboard reflect this slice's actual compiler progress (4 real deck cards — Cinder Glade, Clifftop Retreat, Command Tower, Arcane Signet — now translate via `patterns.py` at dsl=0.12, verified in the report, even though the dashboard doesn't see it yet).

## Next
Push this slice, confirm CI green on both the `test` and `docs-lint` workflows, then stop. Idle until the engine ships a new contract (O-1) or the reviewer asks for O-6/O-7 follow-up, whichever comes first.
