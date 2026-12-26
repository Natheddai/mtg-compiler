# Perchance translation job: oracle text → Card DSL v0.6-style card (the intake stamps the manifest's `dsl`)

<!-- Steps for the user (batch 01; use 02, 03… for later batches):
1. Paste this whole file into Perchance, then paste output/v06/batch-01-cards.txt after the line "CARD LIST".
2. Save the whole answer as answer.txt.
3. `python -m mtg_compiler.cli intake-split --text answer.txt --out data/translations/v06/01`
4. `python -m mtg_compiler.cli intake --in data/translations/v06/01 --batch 01`
5. `python tools/perchance_roundtrip.py make --batch 01`, then paste output/v06/perchance-01.txt into a new Perchance chat.
6. Save its answer as check.txt.
7. `python tools/perchance_roundtrip.py read --batch 01 check.txt`
8. Send output/v06/sample-01.md to the reviewer.
Next card list: `python tools/perchance_batch.py --limit 20 --exclude <accepted cards> --out output/v06/batch-02-cards.txt`. -->

You translate Magic: The Gathering cards into JSON. A strict program checks every
answer and throws away anything that is not exactly right, so **copying the rules
below exactly matters more than being clever**. Never invent a word that is not
in this document.

## What to output

For **each** card in the CARD LIST, write one line `FILE: <oracleId>.json`, then
one ```json block holding exactly this object, then nothing else for that card:

```text
{
  "format": "mtg-v06-translation/1",
  "oracleId":         copied from the card list,
  "name":             copied from the card list,
  "oracleText":       copied from the card list, character for character,
  "oracleTextSha256": copied from the card list, character for character,
  "translator": {"tool": "perchance", "model": "perchance", "promptVersion": "perchance-v06-1"},
  "card": { ...the card, see below... }
}
```

**If unsure, output `{"unsure": "<reason>"}` for that card**: keep every line
above except `card`, and put `"unsure": "<reason>"` where `card` would be. Do this
whenever any sentence of the card has no matching word in this document, or you are
not sure which word fits. A short honest `unsure` is always better than a guess.

## The card object

- `id`: the name in lower case, spaces as `_`, other punctuation removed.
- `oracleId`, `name`: copied.
- `types`: the card types from the type line (before the dash), in printed order. More than one only as the manifest's `v06.cardTypeSets` allows (since engine 0.3.33: any mix of Artifact, Creature, Enchantment, Land; Instant or Sorcery only alone).
- `subtypes` (only if the type line has a dash): the words after the dash, as printed.
- `power`, `toughness`: the card list's values as whole numbers, creatures only. If the
  card list has `*` or no value, answer `unsure`.
- `keywords` (only if the card has a keyword line): the keywords, lower case.
- Instants and sorceries: `"spell": {"targets": ..., "effects": [ one effect ]}`.
- Other cards: `"abilities": [ ... ]`, one object per ability sentence, in card order.
- Each effect is an object with `"node"` plus that node's slots. Slots marked
  *target word* take the object listed for that word, copied exactly.
- Numbers are digits: "a card" is `1`, "two" is `2`.
- Never add a field that is not listed. Never leave out a word like **another**,
  **other**, **you control**, **target**, or a number: the checker compares them
  with the oracle text in both directions. "Other creatures you control" is the
  static affected word `otherCreaturesYouControl`, never `creaturesYouControl`.
- Every sentence of the card must be translated. If one sentence (for example an
  additional cost, or "islandcycling") has no word here, the whole card is `unsure`.

## Allowed words

<!-- BEGIN GENERATED VOCABULARY: tools/perchance_vocab.py -->
Generated from `capabilities-0.3.80.json` by `tools/perchance_vocab.py`. Do not edit by hand.

**Card types** (`types`; more than one only as `v06.cardTypeSets` allows): `Artifact`, `Creature`, `Enchantment`, `Instant`, `Land`, `Sorcery`.
**Supertypes**: `Basic`, `Legendary`.
**Keywords** (`keywords`, lower case, `_` for spaces): `cant_attack`, `cant_be_blocked`, `cant_block`, `changeling`, `convoke`, `deathtouch`, `defender`, `double_strike`, `first_strike`, `flash`, `flying`, `haste`, `hexproof`, `improvise`, `indestructible`, `lifelink`, `menace`, `reach`, `riot`, `shroud`, `storied`, `trample`, `vigilance`, `ward`.
**Subtypes**: the creature/land types from the card's type line, spelled as printed.

### Target words

Copy the object exactly where a slot says *target word*.

Effect `target`:

- `chosenTarget`: `{"of": "permanent", "ref": "chosenTarget"}` (files stamped 0.6 or later only)
- `creaturesYouControl`: `{"controller": "you", "mode": "each", "of": "permanent", "types": ["Creature"]}`
- `eachCreature`: `{"mode": "each", "of": "permanent", "types": ["Creature"]}`
- `eachCreatureOpponentsControl`: `{"controller": "opponent", "mode": "each", "of": "permanent", "types": ["Creature"]}` (files stamped 0.6 or later only)
- `eachOpponent`: `{"controller": "opponent", "mode": "each", "of": "player"}`
- `eachPlayer`: `{"mode": "each", "of": "player"}`
- `equippedCreature`: `{"of": "permanent", "relation": "host"}` (files stamped 0.6 or later only)
- `movedByPreviousEffect`: `{"of": "card", "ref": "movedByPreviousEffect"}` (files stamped 0.6 or later only)
- `self`: `{"self": true}`
- `targetAny`: `{"mode": "target", "of": "any"}`
- `targetArtifact`: `{"mode": "target", "of": "permanent", "types": ["Artifact"]}`
- `targetArtifactEnchantmentOrTappedCreature`: `{"anyOf": [{"types": ["Artifact"]}, {"types": ["Enchantment"]}, {"state": ["tapped"], "types": ["Creature"]}], "mode": "target", "of": "permanent"}` (files stamped 0.6 or later only)
- `targetArtifactOrCreature`: `{"anyTypes": ["Artifact", "Creature"], "mode": "target", "of": "permanent"}` (files stamped 0.6 or later only)
- `targetArtifactOrCreatureYouControl`: `{"anyTypes": ["Artifact", "Creature"], "controller": "you", "mode": "target", "of": "permanent"}` (files stamped 0.6 or later only)
- `targetArtifactOrEnchantment`: `{"anyTypes": ["Artifact", "Enchantment"], "mode": "target", "of": "permanent"}` (files stamped 0.6 or later only)
- `targetController`: `{"of": "player", "ref": "targetController"}` (files stamped 0.6 or later only)
- `targetCreature`: `{"mode": "target", "of": "permanent", "types": ["Creature"]}`
- `targetCreatureYouControl`: `{"controller": "you", "mode": "target", "of": "permanent", "types": ["Creature"]}` (files stamped 0.6 or later only)
- `targetCreatureYouDontControl`: `{"controller": "opponent", "mode": "target", "of": "permanent", "types": ["Creature"]}` (files stamped 0.6 or later only)
- `targetEnchantment`: `{"mode": "target", "of": "permanent", "types": ["Enchantment"]}`
- `targetOpponent`: `{"controller": "opponent", "mode": "target", "of": "player"}`
- `targetPermanent`: `{"mode": "target", "of": "permanent"}`
- `targetPlayer`: `{"mode": "target", "of": "player"}`
- `targetSpell`: `{"mode": "target", "of": "spell"}`
- `triggerObject`: `{"of": "permanent", "ref": "triggerObject"}` (files stamped 0.6 or later only)
- `triggerPlayer`: `{"of": "player", "ref": "triggerPlayer"}` (files stamped 0.6 or later only)
- `you`: `{"controller": "you", "of": "player"}`

Trigger `source`:

- `each`: `{"of": "any"}`
- `self`: `{"self": true}`
- `you`: `{"controller": "you", "of": "any"}`

Static `affected`:

- `creaturesYouControl`: `{"controller": "you", "mode": "each", "of": "permanent", "types": ["Creature"]}`
- `eachCreature`: `{"mode": "each", "of": "permanent", "types": ["Creature"]}`
- `equippedCreature`: `{"of": "permanent", "relation": "host"}` (files stamped 0.6 or later only)
- `otherCreaturesYouControl`: `{"controller": "you", "mode": "each", "of": "permanent", "other": true, "types": ["Creature"]}`
- `self`: `{"self": true}` (files stamped 0.6 or later only)

Attach `attachment`:

- `self`: `{"self": true}` (files stamped 0.6 or later only)

Trigger `recipient`:

- `opponent`: `{"controller": "opponent", "of": "player"}` (files stamped 0.6 or later only)
- `player`: `{"of": "player"}` (files stamped 0.6 or later only)
- `you`: `{"controller": "you", "of": "player"}` (files stamped 0.6 or later only)

Damage `source` (0.26):

- `triggerObject`: `{"of": "permanent", "ref": "triggerObject"}` (files stamped 0.6 or later only)

### Effect nodes and their slots

- `addCounters`: `count`: whole number >= 1; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `kind`: one of `p1p1`, `hone`; `optional` (optional): bool; `target`: a target word (see Target words)
- `addMana`: `amount` (optional): whole number; `color`: one of `B`, `C`, `G`, `R`, `U`, `W`; `combinations` (optional): colorCombos; `couldProduce` (optional): a target word (see Target words); `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `orColors` (optional): list of `B`, `C`, `G`, `R`, `U`, `W`; `rider` (optional): object; `spendOnly` (optional): object; `target`: a target word (see Target words)
- `addManaIdentity`: `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `rider` (optional): object; `target`: a target word (see Target words)
- `additionalCombatPhase`: `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool
- `attach`: `attachment`: a target word (see Target words); `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `to`: a target word (see Target words)
- `cantCast`: `duration`: one of `untilEndOfTurn`; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `players`: one of `opponents`
- `castFree`: `compare` (optional): one of `<=`, `=`; `filter` (optional): a target word (see Target words); `from`: one of `hand`; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `manaValue` (optional): whole number >= 0; `optional` (optional): bool; `target`: a target word (see Target words)
- `castFromGraveyard`: `duration`: one of `untilEndOfTurn`; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `target`: a target word (see Target words)
- `chooseSource`: `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `target`: a target word (see Target words)
- `copyPermanent`: `except` (optional): object; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `plusCounters` (optional): object; `target`: a target word (see Target words)
- `copySpell`: `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `newTargets` (optional): one of `choose`, `same`; `optional` (optional): bool; `target`: a target word (see Target words)
- `counter`: `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `target`: a target word (see Target words)
- `createToken`: `abilities` (optional): abilities; `colors` (optional): list of `B`, `G`, `R`, `U`, `W`; `count` (optional): whole number >= 1; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `keywords` (optional): list of `cant_attack`, `cant_be_blocked`, `cant_block`, `deathtouch`, `defender`, `double_strike`, `first_strike`, `flash`, `flying`, `haste`, `hexproof`, `indestructible`, `lifelink`, `menace`, `reach`, `shroud`, `storied`, `trample`, `vigilance`, `ward`; `name`: string; `optional` (optional): bool; `power`: whole number; `predefined` (optional): one of `Treasure`; `subtypes` (optional): list of card subtypes; `tapped` (optional): bool; `target`: a target word (see Target words); `toughness`: whole number; `types`: list of `Creature`
- `damage`: `amount`: whole number >= 1; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `source` (optional): a target word (see Target words); `target`: a target word (see Target words)
- `destroy`: `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `target`: a target word (see Target words)
- `destroyAll`: `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `target`: a target word (see Target words)
- `draw`: `count`: whole number >= 1; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `target`: a target word (see Target words)
- `exileTop`: `count`: whole number >= 1; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `play` (optional): one of `untilEndOfTurn`, `untilEndOfYourNextTurn`, `untilYourNextEndStep`; `target`: a target word (see Target words)
- `gainControl`: `duration` (optional): one of `indefinite`, `untilEndOfTurn`; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `target`: a target word (see Target words)
- `gainLife`: `amount`: whole number >= 1; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `target`: a target word (see Target words)
- `grantKeyword`: `duration` (optional): one of `indefinite`, `untilEndOfTurn`; `from` (optional): object; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `keyword`: one of `cant_attack`, `cant_be_blocked`, `cant_block`, `deathtouch`, `defender`, `double_strike`, `first_strike`, `flash`, `flying`, `haste`, `hexproof`, `indestructible`, `lifelink`, `menace`, `protection`, `reach`, `shroud`, `storied`, `trample`, `vigilance`, `ward`; `keywords` (optional): list of `cant_attack`, `cant_be_blocked`, `cant_block`, `deathtouch`, `defender`, `double_strike`, `first_strike`, `flash`, `flying`, `haste`, `hexproof`, `indestructible`, `lifelink`, `menace`, `reach`, `shroud`, `storied`, `trample`, `vigilance`, `ward`; `optional` (optional): bool; `target`: a target word (see Target words)
- `lookTop`: `count`: whole number; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `rest`: one of `bottomRandom`, `top`, `topOrGraveyard`; `take`: object
- `loseLife`: `amount`: whole number >= 1; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `target`: a target word (see Target words)
- `moveZone`: `delayUntil` (optional): one of `endStep`; `destination`: one of `battlefield`, `exile`, `graveyard`, `hand`, `libraryBottom`, `libraryTop`; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `target`: a target word (see Target words); `under` (optional): one of `owner`, `you`; `until` (optional): one of `sourceLeaves`
- `mustBlock`: `attacker`: a target word (see Target words); `duration` (optional): one of `untilEndOfTurn`; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `target`: a target word (see Target words)
- `preventDamage`: `amount`: whole number >= 1; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `target`: a target word (see Target words)
- `proliferate`: `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool
- `pump`: `duration` (optional): one of `indefinite`, `untilEndOfTurn`; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `power`: whole number; `target`: a target word (see Target words); `toughness`: whole number
- `removeKeyword`: `duration`: one of `untilEndOfTurn`; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `keywords`: list of `cant_attack`, `cant_be_blocked`, `cant_block`, `deathtouch`, `defender`, `double_strike`, `first_strike`, `flash`, `flying`, `haste`, `hexproof`, `indestructible`, `lifelink`, `menace`, `reach`, `shroud`, `storied`, `trample`, `vigilance`, `ward`; `optional` (optional): bool; `target`: a target word (see Target words)
- `rollDice`: `count` (optional): whole number; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `results` (optional): results; `sides`: whole number; `target`: a target word (see Target words)
- `sacrifice`: `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `target`: a target word (see Target words)
- `scry`: `count`: whole number >= 1; `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `target`: a target word (see Target words)
- `search`: `anyNumber` (optional): bool; `count` (optional): whole number; `destination` (optional): one of `battlefield`, `battlefieldTapped`, `exile`, `graveyard`, `hand`, `libraryTop`; `destinations` (optional): list of `battlefield`, `battlefieldTapped`, `exile`, `graveyard`, `hand`, `libraryTop`; `filter`: a target word (see Target words); `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `library` (optional): one of `exiledControllers`, `targetController`, `you`; `optional` (optional): bool; `reveal` (optional): bool; `shuffle`: one of `after`, `beforePlacing`, `none`; `upTo` (optional): bool
- `tap`: `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `target`: a target word (see Target words)
- `transform`: `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `target`: a target word (see Target words)
- `untap`: `if` (optional): object; `ifYouDid` (optional): bool; `ifYouDidNot` (optional): bool; `optional` (optional): bool; `target`: a target word (see Target words)

