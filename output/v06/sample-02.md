# v0.6 intake sample — batch `02`

**PROVISIONAL**: the engine's verdicts on the oracle cross-check corpus are not vendored yet; `accepted` means the compiler's gates passed.

| status | files |
|---|---|
| accepted | 11 |

Accepted or pending: 11. Shown: 11 (9 always-sampled, 2 random, seeded by the batch id).
Escalated prompt versions: none. Suspended: none.

Reply with `ok` or `bad <oracleId>: <why>` per card; the user commits it as `reviews/v06-02.json` as `{"bad": {"<oracleId>": "<why>"}}`.

## 1. Shivan Hellkite — `069be6a0-9545-4fdc-ad40-957fe307db7a`

Status: accepted. Sampled: always (first accepted card of shape activated/damage/targetAny).
Prompt version: `perchance-v06-1`.

Oracle text:

```text
Flying 
{1}{R}: ~ deals 1 damage to any target.
```

Rendered DSL:

```text
flying
{1}{R}: ~ deals 1 damage to any target
```

JSON:

```json
{
  "abilities": [
    {
      "costs": [
        {
          "amount": "{1}{R}",
          "cost": "mana"
        }
      ],
      "effects": [
        {
          "amount": 1,
          "node": "damage",
          "target": {
            "mode": "target",
            "of": "any"
          }
        }
      ],
      "kind": "activated"
    }
  ],
  "id": "shivan_hellkite",
  "keywords": [
    "flying"
  ],
  "name": "Shivan Hellkite",
  "oracleId": "069be6a0-9545-4fdc-ad40-957fe307db7a",
  "power": 5,
  "subtypes": [
    "Dragon"
  ],
  "toughness": 5,
  "types": [
    "Creature"
  ]
}
```

## 2. Elvish Mystic — `3f3b2c10-21f8-4e13-be83-4ef3fa36e123`

Status: accepted. Sampled: always (first accepted card of shape activated/addMana/you).
Prompt version: `perchance-v06-1`.

Oracle text:

```text
{T}: Add {G}.
```

Rendered DSL:

```text
{T}: add {G}
```

JSON:

```json
{
  "abilities": [
    {
      "costs": [
        {
          "cost": "tap"
        }
      ],
      "effects": [
        {
          "color": "G",
          "node": "addMana",
          "target": {
            "controller": "you",
            "of": "player"
          }
        }
      ],
      "kind": "activated"
    }
  ],
  "id": "elvish_mystic",
  "name": "Elvish Mystic",
  "oracleId": "3f3b2c10-21f8-4e13-be83-4ef3fa36e123",
  "power": 1,
  "subtypes": [
    "Elf",
    "Druid"
  ],
  "toughness": 1,
  "types": [
    "Creature"
  ]
}
```

## 3. Nantuko Shade — `40d02b8c-fb0e-4607-855f-49fbcec2e209`

Status: accepted. Sampled: always (first accepted card of shape activated/pump/self).
Prompt version: `perchance-v06-1`.

Oracle text:

```text
{B}: ~ gets +1/+1 until end of turn.
```

Rendered DSL:

```text
{B}: ~ gets +1/+1 until end of turn
```

JSON:

```json
{
  "abilities": [
    {
      "costs": [
        {
          "amount": "{B}",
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
          "toughness": 1
        }
      ],
      "kind": "activated"
    }
  ],
  "id": "nantuko_shade",
  "name": "Nantuko Shade",
  "oracleId": "40d02b8c-fb0e-4607-855f-49fbcec2e209",
  "power": 2,
  "subtypes": [
    "Insect",
    "Shade"
  ],
  "toughness": 1,
  "types": [
    "Creature"
  ]
}
```

## 4. Harmonize — `7eff84f1-f772-497a-b350-bbc93d0230f7`

Status: accepted. Sampled: always (first accepted card of shape spell/draw/you).
Prompt version: `perchance-v06-1`.

Oracle text:

```text
Draw three cards.
```

Rendered DSL:

```text
you draws 3 cards
```

JSON:

```json
{
  "id": "harmonize",
  "name": "Harmonize",
  "oracleId": "7eff84f1-f772-497a-b350-bbc93d0230f7",
  "spell": {
    "effects": [
      {
        "count": 3,
        "node": "draw",
        "target": {
          "controller": "you",
          "of": "player"
        }
      }
    ],
    "targets": "none"
  },
  "types": [
    "Sorcery"
  ]
}
```

## 5. Azure Mage — `bbf9fd47-10e1-4749-b06f-4fe72200afc7`

Status: accepted. Sampled: always (first accepted card of shape activated/draw/you).
Prompt version: `perchance-v06-1`.

Oracle text:

```text
{3}{U}: Draw a card.
```

Rendered DSL:

```text
{3}{U}: you draws a card
```

JSON:

