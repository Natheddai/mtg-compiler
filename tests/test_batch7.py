"""Card batch 7 (ruling COMPILER-2026-12-19-long-tail-ordering; engine 0.3.51, DSL v0.35; `mtg_compiler/batch7.py` plus the
hooks in `batch6.py`, `keywords.py`, `activated_extras.py`, `pipeline.py`): the phrases that finish the most cards among those
the pinned manifest already accepts. Probe sentences use general wording; every shape is read only at DSL 0.35 or later (I13),
each refusal is by name (C4), and each manifest gate has an ablation (C3). Whole-card checks run the engine's checker."""

import copy
import json
import sys
from pathlib import Path

import pytest

from conftest import require_checker_or_skip
from mtg_compiler import activated_extras, batch7
from mtg_compiler.oracle_v06 import ManifestOracle
from mtg_compiler.patterns import PATTERNS, parse_text
from mtg_compiler.search import Refused
from mtg_compiler.version import ENGINE_VERSION, manifest_dsl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from deck_report import compile_card, judge_card  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
DSL = manifest_dsl()
SCHEMA = json.loads((ROOT / "schema" / f"card-dsl.v{DSL}.json").read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MANIFEST)
OLD = "0.34"


def _card(text, type_line, name="Batch Probe", cost="{2}{R}"):
    c = {"oracle_id": "probe-" + name.lower().replace(" ", "-"), "name": name, "mana_cost": cost, "type_line": type_line,
         "oracle_text": text, "color_identity": ["R"], "layout": "normal", "set": "tst", "set_type": "expansion",
         "games": ["paper"]}
    if "Creature" in type_line:
        c["power"], c["toughness"] = "2", "2"
    return c


def _parse(text, dsl=DSL):
    abilities, spell, _m, residue, missing = parse_text(text, dsl)
    return abilities, spell, residue, [m["construct"] for m in missing]


def _read(text, dsl=DSL):
    abilities, spell, residue, missing = _parse(text, dsl)
    assert not residue and not missing, (residue, missing)
    return abilities, spell


def _judge(text, type_line, checker=True):
    return judge_card("Batch Probe", _card(text, type_line), ORACLE, SCHEMA, DSL, checker, MANIFEST)


def _compiled(text, type_line="Creature — Human", dsl=DSL):
    return compile_card(_card(text, type_line), dsl, MANIFEST)


def test_pattern_id_is_registered():
    assert batch7.ENTERS_TAPPED_ID in {p["id"] for p in PATTERNS}


# ---- signed and joined pumps on a chosen target (spell)
PUMPS = [
    ("Target creature gets -2/-2 until end of turn.", [("pump", -2, -2)]),
    ("Target creature gets -3/-0 until end of turn.", [("pump", -3, 0)]),
    ("Target creature gets +2/-1 until end of turn.", [("pump", 2, -1)]),
    ("Target creature gets +2/+2 and gains first strike until end of turn.", [("pump", 2, 2), ("grantKeyword", None, None)]),
    ("Target creature gains flying and gets +1/+1 until end of turn.", [("grantKeyword", None, None), ("pump", 1, 1)]),
    ("Target creature gets -1/-1 until end of turn. Draw a card.", [("pump", -1, -1), ("draw", None, None)]),
]


@pytest.mark.parametrize("text,shape", PUMPS, ids=[t[:50] for t, _ in PUMPS])
def test_signed_and_joined_pumps_are_read_on_a_spell(text, shape):
    _a, spell = _read(text)
    got = [(e["node"], e.get("power"), e.get("toughness")) for e in spell["effects"]]
    assert got == shape
    assert spell["targets"] == "targetCreature"
    assert all(e["target"] == spell["effects"][0]["target"] for e in spell["effects"][:len(shape)] if e["node"] != "draw")


@pytest.mark.parametrize("text,shape", PUMPS, ids=[t[:50] for t, _ in PUMPS])
def test_the_engine_checker_accepts_the_pump_spells(text, shape):
    require_checker_or_skip()
    rec = _judge(text, "Instant")
    assert rec["compilerVerdict"] == "supported" and rec["fullySupported"], rec


@pytest.mark.parametrize("text", [
    "Target creature gets -2/-2 and gains first strike.",                              # no duration
    "Target creature gets +2/+2 and gains first strike and protection from red until end of turn.",   # an ungrantable word
    "Target creature gets +2/+2 and gains flying and flying until end of turn.",        # a keyword twice
    "Target creature gets +X/-X until end of turn.",                                    # a variable amount
    "Target creature gets +2/+2 and loses flying until end of turn.",                   # a word nothing reads
])
def test_neighbouring_pump_wordings_stay_residue(text):
    _a, spell, residue, _m = _parse(text)
    assert residue or spell is None


def test_older_stamp_keeps_its_verdict_on_a_negative_pump():
    _a, spell, residue, _m = _parse("Target creature gets -2/-2 until end of turn.", OLD)
    assert residue and spell is None


