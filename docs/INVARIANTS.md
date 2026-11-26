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
Tests never touch the network. The only network code is `tools/fetch_oracle.py`, run by the user, never imported by `mtg_compiler/` or `tests/`. The LLM stage is an offline stub with a hash cache, and failures are never cached.

**Tests:** `tests/test_offline_guard.py` — `test_guard_detects_network_imports` (positive/negative control for the import guard itself), `test_package_and_tests_never_import_network_code` (asserts the guard finds nothing outside `tools/`, failure message cites "C1" by name), `test_fetch_script_dry_run_is_offline`.

## C2 — The compiler never extends the schema.
A construct the schema lacks → `unparseable`, with the oracle phrase and a proposed node shape in the missing-nodes report.

**Tests:** `tests/test_pipeline.py::test_pipeline_statuses_cover_all_four` and `tests/test_corpus.py::test_blockers_of_each_status` / `::test_blockers_include_engine_unsupported_and_unparseable` cover the `unparseable` status and its `missing`-construct blockers. `tests/test_pipeline.py::test_missing_nodes_report_carries_phrase_and_proposed_shape` covers the report's *content*: that each `missing-nodes.json` entry carries the oracle phrase and a `proposedNodeShape`, and that `missing-nodes.md` renders both.

## C3 — Engine support is read only from the vendored manifest.
No hard-coded engine-version floors. (A `_engine_at_least("0.2.5")` guard was removed for exactly this reason. Don't reintroduce one.)

**Tests:** `tests/test_engine_keys.py`, in particular `test_layout_support_comes_from_the_manifest_only` and the `test_older_manifest_*_not_declared` cases (`test_older_manifest_layout_not_declared`, `test_older_manifest_mode_not_declared`, `test_older_manifest_new_targets_not_declared`, `test_older_manifest_damage_scope_not_declared`, `test_older_manifest_skips_narrowing_keys`), which prove a capability is unsupported purely because the manifest doesn't declare it — never because of a version comparison.

## C4 — Never guess, never emit partial abilities.
Any stage failure blocks the card from play with a reason (`compiled-but-engine-unsupported`, `failed-validation`, `unparseable`, `excluded`, or `compiler-error` when the compiler itself raises; that one also makes `compile` exit non-zero).

**Tests:** `tests/test_pipeline.py` — `test_no_partial_abilities` (a card is never written with a status but no shape), `test_pipeline_statuses_cover_all_four`, `test_compiler_error_is_per_card_and_fails_the_run` (one card's exception blocks only that card and the `compile` command exits non-zero). `tests/test_pattern_audit.py` is a standing C4/C8 audit (see its module docstring).

## C5 — Deterministic, byte-stable output.
Sorted keys, indent 2, trailing newline, cards sorted by name. Re-running on the same inputs gives an empty `git diff output/`.

**Tests:** `tests/test_pipeline.py::test_idempotence_two_runs_identical`, `tests/test_corpus.py::test_output_is_byte_stable` and `::test_committed_summary_matches_a_fresh_run`, `tests/test_hardening.py::test_ci_fails_on_untracked_or_modified_output` (asserts the CI workflow itself still runs `git diff --exit-code output/` and `git status --porcelain output/`). Enforced a second time at the repo level by the CI `test` job's byte-stable-output step — that step is not pytest and compares the real committed `output/`, not a tmp dir.

## C6 — Stamp matches the schema validated against.
`schema_version_for()` derives the stamp from the loaded schema.

**Tests:** `tests/test_hardening.py::test_schema_version_for_raises_without_a_version`, `tests/test_dsl_versions.py::test_schema_version_for_later_minors`.

## C7 — Draft patterns stay isolated.
Nothing in `draft_patterns.py` reaches the live pipeline until the engine manifest declares the exact capability the pattern emits, not just the node name. A listed node means the engine handles that node's existing shapes; it says nothing about a new shape such as a variable `{x: X}` amount on `damage`/`draw`. Promotion requires both: the live schema allows the shape, and the manifest declares the engine resolves it. Promotion lands with goldens in the same commit, and the isolation test stays green. (D01a/D01b stay parked on this rule: v0.5 has no X shape, and no manifest declares variable amounts — see `HANDOFF.md`, O-2.)

**Tests:** `tests/test_drafts.py` — `test_pipeline_does_not_import_drafts` is the isolation test itself (greps the compiled source of `pipeline.py`, `validate.py` and `engine_check.py` for the string `draft_patterns`); `test_tap_cost_vs_effect_disjoint` and `test_draft_library_covers_five_constructs` cover the drafts' own data.

## C8 — Each pattern is data with tests.
Including a negative test that confirms it does not over-match. A target phrase maps to the narrowest correct target kind (`any target` ≠ `target creature`).

**Tests:** `tests/test_pattern_audit.py` is the standing C4/C8 audit (`test_p021_rejects_clauses_it_cannot_carry`, `test_p021_still_matches_bounce`, `test_p019_rejects_unconsumed_keywords`, `test_p019_flying_still_compiles`) — each a positive/negative pair for one pattern. `test_every_pattern_has_a_negative_case_or_is_allowlisted` loops over every pattern in `patterns.PATTERNS` and fails if the set of patterns with and without a negative case (`PATTERNS_WITHOUT_NEGATIVE_CASE`, named in that file) doesn't exactly cover it — the allowlist may only shrink. The per-construct negative cases for the rest of the pattern library live inside the oracle test suite (`tests/test_oracle_e1.py`, `tests/test_oracle_e2.py`, `tests/test_oracle_ae.py`, `tests/test_p028_exile.py`, `tests/test_trigger_shapes.py`).

## Retiring a rule
A retired rule keeps its heading, with one line under it: `Superseded by C<n> (<date>)` or `Retired: <reason> (<date>)`. `CLAUDE.md` drops that rule's one-liner from "Hard rules" when this happens. This file never contradicts itself silently.
