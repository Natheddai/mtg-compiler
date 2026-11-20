# Compiler handoff

Heads: engine 0.3.6 (plain Enchantment plus an oracle fix; the pack is "changed files only", so schemas and examples
are still the 0.3.3 copies), compiler pinned to `capabilities-0.3.6.json`.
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
   0.3.6 (ruling f528649): `pay N life` is read from `costsImplemented`/`costs.kinds.payLife`; "this Equipment/Aura"
   is normalised to `~` by `oracle_clean`; `types_ok` and the ranking read `v06.unimplementedSubtypes` (Aura, Saga, ...
   blocked on an Enchantment) and require exactly one card type (the oracle's rule; Ancient Den, an Artifact Land,
   was wrongly counted covered at 0.3.5). Still blocked on purpose: `~ enters tapped` (the engine has no enters-tapped
   replacement yet, slice C; C3/C4). Open gap: the engine's reference C# reads `unimplementedSubtypes` from the manifest
   root but the manifest carries it under `v06`; our oracle reads `v06` first, then the root.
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
