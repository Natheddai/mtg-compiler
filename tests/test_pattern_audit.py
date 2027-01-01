"""C4/C8 audit: every branch a pattern regex accepts must be consumed by its builder."""
import json
import sys
from pathlib import Path

import pytest

from mtg_compiler import patterns
from mtg_compiler.patterns import match_pattern
from mtg_compiler.version import ENGINE_VERSION, dsl_at_least

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from deck_report import ORACLE_STAMP, compile_card  # noqa: E402

CAPS = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
MV = "Exile target creature with mana value 3 or less."


def _card(text, type_line="Instant", name="Audit Probe"):
    return {"oracle_id": "audit-" + name.lower().replace(" ", "-"), "name": name, "mana_cost": "{2}{W}",
            "type_line": type_line, "oracle_text": text, "color_identity": ["W"], "layout": "normal",
            "set": "tst", "set_type": "expansion", "games": ["paper"]}


def _compiled(text, **kw):
    return compile_card(_card(text, **kw), ORACLE_STAMP, CAPS)[0]


# Deeper, compile-level tests for the two patterns that had them before this
# slice (kept: they exercise the full pipeline, not just the regex).
@pytest.mark.parametrize("text", ["Return target creature with mana value 3 or less.",
                                  "Exile target creature to its owner's hand."])
def test_p021_rejects_clauses_it_cannot_carry(text):
    assert _compiled(text) is None


def test_p021_never_drops_the_condition_joined_parts_reads():
    """P021 can't carry "with mana value 3 or less"; `joined_parts.py` reads the clause in full (`test_joined_parts.py`)."""
    target = _compiled(MV)["spell"]["effects"][0]["target"]
    assert target["stats"] == [{"stat": "manaValue", "op": "<=", "value": 3}]


def test_p021_still_matches_bounce():
    assert _compiled("Return target creature to its owner's hand.")["spell"]["effects"][0]["destination"] == "hand"


@pytest.mark.parametrize("text", ["Create a 1/1 Goblin creature token with haste.",
                                  "Create a 1/1 Goblin creature token with flying and haste.",
                                  "Create a 1/1 Goblin creature token with vigilance."])
def test_p019_rejects_unconsumed_keywords(text):
    # P019 itself still refuses them; at DSL 0.35 batch 6's token clause reads the keywords in full (`test_batch6.py`),
    # so the premise is checked at the stamp before it.
    assert compile_card(_card(text, type_line="Sorcery"), "0.34", CAPS)[0] is None


def test_p019_flying_still_compiles():
    c = _compiled("Create a 1/1 Goblin creature token with flying.", type_line="Sorcery")
    assert c["spell"]["effects"][0]["keywords"] == ["flying"]


