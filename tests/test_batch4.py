"""Card batch 4 (ruling COMPILER-2026-12-18-batch4; engine 0.3.42, DSL v0.28; `mtg_compiler/batch4.py`): damage and
combat. Damage replacements (`addDamage`, `lifeFloor`), a damage-amount trigger, attack costs (Phyrexian mana), cast
limits, no maximum hand size, damage to an attacking or blocking creature, a chosen source's damage redirected to the
card and the next N damage prevented, combat triggers (`mustBlock`, untap and an extra combat, cast from graveyard),
attach then a reflexive trigger, granted myriad and granted mana, "any one color" mana, and the attacks-or-targeted
trigger. Probe sentences use general wording (any number, noun, colour, cost), not one card's sentence (C8); each shape
is read only where the manifest says so (C3), each refusal is by name (C4), and an older stamp keeps its verdict (I13).

The engine's own `b4-card-*.json` shape files (named in COMPILER_README's "Engine 0.3.42" section) are not in the
relay, so the expected shapes below are written here from the README's text and checked with the engine's checker."""

import copy
import json
import re
import sys
from pathlib import Path

import pytest

from conftest import require_checker_or_skip
from mtg_compiler import batch4
from mtg_compiler.oracle_v06 import ManifestOracle
from mtg_compiler.patterns import PATTERNS, match_pattern, parse_text
from mtg_compiler.version import ENGINE_VERSION, manifest_dsl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from deck_report import compile_card, judge_card  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
DSL = manifest_dsl()
SCHEMA = json.loads((ROOT / "schema" / f"card-dsl.v{DSL}.json").read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MANIFEST)
OLD = "0.27"
YOU = {"controller": "you", "of": "player"}
TARGET_CREATURE = {"of": "permanent", "mode": "target", "types": ["Creature"]}
HOST = {"of": "permanent", "relation": "host"}
TRIGGER_OBJECT = {"of": "permanent", "ref": "triggerObject"}


def _scry(text, type_line="Enchantment", name="Batch Probe", cost="{2}{W}", **extra):
    return {"oracle_id": "probe-" + name.lower().replace(" ", "-"), "name": name, "mana_cost": cost,
            "type_line": type_line, "oracle_text": text, "color_identity": ["W"], "layout": "normal",
            "set": "tst", "set_type": "expansion", "games": ["paper"], **extra}


def _parse(text, dsl=DSL):
    abilities, spell, _modes, residue, missing = parse_text(text, dsl)
    return abilities, spell, residue, [m["construct"] for m in missing]


def _read(text, dsl=DSL):
    abilities, spell, residue, missing = _parse(text, dsl)
    assert not residue and not missing, (residue, missing)
    assert len(abilities) == 1 and spell is None, (abilities, spell)
    return abilities[0]


# ------------------------------------------------------------------------------------------------- replacements
def test_extra_damage_from_your_sources_is_add_damage():
    assert _read("If a source you control would deal damage to an opponent or a permanent an opponent controls, it"
                 " deals that much damage plus 3 instead.") == {
        "kind": "replacement", "replaces": {"event": "damage", "scope": "each", "source": {"of": "any",
                                                                                          "controller": "you"}},
        "instead": {"node": "addDamage", "amount": 3, "target": "eachOpponent"}, "duration": "indefinite"}


@pytest.mark.parametrize("noun,types", [("an artifact", ["Artifact"]), ("a creature", ["Creature"])])
def test_a_life_floor_while_you_control_a_permanent(noun, types):
    assert _read(f"If you control {noun}, damage that would reduce your life total to less than 2 reduces it to 2"
                 " instead.") == {
        "kind": "replacement", "replaces": {"event": "damage", "scope": "you"},
        "instead": {"node": "lifeFloor", "amount": 2, "target": "you"}, "duration": "asLongAs",
        "while": {"condition": "controls", "selector": {"of": "permanent", "types": types}}}


# ------------------------------------------------------------------------------------------------- triggers
@pytest.mark.parametrize("text,trigger", [
    ("Whenever a source you control deals 5 or more damage to a player, draw a card.",
     {"on": "dealsDamage", "source": {"of": "any", "controller": "you"}, "recipient": {"of": "player"},
      "amountAtLeast": 5}),
    ("Whenever a source deals 3 or more combat damage to an opponent, draw a card.",
     {"on": "dealsDamage", "source": {"of": "any"}, "recipient": {"of": "player", "controller": "opponent"},
      "amountAtLeast": 3, "combat": True}),
])
def test_a_damage_amount_trigger(text, trigger):
    assert _read(text)["trigger"] == trigger