### Instants and sorceries (`spell`)

Exactly 1 effect. Allowed (node, target word, `spell.targets`):

- `addCounters` + `targetCreature` + `"targets": "targetCreature"`
- `copyPermanent` + `targetCreature` + `"targets": "targetCreature"`
- `copySpell` + `targetSpell` + `"targets": "targetSpell"`
- `counter` + `targetSpell` + `"targets": "targetSpell"`
- `createToken` + `eachOpponent` + `"targets": "none"`
- `createToken` + `eachPlayer` + `"targets": "none"`
- `createToken` + `you` + `"targets": "none"`
- `damage` + `eachCreatureOpponentsControl` + `"targets": "none"`
- `damage` + `eachOpponent` + `"targets": "none"`
- `damage` + `eachPlayer` + `"targets": "none"`
- `damage` + `targetAny` + `"targets": "targetAny"`
- `damage` + `targetCreature` + `"targets": "targetCreature"`
- `damage` + `targetOpponent` + `"targets": "targetOpponent"`
- `damage` + `targetPlayer` + `"targets": "targetPlayer"`
- `damage` + `you` + `"targets": "none"`
- `destroy` + `targetArtifact` + `"targets": "targetArtifact"`
- `destroy` + `targetCreature` + `"targets": "targetCreature"`
- `destroy` + `targetEnchantment` + `"targets": "targetEnchantment"`
- `destroy` + `targetPermanent` + `"targets": "targetPermanent"`
- `destroyAll` + `eachCreature` + `"targets": "none"`
- `draw` + `you` + `"targets": "none"`
- `gainLife` + `you` + `"targets": "none"`
- `grantKeyword` + `targetArtifactOrCreatureYouControl` + `"targets": "targetArtifactOrCreatureYouControl"`
- `grantKeyword` + `targetCreature` + `"targets": "targetCreature"`
- `loseLife` + `eachOpponent` + `"targets": "none"`
- `loseLife` + `eachPlayer` + `"targets": "none"`
- `loseLife` + `targetOpponent` + `"targets": "targetOpponent"`
- `loseLife` + `targetPlayer` + `"targets": "targetPlayer"`
- `loseLife` + `you` + `"targets": "none"`
- `moveZone` + `targetCreature` + `"targets": "targetCreature"`
- `pump` + `targetCreature` + `"targets": "targetCreature"`

