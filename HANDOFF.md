# Compiler handoff

Heads: engine 0.3.7 (E1 watcher triggers, schema v0.9; the pack is "changed files only", so the other schemas are
still the 0.3.3 copies), compiler pinned to `capabilities-0.3.7.json`.
Engine accepts DSL v0.1–v0.9; live emission stays v0.5 (schemas v0.8 and v0.9 vendored; v0.7 not vendored).
Equip and "equipped creature" statics load only from v0.6+ files; v0.5 gains only the `Artifact` card type.
v0.6-style files (intake, oracle corpus) are stamped 0.9 and judged schema-first against
`schema/card-dsl.v0.9.json` (the intake's default `--schema`; the stamp follows the schema, C6). `examples-v06/expected.json` is the engine's own verdicts (30/30 agree).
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
   0.3.6 (ruling f528649): `pay N life` is read from `costsImplemented`/`costs.kinds.payLife`; "this Equipment/Aura"
   is normalised to `~` by `oracle_clean`; `types_ok` and the ranking read `v06.unimplementedSubtypes` (Aura, Saga, ...
   blocked on an Enchantment) and require exactly one card type (the oracle's rule; Ancient Den, an Artifact Land,
   was wrongly counted covered at 0.3.5). Still blocked on purpose: `~ enters tapped` (the engine has no enters-tapped
   replacement yet, slice C; C3/C4). (`unimplementedSubtypes` moved to `v06` in 0.3.7, as our oracle already read it.)
4a. **Watcher triggers (0.3.7).** The oracle reads `v06.watcherSource`; the ranking and `types_ok`-style recognisers cover
   "whenever [another|one or more [other]] [nontoken] <type> [you control] dies/enters/leaves". Not recognised yet
   (the manifest allows them): `legendary`/subtype/`with flying` qualifiers, "an opponent controls", the host form
   ("whenever equipped creature dies"), "enters or attacks" (two abilities; `attacks` is E2). Worked example 5 in
   `PERCHANCE_JOB.md` is a fictional card in `tests/fixtures/oracle_job_watcher.json`.
5. **Engine verdicts file.** `schema/oracle/verdicts-random-2000.jsonl` is the engine's own sample; it does not
   match our generated 2000 files by index (1556 of 2000 rows differ at 0.3.3 already), so no cross-check is
   possible from this pack alone.
6. **Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
7. **Engine gap to relay:** the manifest has no key for faces/modes, so `engine_check.py` still compares
   `layout == "normal"` for those. (The 0.3.6 oracle fix, reading the chosen target by selector position, closed the old `attach` gap.)

## Rules
Push before reporting; never force-push `main`; never rewrite pushed history;
last commit of a slice adds `reports/<date>-<head>.md`; one slice per session.
Output discipline: `python -m pytest | tail -n 1` (addopts already has `-q`), never print full logs.