def test_attacks_or_becomes_the_target_of_a_spell():
    assert _read("Whenever this creature attacks or becomes the target of a spell, draw a card.")["trigger"] == {
        "on": "attacks", "orOn": ["becomesTarget"], "source": {"self": True}, "by": {"of": "spell"}}


@pytest.mark.parametrize("may", [True, False])
def test_a_combat_trigger_makes_a_target_creature_block(may):
    text = ("Whenever equipped creature attacks, " + ("you may have target creature block" if may else
                                                      "target creature blocks") + " it this turn if able.")
    eff = {"node": "mustBlock", "target": {"mode": "target", "of": "permanent", "types": ["Creature"]},
           "attacker": TRIGGER_OBJECT, "duration": "untilEndOfTurn", **({"optional": True} if may else {})}
    assert _read(text) == {"kind": "triggered", "trigger": {"on": "attacks", "source": HOST}, "effects": [eff]}


def test_untap_and_an_extra_combat_join_into_one_ability():
    assert _read("Whenever equipped creature attacks, if it's the first combat phase of the turn, untap it. After this"
                 " phase, there is an additional combat phase.") == {
        "kind": "triggered", "trigger": {"on": "attacks", "source": HOST},
        "effects": [{"node": "untap", "target": TRIGGER_OBJECT}, {"node": "additionalCombatPhase"}],
        "interveningIf": {"condition": "firstCombatPhase"}}


@pytest.mark.parametrize("noun", ["artifact", "enchantment"])
def test_cast_a_target_card_from_your_graveyard(noun):
    eff = _read(f"Whenever a player casts a creature spell, you may cast target {noun} card from your graveyard this"
                " turn.")["effects"]
    assert eff == [{"node": "castFromGraveyard", "target": {"of": "card", "mode": "target", "controller": "you",
                                                            "zone": "graveyard", "types": [noun.capitalize()]},
                    "duration": "untilEndOfTurn"}]


@pytest.mark.parametrize("count,quantity", [("any number of", {"kind": "upTo"}), ("up to two", {"kind": "upTo", "n": 2})])
def test_attach_then_a_reflexive_trigger(count, quantity):
    ab = _read(f"When this creature enters, attach {count} target Equipment you control to target creature you"
               " control. When one or more Equipment become attached to that creature this way, that creature deals"
               " damage equal to its power to up to one target creature.")
    attach, reflexive = ab["effects"]
    assert attach["attachment"] == {"of": "permanent", "mode": "target", "controller": "you",
                                    "subtypes": ["Equipment"], "quantity": quantity}
    assert reflexive["node"] == "reflexive" and reflexive["when"] == {"attachedThisWay": {"atLeast": 1}}
    assert reflexive["ability"]["effects"][0]["amount"] == {"kind": "statOf", "stat": "power", "of": "triggerObject"}


# ------------------------------------------------------------------------------------------------- statics and spells
@pytest.mark.parametrize("cost", ["{1}", "{2}", "{W/P}"])
def test_an_attack_cost(cost):
    assert _read(f"Creatures can't attack you unless their controller pays {cost} for each creature they control"
                 " that's attacking you.") == {
        "kind": "static", "static": "attackCost", "cost": cost, "defender": "you",
        "affected": {"of": "permanent", "mode": "each", "types": ["Creature"]}, "duration": "whileSourceRemains"}


@pytest.mark.parametrize("n,word", [(1, "one spell"), (2, "two spells")])
def test_a_cast_limit(n, word):
    assert _read(f"Each player can't cast more than {word} each turn.") == {
        "kind": "static", "static": "cantCast", "players": "eachPlayer", "moreThan": n,
        "duration": "whileSourceRemains"}


def test_opponents_cant_cast_spells_this_turn_is_a_spell():
    abilities, spell, residue, missing = _parse("Your opponents can't cast spells this turn.")
    assert not abilities and not residue and not missing
    assert spell == {"targets": "none", "effects": [{"node": "cantCast", "players": "opponents",
                                                     "duration": "untilEndOfTurn"}]}


def test_no_maximum_hand_size():
    assert _read("You have no maximum hand size.") == {
        "kind": "static", "static": "noMaximumHandSize", "affected": {"of": "player", "controller": "you"},
        "duration": "whileSourceRemains"}


