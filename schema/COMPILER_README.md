# Card-compiler contract — MTG engine 0.3.0 / Card DSL 0.6

This folder is the whole interface between the engine and the card compiler.
The compiler vendors a copy, pinned by engine version, and never edits it. The
engine never reads compiler code.

Source of truth for **shape**: `card-dsl.v0.6.json` (JSON Schema, draft
2020-12; `additionalProperties: false` everywhere, so typos fail loudly).
Source of truth for **what the engine runs**: `capabilities.json`, the output
of the engine's `capabilities` command (generated from the loader's dispatch
tables, `DslVocabulary`; never hand-edited — invariant I12).

## Files

- `capabilities.json` — engine version, DSL version, Comprehensive Rules pin,
  and every implemented node/value. Emit only values listed as implemented.
  Lists ending in `DefinedNotImplemented` are schema-valid but load as
  unsupported. Since 0.2.18 the manifest also carries the loader's version,
  layout, instead-pairing, instead-target and copy-target tables (see
  "Manifest keys added in 0.2.18"): read them instead of hard-coding.
- `card-dsl.v0.1.json` … `card-dsl.v0.6.json` — every schema version. Older
  files keep loading (see rule 1).
- `schema-diff-v01-v02.json`, `-v02-v03`, `-v03-v04`, `-v04-v05` — the engine's
  machine `schema-diff` output for each step (all `versionOk: true`, all MINOR,
  0 breaking). Unchanged since 0.2.16 (no schema change in 0.2.17, 0.2.18 or 0.2.19).
- `card-dsl-v0.1-spec.md` — versioning + loader contract (schema wins on shape,
  spec wins on process). `card-dsl-v0.2-diff.md` — the v0.1→v0.2 design note.
- `cards.json` — the engine's 40-card test set (DSL 0.1, all Supported). Copy
  their shapes. `anthem_bearer` still spells the legacy `pump`; it loads as
  `modifyPT`.
- `examples/` — 30 single-card or small-set files, each with its own
  `schemaVersion`. **All 30 pass `check-card` on engine 0.2.19.** Grouped:
  - basics (0.1): `plains` (land mana ability), `murder` (kill), `divination`
    (draw), `rune_mare` (ETB trigger), `burn` (eachOpponent damage), `edict`
    (eachOpponent life loss)
  - 0.2 vocabulary: `wrath` (destroyAll), `fireball` (targetAny),
    `fiercecub` (interveningIf controlsCommander)
  - durations/layers (0.2): `ephemeral_anthem`, `moonlit_anthem`,
    `lingering_anthem`, `humility_hound`, `rancor_pup`, `moonbound_seraph`
  - replacement (0.2): `fog_shield` (damage→preventDamage), `rest_peace`
    (dies→moveZone exile), `hush_draw` (draw→skip), `reflection_draw`
    (draw→draw), `faithmender_gain` (lifeGain→gainLife flat), `spell_fog`
    (spell-position shield, untilEndOfTurn)
  - 0.3: `faithmender_double` (lifeGain→gainLife `mode: double`)
  - 0.4: `peace_watch`, `tangle_fog` (`damageScope: combat`, permanent and
    spell position)
  - 0.5: `pain_scholar` (damage→draw), `hoarder_loot` (draw→createToken,
    Hullbreacher shape)
  - copy (0.2): `clone_beast` (Clone enter-as-copy), `token_copy` (token that
    enters as a copy), `twincast_spell` (`newTargets: same`), `twincast_choose`
    (`newTargets: choose`)

## Rules the compiler must obey

1. **Version.** Every file (set or single card) declares `schemaVersion`. The
   engine loads a file iff its MAJOR.MINOR is listed in `dslAccepted`
   (`0.1`–`0.5`; a PATCH such as `0.5.9` is ignored); otherwise the whole file
   is rejected. Since 0.2.18 `0.0` is rejected (it has no schema).
   Declare the lowest version whose schema has
   every field the card uses (e.g. `mode` needs 0.3, `damageScope` 0.4,
   `createToken` as an instead node 0.5).
