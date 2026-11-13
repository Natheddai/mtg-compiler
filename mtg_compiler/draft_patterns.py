"""Draft patterns for v0.2 — NOT wired into the pipeline.

The v0.1 schema is frozen, so these patterns are staged here as data +
builders for the schema/engine work ahead. They resolve today's top
missing-node constructs (tap, fight, kicker, variable X, protection) and
each one names the exact vocabulary the schema MINOR bump must add.

Rules for this file:
- Nothing here is imported by `pipeline.py`, `validate.py` or
  `engine_check.py`. Emitting any of these shapes today would be
  guessing outside the frozen contract.
- Every draft has an `id`, the `missingConstruct` key it resolves
  (matching `missing-nodes.json` `construct` values), a `regex` for the
  normalised oracle sentence, `samples`, a `proposedNodeShape` (candidate
  v0.2 JSON), and `openQuestions` for the schema review.
- Activating a draft = schema MINOR bump + engine implementation +
  moving its tests into `test_patterns.py` / `test_golden.py`.
"""

from __future__ import annotations

import re

NUMBER_WORDS: dict[str, int] = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8,
}

DRAFTS: list[dict] = [
    {
        "id": "D01a_variable_damage",
        "missingConstruct": "variable_x",
        "description": "~ deals X damage to T. -> damage with x-bound amount",
        "regex": r"^~ deals X damage to (any target|target creature|target player|target opponent)\.$",
        "samples": ["Fireball"],
        "proposedNodeShape": {
            "node": "damage",
            "target": "targetAny",
            "amount": {"x": "X"},
            "note": "v0.2: `amount` widens from integer to "
                    "`oneOf [integer>=1, {x: <variable>}]`. The variable "
                    "must bind to an X declared in the card's mana cost "
                    "(\"declared_x_variables\"); unbound xRefs stay unparseable. "
                    "The `targetAny` kind covers 'any target' (creature, "
                    "player, or planeswalker) — a strictly wider legal set "
                    "than 'target creature', so it must never alias to "
                    "targetCreature (Fireball regression, see tests).",
        },
        "schemaDelta": [
            "effect damage/loseLife/draw/addCounters `amount|count`: allow {x: name}",
            "semantic rule: every xRef binds to a cost-declared variable",
            "any/player target vocabulary: targetAny, targetPlayer, "
            "targetOpponent — proposed for spell-envelope `targets` and "
            "effect `target` alike, so the envelope always equals the "
            "effect's target and the engine prompts (D01a/D01b)",
        ],
        "openQuestions": [
            "Multi-X cards ({X}{X})? Disallow in v0.2 or bind positionally?",
        ],
    },
    {
        "id": "D01b_variable_draw",
        "missingConstruct": "variable_x",
        "description": "Target player draws X cards. -> draw with x-bound count",
        "regex": r"^Target player draws X cards\.$",
        "samples": ["Stroke of Genius"],
        "proposedNodeShape": {
            "node": "draw",
            "target": "targetPlayer",
            "count": {"x": "X"},
        },
        "schemaDelta": ["same amount/count widening as D01a"],
        "openQuestions": [],
    },
    {
        "id": "D02_kicker_cost",
        "missingConstruct": "additional_cost_kicker",
        "description": "Kicker {cost}. -> additional cost entry",
        "regex": r"^Kicker (\{[^}]*\}(?:\{[^}]*\})*)\.$",
        "samples": ["Kicker Elf"],
        "proposedNodeShape": {
            "cost": "additionalCost",
            "kind": "kicker",
            "amount": "{1}{R}",
            "note": "v0.2: `cost` vocabulary gains `additionalCost` with "
                    "`kind: kicker`. Attaches at the spell/card level, not "
                    "inside activated-ability costs. LANDS TOGETHER WITH "
                    "D02b: in-sample split is 0 playable-with-cost-alone / "
                    "1 needs-wasKicked (Kicker Elf's whole text is the bare "
                    "cost line), and by rule kicker is only 'you may pay "
                    "extra as you cast' — without a wasKicked-gated effect "
                    "the payment is game-meaningless, so the bare cost "
                    "alone can never make a card playable.",
        },
        "schemaDelta": [
            "cost vocabulary: {cost: additionalCost, kind: kicker, amount}",
            "card/spell envelope: `additionalCosts[]` field",
            "condition vocabulary: {condition: wasKicked} (D02b, same bump)",
            "effect-level optional `if` gate (D02b, same bump)",
        ],
        "openQuestions": [
            "Multikicker: kind `multikicker` or repeatable flag?",
        ],
    },
    {
        "id": "D02b_was_kicked",
        "missingConstruct": "additional_cost_kicker",
        "description": "If ~ was kicked, <effect>. -> wasKicked-gated effect",
        "regex": r"^If ~ was kicked, (.+)\.$",
        "samples": ["Kicked bonus draw (hypothetical: 'If ~ was kicked, draw a card.')"],
        "proposedNodeShape": {
            "node": "draw",
            "target": "you",
            "count": 1,
            "if": {"condition": "wasKicked"},
            "note": "v0.2: new condition `wasKicked` plus an optional "
                    "effect-level `if` gate carrying it. The inner effect "
                    "is parsed by the regular v0.1 pattern library "
                    "(draw, gainLife, destroy, counter); only the gate is "
                    "new. Lands in the same MINOR bump as D02 — see the "
                    "split recorded there.",
        },
        "schemaDelta": [
            "condition vocabulary: {condition: wasKicked}",
            "effects: optional `if: {condition}` gate",
        ],
        "openQuestions": [
            "General `if`-gating for other conditions later, or "
            "kicker-scoped only in v0.2?",
            "Kicked-state tracking across zones is engine-side.",
        ],
    },
    {
        "id": "D03_protection",
        "missingConstruct": "keyword_protection",
        "description": "Protection from <qualities>. -> protection ability",
        "regex": r"^Protection from ([A-Za-z ]+)\.$",
        "samples": ["White Knight"],
        "proposedNodeShape": {
            "kind": "protection",
            "from": ["black"],
            "note": "v0.2: new ability `kind: protection` with a `from` "
                    "quality list, plus the plain `protection` keyword entry "
                    "for the keywords array.",
        },
        "schemaDelta": [
            "ability kinds: {kind: protection, from: <quality[]>}",
            "`from` closed vocabulary (colors + card types + 'everything'?)",
        ],
        "engineAcceptance": [
            "Damage: all damage that would be dealt to the protected "
            "permanent by a source with a listed quality is prevented. "
            "Test: red Burn spell vs pro-red creature deals 0.",
            "Enchant/Equip: the permanent cannot be enchanted by Auras "
            "with a listed quality or equipped by Equipment with a listed "
            "quality; such Auras cannot legally target or stay attached. "
            "Test: black Aura targeting pro-black is an illegal target; "
            "a black Aura already attached falls off on gain.",
            "Blocking: creatures with a listed quality cannot block the "
            "protected creature. Test: red creature cannot be assigned "
            "as a blocker for a pro-red attacker.",
            "Targeting: the permanent cannot be the target of spells or "
            "abilities with a listed quality. Test: black targeted "
            "removal vs pro-black is rejected at targeting.",
        ],
        "resolvedNotes": [
            "Protection is a four-interaction rule bundle (DEBT), not one "
            "flag: an engine must implement all four acceptance checks "
            "above to claim the node — no partial credit.",
        ],
        "openQuestions": [
            "`from` enum membership: colors, card types, and named "
            "qualities. Needs the full quality list before the MINOR bump.",
            "'Protection from everything' — `from: [\"everything\"]`?",
        ],
    },
    {
        "id": "D04a_fight_controlled",
        "missingConstruct": "effect_fight",
        "description": "Controlled-creature fight spell (Prey Upon shape)",
        "regex": r"^Target creature you control fights target creature you don't control\.$",
        "samples": ["Prey Upon"],
        "proposedNodeShape": {
            "node": "fight",
            "first": {"target": "targetCreature", "controller": "you"},
            "second": {"target": "targetCreature", "controller": "notYou"},
            "note": "v0.2: new effect node `fight` whose subjects reuse "
                    "the schema's target-qualifier style (same shape as "
                    "otherCreaturesYouControl): base `target` plus a "
                    "`controller` qualifier. No bespoke subject refs.",
        },
        "schemaDelta": [
            "effect nodes: {node: fight, first, second}",
            "fight subjects: {target, controller}; controller enum "
            "[you, notYou]",
            "spell envelope `targets`: allow an ordered kind-pair for "
            "two-subject effects (prompt order follows first, second)",
        ],
        "resolvedNotes": [
            "Qualifier style adopted per review — flat bespoke refs "
            "rejected. Surveyed fight wordings (Prey Upon two-sided, "
            "Tracker self-sided, 'up to one') all expressible; no "
            "counterexample found.",
        ],
        "openQuestions": [
            "Deathtouch/lifelink interactions are engine rules, not DSL.",
        ],
    },
    {
        "id": "D04b_fight_self",
        "missingConstruct": "effect_fight",
        "description": "~ fights [up to one] target creature.",
        "regex": r"^~ fights (?:(up to one) )?target creature\.$",
        "samples": ["Ulvenwald Tracker shape"],
        "proposedNodeShape": {
            "node": "fight",
            "first": {"target": "self"},
            "second": {"target": "targetCreature"},
            "upToOne": True,
            "note": "`upToOne` present and true only for the 'up to one' wording.",
        },
        "schemaDelta": ["same fight node as D04a, plus optional `upToOne`"],
        "openQuestions": [],
    },
    {
        "id": "D05_tap",
        "missingConstruct": "effect_tap",
        "description": "Tap [up to N] target <objects>. -> tap effect",
        "regex": r"^Tap (?:(up to (?:two|three|\d+)) )?target (creatures|creature|permanents|permanent)\.$",
        "samples": ["Frost Breath"],
        "proposedNodeShape": {
            "node": "tap",
            "target": "targetCreature",
            "count": 2,
            "upTo": True,
            "note": "`count` defaults to 1, `upTo` defaults to false; "
                    "v0.2 also wants the symmetric `untap` node (not drafted).",
        },
        "schemaDelta": [
            "effect nodes: {node: tap, target, count>=1, upTo}",
            "follow-up: symmetric `untap` node",
        ],
        "resolvedNotes": [
            "No collision with the v0.1 tap COST: costs dispatch on the "
            "`cost` field, effects on the `node` field — disjoint "
            "discriminators, pinned by test_tap_cost_vs_effect_disjoint.",
            "Envelope `targets` always names the effect target, even for "
            "multi/up-to-N taps; count/upTo govern how many are chosen, "
            "not whether the engine prompts.",
        ],
        "openQuestions": [
            "'Up to' with zero legal targets: fizzle rule is engine-side.",
        ],
    },
]

