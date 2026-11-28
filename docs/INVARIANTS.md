# Compiler invariants — Reference

Read on demand: when a `CLAUDE.md` one-liner isn't enough, or a ruling names an entry here. Never read by default.

Append-only. A rule is **retired**, never deleted — see "Retiring a rule" at the bottom. Each heading below is quoted verbatim as a one-liner under "Hard rules" in `CLAUDE.md`; if you reword one, reword both (the `docs-lint` CI workflow checks this on every push).

## Index
- C1 — No network by default.
- C2 — The compiler never extends the schema.
- C3 — Engine support is read only from the vendored manifest.
- C4 — Never guess, never emit partial abilities.
- C5 — Deterministic, byte-stable output.
- C6 — Stamp matches the schema validated against.
- C7 — Draft patterns stay isolated.
- C8 — Each pattern is data with tests.

## C1 — No network by default.
Tests never touch the network. The only network code is `tools/fetch_oracle.py`, run by the user, never imported by `mtg_compiler/` or `tests/`. The compiler makes no model call: external translations arrive as files (`docs/V06_INTAKE.md`).

**Tests:** `tests/test_offline_guard.py` — `test_guard_detects_network_imports` (positive/negative control for the import guard itself), `test_package_and_tests_never_import_network_code` (asserts the guard finds nothing outside `tools/`, failure message cites "C1" by name), `test_fetch_script_dry_run_is_offline`.

## C2 — The compiler never extends the schema.
A construct the schema lacks is never invented: the card is not compiled, and its unread phrase is reported as residue. `parse_text` returns each recognised-but-missing construct with the oracle phrase and a proposed node shape.

**Tests:** `tests/test_invariants.py::test_a_missing_construct_carries_the_phrase_and_a_proposed_shape`; `tests/test_blocker_triage.py::test_an_engine_gap_without_a_proposed_shape_fails` (a blocker classed as an engine gap must carry the proposed shape) and `::test_a_compiler_only_claim_the_manifest_rejects_fails`.

## C3 — Engine support is read only from the vendored manifest.
No hard-coded engine-version floors. (A `_engine_at_least("0.2.5")` guard was removed for exactly this reason. Don't reintroduce one.)

**Tests:** `tests/test_invariants.py::test_layout_support_comes_from_the_manifest_only` and `::test_an_effect_the_manifest_drops_becomes_unsupported` (the same card flips when the manifest entry is removed); the manifest-following cases in `tests/test_unlock_ranking.py` (for example `::test_the_sacrifice_cost_follows_the_manifest`).

## C4 — Never guess, never emit partial abilities.
Any stage that cannot read or support a card leaves it not fully supported, with the reason: residue phrases (including a layout the compiler does not read), a compiler "unsupported" verdict, or a checker "unsupported" or "fail". A compiler crash, or a checker run that returns no report, stops the run: it is never counted as a card verdict.

**Tests:** `tests/test_invariants.py` — `test_one_unread_sentence_blocks_the_whole_card`, `test_a_layout_the_compiler_does_not_read_is_named_not_guessed`, `test_a_compiler_crash_stops_the_corpus_run`; `tests/test_corpus_line.py::test_a_checker_run_with_no_report_stops_the_run` and `::test_a_deck_card_with_no_record_is_an_error_not_a_miss`; `tests/test_golden_v06.py::test_a_card_is_whole_or_absent`; `tests/test_deck_report.py::test_judge_card_without_checker_never_counts_fully_supported`. `tests/test_pattern_audit.py` is a standing C4/C8 audit (see its module docstring).

## C5 — Deterministic, byte-stable output.
Sorted keys, indent 2, trailing newline. Re-running on the same inputs gives an empty `git diff output/`.

**Tests:** `tests/test_invariants.py::test_two_deck_report_runs_are_byte_identical` and `::test_corpus_summary_does_not_depend_on_record_order`; `tests/test_golden_v06.py::test_golden_has_no_delta`; the committed-matches-fresh tests (`tests/test_blocker_triage.py::test_committed_outputs_match_a_fresh_run`, `tests/test_unlock_ranking.py::test_the_committed_report_is_what_the_tool_writes_now`, `tests/test_corpus_line.py::test_committed_summary_was_built_from_the_committed_inputs`); `tests/test_hardening.py::test_ci_fails_on_untracked_or_modified_output`. Enforced again by CI: the `test` and `corpus-line` jobs regenerate the committed `output/v06/` reports and fail on any difference.

## C6 — Stamp matches the schema validated against.
`schema_version_for()` derives the stamp from the loaded schema.

**Tests:** `tests/test_hardening.py::test_schema_version_for_raises_without_a_version`, `tests/test_dsl_versions.py::test_schema_version_for_later_minors`.

## C7 — Draft patterns stay isolated.
Nothing in `draft_patterns.py` reaches the live pipeline until the engine manifest declares the exact capability the pattern emits, not just the node name. A listed node means the engine handles that node's existing shapes; it says nothing about a new shape such as a variable `{x: X}` amount on `damage`/`draw`. Promotion requires both: the live schema allows the shape, and the manifest declares the engine resolves it. Promotion lands with goldens in the same commit, and the isolation test stays green. (D01a/D01b stay parked on this rule: no manifest declares variable amounts — see `HANDOFF.md`, O-2.)

**Tests:** `tests/test_drafts.py` — `test_the_compiler_does_not_import_drafts` is the isolation test itself; `test_tap_cost_vs_effect_disjoint` and `test_draft_library_covers_five_constructs` cover the drafts' own data.

## C8 — Each pattern is data with tests.
Including a negative test that confirms it does not over-match. A target phrase maps to the narrowest correct target kind (`any target` ≠ `target creature`).

**Tests:** `tests/test_pattern_audit.py` is the standing C4/C8 audit (`test_p021_rejects_clauses_it_cannot_carry`, `test_p021_still_matches_bounce`, `test_p019_rejects_unconsumed_keywords`, `test_p019_flying_still_compiles`) — each a positive/negative pair for one pattern. `test_every_pattern_has_a_negative_case_or_is_allowlisted` loops over every pattern in `patterns.PATTERNS` and fails if the set of patterns with and without a negative case (`PATTERNS_WITHOUT_NEGATIVE_CASE`, named in that file) doesn't exactly cover it — the allowlist may only shrink. The per-construct negative cases for the rest of the pattern library live inside the oracle test suite (`tests/test_oracle_e1.py`, `tests/test_oracle_e2.py`, `tests/test_oracle_ae.py`, `tests/test_p028_exile.py`).

## Retiring a rule
A retired rule keeps its heading, with one line under it: `Superseded by C<n> (<date>)` or `Retired: <reason> (<date>)`. `CLAUDE.md` drops that rule's one-liner from "Hard rules" when this happens. This file never contradicts itself silently.
