# Compiler handoff

Heads: engine 0.3.5 (slice AE, engine edb1cc6; the pack is "changed files only", so schemas and examples are still
the 0.3.3 copies), compiler pinned to `capabilities-0.3.5.json`.
Engine accepts DSL v0.1–v0.8; live emission stays v0.5 (schema v0.8 vendored; v0.7 not vendored).
Equip and "equipped creature" statics load only from v0.6+ files; v0.5 gains only the `Artifact` card type.
v0.6-style files (intake, oracle corpus) are stamped 0.8 and judged schema-first against
`schema/card-dsl.v0.8.json`. `examples-v06/expected.json` is the engine's own verdicts (30/30 agree).
Latest state: `git log -5` and `reports/`.
Reviewer reads GitHub (repo, CI, `reports/`). Chat message after a slice:
`pushed <SHA>, CI green, report in reports/`.

## Open items
1. **Next engine slice.** Idle until the engine ships a new contract; then the reviewer rules a re-pin and a re-run
   of `python tools/unlock_ranking.py --capabilities capabilities-<engine>.json`.
2. **Done, for reference:** oracle data (`data/oracle/corpus-oracle.json`, `corpus-oracle.sha256`, `precon-oracle.json`),
   the `corpus` and `corpus-combined` subcommands with `output/corpus/` (in the CI byte-stability step), the
   unlock ranking (`output/v06/unlock-ranking.md`).
3. **Parked drafts D01a–D05** (X, kicker, protection, fight, tap): stay isolated under C7 until the manifest declares
   the exact capability.
4. **Ranking recognisers (0.3.5).** `equip {mana}` and the host statics (`equipped creature gets +N/+N`,
   `has <kw> [and <kw>]`) are read from the manifest (`abilityKinds.keyword`, `staticNodes.<node>.hostAffected`).
   Equip variants (`equip Dwarf {1}`, non-mana equip costs) and `equipped creature` triggers stay blocked.
   Also read: `sacrifice ~` as an activated cost, and "add one mana of any color" (`orColors`, all five colours).
   Known recogniser gaps vs the 0.3.5 manifest, not yet fixed (ruling 8ba2d48 report): `~ enters tapped` (card field
   `entersTapped`), `pay N life` cost (`payLife` is listed), "this Equipment/Aura/…" self-reference is not
   normalised to `~`.
5. **Engine verdicts file.** `schema/oracle/verdicts-random-2000.jsonl` is the engine's own sample; it does not
   match our generated 2000 files by index (1556 of 2000 rows differ at 0.3.3 already), so no cross-check is
   possible from this pack alone.
6. **Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
7. **Engine gap to relay:** the manifest has no key for faces/modes, so `engine_check.py` still compares
   `layout == "normal"` for those. The reference oracle never reads `activatedTargets.attach` (no `target` slot).

## Rules
Push before reporting; never force-push `main`; never rewrite pushed history;
last commit of a slice adds `reports/<date>-<head>.md`; one slice per session.
Output discipline: `python -m pytest | tail -n 1` (addopts already has `-q`), never print full logs.