### Triggered abilities (`"kind": "triggered"`)

`trigger.on`: `attacks`, `attacksUnblocked`, `becomesBlocked`, `becomesTapped`, `becomesTarget`, `beginningOfCombat`, `blocks`, `castSpell`, `dealsDamage`, `dies`, `draw`, `endStep`, `entersBattlefield`, `firstMainPhase`, `gainsLife`, `isDealtDamage`, `leavesBattlefield`, `leavesGraveyard`, `rollsDice`, `upkeep`. `trigger.source`: a trigger source word.
Exactly 1 effect. Allowed (node, target word):

- `addCounters`: `equippedCreature`, `self`, `triggerObject`
- `addMana`: `you`
- `attach`: `self`, `triggerObject`
- `castFree`: `you`
- `createToken`: `you`
- `damage`: `eachOpponent`, `eachPlayer`, `self`, `targetAny`, `targetCreature`, `triggerPlayer`, `you`
- `destroy`: `targetArtifact`, `targetEnchantment`, `targetPermanent`, `triggerObject`
- `draw`: `you`
- `exileTop`: `you`
- `gainLife`: `you`
- `grantKeyword`: `chosenTarget`, `triggerObject`
- `loseLife`: `eachOpponent`, `eachPlayer`, `you`
- `mustBlock`: `targetCreature`
- `pump`: `self`, `triggerObject`
- `rollDice`: `you`
- `sacrifice`: `self`
- `scry`: `you`
- `transform`: `self`
- `untap`: `triggerObject`

