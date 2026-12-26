"""Pattern parser: sentence-level data-driven patterns producing DSL nodes.

Each pattern is DATA (dict) with its own test and sample cards (see
tests/test_patterns.py and tests/golden/golden_100.json). The parser never
guesses: a sentence matching no pattern is residue. Residue goes to the
LLM stage (offline, cached) or becomes unparseable with a missing-node
record. Partial abilities are never emitted.
"""

from __future__ import annotations

import re
from collections import Counter

from .keywords import KEYWORD_PHRASES
from .search import CLAUSE as _SEARCH_CLAUSE, Refused, build_search
from .watchers import REGEX as WATCHER_REGEX, build_watcher_enters
from .cost_modifiers import AFFINITY_REGEX, REGEX as COST_MODIFIER_REGEX, build_affinity, build_cost_modifier
from . import (activated_extras, amounts, batch2, batch3, batch4, batch5, batch6, batch7, batch8, batch9, batch10, batch11, batch12, batch13, batch14, auras, choices, exile_play, x_costs, dice, events, grants, mana_timing, other_casts, optional, prevention, spell_targets, group_bonus, mixed_mana, pay_reveal, token_copy, attack_goad, creature_grants, planeswalkers, chosen_destroy, library_top, class_levels, monarch_sneak, stack_copies, attack_duty, sagas, prepared,
               trigger_targets)
from .version import dsl_at_least

NUMBER_WORDS: dict[str, int] = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}


def parse_count(token: str) -> int | None:
    token = token.strip().lower()
    if token in NUMBER_WORDS:
        return NUMBER_WORDS[token]
    if token == "a card":
        return 1
    m = re.match(r"^(\d+)$", token)
    if m:
        return int(m.group(1))
    m = re.match(r"^(\d+)\s+cards?$", token)
    if m:
        return int(m.group(1))
    if token in ("a card", "two cards", "three cards"):
        return {"a card": 1, "two cards": 2, "three cards": 3}[token]
    return None


def subtype_to_perm_id(subtype_phrase: str) -> str:
    """Map 'a Bear' / 'an Elf' to a canonical permanent id ('bear')."""
    s = subtype_phrase.strip().lower()
    s = re.sub(r"^(a|an)\s+", "", s)
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s or "unknown"


def grantable_keyword_tokens(text: str) -> list[str] | None:
    """Split a comma/and-joined keyword list ('trample', 'trample and lifelink', 'flying, first"
    strike, and double strike') into engine keyword tokens via keywords.KEYWORD_PHRASES -- the same
    table extract_keywords() uses for plain keyword lines, so "grantable" here means exactly what a
    bare keyword line would accept. Returns None if the list is empty or any phrase in it isn't in
    that table (manifest-ungrantable, like protection or landwalk, or just not a keyword at all): the
    caller then leaves the whole sentence as residue rather than emitting a partial grant (C4).
    """
    norm = text.strip().lower()
    norm = norm.replace(", and ", ", ").replace(" and ", ", ")
    phrases = [p.strip() for p in norm.split(",") if p.strip()]
    if not phrases:
        return None
    tokens: list[str] = []
    for p in phrases:
        if p not in KEYWORD_PHRASES:
            return None
        tokens.append(KEYWORD_PHRASES[p])
    return tokens


# Activation cost list "<cost>[, <cost>]*" for P041+ (0.12, ruling 2026-11-27-a81c4fc item 2): one mana
# cost, {T}, paying life (0.15 search fetch lands) and sacrificing the source itself, each at most once. Anything else -> None -> residue (C4).
_MANA_COST_RE = re.compile(r"(?:\{(?:[0-9]+|[WUBRGC])\})+", re.IGNORECASE)
_SACRIFICE_SELF_RE = re.compile(r"Sacrifice (?:~|this (?:artifact|creature|enchantment|land|Equipment))", re.IGNORECASE)
_PAY_LIFE_RE = re.compile(r"Pay ([1-9][0-9]*) life", re.IGNORECASE)


# The cost prefix a P041+ regex captures: only cost-shaped parts, so a trigger ("When ...: ") never matches.
_COST_PART = r'(?:(?:\{(?:[0-9]+|[WUBRGCT])\})+|Sacrifice [^,:"]+|Pay [1-9][0-9]* life)'
_COSTS = rf"({_COST_PART}(?:, {_COST_PART})*)"


def parse_activation_costs(text: str) -> list[dict] | None:
    costs: list[dict] = []
    for part in text.split(", "):
        if part.upper() == "{T}":
            cost = {"cost": "tap"}
        elif _SACRIFICE_SELF_RE.fullmatch(part):
            cost = {"cost": "sacrifice", "selector": {"self": True}}
        elif _PAY_LIFE_RE.fullmatch(part):
            cost = {"cost": "payLife", "amount": int(_PAY_LIFE_RE.fullmatch(part).group(1))}
        elif _MANA_COST_RE.fullmatch(part):
            cost = {"cost": "mana", "amount": part.upper()}
        else:
            return None
        if any(c["cost"] == cost["cost"] for c in costs):
            return None
        costs.append(cost)
    return costs