# C8 (owed test, C8 ruling 2026-11-26-b15944c): every pattern in
# patterns.PATTERNS maps to at least one negative (must-not-match) case --
# real-Magic-style wording that shares the pattern's key words but means
# something the pattern cannot carry. The covered set is DERIVED from this
# table's keys (test_every_pattern_has_a_negative_case below), so there is no
# separate hand-written allowlist to fall out of sync. P019/P021's sentences
# here are the same ones exercised at compile level above (folded in, not
# duplicated effort) -- the compile-level tests additionally prove *what*
# happens to them (residue -> unparseable); this table only proves this
# pattern's regex does not also claim them.
NEGATIVE_CASES: dict[str, list[str]] = {
    "P001_land_mana": [
        # Command Tower-style filter land: shares "{T}: Add" but names no
        # single WUBRGC letter.
        "{T}: Add one mana of any color.",
    ],
    "P002_draw_spell": [
        # Tormenting Voice-style loot: shares "Draw two cards" but the
        # pattern has no slot for a forced discard.
        "Draw two cards, then discard a card.",
    ],
    "P003_destroy": [
        "Destroy target creature. Its controller creates a 1/1 colorless Eldrazi Spawn creature token.",
    ],
    "P004_counter": [
        # Mana Leak.
        "Counter target spell unless its controller pays {3}.",
    ],
    "P005_gainlife_spell": [
        "You gain 3 life and draw a card.",
    ],
    "P006_etb_draw": [
        "When ~ enters the battlefield, draw a card if you control three or more artifacts.",
    ],
    "P007_dies_draw": [
        "When ~ dies, draw a card unless its controller pays {2}.",
    ],
    "P008_leaves_draw": [
        "When ~ leaves the battlefield, draw a card for each creature card in your graveyard.",
    ],
    "P009_attacks_draw": [
        "Whenever ~ attacks, draw a card and you lose 1 life.",
    ],
    "P010_dealsdamage_draw": [
        # Bloodhall Priest-style: narrower recipient ("to a player") than
        # the pattern's bare "deals damage,".
        "Whenever ~ deals damage to a player, draw a card.",
    ],
    "P011_upkeep_gain": [
        "At the beginning of your upkeep, you gain 1 life for each Cleric you control.",
    ],
    "P012_endstep_draw": [
        "At the beginning of each end step, draw a card if you have no cards in hand.",
    ],
    "P013_draw_gain": [
        "Whenever you draw a card, you gain 1 life and your opponent loses 1 life.",
    ],
    "P014_anthem": [
        # Tribal anthem (this repo's own Dain deck is Dwarves): restricted
        # to a subtype, not "Other creatures you control".
        "Other Dwarves you control get +1/+1.",
    ],
    "P015_intervening_controls": [
        # A count ("two or more") where the pattern only has "a/an <type>".
        "When ~ enters the battlefield, if you control two or more Clerics, draw a card.",
    ],
    "P016_delayed_endstep": [
        "Whenever ~ attacks, you may draw a card at the beginning of the next end step.",
    ],
    "P017_lose_life_opponents": [
        "Each opponent loses 1 life and you gain 1 life.",
    ],
    "P018_damage_spell": [
        # Arc Lightning/Electrickery-style divided damage: a wholly
        # different target shape than "to any target|target creature|...".
        "~ deals 3 damage divided as you choose among any number of target creatures.",
    ],
    "P019_token": [
        "Create a 1/1 Goblin creature token with haste.",
        "Create a 1/1 Goblin creature token with flying and haste.",
        "Create a 1/1 Goblin creature token with vigilance.",
    ],
    "P020_counters": [
        "Put a +1/+1 counter on each creature you control.",
    ],
    "P021_movezone": [
        MV,
        "Return target creature with mana value 3 or less.",
        "Exile target creature to its owner's hand.",
        "Return target creature to its owner's hand unless its controller pays {2}.",
    ],
    "P022_modal": [
        # "You may choose one --" doesn't even start with "Choose".
        "You may choose one —",
    ],
    "P023_until_eot_team": [
        "Creatures you control get +1/+1 and gain trample until end of turn.",
    ],
    "P024_anthem_yours": [
        "Creatures you control get +1/+1 as long as you control a Dwarf.",
    ],
    "P025_destroy_all": [
        "Destroy all creatures. They can't be regenerated.",
    ],
    "P026_commander_trigger": [
        "When ~ enters the battlefield, if you control your commander, draw a card for each opponent.",
    ],
    "P027_replacement_dies_exile": [
        "If ~ would die, exile it instead and you gain 1 life.",
    ],
    "P028_exile_target_creature": [
        "Exile target creature to its owner's hand.",
        "Exile target creature with mana value 3 or less.",
    ],
    "P029_enters_tapped": [
        # Shockland shape (0.11 explicitly excludes "as this enters, you may pay/reveal"): the
        # ruling's own example is "As ~ enters, you may pay 2 life. If you don't, it enters
        # tapped." -- the second sentence ends the same way P029 does, but it is not a bare
        # "~/This land enters tapped." sentence on its own.
        "If you don't, it enters tapped.",
        "If you don't, it enters the battlefield tapped.",
    ],
    "P030_battleland": [
        # Narrowest match: "basic" is required -- the non-basic "two or more lands" shape is a
        # different, unsupported condition (no selector supertype to anchor it).
        "This land enters tapped unless you control two or more lands.",
        # Real deck card, not a battle land: Abandoned Air Temple (dain.txt) names "a basic land"
        # (singular, generic count 1), a different, unsupported shape from "two or more basic".
        "This land enters tapped unless you control a basic land.",
    ],
    "P031_checkland": [
        # Triome-style three-way choice: P031's `unless` is a two-way `any`, not an open list.
        "This land enters tapped unless you control a Mountain, a Forest, or a Plains.",
    ],
    "P032_fastland": [
        # Only "two or fewer" is a real fastland; a different threshold has no manifest witness.
        "This land enters tapped unless you control three or fewer other lands.",
    ],
    "P033_enters_with_counters": [
        # X-based count: no DSL slot for a variable amount (C4) -- stays unparseable, never guessed.
        "~ enters with X +1/+1 counters on it.",
        # Different counter kind: the manifest's entryReplacements counterKinds is p1p1 only.
        "~ enters with two charge counters on it.",
    ],
    "P034_commander_mana": [
        # Shares "{T}: Add" but names a fixed color, not the commander-identity shape.
        "{T}: Add one mana of any color.",
    ],
    "P035_treasure_token": [
        # Other predefined tokens (Food, Clue, Blood, ...) are not in 0.12 (D2): named by token type.
        "Create a Food token.",
        # An X-per-creature-type count, not a fixed one (Orcrist, Goblin-cleaver's trigger).
        "Create a Treasure token for each creature you control of that type.",
    ],
    "P036_equip": [
        # Blackblade Reforged-style: "Equip" is followed by a creature-type restriction, not
        # straight into a mana-cost group, so the cost pattern never gets to start matching.
        "Equip legendary creature {3}.",
        # Commander's Plate's second equip cost: a different reduced-group keyword, same issue.
        "Equip commander {3}.",
    ],
    "P037_equipped_pt": [
        # Variable/per-creature-type bonus: no DSL slot for a variable amount (C4), and the regex
        # requires the period to follow the fixed +M/+M directly.
        "Equipped creature gets +1/+0 for each artifact you control.",
    ],
    "P038_equipped_keyword": [
        # Shares the "Equipped creature " subject but a different predicate (a restriction, not a
        # keyword grant) -- "has" never appears, so the regex's literal "has" never matches.
        "Equipped creature can't be blocked except by creatures with flying or reach.",
    ],
    "P039_equipped_pt_and_keyword": [
        # Depala, Pilot Exemplar-style per-type bonus wedged between the PT delta and "and has":
        # the regex requires " and has" immediately after the fixed +M/+M, so this never matches.
        "Equipped creature gets +1/+0 for each artifact you control and has trample.",
    ],
    "P040_sol_ring_two_colorless": [
        # A third {C} symbol: the pattern is deliberately literal to Sol Ring's own two-colorless
        # line (C4 -- not a manifest limit on addMana.amount, just this pattern's narrow scope).
        "{T}: Add {C}{C}{C}.",
    ],
    "P041_activated_draw": [
        # Loot rider after the draw: the pattern is anchored at "Draw N cards." and has no discard slot.
        "{1}, {T}: Draw a card, then discard a card.",
        # "Target player draws" is not "you draw".
        "{2}, {T}: Target player draws a card.",
        # A trigger is not an activated ability.
        "When this artifact enters: Draw a card.",
    ],
    "P044_mana_either": [
        # A spend restriction after the choice: the pattern is anchored at the second symbol.
        "{T}: Add {R} or {W}. Spend this mana only to cast a Dwarf spell.",
        # Three-way choice: no handling here.
        "{T}: Add {R}, {W}, or {B}.",
        # A combination, not a choice.
        "{T}: Add {R} or {W} for each Dwarf you control.",
    ],
    "P045_mana_pair": [
        # Three symbols.
        "{1}, {T}: Add {R}{G}{W}.",
        # A rider after the mana.
        "{1}, {T}: Add {R}{G} and you gain 1 life.",
    ],
    "P042_activated_pump": [
        # "Other creatures you control" excludes the source; the team target does not.
        "{1}{W}: Other creatures you control get +1/+1 until end of turn.",
        # A targeted pump is not a self or team pump.
        "{G}: Target creature gets +1/+1 until end of turn.",
        # A scaling rider after the duration.
        "{R}: This creature gets +1/+0 until end of turn for each Dwarf you control.",
        # Negative delta.
        "{B}: This creature gets -1/-1 until end of turn.",
    ],
    "P043_activated_keyword": [
        # Targeted grant.
        "{R}: Target creature gains haste until end of turn.",
        # "Other creatures you control" excludes the source.
        "{2}: Other creatures you control gain vigilance until end of turn.",
        # No duration: not an until-end-of-turn grant.
        "{R}: This creature gains haste.",
    ],
    "P046_spell_grant_artifact_or_creature": [
        # Narrower, wider and different targets: only "artifact or creature you control" is declared.
        "Target creature gains hexproof until end of turn.",
        "Target creature you control gains hexproof until end of turn.",
        "Target artifact or creature gains hexproof until end of turn.",
        "Target artifact or creature you control gains hexproof.",
    ],
    "P047_spell_damage_each_opposing_creature": [
        "~ deals 1 damage to each creature.",
        "~ deals 1 damage to each creature and each planeswalker your opponents control.",
        "{T}: ~ deals 1 damage to each creature your opponents control.",
    ],
    "P048_first_main_phase_mana": [
        "At the beginning of each main phase, add {R}{R}.",
        "At the beginning of your precombat main phase, add {R}{R}.",
        "At the beginning of your first main phase, add {R}{R} for each Dwarf you control.",
    ],
    "P049_search_spell": [
        # "you may": the manifest's `search` has no optional slot.
        "You may search your library for a basic land card, put it onto the battlefield tapped, then shuffle.",
        # Another player's library, and a filter the search position has no field for (mana value).
        "Search target opponent's library for a card, put it into your hand, then shuffle.",
        "Search your library for a creature card with mana value 3 or less, put it onto the battlefield, then shuffle.",
        # A second zone: the grammar is the library only.
        "Search your library and/or graveyard for a card named Gideon, put it into your hand, then shuffle.",
    ],
    "P050_search_activated": [
        # A cost the cost list does not read (discard), and a filter word it does not read ("named").
        "{2}, Discard a card: Search your library for a basic land card, put it into your hand, then shuffle.",
        "{T}: Search your library for a card named Sol Ring, put it into your hand, then shuffle.",
    ],
    "P051_search_enters": [
        "When this creature enters, you may search your library for a basic land card, put it into your hand, then shuffle.",
        # A trigger on another permanent entering is not the source's own.
        "Whenever a creature enters under your control, search your library for a Forest card, put it into your hand, then shuffle.",
    ],
    "P052_watcher_enters": [
        # The card itself entering is a self trigger, not a watcher; "enters under your control" is not the wording.
        "Whenever ~ enters, you gain 1 life.",
        "Whenever a creature enters under your control, you gain 1 life.",
        # A trigger on another permanent dying is not this pattern's event.
        "Whenever another creature you control dies, you gain 1 life.",
    ],
    "P053_cost_modifier": [
        # A cost that is paid, not changed: no "more/less to cast".
        "As an additional cost to cast this spell, sacrifice a creature.",
        "You may pay {2} rather than pay this spell's mana cost.",
        # A spell the card makes uncounterable or gives a keyword; no cost word at all.
        "Creature spells you cast can't be countered.",
        "Each instant and sorcery spell you cast has convoke.",
        # "less than three mana" with no fixed cost it becomes.
        "Counter target spell with mana value 3 or less.",
    ],
    "P054_amount_spell": [
        # A trigger or an activated ability carries its own cost or event; the spell pattern never claims them.
        "When ~ dies, you gain life equal to the number of creatures you control.",
        "{T}: You gain life equal to the number of creatures you control.",
        # No computed amount at all.
        "You gain 3 life.",
    ],
    "P055_amount_triggered": [
        # The trigger is about another creature, or about a player's step: not a self trigger.
        "Whenever another creature dies, ~ deals damage equal to the number of creatures you control to each opponent.",
        "At the beginning of your upkeep, draw cards equal to the number of creatures you control.",
        # A trigger with a fixed amount.
        "Whenever ~ attacks, draw two cards.",
    ],
    "P056_amount_activated": [
        # No cost before the colon, so not an activated ability.
        "Whenever ~ attacks, draw cards equal to the number of creatures you control.",
        # A cost this pattern does not read.
        "{T}, Discard a card: Draw cards equal to the number of creatures you control.",
        "{2}: Draw a card.",
    ],
    "P057_keyword_bushido": [
        # No number, a number with something else on the line, or another keyword.
        "Bushido", "Bushido 1, flying", "Ward {2}",
    ],
    "P058_self_event_trigger": [
        # The trigger is about another creature, a step, or a player; not a self trigger.
        "Whenever another creature blocks, draw a card.",
        "At the beginning of your upkeep, draw a card.",
        # An event this pattern does not list.
        "Whenever ~ deals combat damage to a player, draw a card.",
    ],
    "P059_watcher_combat_event": [
        # The card itself (P058), a spell, or an event this pattern does not read.
        "Whenever ~ blocks, draw a card.",
        "Whenever a creature you control attacks, you gain 1 life.",
        "Draw a card.",
    ],
    "P060_dice_trigger": [
        # Each die, not each roll instruction; a result; another roller; a die that is not rolled by a player.
        "Whenever you roll a die, put a +1/+1 counter on ~.",
        "Whenever you roll a 1, create a 1/1 white Clown Robot artifact creature token.",
        "Whenever an opponent rolls one or more dice, you gain 1 life.",
        "Whenever you roll to visit your Attractions, you gain 1 life.",
    ],
    "P061_dice_activated": [
        # A spell's roll, a die named by its sides, a variable count, a roll with more after it, a cost that is a roll.
        "Roll a d20.",
        "{2}{G}: Roll a six-sided die.",
        "{T}: Roll X d6.",
        "{T}: Roll a d4 and create a number of Treasure tokens equal to the result.",
        "{6}, Roll a d8: Monstrosity X, where X is the result.",
    ],
    "P062_turn_prevention": [
        # Damage to you or to a target, combat damage only, a turn word the pattern does not read, a spell's shield.
        "During your turn, prevent all damage that would be dealt to you.",
        "During your turn, prevent all damage that would be dealt to target creature.",
        "During an opponent's turn, prevent all damage that would be dealt to ~.",
        "Prevent all combat damage that would be dealt this turn.",
    ],
    "P063_affinity": [
        # Not "affinity for <plural noun phrase>.": a controller already in the phrase, a keyword list, a number, a
        # sentence that goes on, and the keyword's other forms (affinity for <named card> is not a thing here).
        "Affinity for artifacts you control.",
        "Affinity for artifacts, flying.",
        "Affinity for 3 colors.",
        "Affinity for artifacts. Draw a card.",
    ],
    "P064_attach_self_trigger": [
        # Not an Equipment's own enters or its equipped creature's death, or a reflexive "when you do", or "you may"
        # left in (optional.py strips it before a second read), or a chosen attachment rather than the card itself.
        "When this Aura enters, attach it to target creature you control.",
        "Whenever an Equipment you control enters, attach it to target creature you control.",
        "When you do, attach it to target creature you control.",
        "When this Equipment enters, you may attach it to target creature you control.",
        "When ~ enters, attach target Equipment you control to ~.",
    ],
    "P065_spell_target_creature": [
        # Not a fixed positive pump or a keyword "until end of turn" on plain "target creature".
        "Target creature gets +X/+X until end of turn.",
        "Target creature gets -2/-2 until end of turn.",
        "Target creature gets +2/+2.",
        "Target creature gets +2/+2 and gains trample until end of turn.",
        "Target creature you control gains hexproof until end of turn.",
        "Target artifact or creature gains hexproof until end of turn.",
    ],
    # Card batch 1 (engine 0.3.36, DSL 0.25; grants.py).
    "P066_static_grants": [
        # No batch-1 word (P037-P039 keep these), or a subject the module does not name.
        "Equipped creature gets +2/+2.",
        "Equipped creature has flying.",
        "Enchanted creature has shroud.",
        "Creatures your opponents control have shroud.",
    ],
    "P067_keyword_line": [
        "Hexproof from black.",
        "Protection from black: Draw a card.",
    ],
    "P068_equip_quality": [
        "Equip {2}.",
        "Equip legendary creature {X}.",
        "Equip only as a sorcery.",
    ],
    "P069_attacks_it_gains": [
        "Whenever a Dragon you control attacks, it gets +1/+1 until end of turn.",
        "Whenever a Dragon attacks, it gains double strike until end of turn.",
        "Whenever a Dragon you control attacks, it gains double strike.",
    ],
    "P070_trigger_group_pump": [
        "Whenever ~ attacks, creatures you control get +X/+0 until end of turn.",
        "Whenever ~ attacks, Samurai creatures you control get +1/+1.",
        "Whenever ~ attacks, target creature you control gets +1/+1 until end of turn.",
    ],
    "P071_attach_then_grant": [
        "When this Equipment enters, attach it to target creature you control. That creature gets +1/+1 until end of turn.",
        "When this Equipment enters, attach it to target creature you control.",
    ],
    "P072_partner_destroy": [
        "Whenever a creature with deathtouch blocks this creature, destroy that creature.",
        "Whenever a creature blocks or becomes blocked by this creature, destroy that creature.",
        "Whenever a creature with deathtouch blocks or becomes blocked by this creature, exile that creature.",
    ],
    "P073_activated_tap": [
        "{T}: Untap target creature.",
        "Tap target creature.",
        "{1}, {T}: Tap up to two target creatures.",
    ],
    "P074_batch2_trigger": [
        # no comma ends the trigger phrase
        "Whenever this creature attacks draw a card.",
        # a condition, not a trigger word
        "If you control an artifact, draw a card.",
        "As long as you control an artifact, this creature gets +1/+1.",
    ],
    "P075_enters_tapped_unless_count": [
        "This land enters tapped unless you control a Mountain or a Forest.",
        "This land enters tapped unless you control two or fewer other lands.",
        "This land enters tapped.",
        "This land enters tapped unless you control a Mount or Vehicle.",
    ],
    "P076_mana_any_color": [
        "{T}: Add one mana of any color in your commander's color identity.",
        "{T}: Add one mana of any color that a land an opponent controls could produce.",
        "{T}: Add three mana of any one color.",
        "Add one mana of any color.",
    ],
    "P077_mana_symbols": [
        "{T}: Add {R}.",
        "{T}: Add {R} or {G}.",
        "{T}: Add {R}{R} for each Mountain you control.",
        "Add {R}{R}.",
    ],
    "P078_enters_unless_opponents": [
        "This land enters tapped unless you control two or more other lands.",
        "This land enters tapped.",
        "This land enters tapped unless an opponent controls two or more lands.",
    ],
    "P079_reveal_or_tapped": [
        "As this land enters, you may pay 2 life. If you don't, it enters tapped.",
        "As this land enters, you may reveal a Forest card from your hand.",
        "You may reveal a Forest card from your hand.",
    ],
    "P080_others_enter_tapped": [
        "This land enters tapped.",
        "Creatures your opponents control enter the battlefield with a -1/-1 counter on them.",
        "Creatures your opponents control can't attack.",
    ],
    "P081_enter_as_copy": [
        "Create a token that's a copy of target creature.",
        "Target creature becomes a copy of another target creature.",
        "This creature enters with a +1/+1 counter on it.",
    ],
    "P082_choose_as_enters": [
        "As this artifact enters, choose a card name.",
        "As this creature enters, choose an opponent.",
        "Choose a color.",
    ],
    "P083_chosen_cost_modifier": [
        "Creatures you control of the chosen type get +1/+1.",
        "Creature spells you cast cost {1} less to cast.",
        "Spells of the chosen color can't be countered.",
    ],
    "P084_mana_could_produce": [
        "{T}: Add one mana of any color.",
        "{T}: Add one mana of any type that a land you control could produce.",
        "{T}: Add one mana of any color in your commander's color identity.",
    ],
    "P085_mana_combinations": [
        "{T}: Add {R} or {G}.",
        "{T}: Add {R}{G}.",
        "{T}: Add one mana of any color.",
    ],
    "P086_each_random_transform": [
        "When this creature enters, it deals 2 damage to any target.",
        "Destroy target creature an opponent controls at random.",
        "Whenever this creature attacks, transform it.",
        "{T}: This creature deals 1 damage to target opponent.",
    ],
    "P087_damage_replacements": [
        "If a source you control would deal damage to a creature, it deals double that damage instead.",
        "If you control a creature, you can't lose the game.",
        "Damage that would reduce your life total to less than 1 is prevented.",
    ],
    "P088_damage_amount_trigger": [
        "Whenever a source you control deals damage to an opponent, draw a card.",
        "Whenever a creature deals 3 or more damage to a player, draw a card.",
    ],
    "P089_attack_cost": [
        "Creatures can't attack you.",
        "Creatures can't block unless their controller pays {2} for each blocking creature.",
    ],
    "P090_cant_cast": [
        "Each player can't cast spells during combat.",
        "Your opponents can't cast spells during your turn.",
    ],
    "P091_no_maximum_hand_size": [
        "Your maximum hand size is increased by two.",
        "Each player has no maximum hand size.",
    ],
    "P092_combat_target_damage": [
        "{T}: This land deals 1 damage to target creature.",
        "{T}: This land deals 1 damage to target tapped creature.",
    ],
    "P093_choose_source_prevent_next": [
        "{T}: The next time a source of your choice would deal damage to you this turn, prevent that damage.",
        "{T}: Prevent all damage that would be dealt to this creature this turn.",
    ],
    "P094_combat_trigger_effects": [
        "Whenever equipped creature attacks, target creature can't block this turn.",
        "Whenever this creature attacks, untap target land.",
        "Whenever a player casts a spell, you may return target creature card from your graveyard to your hand.",
    ],
    "P095_attach_then_reflexive": [
        "When this creature enters, attach target Equipment you control to it.",
        "When this creature enters, attach up to one target Aura to target creature an opponent controls.",
    ],
    "P096_granted_myriad_and_mana": [
        "Equipped creature has trample.",
        "{T}: Add one mana of any color.",
        "Creatures you control have flying.",
    ],
    "P097_attacks_or_targeted_by_spell": [
        "Whenever this creature attacks, draw a card.",
        "Whenever this creature becomes the target of an ability, sacrifice it.",
    ],
    "P098_static_for_each": [
        "Equipped creature gets +1/+1.",
        "Equipped creature gets +1/+1 until end of turn.",
    ],
    "P099_exile_then_gain_life": [
        "Exile target creature. You gain 3 life.",
        "Destroy target creature. Its controller gains life equal to its power.",
    ],
    "P102_spell_effect_clauses": [
        "Draw a card. Destroy target creature.",
    ],
    "P103_activated_effect_clauses": [
        "{2}{G}, Sacrifice a land: Return this card from your graveyard to your hand.",
    ],
    "P104_trigger_effect_clauses": [
        "Whenever this creature attacks, draw a card.",
    ],
    "P105_enters_tapped": [
        "This land enters tapped unless you control two or more other lands.",
        "This creature enters tapped and attacking.",
    ],
    "P106_lords": [
        "Creatures your opponents control get -1/-1.",
        "Other Goblins you control get +1/+1 until end of turn.",
    ],
}