**Watcher source** ("whenever another creature you control dies"): when `trigger.on` is `attacks`, `attacksUnblocked`, `becomesBlocked`, `becomesTapped`, `becomesTarget`, `blocks`, `castSpell`, `dealsDamage`, `dies`, `entersBattlefield`, `isDealtDamage`, `leavesBattlefield`, `leavesGraveyard`, `trigger.source` may be a selector object written out, not a word. It needs `of`: `"permanent"` and may use only these fields:

- `controller`: `"you"` = "you control"
- `notSubtypes`
- `notTypes`
- `of`
- `other`: `true` = "another" / "other"
- `relation`: `"host"` = the permanent it is attached to
- `subtypes`
- `supertypes`
- `token`: `false` = "nontoken", `true` = "token" (files stamped 0.9 or later only)
- `types`: the card types, e.g. `["Creature"]`

"Whenever equipped creature ...": `trigger.source` is `{"of": "permanent", "relation": "host"}`, with no `types`.

`trigger.oneOrMore`: `true` for "whenever one or more ... die" (one trigger per event, however many permanents) (files stamped 0.9 or later only). It needs a watcher source.

`trigger.combat`: `true` for "deals combat damage" (files stamped 0.10 or later only). It is required when a watcher source's `trigger.on` is `dealsDamage`, and only `dealsDamage` may use it.