PATTERNS: list[dict] = [
    {
        "id": "P001_land_mana",
        "description": "{T}: Add {color}. -> activated tap->addMana",
        "regex": r"^\{T\}: Add \{([WUBRGC])\}\.$",
        "kind": "activated",
        "samples": ["Plains", "Island"],
    },
    {
        "id": "P002_draw_spell",
        "description": "Draw N cards. -> spell draw you N",
        "regex": r"^Draw (a card|one card|two cards|three cards|\d+ cards?)\.$",
        "kind": "spell",
        "samples": ["Divination"],
    },
    {
        "id": "P003_destroy",
        "description": "Destroy target creature. -> spell destroy",
        "regex": r"^Destroy target creature\.$",
        "kind": "spell",
        "samples": ["Murder"],
    },
    {
        "id": "P004_counter",
        "description": "Counter target spell. -> spell counter",
        "regex": r"^Counter target spell\.$",
        "kind": "spell",
        "samples": ["Cancel"],
    },
    {
        "id": "P005_gainlife_spell",
        "description": "You gain N life. -> spell gainLife you N",
        "regex": r"^You gain (\d+|one|two|three) life\.$",
        "kind": "spell",
        "samples": ["Healing Salve (gain part)"],
    },
    {
        "id": "P006_etb_draw",
        "description": "When ~ enters the battlefield, draw N. -> triggered ETB",
        "regex": r"^(When|Whenever) ~ enters the battlefield, draw (a card|one card|two cards|three cards|\d+ cards?)\.$",
        "kind": "triggered",
        "samples": ["Rune Mare", "Sage Owl"],
    },
    {
        "id": "P007_dies_draw",
        "description": "When ~ dies, draw N.",
        "regex": r"^(When|Whenever) ~ dies, draw (a card|one card|two cards|three cards|\d+ cards?)\.$",
        "kind": "triggered",
        "samples": ["Mire Imp"],
    },
    {
        "id": "P008_leaves_draw",
        "description": "When ~ leaves the battlefield, draw N.",
        "regex": r"^(When|Whenever) ~ leaves the battlefield, draw (a card|one card|two cards|three cards|\d+ cards?)\.$",
        "kind": "triggered",
        "samples": ["Fleeing Scout"],
    },
    {
        "id": "P009_attacks_draw",
        "description": "Whenever ~ attacks, draw N.",
        "regex": r"^Whenever ~ attacks, draw (a card|one card|two cards|three cards|\d+ cards?)\.$",
        "kind": "triggered",
        "samples": ["War Herald"],
    },
    {
        "id": "P010_dealsdamage_draw",
        "description": "Whenever ~ deals damage, draw N.",
        "regex": r"^Whenever ~ deals damage, draw (a card|one card|two cards|three cards|\d+ cards?)\.$",
        "kind": "triggered",
        "samples": ["Blood Scribe"],
    },
    {
        "id": "P011_upkeep_gain",
        "description": "At the beginning of each upkeep, you gain N life.",
        "regex": r"^At the beginning of (each|your) upkeep, you gain (\d+|one|two|three) life\.$",
        "kind": "triggered",
        "samples": ["Dawn Priest"],
    },
    {
        "id": "P012_endstep_draw",
        "description": "At the beginning of each end step, draw N.",
        "regex": r"^At the beginning of (each|your) end step, draw (a card|one card|two cards|three cards|\d+ cards?)\.$",
        "kind": "triggered",
        "samples": ["Omen Heron (part 1)"],
    },
    {
        "id": "P013_draw_gain",
        "description": "Whenever you draw a card, you gain N life.",
        "regex": r"^Whenever you draw a card, you gain (\d+|one|two|three) life\.$",
        "kind": "triggered",
        "samples": ["Omen Heron (part 2)"],
    },
    {
        "id": "P014_anthem",
        "description": "Other creatures you control get +P/+T.",
        "regex": r"^Other creatures you control get \+(\d+)/\+(\d+)\.$",
        "kind": "static",
        "samples": ["Anthem Bearer", "Glorious Anthem"],
    },
    {
        "id": "P015_intervening_controls",
        "description": "When ~ ETB, if you control a X, draw N. -> interveningIf controls",
        "regex": r"^(When|Whenever) ~ enters the battlefield, if you control (a|an) ([A-Za-z][A-Za-z ]*?), draw (a card|one card|two cards|three cards|\d+ cards?)\.$",
        "regex02": r"^(When|Whenever) ~ enters the battlefield, if you control (a|an) ((?!commander\b)[A-Za-z][A-Za-z ]*?), draw (a card|one card|two cards|three cards|\d+ cards?)\.$",
        "kind": "triggered_if",
        "samples": ["Loyal Squire"],
    },
    {
        "id": "P016_delayed_endstep",
        "description": "Whenever ~ attacks, draw N at end of turn. -> delayUntil endStep",
        "regex": r"^Whenever ~ attacks, draw (a card|one card|two cards|three cards|\d+ cards?) at (end of turn|the beginning of the next end step)\.$",
        "kind": "triggered_delayed",
        "samples": ["Dusk Rogue"],
    },
    {
        "id": "P017_lose_life_opponents",
        "description": "Each opponent loses N life. -> loseLife eachOpponent (engine-unsupported)",
        "regex": r"^Each opponent loses (\d+|one|two|three) life\.$",
        "kind": "spell_loselife",
        "samples": ["Blood Artist trigger part"],
    },
    {
        "id": "P018_damage_spell",
        "description": "~ deals N damage to ... -> damage (engine-unsupported)",
        "regex": r"^~ deals (\d+) damage to (any target|target creature|target player|target opponent)\.$",
        "kind": "spell_damage",
        "samples": ["Lightning Bolt shape"],
    },
    {
        "id": "P019_token",
        "description": "Create N token(s) -> createToken (engine-unsupported)",
        "regex": r"^Create (a|an|one|two|three|\d+) (\d+/\d+) ([A-Za-z]+) creature tokens?(?: with (flying))?\.$",
        "kind": "spell_token",
        "samples": ["Raise the Alarm shape"],
    },
    {
        "id": "P020_counters",
        "description": "Put N +1/+1 counters ... -> addCounters (engine-unsupported)",
        "regex": r"^Put (a|an|one|two|three|\d+) \+1/\+1 counters? on (target creature|~)\.$",
        "kind": "spell_counters",
        "samples": [" Hunger of the Howlpack shape"],
    },
    {
        "id": "P021_movezone",
        "description": "Return target creature to its owner's hand -> moveZone (engine-unsupported). Exile is P028; a mana-value clause has no DSL slot (C4).",
        "regex": r"^(Return) target creature to its owner's hand\.$",
        "kind": "spell_movezone",
        "samples": ["Unsummon shape"],
    },
    {
        "id": "P022_modal",
        "description": "Choose one — ... -> modes (engine-unsupported)",
        "regex": r"^Choose one —",
        "kind": "modal",
        "samples": ["Charm cycle"],
    },
    {
        "id": "P023_until_eot_team",
        "description": "Creatures you control get +P/+T until end of turn. -> spell effect `pump` on creaturesYouControl, untilEndOfTurn"
                       " (O-18: it was a static `pump`, a pre-0.6 shape).",
        "regex": r"^Creatures you control get \+(\d+)/\+(\d+) until end of turn\.$",
        "kind": "spell",
        "samples": ["Glorious Charge"],
    },
    {
        "id": "P024_anthem_yours",
        "description": "Creatures you control get +P/+T. (enchantment anthem)",
        "regex": r"^Creatures you control get \+(\d+)/\+(\d+)\.$",
        "kind": "static",
        "samples": ["Glorious Anthem (true text)"],
    },
    {
        "id": "P025_destroy_all",
        "description": "Destroy all creatures. -> spell destroyAll (0.2+)",
        "regex": r"^Destroy all creatures\.$",
        "kind": "spell_destroyall",
        "samples": ["Wrath of God"],
        "since": "0.2",
    },
    {
        "id": "P026_commander_trigger",
        "description": "ETB, if you control a commander, draw N. -> triggered interveningIf controlsCommander (0.2+)",
        "regex": r"^(When|Whenever) ~ enters the battlefield, if you control (your) commander, draw (a card|one card|two cards|three cards|\d+ cards?)\.$",
        "kind": "triggered_commander",
        "samples": ["Fierce Cub"],
        "since": "0.2",
    },
    {
        "id": "P027_replacement_dies_exile",
        "description": "If ~ would die, exile it instead. -> replacement dies/self/moveZone-exile (0.2+)",
        "regex": r"^If ~ would die, exile it instead\.$",
        "kind": "replacement",
        "samples": ["Regenerate Shape"],
        "since": "0.2",
    },
    {
        "id": "P028_exile_target_creature",
        "description": "Exile target creature. -> spell moveZone exile targetCreature",
        "regex": r"^Exile target creature\.$",
        "kind": "spell_movezone",
        "samples": ["Path to Exile (first sentence only)"],
    },
    {
        "id": "P029_enters_tapped",
        "description": "~/This land enters tapped (with or without 'the battlefield'). -> replacement"
                       " entersBattlefield/self/enterTapped (0.11; unconditional only -- P030-P032 have an unless)",
        "regex": r"^(?:~|This land) enters(?: the battlefield)? tapped\.$",
        "kind": "replacement",
        "samples": ["Gruul Turf", "Mosswort Bridge", "Path of Ancestry"],
        "since": "0.11",
    },
    {
        "id": "P030_battleland",
        "description": "~/This land enters tapped unless you control two or more basic lands. -> replacement"
                       " entersBattlefield/self/enterTapped, unless controls>=2 basic Land (0.11). Narrowest match:"
                       " 'basic' is required -- 'two or more lands' (non-basic) is a different, unsupported shape.",
        "regex": r"^(?:~|This land) enters(?: the battlefield)? tapped unless you control two or more basic lands\.$",
        "kind": "replacement",
        "samples": ["Cinder Glade", "Radiant Summit"],
        "since": "0.11",
    },
    {
        "id": "P031_checkland",
        "description": "~/This land enters tapped unless you control a <Subtype> or a <Subtype>. -> replacement"
                       " entersBattlefield/self/enterTapped, unless any(controls>=1 <Subtype> Land, ...) (0.11)",
        "regex": r"^(?:~|This land) enters(?: the battlefield)? tapped unless you control an? ([A-Z][a-z]+) or an? ([A-Z][a-z]+)\.$",
        "kind": "replacement",
        "samples": ["Clifftop Retreat", "Cori Mountain Monastery"],
        "since": "0.11",
    },
    {
        "id": "P032_fastland",
        "description": "~/This land enters tapped unless you control two or fewer other lands. -> replacement"
                       " entersBattlefield/self/enterTapped, unless not(controls>=3 other Land) (0.11)",
        "regex": r"^(?:~|This land) enters(?: the battlefield)? tapped unless you control two or fewer other lands\.$",
        "kind": "replacement",
        "samples": ["Darkslick Shores shape"],
        "since": "0.11",
    },
    {
        "id": "P033_enters_with_counters",
        "description": "~ enters the battlefield with N +1/+1 counters on it. -> replacement entersBattlefield/"
                       "self/enterWithCounters, fixed N>=1 (0.11; an X-based count has no DSL slot, C4)",
        "regex": r"^~ enters(?: the battlefield)? with (a|an|one|two|three|four|five|six|seven|eight|nine|ten|\d+) "
                 r"\+1/\+1 counters? on it\.$",
        "kind": "replacement",
        "samples": ["Spike Feeder shape"],
        "since": "0.11",
    },
    {
        "id": "P034_commander_mana",
        "description": "{T}: Add one mana of any color in your commander's color identity. -> activated"
                       " tap->addManaIdentity (0.12; v06-selector target, D1)",
        "regex": r"^\{T\}: Add one mana of any color in your commander's color identity\.$",
        "kind": "activated",
        "samples": ["Command Tower", "Arcane Signet"],
        "since": "0.12",
    },
    {
        "id": "P035_treasure_token",
        "description": "Create (a|N) Treasure token(s). -> spell createToken predefined=Treasure (0.12; v06-selector"
                       " target, D2 -- other predefined tokens (Food, Clue, Blood, ...) are not in 0.12)",
        "regex": r"^Create (a|an|one|two|three|\d+) Treasure tokens?\.$",
        "kind": "spell_token",
        "samples": ["Gimli of the Glittering Caves (the combat-damage half is a different, X-less shape; "
                    "this covers a bare 'Create a Treasure token.' sentence)"],
        "since": "0.12",
    },
    {
        "id": "P036_equip",
        "description": "Equip {cost}. -> keyword equip, costs=[{cost:mana,amount:<cost>}] (0.6; engine 0.3.5"
                       " slice AE, ruling f6ebf39). equipNeedsEquipmentSubtype is checked by the engine from the"
                       " card's own subtypes, not emitted here. 'Equip legendary creature {N}', 'equip commander"
                       " {N}', and non-default 'equip only as a sorcery' variants have no slot (C4) and stay residue.",
        "regex": r"^Equip ((?:\{(?:[0-9]+|[WUBRGC])\})+)\.$",
        "kind": "keyword",
        "samples": ["Shadowspear", "Orcrist, Goblin-cleaver", "Trailblazer's Boots"],
        "since": "0.6",
    },
    {
        "id": "P066_static_grants",
        "description": "<subject> <predicate>[, <predicate>]* [and <predicate>]. with an optional \"As long as equipped"
                       " creature is <quality>, it\" / \"During your turn,\" / \"As long as you control a <noun>,\" / \"As"
                       " long as this card is in your graveyard [and you control a <noun>],\" prefix -> one static per"
                       " item: modifyPT, grantKeyword (any manifest keyword, protection from colours or the commander"
                       " quality, landwalk, ward {N}), grantAbility (a quoted ability), changeTypes (\"is a <Subtype> in"
                       " addition to its other types\") (DSL 0.25; engine 0.3.36; ruling f8029c7-batch1). Fires only on a"
                       " sentence with a batch-1 word (`grants.ACCEPT`), so P037-P039 keep every other sentence.",
        "regex": grants.STATIC_REGEX,
        "accept": grants.ACCEPT,
        "kind": "static",
        "samples": ["Lightning Greaves", "Akroma's Memorial", "Konda's Hatamoto", "Anger", "Wrench", "Mirror Shield"],
        "since": "0.25",
    },
    {
        "id": "P067_keyword_line",
        "description": "Protection from <colour>[ and from <colour>]* | <land type>walk | nonbasic landwalk. -> keyword"
                       " abilities (protection: one per colour, 702.16g) (DSL 0.25; engine 0.3.36).",
        "regex": grants.KEYWORD_LINE_REGEX,
        "kind": "keyword",
        "samples": ["Hand of Honor"],
        "since": "0.25",
    },
    {
        "id": "P068_equip_quality",
        "description": "Equip legendary creature | commander | <creature type> {cost}. -> keyword equip with a `target`"
                       " quality (702.6c; DSL 0.25; engine 0.3.36).",
        "regex": grants.EQUIP_REGEX,
        "kind": "keyword",
        "samples": ["Brotherhood Regalia", "Commander's Plate", "Dúnedain Blade"],
        "since": "0.25",
    },
    {
        "id": "P069_attacks_it_gains",
        "description": "Whenever a|an|another <noun> you control attacks, it gains <keyword list> until end of turn. ->"
                       " watcher on attacks, grantKeyword on the trigger object (DSL 0.25; engine 0.3.36).",
        "regex": grants.ATTACKS_GAINS_REGEX,
        "kind": "triggered",
        "samples": ["Atarka, World Render"],
        "since": "0.25",
    },
    {
        "id": "P070_trigger_group_pump",
        "description": "When|Whenever ~ attacks|blocks|becomes blocked|enters, <group> you control get +N/+M until end of"
                       " turn. -> a triggered pump on each of the group, locked at resolution (611.2c; DSL 0.25).",
        "regex": grants.GROUP_PUMP_REGEX,
        "kind": "triggered",
        "samples": ["Nagao, Bound by Honor"],
        "since": "0.25",
    },
    {
        "id": "P071_attach_then_grant",
        "description": "P064's attach-self trigger. That creature gains <keyword list> until end of turn. -> the attach,"
                       " then grantKeyword on the chosen target (the only two-effect trigger; DSL 0.25; engine 0.3.36)."
                       " The two sentences are joined by `grants.join_attach_then_grant` before the patterns run.",
        "regex": grants.ATTACH_THEN_GRANT_REGEX,
        "kind": "triggered",
        "samples": ["Celestial Armor", "Silver Shroud Costume"],
        "since": "0.25",
    },
    {
        "id": "P072_partner_destroy",
        "description": "Whenever a creature with <keyword> blocks or becomes blocked by ~|this creature, destroy that"
                       " creature. -> trigger blocks/becomesBlocked with `partner`, destroy the trigger object (DSL 0.25).",
        "regex": grants.PARTNER_REGEX,
        "kind": "triggered",
        "samples": ["Mirror Shield (inside its quoted ability)"],
        "since": "0.25",
    },
    {
        "id": "P073_activated_tap",
        "description": "<costs>: Tap target <noun>. -> activated `tap` on a target word of `activatedTargets.tap` (DSL 0.25).",
        "regex": grants.TAP_REGEX,
        "kind": "activated",
        "samples": ["Wrench (inside its quoted ability)"],
        "since": "0.25",
    },
    {
        "id": "P037_equipped_pt",
        "description": "Equipped creature gets +N/+M. -> static modifyPT, affected=host, duration=indefinite"
                       " (0.6; engine 0.3.5 slice AE). Negative/variable deltas have no slot (C4) and stay residue.",
        "regex": r"^Equipped creature gets \+(\d+)/\+(\d+)\.$",
        "kind": "static",
        "samples": ["Argentum Armor"],
        "since": "0.6",
    },
    {
        "id": "P038_equipped_keyword",
        "description": "Equipped creature has <keyword>[, <keyword>]* [and <keyword>]. -> one grantKeyword static"
                       " per listed keyword, affected=host, duration=indefinite (0.6; engine 0.3.5 slice AE)."
                       " Only fires when every listed phrase is in keywords.KEYWORD_PHRASES (the same table"
                       " extract_keywords() uses) -- a manifest-ungrantable or unrecognised phrase (e.g. 'protection"
                       " from ...', 'nonbasic landwalk') leaves the whole sentence as residue (C4).",
        "regex": r"^Equipped creature has (.+)\.$",
        "kind": "static",
        "samples": ["Trailblazer's Boots (negative case: 'nonbasic landwalk' isn't grantable, stays residue)"],
        "since": "0.6",
    },
    {
        "id": "P039_equipped_pt_and_keyword",
        "description": "Equipped creature gets +N/+M and has <keyword list>. -> one modifyPT + one grantKeyword per"
                       " listed keyword, all host-affected/indefinite, emitted atomically as a list of abilities"
                       " (0.6; engine 0.3.5 slice AE). Same keyword-validity gate as P038_equipped_keyword; if any"
                       " listed keyword isn't grantable, NEITHER the PT bonus nor any keyword is emitted (C4: never"
                       " emit a partial ability set) and the sentence stays residue.",
        "regex": r"^Equipped creature gets \+(\d+)/\+(\d+) and has (.+)\.$",
        "kind": "static",
        "samples": ["Orcrist, Goblin-cleaver", "Shadowspear (two keywords: trample and lifelink)"],
        "since": "0.6",
    },
    {
        "id": "P040_sol_ring_two_colorless",
        "description": "{T}: Add {C}{C}. -> activated tap->addMana color=C amount=2 (0.7; addMana amount/orColors"
                       " gains a manifest slot at DSL 0.7, ruling 2026-11-27-4f99abb item 2/O-8). Narrow and literal"
                       " (C4): only this exact two-colorless sentence matches, not a general multi-symbol amount.",
        "regex": r"^\{T\}: Add \{C\}\{C\}\.$",
        "kind": "activated",
        "samples": ["Sol Ring"],
        "since": "0.7",
    },
    {
        "id": "P041_activated_draw",
        "description": "<costs>: Draw (a card|N cards). -> activated draw, target you (0.12; manifest"
                       " v06.activatedTargets.draw). Costs are parse_activation_costs' list; anything else"
                       " builds nothing.",
        "regex": rf"^{_COSTS}: Draw (a card|two cards|three cards)\.$",
        "kind": "activated",
        "samples": ["Hedron Archive", "Commander's Sphere", "The Hunter Maze"],
        "since": "0.12",
    },
    {
        "id": "P042_activated_pump",
        "description": "<costs>: (Creatures you control get|This creature gets|~ gets) +N/+M until end of turn."
                       " -> activated pump (0.12; manifest v06.activatedTargets.pump).",
        "regex": rf"^{_COSTS}: (?:(Creatures you control) get|(?:This creature|~) gets)"
                 r" \+(\d+)/\+(\d+) until end of turn\.$",
        "kind": "activated",
        "samples": ["Dwarven Provisioner", "Skyship Stalker"],
        "since": "0.12",
    },
    {
        "id": "P043_activated_keyword",
        "description": "<costs>: (Creatures you control gain|This creature gains|~ gains) <keyword> until end of"
                       " turn. -> activated grantKeyword (0.12; manifest v06.activatedTargets.grantKeyword). One"
                       " keyword from keywords.KEYWORD_PHRASES; anything else builds nothing.",
        "regex": rf"^{_COSTS}: (?:(Creatures you control) gain|(?:This creature|~) gains)"
                 r" ([a-z ,]+) until end of turn\.$",
        "kind": "activated",
        "samples": ["Skyship Stalker"],
        "since": "0.12",
    },
    {
        "id": "P044_mana_either",
        "description": "{T}: Add {A} or {B}. -> activated tap->addMana color=A orColors=[B] (0.12; manifest"
                       " v06.effects.addMana.slots.orColors). A and B must differ.",
        "regex": r"^\{T\}: Add \{([WUBRGC])\} or \{([WUBRGC])\}\.$",
        "kind": "activated",
        "samples": ["Clifftop Retreat"],
        "since": "0.12",
    },
    {
        "id": "P045_mana_pair",
        "description": "<costs with mana and {T}>: Add {A}{B}. -> activated with two addMana effects (0.12;"
                       " manifest v06.abilityKinds.activated.implementedEffectsMax). A and B must differ.",
        "regex": rf"^{_COSTS}: Add \{{([WUBRGC])\}}\{{([WUBRGC])\}}\.$",
        "kind": "activated",
        "samples": ["Mossfire Valley"],
        "since": "0.12",
    },
    {
        "id": "P046_spell_grant_artifact_or_creature",
        "description": "Target artifact or creature you control gains <keyword list> until end of turn. -> spell"
                       " grantKeyword with `keywords` (0.14; engine slice G). That target is the only one"
                       " spellTriples declares for a spell grantKeyword. An ungrantable or repeated keyword"
                       " builds nothing.",
        "regex": r"^Target artifact or creature you control gains ([a-z ,']+) until end of turn\.$",
        "kind": "spell",
        "samples": ["Concerted Care"],
        "since": "0.14",
    },
    {
        "id": "P047_spell_damage_each_opposing_creature",
        "description": "~ deals N damage to each creature your opponents control. -> spell damage, targets none"
                       " (0.14, the stamp engine slice G's adventurer cards need). Spell position only.",
        "regex": r"^~ deals ([1-9]\d*) damage to each creature your opponents control\.$",
        "kind": "spell",
        "samples": ["Easy Pickings"],
        "since": "0.14",
    },
    {
        "id": "P048_first_main_phase_mana",
        "description": "At the beginning of your first main phase, add {C}[{C}...]. -> triggered firstMainPhase"
                       " addMana, one colour (0.14; engine slice G). Mixed colours build nothing. Only the"
                       " 'your first main phase' wording the engine README gives is read.",
        "regex": r"^At the beginning of your first main phase, add ((?:\{[WUBRGC]\})+)\.$",
        "kind": "triggered",
        "samples": ["Glóin the Mighty"],
        "since": "0.14",
    },
    {
        "id": "P049_search_spell",
        "description": "Search your library for <quantity> <filter> card[s], <reveal/put/shuffle clauses>. -> spell"
                       " search (0.15; engine slice search, manifest v06.effects.search). One grammar, search.CLAUSE:"
                       " a/an/one..six, up to N, any number of; a filter of card types, supertypes, subtypes; each"
                       " destination, the 'one ... and the other ...' split, reveal and both shuffle orders. A filter"
                       " word the manifest does not name, or a search that can put more than one card onto the"
                       " battlefield, builds nothing.",
        "regex": rf"^Search your library for {_SEARCH_CLAUSE}\.$",
        "kind": "spell",
        "samples": ["Rampant Growth", "Cultivate", "Open the Armory", "Steelshaper's Gift", "Sylvan Tutor"],
        "since": "0.15",
    },
    {
        "id": "P050_search_activated",
        "description": "<costs>: Search your library for ... -> activated search (0.15). Same grammar as P049; the"
                       " costs are parse_activation_costs' (mana, {T}, pay N life, sacrifice the source).",
        "regex": rf"^{_COSTS}: Search your library for {_SEARCH_CLAUSE}\.$",
        "kind": "activated",
        "samples": ["Arid Mesa", "Evolving Wilds"],
        "since": "0.15",
    },
    {
        "id": "P051_search_enters",
        "description": "When ~/this <permanent> enters[ the battlefield], search your library for ... -> triggered"
                       " entersBattlefield (self) search (0.15). Same grammar as P049. 'you may' in front of it is"
                       " stripped by `optional.py` and becomes `optional` on the search (0.22).",
        "regex": rf"^(?:When|Whenever) (?:~|this (?:creature|artifact|enchantment|land|permanent)) enters"
                 rf"(?: the battlefield)?, search your library for {_SEARCH_CLAUSE}\.$",
        "kind": "triggered",
        "samples": ["Dwarven Recruiter"],
        "since": "0.15",
    },
    {
        "id": "P052_watcher_enters",
        "description": "Whenever another|a|an <noun phrase> enters / one or more [other] <plural> enter, <one effect>."
                       " -> triggered entersBattlefield with a watcher `source` selector (+ oneOrMore) (0.9; engine"
                       " 0.3.7 E1, ruling 726f174, O-19). Grammar and named refusals in `watchers.py`; the source"
                       " fields are gated on v06.watcherSource, the effect's player word on v06.triggerShapes.",
        "regex": WATCHER_REGEX,
        "kind": "triggered",
        "samples": ["Soul Warden", "Corpse Knight", "Impact Tremors"],
        "since": "0.9",
    },
    {
        "id": "P053_cost_modifier",
        "description": "<spells> cost {M} more|less to cast[ except during its controller's turn] -> a costModifier"
                       " ability; This spell costs {M} more|less to cast -> the card field costModifier (0.16; engine"
                       " 0.3.21, ruling fb9e670). Grammar and named refusals in `cost_modifiers.py`; everything is"
                       " gated on the manifest's costModifiers, the selector fields on position costAffected. 0.17 adds"
                       " counted amounts, the activated ability's own costModifier and appliesTo activated.",
        "regex": COST_MODIFIER_REGEX,
        "kind": "static",
        "samples": ["Pearl Medallion", "Defense Grid", "Thalia, Guardian of Thraben"],
        "since": "0.16",
    },
    {
        "id": "P054_amount_spell",
        "description": "<spell sentence with a computed amount>: ~ deals damage equal to <A> to <T> / ~ deals X damage"
                       " to <T>, where X is <A> / ~ deals N damage to <T> for each <permanent> / You gain|lose life"
                       " equal to <A> / You gain|lose N life for each <permanent> / Draw cards equal to <A> / Draw a"
                       " card for each <permanent> -> a spell with one damage|gainLife|loseLife|draw whose amount is"
                       " a count, greatest, total or statOf object (0.18; engine 0.3.25, ruling 4e19593). Grammar,"
                       " the amount phrases and the named refusals (`amount_computed`) are in `amounts.py`; every"
                       " kind, slot and owner is gated on the manifest's v06.amount.",
        "regex": amounts.SPELL_REGEX,
        "kind": "spell",
        "samples": ["Rishkar's Expertise (first sentence)", "Chain Reaction"],
        "since": "0.18",
    },
    {
        "id": "P055_amount_triggered",
        "description": "When|Whenever ~ attacks|enters|dies|leaves the battlefield, <the same effect clauses as P054>"
                       " -> a triggered ability (scope self) with a computed amount (0.18). A pronoun for the card"
                       " itself right after the trigger is read as ~ by `substitute_tilde`.",
        "regex": amounts.TRIGGER_REGEX,
        "kind": "triggered",
        "samples": ["Dáin of the Ancient Halls"],
        "since": "0.18",
    },
    {
        "id": "P056_amount_activated",
        "description": "<costs>: <the same effect clauses as P054> -> an activated ability with a computed amount"
                       " (0.18). Costs are parse_activation_costs' list; a targeted effect is not read.",
        "regex": amounts.ACTIVATED_REGEX,
        "kind": "activated",
        "samples": ["(none in the corpus yet: tests/test_amounts.py builds the fixture)"],
        "since": "0.18",
    },
    {
        "id": "P057_keyword_bushido",
        "description": "Bushido N (with or without its reminder text) -> keyword bushido with n (0.19; engine 0.3.26,"
                       " ruling 095205a). Gated on the manifest's keyword table; `bushidoTakesNoCosts` and"
                       " `bushidoNeedsN` hold by construction. The engine expands the keyword into the trigger, so"
                       " the reminder text is never emitted as an ability.",
        "regex": events.BUSHIDO_REGEX,
        "kind": "keyword",
        "samples": ["Konda, Lord of Eiganjo"],
        "since": "0.19",
    },
    {
        "id": "P064_attach_self_trigger",
        "description": "When ~|this Equipment enters, attach it to target <noun> you control. | Whenever equipped"
                       " creature dies, attach this Equipment to target <noun> you control. -> a triggered attach with"
                       " attachment {self: true} and `to` a triggerTarget-shaped selector (DSL 0.21; engine 0.3.35,"
                       " v06.triggerTarget.implementsAlso; ruling 26360b0-repin-0.3.35). Gates in `trigger_targets`.",
        "regex": trigger_targets.ATTACH_SELF_REGEX,
        "kind": "triggered",
        "samples": ["Maul of the Skyclaves", "Mithril Coat", "Forebear's Blade"],
        "since": "0.21",
    },
    {
        "id": "P058_self_event_trigger",
        "description": "When|Whenever ~ <event> [or <event>]..., <one effect>. Events: attacks, enters [the battlefield],"
                       " dies, leaves the battlefield, blocks, becomes blocked, is dealt damage -> a triggered ability"
                       " with source self (the second and later events in `orOn`). Effects: the fixed clauses of"
                       " `watchers`, the computed clauses of `amounts`, and \"~ gets +N/+M until end of turn\" (a"
                       " triggered pump on self) (0.19; engine 0.3.26). A pronoun right after the trigger is read"
                       " as ~ by `substitute_tilde`.",
        "regex": events.SELF_REGEX,
        "kind": "triggered",
        "samples": ["Vrondiss, Rage of Ancients", "Frodo, Determined Hero"],
        "since": "0.19",
    },
    {
        "id": "P059_watcher_combat_event",
        "description": "Whenever a|another|an <noun phrase> blocks | becomes blocked | is dealt damage, <one fixed"
                       " effect or a self pump>. -> a triggered ability with a watcher `source` selector (0.19;"
                       " engine 0.3.26). Source words as in P052 (`watchers.py`); gated on v06.watcherSource.events.",
        "regex": events.WATCHER_REGEX,
        "kind": "triggered",
        "samples": ["(none in the corpus: tests/test_events.py builds the fixtures)"],
        "since": "0.19",
    },
    {
        "id": "P060_dice_trigger",
        "description": "Whenever you roll | a player rolls one or more dice, <one effect>. -> a triggered ability on"
                       " `rollsDice` (once per roll instruction), source you | each (0.23; engine 0.3.30, ruling"
                       " ee377f7). Effects as P058's fixed clauses, a token, \"roll a dN\" and \"~ deals N damage to"
                       " itself\"; \"you may have ~ deal N damage to itself\" is read through `optional.py`. Gated on"
                       " trigger.on valuesSince and the triggerSource words (`dice.py`).",
        "regex": dice.TRIGGER_REGEX,
        "kind": "triggered",
        "samples": ["Vrondiss, Rage of Ancients", "Brazen Dwarf", "Feywild Trickster"],
        "since": "0.23",
    },
    {
        "id": "P061_dice_activated",
        "description": "<costs>: Roll a dN. | <costs>: Roll N dN. -> an activated ability with one `rollDice` (0.23;"
                       " engine 0.3.30, CR 706). Costs are parse_activation_costs' list. On a card whose text depends"
                       " on the result (a results table, \"the result\"), the roll is refused by name (`dice_result`).",
        "regex": rf"^{_COSTS}: Roll (?P<roll>(?:a|one|two|three|four|five|six|\d+) d\d+)\.?$",
        "kind": "activated",
        "samples": ["(none fully supported in the corpus: every activated roll has a result-dependent line)"],
        "since": "0.23",
    },
    {
        "id": "P062_turn_prevention",
        "description": "During your turn | each opponent's turn, prevent all damage that would be dealt to ~. -> a"
                       " replacement damage/self -> preventDamage all on self, duration asLongAs, while turn"
                       " you | opponent (0.24; engine 0.3.31, ruling 6d18ab9, CR 615). The whole sentence only;"
                       " every neighbour is the named refusal `damage_prevention` (M17). Gated on the manifest's"
                       " `prevention` table and the replacement tables (`prevention.py`).",
        "regex": prevention.SENTENCE_REGEX,
        "kind": "replacement",
        "samples": ["Frodo, Adventurous Hobbit"],
        "since": "0.24",
    },
    {
        "id": "P063_affinity",
        "description": "Affinity for <permanents>. -> the card field costModifier: reduce {1} per <permanent> you"
                       " control (CR 702.41; ruling 03b91df; DSL 0.17, v06.selfCostModifier). The same count, and the"
                       " same gates, as P053's 'for each' (`cost_modifiers._count_selector`); a count the manifest"
                       " cannot say is the named refusal `cost_modifier_counted`.",
        "regex": AFFINITY_REGEX,
        "kind": "static",
        "samples": ["Sky-Blessed Samurai"],
        "since": "0.17",
    },
    {
        "id": "P065_spell_target_creature",
        "description": "Target creature gets +N/+M | gains <keyword list> until end of turn. -> spell pump |"
                       " grantKeyword on targetCreature (engine 0.3.35 spellTriples; ruling 26360b0-repin-0.3.35)."
                       " Fixed numbers only; gates in `spell_targets`.",
        "regex": spell_targets.REGEX,
        "kind": "spell",
        "samples": ["Withstand Death"],
        "since": "0.14",
    },
    {
        "id": "P074_batch2_trigger",
        "description": "<head>, [if <condition>, ]<effect>. -> a triggered ability: castSpell, becomesTapped, becomesTarget"
                       " (`by`), attacks `alone`, enters `entered`, combat damage to a player, watchers with anyTypes /"
                       " anySubtypes / attachedBy / stats, interveningIf controls (`atLeast`) and `is`, triggered"
                       " addCounters (self, host, trigger object, group, chosen target), damage to the trigger player,"
                       " eventAmount and a damage `source` (DSL 0.26; engine 0.3.37; grammar in `batch2.py`). Also read"
                       " (`batch2.read`) after an older pattern leaves a sentence unread.",
        "regex": batch2.TRIGGER_REGEX,
        "kind": "triggered",
        "samples": ["Cathars' Crusade", "Sram, Senior Edificer", "Thunderbreak Regent", "Wrathful Red Dragon"],
        "since": "0.26",
    },
    {
        "id": "P075_enters_tapped_unless_count",
        "description": "~/This land enters tapped unless you control <N> or more [other] <plural noun> | a|an <noun>."
                       " -> replacement entersBattlefield/self/enterTapped, unless controls atLeast N (1 for a|an) (DSL"
                       " 0.26; `batch2.py`).",
        "regex": batch2.ENTERS_UNLESS_REGEX,
        "kind": "replacement",
        "samples": ["Dwarven Mine", "Castle Embereth"],
        "since": "0.26",
    },
    {
        "id": "P076_mana_any_color",
        "description": "<costs>: Add one mana of any color. -> activated addMana color W, orColors [U, B, R, G] (never C:"
                       " 105.1, 106.1b); costs as parse_activation_costs reads them (DSL 0.26; `mana_timing.py`). Read"
                       " only after the older patterns leave the sentence unread.",
        "regex": mana_timing.ANY_COLOR_REGEX,
        "kind": "activated",
        "samples": ["Birds of Paradise", "Manalith", "Dragon's Hoard (the host line)"],
        "since": "0.26",
    },
    {
        "id": "P077_mana_symbols",
        "description": "<costs>: Add {A}{A}. -> one addMana amount 2 | <costs>: Add {A}{B}. -> two addMana effects (DSL"
                       " 0.26; `mana_timing.py`). Three or more symbols are refused by name (`mana_symbols`). Read only"
                       " after P040/P045 leave the sentence unread, so their outputs are unchanged.",
        "regex": mana_timing.SYMBOLS_REGEX,
        "kind": "activated",
        "samples": ["Gruul Turf", "Fíli and Kíli, Joyous (the host line)", "Rakdos Carnarium"],
        "since": "0.26",
    },
    # Card batch 3 (engine 0.3.38, DSL 0.27; grammar in `batch3.py`). Each is read only after every older reader leaves a
    # sentence unread (`batch3.read`, called last by `_read_sentence`), so every older output is unchanged.
    {
        "id": "P078_enters_unless_opponents",
        "description": "~/This <type> enters tapped unless you have <N> or more opponents. -> replacement"
                       " entersBattlefield/self/enterTapped, unless opponents atLeast N (DSL 0.27; `batch3.py`).",
        "regex": batch3.OPPONENTS_REGEX,
        "kind": "replacement",
        "samples": ["Spectator Seating", "Spire Garden"],
        "since": "0.27",
    },
    {
        "id": "P079_reveal_or_tapped",
        "description": "As ~ enters, you may reveal a|an <noun>[ or <noun>] card from your hand. If you don't, ~ enters"
                       " tapped. (joined by `batch3.join`) -> enterTapped with optionalCost reveal from hand, card"
                       " subtypes / anySubtypes / types / anyTypes (DSL 0.27).",
        "regex": batch3.REVEAL_REGEX,
        "kind": "replacement",
        "samples": ["Furycalm Snarl", "Game Trail"],
        "since": "0.27",
    },
    {
        "id": "P080_others_enter_tapped",
        "description": "<plural noun phrase> enter tapped. -> replacement scope other, affected the noun phrase,"
                       " enterTapped (`otherScopeNodes`, `affectedFields`; DSL 0.27).",
        "regex": batch3.OTHER_REGEX,
        "kind": "replacement",
        "samples": ["Authority of the Consuls", "Blind Obedience (its first sentence)"],
        "since": "0.27",
    },
    {
        "id": "P081_enter_as_copy",
        "description": "[You may have ]~ enter as a copy of any|a|an <noun phrase> on the battlefield. -> enterAsCopy `of`"
                       " (`copySourceFields`), `optional` with 'You may have' (DSL 0.27).",
        "regex": batch3.COPY_REGEX,
        "kind": "replacement",
        "samples": ["Masterwork of Ingenuity", "Clone"],
        "since": "0.27",
    },
    {
        "id": "P082_choose_as_enters",
        "description": "As ~ enters, choose a creature type|a color. -> instead choose (`chooseKinds`); 'this token' is"
                       " refused by name (`token_entry_choice`, engine O-47) (DSL 0.27).",
        "regex": batch3.CHOOSE_REGEX,
        "kind": "replacement",
        "samples": ["Urza's Incubator", "Patchwork Banner"],
        "since": "0.27",
    },
    {
        "id": "P083_chosen_cost_modifier",
        "description": "<P053 sentence> with 'of the chosen type|color' -> P053's costModifier with affected"
                       " subtypes|colors [{chosen: creatureType|color}] (`selector.chosen`, position costAffected; DSL"
                       " 0.27).",
        "regex": batch3.CHOSEN_REGEX,
        "kind": "static",
        "samples": ["Urza's Incubator"],
        "since": "0.27",
    },
    {
        "id": "P084_mana_could_produce",
        "description": "<costs>: Add one mana of any color that <noun phrase> could produce. -> addMana couldProduce"
                       " (106.7; DSL 0.27). Only 'any color' ('any type' adds colorless, not read).",
        "regex": batch3.COULD_REGEX,
        "kind": "activated",
        "samples": ["Exotic Orchard", "Fellwar Stone"],
        "since": "0.27",
    },
    {
        "id": "P085_mana_combinations",
        "description": "<costs>: Add {A}{B}, {C}{D}, or {E}{F}. -> addMana combinations; costs may hold hybrid mana"
                       " (`manaPatternHybrid`; DSL 0.27).",
        "regex": batch3.COMBOS_REGEX,
        "kind": "activated",
        "samples": ["Rugged Prairie", "Fire-Lit Thicket"],
        "since": "0.27",
    },
    {
        "id": "P086_each_random_transform",
        "description": "damage to each <selector> in a trigger (`eachTarget`, keyword fields), 'Whenever you attack with"
                       " at least N ..., transform ~' (trigger atLeast, transform self), '<costs>: ~ deals N damage to"
                       " each opponent', '<costs>: Choose a <noun> at random ... Destroy that <noun>.' (`randomTarget`)"
                       " (DSL 0.27). The attack and random wordings fit one deck card (Path of Mettle // Metzali).",
        "regex": batch3.EACH_REGEX,
        "kind": "mixed",
        "samples": ["Path of Mettle // Metzali, Tower of Triumph"],
        "since": "0.27",
    },
    # Card batch 4 (engine 0.3.42, DSL 0.28; grammar in `batch4.py`). Read only after every older reader leaves a
    # sentence unread (`batch4.read`, called after `batch3.read`), so every older output is unchanged.
    {
        "id": "P087_damage_replacements",
        "description": "If a|an [<colour>] source you control would deal damage to an opponent or a permanent an opponent"
                       " controls, it deals that much damage plus N instead. -> replacement damage/each, instead"
                       " addDamage (a colour is read only when `amountSource.fields` has colors, else refused by name"
                       " `damage_source_quality`); If you control a|an <noun>, damage that would reduce your life total"
                       " to less than N reduces it to N instead. -> lifeFloor while you control it (DSL 0.28). Each"
                       " wording fits one card today (Torbran, Thane of Red Fell; Worship).",
        "regex": batch4.alternatives(batch4.ADD_DAMAGE_REGEX, batch4.LIFE_FLOOR_REGEX),
        "kind": "replacement",
        "samples": ["Torbran, Thane of Red Fell", "Worship"],
        "since": "0.28",
    },
    {
        "id": "P088_damage_amount_trigger",
        "description": "Whenever a source [you control] deals N or more [combat ]damage to [an opponent|a player], <effect>."
                       " -> trigger dealsDamage with amountAtLeast N (DSL 0.28).",
        "regex": batch4.AMOUNT_TRIGGER_REGEX,
        "kind": "triggered",
        "samples": ["Dragonborn Champion"],
        "since": "0.28",
    },
    {
        "id": "P089_attack_cost",
        "description": "Creatures can't attack you [or planeswalkers you control] unless their controller pays <mana> for"
                       " each creature they control that's attacking you. -> static attackCost (Phyrexian mana where"
                       " `manaPatternPhyrexian` allows attackCost.cost; DSL 0.28). 'or planeswalkers' is read as 'you'"
                       " while the manifest has no Planeswalker card type, and refused by name once it has one.",
        "regex": batch4.ATTACK_COST_REGEX,
        "kind": "static",
        "samples": ["Ghostly Prison", "Norn's Annex"],
        "since": "0.28",
    },
    {
        "id": "P090_cant_cast",
        "description": "Each player can't cast more than N spell(s) each turn. -> static cantCast moreThan N; Your"
                       " opponents can't cast spells this turn. -> spell effect cantCast opponents until end of turn"
                       " (DSL 0.28). Each wording fits one card today (Rule of Law; Silence).",
        "regex": batch4.alternatives(batch4.CANT_CAST_STATIC_REGEX, batch4.CANT_CAST_SPELL_REGEX),
        "kind": "mixed",
        "samples": ["Rule of Law", "Silence"],
        "since": "0.28",
    },
    {
        "id": "P091_no_maximum_hand_size",
        "description": "You have no maximum hand size. -> static noMaximumHandSize for you (DSL 0.28).",
        "regex": batch4.HAND_SIZE_REGEX,
        "kind": "static",
        "samples": ["Reliquary Tower"],
        "since": "0.28",
    },
    {
        "id": "P092_combat_target_damage",
        "description": "<costs>: ~ deals N damage to target attacking [or blocking] creature. -> activated damage, target"
                       " creature with state attacking (or anyOf attacking/blocking) (DSL 0.28).",
        "regex": batch4.COMBAT_TARGET_REGEX,
        "kind": "activated",
        "samples": ["Desert", "Eiganjo, Seat of the Empire"],
        "since": "0.28",
    },
    {
        "id": "P093_choose_source_prevent_next",
        "description": "<costs>: The next time a source of your choice would deal damage to ~ this turn, that damage is"
                       " prevented. -> chooseSource; <costs>: Prevent the next N damage that would be dealt to ~ this"
                       " turn. -> preventDamage N to self (DSL 0.28). The choose-a-source wording fits one card today"
                       " (Opal-Eye, Konda's Yojimbo).",
        "regex": batch4.alternatives(batch4.CHOOSE_SOURCE_REGEX, batch4.PREVENT_NEXT_REGEX),
        "kind": "activated",
        "samples": ["Opal-Eye, Konda's Yojimbo"],
        "since": "0.28",
    },
    {
        "id": "P094_combat_trigger_effects",
        "description": "Whenever <trigger>, [you may have ]target creature block it this turn if able. -> mustBlock;"
                       " Whenever <trigger>, [if it's the first combat phase of the turn, ]untap it. After this phase,"
                       " there is an additional combat phase. (joined by `batch4.join`) -> untap + additionalCombatPhase;"
                       " Whenever <trigger>, you may cast target <type> card from your graveyard this turn. ->"
                       " castFromGraveyard (DSL 0.28). The untap and graveyard wordings each fit one card today (Genji"
                       " Glove; Norika Yamazaki, the Poet).",
        "regex": batch4.alternatives(batch4.MUST_BLOCK_REGEX, batch4.UNTAP_REGEX, batch4.GRAVEYARD_CAST_REGEX),
        "kind": "triggered",
        "samples": ["Grappling Hook", "Genji Glove", "Norika Yamazaki, the Poet"],
        "since": "0.28",
    },
    {
        "id": "P095_attach_then_reflexive",
        "description": "When <trigger>, attach any number of|up to N target Equipment you control to target creature you"
                       " control. When you do, <effect>. (joined by `batch4.join`) -> attach, then a reflexive trigger"
                       " when at least one was attached (DSL 0.28). Fits one card today (Thorin, Mountain-king).",
        "regex": batch4.REFLEXIVE_REGEX,
        "kind": "triggered",
        "samples": ["Thorin, Mountain-king"],
        "since": "0.28",
    },
    {
        "id": "P096_granted_myriad_and_mana",
        "description": "<subject> has|have myriad. -> grantAbility keyword myriad; <Subtype>s you control have"
                       " \"<mana ability>\". -> grantAbility of the inner activated ability; <costs>: Add N mana of"
                       " any one color. -> addMana W orColors (DSL 0.28). 'create that many' after a damage trigger is"
                       " refused by name (`amount_that_many`, engine batch E5).",
        "regex": batch4.alternatives(batch4.MYRIAD_REGEX, batch4.GRANT_MANA_REGEX, batch4.ANY_ONE_COLOR_REGEX),
        "kind": "mixed",
        "samples": ["Blade of Selves", "Goldspan Dragon"],
        "since": "0.28",
    },
    {
        "id": "P097_attacks_or_targeted_by_spell",
        "description": "Whenever ~ attacks or becomes the target of a spell, <effect>. -> trigger attacks orOn"
                       " becomesTarget by a spell (DSL 0.28). Fits one card today (Goldspan Dragon).",
        "regex": batch4.TARGETED_BY_SPELL_REGEX,
        "kind": "triggered",
        "samples": ["Goldspan Dragon"],
        "since": "0.28",
    },
    # Card batch 5 (engine 0.3.46, DSL 0.30; grammar in `batch5.py`). Read only after every older reader leaves a
    # sentence unread (`batch5.read`, called after `batch4.read`), so every older output is unchanged. Its trigger pieces
    # (a `with <keyword>` source, "this creature or another <noun>", computed damage, "that many" tokens, a player or
    # planeswalker recipient) are read inside P074's trigger reader and described there.
    {
        "id": "P098_static_for_each",
        "description": "Equipped creature gets +N/+M for each <noun> you control. -> modifyPT static, count amounts"
                       " (staticAmountNodes, DSL 0.29); Each [other] <Subtype> creature you control gets +1/+1 for each"
                       " point of bushido it has. -> modifyPT on a filtered group, keywordValue amounts (filteredAffected,"
                       " DSL 0.29). Each wording fits one card today (Blackblade Reforged; Takeno, Samurai General).",
        "regex": batch5.alternatives(batch5.FOR_EACH_REGEX, batch5.KEYWORD_VALUE_REGEX),
        "kind": "static",
        "samples": ["Blackblade Reforged", "Takeno, Samurai General"],
        "since": "0.29",
    },
    {
        "id": "P099_exile_then_gain_life",
        "description": "Exile target creature. Its controller gains life equal to its power. (joined by"
                       " `batch5.join`) -> a two-effect spell (effectLists, DSL 0.30): the move, then gainLife to"
                       " targetController by statOf power of the target (last known). Fits one card today (Swords to"
                       " Plowshares).",
        "regex": batch5.SWORDS_REGEX,
        "kind": "spell",
        "samples": ["Swords to Plowshares"],
        "since": "0.30",
    },
    {
        "id": "P102_spell_effect_clauses",
        "description": "A spell body of one to four effect clauses (draw, discard, scry, Treasure, tokens, destroy, exile,"
                       " blink, untap, group pump or keyword, target gains/gets, `if you do`), with a discard additional"
                       " cost where the text has one (spellGroups, effectLists, additionalCosts, DSL 0.35). Read by"
                       " `batch6.read` and `batch6.join`, never by one regex.",
        "regex": r"(?!x)x",
        "kind": "spell",
        "samples": ["Big Score", "Heroic Intervention"],
        "since": "0.35",
    },
    {
        "id": "P103_activated_effect_clauses",
        "description": "An activated ability whose cost is read by the older cost parser (plus `Sacrifice a <noun>`) and whose"
                       " effect is one or more of the batch 6 clauses, or `Return this card from your graveyard to your hand`"
                       " (ability `zone: graveyard`, DSL 0.35). Read by `batch6`, never by one regex.",
        "regex": r"(?!x)x",
        "kind": "activated",
        "samples": ["Earthquake Dragon", "Buried Ruin"],
        "since": "0.35",
    },
    {
        "id": "P104_trigger_effect_clauses",
        "description": "A triggered ability whose body is two or more batch 6 clauses, or one clause the older readers lack"
                       " (destroy with `may`, exile until the source leaves, return a land, roll a die and use the result),"
                       " with `this creature or a commander you control` as the source (triggerSourceAnyOf, DSL 0.35)."
                       " Read by `batch2.build_trigger` through `batch6.trigger_effects`, never by one regex.",
        "regex": r"(?!x)x",
        "kind": "triggered",
        "samples": ["Ironsoul Enforcer", "Strength-Testing Hammer"],
        "since": "0.35",
    },
    {
        "id": batch7.ENTERS_TAPPED_ID,
        "description": "~ enters tapped. -> the card field `entersTapped` (the ability list carries the marker"
                       " `_entersTapped`; `pipeline.build_card_dsl` moves it, DSL 0.35, card batch 7).",
        "regex": batch7.ENTERS_TAPPED_REGEX,
        "kind": "static",
        "samples": ["Charcoal Diamond", "Carrion Crow"],
        "since": "0.35",
    },
    {
        "id": batch8.LORD_ID,
        "description": "[Other] <Subtype>s / <Subtype> creatures / artifact creatures you control get +N/+M[ for each ...]"
                       " and/or have <keywords>. -> statics on a filtered group (`filteredAffected`, card batch 8).",
        "regex": batch8.LORD_REGEX.pattern,
        "kind": "static",
        "samples": ["Goblin Chieftain", "Elvish Archdruid"],
        "since": "0.35",
    },
]

