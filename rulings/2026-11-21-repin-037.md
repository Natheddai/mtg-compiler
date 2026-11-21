# Compiler ruling — re-pin to engine 0.3.7 (E1 watcher triggers, schema v0.9)

Reviewer model: Claude Opus 5.5 · Date: 2026-11-21 · **Builder model: Sonnet.**

## One slice, then stop
1. **Re-pin to 0.3.7** from `Natheddai/mtg-reviewer` `relay/engine-contract-0.3.7/` (changed files only; SHA256SUMS and SOURCE.txt inside). Vendor them unchanged: manifest, `COMPILER_README.md`, `card-dsl.v0.9.json`, `schema-diff-v08-v09.json`, the oracle files, and `examples-v06/` (restamped 0.9). The intake stamps from the schema it validates against (C6), so it moves to v0.9 if you point it at v0.9. Do that, and state it.
2. **Port to the oracle:** `v06.watcherSource`, `selector.token` (since 0.9, position triggerSource), `trigger.oneOrMore` (since 0.9), and the narrowed constraint `selfScopedTriggerNeedsSelfSource` (attacks/dealsDamage only), plus the three new constraints. Read each from the manifest (C3), with tests. Then check that your oracle matches the engine's verdicts on `examples-v06`.
3. **Recognisers for the ranking:** "whenever [another] [nontoken] creature [you control] dies / enters / leaves the battlefield" and "whenever one or more … die / enter", gated on `watcherSource`. Each with a negative: "whenever equipped creature attacks" stays blocked until E2.
4. **Perchance vocabulary:** regenerate it, plus one worked example of a watcher trigger in `PERCHANCE_JOB.md` (it must pass the intake as a fixture test).
5. Re-run the ranking: per deck, the newly covered cards by name, the top 10.
