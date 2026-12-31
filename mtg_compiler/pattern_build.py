"""Pattern parser, one part: a matched row becomes nodes. See `patterns.py`."""

from __future__ import annotations

import re

from .search import Refused, build_search
from .watchers import build_watcher_enters
from .cost_modifiers import build_affinity, build_cost_modifier
from . import (
    amounts, batch2, batch3, batch4, batch5, batch6, batch7, batch8, dice, events, mana_timing, prevention,
    spell_targets, trigger_targets)
from .version import dsl_at_least
from .pattern_costs import parse_activation_costs
from .pattern_table import GRANT_BUILDERS
from .pattern_words import draw_count, grantable_keyword_tokens, parse_count, subtype_to_perm_id, word_number

# The marker a P053 self modifier ("This spell costs ...") travels under in the abilities list; the card
# assembly (`pipeline.build_card_dsl`) moves it to the card field `costModifier`.
SELF_COST_MODIFIER = "_selfCostModifier"


def build_from_match(pid: str, m: re.Match, sentence: str, dsl: str = "0.1") -> dict:
    """Build a DSL fragment from a pattern match. Returns fragment dict.

    `dsl` selects the target contract: "0.1" reproduces the frozen legacy
    shapes byte-for-byte; "0.2" and every later MINOR emit the 0.2
    vocabulary (targetAny, destroyAll, controlsCommander) where the schema
    and engine support it. Gates use dsl_at_least, never `== "0.2"`.
    """
    if pid == "P001_land_mana":
        color = m.group(1)
        return {
            "ability": {
                "kind": "activated",
                "costs": [{"cost": "tap"}],
                "effects": [
                    {"node": "addMana", "color": color, "amount": 1, "target": "you"}
                ],
            }
        }
    if pid == "P002_draw_spell":
        return {
            "spell": {
                "targets": "none",
                "effects": [{"node": "draw", "target": "you", "count": draw_count(m.group(1))}],
            }
        }
    if pid == "P003_destroy":
        return {
            "spell": {
                "targets": "targetCreature",
                "effects": [{"node": "destroy", "target": "targetCreature"}],
            }
        }
    if pid == "P004_counter":
        return {
            "spell": {
                "targets": "targetSpell",
                "effects": [{"node": "counter", "target": "targetSpell"}],
            }
        }
    if pid == "P005_gainlife_spell":
        return {
            "spell": {
                "targets": "none",
                "effects": [
                    {"node": "gainLife", "target": "you", "amount": word_number(m.group(1))}
                ],
            }
        }
    if pid == "P006_etb_draw":
        return {
            "ability": {
                "kind": "triggered",
                "trigger": {"on": "entersBattlefield", "scope": "self"},
                "effects": [{"node": "draw", "target": "you", "count": draw_count(m.group(2))}],
            }
        }
    if pid == "P007_dies_draw":
        return {
            "ability": {
                "kind": "triggered",
                "trigger": {"on": "dies", "scope": "self"},
                "effects": [{"node": "draw", "target": "you", "count": draw_count(m.group(2))}],
            }
        }
    if pid == "P008_leaves_draw":
        return {
            "ability": {
                "kind": "triggered",
                "trigger": {"on": "leavesBattlefield", "scope": "self"},
                "effects": [{"node": "draw", "target": "you", "count": draw_count(m.group(2))}],
            }
        }
    if pid == "P009_attacks_draw":
        return {
            "ability": {
                "kind": "triggered",
                "trigger": {"on": "attacks", "scope": "self"},
                "effects": [{"node": "draw", "target": "you", "count": draw_count(m.group(1))}],
            }
        }
    if pid == "P010_dealsdamage_draw":
        return {
            "ability": {
                "kind": "triggered",
                "trigger": {"on": "dealsDamage", "scope": "self"},
                "effects": [{"node": "draw", "target": "you", "count": draw_count(m.group(1))}],
            }
        }
    if pid == "P011_upkeep_gain":
        scope = "each" if m.group(1).lower() == "each" else "you"
        return {
            "ability": {
                "kind": "triggered",
                "trigger": {"on": "upkeep", "scope": scope},
                "effects": [
                    {"node": "gainLife", "target": "you", "amount": word_number(m.group(2))}
                ],
            }
        }
    if pid == "P012_endstep_draw":
        scope = "each" if m.group(1).lower() == "each" else "you"
        return {
            "ability": {
                "kind": "triggered",
                "trigger": {"on": "endStep", "scope": scope},
                "effects": [{"node": "draw", "target": "you", "count": draw_count(m.group(2))}],
            }
        }
    if pid == "P013_draw_gain":
        return {
            "ability": {
                "kind": "triggered",
                "trigger": {"on": "draw", "scope": "you"},
                "effects": [
                    {"node": "gainLife", "target": "you", "amount": word_number(m.group(1))}
                ],
            }
        }
    if pid == "P014_anthem":
        return {
            "ability": {
                "kind": "static",
                "static": "pump",
                "target": "otherCreaturesYouControl",
                "power": int(m.group(1)),
                "toughness": int(m.group(2)),
                "duration": "indefinite",
            }
        }
    if pid == "P015_intervening_controls":
        perm = subtype_to_perm_id(m.group(3))
        return {
            "ability": {
                "kind": "triggered",
                "trigger": {"on": "entersBattlefield", "scope": "self"},
                "effects": [{"node": "draw", "target": "you", "count": draw_count(m.group(4))}],
                "interveningIf": {"condition": "controls", "permanent": perm},
            }
        }
    if pid == "P016_delayed_endstep":
        return {
            "ability": {
                "kind": "triggered",
                "trigger": {"on": "attacks", "scope": "self"},
                "effects": [{"node": "draw", "target": "you", "count": draw_count(m.group(1))}],
                "delayUntil": "endStep",
            }
        }
    if pid == "P017_lose_life_opponents":
        return {
            "spell": {
                "targets": "none",
                "effects": [
                    {
                        "node": "loseLife",
                        "target": "eachOpponent",
                        "amount": word_number(m.group(1)),
                    }
                ],
            }
        }
    if pid == "P018_damage_spell":
        raw = m.group(2).strip().lower()
        if dsl_at_least(dsl, "0.2"):
            # Never-alias rule (v0.2 review): "any target" is its own
            # targeting class (creatures + players), and the spell envelope
            # must equal the effect's target or the engine never prompts.
            tgt = {
                "any target": "targetAny",
                "target creature": "targetCreature",
                "target player": "targetPlayer",
                "target opponent": "targetOpponent",
            }[raw]
            targets = tgt
        else:
            tgt_map = {
                "any target": "targetCreature",
                "target creature": "targetCreature",
                "target player": "targetPlayer",
                "target opponent": "targetOpponent",
            }
            tgt = tgt_map.get(raw, "targetCreature")
            targets = "targetCreature" if tgt == "targetCreature" else "none"
        return {
            "spell": {
                "targets": targets,
                "effects": [{"node": "damage", "target": tgt, "amount": int(m.group(1))}],
            }
        }
    if pid == "P019_token":
        nword = m.group(1).lower()
        count = 1 if nword in ("a", "an", "one") else (2 if nword == "two" else (3 if nword == "three" else int(nword) if nword.isdigit() else 1))
        pt = m.group(2)
        p, t = pt.split("/")
        subtype = m.group(3)
        kws = []
        if m.group(4):
            extra = m.group(4).strip().lower()
            if "flying" in extra:
                kws.append("flying")
        return {
            "spell": {
                "targets": "none",
                "effects": [
                    {
                        "node": "createToken",
                        "name": f"{subtype} Token",
                        "power": int(p),
                        "toughness": int(t),
                        "types": ["Creature"],
                        "subtypes": [subtype],
                        "keywords": kws,
                        "count": count,
                        "target": "you",
                    }
                ],
            }
        }
    if pid == "P020_counters":
        nword = m.group(1).lower()
        count = 1 if nword in ("a", "an", "one") else (2 if nword == "two" else (3 if nword == "three" else int(nword) if nword.isdigit() else 1))
        tgt = "targetCreature" if "target creature" in m.group(2).lower() else "self"
        return {
            "spell": {
                "targets": "targetCreature" if tgt == "targetCreature" else "none",
                "effects": [{"node": "addCounters", "kind": "p1p1", "count": count, "target": tgt}],
            }
        }
    if pid == "P021_movezone":
        verb = m.group(1).lower()
        dest = "hand" if verb == "return" else "exile"
        return {
            "spell": {
                "targets": "targetCreature",
                "effects": [{"node": "moveZone", "target": "targetCreature", "destination": dest}],
            }
        }
    if pid == "P028_exile_target_creature":
        return {
            "spell": {
                "targets": "targetCreature",
                "effects": [{"node": "moveZone", "target": "targetCreature", "destination": "exile"}],
            }
        }
    if pid == "P022_modal":
        # Modal text needs multi-sentence option splitting; the sentence-level
        # match only detects it. Full modes assembly happens in parse_text().
        return {"modal_detected": True, "sentence": sentence}
    if pid == "P025_destroy_all":
        return {
            "spell": {
                "targets": "none",
                "effects": [{"node": "destroyAll", "target": "eachCreature"}],
            }
        }
    if pid == "P026_commander_trigger":
        return {
            "ability": {
                "kind": "triggered",
                "trigger": {"on": "entersBattlefield", "scope": "self"},
                "interveningIf": {"condition": "controlsCommander"},
                "effects": [{"node": "draw", "target": "you",
                             "count": draw_count(m.group(3))}],
            }
        }
    if pid == "P027_replacement_dies_exile":
        return {
            "ability": {
                "kind": "replacement",
                "replaces": {"event": "dies", "scope": "self"},
                "instead": {"node": "moveZone", "destination": "exile"},
                "duration": "indefinite",
            }
        }
    if pid == "P029_enters_tapped":
        return {
            "ability": {
                "kind": "replacement",
                "replaces": {"event": "entersBattlefield", "scope": "self"},
                "instead": {"node": "enterTapped"},
                "duration": "indefinite",
            }
        }
    if pid == "P030_battleland":
        return {
            "ability": {
                "kind": "replacement",
                "replaces": {"event": "entersBattlefield", "scope": "self"},
                "instead": {"node": "enterTapped"},
                "duration": "indefinite",
                "unless": {
                    "condition": "controls",
                    "selector": {"of": "permanent", "types": ["Land"], "supertypes": ["Basic"]},
                    "atLeast": 2,
                },
            }
        }
    if pid == "P031_checkland":
        sub1, sub2 = m.group(1), m.group(2)
        return {
            "ability": {
                "kind": "replacement",
                "replaces": {"event": "entersBattlefield", "scope": "self"},
                "instead": {"node": "enterTapped"},
                "duration": "indefinite",
                "unless": {
                    "condition": "any",
                    "of": [
                        {"condition": "controls",
                         "selector": {"of": "permanent", "types": ["Land"], "subtypes": [sub1]}, "atLeast": 1},
                        {"condition": "controls",
                         "selector": {"of": "permanent", "types": ["Land"], "subtypes": [sub2]}, "atLeast": 1},
                    ],
                },
            }
        }
    if pid == "P032_fastland":
        return {
            "ability": {
                "kind": "replacement",
                "replaces": {"event": "entersBattlefield", "scope": "self"},
                "instead": {"node": "enterTapped"},
                "duration": "indefinite",
                "unless": {
                    "condition": "not",
                    "of": {
                        "condition": "controls",
                        "selector": {"of": "permanent", "types": ["Land"], "other": True},
                        "atLeast": 3,
                    },
                },
            }
        }
    if pid == "P033_enters_with_counters":
        count = parse_count(m.group(1))
        return {
            "ability": {
                "kind": "replacement",
                "replaces": {"event": "entersBattlefield", "scope": "self"},
                "instead": {"node": "enterWithCounters", "kind": "p1p1", "amount": count},
                "duration": "indefinite",
            }
        }
    if pid == "P034_commander_mana":
        return {
            "ability": {
                "kind": "activated",
                "costs": [{"cost": "tap"}],
                "effects": [{"node": "addManaIdentity", "target": {"controller": "you", "of": "player"}}],
            }
        }
    if pid == "P035_treasure_token":
        count = parse_count(m.group(1))
        return {
            "spell": {
                "targets": "none",
                "effects": [{"node": "createToken", "predefined": "Treasure",
                             "target": {"controller": "you", "of": "player"}, "count": count}],
            }
        }
    if pid == "P036_equip":
        return {
            "ability": {
                "kind": "keyword",
                "keyword": "equip",
                "costs": [{"cost": "mana", "amount": m.group(1)}],
            }
        }
    if pid == "P037_equipped_pt":
        return {
            "ability": {
                "kind": "static",
                "static": "modifyPT",
                "affected": {"of": "permanent", "relation": "host"},
                "duration": "indefinite",
                "power": int(m.group(1)),
                "toughness": int(m.group(2)),
            }
        }
    if pid == "P038_equipped_keyword":
        tokens = grantable_keyword_tokens(m.group(1))
        if tokens is None:
            return {}
        return {
            "abilities": [
                {
                    "kind": "static",
                    "static": "grantKeyword",
                    "affected": {"of": "permanent", "relation": "host"},
                    "duration": "indefinite",
                    "keyword": kw,
                }
                for kw in tokens
            ]
        }
    if pid == "P039_equipped_pt_and_keyword":
        tokens = grantable_keyword_tokens(m.group(3))
        if tokens is None:
            return {}
        pt_ability = {
            "kind": "static",
            "static": "modifyPT",
            "affected": {"of": "permanent", "relation": "host"},
            "duration": "indefinite",
            "power": int(m.group(1)),
            "toughness": int(m.group(2)),
        }
        keyword_abilities = [
            {
                "kind": "static",
                "static": "grantKeyword",
                "affected": {"of": "permanent", "relation": "host"},
                "duration": "indefinite",
                "keyword": kw,
            }
            for kw in tokens
        ]
        return {"abilities": [pt_ability] + keyword_abilities}
    if pid == "P040_sol_ring_two_colorless":
        return {
            "ability": {
                "kind": "activated",
                "costs": [{"cost": "tap"}],
                "effects": [
                    {"node": "addMana", "color": "C", "amount": 2,
                     "target": {"controller": "you", "of": "player"}},
                ],
            }
        }
    if pid == "P041_activated_draw":
        return _activated_fragment(m.group(1), [
            {"node": "draw", "target": {"controller": "you", "of": "player"},
             "count": draw_count(m.group(2))}])
    if pid == "P042_activated_pump":
        return _activated_fragment(m.group(1), [
            {"node": "pump", "target": _team_or_self(m.group(2)), "power": int(m.group(3)),
             "toughness": int(m.group(4)), "duration": "untilEndOfTurn"}])
    if pid == "P043_activated_keyword":
        tokens = grantable_keyword_tokens(m.group(3))
        if tokens is None or len(tokens) != 1:
            return {}
        return _activated_fragment(m.group(1), [
            {"node": "grantKeyword", "target": _team_or_self(m.group(2)), "keyword": tokens[0],
             "duration": "untilEndOfTurn"}])
    if pid == "P044_mana_either":
        first, second = m.group(1).upper(), m.group(2).upper()
        if first == second:
            return {}
        return _activated_fragment("{T}", [
            {"node": "addMana", "color": first, "orColors": [second],
             "target": {"controller": "you", "of": "player"}}])
    if pid == "P045_mana_pair":
        first, second = m.group(2).upper(), m.group(3).upper()
        costs = parse_activation_costs(m.group(1))
        if first == second or costs is None or sorted(c["cost"] for c in costs) != ["mana", "tap"]:
            return {}
        return _activated_fragment(m.group(1), [
            {"node": "addMana", "color": color, "target": {"controller": "you", "of": "player"}}
            for color in (first, second)])
    if pid == "P046_spell_grant_artifact_or_creature":
        tokens = grantable_keyword_tokens(m.group(1))
        if tokens is None or len(set(tokens)) != len(tokens):
            return {}
        return {
            "spell": {
                "targets": "targetArtifactOrCreatureYouControl",
                "effects": [{"node": "grantKeyword", "keywords": tokens, "duration": "untilEndOfTurn",
                             "target": {"anyTypes": ["Artifact", "Creature"], "controller": "you",
                                        "mode": "target", "of": "permanent"}}],
            }
        }
    if pid == "P047_spell_damage_each_opposing_creature":
        return {
            "spell": {
                "targets": "none",
                "effects": [{"node": "damage", "amount": int(m.group(1)),
                             "target": {"controller": "opponent", "mode": "each", "of": "permanent",
                                        "types": ["Creature"]}}],
            }
        }
    if pid == "P048_first_main_phase_mana":
        symbols = [c.upper() for c in re.findall(r"\{([WUBRGC])\}", m.group(1), re.IGNORECASE)]
        if len(set(symbols)) != 1:
            return {}
        return {
            "ability": {
                "kind": "triggered",
                "trigger": {"on": "firstMainPhase", "source": {"controller": "you", "of": "any"}},
                "effects": [{"node": "addMana", "color": symbols[0], "amount": len(symbols),
                             "target": {"controller": "you", "of": "player"}}],
            }
        }
    if pid in ("P049_search_spell", "P050_search_activated", "P051_search_enters"):
        effect = build_search(m)
        if effect is None:
            return {}
        if isinstance(effect, Refused):
            return {"missing": {"construct": effect.construct, "oraclePhrase": sentence.strip(),
                                "proposedNodeShape": {"note": effect.reason}}}
        if pid == "P049_search_spell":
            return {"spell": {"targets": "none", "effects": [effect]}}
        if pid == "P050_search_activated":
            return _activated_fragment(m.group(1), [effect])
        return {"ability": {"kind": "triggered",
                            "trigger": {"on": "entersBattlefield", "source": {"self": True}},
                            "effects": [effect]}}
    if pid == "P053_cost_modifier":
        built = build_cost_modifier(m, dsl=dsl)
        if built is None:
            return {}
        if isinstance(built, Refused):
            return {"missing": {"construct": built.construct, "oraclePhrase": sentence.strip(),
                                "proposedNodeShape": {"note": built.reason}}}
        if "abilityCost" in built:               # belongs to the activated ability before it on its line
            return {"abilityCost": built["abilityCost"]}
        if "self" in built:
            return {"ability": {SELF_COST_MODIFIER: built["self"]}}
        return {"ability": built["ability"]}
    if pid in ("P064_attach_self_trigger", "P065_spell_target_creature"):
        man = events._manifest()
        built = (trigger_targets.build_attach_self(m, man, dsl) if pid == "P064_attach_self_trigger"
                 else spell_targets.build(m, man, grantable_keyword_tokens))
        if built is None:
            return {}
        if isinstance(built, Refused):
            return {"missing": {"construct": built.construct, "oraclePhrase": sentence.strip(),
                                "proposedNodeShape": {"note": built.reason}}}
        return built if pid == "P065_spell_target_creature" else {"ability": built}
    if pid in (batch2.TRIGGER_ID, batch2.ENTERS_UNLESS_ID):
        read = batch2.read(sentence, dsl)
        return {} if read is None or read[0] != pid else read[1]
    if pid in mana_timing.IDS:
        read = mana_timing.read(sentence, dsl, parse_activation_costs)
        return {} if read is None or read[0] != pid else read[1]
    if pid in batch3.IDS:
        read = batch3.read(sentence, dsl, parse_activation_costs)
        return {} if read is None or read[0] != pid else read[1]
    if pid in batch4.IDS:
        read = batch4.read(sentence, dsl, parse_activation_costs)
        return {} if read is None or read[0] != pid else read[1]
    if pid in batch5.IDS:
        read = batch5.read(sentence, dsl, parse_activation_costs)
        return {} if read is None or read[0] != pid else read[1]
    if pid in batch6.IDS:
        read = batch6.read(sentence, dsl, parse_activation_costs) or batch6.read_joined(sentence, dsl)
        return {} if read is None or read[0] != pid else read[1]
    if pid == batch8.LORD_ID:
        read = batch8.read(sentence, dsl)
        return read[1] if read else {}
    if pid == batch7.ENTERS_TAPPED_ID:
        built = batch7.build_enters_tapped(events._manifest(), dsl)
        return {} if built is None else {"ability": built}
    if pid in GRANT_BUILDERS:
        man = events._manifest()
        fn = GRANT_BUILDERS[pid]
        built = (fn(m, man, dsl, parse_activation_costs) if pid == "P073_activated_tap" else fn(m, man, dsl))
        if built is None:
            return {}
        if isinstance(built, Refused):
            return {"missing": {"construct": built.construct, "oraclePhrase": sentence.strip(),
                                "proposedNodeShape": {"note": built.reason}}}
        return {"abilities": built} if isinstance(built, list) else {"ability": built}
    if pid == "P063_affinity":
        built = build_affinity(m, dsl=dsl)
        if built is None:
            return {}
        if isinstance(built, Refused):
            return {"missing": {"construct": built.construct, "oraclePhrase": sentence.strip(),
                                "proposedNodeShape": {"note": built.reason}}}
        return {"ability": {SELF_COST_MODIFIER: built["self"]}}
    if pid in ("P054_amount_spell", "P055_amount_triggered", "P056_amount_activated"):
        owner = {"P054_amount_spell": "spell", "P055_amount_triggered": "triggered",
                 "P056_amount_activated": "activated"}[pid]
        built = amounts.build(m, owner, dsl=dsl)
        if built is None:
            return {}
        if isinstance(built, Refused):
            return {"missing": {"construct": built.construct, "oraclePhrase": sentence.strip(),
                                "proposedNodeShape": {"note": built.reason}}}
        if owner == "activated":
            return _activated_fragment(built["costs_text"], built["effects"])
        return built
    if pid == "P062_turn_prevention":
        built = prevention.build(m, events._manifest(), dsl)
        if isinstance(built, Refused):
            return {"missing": {"construct": built.construct, "oraclePhrase": sentence.strip(),
                                "proposedNodeShape": {"note": built.reason}}}
        return {"ability": built}
    if pid == "P061_dice_activated":
        built = dice.build_roll("roll " + m.group("roll"), "activated", events._manifest(), dsl)
        if built is None:
            return {}
        if isinstance(built, Refused):
            return {"missing": {"construct": built.construct, "oraclePhrase": sentence.strip(),
                                "proposedNodeShape": {"note": built.reason}}}
        return _activated_fragment(m.group(1), [built])
    if pid in ("P057_keyword_bushido", "P058_self_event_trigger", "P059_watcher_combat_event", "P060_dice_trigger"):
        if pid == "P057_keyword_bushido":
            built = events.build_bushido(m)
        elif pid == "P058_self_event_trigger":
            built = events.build_self(m, dsl=dsl)
        elif pid == "P060_dice_trigger":
            built = events.build_dice_trigger(m, dsl=dsl)
        else:
            built = events.build_watcher(m, dsl=dsl)
        if built is None:
            return {}
        if isinstance(built, Refused):
            return {"missing": {"construct": built.construct, "oraclePhrase": sentence.strip(),
                                "proposedNodeShape": {"note": built.reason}}}
        return {"ability": built}
    if pid == "P052_watcher_enters":
        built = build_watcher_enters(m, dsl=dsl)
        if built is None:
            return {}
        if isinstance(built, Refused):
            return {"missing": {"construct": built.construct, "oraclePhrase": sentence.strip(),
                                "proposedNodeShape": {"note": built.reason}}}
        return {"ability": built}
    if pid == "P023_until_eot_team":
        # A one-turn team pump is what a spell DOES (a `pump` effect), not a static ability: the sentence stands
        # alone on an instant or sorcery. A permanent card with a top-level spell is refused downstream.
        return {"spell": {"targets": "none", "effects": [
            {"node": "pump", "target": "creaturesYouControl", "power": int(m.group(1)),
             "toughness": int(m.group(2)), "duration": "untilEndOfTurn"}]}}
    if pid == "P024_anthem_yours":
        return {
            "ability": {
                "kind": "static",
                "static": "pump",
                "target": "creaturesYouControl",
                "power": int(m.group(1)),
                "toughness": int(m.group(2)),
                "duration": "indefinite",
            }
        }
    raise ValueError(f"unknown pattern {pid}")


def _activated_fragment(cost_text: str, effects: list[dict]) -> dict:
    costs = parse_activation_costs(cost_text)
    if costs is None:
        return {}
    return {"ability": {"kind": "activated", "costs": costs, "effects": effects}}


def _team_or_self(team_phrase: str | None) -> dict:
    """P042/P043 subject: "Creatures you control" (captured) or the source itself."""
    if team_phrase is None:
        return {"self": True}
    return {"controller": "you", "mode": "each", "of": "permanent", "types": ["Creature"]}