# Card batch 1 (engine 0.3.36, DSL 0.25): pattern id -> builder in `grants.py`.
GRANT_BUILDERS = {
    "P066_static_grants": grants.build_static,
    "P067_keyword_line": grants.build_keyword_line,
    "P068_equip_quality": grants.build_equip,
    "P069_attacks_it_gains": grants.build_attacks_gains,
    "P070_trigger_group_pump": grants.build_group_pump,
    "P071_attach_then_grant": grants.build_attach_then_grant,
    "P072_partner_destroy": grants.build_partner,
    "P073_activated_tap": grants.build_tap,
}

# The marker a P053 self modifier ("This spell costs ...") travels under in the abilities list; the card
# assembly (`pipeline.build_card_dsl`) moves it to the card field `costModifier`.
SELF_COST_MODIFIER = "_selfCostModifier"

# Missing-construct detectors: schema has NO node for these -> unparseable.
MISSING_PATTERNS: list[dict] = [
    {
        "id": "M01_x_cost",
        "regex": r"\bX\b",
        "construct": "variable_x",
        # From 0.17 this one form goes on to P053 (ruling f2076dc item 3); every other bare X stays here.
        "excepts": [
            # (regex, first DSL minor). P053's one counted cost form (ruling f2076dc item 3) ...
            (r"\A(?:(?!\bX\b)[^.])*?\bcosts? \{X\} less to cast, where X is the total mana value of "
             r"(?:(?!\bX\b)[^.,])+\.\Z", "0.17"),
            # ... and P054-P056's "where X is <computed amount>" forms (ruling 4e19593 item 2).
            (amounts.X_FORM, "0.18"),
        ],
        "proposedNodeShape": {
            "param": "xAmount",
            "params": {"x": "integer-or-variable"},
            "note": "needs variable/X cost + amount binding on costs and effects",
        },
    },
    {
        "id": "M02_kicker",
        "regex": r"\bKicker\b",
        "construct": "additional_cost_kicker",
        "proposedNodeShape": {
            "cost": "additionalCost",
            "params": {"kind": "kicker", "amount": "{...}"},
        },
    },
    {
        "id": "M03_replacement",
        "regex": r"\binstead\b",
        "regex02": r"\A(?!If ~ would die, exile it instead\.\Z).*\binstead\b",
        # Card batch 4 (DSL 0.28): the damage replacements and the redirect that `batch4.py` reads.
        "excepts": [(batch4.ADD_DAMAGE_REGEX, "0.28"), (batch4.LIFE_FLOOR_REGEX, "0.28"),
                    (batch4.CHOOSE_SOURCE_REGEX, "0.28")],
        "construct": "replacement_effect",
        "proposedNodeShape": {
            "node": "replaceEvent",
            "params": {"original": "<event>", "replacement": "<effect>"},
        },
    },
    {
        "id": "M04_would_replacement",
        "regex": r"\bwould\b.{0,40}\b(enters|enter|die|be destroyed|gain life)\b",
        "regex02": r"\A(?!If ~ would die, exile it instead\.\Z).*?\bwould\b.{0,40}\b(enters|enter|die|be destroyed|gain life)\b",
        "construct": "replacement_effect_would",
        "proposedNodeShape": {
            "node": "replaceEvent",
            "params": {"trigger": "<would-event>", "replacement": "<effect>"},
        },
    },
    {
        "id": "M05_commander",
        "regex": r"if you control (your |a )?commander",
        "regex02": r"(?<!enters the battlefield, )if you control (your |a )?commander",
        "construct": "condition_commander",
        "proposedNodeShape": {
            "condition": "controlsCommander",
            "params": {},
            "note": "schema 'controls' needs only permanent id; commander is a property",
        },
    },
    {
        "id": "M06_protection",
        "regex": r"[Pp]rotection from",
        "construct": "keyword_protection",
        # 0.25 (engine 0.3.36): P066/P067 read protection from colours and the commander quality; others refused there.
        "excepts": [(grants.STATIC_REGEX, "0.25"), (grants.KEYWORD_LINE_REGEX, "0.25")],
        "proposedNodeShape": {
            "keyword": "protection",
            "params": {"from": "<quality>"},
        },
    },
    {
        "id": "M07_sacrifice_cost",
        "regex": r"[Ss]acrifice (a|an|~|target)",
        "construct": "cost_sacrifice",
        # "When|Whenever ~ <event>, sacrifice ~." is a triggered `sacrifice` on self (0.20, P058), not a cost
        "excepts": [(r"^(?:When|Whenever) ~ [^,.\"]+, sacrifice ~\.?$", "0.20"),
                    # "~" as the only thing sacrificed, in an activated ability's cost, is the source (batch 8, 0.35)
                    (r"^(?![^\"]*[Ss]acrifice (?!~[,:]))[^:\"]*\bSacrifice ~(?:, [^:\"]*)?: [^\"]*$", "0.35")],
        "proposedNodeShape": {"cost": "sacrifice", "params": {"what": "<object>"}},
    },
    {
        "id": "M08_discard_cost",
        "regex": r"[Dd]iscard (a|~|your)",
        # Card batch 7 (DSL 0.35): a triggered sentence whose "discard a card" is an effect clause ("..., then discard a card.")
        # goes on to `batch6.read`; any other discard stays a missing cost.
        "excepts": [(r"^(?:When|Whenever|At the beginning)\b[^:\"]*, (?:then )?discard (?:a|one|two|three) cards?\.?$", "0.35")],
        "construct": "cost_discard",
        "proposedNodeShape": {"cost": "discard", "params": {"what": "<card>"}},
    },
    {
        "id": "M09_paylife_cost",
        "regex": r"[Pp]ay (\d+|X) life",
        "construct": "cost_payLife",
        "until": "0.15",     # parse_activation_costs reads "Pay N life" from 0.15 (P050); other sentences stay residue
        "proposedNodeShape": {"cost": "payLife", "params": {"amount": 0}},
    },
    {
        "id": "M10_single_pump_eot",
        "regex": r"[Tt]arget creature gets \+\d+/\+\d+ until end of turn",
        "construct": "effect_single_pump",
        # The whole sentence "Target creature gets +N/+M until end of turn." goes on to P065, which reads it where the
        # manifest has the spell row and refuses it by name (`spell_target_creature`) where not (ruling 26360b0).
        "excepts": [(spell_targets.REGEX, "0.14")],
        "proposedNodeShape": {
            "node": "pump",
            "params": {"target": "targetCreature", "power": 0, "toughness": 0,
                        "duration": "untilEndOfTurn"},
        },
    },
    {
        "id": "M11_fight",
        "regex": r"\bfights?\b (target|another)",
        "construct": "effect_fight",
        "proposedNodeShape": {
            "node": "fight",
            "params": {"first": "self", "second": "targetCreature"},
        },
    },
    {
        "id": "M12_search_library",
        "regex": r"[Ss]earch your library",
        "construct": "effect_tutor",
        "until": "0.15",     # the manifest declares `search` from 0.15 (P049-P051): not a missing node any more
        "proposedNodeShape": {
            "node": "searchLibrary",
            "params": {"destination": "hand|battlefield|...", "shuffle": True},
        },
    },
    {
        "id": "M13_tap_effect",
        "regex": "[Tt]ap (up to .*? )?target",
        "construct": "effect_tap",
        # 0.25 (engine 0.3.36): P073 reads "<costs>: Tap target <noun>.", alone or quoted in a P066 grant.
        "excepts": [(grants.TAP_REGEX, "0.25"), (grants.STATIC_REGEX, "0.25")],
        "proposedNodeShape": {"node": "tap", "params": {"target": "targetPermanent"}},
    },
    {
        "id": "M14_destroy_all",
        "regex": r"[Dd]estroy all",
        "regex02": r"[Dd]estroy all (?!creatures\.)",
        "construct": "effect_destroy_all",
        "proposedNodeShape": {
            "node": "destroyAll",
            "params": {"target": "eachCreature"},
        },
    },
    {
        "id": "M15_exile_all",
        "regex": r"[Ee]xile all",
        "construct": "effect_exile_all",
        "proposedNodeShape": {"node": "exileAll", "params": {"target": "eachCreature"}},
    },
    {
        # A die's result (CR 706.2-706.3): a results-table row, a trigger on a result, "the result", "the roll was".
        # Not in the engine (its O-32): a named refusal, never a guess (ruling ee377f7 item 2). `dice.RESULT`.
        "id": "M16_dice_result",
        "regex": dice.RESULT.pattern,
        "construct": "dice_result",
        "proposedNodeShape": {"note": "a die's result (results table, 'if the result is', 706.3) is not in the engine"},
    },
    {
        # "prevent all [combat] damage ..." in any wording, except the one sentence P062 reads (from 0.24). Named, never
        # guessed (ruling 6d18ab9 item 2). `prevention.NEIGHBOUR_REGEX`.
        "id": "M17_damage_prevention",
        "regex": prevention.NEIGHBOUR_REGEX,
        "excepts": [(prevention.SENTENCE_REGEX, "0.24")],
        "construct": "damage_prevention",
        "proposedNodeShape": {"note": prevention.NOTE},
    },
]


