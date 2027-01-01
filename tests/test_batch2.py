"""Card batch 2 (ruling COMPILER-2026-12-11-72e517c-batch2; engine 0.3.37, DSL v0.26; `mtg_compiler/batch2.py`):
triggers (castSpell, becomesTapped, becomesTarget, alone, entered, combat damage to a player), triggered counters
(p1p1, hone), trigger targets (group, host, trigger object, trigger player, chosen target of any controller),
intervening-if `is` and `controls` with `atLeast`, triggered damage with `eventAmount` and `source`, and P075's
"enters tapped unless you control N or more". Probe sentences use general wording, not one card's sentence (C8);
each shape is read only where the manifest says so (C3), each refusal is by name (C4), and an older stamp keeps its
verdict (I13)."""

import copy
import json
import re
import sys
from pathlib import Path

import pytest

from conftest import require_checker_or_skip
from mtg_compiler import batch2, joined_parts
from mtg_compiler.oracle_v06 import ManifestOracle, schema_first_verdicts
from mtg_compiler.patterns import match_pattern, parse_text
from mtg_compiler.search import Refused
from mtg_compiler.version import ENGINE_VERSION, manifest_dsl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from deck_report import compile_card, judge_card  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
DSL = manifest_dsl()
SCHEMA = json.loads((ROOT / "schema" / f"card-dsl.v{DSL}.json").read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MANIFEST)
CREATURE = "Creature — Human Warrior"
SELF = {"self": True}
OBJECT = {"of": "permanent", "ref": "triggerObject"}
YOUR_CREATURES = {"controller": "you", "of": "permanent", "types": ["Creature"]}
P1P1 = {"node": "addCounters", "kind": "p1p1", "count": 1}


def _scry(text, type_line=CREATURE, name="Batch Probe", cost="{2}{R}"):
    return {"oracle_id": "probe-" + name.lower().replace(" ", "-"), "name": name, "mana_cost": cost,
            "type_line": type_line, "oracle_text": text, "color_identity": ["R"], "layout": "normal",
            "set": "tst", "set_type": "expansion", "games": ["paper"], "power": "2", "toughness": "2"}


def _read(text, dsl=DSL):
    abilities, _spell, _modes, residue, missing = parse_text(text, dsl)
    assert not residue and not missing, (residue, missing)
    assert len(abilities) == 1, abilities
    return abilities[0]


def _missing(text, dsl=DSL):
    _a, _s, _m, _r, missing = parse_text(text, dsl)
    return [m["construct"] for m in missing]


def _pid(text, dsl=DSL):
    pat, _m = match_pattern(text, dsl)
    return pat["id"] if pat else None


def _supported(text, type_line="Creature — Human Warrior"):
    """The compiled card the pipeline writes (shorthand words expanded), judged by the oracle. A Result tuple is
    always truthy, so this reads ``supported``."""
    scry = {"oracle_id": "probe-batch", "name": "Batch Probe", "mana_cost": "{2}{R}", "type_line": type_line,
            "oracle_text": text, "color_identity": ["R"], "layout": "normal", "set": "tst", "set_type": "expansion",
            "games": ["paper"], "power": "2", "toughness": "2"}
    card, residue = compile_card(scry, DSL, MANIFEST)
    assert card is not None, residue
    return schema_first_verdicts(ORACLE, {"schemaVersion": DSL, "cards": [card]}, SCHEMA)[1][0].supported


