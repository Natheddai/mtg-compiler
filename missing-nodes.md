# DSL v0.6 wish list (schema-class blockers)

Hand-collected from the corpus template ranking (`output/corpus/templates.md`, classes in
`data/blocker_classes.json`) at HEAD after `91cc44b`. Every row is class `schema`: the v0.5 schema has
no node, so the compiler emits `unparseable` (C2) and proposes the shape below. The generated
per-construct list is `output/missing-nodes.md`; this file is the ranked, per-sentence view.
Proposed shapes are the compiler's suggestion, not a contract; the engine decides.

"cards" = distinct corpus cards with at least one sentence in the family. "unlocked alone" = cards
whose *only* unparseable sentences are in the family (what the node fixes by itself; most cards
need more than one family). Counts cover the top-40 templates only.

| # | family | cards | unlocked alone | proposed node shape |
|---|---|---|---|---|
| 1 | **attach (equip / aura)** — `equip {M}` (43), `equipped creature gets/has …` (10 + 2+2+2+2), `equip legendary creature {M}` (3), `when this equipment enters, attach it to target creature you control` (2), `enchant creature` (2) | 47 | 5 | effect `{node: attach, target: targetCreature}`; activated ability `{costs:[{cost: mana, amount}], effects:[attach]}` with a sorcery-speed restriction; teamTarget `equippedCreature`; a `legendary` filter on the attach target for the 3-card variant; `enchant` keyword `{keyword: enchant, params:{what}}`. The 0.2.18 manifest also lacks `attach`, so the engine needs it too. |
| 2 | **enters tapped (+ conditions)** — `this land enters tapped` (5), `… unless you control two or more basic lands` (2), `… unless you have two or more opponents` (2), `if you don't, this land enters tapped` (2) | 11 | 2 | replacement `{replaces: {event: entersBattlefield, scope: self}, instead: {node: enterTapped}}`; conditions `{condition: controlsCount, filter: basicLand, atLeast: 2}`, `{condition: opponentCount, atLeast: 2}`; `payLife` cost (reserved in v0.5) for the pay-or-tapped lands |
| 3 | **addMana variants** — `{T}: add {M} or {M}` (5), `any color` (4), `any color in your commander's color identity` (4), mana persistence (2) | 15 | 2 | `addMana.color` becomes `colors: [..]` with `choice: true`, or `color: any`; `color: commanderIdentity`; `{node: addMana, ..., persist: untilEndOfTurn}` |
| 4 | **cost nodes** — additional cost `discard a card` (4), `sacrifice this land` (2) | 6 | 2 | cost `{cost: discard, what: card}`, `{cost: sacrifice, what: self\|<object>}` (both reserved, not defined, in v0.5); spell-level `additionalCosts: [cost]` |
| 5 | **ability restrictions** — `activate only as a sorcery` (2), `this ability triggers only once each turn` (2) | 4 | 0 | activatedAbility `timing: sorcery`; triggeredAbility `limit: {perTurn: 1}` |
| 6 | **spellTarget `targetPermanent`** — `destroy target permanent` (2: Beast Within, Generous Gift) | 2 | 0 | add `targetPermanent` to `spellTarget` (effect target already has it; `validate` rejects `targets: none` with a permanent effect). Both cards also need a "its controller creates a token" effect |
| 7 | **cost reduction static** — `dragon spells you cast cost {M} less` (2) | 2 | 2 | static `{static: costReduction, filter: {subtype: Dragon}, amount: 1}` |
| 8 | **subtype filter on team targets** — `other dwarves you control get +N/+N` (2) | 2 | 0 | teamTarget object `{scope: otherCreaturesYouControl, subtype: Dwarf}` |
| 9 | **scry** (2) | 2 | 0 | effect `{node: scry, count, target: you}` |
| 10 | **grant keyword as effect** — `that token gains haste` (2) | 2 | 0 | effect `{node: grantKeyword, keyword, target: <ref to created token>, duration}` |
| 11 | **activated pump** — `{M}: this creature gets +N/+N until end of turn` (2) | 2 | 0 | effect `{node: pump, power, toughness, target: self, duration: untilEndOfTurn}` (`pump` exists only under `staticAbility.static`) |

## Not collected
- `?` rows (e.g. `storied`, `you may choose new targets for the copy`, `{T}: add {M}{M}`) are unverified, not schema gaps.
- `choose one —` is parser-class (schema has `modalModes`); neither affected card (Return to Nature, You Look Upon the Tarrasque) has every option covered, so it stays unparseable (C4).