2. **Closed vocabularies.** Effect nodes, trigger events/scopes, costs,
   conditions, steps, durations, static effects/targets, spell and effect
   targets, instead nodes, replaced events, damage scopes, keywords: use exactly
   the strings in `capabilities.json`. Anything else, or anything in a
   `…DefinedNotImplemented` list, does **not** crash: the card loads with
   `Supported=false` and a reason, and casting it is rejected with that
   reason. Never rely on silent behaviour.
3. **Engine limits** (loader-enforced; mismatches load as unsupported with a
   reason):
   - **Spells:** exactly 1 effect. Spell `targets` must agree with the effect's
     `target` (strict pairing, no inference): `destroyAll` = `targets: none` +
     `target: eachCreature`; `damage` = `targetCreature`/`targetAny` (same in
     both places), `targetPlayer`/`targetOpponent` (matching), or a fixed set
     with `targets: none`; `loseLife` = `targetPlayer`/`targetOpponent`
     (matching) or a fixed set; `createToken` = fixed player set with
     `targets: none`, `count` ≥ 1 (default 1), creature token object;
     `addCounters` = `kind: p1p1` on `targetCreature` (poison unsupported);
     `moveZone` moves `targetCreature` to hand / graveyard / exile /
     libraryTop / libraryBottom / battlefield; `copyPermanent` on
     `targetCreature` (creature spell = Clone enter-as-copy; non-creature spell
     = a token that enters as a copy; optional `except` keywords/types and
     p1p1 `plusCounters`); `copySpell` = `targets: targetSpell` + effect on
     `targetSpell` with `newTargets` from `copyNewTargets` (`same`, the
     default when absent, or `choose`; CR 707.10b).
   - **`targetAny`** = battlefield creatures + players (no planeswalker kind
     yet). Hexproof and ward protect permanents only.
   - **Triggers:** exactly 1 effect; trigger effect nodes are
     `damage`/`draw`/`gainLife`/`loseLife`; `draw`/`gainLife` to `you` only;
     `damage`/`loseLife` to fixed sets (`you`/`eachOpponent`/`eachPlayer`), no
     targeting off the stack. Self-scoped events (`entersBattlefield`, `dies`,
     `leavesBattlefield`, `attacks`, `dealsDamage`) require `scope: self`.
     `interveningIf: {condition: controlsCommander}` (no `permanent` key)
     gates queue, place and resolve.
   - **Activated:** exactly one cost, `tap`, and exactly one effect,
     `addMana` (land mana abilities).
   - **Statics:** the 9 layer nodes (`setController` L2, `changeTypes` L4,
     `changeColors` L5, `grantKeyword`/`removeKeyword`/`removeAllAbilities` L6,
     `definePT` 7a, `setPT` 7b, `modifyPT` 7c) on `otherCreaturesYouControl` /
     `creaturesYouControl` / `eachCreature`, with durations `indefinite` /
     `untilEndOfTurn` / `whileSourceRemains` / `asLongAs` (`asLongAs` requires
     `while`: `controls`+`permanent` or `controlsCommander`). Each node takes
     exactly its own params. `you`/`enchantedCreature` targets are unsupported
     (auras need attachment).
   - **Replacements** (`kind: replacement`, `replaces` + `instead` +
     `duration`): every instead node in the manifest is implemented, but only
     in the pairings `insteadPairings` lists, with only the modes it lists —
     every other combination is a named rejection. Today's table, with the
     per-node params the loader also checks:

     | `instead.node` | pairs with `replaces.event` | params |
     |---|---|---|
     | `skip` | any of the six events | none |
     | `moveZone` | `dies`, `zoneChange` | `destination` |
     | `preventDamage` | `damage` | `amount` ≥ 1 + fixed `target` from `insteadTargets` |
     | `draw` | `draw`, `damage` | `amount` ≥ 1 (no `mode`; draw doubling is not implemented) |
     | `gainLife` | `lifeGain` | `amount` ≥ 1, **or** `mode: double` with no `amount` |
     | `gainLife` | `damage` | `amount` ≥ 1 only (no `mode`) |
     | `createToken` | `draw`, `damage` | `amount` ≥ 1 + nested `token` object |

     Cross-kind edges (`damage`→draw/gainLife/token, `draw`→token) give the
     substitute to the entry's **controller**, read the already-reduced amount
     (CR 616.1c), and do nothing on a zero remainder. `replaces.damageScope`
     (`all` default, `combat`) is valid on `damage` only. Chosen-target
     instead targets (`targetPlayer`, `targetCreature`, …, i.e. anything not in
     `insteadTargets`) load unsupported.
     At spell position (instants/sorceries) `whileSourceRemains` is rejected;
     use `untilEndOfTurn`. Multiple applicable replacements are ordered by the
     affected player (`replacementOrdering: interactive-616.1`).
   - **Multi-face and modal:** a `layout` not in `layouts` (today only
     `normal`; `layoutsDefinedNotImplemented` lists adventure / dfc / mdfc /
     split), any `faces`, or any `modes` loads unsupported.
