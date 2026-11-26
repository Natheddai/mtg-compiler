# Design note — prompt construction, caching, validation stages

## Prompt construction (`mtg_compiler/llm.py`)

The LLM is a last-resort stage for residue the pattern library cannot cover.
Keeping it offline and deterministic matters more than squeezing recall:

- **Content:** card name + full normalised oracle text, the schema's effect
  and trigger excerpts (capped at ~3000 chars so the prompt hash stays
  stable), and three few-shot pairs (draw spell, destroy spell, ETB-draw
  trigger) copied from engine fixtures. The prompt ends with
  `Respond with JSON only.`
- **Closed vocabulary instruction:** `Use EXACTLY the closed vocabularies …
  Never invent a node. If no schema node expresses the text, return
  {"unparseable": true, ...}`. This turns hallucinations into explicit
  residue instead of plausible-but-wrong DSL.
- **Temperature 0** is enforced at the call site (`api_fn(prompt,
  temperature=0)`); providers that ignore it still hit the cache, so a
  re-run with identical inputs never re-rolls.
- **Why few-shots, not full schema:** the full schema (~16 KB) is stable
  but verbose; the excerpt plus fixtures teaches shape (spellBody vs
  triggered ability) while the hash pins the exact schema version through
  the cache key. Full-schema prompts are reproducible from `build_prompt`
  if a future model needs them — bump `PROMPT_VERSION` when changing it.

## Caching

- Key: `sha256(oracle_text ␀ schema_version ␀ prompt_version ␀ model)`.
  Any input drift (reprint text change, schema bump, prompt edit, model
  swap) is a different key — never a silent reuse.
- Layout: `<cache_dir>/<key>.json` holding `{key, oracle_text,
  schema_version, prompt_version, model, result}`. Writes go through
  `<key>.tmp` + atomic replace.
- **Cache hit makes no API call** (proven by `test_llm_cache_no_api_call_on_hit`
  with a counting stub that raises on invocation). This is what makes the
  second run zero-LLM-call: `test_second_run_makes_zero_llm_calls`.
- **Failures are never cached as successes:** malformed JSON, prose
  wrappers, hallucinated shapes (`unrecognised LLM shape`), provider
  exceptions and explicit `{"unparseable": true}` all return `None` without
  writing. A poisoned entry cannot wedge the golden set.
- **Network discipline:** `translate_with_llm()` defaults to `api_fn=None`
  (no model, no network). Validation, tests and the default `compile` path
  therefore cannot touch the network; only an explicitly injected `api_fn`
  (the `--llm-stub` deterministic double, or a future reviewed adapter)
  performs a call.

## Validation stages (`validate.py`, `render.py`, `engine_check.py`)

1. **JSON Schema (shape).** Normative files `schema/card-dsl.v0.1.json`
   (frozen) through `schema/card-dsl.v0.5.json` (live), draft 2020-12. Uses
   `jsonschema` when installed, else a hand-written fallback covering
   every constraint this compiler can emit per contract version (closed
   enums, `additionalProperties: false`, `minItems`, numeric ranges,
   mana-brace regex). Either path returns human-readable `path: message`
   errors. Anything failing here is `failed-validation` — blocked from play.
2. **Semantic checks (meaning).** Beyond shape: spell `targets:none` must
   not harbour targeted effects; `tap` costs need a permanent host;
   mana amounts must parse; creatures need integer P/T; `interveningIf`
   needs a permanent. Clear messages (`unpayable mana cost …`) so authors
   can fix inputs rather than guess.
3. **Round-trip (divergence flag, not a gate).** `render.py` renders the DSL
   back to plain English and compares normalised content words, digits and
   markers (`each opponent`, `choose one`, `instead`, `kicker`) against the
   oracle text. Missing content flags `round-trip review:` on the card's
   reasons without changing its status — recall-oriented on purpose: a
   dropped word is always worth a human look, extra filler never is.
4. **Engine check (support).** `engine_check.py` loads the capabilities
   manifest for the target engine and applies the loader rules from the
   compiler handoff (single-effect spells/triggers; draw/gainLife to you
   only; self-scoped events; tap→addMana only; static durations per the
   manifest; replacement hook per replacesEvents/insteadNodes (engines
   predating the hook lack both manifest keys: unsupported, never a false
   pass); legacy `pump` spelling normalized to modifyPT, symmetric-only;
   ward single mana amount;
   spell targets agreeing with the effect target, with schema-const pairs
   like destroyAll/eachCreature exempt from selection; faces/modes
   unsupported). Output mirrors headless `check-card`:
   exit 0 pass / 2 unsupported + reasons / 1 fail. Reasons name the node
   (`effect node 'damage' not implemented …`) so schema vs engine work is
   trivially separable in the missing-nodes report.

## Staged v0.2 drafts