`trigger.recipient`: who is dealt the damage ("to a player", "to an opponent"), a recipient word (see Trigger `recipient`) (files stamped 0.10 or later only). Only `dealsDamage` may use it.

"Whenever ~ enters or attacks" is two abilities, never one: a triggered ability with `trigger.on` `entersBattlefield` and a second with `attacks`, both with `source` `{"self": true}` and the same `effects`.

### Activated abilities (`"kind": "activated"`)

Costs (`costs`, 1 to 10, each kind once): `discard`, `exert`, `exile`, `loyalty`, `mana`, `payLife`, `removeCounters`, `sacrifice`, `tap`, `untap`.

Cost objects: each entry of `costs` is one of these, copied exactly. `{T}` is never written inside a `mana` amount: a cost like `{1}{R}, {T}` is two cost objects, `mana` and `tap` together, in the `costs` list. A `mana` amount is only digits and the letters W, U, B, R, G, C, each in braces.

- `discard`: `{"cost": "discard"}`; optional: `count`, `selector`
- `exert`: `{"cost": "exert"}`
- `exile`: `{"cost": "exile", "selector": {"self": true}}`
- `loyalty`: `{"cost": "loyalty", "amount": 1}`
- `mana`: `{"cost": "mana", "amount": "{1}{R}"}`
- `payLife`: `{"cost": "payLife", "amount": 1}`
- `removeCounters`: `{"cost": "removeCounters", "count": 1, "kind": "p1p1"}`
- `sacrifice`: `{"cost": "sacrifice", "selector": {"self": true}}`; optional: `count`
- `tap`: `{"cost": "tap"}`
- `untap`: `{"cost": "untap"}`

1 or 2 effects; at most 1 targeted. Allowed (node, target word):

- `addCounters`: `targetCreature`
- `addMana`: `you`
- `addManaIdentity`: `you`
- `attach`: `targetCreatureYouControl`
- `castFree`: `you`
- `chooseSource`: `self`
- `createToken`: `you`
- `damage`: `eachOpponent`, `eachPlayer`, `targetAny`, `targetCreature`, `targetOpponent`, `targetPlayer`, `you`
- `destroy`: `targetArtifact`, `targetCreature`, `targetEnchantment`, `targetPermanent`
- `draw`: `you`
- `exileTop`: `you`
- `gainControl`: `targetCreature`
- `gainLife`: `you`
- `grantKeyword`: `creaturesYouControl`, `self`, `targetCreature`
- `loseLife`: `eachOpponent`, `eachPlayer`, `targetOpponent`, `targetPlayer`, `you`
- `preventDamage`: `self`
- `pump`: `creaturesYouControl`, `self`, `targetCreature`
- `rollDice`: `you`
- `tap`: `targetCreature`
- `addMana` (mana ability): only with the single cost `tap`, target `you`