4. **Identity.** Every card needs a unique engine-local `id` and a stable
   `oracleId`; creatures need `power`/`toughness`; `text` is informational.
5. **No per-card code.** Bespoke behaviour is allowed only as a named engine
   primitive already in the schema. If the effect you want is not an
   implemented node, leave the card unsupported or ask for a schema MINOR bump.
6. **Verify with the engine.** `check-card mycard.json` → exit 0 pass / 2
   unsupported (+reason) / 1 fail. It smoke-casts or triggers the card in a
   scripted game; a card may carry a test-only `expect` block. `describe
   mycard.json` renders deterministic plain English for diffing against oracle
   text.

## Manifest keys added in 0.2.18

Each key is serialized from the loader table it names (I12), so it changes
only when the loader's behaviour does.

- **`dslAccepted`** — from `DslVersion.Accepted`. The MAJOR.MINOR values the
  loader accepts; `dsl` is the last one. Emit the lowest listed version that
  has every field the card uses.
  ```json
  "dsl": "0.6",
  "dslAccepted": ["0.1", "0.2", "0.3", "0.4", "0.5", "0.6"]
  ```
- **`layouts`** / **`layoutsDefinedNotImplemented`** — from
  `DslVocabulary.Layouts` / `DefinedLayouts`. Emit a card only if its layout
  (absent = `normal`) is in `layouts`; a value in the second list is
  schema-valid and loads unsupported.
  ```json
  "layouts": ["normal"],
  "layoutsDefinedNotImplemented": ["adventure", "dfc", "mdfc", "split"]
  ```
- **`insteadPairings`** — from `DslVocabulary.InsteadPairings`. node → replaced
  event → allowed `instead.mode` values. A (node, event) pair that is absent
  is rejected; an empty list means flat only (no `mode`). Modes are per
  event: `double` is legal for `gainLife` on `lifeGain` only.
  ```json
  "insteadPairings": {
    "skip": {"draw": [], "damage": [], "dies": [], "zoneChange": [], "lifeGain": [], "lifeLoss": []},
    "moveZone": {"dies": [], "zoneChange": []},
    "preventDamage": {"damage": []},
    "draw": {"draw": [], "damage": []},
    "gainLife": {"damage": [], "lifeGain": ["double"]},
    "createToken": {"draw": [], "damage": []}
  }
  ```
- **`insteadTargets`** — from `DslVocabulary.InsteadTargets`. The fixed
  `instead.target` words `preventDamage` accepts.
  ```json
  "insteadTargets": ["you", "self", "eachCreature", "eachOpponent", "eachPlayer"]
  ```
- **`copyNewTargets`** — from `DslVocabulary.CopyNewTargets`. The copySpell
  `newTargets` values; absent means `same`.
  ```json
  "copyNewTargets": ["same", "choose"]
  ```

## Manifest keys added in 0.2.19

Same rule as 0.2.18: each key is its loader table. **`spellTriples` is
authoritative** for what a spell effect may be; `effectTargets` is deprecated
(kept as the derived union of `spellTriples` and `activatedShapes` targets;
`targetPermanent` is no longer listed, `eachCreature` is). Read the new keys
instead of hard-coding limits.

