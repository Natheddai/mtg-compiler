# v0.6 intake sample — batch `01`

**PROVISIONAL**: the engine's verdicts on the oracle cross-check corpus are not vendored yet; `accepted` means the compiler's gates passed.

| status | files |
|---|---|
| accepted | 2 |
| translator-unparseable | 18 |

Accepted or pending: 2. Shown: 2 (2 always-sampled, 0 random, seeded by the batch id).
Escalated prompt versions: none. Suspended: none.

Reply with `ok` or `bad <oracleId>: <why>` per card; the user commits it as `reviews/v06-01.json` as `{"bad": {"<oracleId>": "<why>"}}`.

## 1. Aerial Responder — `69b1b0ec-9db0-48d1-a7b5-71281aca16fe`

Status: accepted. Sampled: always (new prompt version 'perchance-v06-1').
Prompt version: `perchance-v06-1`.

Oracle text:

```text
Flying, vigilance, lifelink
```

Rendered DSL:

```text
flying, vigilance, lifelink
```

JSON:

```json
{
  "id": "aerial_responder",
  "keywords": [
    "flying",
    "vigilance",
    "lifelink"
  ],
  "name": "Aerial Responder",
  "oracleId": "69b1b0ec-9db0-48d1-a7b5-71281aca16fe",
  "power": 2,
  "subtypes": [
    "Dwarf",
    "Soldier"
  ],
  "toughness": 3,
  "types": [
    "Creature"
  ]
}
```

## 2. Twinscroll Shaman — `a2f867cd-410d-4524-8660-38ad142f6b1f`

Status: accepted. Sampled: always (new prompt version 'perchance-v06-1').
Prompt version: `perchance-v06-1`.

Oracle text:

```text
Double strike
```

Rendered DSL:

```text
double_strike
```

JSON:

```json
{
  "id": "twinscroll_shaman",
  "keywords": [
    "double_strike"
  ],
  "name": "Twinscroll Shaman",
  "oracleId": "a2f867cd-410d-4524-8660-38ad142f6b1f",
  "power": 1,
  "subtypes": [
    "Dwarf",
    "Shaman"
  ],
  "toughness": 2,
  "types": [
    "Creature"
  ]
}
```