```json
{
  "abilities": [
    {
      "costs": [
        {
          "amount": "{3}{U}",
          "cost": "mana"
        }
      ],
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
      "kind": "activated"
    }
  ],
  "id": "azure_mage",
  "name": "Azure Mage",
  "oracleId": "bbf9fd47-10e1-4749-b06f-4fe72200afc7",
  "power": 2,
  "subtypes": [
    "Human",
    "Wizard"
  ],
  "toughness": 1,
  "types": [
    "Creature"
  ]
}
```

## 6. Karplusan Forest — `bd912666-f37f-4767-af6f-9e6d0fcccacf`

Status: accepted. Sampled: always (first accepted card of shape activated/damage/you).
Prompt version: `perchance-v06-1`.

Oracle text:

```text
{T}: Add {C}.
{T}: Add {R} or {G}. ~ deals 1 damage to you.
```

Rendered DSL:

```text
{T}: add {C}
{T}: add {R} or {G}, then ~ deals 1 damage to you
```

JSON:

```json
{
  "abilities": [
    {
      "costs": [
        {
          "cost": "tap"
        }
      ],
      "effects": [
        {
          "color": "C",
          "node": "addMana",
          "target": {
            "controller": "you",
            "of": "player"
          }
        }
      ],
      "kind": "activated"
    },
    {
      "costs": [
        {
          "cost": "tap"
        }
      ],
      "effects": [
        {
          "color": "R",
          "node": "addMana",
          "orColors": [
            "G"
          ],
          "target": {
            "controller": "you",
            "of": "player"
          }
        },
        {
          "amount": 1,
          "node": "damage",
          "target": {
            "controller": "you",
            "of": "player"
          }
        }
      ],
      "kind": "activated"
    }
  ],
  "id": "karplusan_forest",
  "name": "Karplusan Forest",
  "oracleId": "bd912666-f37f-4767-af6f-9e6d0fcccacf",
  "types": [
    "Land"
  ]
}
```

## 7. Skyship Stalker — `bece52d6-fc25-486a-9811-cfc3aeca285b`

Status: accepted. Sampled: always (first accepted card of shape activated/grantKeyword/self).
Prompt version: `perchance-v06-1`.

Oracle text:

```text
Flying
{R}: ~ gets +1/+0 until end of turn.
{R}: ~ gains first strike until end of turn.
{R}: ~ gains haste until end of turn.
```

Rendered DSL:

```text
flying
{R}: ~ gets +1/+0 until end of turn
{R}: ~ gains first strike until end of turn
{R}: ~ gains haste until end of turn
```

JSON:

```json
{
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
}
```

## 8. Elvish Visionary — `c6a3a882-a127-4590-93d7-679ef4313efe`

Status: accepted. Sampled: always (first accepted card of shape triggered/draw/you).
Prompt version: `perchance-v06-1`.

Oracle text:

```text
When ~ enters, draw a card.
```

Rendered DSL:

```text
whenever ~ enters, you draws a card
```

JSON:

```json
{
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
}
```

## 9. Counterspell — `cc187110-1148-4090-bbb8-e205694a39f5`

Status: accepted. Sampled: always (first accepted card of shape spell/counter/targetSpell).
Prompt version: `perchance-v06-1`.

Oracle text:

```text
Counter target spell.
```

Rendered DSL:

```text
counter target spell
```

JSON:

```json
{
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
}
```

## 10. Skyhunter Skirmisher — `0c07d09e-e127-4573-b827-6c50246f7a31`

Status: accepted. Sampled: random.
Prompt version: `perchance-v06-1`.

Oracle text:

```text
Flying, double strike
```

Rendered DSL:

```text
flying, double_strike
```

JSON:

```json
{
  "id": "skyhunter_skirmisher",
  "keywords": [
    "flying",
    "double_strike"
  ],
  "name": "Skyhunter Skirmisher",
  "oracleId": "0c07d09e-e127-4573-b827-6c50246f7a31",
  "power": 1,
  "subtypes": [
    "Cat",
    "Knight"
  ],
  "toughness": 1,
  "types": [
    "Creature"
  ]
}
```

## 11. Concentrate — `a3d287ec-1a39-4f91-acf1-7c1d2c00ed89`

Status: accepted. Sampled: random.
Prompt version: `perchance-v06-1`.

Oracle text:

```text
Draw three cards.
```

Rendered DSL:

```text
you draws 3 cards
```

JSON:

```json
{
  "id": "concentrate",
  "name": "Concentrate",
  "oracleId": "a3d287ec-1a39-4f91-acf1-7c1d2c00ed89",
  "spell": {
    "effects": [
      {
        "count": 3,
        "node": "draw",
        "target": {
          "controller": "you",
          "of": "player"
        }
      }
    ],
    "targets": "none"
  },
  "types": [
    "Sorcery"
  ]
}
```