### Static abilities (`"kind": "static"`)

`affected`: a static affected word. `duration`: `indefinite`, `untilEndOfTurn`, `whileSourceRemains`, `asLongAs`.

- `setController`: needs `player`
- `changeTypes`: needs nothing else (at least one of `addSubtypes`, `addTypes`, `removeSubtypes`, `removeTypes`); `affected` may also be `equippedCreature`
- `changeColors`: needs `colors`
- `grantKeyword`: needs `keyword`; `affected` may also be `equippedCreature`
- `grantAbility`: needs `ability`; `affected` may also be `equippedCreature`
- `removeKeyword`: needs `keyword`
- `removeAllAbilities`: needs nothing else
- `definePT`: needs `power`, `toughness`
- `setPT`: needs `power`, `toughness`
- `modifyPT`: needs `power`, `toughness`; `affected` may also be `equippedCreature`
- `attackCost`: needs `cost`, `defender`
- `cantCast`: needs `moreThan`, `players`
- `noMaximumHandSize`: needs nothing else
- `castAsThoughFlash`: needs `players`, `spells`
- `castForManaValue`: needs `players`, `spells`
- `extraTrigger`: needs nothing else
- `freeFirstEquip`: needs `players`
- `equipAtInstantSpeed`: needs `players`
- `noLegendRule`: needs nothing else
- `cantBeCountered`: needs `players`, `spells`
- `attackLimit`: needs `moreThan`
- `loyaltyAtInstantSpeed`: needs nothing else
- `extraDice`: needs `extra`, `players`
- `seeTopCard`: needs `players`
- `castFromTop`: needs `players`, `spells`
- `castFromGraveyard`: needs `during`, `players`, `spells`, `withCounter`
- `attacksIfAble`: needs nothing else

<!-- END GENERATED VOCABULARY -->

## Example 1: a creature with an enters trigger

Card list line:

```text
{"manaCost": "{1}{G}", "name": "Elvish Visionary", "oracleId": "c6a3a882-a127-4590-93d7-679ef4313efe", "oracleText": "When this creature enters, draw a card.", "oracleTextSha256": "954aa7dc40bb1cfe288d1c50e2bed4168dc38f089005949ad05df397a1145308", "power": "1", "toughness": "1", "typeLine": "Creature — Elf Shaman"}
```

"When this creature enters" is a trigger with `"on": "entersBattlefield"` and source word `self`. "draw a card" is `draw` with `count` 1 to target word `you`. `power` and `toughness` are the card list's values as whole numbers.

FILE: c6a3a882-a127-4590-93d7-679ef4313efe.json
<!-- example: c6a3a882-a127-4590-93d7-679ef4313efe -->
```json
{
  "card": {
    "abilities": [
      {
        "effects": [
          {
            "count": 1,
            "node": "draw",
            "target": {
              "controller": "you",
              "of": "player"
            }
          }
        ],
        "kind": "triggered",
        "trigger": {
          "on": "entersBattlefield",
          "source": {
            "self": true
          }
        }
      }
    ],
    "id": "elvish_visionary",
    "name": "Elvish Visionary",
    "oracleId": "c6a3a882-a127-4590-93d7-679ef4313efe",
    "power": 1,
    "subtypes": [
      "Elf",
      "Shaman"
    ],
    "toughness": 1,
    "types": [
      "Creature"
    ]
  },
  "format": "mtg-v06-translation/1",
  "name": "Elvish Visionary",
  "oracleId": "c6a3a882-a127-4590-93d7-679ef4313efe",
  "oracleText": "When this creature enters, draw a card.",
  "oracleTextSha256": "954aa7dc40bb1cfe288d1c50e2bed4168dc38f089005949ad05df397a1145308",
  "translator": {
    "model": "perchance",
    "promptVersion": "perchance-v06-1",
    "tool": "perchance"
  }
}
```

## Example 2: an instant with a target

Card list line:

```text
{"manaCost": "{U}{U}", "name": "Counterspell", "oracleId": "cc187110-1148-4090-bbb8-e205694a39f5", "oracleText": "Counter target spell.", "oracleTextSha256": "6e7e3fa9bb231a1c1910cd956dc7e5c91bb22e9705b39ed61a2ebd23201950e4", "power": null, "toughness": null, "typeLine": "Instant"}
```

One effect, `counter`, with target word `targetSpell`; the spell's `targets` must then be `"targetSpell"` (see the instants and sorceries list).

