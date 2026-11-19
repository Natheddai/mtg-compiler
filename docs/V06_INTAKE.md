# v0.6 intake: externally translated cards (design)

Status: built (`mtg_compiler/intake_v06.py`, `roundtrip_v06.py`; CLI `intake`, `intake-queue`), ruling intake-build.
All outputs are **provisional** until the engine's verdicts on the oracle cross-check corpus are vendored and agree 2,000/2,000.

Externally translated cards are v0.6 card JSON written by a free external AI
(Perchance) from oracle text. This document describes the gate those files pass
before any of them can reach the compiler's output. The gate is machine-checked
end to end and offline (C1). Its verdicts come only from the vendored schema and
manifest (C3), and it never repairs a translation (C4): a file is accepted as
written or rejected with a reason. A human only samples accepted cards. Every
rejection is mechanical.

## 1. Where translations come from, and where they land

```
oracle data (data/oracle/*.json, fetched by the user)
   │  export (offline)            ┌──────────── user, outside the repo ────────────┐
   ▼                              │                                                │
output/v06/queue.jsonl  ─────────►│ Perchance: prompt + card text → v0.6 JSON      │
 (cards with no accepted          │ user saves one file per card                   │
  translation, + prompt)          └────────────────────────┬───────────────────────┘
                                                           ▼
                                   data/translations/v06/<oracleId>.json
                                                           │  intake (offline, deterministic)
                                                           ▼
                                   input → schema → oracle → round-trip → status
                                                           │
                                   output/v06/batches/<batch>.json  (one row per file)
                                   output/v06/store/<oracleTextSha256>.json  (accepted only)
                                   output/v06/sample-<batch>.md  (for the reviewer)
```

The compiler never calls Perchance. The queue file is produced offline. The
user carries it to Perchance and brings the results back as files, the same
pattern `tools/fetch_oracle.py` uses for Scryfall. All network use stays on the
user's side.

## 2. Input format: one JSON file per card

Path: `data/translations/v06/<oracleId>.json`, using the Scryfall `oracle_id`.

```json
{
  "format": "mtg-v06-translation/1",
  "oracleId": "6f8d…",
  "name": "Murder",
  "oracleText": "Destroy target creature.",
  "oracleTextSha256": "…",
  "translator": {"tool": "perchance", "model": "…", "promptVersion": "v06-1"},
  "card": {
    "id": "murder", "oracleId": "6f8d…", "name": "Murder", "types": ["Instant"],
    "spell": {"targets": "targetCreature",
              "effects": [{"node": "destroy",
                           "target": {"mode": "target", "of": "permanent", "types": ["Creature"]}}]}
  }
}
```

- `oracleTextSha256` = `sha256(utf8(NFC(oracle_text)))`. The input is Scryfall's
  card-level `oracle_text` exactly as fetched: reminder text kept, newlines
  as `\n`. The intake recomputes it from the vendored oracle data. A
  mismatch means the card's text changed after it was translated, so the file
  is **stale**. A reprint with the same text keeps its translation.
- `oracleText` is carried for the human reviewer and must equal the vendored
  text. It is redundant with the hash, but a reviewer reading the file can see what
  was translated without a lookup.
- `card` is one v0.6-style card object. The intake wraps it as
  `{"schemaVersion": "<v>", "cards": [card]}`, where `<v>` is the version of the
  schema it validates against (`schema_version_for`, C6): `0.8` with the default
  `schema/card-dsl.v0.8.json` (engine 0.3.3 ruled v0.6/v0.7 defective, F1). The
  stamp never comes from the translator. `card.oracleId` must equal the file's `oracleId`.
- Instead of `card`, a translator may return `"unsure": "<reason>"` (the form the
  Perchance job asks for) or `"unparseable": {"reason": "…"}`.
  That is recorded as a translator verdict, never accepted, and the card stays in the queue
  for a later prompt version.
- `translator` is provenance: it is recorded and is not part of the verdict. The
  queue's prompt carries `promptVersion`, so a batch can be traced to the prompt
  that produced it.

## 3. The checks, in order

