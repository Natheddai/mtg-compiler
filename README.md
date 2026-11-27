# MTG card compiler — offline oracle text to Card DSL v0.5

Offline compiler: Scryfall-style oracle text to `card-dsl.v0.5` JSON for the
MTG rules engine. It never extends the schema (unknown constructs become
`unparseable` with a proposed node shape), reads engine support only from the
vendored `capabilities-<engine>.json`, and never emits partial abilities.
Pipeline detail and design rationale: `DESIGN_NOTE.md`. Invariants: `CLAUDE.md`.

## Layout

```
mtg_compiler/   normalize, keywords, patterns, llm (offline stub + hash cache),
                render, validate, engine_check, pipeline, cli, decks,
                oracle_fields, version; draft_patterns.py is parked (C7)
schema/         vendored card-dsl.v0.1–v0.6, v0.8 + COMPILER_README.md + oracle/ (do not edit)
capabilities-*.json  vendored engine manifests (live pin: 0.3.3)
VENDORED-engine-0.3.15.sha256  hashes of the vendored contract files
examples/       the contract pack's 30 example cards
data/           sample_bulk.json, sample_decklist.txt, decks/ (Moxfield
                lists), oracle/ (fetched data, once committed)
tools/fetch_oracle.py  the only network code; run by the user
overrides/      hand-corrected DSL by oracleId (each has `_overrideReason`)
output/         committed 66-card sample output (byte-stability check)
reports/        one report per slice
tools/corpus_line.py  the all-cards progress line -> output/v06/corpus-line.md/.json (needs .NET 8)
tests/          pytest, offline; golden/golden_100.json
```

## Quickstart (offline, no network)

```bash
python -m pytest -q | tail -n 5
python -m mtg_compiler.cli compile \
  --bulk data/sample_bulk.json \
  --schema schema/card-dsl.v0.5.json \
  --capabilities capabilities-0.3.15.json \
  --out output \
  --decklist data/sample_decklist.txt \
  --overrides overrides
python -m mtg_compiler.cli check-card output/cards/divination.json \
  --schema schema/card-dsl.v0.5.json \
  --capabilities capabilities-0.3.15.json  # exit 0 pass / 2 unsupported / 1 fail
```

`--overrides overrides` is required for `output/` to reproduce byte-identically.
Outputs: `cards/<id>.json`, `index.json`, `coverage.json`, `report.md`,
`missing-nodes.json`, `missing-nodes.md` (sorted keys, indent 2, trailing newline).

## Statuses

- `compiled` — schema-valid and engine-supported.
- `compiled-but-engine-unsupported` — schema-valid; uses nodes/keywords/
  triggers/layouts the engine manifest or Phase-2 limits exclude.
- `failed-validation` — shape or semantic failure (blocked from play).
- `compiler-error` — the compiler itself raised on this card (a compiler bug,
  counted apart from invalid cards; blocked from play; `compile` exits 1).
- `unparseable` — no stage covered the text (missing construct recorded).
- `excluded` — non-playable object (un-set, token, art card, …).