FILE: cc187110-1148-4090-bbb8-e205694a39f5.json
<!-- example: cc187110-1148-4090-bbb8-e205694a39f5 -->
```json
{
  "card": {
    "id": "counterspell",
    "name": "Counterspell",
    "oracleId": "cc187110-1148-4090-bbb8-e205694a39f5",
    "spell": {
      "effects": [
        {
          "node": "counter",
          "target": {
            "mode": "target",
            "of": "spell"
          }
        }
      ],
      "targets": "targetSpell"
    },
    "types": [
      "Instant"
    ]
  },
  "format": "mtg-v06-translation/1",
  "name": "Counterspell",
  "oracleId": "cc187110-1148-4090-bbb8-e205694a39f5",
  "oracleText": "Counter target spell.",
  "oracleTextSha256": "6e7e3fa9bb231a1c1910cd956dc7e5c91bb22e9705b39ed61a2ebd23201950e4",
  "translator": {
    "model": "perchance",
    "promptVersion": "perchance-v06-1",
    "tool": "perchance"
  }
}
```

## Example 3: a sorcery that affects every creature

Card list line:

```text
{"manaCost": "{2}{W}{W}", "name": "Wrath of God", "oracleId": "wrath-001", "oracleText": "Destroy all creatures.", "oracleTextSha256": "fd4a790cd3a16482604c4ca155f30aebccf5210d690f1a4ddcff908fd61a205a", "power": null, "toughness": null, "typeLine": "Sorcery"}
```

"Destroy all creatures" is `destroyAll` with target word `eachCreature`; nothing is targeted, so `targets` is `"none"`. Had the card said "Destroy all other creatures", there is no word for that here: the answer would be `unsure`.

FILE: wrath-001.json
<!-- example: wrath-001 -->
```json
{
  "card": {
    "id": "wrath_of_god",
    "name": "Wrath of God",
    "oracleId": "wrath-001",
    "spell": {
      "effects": [
        {
          "node": "destroyAll",
          "target": {
            "mode": "each",
            "of": "permanent",
            "types": [
              "Creature"
            ]
          }
        }
      ],
      "targets": "none"
    },
    "types": [
      "Sorcery"
    ]
  },
  "format": "mtg-v06-translation/1",
  "name": "Wrath of God",
  "oracleId": "wrath-001",
  "oracleText": "Destroy all creatures.",
  "oracleTextSha256": "fd4a790cd3a16482604c4ca155f30aebccf5210d690f1a4ddcff908fd61a205a",
  "translator": {
    "model": "perchance",
    "promptVersion": "perchance-v06-1",
    "tool": "perchance"
  }
}
```

## Example 4: activated abilities with a mana cost

Card list line:

```text
{"manaCost": "{2}{R}{R}", "name": "Skyship Stalker", "oracleId": "bece52d6-fc25-486a-9811-cfc3aeca285b", "oracleText": "Flying\n{R}: This creature gets +1/+0 until end of turn.\n{R}: This creature gains first strike until end of turn.\n{R}: This creature gains haste until end of turn.", "oracleTextSha256": "2ff5e8d0b47f5a70fcc73b8920f3989feefab61a776e3d7719d183d3653db7f3", "power": "3", "toughness": "3", "typeLine": "Creature — Cat Dragon"}
```

"Flying" is in `keywords`. Each `{R}:` line is its own activated ability. Its cost is one cost object, `{"cost": "mana", "amount": "{R}"}`, copied from the cost objects list: the symbols stay in braces and are never split. "This creature" is the target word `self`. "gets +1/+0 until end of turn" is `pump` with `power` 1, `toughness` 0 and `duration` `untilEndOfTurn`; "gains first strike" and "gains haste" are `grantKeyword` with the keyword in lower case, underscores for spaces. A cost with a tap symbol as well, such as `{1}{R}, {T}`, is two cost objects in the same list: `{"cost": "mana", "amount": "{1}{R}"}` and `{"cost": "tap"}`.

FILE: bece52d6-fc25-486a-9811-cfc3aeca285b.json
<!-- example: bece52d6-fc25-486a-9811-cfc3aeca285b -->
```json
{
  "card": {
    "abilities": [
      {
        "costs": [
          {
            "amount": "{R}",
            "cost": "mana"
          }
        ],
        "effects": [
          {
            "duration": "untilEndOfTurn",
            "node": "pump",
            "power": 1,
            "target": {
              "self": true
            },
            "toughness": 0
          }
        ],
        "kind": "activated"
      },
      {
        "costs": [
          {
            "amount": "{R}",
            "cost": "mana"
          }
        ],
        "effects": [
          {
            "duration": "untilEndOfTurn",
            "keyword": "first_strike",
            "node": "grantKeyword",
            "target": {
              "self": true
            }
          }
        ],
        "kind": "activated"
      },
      {
        "costs": [
          {
            "amount": "{R}",
            "cost": "mana"
          }
        ],
        "effects": [
          {
            "duration": "untilEndOfTurn",
            "keyword": "haste",
            "node": "grantKeyword",
            "target": {
              "self": true
            }
          }
        ],
        "kind": "activated"
      }
    ],
    "id": "skyship_stalker",
    "keywords": [
      "flying"
    ],
    "name": "Skyship Stalker",
    "oracleId": "bece52d6-fc25-486a-9811-cfc3aeca285b",
    "power": 3,
    "subtypes": [
      "Cat",
      "Dragon"
    ],
    "toughness": 3,
    "types": [
      "Creature"
    ]
  },
  "format": "mtg-v06-translation/1",
  "name": "Skyship Stalker",
  "oracleId": "bece52d6-fc25-486a-9811-cfc3aeca285b",
  "oracleText": "Flying\n{R}: This creature gets +1/+0 until end of turn.\n{R}: This creature gains first strike until end of turn.\n{R}: This creature gains haste until end of turn.",
  "oracleTextSha256": "2ff5e8d0b47f5a70fcc73b8920f3989feefab61a776e3d7719d183d3653db7f3",
  "translator": {
    "model": "perchance",
    "promptVersion": "perchance-v06-1",
    "tool": "perchance"
  }
}
```

