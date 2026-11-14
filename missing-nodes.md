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

| 12 | **cycling** (`?`) — `cycling {M}` (11 precon cards, 0 own) | 11 | ? | not classified: an activated ability usable from hand with a `discard self` cost and a draw effect; needs the discard cost (family 4) plus a "from hand" zone on `activatedAbility` |
| 13 | **enters tapped, any subject** (`?`) — `this artifact enters tapped` (7 precon) | 7 | ? | family 2 names only "this land"; the same replacement node with a subject field would cover artifacts. Not classified until the engine's shape for family 2 is known |

Added by the precon measurement (unclassified rows above are `?`, not guesses). Also seen: `{T}: add {M}{M}` (15 precon cards: 6 same-colour such as `{C}{C}`, which `addMana` can express, and 9 mixed such as `{R}{G}`, which needs family 3), `{M}, {T}: add {M}{M}` (6, family 3 with an extra mana cost), bounce lands "return a land you control to its owner's hand" (4, `?`), and `it can't be regenerated` (4, `?`).

## Not collected
- `?` rows (e.g. `storied`, `you may choose new targets for the copy`, `{T}: add {M}{M}`) are unverified, not schema gaps.
- `choose one —` is parser-class (schema has `modalModes`); neither affected card (Return to Nature, You Look Upon the Tarrasque) has every option covered, so it stays unparseable (C4).

## v0.6 combined-unlock measurement

Greedy simulation, measurement only (no schema or pattern change). Reproduce:
`python tools/v06_measure.py --corpus own --write missing-nodes.md` (inputs: `data/v06_families.json`, the corpus oracle, 0.2.18 manifest).

**"Assume family N parses" means exactly this:** every sentence whose template (see `output/corpus/templates.md`
for the normalisation) is listed in family N counts as covered. Nothing else changes. A card is *fully parseable*
when it is unparseable today and **all** its sentence templates are covered by families 1..N. It does **not** mean
the card compiles: validation, the round-trip check and the engine manifest are not simulated (the manifest has
no `attach` today). Cards with any sentence in no family, including every `?` row (`storied`, `{T}: add {M}{M}`,
`you may choose new targets for the copy`), stay unparseable: they are excluded, not assumed.

Reading it: the wish list as written is a floor (17 cards). The ceiling-ish *wide* variant (same-shape long-tail
sentences for families 1-3 by regex) gives 34. Equip is the big lever only when the long tail of equip variants
is in scope (5 -> 20 cards from family 1).

<!-- v06-measure:own:begin -->

Corpus `own`: 209 cards are unparseable today. Greedy order = family numbers above. Cumulative = cards whose every sentence template is covered by families 1..N. Per-deck columns can sum to more than the total (a card can be in several decks).

**Strict**: only the templates listed in `data/v06_families.json` count as covered (a floor).

| + family | cumulative cards | dain | frodo | vrondiss | new |
|---|---|---|---|---|---|
| 1. attach (equip / aura) | 5 | 0 | 5 | 0 | +5 |
| 2. enters tapped (+ conditions) | 7 | 1 | 5 | 1 | +2 |
| 3. addMana variants | 11 | 3 | 5 | 4 | +4 |
| 4. cost nodes (discard / sacrifice) | 15 | 3 | 5 | 8 | +4 |
| 5. ability restrictions | 15 | 3 | 5 | 8 | +0 |
| 6. spellTarget targetPermanent | 15 | 3 | 5 | 8 | +0 |
| 7. cost reduction static | 17 | 3 | 5 | 10 | +2 |
| 8. subtype filter on team targets | 17 | 3 | 5 | 10 | +0 |
| 9. scry | 17 | 3 | 5 | 10 | +0 |
| 10. grant keyword as effect | 17 | 3 | 5 | 10 | +0 |
| 11. activated pump | 17 | 3 | 5 | 10 | +0 |

**Wide**: families 1-3 also cover same-shape long-tail sentences by regex (`wide` field in the same file: other equip/equipped-creature lines without quoted abilities, other enters-tapped-unless lines, other `{T}: add` lines); the rest stay strict.

| + family | cumulative cards | dain | frodo | vrondiss | new |
|---|---|---|---|---|---|
| 1. attach (equip / aura) | 20 | 9 | 18 | 2 | +20 |
| 2. enters tapped (+ conditions) | 22 | 10 | 18 | 3 | +2 |
| 3. addMana variants | 28 | 13 | 18 | 7 | +6 |
| 4. cost nodes (discard / sacrifice) | 32 | 13 | 18 | 11 | +4 |
| 5. ability restrictions | 32 | 13 | 18 | 11 | +0 |
| 6. spellTarget targetPermanent | 32 | 13 | 18 | 11 | +0 |
| 7. cost reduction static | 34 | 13 | 18 | 13 | +2 |
| 8. subtype filter on team targets | 34 | 13 | 18 | 13 | +0 |
| 9. scry | 34 | 13 | 18 | 13 | +0 |
| 10. grant keyword as effect | 34 | 13 | 18 | 13 | +0 |
| 11. activated pump | 34 | 13 | 18 | 13 | +0 |