The first failing step decides the status. Every step is a pure function of the
file plus the vendored oracle data, schema and manifest.

| # | Step | Fails as | Notes |
|---|------|----------|-------|
| 0 | **Input**: file parses (strict JSON: no NaN/Infinity, no duplicate keys), `format` known, `oracleId` in the oracle data, file named `<oracleId>.json`, ids agree, hash matches | `failed-validation` (`input` / `stale`) | Stale files go back to the queue. A wrong hash next to the *current* `oracleText` is a copy error (`input`), not `stale`. |
| 1 | **v0.8 schema** (`schema/card-dsl.v0.8.json`, draft 2020-12) | `failed-validation` (`schema`) | Shape and closed enums. The oracle does not check card-level keys (`bogusField`, a missing `name`), so this step must run first. See finding F1 below. |
| 2 | **Semantic checks** (`validate.semantic_checks`, extended to v0.6 fields) | `failed-validation` (`semantic`) | Creature P/T present, mana cost parses, and similar. |
| 3 | **Oracle support** (`mtg_compiler/oracle_v06.py`) | `unsupported(<cause>)` | `cause` is the manifest's rank (Structure … Unimplemented). `causes` is recorded in full. |
| 4 | **Round-trip** (render back to text, compare with the oracle text; §4) | `round-trip-mismatch` | Hard mismatches only. Soft divergences become review notes. |
| 5 | **Status** | `accepted` | The card is written to `output/v06/cards/`. |

Order rationale: schema before oracle, because the oracle assumes a schema-valid
card (engine 0.3.3 F3: the loader rejects schema-invalid input, whatever the
oracle says). Of the 2,000 random corpus cards (v0.8 schema, 0.3.3 manifest), 39
are schema-invalid but called supported by the manifest oracle alone. Oracle before
round-trip, because rendering an unsupported card wastes the reviewer's attention:
an unsupported translation is not worth reading, however faithful it is. Round-trip last, because it is the
only step that can be wrong in both directions (§4), so it should see only
cards that are otherwise loadable.