# ---- the host's own pump (activated or triggered)
def test_an_activated_self_pump_with_a_negative_toughness():
    abilities, _s = _read("{B}: This creature gets +1/-1 until end of turn.")
    e = abilities[0]["effects"][0]
    assert (e["node"], e["power"], e["toughness"], e["target"]) == ("pump", 1, -1, {"self": True})


def test_a_triggered_self_pump_after_a_land_enters():
    abilities, _s = _read("Whenever a land you control enters, this creature gets +2/+2 until end of turn.")
    assert abilities[0]["effects"][0]["node"] == "pump" and abilities[0]["effects"][0]["target"] == {"self": True}


@pytest.mark.parametrize("text,type_line", [
    ("{R}: This creature gets +1/-1 until end of turn.", "Creature — Human"),
    ("Landfall — Whenever a land you control enters, this creature gets +2/+2 until end of turn.", "Creature — Human"),
    ("Landfall — Whenever a land you control enters, put a +1/+1 counter on this creature.", "Creature — Human"),
])
def test_the_engine_checker_accepts_the_host_pump_cards(text, type_line):
    require_checker_or_skip()
    rec = _judge(text, type_line)
    assert rec["fullySupported"], rec


def test_a_chosen_target_pump_in_a_trigger_is_refused_by_the_oracle_not_emitted():
    # the manifest's triggerShapes.pump has `self` and `triggerObject` only: an engine ask, never a partial card
    rec = _judge("When this creature enters, target creature gets -2/-2 until end of turn.", "Creature — Human", False)
    assert not rec["fullySupported"] and rec["compilerVerdict"] in (None, "unsupported")


# ---- ability word in front of a trigger (CR 207.2c)
def test_an_ability_word_is_dropped_only_in_front_of_a_trigger():
    marked = [("Landfall — Whenever a land you control enters, draw a card.", False), ("Landfall — {T}: Draw a card.", False),
              ("Boast — Whenever this creature attacks, draw a card.", False)]
    out = [s for s, _b in batch7.strip_ability_words(marked, DSL)]
    assert out == ["Whenever a land you control enters, draw a card.", "Landfall — {T}: Draw a card.",
                   "Boast — Whenever this creature attacks, draw a card."]
    assert batch7.strip_ability_words(marked, OLD) == marked


# ---- keyword lines
@pytest.mark.parametrize("text,keywords", [
    ("Shroud (This creature can't be the target of spells or abilities.)", ["shroud"]),
    ("Flying\nThis creature can't block.", ["flying", "cant_block"]),
    ("This creature can't attack.", ["cant_attack"]),
    ("This creature can't attack or block.", ["cant_attack", "cant_block"]),
])
def test_keyword_lines_batch7(text, keywords):
    card, residue = _compiled(text)
    assert not residue and card["keywords"] == keywords


@pytest.mark.parametrize("text", [
    "This creature can't block creatures with power 2 or greater.",
    "This creature can't attack or block alone.",
    "This creature can't be blocked by creatures with power 2 or less.",
])
def test_neighbouring_restrictions_stay_residue(text):
    card, residue = _compiled(text)
    assert card is None and residue


def test_older_stamp_keeps_its_verdict_on_the_keyword_lines():
    card, residue = _compiled("This creature can't block.", dsl=OLD)
    assert card is None and residue
    card, residue = _compiled("Shroud (This creature can't be the target of spells or abilities.)", dsl=OLD)
    assert card is None and residue


@pytest.mark.parametrize("text,type_line", [
    ("Shroud (This creature can't be the target of spells or abilities.)", "Creature — Human"),
    ("This creature can't attack or block.", "Creature — Wall"),
])
def test_the_engine_checker_accepts_the_keyword_cards(text, type_line):
    require_checker_or_skip()
    assert _judge(text, type_line)["fullySupported"]


# ---- P105 enters tapped
@pytest.mark.parametrize("text,type_line", [
    ("This creature enters tapped.", "Creature — Human"),
    ("This artifact enters tapped.\n{T}: Add {B}.", "Artifact"),
    ("This creature enters tapped.\nFlying", "Creature — Bird"),
])
def test_enters_tapped_is_a_card_field(text, type_line):
    card, residue = _compiled(text, type_line)
    assert not residue and card["entersTapped"] is True
    assert all("_entersTapped" not in a for a in card.get("abilities", []))


@pytest.mark.parametrize("text", [
    "This creature enters tapped unless you control a Plains.",
    "This creature enters tapped and attacking.",
    "This creature enters tapped with a +1/+1 counter on it.",
])
def test_enters_tapped_neighbours_stay_residue(text):
    card, residue = _compiled(text, "Creature — Human")
    assert card is None and residue


def test_enters_tapped_older_stamp_and_manifest_gate():
    card, residue = _compiled("This creature enters tapped.", dsl=OLD)
    assert card is None and residue
    assert batch7.build_enters_tapped(MANIFEST, DSL) == {"_entersTapped": True}
    m = copy.deepcopy(MANIFEST)
    m["v06"]["cardFields"].remove("entersTapped")
    assert batch7.build_enters_tapped(m, DSL) is None


