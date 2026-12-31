"""Pattern parser, one part: the pattern rows, tried in this order. See `patterns.py`."""

from __future__ import annotations

from .search import CLAUSE as _SEARCH_CLAUSE
from .watchers import REGEX as WATCHER_REGEX
from .cost_modifiers import AFFINITY_REGEX, REGEX as COST_MODIFIER_REGEX
from . import (
    amounts, batch2, batch3, batch4, batch5, batch7, batch8, dice, events, grants, mana_timing, prevention,
    spell_targets, trigger_targets)
from .pattern_costs import _COSTS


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