_DRAFT_INDEX: dict[str, dict] = {d["id"]: d for d in DRAFTS}


def get_draft(draft_id: str) -> dict:
    return _DRAFT_INDEX[draft_id]


def match_draft(sentence: str) -> tuple[dict | None, re.Match | None]:
    """Match one normalised sentence against the draft library."""
    s = sentence.strip()
    for draft in DRAFTS:
        m = re.match(draft["regex"], s, re.IGNORECASE)
        if m:
            return draft, m
    return None, None


def declared_x_variables(mana_cost: str) -> list[str]:
    """Variables a cost declares, e.g. '{X}{R}' -> ['X'] (order-stable).

    Single uppercase letters are variables unless they are mana symbols
    (WUBRG), colorless (C) or snow (S).
    """
    if not mana_cost:
        return []
    seen: list[str] = []
    for token in re.findall(r"\{([^}]*)\}", mana_cost):
        if re.fullmatch(r"[A-Z]", token) and token not in "WUBRGCS" \
                and token not in seen:
            seen.append(token)
    return seen


def build_draft(draft_id: str, m: re.Match) -> dict:
    """Build the proposed v0.2 DSL fragment for a draft match."""
    if draft_id == "D01a_variable_damage":
        tgt = {
            "any target": "targetAny",
            "target creature": "targetCreature",
            "target player": "targetPlayer",
            "target opponent": "targetOpponent",
        }[m.group(1).strip().lower()]
        return {
            "spell": {
                "targets": tgt,
                "effects": [{"node": "damage", "target": tgt, "amount": {"x": "X"}}],
            }
        }
    if draft_id == "D01b_variable_draw":
        return {
            "spell": {
                "targets": "targetPlayer",
                "effects": [{"node": "draw", "target": "targetPlayer",
                             "count": {"x": "X"}}],
            }
        }
    if draft_id == "D02_kicker_cost":
        return {
            "additionalCost": {
                "cost": "additionalCost",
                "kind": "kicker",
                "amount": m.group(1),
            }
        }
    if draft_id == "D03_protection":
        qualities = [
            q.strip().lower().removeprefix("from ").strip()
            for q in re.split(r"\s+and\s+|,", m.group(1))
            if q.strip()
        ]
        return {
            "keyword": "protection",
            "ability": {"kind": "protection", "from": qualities},
        }
    if draft_id == "D02b_was_kicked":
        from .patterns import match_pattern, build_from_match
        inner = m.group(1).strip()
        if not inner.endswith("."):
            inner += "."
        pat, mm = match_pattern(inner)
        if pat is None or mm is None:
            raise ValueError(f"D02b inner effect not parseable: {inner!r}")
        frag = build_from_match(pat["id"], mm, inner)
        if "spell" not in frag:
            raise ValueError(f"D02b inner is not a spell effect: {inner!r}")
        spell = frag["spell"]
        gated = dict(spell["effects"][0])
        gated["if"] = {"condition": "wasKicked"}
        return {"spell": {"targets": spell.get("targets", "none"),
                          "effects": [gated]}}
    if draft_id == "D04a_fight_controlled":
        return {
            "spell": {
                "targets": ["targetCreature", "targetCreature"],
                "effects": [{"node": "fight",
                             "first": {"target": "targetCreature",
                                       "controller": "you"},
                             "second": {"target": "targetCreature",
                                        "controller": "notYou"}}],
            }
        }
    if draft_id == "D04b_fight_self":
        eff: dict = {"node": "fight",
                     "first": {"target": "self"},
                     "second": {"target": "targetCreature"}}
        if m.group(1):
            eff["upToOne"] = True
        return {"spell": {"targets": "targetCreature", "effects": [eff]}}
    if draft_id == "D05_tap":
        up_to = m.group(1) or ""
        num_word = up_to.strip().lower().split()[-1] if up_to else ""
        count = {"two": 2, "three": 3}.get(
            num_word, int(num_word) if num_word.isdigit() else 1)
        raw_obj = m.group(2).strip().lower()
        target = "targetPermanent" if "permanent" in raw_obj else "targetCreature"
        return {
            "spell": {
                "targets": target,
                "effects": [{"node": "tap", "target": target,
                             "count": count, "upTo": bool(m.group(1))}],
            }
        }
    raise ValueError(f"unknown draft {draft_id}")