def test_the_engine_checker_accepts_enters_tapped_cards():
    require_checker_or_skip()
    assert _judge("This artifact enters tapped.\n{T}: Add {B}.", "Artifact")["fullySupported"]


# ---- the second effect "~ deals N damage to you." (painlands)
PAIN = "{T}: Add {C}.\n{T}: Add {W} or {U}. This land deals 1 damage to you."


def test_a_painland_reads_the_damage_as_the_second_effect():
    card, residue = _compiled(PAIN, "Land")
    assert not residue
    second = card["abilities"][1]["effects"]
    assert [e["node"] for e in second] == ["addMana", "damage"]
    assert second[1] == {"node": "damage", "target": {"controller": "you", "of": "player"}, "amount": 1} or \
        second[1]["amount"] == 1


def test_damage_to_you_alone_or_other_wordings_stay_residue():
    for text in ("This land deals 1 damage to you.", "{T}: Add {C}. This land deals 1 damage to each opponent."):
        card, residue = _compiled(text, "Land")
        assert card is None and residue, text


def test_painland_older_stamp_keeps_its_verdict():
    card, residue = _compiled(PAIN, "Land", dsl=OLD)
    assert card is None and residue


def test_the_engine_checker_accepts_a_painland():
    require_checker_or_skip()
    assert _judge(PAIN, "Land")["fullySupported"]


@pytest.mark.parametrize("label,mutate", [
    ("implementedEffectsMax 1", lambda m: m["v06"]["abilityKinds"]["activated"].update(implementedEffectsMax=1)),
    ("damage not implemented", lambda m: m["v06"]["abilityKinds"]["activated"]["effectsImplemented"].remove("damage")),
    ("activatedTargets damage you", lambda m: m["v06"]["activatedTargets"]["damage"].remove("you")),
])
def test_second_damage_effect_ablation_each_manifest_gate_is_named_when_removed(label, mutate):
    host = {"kind": "activated", "costs": [], "effects": [{"node": "addMana"}]}
    assert activated_extras.second_effect_refusal(host, MANIFEST, DSL, "damage") is None
    m = copy.deepcopy(MANIFEST)
    mutate(m)
    refused = activated_extras.second_effect_refusal(m and host, m, DSL, "damage")
    assert isinstance(refused, Refused) and refused.construct == "activated_two_effects", refused


# ---- a triggered ability of one sentence with two or more clauses (P104 for one sentence)
TWO_CLAUSES = [
    ("When this creature enters, draw a card, then discard a card.", ["draw", "discard"]),
    ("When this creature enters, draw two cards, then discard two cards.", ["draw", "discard"]),
    ("Whenever this creature attacks, scry 1, then draw a card.", ["scry", "draw"]),
]


@pytest.mark.parametrize("text,nodes", TWO_CLAUSES, ids=[t[:50] for t, _ in TWO_CLAUSES])
def test_a_one_sentence_trigger_with_two_clauses_is_read(text, nodes):
    abilities, _s = _read(text)
    assert [e["node"] for e in abilities[0]["effects"]] == nodes


def test_one_sentence_trigger_older_stamp_and_neighbours():
    _a, _s, residue, missing = _parse("When this creature enters, draw a card, then discard a card.", OLD)
    assert residue or missing
    # ("Whenever this creature attacks, you may discard a card. If you do, draw a card." is read since card batch 8.)
    for text in ("When this creature enters, discard a card, then draw a card. If you do, scry 1.",):
        _a, _s, residue, missing = _parse(text)
        assert residue or missing, text


def test_the_engine_checker_accepts_the_two_clause_trigger():
    require_checker_or_skip()
    assert _judge("When this creature enters, draw a card, then discard a card.", "Creature — Human")["fullySupported"]


# ---- an activated pinger
@pytest.mark.parametrize("text", [
    "{T}: This creature deals 1 damage to any target.",
    "{1}, {T}: This creature deals 2 damage to any target.",
    "{T}: This creature deals 1 damage to any target and 1 damage to you.",
])
def test_an_activated_damage_to_any_target(text):
    abilities, _s = _read(text)
    effects = abilities[0]["effects"]
    assert effects[0]["node"] == "damage" and effects[0]["target"] == {"mode": "target", "of": "any"}
    assert len(effects) == (2 if "to you" in text else 1)


@pytest.mark.parametrize("text", [
    "{T}: This creature deals X damage to any target.",
    "{T}: This creature deals 1 damage to any target and 1 damage to any target of an opponent's choice.",
    "{T}: This creature deals 1 damage to target creature and 1 damage to you.",
])
def test_pinger_neighbours_stay_residue(text):
    _a, _s, residue, missing = _parse(text)
    assert residue or missing, text


def test_the_engine_checker_accepts_a_pinger():
    require_checker_or_skip()
    assert _judge("{T}: This creature deals 1 damage to any target and 1 damage to you.", "Creature — Human")["fullySupported"]
    assert _judge("{T}: This creature deals 1 damage to any target.", "Creature — Human")["fullySupported"]