**Finding F1 (resolved by engine 0.3.3: validate with `card-dsl.v0.8.json`, stamp 0.8).** In the vendored
`card-dsl.v0.6.json`, `$defs/ability` is a `oneOf` over the v0.5 ability defs
plus `abilityV06`. A well-formed v0.6 activated ability such as
`{"kind":"activated","costs":[{"cost":"tap"}],"effects":[{"node":"addMana",…}]}`
matches both `activatedAbility` and `abilityV06`, so the schema rejects it ("valid
under each of"). The v0.6 translation of the contract's own `plains.json` fails
this way. Until the engine ships a fixed schema (`anyOf`, or v0.5 defs that
exclude v0.6 selector forms), step 1 will mark every such card
`failed-validation (schema)`. The intake will not special-case it. Relayed as a
finding in the report.

## 4. Round-trip for v0.6

The current check (`render.roundtrip_diff`) renders v0.5 string targets and
blocks on a dropped number or a phrase from `RESTRICTION_PHRASES`. In v0.6 the
qualifiers live in selector fields, so the check becomes a comparison of
qualifier inventories, in both directions:

1. **Render from selector fields, one phrase per field**, driven by a table
   keyed by manifest field name: `other: true` → "another", `controller: you` →
   "you control", `controller: opponent` → "an opponent controls" / "target
   opponent", `types`/`subtypes` → the type words, `notTypes` → "non<type>",
   `state: [tapped]` → "tapped", `stats` → "with power 2 or less", `quantity` →
   "up to N" / "each" / "all", `mode: target` → "target", `of: any` in target
   mode → "any target". A field that has no row in the table makes the render
   fail. It never renders as blank, so a new manifest field cannot slip through
   silently.
2. **Extract the same inventory from the oracle text**: numbers, "another" and
   "other", the controller phrases, type and subtype words (from the manifest's
   tables), "non-" prefixes, tapped/untapped, P/T and mana-value comparisons,
   "up to", "each", "target", "any target". Reminder text is ignored.
3. **Hard mismatch** if a qualifier appears on one side only: "another target
   creature" with no `other: true` fails, and so does `other: true` on "target
   creature". The existing hard rule (a dropped number or restriction) is
   kept, and "another" and "other than" join `RESTRICTION_PHRASES` for the v0.5
   path too.
4. **Soft divergence** (review note only): content words missing from the render,
   as today.

The inventory is compared per sentence where the card's abilities map
one-to-one to oracle sentences, and per card otherwise. Per-card comparison is
weaker: "another" in sentence 1 could be satisfied by `other` in ability 2.
Accepted cards that needed the per-card fallback are always sampled (§6).

The round-trip will have false positives (rejecting a correct translation) as
well as false negatives. False positives cost one more Perchance run, while a
false negative ships a wrong card, so the tie-breaks favour rejection.

## 5. Caching (C1)

- **The store is the cache.** Accepted translations are keyed by
  `oracleTextSha256` (plus the DSL version, 0.6). A card whose text hash matches
  an accepted file is not re-queued. A text change makes the file stale, and the
  card is queued again. This is the same rule as the LLM stage's cache key
  (`sha256(oracle_text ␀ schema_version ␀ prompt_version ␀ model)`). The
  intake uses the text hash for identity and keeps prompt version and model as
  provenance, because a translation from an older prompt is still a valid
  translation of unchanged text.
- **Verdicts are not cached.** Each one is a pure function of (file, oracle data,
  schema, manifest), and the oracle checks 2,000 cards in about 0.2 s. Re-running the
  whole intake on every invocation is cheaper than maintaining cache
  invalidation, and a re-pin re-judges everything automatically. This departs
  from the ruling's "caching keyed by oracle-text hash" for verdicts; the hash
  keys the store, not the verdict.
- **Failures are never stored as accepted.** Rejected files stay in
  `data/translations/v06/` with their status in `output/v06/intake.json`, so the
  reviewer can see what Perchance got wrong. They are never copied to
  `output/v06/cards/`.
- Nothing in the intake imports network code. `test_offline_guard.py` is extended to
  the new module.

## 6. How the reviewer samples accepted translations

Each intake run that accepts new cards writes `output/v06/sample-<batch>.md`.
For every sampled card it shows the oracle text, the rendered DSL (§4) and the
JSON side by side. The reviewer replies with `ok` or `bad <oracleId>: <why>`,
and the user commits the reply as `reviews/v06-<batch>.json`.

- **Always sampled:** the first accepted card for each new (ability kind, node,
  target word) shape; every card with a soft round-trip divergence; every card
  that needed the per-card round-trip fallback; every card from a new
  `promptVersion`.
- **Random share:** of the rest, `max(10, ceil(sqrt(n)))` cards, seeded by the
  batch id so the sample is reproducible.
- **Escalation:** one `bad` doubles the random share for that prompt version on
  the next batch. Two `bad`s in a batch suspend acceptance for that prompt
  version until the prompt changes: its files stay `accepted-pending-review`
  and are not written to `output/v06/cards/`.
- A `bad` card becomes `rejected-by-review` with the reviewer's reason and goes
  back to the queue. If the reason shows that a mechanical check should have
  caught it, the fix is a new round-trip rule with a test, not a per-card
  exception.

### 6.1 Perchance pre-screen (optional)

So the reviewer need not read every sampled card, Perchance can flag what each
translation dropped (`tools/perchance_roundtrip.py`):

1. `python tools/perchance_roundtrip.py make --batch <id>` writes
   `output/v06/perchance-<id>.txt`: a fixed instruction header, then for each
   accepted card its id, cleaned oracle text and the English render (§4).
   Paste it into Perchance. It answers one line per card: `<id> | none` or
   `<id> | <every difference, at most 40 words>`.
2. `python tools/perchance_roundtrip.py read --batch <id> <response.txt>`
   rewrites `output/v06/sample-<id>.md`: flagged cards first, then an audit of
   5 unflagged cards (the 5 with the smallest `sha256(batch, id)`, so the pick
   is reproducible and does not move when an unrelated card is flagged). A card
   is unflagged only when exactly one well-formed `none` line names it, so a
   missing, duplicate or malformed line counts as flagged. `none` may be written
   with surrounding backticks, a leading bullet (`-`, `*`, `•`) and one trailing
   period (`- <id> | none.` passes); nothing else is tolerated (`none, but …` is flagged). Lines for ids not in
   the batch are listed and ignored.

The pre-screen only decides what is read. It never changes a status, the batch
report or the store, and the hard round-trip gate of §4 is unchanged.

`read` replaces the sample file intake wrote. Cards intake always samples for a
**new shape** or a **soft divergence** stay in the read list whatever Perchance
answers, under "Kept by intake" and marked with that reason; they are not audit
candidates. "New prompt version" does not keep a card (every card of a first
batch has it; the audit covers that risk).

## 7. Statuses

| Status | Meaning | Card shipped? |
|--------|---------|---------------|
| `accepted` | passed input, schema, semantic, oracle and round-trip | yes (v0.6 lane) |
| `failed-validation` (`input`, `stale`, `schema`, `semantic`) | the file is not a loadable v0.6 card of this oracle text | no |
| `unsupported(<cause>)` | well-formed; the manifest says the engine can't run it | no |
| `round-trip-mismatch` | loadable, but it does not say what the oracle text says | no |
| `translator-unparseable` | Perchance declined | no |
| `rejected-by-review` / `accepted-pending-review` | human sampling (§6) | no |
| `overridden` | `overrides/<oracleId>.json` exists (§8) | no (the override ships) |

The ruling lists four statuses; the last three rows are proposed additions. `stale` is kept as a sub-reason of
`failed-validation` rather than a fifth top-level status, but it is counted
separately, because a burst of stale files after an oracle refresh is expected
and is not a quality signal.

## 8. What stays hand-written (overrides)

`overrides/<oracleId>.json` keeps outranking every automated source, the intake
included. Overrides still pass the same gates (schema, oracle and round-trip,
the last as a review note). The intake ignores a translation file for an
oracleId that has an override, and says so in its row. Overrides stay
hand-written for:

- **Canonical identifiers the translator cannot know**, such as
  `controls.selector.definition` naming a specific card (Lingering Anthem's
  `grizzly`).
- **Cards the round-trip cannot judge**, where the oracle wording and the DSL
  legitimately differ (rules-text shorthand, reminder-dependent keywords). These
  get an override with `_overrideReason`, never a round-trip exception.
- **Persistent rejections**: a card that fails the same check across two
  prompt versions is a candidate for a hand override or a missing-node entry,
  not a third run.

## 9. Relation to the existing LLM stage

`mtg_compiler/llm.py` is the in-pipeline residue stage: an offline stub behind
an `api_fn` that defaults to none, with a content-hash cache and failures never
cached. The intake fills the same slot without a call. Accepted translations are
the cache, and the model runs outside the repo.

- **Phase 1 (this design):** a separate lane. The intake writes
  `output/v06/` only. `output/` (v0.5, C5 byte-stable) is untouched, and CI adds
  the intake output to the byte-stability step.
- **Phase 2 (when the live target moves to v0.6):** stage 4 of the pipeline
  reads the accepted store by `oracleTextSha256` in place of the stub. The order
  becomes overrides → patterns → accepted translation → unparseable. The stub's
  `api_fn` path is retired rather than wired to Perchance, so the
  compiler never gains a network path. The patterns must emit v0.6 first; that is a
  separate ruling.

Alternative considered: feed Perchance output through `translate_with_llm` as a
file-backed `api_fn`. Rejected, because it would make an external file look like a
model call and blur the C1 boundary. It would also make the cache key depend on
prompt version and model, which re-queues cards whose text never changed.

## 10. Open questions for the reviewer

1. Should `accepted` also require the engine's `check-card` on the same file? The
   oracle is the engine's reference, but its cross-check against the loader on
   our corpus is still pending (report, commit 2).
2. Should F1 block the first intake batch, or is a batch without activated
   abilities useful in the meantime?
3. Sample size `max(10, ceil(sqrt(n)))`: is it right for your time budget?
