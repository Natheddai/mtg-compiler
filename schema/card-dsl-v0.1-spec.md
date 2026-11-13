# Card DSL v0.1 — short spec

Contract for cards consumed by the MTG engine. Normative shape: `schema/card-dsl.v0.1.json`
(JSON Schema, draft 2020-12). This text explains intent, versioning, and the loader
contract. Where they disagree, the JSON Schema wins on shape; this spec wins on process.

## 1. Versioning

- Files declare `schemaVersion: "0.1"` (`MAJOR.MINOR`, optional `.PATCH` for clarifications).
- An engine supports one DSL version (here: 0.1). It loads a file iff
  `file.MAJOR == supported.MAJOR && file.MINOR <= supported.MINOR`; otherwise it
  rejects the whole file with a reason. Patch numbers are ignored.
- New nodes, targets, conditions, costs, steps or layouts arrive as MINOR bumps
  (backward compatible: old files keep loading). Removals or meaning changes are
  MAJOR bumps. `additionalProperties: false` throughout, so typos fail loudly.

## 2. Card anatomy

A card has an engine-local `id` (decks/logs/tests key on it), a stable `oracleId`,
`manaCost` (`{1}{B}` braces notation; absent = no cost), `supertypes`,
`types` (min 1), `subtypes`, `colorIdentity`, `power`/`toughness`/`loyalty`,
optional `text` (reminder text, informational only) and `entersTapped`,
`keywords`, an `abilities` list, and — for instants/sorceries — a `spell` body.
Multi-face cards set `layout` (`split`, `dfc`, `adventure`, `mdfc`) plus `faces`;
modal spells set `modes` (`choose` N of `options`, each with `label`, optional
`targets`, `effects`). Faces and modes are fully specified by the schema but
**unsupported by Phase 1–2 engines** (loader marks such cards unsupported, §6).

## 3. Abilities

| kind | shape | notes |
|---|---|---|
| `static` | `static` (v0.1: `pump` only), `target` team, `power`/`toughness`, `duration` | e.g. anthem: pump otherCreaturesYouControl +1/+1, indefinite |
| `activated` | `costs[]`, `effects[]` | e.g. land mana ability: costs [tap], effects [addMana] |
| `triggered` | `trigger` (on + scope), optional `interveningIf`, optional `delayUntil`, `effects[]` | intervening-if checked at trigger, placement and resolution |
| `ward` | `costs[]` | added to the cost of targeting spells/abilities (601) |

`interveningIf` (v0.1): `{condition: controls, permanent: <id>}` only.
`delayUntil` (v0.1): `upkeep` | `endStep` only — resolving queues a delayed trigger.

## 4. Effect vocabulary (closed)

| node | params | Phase 1–2 |
|---|---|---|
| `draw` | target player, count ≥ 1 | ✅ |
| `destroy` | target object | ✅ (`targetCreature`) |
| `counter` | target spell | ✅ |
| `gainLife` | target player, amount ≥ 0 | ✅ |
| `addMana` | color, amount ≥ 1, target player | ✅ (tap-cost land abilities only; maps to the mana-ability path) |
| `damage` | target any, amount ≥ 1 | ❌ defined, not wired to spells |
| `loseLife` | target player, amount ≥ 0 | ❌ defined, not wired |
| `createToken` | name, P/T, types/subtypes/keywords?, count?, target player? | ❌ defined, not wired |
| `addCounters` | kind `p1p1`/`poison`, count, target any | ❌ defined, not wired |
| `moveZone` | target object, destination | ❌ defined, not wired (zone moves are engine-internal facts) |

Also enforced: single-effect triggers/spells only (lists with >1 effect → unsupported);
spell targets `none` | `targetCreature` | `targetSpell` only; activated abilities beyond
tap→addMana → unsupported. Anything marked ❌ (or any unknown node/target/condition/
cost/keyword/step) makes the card **unsupported with a reason** — never a crash and
never a silent no-op. New behavior lands only as named schema nodes; there is no
per-card code in the engine.

## 5. Targets, costs, durations

- Player targets: `you` (= controller), `targetPlayer`, `targetOpponent`, `eachOpponent`, `eachPlayer`.
- Object targets: `self`, `targetCreature`, `targetPermanent`, `eachCreature`.
- Costs: `tap`, `mana` (+amount). Reserved: sacrifice, discard, payLife, exile.
- Durations: `indefinite`, `untilEndOfTurn`. Steps (delay): `upkeep`, `endStep`.
- Conditions: `controls` (+permanent id). Reserved: lifeTotal, handSize, ...

## 6. Loader contract

1. Parse file → check version (§1) → per card, validate shape, then map to engine state.
2. Supported cards map fully to engine primitives (kinds, costs, single effects,
   trigger events, ward, pump-static, tap→addMana). Everything else records an
   `UnsupportedReason` naming the node (e.g. `effect node 'damage' not implemented
   in Phase 2`, `layout 'adventure' not implemented in Phase 2`).
3. Unsupported cards load fine but cannot be cast (rejection carries the reason) and
   contribute no abilities — the failure is always visible, never silent.
4. The engine exposes a capabilities manifest (JSON: engine version, DSL version,
   implemented nodes/triggers/keywords/...) for compilers, and a headless
   `check-card <file>` smoke command (pass | fail | unsupported + reason).

## 7. Changelog

- 0.1: initial contract. Effect nodes: draw, destroy, damage, gainLife, loseLife,
  counter, addMana, createToken, addCounters, moveZone. Triggers: 8 events.
  Costs: tap, mana. Static: pump. Layouts/modes specified, unsupported by engines.