def word_number(token: str) -> int:
    token = token.strip().lower()
    if token in NUMBER_WORDS:
        return NUMBER_WORDS[token]
    m = re.match(r"^(\d+)$", token)
    if m:
        return int(m.group(1))
    raise ValueError(f"unknown number token: {token!r}")


def draw_count(token: str) -> int:
    token = token.strip().lower()
    if token in ("a card", "one card"):
        return 1
    if token in NUMBER_WORDS:
        return NUMBER_WORDS[token]
    m = re.match(r"^(\d+)\s+cards?$", token)
    if m:
        return int(m.group(1))
    if token in ("two cards", "three cards"):
        return {"two cards": 2, "three cards": 3}[token]
    c = parse_count(token)
    if c is not None:
        return c
    raise ValueError(f"unknown draw count: {token!r}")


def match_missing(sentence: str, dsl: str = "0.1") -> dict | None:
    for pat in MISSING_PATTERNS:
        if "until" in pat and dsl_at_least(dsl, pat["until"]):
            continue                     # the engine has the node from this DSL minor on
        rx = pat["regex02"] if "regex02" in pat and dsl_at_least(dsl, "0.2") else pat["regex"]
        if any(dsl_at_least(dsl, since) and re.search(rx_, sentence.strip(), re.IGNORECASE)
               for rx_, since in pat.get("excepts", [])):
            continue
        if re.search(rx, sentence, re.IGNORECASE):
            return {
                "construct": pat["construct"],
                "oraclePhrase": sentence.strip(),
                "proposedNodeShape": pat["proposedNodeShape"],
            }
    return None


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