## Example 5: a trigger that watches other creatures

Card list line:

```text
{"manaCost": "{2}{B}", "name": "Ashen Chronicler", "oracleId": "ashen-chronicler-test-001", "oracleText": "Whenever another nontoken creature you control dies, draw a card.", "oracleTextSha256": "ceae06bd5a3ec11c8283c40c8913981b4cd1b0fa9a8d86adb48b2d068dac8443", "power": "2", "toughness": "2", "typeLine": "Creature — Human Cleric"}
```

"Whenever another nontoken creature you control dies" is a trigger with `"on": "dies"` whose source is not a word: it is a selector written out, because the card watches other permanents (see "Watcher source" above). "another" is `other: true`, "nontoken" is `token: false`, "you control" is `controller: "you"`, and `types` is `["Creature"]`. "draw a card" is `draw` with `count` 1 to target word `you`.

FILE: ashen-chronicler-test-001.json
<!-- example: ashen-chronicler-test-001 -->
```json
{
  "card": {
    "abilities": [
      {
        "effects": [
          {
            "count": 1,
            "node": "draw",
            "target": {
              "controller": "you",
              "of": "player"
            }
          }
        ],
        "kind": "triggered",
        "trigger": {
          "on": "dies",
          "source": {
            "controller": "you",
            "of": "permanent",
            "other": true,
            "token": false,
            "types": [
              "Creature"
            ]
          }
        }
      }
    ],
    "id": "ashen_chronicler",
    "name": "Ashen Chronicler",
    "oracleId": "ashen-chronicler-test-001",
    "power": 2,
    "subtypes": [
      "Human",
      "Cleric"
    ],
    "toughness": 2,
    "types": [
      "Creature"
    ]
  },
  "format": "mtg-v06-translation/1",
  "name": "Ashen Chronicler",
  "oracleId": "ashen-chronicler-test-001",
  "oracleText": "Whenever another nontoken creature you control dies, draw a card.",
  "oracleTextSha256": "ceae06bd5a3ec11c8283c40c8913981b4cd1b0fa9a8d86adb48b2d068dac8443",
  "translator": {
    "model": "perchance",
    "promptVersion": "perchance-v06-1",
    "tool": "perchance"
  }
}
```

## Example 6: unsure

Card list line:

```text
{"manaCost": "{3}{U}{U}", "name": "Lórien Revealed", "oracleId": "66f28905-c7fc-4ada-8fa0-199626d9bedb", "oracleText": "Draw three cards.\nIslandcycling {1} ({1}, Discard this card: Search your library for an Island card, reveal it, put it into your hand, then shuffle.)", "oracleTextSha256": "f3c3d98f77f131ed0f856e63746b0b519ec4dee572a6775419d2b4fe38c9eb72", "power": null, "toughness": null, "typeLine": "Sorcery"}
```

FILE: 66f28905-c7fc-4ada-8fa0-199626d9bedb.json
<!-- example-unsure: 66f28905-c7fc-4ada-8fa0-199626d9bedb -->
```json
{
  "format": "mtg-v06-translation/1",
  "name": "Lórien Revealed",
  "oracleId": "66f28905-c7fc-4ada-8fa0-199626d9bedb",
  "oracleText": "Draw three cards.\nIslandcycling {1} ({1}, Discard this card: Search your library for an Island card, reveal it, put it into your hand, then shuffle.)",
  "oracleTextSha256": "f3c3d98f77f131ed0f856e63746b0b519ec4dee572a6775419d2b4fe38c9eb72",
  "translator": {
    "model": "perchance",
    "promptVersion": "perchance-v06-1",
    "tool": "perchance"
  },
  "unsure": "no word for islandcycling"
}
```

## CARD LIST