Strict: 192 of 209 cards keep at least one sentence outside every listed template (long tail, `?` rows, layouts) and cannot become parseable from this list.

<!-- v06-measure:own:end -->

### Precon corpus (11 decks, breadth check)

Same method and families, run on `data/decks-precon` (`python tools/v06_measure.py --corpus precon --write missing-nodes.md`).

<!-- v06-measure:precon:begin -->

Corpus `precon`: 637 cards are unparseable today. Greedy order = family numbers above. Cumulative = cards whose every sentence template is covered by families 1..N. Per-deck columns can sum to more than the total (a card can be in several decks).

**Strict**: only the templates listed in `data/v06_families.json` count as covered (a floor).

| + family | cumulative cards | animated-army | built-from-scratch | chishiro | draconic-rage | elven-council | forged-in-stone | mirror-mastery | peer-through-time | planar-portal | reap-the-tides | sworn-to-darkness | new |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1. attach (equip / aura) | 2 | 0 | 0 | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | +2 |
| 2. enters tapped (+ conditions) | 5 | 2 | 0 | 2 | 1 | 0 | 1 | 0 | 0 | 1 | 0 | 0 | +3 |
| 3. addMana variants | 10 | 4 | 0 | 4 | 3 | 4 | 1 | 1 | 0 | 3 | 3 | 0 | +5 |
| 4. cost nodes (discard / sacrifice) | 10 | 4 | 0 | 4 | 3 | 4 | 1 | 1 | 0 | 3 | 3 | 0 | +0 |
| 5. ability restrictions | 10 | 4 | 0 | 4 | 3 | 4 | 1 | 1 | 0 | 3 | 3 | 0 | +0 |
| 6. spellTarget targetPermanent | 10 | 4 | 0 | 4 | 3 | 4 | 1 | 1 | 0 | 3 | 3 | 0 | +0 |
| 7. cost reduction static | 12 | 4 | 0 | 4 | 5 | 4 | 1 | 1 | 0 | 3 | 3 | 0 | +2 |
| 8. subtype filter on team targets | 12 | 4 | 0 | 4 | 5 | 4 | 1 | 1 | 0 | 3 | 3 | 0 | +0 |
| 9. scry | 13 | 4 | 0 | 4 | 5 | 5 | 1 | 1 | 0 | 3 | 3 | 0 | +1 |
| 10. grant keyword as effect | 13 | 4 | 0 | 4 | 5 | 5 | 1 | 1 | 0 | 3 | 3 | 0 | +0 |
| 11. activated pump | 14 | 4 | 0 | 4 | 5 | 5 | 1 | 1 | 0 | 3 | 3 | 1 | +1 |

**Wide**: families 1-3 also cover same-shape long-tail sentences by regex (`wide` field in the same file: other equip/equipped-creature lines without quoted abilities, other enters-tapped-unless lines, other `{T}: add` lines); the rest stay strict.

| + family | cumulative cards | animated-army | built-from-scratch | chishiro | draconic-rage | elven-council | forged-in-stone | mirror-mastery | peer-through-time | planar-portal | reap-the-tides | sworn-to-darkness | new |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1. attach (equip / aura) | 7 | 0 | 1 | 4 | 0 | 2 | 3 | 1 | 1 | 0 | 1 | 1 | +7 |
| 2. enters tapped (+ conditions) | 10 | 2 | 1 | 5 | 1 | 2 | 3 | 1 | 1 | 1 | 1 | 1 | +3 |
| 3. addMana variants | 20 | 8 | 1 | 8 | 4 | 8 | 3 | 2 | 1 | 5 | 4 | 1 | +10 |
| 4. cost nodes (discard / sacrifice) | 20 | 8 | 1 | 8 | 4 | 8 | 3 | 2 | 1 | 5 | 4 | 1 | +0 |
| 5. ability restrictions | 20 | 8 | 1 | 8 | 4 | 8 | 3 | 2 | 1 | 5 | 4 | 1 | +0 |
| 6. spellTarget targetPermanent | 20 | 8 | 1 | 8 | 4 | 8 | 3 | 2 | 1 | 5 | 4 | 1 | +0 |
| 7. cost reduction static | 22 | 8 | 1 | 8 | 6 | 8 | 3 | 2 | 1 | 5 | 4 | 1 | +2 |
| 8. subtype filter on team targets | 22 | 8 | 1 | 8 | 6 | 8 | 3 | 2 | 1 | 5 | 4 | 1 | +0 |
| 9. scry | 23 | 8 | 1 | 8 | 6 | 9 | 3 | 2 | 1 | 5 | 4 | 1 | +1 |
| 10. grant keyword as effect | 23 | 8 | 1 | 8 | 6 | 9 | 3 | 2 | 1 | 5 | 4 | 1 | +0 |
| 11. activated pump | 24 | 8 | 1 | 8 | 6 | 9 | 3 | 2 | 1 | 5 | 4 | 2 | +1 |

Strict: 623 of 637 cards keep at least one sentence outside every listed template (long tail, `?` rows, layouts) and cannot become parseable from this list.

<!-- v06-measure:precon:end -->
