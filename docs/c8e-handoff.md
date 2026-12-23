# C8e hand-off (delete before the PR)
Branch claude/project-thread-p751gp (continues q61906). Ruling: rulings/COMPILER-2026-12-23-c8e-repin-0.3.56.md.
Done: section 1 vendoring; tests moved to the v0.39 schema; oracle `shapesSince` kind:key (oracle_v06.py `l_shape`, `_effect_if`).
None of the nine cards is started.

Third builder: checker port done (oracle_v06.py `_wordless`, `_put_back`, `_when_paid`, `_resolution_choices`,
`_not_also_on_entry`, `chosenColors`); not yet exercised by any card. Tests moved to DSL 0.39 (future-minor
ablations are now "0.40"), oracle corpus and PERCHANCE_JOB vocabulary regenerated.

Last run of the 21 previously failing files: 7 of 975 failed; 3 of those (perchance_job) since fixed. 4 remain.
The other test files were not rerun after the port.
- Stale saved outputs, leave until outputs are regenerated: test_corpus_line
  committed_summary, test_golden_v06 has_no_delta.
- test_intake_v06 every_manifest_name_has_a_render_row: `choose`, `pay`, `lookTop` need render rows
  (see how commit c8cfd46 added rows; the test is at tests/test_mana_timing.py:159 helper).
- test_oracle_v06 removing_any_permissive_entry: no supported card depends on keywords["deathtouch"],
  abilityKinds.triggered.effectsImplemented["lookTop"] and the destroy targetArtifact spellTriple. Add witness
  cards to SUPPORTED near line 490 of tests/test_oracle_v06.py (a lookTop triggered card also exercises the port;
  compare it with the real checker).

Left:
1. The two real failures above.
, `_effect_word`).
2. Section 2 cards (lookTop first: Dáin's Company, Herald's Horn, Gathering Stone), sections 3 and 5, outputs, full tests, report, PR.