def _since_ok(pat: dict, dsl: str) -> bool:
    """A pattern only matches contracts at or past its `since` version.

    Numeric (major, minor) comparison via dsl_at_least: a string `<=`
    would order "0.10" before "0.2".
    """
    return dsl_at_least(dsl, pat.get("since", "0.1"))


def match_pattern(sentence: str, dsl: str = "0.1") -> tuple[dict | None, dict | None]:
    """Try every pattern against one sentence.

    Returns (pattern_dict_or_None, match_or_None).
    """
    s = sentence.strip()
    for pat in PATTERNS:
        if not _since_ok(pat, dsl):
            continue
        rx = pat["regex02"] if "regex02" in pat and dsl_at_least(dsl, "0.2") else pat["regex"]
        m = re.match(rx, s, re.IGNORECASE)
        if m and "accept" in pat and not pat["accept"].search(s):
            continue
        if m:
            return pat, m
    return None, None


def _read_043(s: str, dsl: str) -> tuple[str | None, dict] | None:
    """The texts of `choices.py`, `x_costs.py`, `exile_play.py` and `auras.py` (DSL 0.43)."""
    if not dsl_at_least(dsl, choices.SINCE):
        return None
    man, text = events._manifest(), " ".join(s.split())
    built = choices.read_trigger(text, man, dsl)
    if built is None:
        built = exile_play.read(text, man, dsl, batch14.parse_costs)
    if built is not None and not isinstance(built, Refused):
        built = {"ability": built}
    if built is None:
        built = x_costs.spell_body(text, man, dsl, lambda t, d: parse_text(t, d))
        if built is not None and not isinstance(built, Refused):
            built = {"spell": built}
    if built is None:
        built = auras.read(text, man, dsl, lambda t: _read_sentence(t, dsl))
    if built is None:
        return None
    if isinstance(built, Refused):
        return None, {"missing_only": {"construct": built.construct, "oraclePhrase": s.strip(),
                                       "proposedNodeShape": {"note": built.reason}}}
    return "P160_c11", built


