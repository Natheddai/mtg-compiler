# MTG card compiler — offline oracle text to Card DSL v0.5

Offline compiler turning Magic: The Gathering oracle text into the
`card-dsl.v0.5` JSON contract (v0.1 and v0.2 still reproducible: the
pipeline targets whichever schema file it is given, and `schema/` keeps
every version).
The schema is never extended by this tool: when a card needs a construct
the schema lacks, the card is marked `unparseable` with the oracle phrase
and a proposed node shape, and the construct feeds the ranked
missing-nodes report. Engine support is read from `capabilities-*.json`;
anything the engine does not implement is marked
`compiled-but-engine-unsupported` with reasons. Anything failing any stage
is blocked from play — the compiler never guesses and never emits partial
abilities silently.

## Layout

```
mtg-compiler/        (repo root; all commands below run from here)
  mtg_compiler/      pipeline code (namespace package; no __init__.py —
                     src/ forbids leading-underscore segments)
    version.py       live SCHEMA/ENGINE versions + schema_version_for()
                      (stamp derived from the loaded schema's $id: v0.1
                      files accept only 0.1.x stamps, v0.2 only 0.2.x)
    normalize.py     dedupe, ~ substitution, reminder strip, face split,
                     playability filter, type-line parse
    decks.py         Moxfield decklist parser (hard errors, never skips)
    oracle_fields.py Scryfall fields kept in data/oracle/ (trim; offline)
    keywords.py      keyword extraction incl. ward {N}; protection/kicker/…
                     route to missing-node records
    patterns.py      sentence-level pattern library (P001–P026) + missing
                     detectors (M01–M15); each pattern is data with tests.
                      P025 (destroyAll) + P026 (commander-gated trigger)
                      match the 0.2 contract only; P015/P018/M05/M14 carry
                      version-conditional shapes so the 0.1 contract still
                      reproduces byte-identically
    llm.py           offline LLM stage: prompt builder, hash cache,
                     no-network default; failures never cached
    render.py        DSL→English renderer + round-trip divergence check
    validate.py      JSON Schema (jsonschema or fallback) + semantic checks
    engine_check.py  capabilities comparison + Phase-2 limits; mirrors
                     `check-card` exit codes 0/2/1
    pipeline.py      run_compiler() + write_outputs() (deterministic,
                     byte-stable) + coverage/missing-nodes reports
    cli.py           `compile` and `check-card` subcommands
    draft_patterns.py  STAGED v0.2 drafts (tap/fight/kicker/X/protection) —
                      data + builders, NOT wired into the pipeline.
                      destroyAll + commander-gating graduated to P025/P026
                      in the 0.2 fold-in (staged as D06/D07 first, then
                      consumed); the five above stay parked (no schema
                      shape, no engine support)
  schema/            frozen normative schema + spec (copies; do not edit):
                      card-dsl.v0.1.json (frozen) + card-dsl.v0.2.json
                      + card-dsl.v0.3/v0.4/v0.5.json (v0.5 live) and
                      schema-diff-v0N-v0M.json
                      (vendored from the engine contract; every bump
                      minor, 0 breaking)
  capabilities-0.2.0.json  engine 0.2.0 manifest copy (first full run;
                      formerly the unversioned capabilities.json)
  capabilities-0.2.2.json  engine 0.2.2 manifest copy (all ten effect
                      nodes implemented; adds effectTargets / triggerScopes
                      / staticTargets and retires upkeep + untilEndOfTurn)
    capabilities-0.2.3.json  engine 0.2.3 manifest copy (adds
                      destroyAll, controlsCommander, targetAny/
                      targetPlayer/targetOpponent implemented; spell
                      targets must agree with the effect target)
    capabilities-0.2.5.json  engine 0.2.5 manifest copy (durations/expiry
                      slice + full static layer engine L2/L4/L5/L6/L7
                      implemented; upkeep step live)
    capabilities-0.2.13.json  engine 0.2.13 manifest copy (replacement
                      hook + copy effects; legacy `pump` name dropped —
                      loader normalizes to modifyPT)
    capabilities-0.2.16.json  engine 0.2.16 manifest copy (instead
                      createToken, damageScopes; declares dsl 0.5)
    capabilities-0.2.18.json  engine 0.2.18 manifest copy (live pin, engine
                      commit 2af578a: + layouts, dslAccepted, insteadPairings,
                      insteadTargets, copyNewTargets)
  VENDORED-engine-0.2.18.sha256  sha256 of every file vendored from the
                      engine 0.2.18 contract (checked by tests/test_contract.py;
                      the 0.2.16 record is kept as history)
  examples/          the pack's 30 single-card example files (vendored)
  data/
    sample_bulk.json Scryfall-shaped demo bulk (66 cards)
    engine_cards.json the 40 engine fixture cards (reference)
    sample_decklist.txt decklist restricting the coverage subset
    decks/             real Commander decklists (Moxfield exports, unchanged):
                       dain, frodo, vrondiss; parsed by decks.py
  tools/
    fetch_oracle.py  the ONLY network code: the user runs it once to fetch
                     oracle data for data/decks/ (stdlib, Python 3.10+)
  overrides/         hand-corrected DSL keyed by oracleId (each carries
                     `_overrideReason`); outranks all pipeline stages
  tests/
    golden/golden_100.json  100 diverse cards with expected statuses
    test_patterns.py  one test per pattern + samples
    test_stages.py    pipeline-stage, cache and validation tests
    test_pipeline.py  idempotence, override precedence, zero-LLM-call tests,
                      `check-card` exit codes
    test_golden.py    golden-set runner
    test_drafts.py    v0.2 draft proposals (never run through validation)
  README.md  DESIGN_NOTE.md  requirements.txt  pyproject.toml
```

