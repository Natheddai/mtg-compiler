# Overrides: hand-corrected DSL files keyed by oracle ID.

Each file is named `<oracleId>.json` and must contain the full card DSL
plus a `_overrideReason` string field explaining why the hand correction
exists. Overrides outrank every pipeline stage (patterns, LLM, validation
input) but still pass through schema validation, semantic checks and the
engine check — a bad override fails loudly instead of shipping.

Example of the file shape (from the former `loyal-squire-test-001.json`,
retired once the pattern stage produced a byte-identical card):
```json
{
  "oracleId": "loyal-squire-test-001",
  "id": "loyal_squire",
  "name": "Loyal Squire",
  "manaCost": "{1}{W}",
  "types": ["Creature"],
  "subtypes": ["Human"],
  "power": 2,
  "toughness": 1,
  "text": "When Loyal Squire enters the battlefield, if you control a Bear, draw a card.",
  "abilities": [
    {
      "kind": "triggered",
      "trigger": {"on": "entersBattlefield", "scope": "self"},
      "effects": [{"node": "draw", "target": "you", "count": 1}],
      "interveningIf": {"condition": "controls", "permanent": "bear"}
    }
  ],
  "_overrideReason": "Pin interveningIf.permanent to canonical subtype id 'bear'."
}
```