def test_every_pattern_has_a_negative_case():
    """C8 (owed test): the set of patterns covered by NEGATIVE_CASES must
    exactly equal patterns.PATTERNS -- no hand-written allowlist to fall out
    of sync. A pattern added to PATTERNS without an entry here fails this;
    so does removing a pattern's entry without removing the pattern."""
    all_ids = {p["id"] for p in patterns.PATTERNS}
    assert set(NEGATIVE_CASES.keys()) == all_ids, (
        "pattern set and NEGATIVE_CASES diverged -- give the new pattern a "
        "negative case, or remove the stale entry"
    )


_CASES = [(pid, text) for pid, texts in NEGATIVE_CASES.items() for text in texts]
_PATTERN_SINCE = {p["id"]: p.get("since", "0.1") for p in patterns.PATTERNS}


def _audit_dsl(pattern_id: str) -> str:
    """The DSL to audit a pattern at: the compiler's stamp, or the
    pattern's own `since` when that is later (a pattern gated past ORACLE_STAMP
    is unreachable there, so testing at ORACLE_STAMP would pass vacuously --
    _since_ok would already have excluded it before the regex ever ran)."""
    since = _PATTERN_SINCE.get(pattern_id, "0.1")
    return since if dsl_at_least(since, ORACLE_STAMP) else ORACLE_STAMP


@pytest.mark.parametrize("pattern_id,text", _CASES, ids=[f"{pid}:{t[:40]!r}" for pid, t in _CASES])
def test_negative_case_is_not_claimed_by_its_pattern(pattern_id, text):
    """Each near-miss sentence must not be matched by the pattern it is a
    near miss for: match_pattern() must return no pattern at all, or a
    different pattern's id. Run at the compiler's stamp (or the pattern's own
    `since`, whichever is later -- see _audit_dsl)."""
    pat, _m = match_pattern(text, dsl=_audit_dsl(pattern_id))
    got = pat["id"] if pat is not None else None
    assert got != pattern_id, (
        f"{pattern_id} over-matches its own negative case {text!r} "
        f"(matched {got!r}) -- narrow the pattern's regex"
    )