def _read_sentence(s: str, dsl: str) -> tuple[str | None, dict]:
    """One sentence through the missing-construct detectors and the patterns -> (pattern id, fragment).
    {} is "no pattern read it"; {"missing_only": record} is a missing-construct hit."""
    joined = batch4.read_joined(s, dsl, parse_activation_costs)
    if joined is not None:                                 # P095: a sentence only `batch4.join` makes (DSL 0.28)
        return joined
    joined = batch5.read_joined(s, dsl)
    if joined is not None:                                 # P099: a sentence only `batch5.join` makes (DSL 0.30)
        return joined
    joined = batch6.read_joined(s, dsl)
    if joined is not None:                                 # P102-P104: a text only `batch6.join` makes (DSL 0.35)
        return joined
    cast = other_casts.read(" ".join(s.split()), events._manifest(), dsl, batch14.parse_costs)   # P177-P179 (0.44)
    if isinstance(cast, Refused):
        return None, {"missing_only": {"construct": cast.construct, "oraclePhrase": s.strip(),
                                       "proposedNodeShape": {"note": cast.reason}}}
    if cast is not None:
        return "P177_cast", cast
    for reader in (mixed_mana, group_bonus, pay_reveal, token_copy, attack_goad, creature_grants):   # P180-P199
        built = reader.read(" ".join(s.split()), events._manifest(), dsl)
        if isinstance(built, Refused):
            return None, {"missing_only": {"construct": built.construct, "oraclePhrase": s.strip(),
                                           "proposedNodeShape": {"note": built.reason}}}
        if built is not None:
            return ("P180_c13" if reader in (mixed_mana, group_bonus, pay_reveal) else "P188_c14a"), built
    text, man = " ".join(s.split()), events._manifest()
    for reader in (planeswalkers, chosen_destroy, library_top, class_levels):   # P200-P215
        args = (lambda t: _read_sentence(t, dsl)[1],) if reader in (planeswalkers, chosen_destroy) else ()
        built = reader.read(text, man, dsl, *args)
        if isinstance(built, Refused):
            return None, {"missing_only": {"construct": built.construct, "oraclePhrase": s.strip(),
                                           "proposedNodeShape": {"note": built.reason}}}
        if built is not None:
            return "P200_c14b", built
    built = monarch_sneak.read(text, man, dsl, lambda t: _read_sentence(t, dsl)[1])   # P216-P219
    if isinstance(built, Refused):
        return None, {"missing_only": {"construct": built.construct, "oraclePhrase": s.strip(),
                                       "proposedNodeShape": {"note": built.reason}}}
    if built is not None:
        return "P216_c15", built
    built = stack_copies.read(text, man, dsl, batch14.parse_costs)   # P220-P222
    if isinstance(built, Refused):
        return None, {"missing_only": {"construct": built.construct, "oraclePhrase": s.strip(),
                                       "proposedNodeShape": {"note": built.reason}}}
    if built is not None:
        return "P220_c16", built
    built = attack_duty.read(text, man, dsl)   # P223-P224
    if isinstance(built, Refused):
        return None, {"missing_only": {"construct": built.construct, "oraclePhrase": s.strip(),
                                       "proposedNodeShape": {"note": built.reason}}}
    if built is not None:
        return "P223_c17", built
    for reader in (sagas, prepared):   # P226-P230
        built = reader.read(text, man, dsl, lambda t: _read_sentence(t, dsl)[1])
        if isinstance(built, Refused):
            return None, {"missing_only": {"construct": built.construct, "oraclePhrase": s.strip(),
                                           "proposedNodeShape": {"note": built.reason}}}
        if built is not None:
            return "P226_c18", built
    early = _read_043(s, dsl)                              # P164-P175 (DSL 0.43)
    if early is not None:
        return early
    early = batch14.read(s, events._manifest(), dsl, lambda t: _read_sentence(t, dsl))   # P146-P159 (DSL 0.42)
    if early is not None:
        return early
    early = batch13.read_joined(s, events._manifest(), dsl)   # P137-P145 (DSL 0.40, 0.41)
    if early is not None:
        return early
    early = batch12.read_joined(s, events._manifest(), dsl)   # P130: a text `batch12.join` makes (DSL 0.39)
    if early is not None:
        return early
    early = batch9.read(s, events._manifest(), dsl)
    if early is not None:                                  # 0.36 shapes an older reader would refuse first
        return early
    early = batch10.read(s, events._manifest(), dsl, lambda t: _read_sentence(t, dsl))   # 0.37 (C8c)
    if early is not None:
        return early
    early = batch11.read(s, events._manifest(), dsl)      # 0.38 (C8d)
    if early is not None:
        return early
    miss = match_missing(s, dsl)
    if miss:
        return None, {"missing_only": miss}
    pat, m = match_pattern(s, dsl)
    frag = build_from_match(pat["id"], m, s, dsl) if pat is not None else {}
    if not frag:
        # Card batch 2 (DSL 0.26, `batch2.py`) reads only what no older pattern read, so every older output is unchanged.
        alt = batch2.read(s, dsl)
        if alt is not None:
            return alt
        # The compiler-only side job (DSL 0.26, `mana_timing.py`): also only what no older pattern read.
        alt = mana_timing.read(s, dsl, parse_activation_costs)
        if alt is not None:
            return alt
        # Card batch 3 (DSL 0.27, `batch3.py`): also only what no older reader read.
        alt = batch3.read(s, dsl, parse_activation_costs)
        if alt is not None:
            return alt
        # Card batch 4 (DSL 0.28, `batch4.py`): also only what no older reader read.
        alt = batch4.read(s, dsl, parse_activation_costs)
        if alt is not None:
            return alt
        # Card batch 5 (DSL 0.29, `batch5.py`): also only what no older reader read.
        alt = batch5.read(s, dsl, parse_activation_costs)
        if alt is not None:
            return alt
        # Card batch 6 (DSL 0.35, `batch6.py`): also only what no older reader read.
        alt = batch6.read(s, dsl, parse_activation_costs)
        if alt is not None:
            return alt
        # Card batch 8 (DSL 0.35, `batch8.py`): also only what no older reader read.
        alt = batch8.read(s, dsl)
        if alt is not None:
            return alt
    if pat is None:
        return None, {}
    return pat["id"], frag