- **`spellTriples`** — `[{node, target, targets}]`: the only spell-effect
  shapes that load. `targets` is the spell's top-level `targets`. A shape
  outside the list is unsupported even if each word is individually known;
  count/amount/kind guards still apply on top.
  ```json
  {"node": "damage", "target": "targetAny", "targets": "targetAny"}
  ```
- **`cardTypes`** — single card types that load (`["Creature","Instant","Land","Sorcery"]`);
  any multi-type set is unsupported. **`supertypes`** — `["Basic","Legendary"]`.
- **`effectsPerAbility`** — `{"activated":1,"spell":1,"trigger":1}`: effects allowed per ability.
- **`activatedShapes`** — `[{"cost":"tap","node":"addMana","target":"you"}]`: activated-ability shapes.
- **`ward`** — `{"costKinds":["mana"],"maxPerCard":1}`.

**Engine 0.3.1 (slice B1): generic activated abilities.** `activatedShapes` now covers only the mana ability (`addMana`);
every other activated ability is described by the v0.6 tables:
- `v06.activatedTargets` — node -> legal target words for a non-mana activated effect (today `addCounters`, `damage`,
  `draw`, `gainLife`, `loseLife`; the words are exactly that node's `spellTriples` targets). One effect per ability.
- `v06.abilityKinds.activated.costsImplemented` + **`implementedCostsMax`** — when `implementedCostsMax` is present, a cost
  list of 1..max costs loads if every kind is implemented and **no kind appears twice** (otherwise `Unimplemented`); when it
  is absent (ward), `implementedCosts` is the exact count. `sacrifice`/`discard` selectors are `{self:true}` (objectScope);
  `discard` may instead take `count`. A cost the object can't pay where it is (e.g. `tap` on a hand-zone ability) loads but
  can never be activated (CR 118.3).
- `timing` (`instant`/`sorcery`), `limit` (`oncePerTurn`), `zone` (`battlefield`/`hand`) and `activateIf` with `controls`
  or `controlsCommander` are implemented.

Clarifications (docs only; no engine change, 0.2.19 behaviour as shipped):
- **`activatedShapes` is the set of allowed (cost kind, node, target) triples, one
  cost per entry.** It is *not* "the cost list is exactly that one cost": today only
  `tap` + `addMana` + `you` loads, and an activated ability with a multi-cost list
  does not. Read an absent shape as unsupported.
- **`ward`** lists cost *kinds* (`costKinds`), not costs-per-ward shapes; there is
  no per-ward cost-list key in 0.2.x. Only a single `mana` ward cost loads.
- **Trigger effect targets** are not in the manifest. They are the loader's fixed sets
  stated under "Triggers" above (`draw`/`gainLife` to `you`; `damage`/`loseLife` to
  `you`/`eachOpponent`/`eachPlayer`); treat that prose as read from the loader, not
  from `effectTargets`. A v0.6 design proposes making this a manifest table.
- **`unsupportedCardKeys`** — `["faces","modes"]`: top-level keys that make a card unsupported.
- **`selfScopedTriggerEvents`** — trigger events that require `scope: "self"`.

## Engine 0.3.0 slice A2: behaviour notes (manifest and schema unchanged)

- A `mode:"target"` selector with `of:"any"` means CR 115.4's "any target": a player, or a creature (planeswalkers and battles
  do not exist in the engine yet). Outside target mode `of:"any"` means any object.
- v0.1-v0.5 files now load by lowering to v0.6; their results are unchanged (same support verdicts, definitions and reason
  texts). `check-card` therefore also prints `cause` for an unsupported card in a pre-0.6 file.
- Card subtypes and copy `except.types` are checked against their tables only in files declaring 0.6.

## Engine 0.3.0 / DSL 0.6 (slice A1): the `v06` manifest key

Manifest delta from 0.2.19: `engine` 0.3.0, `dsl` 0.6, `dslAccepted` +`0.6`, new keys `rejectionCauses`,
`triggerShapes` and **`v06`**. `schema-diff` v0.5 -> v0.6 is `versionOk: true` (`schema-diff-v05-v06.json`).
`cards.json` is unchanged. v0.1-v0.5 files load exactly as before.

