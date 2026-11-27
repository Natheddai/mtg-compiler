# MTG card compiler — State

Replaced each slice, not appended. Finished items move to `reports/` (this repo's report history is its CHANGELOG).

## Version and head
- Engine pin: `0.3.11` (manifest `capabilities-0.3.11.json`) — D1 commander-color-identity mana (`addManaIdentity`), D2 predefined tokens (`createToken predefined`), C1 entry replacements (`enterTapped`/`enterUntapped`/`enterWithCounters`, `unless`); schema v0.12. The pack is "changed files only": schemas v0.8/v0.9/v0.10 stay the 0.3.8 copies, v0.11 is not vendored (no test reads it), and `schema/oracle/verdicts-random-2000.jsonl` stays pinned to its 0.3.8 hash (O-3).
- Engine accepts DSL v0.1–v0.12. Live emission stays v0.5 (unaffected by this pin — confirmed by an empty `git diff output/` both at the re-pin and after adding recognisers, since every new pattern is gated `since: 0.11`/`0.12` and the live pipeline parses at dsl="0.5").
- Equip and "equipped creature" statics load only from v0.6+ files; v0.5 gains only the `Artifact` card type.
- v0.6-style files (intake, oracle corpus, `tools/deck_report.py`) are stamped **0.12** and judged schema-first against `schema/card-dsl.v0.12.json` (the stamp follows the schema — see C6 in `docs/INVARIANTS.md`).
- `examples-v06/expected.json` is the engine's own verdicts (30/30 agree).
- Oldest vendored capabilities copy, kept only for its frozen tests: `capabilities-0.2.0.json` (frozen v0.1 tests).
- **Engine checker, vendored for R-5:** `tools/engine-checkcard/` is `engine-checkcard-0.3.11` (engine commit `fa224d1`), a framework-dependent `dotnet publish` of the engine's own `src/MtgEngine.Tests`, vendored byte-exact from `Natheddai/mtg-reviewer` `relay/engine-checkcard-0.3.11/` and pinned by `tests/test_engine_checkcard.py` against its own `SHA256SUMS`. Run as `dotnet MtgEngine.Tests.dll check-card <file.json>` (needs the .NET 8 runtime, installed in CI by `actions/setup-dotnet`; `mtg_compiler.engine_checkcard.checker_available()` gates every caller so a missing runtime is a loud CI failure, never a silent local guess — C4, C1).

## Current ruling
`rulings/2026-11-27-574f06c.md` (reviewer: Claude Opus 5.5 · builder: Sonnet).

**Verdict on the prior slice (`ed6c0e2..f234af6`):** Approved. The re-pin and new recognisers changed no committed output (correctly — everything new is gated `since: 0.11`/`0.12` and the live pipeline parses at 0.5); the "Decks" ranking not moving was a true finding, not a bug, because `tools/unlock_ranking.py` never calls the compiler. O-6 (Command Tower "unsupported" in `engine_check.py`) was traced to `activatedShapes` being a pre-0.6 loader table, not the capability source of truth for v0.6+ files.

**This slice (R-5):** replaced the hand-maintained wording heuristic with ground truth. Vendored the engine's own checker (above). Fixed `engine_check.py` (O-6 resolution): a file stamped 0.6 or later no longer consults `activatedShapes`/`spellTriples` at all (those stay for pre-0.6 files, unchanged, frozen tests still green) — `addManaIdentity` and `createToken predefined` now cleanly `pass` at 0.12 instead of falsely reporting "unsupported" via a table that was never meant to judge them. Built `tools/deck_report.py`: for every deck's distinct non-basic card, compiles the real oracle text through the v0.6 path (`patterns.parse_text` + `build_card_dsl`), judges the result with the compiler's own `ManifestOracle` (schema-first), and — only once the compiler itself believes a card is supported — runs the real engine checker on it. A card counts fully supported only if all three agree. `tests/test_r5_cross_check.py` fails CI by name if the compiler ever calls a card supported that the engine checker rejects (no silent allowlist; `KNOWN_ENGINE_DISAGREEMENTS` in that file is the single place one would be named, and it is empty). `tools/unlock_ranking.py` is now explicitly labelled a heuristic (module docstring and its own generated header) and is no longer the source for the "Decks" number in reports — `output/v06/deck-report.md`/`.json` is. Two real bugs surfaced and fixed while building this (not assumed, found by running the tool against the real decks): a multi-face card (`Bofur, Reliable Guardian // Concerted Care`) was being silently compiled from face 0 alone, dropping its other face; and `oracle_v06.Result.ok` does not exist (the field is `.supported`/`.cause`). See `reports/<date>-<head>.md` for the full before/after deck numbers, every card that moved, the top blocker phrases, and the Magic scenarios.

**O-6 — closed.** Resolved above: `engine_check.py` now defers to the real engine checker (and `ManifestOracle`) for 0.6+ files instead of the pre-0.6 `activatedShapes`/`spellTriples` tables.

**O-7 — closed.** Resolved above: `unlock_ranking.py` stays a heuristic by design (kept only for "what to build next"), and `tools/deck_report.py` is now the real-numbers source the dashboard/report use instead.

## This slice touches
`HANDOFF.md`, `.github/workflows/ci.yml`, `mtg_compiler/engine_check.py`, `mtg_compiler/engine_checkcard.py` (new), `tools/deck_report.py` (new), `tools/unlock_ranking.py`, `tests/conftest.py`, `tests/test_engine_checkcard.py` (new), `tests/test_engine_keys.py`, `tests/test_deck_report.py` (new), `tests/test_r5_cross_check.py` (new), `tools/engine-checkcard/*` (new, vendored), `output/v06/deck-report.md`/`.json` (new), `output/v06/unlock-ranking.md` (regenerated for the new header). `rulings/2026-11-27-574f06c.md` (already committed), `reports/<date>-<head>.md` (new).

## Open items
- **O-1 — Next engine slice.** Re-opens the next time the engine ships a new contract (then the reviewer rules a re-pin).
- **O-2 — Parked drafts D01a–D05** (X, kicker, protection, fight, tap): stay isolated under C7 until the manifest declares the exact capability. v0.5 has no X shape and no manifest declares variable amounts, so D01a/D01b stay parked specifically.
- **O-3 — Engine verdicts file.** `schema/oracle/verdicts-random-2000.jsonl` is the engine's own sample; it does not match our generated 2000 files by index, so no cross-check is possible from this pack alone. Still pinned to its 0.3.8 hash.
- **O-4 — Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
- **O-5 — Engine gap to relay:** the manifest has no key for faces/modes, so `engine_check.py` still compares `layout == "normal"` for those; `tools/deck_report.py`'s `compile_card` treats any multi-face card as not-compiled for the same reason.
- **O-8 — Sol Ring's "{T}: Add {C}{C}." (two colorless mana from one tap ability) is not recognised by `patterns.py`.** Found by `tools/deck_report.py` against the real `vrondiss` deck (real residue, not a tool bug — confirmed by running `compile_card` directly). A plain single-mana `addMana` ability (Ancient Den, Command Tower, Arcane Signet, ...) compiles and is judged; a two-symbol fixed amount does not yet have a recogniser.

## Next
Push this slice, confirm CI green on both the `test` and `docs-lint` workflows, then stop. Idle until the engine ships a new contract (O-1) or the reviewer asks for O-8 (or further deck-report) follow-up, whichever comes first.