def _read_without_label_or_may(s: str, dsl: str) -> tuple[str, dict] | None:
    """A sentence no pattern read as written, read again without an ability word ("Enrage — ") and without a leading
    "you may" (`optional.py`). Used only when what remains is read in full by a pattern; an unread remainder leaves the
    sentence as it was. "you may" becomes `optional` on the one effect, or a named refusal (a spell, more than one
    effect, a kind or node the manifest does not list)."""
    for rest, may in optional.strip(s):
        pid, frag = _read_sentence(rest, dsl)
        if pid is None or not frag or "missing_only" in frag or pid == "P022_modal":
            continue
        if "missing" in frag:
            return pid, {"missing": {**frag["missing"], "oraclePhrase": s.strip()}}
        if may:
            made = optional.make_optional(frag, events._manifest(), dsl)
            if isinstance(made, Refused):
                return pid, {"missing": {"construct": made.construct, "oraclePhrase": s.strip(),
                                         "proposedNodeShape": {"note": made.reason}}}
            frag = made
        return pid, frag
    return None


def _read_from_hand(s: str, dsl: str) -> tuple[str, dict] | None:
    """"[Channel — ]<costs>, Discard this card: <effect>" read as "<costs>: <effect>" by the patterns that exist, then
    made an ability from the hand (`activated_extras.py`). Used only for a sentence nothing read as written, and only
    when what remains is read in full as one plain activated ability."""
    split = activated_extras.split_hand_cost(s)
    if split is None:
        return None
    text, position = split
    pid, frag = _read_sentence(text, dsl)
    if pid is None or not frag or "missing_only" in frag or pid == "P022_modal":
        return None
    if "missing" in frag:
        return pid, {"missing": {**frag["missing"], "oraclePhrase": s.strip()}}
    if "ability" not in frag:
        return None
    ability = activated_extras.to_hand_ability(frag["ability"], position)
    if ability is None:
        return None
    refusal = activated_extras.hand_refusal(events._manifest(), dsl)
    if refusal is not None:
        return pid, {"missing": {"construct": refusal.construct, "oraclePhrase": s.strip(),
                                 "proposedNodeShape": {"note": refusal.reason}}}
    return pid, {"ability": ability}


def parse_sentences(
    sentences: list[str],
    dsl: str = "0.1",
    ability_costs: dict[str, list[dict | None]] | None = None,
    if_you_do: dict[str, list[list[dict] | None]] | None = None,
    restrictions: dict[str, list[dict | None]] | None = None,
) -> tuple[list[dict], dict | None, list[str], list[dict]]:
    """Parse normalised sentences into DSL fragments.

    Returns (abilities, spell_or_None, residue, missing).
    `abilities` are ability dicts, `spell_or_None` is a spellBody (for
    instants/sorceries), `residue` sentences no pattern covered, `missing`
    missing-node records. Modal detection returns modes via spell=None and
    a modal marker in residue handling (see parse_text). `dsl` selects the
    target contract (see build_from_match).
    """
    abilities: list[dict] = []
    spell: dict | None = None
    residue: list[str] = []
    missing: list[dict] = []
    modal_hit = False
    queued = {k: list(v) for k, v in (ability_costs or {}).items()}
    queued_follow = {k: list(v) for k, v in (if_you_do or {}).items()}
    queued_restriction = {k: list(v) for k, v in (restrictions or {}).items()}

    for s in sentences:
        own_cost = queued[s].pop(0) if queued.get(s) else None
        own_follow = queued_follow[s].pop(0) if queued_follow.get(s) else None
        own_restriction = queued_restriction[s].pop(0) if queued_restriction.get(s) else None
        pid, frag = _read_sentence(s, dsl)
        if "missing_only" in frag or not frag:
            # Not read as written: an ability word and "you may" in front of it are dropped when what remains is read
            # in full (`optional.py`); a sentence read before this change is never touched.
            alt = _read_without_label_or_may(s, dsl)
            if alt is not None:
                pid, frag = alt
        if not frag:
            hand = _read_from_hand(s, dsl)         # "Channel — {2}, Discard this card: ..." (`activated_extras.py`)
            if hand is not None:
                pid, frag = hand
        if "missing_only" in frag:
            missing.append(frag["missing_only"])
            residue.append(s)
            continue
        if not frag:
            residue.append(s)
            continue
        if "missing" in frag:                    # read in full and refused with a named reason (P049-P051)
            missing.append(frag["missing"])
            residue.append(s)
            continue
        if pid == "P022_modal":
            modal_hit = True
            residue.append(s)
            continue
        if "ability" in frag:
            if SELF_COST_MODIFIER in frag["ability"] and any(SELF_COST_MODIFIER in a for a in abilities):
                residue.append(s)                  # a card has one self cost modifier field: never merge two (C4)
                continue
            if own_cost is not None:
                frag["ability"]["costModifier"] = own_cost
            if own_follow is not None:           # the effects of the "If you do, ..." sentence that follows (`ifYouDid`)
                frag["ability"]["effects"] = list(frag["ability"]["effects"]) + own_follow
            if own_restriction is not None:     # "Activate only as a sorcery." etc. on its line (`mana_timing.py`)
                frag["ability"] = {**frag["ability"], **own_restriction}
            abilities.append(frag["ability"])
        elif "abilityCost" in frag:                # no activated ability before it on its line
            missing.append({"construct": "cost_modifier_activated", "oraclePhrase": s.strip(),
                            "proposedNodeShape": {"note": "no activated ability on its line to belong to"}})
            residue.append(s)
        elif "abilities" in frag:
            # A single sentence producing more than one ability atomically
            # (e.g. "Equipped creature gets +N/+M and has <keyword>.") --
            # build_from_match already returned {} instead when any part of
            # the combination wasn't representable, so this is never partial.
            abilities.extend(frag["abilities"])
        elif "spell" in frag:
            if spell is not None:
                # Two spell bodies: only valid for multi-ability permanents
                # if both are abilities; two spells = ambiguous -> residue.
                residue.append(s)
                continue
            spell = frag["spell"]
        else:
            residue.append(s)

    modal_modes: dict | None = None
    if modal_hit:
        modal_modes = build_modal(sentences, dsl)
        if modal_modes is None:
            missing.append(
                {
                    "construct": "modal_modes",
                    "oraclePhrase": "Choose one — ...",
                    "proposedNodeShape": {
                        "modes": {"choose": 1, "options": [{"label": "...", "effects": []}]},
                        "note": "schema HAS modes but option-effect mapping needs per-option patterns",
                    },
                }
            )
    return abilities, spell, residue, missing


def build_modal(sentences: list[str], dsl: str = "0.1") -> dict | None:
    """Assemble a modes block from modal oracle text.

    Handles 'Choose one — \\n• opt1 \\n• opt2' where each option is itself
    pattern-parseable (currently draw/destroy/counter/gainLife options).
    Returns None if any option is unparseable (caller records missing).
    """
    full = " ".join(sentences)
    m = re.match(r"^Choose (one|two) —\.?\s*(.*)$", full, re.IGNORECASE | re.DOTALL)
    if not m:
        return None
    choose = 1 if m.group(1).lower() == "one" else 2
    rest = m.group(2)
    # Options split on • (already split into sentences may have lost bullets;
    # re-split on '•' fallback: split on period-boundaries starting with •).
    opts = [o.strip() for o in re.split(r"•", rest) if o.strip()]
    if len(opts) < 2:
        # Try splitting sentences that start after the header.
        opts = [s for s in sentences[1:] if s.strip()]
        if len(opts) < 2:
            return None
    options = []
    for o in opts:
        o = o.strip()
        if not o.endswith("."):
            o += "."
        pat, mm = match_pattern(o, dsl)
        if pat is None or mm is None:
            return None
        frag = build_from_match(pat["id"], mm, o, dsl)
        if "spell" not in frag:
            return None
        sp = frag["spell"]
        options.append(
            {
                "label": o,
                "targets": sp.get("targets", "none"),
                "effects": sp["effects"],
            }
        )
    return {"choose": choose, "options": options}


PERMANENT_TYPES = frozenset({"Artifact", "Creature", "Enchantment", "Land", "Planeswalker", "Battle"})


def stray_spell_sentences(types: list[str], spell: dict | None, oracle_text: str, dsl: str) -> list[str]:
    """The permanent guard (ruling 2026-11-27-1ae8518 item 5): a permanent card never carries a one-shot
    top-level `spell`. -> [] when that holds; else the sentences that built the spell (the whole text when
    no single sentence did, e.g. a proposal from the LLM stage)."""
    from .normalize import split_sentences

    if spell is None or not PERMANENT_TYPES & set(types):
        return []
    found = []
    for sentence in split_sentences(oracle_text):
        pat, m = match_pattern(sentence, dsl)
        if pat is not None and "spell" in build_from_match(pat["id"], m, sentence, dsl):
            found.append(sentence)
    return found or [oracle_text]


def _merge_bound_residue(marked: list[tuple[str, bool]], parsed: list[str]) -> list[str]:
    """The bound sentences and the parser's own residue as one list, in text order."""
    pending = Counter(parsed)
    out: list[str] = []
    for sentence, bound in marked:
        if bound:
            out.append(sentence)
        elif pending[sentence]:
            pending[sentence] -= 1
            out.append(sentence)
    assert not +pending, f"residue not found in the text: {list(+pending)}"      # never drop residue (C4)
    return out


def _bind_ability_costs(marked: list[tuple[str, bool]], dsl: str) \
        -> tuple[list[tuple[str, bool]], dict[str, list[dict | None]]]:
    """"This ability costs {1} less to activate ..." belongs to the activated ability before it on its line
    (P053). -> (the sentences with each consumed cost sentence removed, {host sentence: its modifier per
    occurrence}). It is consumed when the host parses to one activated ability (the modifier goes on it) or
    when the host is residue, which keeps the card out whole (C4). Any other host leaves it as residue; so
    does a second one."""
    consumed: set[int] = set()
    hosts: dict[str, list[dict | None]] = {}
    host: int | None = None
    done = False
    for i, (sentence, bound) in enumerate(marked):
        if not bound:
            host, done = i, False
            hosts.setdefault(sentence, []).append(None)
            continue
        if host is None or done or match_missing(sentence, dsl):
            continue
        pat, m = match_pattern(sentence, dsl)
        if pat is None or pat["id"] != "P053_cost_modifier":
            continue
        cost = build_from_match(pat["id"], m, sentence, dsl).get("abilityCost")
        text = marked[host][0]
        if cost is None or ":" not in re.sub(r'"[^"]*"', "", text):
            continue
        abilities, spell, residue, _missing = parse_sentences([text], dsl)
        if residue == [text]:
            consumed.add(i)
        elif not residue and spell is None and len(abilities) == 1 and abilities[0].get("kind") == "activated":
            consumed.add(i)
            hosts[text][-1] = cost
        done = i in consumed
    return [x for i, x in enumerate(marked) if i not in consumed], hosts


def _bind_if_you_do(marked: list[tuple[str, bool]], dsl: str) \
        -> tuple[list[tuple[str, bool]], dict[str, list[list[dict] | None]]]:
    """"{cost}: You may <A>. If you do, <B>." -> `<B>` belongs to the activated ability before it on its line. B is read
    as the same ability with the same cost ("{cost}: <B>"), and its effects, each with `ifYouDid`, join the host's.
    -> (the sentences with each consumed "If you do" sentence removed, {host sentence: its extra effects per
    occurrence}). A sentence that cannot be bound stays where it was and ends as residue (C4); a host that is residue
    keeps its "If you do" sentence out of the way (it is bound, so `_merge_bound_residue` adds it to the residue)."""
    consumed: set[int] = set()
    hosts: dict[str, list[list[dict] | None]] = {}
    host: int | None = None
    done = False
    for i, (sentence, bound) in enumerate(marked):
        if not bound:
            host, done = i, False
            hosts.setdefault(sentence, []).append(None)
            continue
        m = optional.IF_YOU_DO.match(sentence.strip())
        if host is None or done or m is None or match_missing(sentence, dsl):
            continue
        text = marked[host][0]
        costs, sep, _ = re.sub(r'"[^"]*"', lambda q: "_" * len(q.group(0)), text).partition(":")
        if not sep:
            continue
        cost_text = text[:len(costs)]
        abilities, spell, residue, _missing = parse_sentences([text], dsl)
        if residue or spell is not None or len(abilities) != 1:
            continue
        host_ability = abilities[0]
        follow_abilities, follow_spell, follow_residue, _fm = parse_sentences([f"{cost_text}: {m.group('rest')}"], dsl)
        if follow_residue or follow_spell is not None or len(follow_abilities) != 1:
            continue
        follow = follow_abilities[0]
        if follow.get("kind") != "activated" or follow.get("costs") != host_ability.get("costs") \
                or follow.get("costModifier") or follow.get("timing") != host_ability.get("timing"):
            continue
        effects = optional.if_you_do_effects(follow["effects"], host_ability, events._manifest(), dsl)
        if isinstance(effects, Refused):
            continue
        hosts[text][-1] = effects
        consumed.add(i)
        done = True
    return [x for i, x in enumerate(marked) if i not in consumed], hosts


