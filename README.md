# MTG card compiler

Offline compiler: Scryfall-style oracle text to the MTG rules engine's Card DSL
JSON. One pipeline, stamped at the DSL version the vendored engine manifest
declares. It never extends the schema, reads engine support only from that
manifest, and never emits partial abilities. Pipeline and rationale:
`DESIGN_NOTE.md`. Working rules: `CLAUDE.md`. Current versions and state:
`HANDOFF.md`.

## Layout

```
mtg_compiler/   normalize, keywords, patterns and pattern_*.py, pipeline (card builder), validate,
                oracle_v06 and oracle_*.py (the engine's manifest oracle), engine_checkcard (runs the
                engine's checker), roundtrip_v06 + intake_* (external translations),
                cli, corpus, decks, plurals, oracle_fields, version;
                draft_patterns.py is parked (C7)
schema/         vendored contract: Card DSL schemas, schema diffs, COMPILER_README.md,
                oracle/ (do not edit)
capabilities-<engine>.json     vendored engine manifests
VENDORED-engine-<engine>.sha256  hashes of the vendored contract files
examples/       the contract pack's example cards
data/           sample_bulk.json, decks/ and decks-precon/ (deck lists), oracle/
                (committed oracle data), blocker_triage.json (hand classes),
                translations/ (intake input)
overrides/      hand-corrected DSL by oracleId, read by intake
tools/          deck_report.py (the compile path + engine checker on the decks),
                publish_decks.py (the four decks as engine-loadable files),
                corpus_line.py (every Commander-legal card),
                blocker_triage.py, perchance_*.py, fetch_oracle.py (the only network
                code; run by the user), engine-checkcard/ (vendored), prepush.sh
output/v06/     committed reports (byte-stability, C5) and the intake store
output/decks/   the four published decks + SHA256SUMS (byte-stable, C5)
reports/        one report per slice
tests/          pytest, offline
```

## Quickstart (offline; the checker needs the .NET 10 runtime)

```bash
python -m pytest | tail -n 1
python tools/deck_report.py       # -> output/v06/deck-report.md + .json
python tools/publish_decks.py     # -> output/decks/<deck>.json + SHA256SUMS
python tools/blocker_triage.py    # -> output/v06/blocker-triage.md + .json
python tools/corpus_line.py       # -> output/v06/corpus-line.md + .json (a few minutes)
python -m mtg_compiler.cli --help # intake of external translations (docs/V06_INTAKE.md)
bash tools/prepush.sh             # all of the above on a committed tree, must leave it clean
```

## When a card counts as fully supported

All three: the compiler reads every sentence (no residue), its schema-first
manifest check says supported, and the engine's own checker passes it. Anything
else is counted by the step that stopped it: `residue`, `compiler-unsupported`,
`checker-unsupported`, `checker-fail`. A compiler crash, or a checker run with no
report, stops the run; it is never a count.
