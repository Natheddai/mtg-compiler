"""Card batch 10 (ruling COMPILER-2026-12-23-c8c): the nine deck cards, their shapes, and the refusals by name."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import deck_report  # noqa: E402
from mtg_compiler import batch10, events, patterns  # noqa: E402
from mtg_compiler.engine_checkcard import checker_available  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.search import Refused  # noqa: E402
from mtg_compiler.version import manifest_dsl  # noqa: E402

DSL = manifest_dsl()
MAN = events._manifest()
CARDS = ["Patchwork Banner", "Chronicle of Victory", "Vanquisher's Banner", "Door of Destinies", "Dragon's Hoard",
         "Thran Power Suit", "Stoneforge Masterwork", "Shadowspear", "Storm-Kiln Artist"]
CHOSEN = {"chosen": "creatureType"}


@pytest.fixture(scope="module")
def judged():
    schema = json.loads((ROOT / f"schema/card-dsl.v{DSL}.json").read_text(encoding="utf-8"))
    by_name = deck_report._oracle_by_name(sorted((ROOT / "data" / "oracle").glob("*.json")))
    oracle = ManifestOracle(MAN)
    return {n: deck_report.judge_card(n, by_name.get(n), oracle, schema, DSL, checker_available(), MAN) for n in CARDS}


@pytest.mark.parametrize("name", CARDS)
def test_deck_card_compiles_and_passes(judged, name):
    rec = judged[name]
    assert (rec["residue"], rec["compilerVerdict"]) == ([], "supported"), rec["compilerReason"]
    if checker_available():
        assert rec["fullySupported"], rec["checkerReport"]


def _abilities(sentence, dsl=DSL):
    frag = patterns._read_sentence(sentence, dsl)[1]
    return frag.get("abilities") or ([frag["ability"]] if "ability" in frag else frag)


def _refusal(sentence):
    frag = patterns._read_sentence(sentence, DSL)[1]
    return (frag.get("missing_only") or frag.get("missing"))["construct"]


def test_chosen_type_group_has_one_static_per_bonus():
    abilities = _abilities("Creatures you control of the chosen type get +2/+2 and have first strike and trample.")
    assert [a["static"] for a in abilities] == ["modifyPT", "grantKeyword", "grantKeyword"]
    assert all(a["affected"]["subtypes"] == [CHOSEN] for a in abilities)


def test_cast_a_spell_and_a_creature_spell_of_the_chosen_type():
    plain = _abilities("Whenever you cast a spell of the chosen type, draw a card.")[0]["trigger"]["source"]
    creature = _abilities("Whenever you cast a creature spell of the chosen type, draw a card.")[0]["trigger"]["source"]
    assert plain == {"of": "spell", "controller": "you", "subtypes": [CHOSEN]}
    assert creature == dict(plain, types=["Creature"])


def test_cast_or_copy():
    sentence = "Whenever you cast or copy an instant or sorcery spell, create a Treasure token."
    assert _abilities(sentence)[0]["trigger"]["orCopied"] is True


def test_named_counters_put_counted_and_removed():
    put = _abilities("Whenever a Dragon you control enters, put a gold counter on this artifact.")[0]
    assert put["effects"] == [{"node": "addCounters", "kind": "gold", "count": 1, "target": {"self": True}}]
    counted = _abilities("Creatures you control of the chosen type get +1/+1 for each charge counter on this artifact.")
    assert counted[0]["power"] == {"kind": "countersOn", "counter": "charge", "of": "source"}
    paid = _abilities("{T}, Remove a gold counter from this artifact: Draw a card.")[0]
    assert paid["costs"] == [{"cost": "tap"}, {"cost": "removeCounters", "kind": "gold", "count": 1}]


def test_counts_of_attachments_shared_types_and_artifacts():
    suit = _abilities("Equipped creature gets +1/+1 for each Aura and Equipment attached to it and has ward {2}.")
    assert suit[0]["power"] == {"kind": "attachedTo", "of": {"anySubtypes": ["Aura", "Equipment"]}, "to": "affected"}
    assert suit[1]["keyword"] == "ward"
    work = _abilities("Equipped creature gets +1/+1 for each other creature you control that shares a creature type "
                      "with it.")
    assert work[0]["toughness"]["kind"] == "sharesType"
    artist = _abilities("This creature gets +1/+0 for each artifact you control.")[0]
    assert (artist["affected"], artist["toughness"], artist["power"]["kind"]) == ({"self": True}, 0, "count")


def test_group_loses_keywords():
    ability = _abilities("{1}: Permanents your opponents control lose hexproof and indestructible until end of turn.")
    effect = (ability[0] if isinstance(ability, list) else ability)["effects"][0]
    assert (effect["node"], effect["target"]["mode"], effect["target"]["controller"]) == ("removeKeyword", "each",
                                                                                         "opponent")


def test_charge_counter_on_itself_is_an_activated_ability():     # P181, DSL 0.45
    assert _abilities("{T}: Put a charge counter on this artifact.")[0]["effects"] == [
        {"node": "addCounters", "kind": "charge", "count": 1, "target": {"self": True}}]


@pytest.mark.parametrize("sentence, construct", [
    ("Put a charge counter on target artifact.", "named_counter"),
    ("Whenever a Dragon you control enters, put a stun counter on this artifact.", "named_counter"),
    ("{T}, Remove a shield counter from this artifact: Draw a card.", "named_counter"),
    ("{T}, Remove X charge counters from this artifact: Draw a card.", "named_counter"),
    ("{1}: Target creature loses flying until end of turn.", "lose_keyword_target"),
    ("Equipped creature gets +1/+1 for each Equipment attached to this creature.", None),
])
def test_refused_by_name(sentence, construct):
    if construct is None:
        construct = "attached_to_source"
    assert _refusal(sentence) == construct


@pytest.mark.parametrize("call, path", [
    (lambda m: batch10.chosen_type(m, DSL, "staticAffected"), ("selector", "chosen")),
    (lambda m: batch10.counter_name("gold", m, DSL, "triggered"), ("namedCounters",)),
    (lambda m: batch10.activated("Creatures your opponents control lose hexproof until end of turn.", m, DSL),
     ("removeKeywordGroup",)),
])
def test_refused_without_the_manifest_key(call, path):
    man = copy.deepcopy(MAN)
    node = man["v06"]
    for key in path[:-1]:
        node = node[key]
    del node[path[-1]]
    assert isinstance(call(man), Refused)
    assert not isinstance(call(MAN), Refused)


def test_nothing_is_read_before_dsl_0_37():
    assert batch10.trigger_effect("put a gold counter on ~", MAN, "0.36") is None
    assert batch10.activated("Creatures your opponents control lose hexproof until end of turn.", MAN, "0.36") is None
    assert batch10.read("Creatures you control of the chosen type get +1/+1.", MAN, "0.36", None) is None