# ------------------------------------------------------------------------------------------------- P074 trigger heads
@pytest.mark.parametrize("text,trigger", [
    ("Whenever you cast an instant or sorcery spell, draw a card.",
     {"on": "castSpell", "source": {"of": "spell", "controller": "you", "anyTypes": ["Instant", "Sorcery"]}}),
    ("Whenever you cast an Aura, Equipment, or Vehicle spell, draw a card.",
     {"on": "castSpell", "source": {"of": "spell", "controller": "you", "anySubtypes": ["Aura", "Equipment", "Vehicle"]}}),
    ("Whenever this creature becomes tapped, draw a card.", {"on": "becomesTapped", "source": SELF}),
    ("Whenever a creature you control becomes the target of a spell or ability an opponent controls, draw a card.",
     {"on": "becomesTarget", "source": YOUR_CREATURES, "by": {"controller": "opponent"}}),
    ("Whenever a creature you control attacks alone, draw a card.",
     {"on": "attacks", "source": YOUR_CREATURES, "alone": True}),
    ("When this creature enters untapped, draw a card.",
     {"on": "entersBattlefield", "source": SELF, "entered": "untapped"}),
    ("Whenever this creature enters or attacks, draw a card.",
     {"on": "entersBattlefield", "orOn": ["attacks"], "source": SELF}),
    ("Whenever equipped creature attacks, draw a card.", {"on": "attacks", "source": {"of": "permanent", "relation": "host"}}),
    ("Whenever a creature you control deals combat damage to a player, draw a card.",
     {"on": "dealsDamage", "combat": True, "recipient": {"of": "player"}, "source": YOUR_CREATURES}),
    ("Whenever a creature you control deals combat damage to a player or battle, draw a card.",
     {"on": "dealsDamage", "combat": True, "recipient": {"of": "player"}, "source": YOUR_CREATURES}),
    ("Whenever an artifact you control is put into a graveyard from the battlefield, draw a card.",
     {"on": "dies", "source": {"controller": "you", "of": "permanent", "types": ["Artifact"]}}),
    ("Whenever a creature that's enchanted or equipped attacks, draw a card.",
     {"on": "attacks", "source": {"of": "permanent", "types": ["Creature"],
                                  "attachedBy": {"anySubtypes": ["Aura", "Equipment"]}}}),
    ("At the beginning of your upkeep, if you control three or more artifacts, draw a card.",
     {"on": "upkeep", "source": {"controller": "you", "of": "any"}}),
])
def test_a_trigger_head_is_the_manifest_trigger(text, trigger):
    ability = _read(text)
    assert _pid(text) == batch2.TRIGGER_ID
    assert ability["trigger"] == trigger
    assert ability["effects"] == [{"node": "draw", "count": 1, "target": "you"}]
    assert _supported(text)


# ------------------------------------------------------------------------------------------------- conditions
@pytest.mark.parametrize("cond_text,cond", [
    ("it's enchanted or equipped", {"condition": "is", "selector": {"of": "permanent",
                                                                     "attachedBy": {"anySubtypes": ["Aura", "Equipment"]}}}),
    ("it's equipped", {"condition": "is", "selector": {"of": "permanent", "attachedBy": {"subtypes": ["Equipment"]}}}),
    ("you control three or more artifacts",
     {"condition": "controls", "selector": {"of": "permanent", "types": ["Artifact"]}, "atLeast": 3}),
    ("you control an Equipment", {"condition": "controls", "selector": {"of": "permanent", "subtypes": ["Equipment"]}}),
])
def test_an_intervening_if_is_the_manifest_condition(cond_text, cond):
    text = f"Whenever this creature becomes tapped, if {cond_text}, draw a card."
    ability = _read(text)
    assert ability["interveningIf"] == cond
    assert _supported(text)


# ------------------------------------------------------------------------------------------------- effects
@pytest.mark.parametrize("effect_text,effect", [
    ("put a +1/+1 counter on it", {**P1P1, "target": OBJECT}),
    ("put two +1/+1 counters on each creature you control",
     {**P1P1, "count": 2, "target": {**YOUR_CREATURES, "mode": "each"}}),
    ("put a hone counter on each Equipment you control",
     {**P1P1, "kind": "hone", "target": {"controller": "you", "mode": "each", "of": "permanent", "subtypes": ["Equipment"]}}),
    ("put a +1/+1 counter on equipped creature", {**P1P1, "target": {"of": "permanent", "relation": "host"}}),
    ("put a +1/+1 counter on target creature an opponent controls",
     {**P1P1, "target": {"controller": "opponent", "mode": "target", "of": "permanent", "types": ["Creature"]}}),
    ("it deals 1 damage to any target that isn't a Dragon",
     {"node": "damage", "amount": 1, "source": OBJECT, "target": {"mode": "target", "of": "any", "notSubtypes": ["Dragon"]}}),
    ("this creature deals 2 damage to that creature's controller",
     {"node": "damage", "amount": 2, "target": {"of": "player", "ref": "triggerPlayer"}}),
    ("it gets +2/+0 until end of turn",
     {"node": "pump", "power": 2, "toughness": 0, "duration": "untilEndOfTurn", "target": OBJECT}),
    ("create a Treasure token", {"node": "createToken", "predefined": "Treasure", "count": 1,
                                 "target": {"controller": "you", "of": "player"}}),
])
def test_a_watched_trigger_effect_is_the_manifest_shape(effect_text, effect):
    head = ("Whenever a creature you control becomes the target of a spell or ability an opponent controls"
            if "controller" in effect_text else "Whenever a creature you control attacks")
    ability = _read(f"{head}, {effect_text}.")
    assert ability["effects"] == [effect]
    assert _supported(f"{head}, {effect_text}.")