`draft_patterns.py` (with `test_drafts.py`) stages proposals for the five
missing-node constructs with no schema shape and no engine support — tap,
fight, kicker, variable X, protection — as data plus builders, each linked
to its `missingConstruct` key with a proposed node shape, schema delta,
and open questions. (destroyAll + commander-gating were staged the same
way as D06/D07, then graduated to P025/P026 in the 0.2 fold-in;
dies→exile replacement graduated straight to P027 in the 0.2.13 fold-in.) The file
is deliberately unreachable from the pipeline (a test proves it), and the
0.1/0.2 version-gating in `patterns.py` keeps the golden set green on both
contracts.

## Why this order

Normalise → keywords → patterns → LLM → validate → engine check means the
cheapest deterministic stage wins, the networked stage runs only on true
residue, and no invalid or unsupported card ever ships silently. Overrides
sit above all of it because a human correction must beat any automation —
but still below validation, so a stale override fails loudly instead of
shipping a bad card.

## Pipeline stages (first stage that fully succeeds wins)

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

## Recogniser rules and blocked-on-purpose lists

Working rules a future slice must obey when touching any recogniser, ranking or oracle-reading code — moved here from `HANDOFF.md` (they were never state; they don't go stale with the next re-pin the way a version number does). Verbatim from the old `HANDOFF.md`, item numbers dropped only.

**Done, for reference:** oracle data (`data/oracle/corpus-oracle.json`, `corpus-oracle.sha256`, `precon-oracle.json`), the `corpus` and `corpus-combined` subcommands with `output/corpus/` (in the CI byte-stability step), the unlock ranking (`output/v06/unlock-ranking.md`).

**Ranking recognisers (0.3.5).** `equip {mana}` and the host statics (`equipped creature gets +N/+N`, `has <kw> [and <kw>]`) are read from the manifest (`abilityKinds.keyword`, `staticNodes.<node>.hostAffected`). Equip variants (`equip Dwarf {1}`, non-mana equip costs) stay blocked (the `equipped creature` triggers are 0.3.8, item 4a). Also read: `sacrifice ~` as an activated cost, and "add one mana of any color" (`orColors`, all five colours). 0.3.6 (ruling f528649): `pay N life` is read from `costsImplemented`/`costs.kinds.payLife`; "this Equipment/Aura" is normalised to `~` by `oracle_clean`; `types_ok` and the ranking read `v06.unimplementedSubtypes` (Aura, Saga, ... blocked on an Enchantment) and require exactly one card type (the oracle's rule; Ancient Den, an Artifact Land, was wrongly counted covered at 0.3.5). Still blocked on purpose: `~ enters tapped` (the engine has no enters-tapped replacement yet, slice C; C3/C4). (`unimplementedSubtypes` moved to `v06` in 0.3.7, as our oracle already read it.)

**Watcher and combat triggers (0.3.7, 0.3.8).** The oracle reads `v06.watcherSource`, `trigger.combat`, `trigger.recipient` (position `damageRecipient`, the only line of oracle code E2 needed; everything else is manifest data). Coverage, ranking and round-trip recognise: "whenever [equipped creature | another|a [nontoken] [legendary] <type or subtype> [you control | an opponent controls] | one or more [other] ... ] dies / enters / leaves / attacks / deals combat damage [to a player | an opponent]", "whenever ~ deals combat damage [to a player | an opponent]" and "whenever ~ enters or attacks" (two abilities; the round-trip pairs the one line with both). Each field is gated on `watcherSource.fields`, its position and its value. Blocked on purpose: `with <keyword>` (no keyword field; named `trigger:watcher keyword`), a recipient that no `damageRecipient` word spells, "one or more <subtype>s" when `mtg_compiler/plurals.py` cannot spell the plural (named `trigger:watcher subtypes plural`), a host that is not dies/attacks/combat damage. Worked example 5 in `PERCHANCE_JOB.md` is a fictional card in `tests/fixtures/oracle_job_watcher.json`.

**Short-name self-references (ruling 2026-11-25).** `substitute_tilde(text, name, legendary)` also replaces the part of a legendary card's name before the comma ("Dwalin"), case-sensitively, not inside double quotes, not as part of a longer word and not before a capitalised word (read as another card's name). A non-legendary comma name stays literal. Not covered: legendary names whose short form has no comma (Dáin Ironfoot, Dáin of the Ancient Halls).

**Subtype plurals (ruling 2026-11-25).** `mtg_compiler/plurals.py`: "+s" where the ending is safe, an explicit `IRREGULAR` list (every key a manifest subtype, each tested), nothing else. The round-trip renders only the table's plural and the batch parser accepts only it ("Dwarfs" is not recognised). A subtype with no plural is the named blocker `trigger:watcher subtypes plural`; add it to `IRREGULAR` with a test, never guess.

### Module notes (moved from README)

- `patterns.py`: P001–P027 and missing detectors M01–M15; each pattern is
  data with tests. P025/P026/P027 match the 0.2+ contract only; P015/P018/
  M05/M14 carry version-conditional shapes so the 0.1 contract reproduces
  byte-identically.
- `version.py`: the stamp is derived from the loaded schema's `$id`
  (`schema_version_for`); v0.1 files accept only 0.1.x stamps.
- `draft_patterns.py`: D01a/D01b (X), D02 (kicker), D03 (protection),
  D04a/D04b (fight), D05 (tap) stay parked under C7.