# ------------------------------------------------------------------------------------------------- activated
@pytest.mark.parametrize("words,target", [
    ("attacking", {**TARGET_CREATURE, "state": ["attacking"]}),
    ("attacking or blocking", {**TARGET_CREATURE, "anyOf": [{"state": ["attacking"]}, {"state": ["blocking"]}]}),
])
def test_damage_to_an_attacking_or_blocking_creature(words, target):
    assert _read(f"{{1}}, {{T}}: This creature deals 2 damage to target {words} creature.")["effects"] == [
        {"node": "damage", "amount": 2, "target": target}]


def test_a_chosen_sources_damage_is_dealt_to_this_card_instead():
    assert _read("{T}: The next time a source of your choice would deal damage this turn, that damage is dealt to this"
                 " creature instead.")["effects"] == [{"node": "chooseSource", "target": {"self": True}}]


def test_prevent_the_next_n_damage_to_this_card():
    assert _read("{2}: Prevent the next 3 damage that would be dealt to this creature this turn.")["effects"] == [
        {"node": "preventDamage", "amount": 3, "target": {"self": True}}]


def test_mana_of_any_one_color():
    assert _read("{T}: Add two mana of any one color.")["effects"] == [
        {"node": "addMana", "color": "W", "orColors": ["U", "B", "R", "G"], "amount": 2, "target": YOU}]


def test_activate_only_during_the_end_of_combat_step_binds_to_its_line():
    ab = _read("{T}: This land deals 1 damage to target attacking creature. Activate only during the end of combat"
               " step.")
    assert ab["activateIf"] == {"condition": "step", "step": "endOfCombat"}


# ------------------------------------------------------------------------------------------------- grants
@pytest.mark.parametrize("subject,affected", [
    ("Equipped creature has", HOST),
    ("Creatures you control have", {"controller": "you", "mode": "each", "of": "permanent", "types": ["Creature"]}),
])
def test_granted_myriad(subject, affected):
    assert _read(f"{subject} myriad.") == {"kind": "static", "static": "grantAbility", "affected": affected,
                                           "duration": "indefinite", "ability": {"kind": "keyword",
                                                                                 "keyword": "myriad"}}


def test_a_granted_mana_ability():
    ab = _read('Treasures you control have "{T}, Sacrifice this artifact: Add two mana of any one color."')
    assert ab["affected"] == {"of": "permanent", "mode": "each", "controller": "you", "subtypes": ["Treasure"]}
    assert ab["ability"]["effects"][0]["node"] == "addMana"


# ------------------------------------------------------------------------------------------------- refusals and stamps
def test_a_coloured_damage_source_is_read_from_the_replacement_source():
    """Engine 0.3.45: a damage replacement's `replaces.source` reads `colors` (manifest `replacementSource`)."""
    ab = _read("If a green source you control would deal damage to an opponent or a permanent an opponent controls, it"
               " deals that much damage plus 1 instead.")
    assert ab["replaces"]["source"] == {"of": "any", "controller": "you", "colors": ["G"]}


def test_a_coloured_damage_source_is_refused_when_the_replacement_source_has_no_colour(monkeypatch):
    m = copy.deepcopy(MANIFEST)
    m["v06"]["replacementSource"]["fields"].remove("colors")
    monkeypatch.setattr(batch4.events, "_manifest", lambda: m)
    from mtg_compiler import patterns
    got = batch4.read("If a red source you control would deal damage to an opponent or a permanent an opponent controls,"
                      " it deals that much damage plus 2 instead.", DSL, patterns.parse_activation_costs)
    assert got[1]["missing"]["construct"] == "damage_source_quality", got



@pytest.mark.parametrize("text,name", [
    ('Equipped creature has "Whenever this creature deals combat damage to a player, create that many Food tokens."',
     "amount_that_many"),
])
def test_an_unbuilt_shape_is_refused_by_name(text, name):
    assert _parse(text)[3] == [name]


@pytest.mark.parametrize("text", [
    "You have no maximum hand size.",
    "Each player can't cast more than one spell each turn.",
    "Whenever a source you control deals 5 or more damage to a player, draw a card.",
    "Equipped creature has myriad.",
    "{T}: Add two mana of any one color.",
])
def test_an_older_stamp_keeps_its_verdict(text):
    assert batch4.read(text, OLD, None) is None
    pat, _m = match_pattern(text, OLD)
    assert pat is None or pat["id"] not in batch4.IDS


