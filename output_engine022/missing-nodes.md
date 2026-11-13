# Missing-nodes report (ranked by cards affected)

## 1. variable_x — 2 cards
Cards: Fireball, Stroke of Genius
Phrase: `~ deals X damage to any target.`
Phrase: `Target player draws X cards.`
Proposed shape:
```json
{
  "note": "needs variable/X cost + amount binding on costs and effects",
  "param": "xAmount",
  "params": {
    "x": "integer-or-variable"
  }
}
```

## 2. effect_tutor — 1 cards
Cards: Demonic Tutor
Phrase: `Search your library for a card, put that card into your hand, then shuffle.`
Proposed shape:
```json
{
  "node": "searchLibrary",
  "params": {
    "destination": "hand|battlefield|...",
    "shuffle": true
  }
}
```

## 3. condition_commander — 1 cards
Cards: Fierce Guardianship
Phrase: `If you control a commander, counter target spell.`
Proposed shape:
```json
{
  "condition": "controlsCommander",
  "note": "schema 'controls' needs only permanent id; commander is a property",
  "params": {}
}
```

## 4. effect_tap — 1 cards
Cards: Frost Breath
Phrase: `Tap up to two target creatures.`
Proposed shape:
```json
{
  "node": "tap",
  "params": {
    "target": "targetPermanent"
  }
}
```

## 5. effect_single_pump — 1 cards
Cards: Giant Growth
Phrase: `Target creature gets +3/+3 until end of turn.`
Proposed shape:
```json
{
  "node": "pump",
  "params": {
    "duration": "untilEndOfTurn",
    "power": 0,
    "target": "targetCreature",
    "toughness": 0
  }
}
```

## 6. additional_cost_kicker — 1 cards
Cards: Kicker Elf
Phrase: `Kicker {2}{G}.`
Proposed shape:
```json
{
  "cost": "additionalCost",
  "params": {
    "amount": "{...}",
    "kind": "kicker"
  }
}
```

## 7. effect_fight — 1 cards
Cards: Prey Upon
Phrase: `Target creature you control fights target creature you don't control.`
Proposed shape:
```json
{
  "node": "fight",
  "params": {
    "first": "self",
    "second": "targetCreature"
  }
}
```

## 8. replacement_effect — 1 cards
Cards: Regenerate Shape
Phrase: `If ~ would die, exile it instead.`
Proposed shape:
```json
{
  "node": "replaceEvent",
  "params": {
    "original": "<event>",
    "replacement": "<effect>"
  }
}
```

## 9. cost_sacrifice — 1 cards
Cards: Sac Outlet
Phrase: `Sacrifice a creature: You gain 1 life.`
Proposed shape:
```json
{
  "cost": "sacrifice",
  "params": {
    "what": "<object>"
  }
}
```

## 10. keyword_protection — 1 cards
Cards: White Knight
Phrase: `Protection from black.`
Proposed shape:
```json
{
  "keyword": "protection",
  "note": "needs new keyword-protection node with 'from' set",
  "params": {
    "from": "<quality>"
  }
}
```

## 11. effect_destroy_all — 1 cards
Cards: Wrath of God
Phrase: `Destroy all creatures.`
Proposed shape:
```json
{
  "node": "destroyAll",
  "params": {
    "target": "eachCreature"
  }
}
```