A v0.6 card is accepted **iff** it passes every check below, and the manifest alone is enough to decide that.
`oracle/ManifestOracle.cs.txt` is a reference implementation that reads **only** `capabilities.json` and contains no
constraint names; the engine's loader and this oracle agree on every cell of a per-slot grid, all slot pairs and
20,000 seeded random cards (a CI test). The examples are non-normative; the manifest and the oracle are normative.

`supported(card)` walks the tables in `v06` and collects *all* failures. The card is supported iff there are none; the
reported `cause` is the lowest-ranked failure, in the order of `rejectionCauses`:
`Structure` (not the right JSON shape) < `Vocabulary` (a value outside a closed list, e.g. a subtype) < `Position`
(a selector used where its position does not allow it) < `Slot` (a field the node does not define) < `Parameter`
(a value of the wrong type or range) < `Constraint` (a data-grammar rule, below) < `Unimplemented` (well-formed and
in the schema, but the engine has no behaviour for it yet; this seventh cause is an addition).

- **Selectors** (`v06.selector.fields`, `v06.selector.shorthands`): which fields are allowed per position (`target`,
  `effectCount`, `staticCount`, `staticAffected`, `resolutionAffected`, `triggerSource`, `costObject`, `attachment`,
  `conditionObject`). Positions `resolutionAffected` and `staticCount` exist in the table but no slot hosts them yet.
- **Amounts** (`v06.amount.kinds`): `fixed` is supported; `x`, `count`, `statOf` are well-formed but `Unimplemented`.
  Each kind names its `EvaluatedAt` (parse / announce / resolve).
- **Costs, conditions, abilities, effects, statics, triggers** (`v06.costs.kinds`, `v06.conditions.kinds`, `v06.abilityKinds`,
  `v06.effects`, `v06.staticNodes`, `v06.triggerShapes`): per-kind field lists, `implemented` subsets and `maxEffects`.
  `replacement` bodies pass through unchanged until the replacement slice.
- **Subtypes** (`v06.subtypes`, `subtypeProvenance`): a closed table, checked for the card's own subtypes and for
  selector `subtypes`. Since engine 0.3.1 it is **CR 205.3, Comprehensive Rules 2026-11-06** (see `subtypeProvenance`);
  it moves with the CR pin, so treat additions as a manifest change, not a schema change. Before lookup, replace every
  character listed in `v06.subtypeNormalize` (today: U+2019 -> U+0027), so `Urza’s` and `Urza's` are the same subtype.
- **Constraints** (`v06.constraints`): data, `{id, scope: card|ability|selector, kind: implies|forbids, if:[Match],
  then:[Match]}` with `Match = {path, op: eq|ne|in|present|absent, value}`; a path supports `a.b[*]` and `[n]`.
  Evaluate with: `implies` fails when every `if` holds and some `then` does not; `forbids` fails whenever every `if`
  holds (its `then` list only states what is forbidden). `v06.causes` repeats the top-level `rejectionCauses`; `v06.manaPattern`
  is the regex a mana cost string must match.
- **Keyword expansions** (`v06.keywordExpansions`): `equip`, `enchant`, `livingWeapon`, `reconfigure` expand to the
  listed ability bodies (`$costs` is the keyword's own cost list); the expansion must itself pass the same checks.

`check-card` now adds a `cause` field to an `unsupported` result for cards the v0.6 checker rejected (absent otherwise).

Engine 0.2.19 / DSL 0.5 / Comprehensive Rules 2025-11-07. Manifest delta from
0.2.18: the `engine` string plus the eight keys above; `effectTargets` is
derived (lost `targetPermanent`, gained `eachCreature`). Loader behaviour
unchanged; one reason text changed (a listed shape with bad parameters now
says "invalid parameters"). Reason strings remain unexported.

Engine 0.2.18 / DSL 0.5 / Comprehensive Rules 2025-11-07. Manifest delta from
0.2.17: the `engine` string plus the six keys above; nothing removed or
changed. Behaviour delta: `schemaVersion` `0.0` (and negative minors) now
reject; no other loader outcome or rejection text changed.