def test_the_joins_and_followers_are_unread_at_an_older_stamp():
    pair = [("When this creature enters, attach up to two target Equipment you control to target creature you"
             " control.", False),
            ("When one or more Equipment become attached to that creature this way, that creature deals damage equal"
             " to its power to up to one target creature.", False)]
    assert batch4.join(pair, OLD) == pair
    assert batch4.follow("Activate only during the end of combat step.", {"kind": "activated"}, OLD) is None


def _since(*path):
    def ablate(m):
        node = m
        for key in path:
            node = node[key]
        node["since"] = "0.46"
    return ablate


@pytest.mark.parametrize("ablate,text,name", [
    (_since("v06", "amountSource"), "Whenever a source you control deals 5 or more damage to a player, draw a card.",
     "damage_amount_trigger"),
    (lambda m: m["v06"]["manaPatternPhyrexian"]["where"].remove("attackCost.cost"),
     "Creatures can't attack you unless their controller pays {W/P} for each creature they control that's attacking"
     " you.", "attack_cost"),
    (_since("v06", "effects", "cantCast"), "Your opponents can't cast spells this turn.", "cant_cast"),
    (_since("v06", "combatTarget"), "{T}: This land deals 1 damage to target attacking creature.", "combat_target"),
    (_since("v06", "effects", "chooseSource"),
     "{T}: The next time a source of your choice would deal damage this turn, that damage is dealt to this creature"
     " instead.", "choose_source"),
    (_since("v06", "effects", "mustBlock"),
     "Whenever equipped creature attacks, target creature blocks it this turn if able.", "must_block"),
    (_since("v06", "effects", "castFromGraveyard"),
     "Whenever a player casts a creature spell, you may cast target artifact card from your graveyard this turn.",
     "cast_from_graveyard"),
    (_since("v06", "attachThenReflexive"),
     "When this creature enters, attach up to two target Equipment you control to target creature you control. When"
     " one or more Equipment become attached to that creature this way, that creature deals damage equal to its power"
     " to up to one target creature.", "attach_reflexive"),
    (_since("v06", "grantedKeywordAbility"), "Equipped creature has myriad.", "granted_keyword_ability"),
    (_since("v06", "grantedManaAbility"),
     'Treasures you control have "{T}, Sacrifice this artifact: Add two mana of any one color."',
     "granted_mana_ability"),
    (_since("v06", "playerAffected"), "You have no maximum hand size.", "hand_size"),
])
def test_ablation_each_gate_is_named(ablate, text, name, monkeypatch):
    m = copy.deepcopy(MANIFEST)
    ablate(m)
    monkeypatch.setattr(batch4.events, "_manifest", lambda: m)
    from mtg_compiler import patterns
    got = batch4.read(text, DSL, patterns.parse_activation_costs)
    assert got is not None, text
    assert got[1].get("missing", {}).get("construct") == name, got


def test_every_new_pattern_is_in_the_audit_with_samples():
    ids = {p["id"] for p in PATTERNS}
    assert set(batch4.IDS) <= ids
    for p in PATTERNS:
        if p["id"] in batch4.IDS:
            assert p["samples"] and p["since"] == batch4.SINCE
            assert re.compile(p["regex"])


# ------------------------------------------------------------------------------------------------- the engine checker
@pytest.mark.parametrize("text,type_line,cost", [
    ("If you control a creature, damage that would reduce your life total to less than 1 reduces it to 1 instead.",
     "Enchantment", "{3}{W}"),
    ("Creatures can't attack you unless their controller pays {2} for each creature they control that's attacking you.",
     "Enchantment", "{2}{W}"),
    ("Each player can't cast more than one spell each turn.", "Enchantment", "{2}{W}"),
    ("You have no maximum hand size.\n{T}: Add {C}.", "Land", ""),
    ("{T}: Add {C}.\n{T}: This land deals 1 damage to target attacking creature. Activate only during the end of"
     " combat step.", "Land", ""),
    ("Equipped creature has myriad.\nEquip {2}", "Artifact — Equipment", "{3}"),
])
def test_the_engine_checker_accepts_the_new_shapes(text, type_line, cost):
    require_checker_or_skip()
    rec = judge_card("Batch Probe", _scry(text, type_line, cost=cost), ORACLE, SCHEMA, DSL, True, MANIFEST)
    assert rec["fullySupported"], rec
