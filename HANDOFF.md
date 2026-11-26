# Compiler handoff

Heads: engine 0.3.8 (E2 attacks and combat damage, schema v0.10; the pack is "changed files only", so the other
schemas are still the 0.3.3 copies), compiler pinned to `capabilities-0.3.8.json`.
Engine accepts DSL v0.1–v0.10; live emission stays v0.5 (schemas v0.8, v0.9 and v0.10 vendored; v0.7 not vendored).
Equip and "equipped creature" statics load only from v0.6+ files; v0.5 gains only the `Artifact` card type.
v0.6-style files (intake, oracle corpus) are stamped 0.10 and judged schema-first against
`schema/card-dsl.v0.10.json` (the intake's default `--schema`; the stamp follows the schema, C6). `examples-v06/expected.json` is the engine's own verdicts (30/30 agree).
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
   Equip variants (`equip Dwarf {1}`, non-mana equip costs) stay blocked (the `equipped creature` triggers are 0.3.8, item 4a).
   Also read: `sacrifice ~` as an activated cost, and "add one mana of any color" (`orColors`, all five colours).
   0.3.6 (ruling f528649): `pay N life` is read from `costsImplemented`/`costs.kinds.payLife`; "this Equipment/Aura"
   is normalised to `~` by `oracle_clean`; `types_ok` and the ranking read `v06.unimplementedSubtypes` (Aura, Saga, ...
   blocked on an Enchantment) and require exactly one card type (the oracle's rule; Ancient Den, an Artifact Land,
   was wrongly counted covered at 0.3.5). Still blocked on purpose: `~ enters tapped` (the engine has no enters-tapped
   replacement yet, slice C; C3/C4). (`unimplementedSubtypes` moved to `v06` in 0.3.7, as our oracle already read it.)
4a. **Watcher and combat triggers (0.3.7, 0.3.8).** The oracle reads `v06.watcherSource`, `trigger.combat`,
   `trigger.recipient` (position `damageRecipient`, the only line of oracle code E2 needed; everything else is manifest
   data). Coverage, ranking and round-trip recognise: "whenever [equipped creature | another|a [nontoken] [legendary]
   <type or subtype> [you control | an opponent controls] | one or more [other] ... ] dies / enters / leaves / attacks /
   deals combat damage [to a player | an opponent]", "whenever ~ deals combat damage [to a player | an opponent]" and
   "whenever ~ enters or attacks" (two abilities; the round-trip pairs the one line with both). Each field is gated on
   `watcherSource.fields`, its position and its value. Blocked on purpose: `with <keyword>` (no keyword field; named
   `trigger:watcher keyword`), a recipient that no `damageRecipient` word spells, "one or more <subtype>s" when
   `mtg_compiler/plurals.py` cannot spell the plural (named `trigger:watcher subtypes plural`), a host that is not dies/attacks/combat
   damage. Worked example 5 in `PERCHANCE_JOB.md` is a fictional card in `tests/fixtures/oracle_job_watcher.json`.
4b. **Short-name self-references (ruling 2026-11-25).** `substitute_tilde(text, name, legendary)` also replaces the part
   of a legendary card's name before the comma ("Dwalin"), case-sensitively, not inside double quotes, not as part of a
   longer word and not before a capitalised word (read as another card's name). A non-legendary comma name stays
   literal. Not covered: legendary names whose short form has no comma (Dáin Ironfoot, Dáin of the Ancient Halls).
4c. **Subtype plurals (ruling 2026-11-25).** `mtg_compiler/plurals.py`: "+s" where the ending is safe, an explicit
   `IRREGULAR` list (every key a manifest subtype, each tested), nothing else. The round-trip renders only the table's
   plural and the batch parser accepts only it ("Dwarfs" is not recognised). A subtype with no plural is the named
   blocker `trigger:watcher subtypes plural`; add it to `IRREGULAR` with a test, never guess.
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