def test_that_much_damage_is_the_event_amount_from_the_trigger_object_or_the_card():
    w_text = "Whenever a Wizard you control is dealt damage, it deals that much damage to any target that isn't a Wizard."
    watched = _read(w_text)
    assert watched["effects"] == [{"node": "damage", "amount": {"kind": "eventAmount"}, "source": OBJECT,
                                   "target": {"mode": "target", "of": "any", "notSubtypes": ["Wizard"]}}]
    o_text = "Whenever this creature is dealt damage, it deals that much damage to any target that isn't a Wizard."
    own = _read(o_text)
    assert own["effects"] == [{"node": "damage", "amount": {"kind": "eventAmount"},
                               "target": {"mode": "target", "of": "any", "notSubtypes": ["Wizard"]}}]
    assert _supported(w_text) and _supported(o_text)


@pytest.mark.parametrize("text,read_from_0_27", [
    ("When this creature enters, it deals 2 damage to target creature.", True),
    ("Whenever this creature is dealt damage, it deals that much damage to any target.", True),
    ("Whenever this creature attacks, it deals 1 damage to target player.", False),
])
def test_a_chosen_target_named_by_a_word_needs_that_word_in_the_trigger_shapes(text, read_from_0_27, monkeypatch):
    monkeypatch.setattr(joined_parts, "read", lambda *a: None)       # this reader alone
    # triggerTargetAny covers a chosen target only when no shorthand word names it; the engine reads
    # {"mode":"target","of":"any"} as targetAny. Engine 0.3.38 adds triggerShapes.damage targetAny and targetCreature
    # (triggerShapesSince 0.27), so those two lines read from 0.27 and stay refused at 0.26.
    assert _missing(text, "0.26") == ["trigger_target"]
    if read_from_0_27:
        assert _missing(text) == [] and _supported(text)
    else:
        assert _missing(text) == ["trigger_target"]


def test_it_of_a_self_trigger_is_the_card_and_of_a_watched_one_is_that_creature():
    assert _read("Whenever this creature attacks, it deals 1 damage to each opponent.")["effects"] == [
        {"node": "damage", "amount": 1, "target": "eachOpponent"}]
    watched = _read("Whenever a Goblin you control attacks, it deals 1 damage to each opponent.")["effects"]   # joined_parts
    assert [e["source"] for e in watched] == [{"of": "permanent", "ref": "triggerObject"}]


# ------------------------------------------------------------------------------------------------- P075
def test_enters_tapped_unless_you_control_n_or_more_is_the_entry_replacement():
    text = "This land enters tapped unless you control two or more other lands."
    assert _pid(text) == batch2.ENTERS_UNLESS_ID
    assert _read(text) == {"kind": "replacement", "replaces": {"event": "entersBattlefield", "scope": "self"},
                           "instead": {"node": "enterTapped"}, "duration": "indefinite",
                           "unless": {"condition": "controls", "atLeast": 2,
                                      "selector": {"of": "permanent", "other": True, "types": ["Land"]}}}


def test_ablation_the_entry_unless_gate_is_named():
    m = copy.deepcopy(MANIFEST)
    m["entryReplacements"]["unless"]["selectorFields"].remove("other")
    text = "This land enters tapped unless you control two or more other lands."
    built = batch2.build_enters_unless(re.match(batch2.ENTERS_UNLESS_REGEX, text, re.IGNORECASE), m, DSL)
    assert isinstance(built, Refused) and built.construct == "entry_unless"


# ------------------------------------------------------------------------------------------------- I13, refusals
@pytest.mark.parametrize("text", [
    "Whenever you cast an instant or sorcery spell, draw a card.",
    "Whenever this creature becomes tapped, if it's equipped, draw a card.",
    "Whenever a creature you control attacks, put a +1/+1 counter on it.",
    "This land enters tapped unless you control two or more other lands.",
])
def test_an_older_stamp_keeps_its_verdict(text):
    assert batch2.read(text, "0.25") is None
    assert _pid(text, "0.25") not in (batch2.TRIGGER_ID, batch2.ENTERS_UNLESS_ID)