def _bind_second_effect(marked: list[tuple[str, bool]], dsl: str, taken: dict[str, list]) \
        -> tuple[list[tuple[str, bool]], dict[str, list[list[dict] | None]]]:
    """"{cost}: <A>. You gain N life." -> "You gain N life." is the second effect of the activated ability before it on its
    line (`activated_extras.py`). -> (the sentences with each consumed sentence removed, {host sentence: the extra
    effects per occurrence}). Consumed only when the host parses alone to exactly one activated ability with one effect,
    has no "If you do" effects already (`taken`), and the manifest allows a second effect; any other sentence stays where
    it was and ends as residue (C4)."""
    consumed: set[int] = set()
    hosts: dict[str, list[list[dict] | None]] = {}
    host: int | None = None
    done = False
    index = 0
    for i, (sentence, bound) in enumerate(marked):
        if not bound:
            host, done = i, False
            index = len(hosts.setdefault(sentence, []))
            hosts[sentence].append(None)
            continue
        effect = activated_extras.gain_life_effect(sentence) or (
            batch7.damage_to_you_effect(sentence) if dsl_at_least(dsl, batch7.SINCE) else None)
        if host is None or done or effect is None or match_missing(sentence, dsl):
            continue
        text = marked[host][0]
        if ":" not in re.sub(r'"[^"]*"', "", text):
            continue
        if taken.get(text) and index < len(taken[text]) and taken[text][index] is not None:
            continue
        abilities, spell, residue, _missing = parse_sentences([text], dsl)
        if residue or spell is not None or len(abilities) != 1 or abilities[0].get("kind") != "activated" \
                or len(abilities[0].get("effects", [])) != 1:
            continue
        if activated_extras.second_effect_refusal(abilities[0], events._manifest(), dsl,
                                                  effect["node"]) is not None:
            continue
        hosts[text][index] = [effect]
        consumed.add(i)
        done = True
    return [x for i, x in enumerate(marked) if i not in consumed], hosts


def _bind_activation_restriction(marked: list[tuple[str, bool]], dsl: str) \
        -> tuple[list[tuple[str, bool]], dict[str, list[dict | None]], list[dict]]:
    """"{cost}: <A>. Activate only as a sorcery." / "... Activate only once each turn." -> the restriction belongs to the
    activated ability before it on its line (`mana_timing.py`; like `_bind_second_effect`). -> (the sentences with each
    consumed restriction removed, {host sentence: the fields per occurrence}, named refusals). Consumed only when the host
    parses alone to exactly one activated ability and the manifest implements the value; any other sentence stays where it
    was and ends as residue (C4), with the named refusal `activation_restriction` when only the gate stopped it."""
    consumed: set[int] = set()
    hosts: dict[str, list[dict | None]] = {}
    refusals: list[dict] = []
    host: int | None = None
    host_ability: dict | None = None
    index = 0
    for i, (sentence, bound) in enumerate(marked):
        if not bound:
            host, host_ability = i, None
            index = len(hosts.setdefault(sentence, []))
            hosts[sentence].append(None)
            text = sentence
            if ":" in re.sub(r'"[^"]*"', "", text):
                abilities, spell, residue, _missing = parse_sentences([text], dsl)
                if not residue and spell is None and len(abilities) == 1 and abilities[0].get("kind") == "activated":
                    host_ability = abilities[0]
            continue
        fields = mana_timing.restriction_fields(sentence)
        if fields is None and host is not None and host_ability is not None and not match_missing(sentence, dsl):
            # Card batch 3 (DSL 0.27): "Activate only if ...", "Spend this mana only ...", a spend rider (`batch3.py`).
            so_far = hosts[marked[host][0]][index] or {}
            extra = batch3.follow(sentence, {**host_ability, **so_far}, dsl)
            if extra is None:                              # card batch 4 (DSL 0.28): an "Activate only during" step
                extra = batch4.follow(sentence, {**host_ability, **so_far}, dsl)
            if isinstance(extra, Refused):
                refusals.append({"construct": extra.construct, "oraclePhrase": sentence.strip(),
                                 "proposedNodeShape": {"note": extra.reason}})
            elif extra is not None:
                hosts[marked[host][0]][index] = {**so_far, **extra}
                consumed.add(i)
            continue
        if host is None or host_ability is None or fields is None or match_missing(sentence, dsl):
            continue
        so_far = hosts[marked[host][0]][index] or {}
        refusal = mana_timing.restriction_refusal({**host_ability, **so_far}, fields, events._manifest(), dsl)
        if refusal is not None:
            refusals.append({"construct": refusal.construct, "oraclePhrase": sentence.strip(),
                             "proposedNodeShape": {"note": refusal.reason}})
            continue
        hosts[marked[host][0]][index] = {**so_far, **fields}
        consumed.add(i)
    return [x for i, x in enumerate(marked) if i not in consumed], hosts, refusals


def _manifest_for_conditions() -> dict:
    from . import events
    return events._manifest()


def _refuse_shared_target(spell: dict | None, sentences: list[str], residue: list[str],
                          missing: list[dict]) -> tuple[dict | None, list[str]]:
    """C9a (CR 601.2c; Agony Warp ruling 2017-03-14): each "target" in a spell picks its own. The engine asks once for a
    spell, so one that says "target <noun>" twice is refused, never compiled with one shared target (C4)."""
    if spell is None:
        return spell, residue
    text = [s for s in sentences if ":" not in s]
    nouns = [n.lower() for s in text for n in re.findall(r"\btarget ([a-z]+)", s, re.IGNORECASE) if n.lower() != "of"]
    if len(nouns) == len(set(nouns)):
        return spell, residue
    bad = [s for s in text if re.search(r"\btarget [a-z]", s, re.IGNORECASE)]
    for s in bad:
        missing.append({"construct": "shared_target", "oraclePhrase": s.strip(),
                        "proposedNodeShape": {"note": "a spell with two \"target\"s of one noun needs two choices"}})
    return None, residue + [s for s in bad if s not in residue]


def parse_text(
    oracle_text: str,
    dsl: str = "0.1",
) -> tuple[list[dict], dict | None, dict | None, list[str], list[dict]]:
    """Full text parse: keywords + patterns.

    Returns (abilities, spell, modes, residue, missing). Caller decides
    compiled vs unparseable: any residue or missing -> not fully parsed.
    `dsl` selects the target contract (see build_from_match).
    """
    from .keywords import extract_keywords
    from .normalize import mark_after_activated

    chosen = choices.read_text(oracle_text, events._manifest(), dsl, parse_text)   # P160-P163: bullets and gift (0.43)
    if chosen is not None:
        return chosen
    classed = class_levels.read_text(oracle_text, events._manifest(), dsl, parse_text)   # P212 (0.46)
    if classed is not None:
        return classed
    saga = sagas.read_text(oracle_text, events._manifest(), dsl, parse_text)   # P225 (0.49)
    if saga is not None:
        return saga
    lines, ways = other_casts.split_ways(mark_after_activated(oracle_text), dsl)     # P176: overload, flashback (0.44)
    marked = batch7.strip_ability_words(lines, dsl)        # card batch 7: 'Landfall — Whenever ...'
    if dsl_at_least(dsl, "0.25"):
        marked = grants.join_attach_then_grant(marked)     # P071: the attach trigger and its "That creature gains"
    marked = batch3.join(marked, dsl)                      # P079 / P086: two-sentence wordings read as one (0.27)
    marked = batch4.join(marked, dsl)                      # P094 / P095: two-sentence wordings read as one (0.28)
    marked = batch5.join(marked, dsl)                      # P099: Exile target creature + its controller gains life (0.30)
    marked = batch6.join(marked, dsl)                      # P102-P104: spell bodies, activations and triggers read whole (0.35)
    marked = batch12.join(marked, events._manifest(), dsl)   # P130/P131: a look and its continuation sentences (0.39)
    marked = batch13.join(marked, events._manifest(), dsl)   # P144/P145: a trigger and its second sentence (0.40)
    marked = batch14.join(marked, events._manifest(), dsl)   # P146-P158: sentences read only together (0.42)
    marked = x_costs.join(marked) if dsl_at_least(dsl, "0.43") else marked   # P168
    marked = exile_play.join(marked, dsl)                  # P169/P170
    marked = auras.join(marked, dsl)                       # P175
    marked = other_casts.join(marked, dsl)                 # P179
    marked = mixed_mana.join(marked, dsl)                  # P181/P182
    marked = pay_reveal.join(marked, dsl)                  # P187
    for reader in (token_copy, attack_goad, creature_grants,    # P188-P199
                   planeswalkers, chosen_destroy, class_levels, monarch_sneak,
                   stack_copies, attack_duty, prepared):    # P200-P230
        marked = reader.join(marked, dsl)
    sentences = [s for s, _ in marked]
    marked, ability_costs = _bind_ability_costs(marked, dsl)
    marked, if_you_do = _bind_if_you_do(marked, dsl)
    marked, second = _bind_second_effect(marked, dsl, if_you_do)
    marked, restrictions, restriction_missing = _bind_activation_restriction(marked, dsl)
    for host_text, extras in second.items():
        for i, extra in enumerate(extras):
            if extra is not None:
                if_you_do.setdefault(host_text, [None] * len(extras))[i] = extra
    keywords, ward_abilities, remaining, kw_missing = extract_keywords([s for s, bound in marked if not bound], dsl)
    # A protection line P066/P067 read at this stamp is not a missing keyword (0.25, engine 0.3.36).
    kw_missing = [k for k in kw_missing if not grants.reads(k.get("oraclePhrase", ""), dsl)
                  and not auras.reads(k.get("oraclePhrase", ""), events._manifest(), dsl)   # P171
                  and not isinstance(batch12.spell(k.get("oraclePhrase", ""), events._manifest(), dsl), dict)   # P135
                  and not (dsl_at_least(dsl, batch13.SINCE) and k.get("oraclePhrase", "").strip().rstrip(".") == "Myriad")]
    abilities, spell, residue, pat_missing = parse_sentences(remaining, dsl, ability_costs, if_you_do, restrictions)
    # A sentence bound to an activated ability on its line is not parsed alone: no pattern joins it to
    # that ability, so it is residue (C4).
    residue = _merge_bound_residue(marked, residue)
    abilities = list(ward_abilities) + abilities
    missing = list(kw_missing) + list(pat_missing) + restriction_missing
    # Re-check residue for missing constructs missed earlier.
    for r in residue:
        mm = match_missing(r, dsl)
        if mm and all(x["oraclePhrase"] != mm["oraclePhrase"] for x in missing):
            missing.append(mm)
    modes: dict | None = None
    if any("Choose one" in s or "Choose two" in s for s in sentences):
        modes = build_modal(sentences, dsl)
    if modes is not None:
        # Modal options are consumed into modes; standalone spell/ability
        # fragments from option sentences must not leak into residue.
        return list(ward_abilities), None, modes, [], list(kw_missing)
    # A roll on a card whose text depends on the result is refused with it (`dice.py`): never a roll without the
    # table or the "equal to the result" that gives it meaning (C4). Checked here, over the whole card, because the
    # result sentence is often bound to the roll's activated ability and never reaches parse_sentences.
    unread = [s for s in sentences if batch14.read(s, events._manifest(), dsl, lambda t: (None, {})) is None
              and not class_levels.ROLL_BENEATH.fullmatch(" ".join(s.split()))
              and not isinstance(attack_duty.read(" ".join(s.split()), events._manifest(), dsl), dict)]
    if dice.has_result_text(unread) and (dice.has_roll(abilities) or dice.has_roll(spell)):
        abilities = [a for a in abilities if not dice.has_roll(a)]
        spell = None if dice.has_roll(spell) else spell
        for s in sentences:
            if dice.ROLL_CLAUSE.search(s) and not dice.RESULT.search(s):
                if s not in residue:
                    residue.append(s)
                missing.append({"construct": "dice_result", "oraclePhrase": s.strip(),
                                "proposedNodeShape": {"note": "this card's text depends on the result of the roll"}})
        order = {s: i for i, s in enumerate(sentences)}
        residue = sorted(residue, key=lambda r: order.get(r, len(order)))
    # Card batch 8: "<a spell already read>. Draw a card." as one effect list.
    spell, residue = batch8.append_spell_tail(spell, sentences, residue, dsl, lambda t: parse_sentences([t], dsl)[1])
    spell, residue = other_casts.append_free_cast(spell, sentences, residue, events._manifest(), dsl, batch8._shape_key)
    spell, residue = _refuse_shared_target(spell, sentences, residue, missing)
    spell, residue, way_missing = other_casts.apply_ways(ways, spell, modes, residue, events._manifest(), dsl)
    missing.extend(way_missing)
    abilities = batch5.drop_unsatisfiable_planeswalker_conditions(abilities, sentences, residue, missing, _manifest_for_conditions())
    # Dedupe missing records (keyword extraction and sentence parsing can
    # flag the same sentence twice).
    seen: set[tuple[str, str]] = set()
    uniq: list[dict] = []
    for mrec in missing:
        key = (mrec.get("construct", ""), mrec.get("oraclePhrase", ""))
        if key not in seen:
            seen.add(key)
            uniq.append(mrec)
    return abilities, spell, modes, residue, uniq
