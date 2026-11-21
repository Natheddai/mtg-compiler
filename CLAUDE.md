# MTG card compiler — Claude Code project memory

Offline Python compiler: Scryfall-style oracle text → Card DSL JSON for the MTG rules engine. Current: compiler pinned to engine 0.3.8 (manifest `capabilities-0.3.8.json`, DSL v0.10 vendored), live schema target v0.5.

## Read first, every session
1. `CLAUDE.md` and `HANDOFF.md`, always.
2. `README.md` and `DESIGN_NOTE.md` only when the slice touches the pipeline.
3. Never read `reports/`, `output/cards/` or `schema/` unless the slice needs a specific file.

## Commands
```bash
python -m pytest | tail -n 1            # all tests, offline; addopts has -q, a second -q hides the summary
python -m mtg_compiler.cli compile --bulk data/sample_bulk.json \
  --schema schema/card-dsl.v0.5.json --capabilities capabilities-0.3.8.json \
  --out output --decklist data/sample_decklist.txt --overrides overrides
# --overrides is required for the committed output/ to reproduce byte-identically
python -m mtg_compiler.cli check-card output/cards/<id>.json \
  --schema schema/card-dsl.v0.5.json --capabilities capabilities-0.3.8.json
```
CI runs pytest + the byte-stability check on every push; a red run blocks review. When you re-pin, update the `--capabilities` file named in `.github/workflows/ci.yml` in the same commit.

Always pass `--capabilities` explicitly with a versioned file. There is no unversioned `capabilities.json`; the old engine-0.2.0 copy is `capabilities-0.2.0.json`, kept only for the frozen v0.1 tests.

## Compiler invariants (starter set — promote to `docs/INVARIANTS.md` with tests)
- C1. **No network by default.** Tests never touch the network. The only network code is `tools/fetch_oracle.py`, run by the user, never imported by `mtg_compiler/` or `tests/` (`tests/test_offline_guard.py`). The LLM stage is an offline stub with a hash cache, and failures are never cached.
- C2. **The compiler never extends the schema.** A construct the schema lacks → `unparseable`, with the oracle phrase and a proposed node shape in the missing-nodes report.
- C3. **Engine support is read only from the vendored manifest.** No hard-coded engine-version floors. (A `_engine_at_least("0.2.5")` guard was removed for exactly this reason. Don't reintroduce one.)
- C4. **Never guess, never emit partial abilities.** Any stage failure blocks the card from play with a reason (`compiled-but-engine-unsupported`, `failed-validation`, `unparseable`, `excluded`, or `compiler-error` when the compiler itself raises; that one also makes `compile` exit non-zero).
- C5. **Deterministic, byte-stable output.** Sorted keys, indent 2, trailing newline, cards sorted by name. Re-running on the same inputs gives an empty `git diff output/`.
- C6. **Stamp matches the schema validated against.** `schema_version_for()` derives the stamp from the loaded schema.
- C7. **Draft patterns stay isolated.** Nothing in `draft_patterns.py` reaches the live pipeline until the engine manifest declares the exact capability the pattern emits, not just the node name. A listed node means the engine handles that node's existing shapes; it says nothing about a new shape such as a variable `{x: X}` amount on `damage`/`draw`. Promotion requires both: the live schema allows the shape, and the manifest declares the engine resolves it. Promotion lands with goldens in the same commit, and the isolation test stays green. (D01a/D01b stay parked on this rule: v0.5 has no X shape, and no manifest declares variable amounts.)
- C8. **Each pattern is data with tests,** including a negative test that confirms it does not over-match. A target phrase maps to the narrowest correct target kind (`any target` ≠ `target creature`).

## How work is done here
- One change per commit set, then stop for external review. The reviewer is a separate chat and reads GitHub: the repo, CI and `reports/`. Never print full logs; use `| tail -n 5`.
- When re-pinning to a new engine version: vendor only what code or tests read (manifest, schemas, `COMPILER_README.md`, examples, hash list), each file unchanged, bump `ENGINE_VERSION`, regenerate `output/`, and report the coverage delta (before → after per status) plus any card that changed status and why.
- Run the code before claiming a fix works. Silent Python bugs (e.g. missing commas in adjacent string literals) have slipped past prose review before.
- Rulings live in `Natheddai/mtg-reviewer` under `rulings/compiler/` (read-only for builders). When the user says "new ruling `<file>`", attach that repo read-only, fetch the file from `main`, and commit it verbatim to `rulings/` as the slice's first commit, as before. Never write to mtg-reviewer.
- Never read or edit the engine repo. If the engine contract is wrong or missing something, write it up in `missing-nodes.md` / the report for the user to relay.
- Commit messages: `compiler <version>: <change>`.