@pytest.mark.parametrize("text,name", [
    ("Whenever a creature you control becomes the target of a copy of a spell, draw a card.", "trigger_becomes_target_copy"),
    ("When you do, draw a card.", "trigger_reflexive"),
    ("Whenever this creature attacks, put a +1/+1 counter on any number of target creatures.",
     "trigger_any_number_of_targets"),
    ("Whenever a creature you control enters untapped, draw a card.", "trigger_constraint"),     # enteredNeedsSelfSource
])
def test_an_unbuilt_shape_is_refused_by_name(text, name):
    assert _missing(text) == [name]


@pytest.mark.parametrize("ablate,name", [
    (lambda m: m["v06"]["counterKindsImplemented"]["hone"].update(kinds=["activated"]), "trigger_counter_kind"),
    (lambda m: m["v06"]["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]["on"]["valuesSince"].update(
        becomesTapped="0.54"), "trigger_event"),
    (lambda m: m["v06"]["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]["by"].update(since="0.54"),
     "trigger_event"),
    (lambda m: m["v06"]["conditions"]["kinds"]["is"].update(since="0.54"), "trigger_condition"),
    (lambda m: m["v06"]["conditions"]["kinds"]["controls"]["atLeastSince"].pop("interveningIf"), "trigger_condition"),
    (lambda m: m["v06"]["triggerTargetAny"]["nodes"].remove("addCounters"), "trigger_target"),
    (lambda m: m["v06"]["triggerGroups"]["nodes"].pop("addCounters"), "trigger_target"),
    (lambda m: m["v06"]["amount"]["kinds"]["eventAmount"].update(since="0.54"), "trigger_amount"),
    (lambda m: m["v06"]["effectSlotKinds"]["damage"]["source"].remove("triggered"), "trigger_target"),
    (lambda m: m["cardTypes"].append("Battle"), "trigger_recipient_battle"),
])
def test_ablation_each_gate_is_named(ablate, name):
    m = copy.deepcopy(MANIFEST)
    ablate(m)
    sentences = [
        "Whenever this creature attacks, put a hone counter on each Equipment you control.",
        "Whenever this creature becomes tapped, draw a card.",
        "Whenever a creature you control becomes the target of a spell or ability an opponent controls, draw a card.",
        "Whenever this creature becomes tapped, if it's equipped, draw a card.",
        "At the beginning of your upkeep, if you control three or more artifacts, draw a card.",
        "Whenever this creature attacks, put a +1/+1 counter on target creature an opponent controls.",
        "Whenever this creature attacks, put a +1/+1 counter on each creature you control.",
        "Whenever this creature is dealt damage, it deals that much damage to any target that isn't a Wizard.",
        "Whenever a creature you control dies, it deals 1 damage to any target that isn't a Dragon.",
        "Whenever a creature you control deals combat damage to a player or battle, draw a card.",
    ]
    names = {b.construct for s in sentences if isinstance(b := batch2.build_trigger(s, m, DSL), Refused)}
    assert name in names, names
    clean = {b.construct for s in sentences if isinstance(b := batch2.build_trigger(s, MANIFEST, DSL), Refused)}
    assert not clean


# ------------------------------------------------------------------------------------------------- the engine checker
@pytest.mark.parametrize("text,type_line", [
    ("Whenever you cast an instant or sorcery spell, put a +1/+1 counter on this creature.", CREATURE),
    ("Whenever this creature becomes tapped, if it's enchanted or equipped, create a Treasure token.", CREATURE),
    ("Whenever this creature enters or attacks, put a hone counter on each Equipment you control.", CREATURE),
    ("Whenever a Dragon you control is dealt damage, it deals that much damage to any target that isn't a Dragon.",
     "Creature — Dragon"),
    ("At the beginning of your upkeep, if you control three or more artifacts, put a +1/+1 counter on each creature you"
     " control.", CREATURE),
    ("This land enters tapped unless you control two or more other Mountains.\n{T}: Add {R}.", "Land"),
])
def test_the_engine_checker_accepts_the_new_shapes(text, type_line):
    """becomesTarget is left out: the 0.3.37 checker's probe never puts a driven becomesTarget trigger on the stack
    (a finding for the engine in this slice's report); the oracle verdict above still pins its shape."""
    require_checker_or_skip()
    rec = judge_card("Batch Probe", _scry(text, type_line), ORACLE, SCHEMA, DSL, True, MANIFEST)
    assert rec["fullySupported"], rec
