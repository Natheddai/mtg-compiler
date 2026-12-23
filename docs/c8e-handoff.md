# C8e hand-off (delete before the PR)
Branch claude/project-thread-q61906. Ruling: rulings/COMPILER-2026-12-23-c8e-repin-0.3.56.md.
Done: section 1 vendoring; tests moved to the v0.39 schema; oracle `shapesSince` kind:key (oracle_v06.py `l_shape`, `_effect_if`).
None of the nine cards is started.

Tests (`pytest`, ~13 min): first run 175 failed / 2601 passed, mostly tests naming the v0.38 schema.
After that fix, `--lf`: 50 failed / 125 passed. Not yet diagnosed. Files: batch4 10, amounts 5, batch1/2/oracle_v06 4 each,
batch3/5/dice/optional 1-3, publish_decks/tokens 2, one each in activated_extras, blocker_triage, corpus_line,
golden_v06, intake_v06, mana_timing, oracle_e2, perchance_job, prevention. Sort stale outputs from real ones first.

Left:
1. Port the rest of the 0.3.56 checker rules into mtg_compiler/oracle_v06.py. See
   `git diff 5d80545^ 5d80545 -- schema/oracle/ManifestOracle.cs.txt`: resolutionChoice (+notAlsoOnEntry, chosenColors,
   ResolutionChoiceO), putBack, resolutionPayment (+maxPerList), whenPaid (WhenPaidO, after), lookTop, Wordless list word
   (`_effects`: list_words.append, `_effect_word`).
2. Section 2 cards (lookTop first: Dáin's Company, Herald's Horn, Gathering Stone), sections 3 and 5, outputs, full tests, report, PR.
