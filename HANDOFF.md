# Compiler handoff

Heads: engine 0.3.3 (contract from mtg-engine d6bfe2f), compiler pinned to `capabilities-0.3.3.json`.
Engine accepts DSL v0.1–v0.8; live emission stays v0.5 (schema v0.8 vendored; v0.7 not vendored).
v0.6-style files (intake, oracle corpus) are stamped 0.8 and judged schema-first against
`schema/card-dsl.v0.8.json`. `examples-v06/expected.json` is the engine's own verdicts (30/30 agree).
Latest state: `git log -5` and `reports/`.
Reviewer reads GitHub (repo, CI, `reports/`). Chat message after a slice:
`pushed <SHA>, CI green, report in reports/`.

## Open items
1. **Oracle data.** User runs `python tools/fetch_oracle.py` from the repo
   root and sends back `data/oracle/corpus-oracle.json` plus its last line.
   Commit it with source/date.
2. **`corpus` subcommand.** Per deck: playable/total (basics counted apart),
   counts by status; cross-deck missing features ranked by distinct cards
   unlocked. Commit only the per-deck summary and the ranking under
   `output/corpus/`; `output/corpus/cards/` is gitignored. Add the summary to
   the CI byte-stability step. Measure against 0.2.19.
3. **Parked drafts D01a–D05** (X, kicker, protection, fight, tap): stay
   isolated under C7 until the manifest declares the exact capability.
4. **Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
5. **Engine gap to relay:** the manifest has no key for faces/modes, so
   `engine_check.py` still compares `layout == "normal"` for those.

## Rules
Push before reporting; never force-push `main`; never rewrite pushed history;
last commit of a slice adds `reports/<date>-<head>.md`; one slice per session.
Output discipline: `python -m pytest | tail -n 1` (addopts already has `-q`), never print full logs.