## Quickstart (offline, no network)

```bash
python -m pytest            # all tests; never touches the network
python -m mtg_compiler.cli compile \
  --bulk data/sample_bulk.json \
  --schema schema/card-dsl.v0.5.json \
  --capabilities capabilities-0.2.18.json \
  --out output \
  --decklist data/sample_decklist.txt \
  --overrides overrides
python -m mtg_compiler.cli check-card output/cards/divination.json \
  --schema schema/card-dsl.v0.5.json \
  --capabilities capabilities-0.2.18.json  # exit 0 pass / 2 unsupported / 1 fail
```

`--overrides overrides` is required for `output/` to reproduce
byte-identically: the committed output is generated with the overrides
directory applied.

Outputs under `output/`: `cards/<id>.json` (one per playable card),
`index.json`, `coverage.json`, `report.md`, `missing-nodes.json`,
`missing-nodes.md`. Files are deterministic and byte-stable (sorted keys,
indent 2, trailing newline, cards sorted by name).

## Pipeline (first stage that fully succeeds wins)

1. **Normalisation** — dedupe by oracle ID, substitute `~` for the card name,
   strip reminder text (keyword identity retained), split faces. Exclude
   un-sets, tokens, art cards and other non-playable objects (counted as
   `excluded` with reasons in the report).
2. **Keyword extraction** — map keywords incl. parameterised `ward {2}` to
   DSL keyword entries + ward abilities. Parameterised gaps (protection,
   kicker, toxic, …) become missing-node records.
3. **Pattern parser** — sentence-level data-driven patterns (P001–P027)
   covering every engine-implemented construct plus schema-defined-but-
   unimplemented nodes (damage, loseLife, tokens, counters, zone moves,
   modal, anthem variants). P025/P026/P027 and the 0.2 P015/P018 shapes only
   match the 0.2 contract; the 0.1 shapes reproduce byte-identically.
   Unmatched sentences are residue.
4. **LLM translation (offline only)** — residue only, prompt = card text +
   schema + few-shots, JSON only, temperature 0. Cache key =
   `sha256(oracle text ␀ schema version ␀ prompt version ␀ model)`.
   Cache hits make no API call; validation/test never touch the network
   (`api_fn=None` default). Malformed/hallucinated/prose output is
   rejected, logged, never cached.
5. **Validation** — JSON Schema (draft 2020-12), then semantic checks
   (targets exist, costs payable, params in range), then a round-trip:
   render DSL back to English and diff against oracle text, flagging
   divergence for review.
6. **Engine check** — compare against the capabilities manifest plus the
   loader rules (single-effect spells/triggers, draw/gainLife to you only,
   self-scoped events, tap→addMana only, static durations per the manifest,
   replacement hook per replacesEvents/insteadNodes, legacy `pump`
   normalized to modifyPT (symmetric-only), spell targets agreeing with
   the effect target — schema-const pairs like destroyAll/eachCreature
   bypass selection).
   Marks `compiled-but-engine-unsupported` with reasons; unparseable cards
   keep their missing-node records.

Human `overrides/<oracleId>.json` outrank all stages (data, not code; each
carries `_overrideReason`) but still pass validation + engine check.

## Statuses

- `compiled` — schema-valid and engine-supported.
- `compiled-but-engine-unsupported` — schema-valid; uses nodes/keywords/
  triggers/layouts the engine manifest or Phase-2 limits exclude.
- `failed-validation` — shape or semantic failure (blocked from play).
- `compiler-error` — the compiler itself raised on this card (a compiler bug,
  counted apart from invalid cards; blocked from play; `compile` exits 1).
- `unparseable` — no stage covered the text (missing construct recorded).
- `excluded` — non-playable object (un-set, token, art card, …).

## Staged v0.2 drafts (not compiled)

`mtg_compiler/draft_patterns.py` holds data + builders for the five
missing-node constructs still worth drafting but with no schema shape and
no engine support — tap (`D05`), fight (`D04a`/`D04b`), kicker (`D02`),
variable X (`D01a`/`D01b`), protection (`D03`). Each draft links its
`missingConstruct` key, proposes the exact node shape and schema delta,
and lists open questions for the schema review. (destroyAll +
commander-gating were staged the same way as `D06`/`D07`, then graduated
to `P025`/`P026` in the 0.2 fold-in; dies→exile replacement graduated
straight to `P027` in the 0.2.13 fold-in — its shape is pinned by the
`rest_peace.json` worked example.) A test
(`test_pipeline_does_not_import_drafts`, in `test_drafts.py`) proves the
pipeline never touches them. The golden set pins the 0.1 contract, so the
0.2 graduation stays green on both: old shapes reproduce byte-identically,
new shapes only match 0.2.
