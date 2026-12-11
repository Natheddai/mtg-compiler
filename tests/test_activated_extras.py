"""Ruling COMPILER-2026-12-04-03b91df item 1: affinity (P063), an activated ability from the hand (Channel) and
"You gain N life." as an activated ability's second effect (`mtg_compiler/activated_extras.py`).

What is pinned: the compiled form of both Slow Samurai cards (the shapes the triage witnesses proved), the engine's
verdict on the same cards with one card type (their only blocker is the two-type line, the `multi-type` gap: the
shape itself is accepted), a refusal or residue for every neighbour wording, and one ablation per manifest gate (C3/C4).
"""

import copy
import gzip
import json
import re
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mtg_compiler import activated_extras, patterns  # noqa: E402
from mtg_compiler.cost_modifiers import AFFINITY_REGEX, build_affinity  # noqa: E402
from mtg_compiler.engine_checkcard import EXIT_PASS, run_checker  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle, schema_first_verdicts  # noqa: E402
from mtg_compiler.search import Refused  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402
from deck_report import compile_card  # noqa: E402
from conftest import require_checker_or_skip  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.25.json").read_text(encoding="utf-8"))
DSL = MANIFEST["dsl"]
ORACLE = ManifestOracle(MANIFEST)
_REAL: dict = {}


def real(name):
    if not _REAL:
        with gzip.open(ROOT / "data" / "oracle" / "oracle-cards-20261127.jsonl.gz", "rt", encoding="utf-8") as f:
            for line in f:
                c = json.loads(line)
                if c["name"] in ("Sky-Blessed Samurai", "Sunblade Samurai") and c["name"] not in _REAL:
                    _REAL[c["name"]] = c
    return _REAL[name]


def probe(text, type_line="Creature — Human", mana="{4}{W}"):
    return {"oracle_id": "probe-ae", "name": "Extras Probe", "mana_cost": mana, "type_line": type_line,
            "oracle_text": text, "color_identity": ["W"], "layout": "normal", "power": "2", "toughness": "2",
            "set": "tst", "set_type": "expansion", "games": ["paper"]}


def parsed(text):
    abilities, spell, modes, residue, missing = patterns.parse_text(text, DSL)
    return abilities, residue, [m["construct"] for m in missing]


def verdict(card):
    ok, verdicts = schema_first_verdicts(ORACLE, {"schemaVersion": DSL, "cards": [card]}, SCHEMA)
    return ok and verdicts[0].supported


CHANNEL = ("Channel — {2}, Discard this card: Search your library for a basic Plains card, reveal it, put it into "
           "your hand, then shuffle. You gain 2 life.")


# ------------------------------------------------------------------------------------------------- affinity (P063)
def test_sky_blessed_samurai_compiles_to_the_witness_shape():
    card, residue = compile_card(real("Sky-Blessed Samurai"), DSL, MANIFEST)
    assert residue == []
    assert card["costModifier"] == {"direction": "reduce", "amount": {
        "mana": "{1}", "per": {"of": "permanent", "controller": "you", "types": ["Enchantment"]}}}
    assert card["keywords"] == ["flying"] and "abilities" not in card


def test_affinity_other_counts_are_the_same_per_selector_as_for_each():
    for text, expect in (("Affinity for artifacts.", {"types": ["Artifact"]}),
                         ("Affinity for basic lands.", {"types": ["Land"], "supertypes": ["Basic"]}),
                         ("Affinity for Equipment.", {"subtypes": ["Equipment"]})):
        card, residue = compile_card(probe(text, "Artifact Creature — Golem"), DSL, MANIFEST)
        assert residue == [] and card is not None, text
        per = card["costModifier"]["amount"]["per"]
        assert per == {"of": "permanent", "controller": "you", **expect}, text
    each, _ = compile_card(probe("This spell costs {1} less to cast for each artifact you control.",
                                 "Artifact Creature — Golem"), DSL, MANIFEST)
    again, _ = compile_card(probe("Affinity for artifacts.", "Artifact Creature — Golem"), DSL, MANIFEST)
    assert each["costModifier"] == again["costModifier"]


@pytest.mark.parametrize("text", ["Affinity for artifacts you control.", "Affinity for artifacts, flying.",
                                  "Affinity for Elves and Dwarves.", "Affinity for colours."])
def test_affinity_neighbours_are_never_built(text):
    abilities, residue, _missing = parsed(text)
    assert abilities == [] and residue == [text]


def test_affinity_historic_is_refused_by_name():
    abilities, residue, missing = parsed("Affinity for historic permanents.")
    assert abilities == [] and residue and missing == ["cost_modifier_counted"]


def test_affinity_and_a_second_self_modifier_stay_residue():
    abilities, residue, _ = parsed("Affinity for artifacts.\nThis spell costs {1} less to cast for each Elf you control.")
    assert len(abilities) == 1 and len(residue) == 1


def _affinity(man, text="Affinity for enchantments."):
    return build_affinity(re.match(AFFINITY_REGEX, text, re.IGNORECASE), man, DSL)


AFFINITY_ABLATIONS = [
    ("costModifiers.positions self", lambda m: m["costModifiers"]["positions"].remove("self")),
    ("v06.selfCostModifier", lambda m: m["v06"].pop("selfCostModifier")),
    ("costModifiers.directions reduce", lambda m: m["costModifiers"]["directions"].remove("reduce")),
    ("costModifiers.amountKinds per", lambda m: m["costModifiers"]["amountKinds"].remove("per")),
    ("v06.costModifier.countFields types", lambda m: m["v06"]["costModifier"]["countFields"].remove("types")),
    ("v06.costModifier.countFields controller", lambda m: m["v06"]["costModifier"]["countFields"].remove("controller")),
]


@pytest.mark.parametrize("label,mutate", AFFINITY_ABLATIONS, ids=[a[0] for a in AFFINITY_ABLATIONS])
def test_affinity_ablation_each_manifest_gate_is_named_when_removed(label, mutate):
    assert isinstance(_affinity(MANIFEST), dict)
    m = copy.deepcopy(MANIFEST)
    mutate(m)
    refused = _affinity(m)
    assert isinstance(refused, Refused) and refused.construct in ("cost_modifier_shape", "cost_modifier_counted"), refused


# ------------------------------------------------------------------------------------- from hand and second effect
def test_sunblade_samurai_compiles_to_the_witness_shape():
    card, residue = compile_card(real("Sunblade Samurai"), DSL, MANIFEST)
    assert residue == []
    (ability,) = card["abilities"]
    assert ability["kind"] == "activated" and ability["zone"] == "hand"
    assert ability["costs"] == [{"cost": "mana", "amount": "{2}"}, {"cost": "discard", "selector": {"self": True}}]
    search, gain = ability["effects"]
    assert search["node"] == "search" and search["destination"] == "hand" and search["reveal"] is True
    assert search["filter"] == {"of": "card", "supertypes": ["Basic"], "subtypes": ["Plains"]}
    assert gain == {"node": "gainLife", "amount": 2, "target": {"controller": "you", "of": "player"}}


@pytest.mark.parametrize("name", ["Sky-Blessed Samurai", "Sunblade Samurai"])
def test_the_two_samurai_are_blocked_only_by_their_two_card_types(name):
    """Both are Enchantment Creatures: the engine's `multi-type` gap. The same cards with one type are supported."""
    card, residue = compile_card(real(name), DSL, MANIFEST)
    assert residue == [] and card["types"] == ["Enchantment", "Creature"]
    one = copy.deepcopy(card)
    one["types"] = ["Creature"]
    assert verdict(one), name


@pytest.mark.parametrize("name", ["Sky-Blessed Samurai", "Sunblade Samurai"])
def test_the_one_type_form_passes_the_engine_checker(name):
    require_checker_or_skip()
    card, _ = compile_card(real(name), DSL, MANIFEST)
    card["types"] = ["Creature"]
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "card.json"
        path.write_text(json.dumps({"schemaVersion": DSL, "cards": [card]}), encoding="utf-8")
        result = run_checker(str(path))
    assert result.exit_code == EXIT_PASS, result.report or result.stdout


def test_channel_without_the_ability_word_and_with_other_costs():
    abilities, residue, _ = parsed("{1}{G}, Discard this card: Search your library for a basic Forest card, reveal it, "
                                   "put it into your hand, then shuffle.")
    assert residue == [] and abilities[0]["zone"] == "hand"
    assert [c["cost"] for c in abilities[0]["costs"]] == ["mana", "discard"]
    abilities, residue, _ = parsed("Channel — Discard this card, {2}: Search your library for a basic Plains card, "
                                   "reveal it, put it into your hand, then shuffle.")
    assert residue == [] and [c["cost"] for c in abilities[0]["costs"]] == ["discard", "mana"]


@pytest.mark.parametrize("text", [
    "Channel — {2}, Discard a card: Search your library for a basic Plains card, reveal it, put it into your hand, then shuffle.",
    "Channel — Discard this card: Search your library for a basic Plains card, reveal it, put it into your hand, then shuffle.",
    "Channel — {2}, Discard this card, Discard this card: Search your library for a basic Plains card, reveal it, put it into your hand, then shuffle.",
    "Channel — {2}, Discard this card: Draw a card, then discard a card.",
    "Boast — {2}, Discard this card: Search your library for a basic Plains card, reveal it, put it into your hand, then shuffle.",
])
def test_from_hand_neighbours_stay_residue(text):
    abilities, residue, _ = parsed(text)
    assert abilities == [] and residue == [text]


def test_a_channel_with_a_timing_or_limit_is_not_carried_over():
    """"Activate only as a sorcery" belongs to the ability; to_hand_ability never merges a restriction it did not read."""
    base = {"kind": "activated", "costs": [{"cost": "mana", "amount": "{2}"}], "effects": []}
    assert activated_extras.to_hand_ability({**base, "zone": "battlefield"}, 1) is None
    assert activated_extras.to_hand_ability({**base, "costModifier": {"direction": "reduce"}}, 1) is None
    assert activated_extras.to_hand_ability({"kind": "triggered"}, 1) is None
    assert activated_extras.to_hand_ability(
        {**base, "costs": [{"cost": "discard", "selector": {"self": True}}]}, 1) is None


def test_the_second_effect_is_one_wording_only():
    for text in ("{T}: Draw a card. You gain 2 life.", "{T}: Draw a card. You gain three life."):
        abilities, residue, _ = parsed(text)
        assert residue == [] and [e["node"] for e in abilities[0]["effects"]] == ["draw", "gainLife"], text
    assert abilities[0]["effects"][1]["amount"] == 3
    for text in ("{T}: Draw a card. You lose 2 life.", "{T}: Draw a card. You gain life equal to its power.",
                 "{T}: Draw a card. You gain 2 life. You gain 2 life.",
                 "{T}: Draw a card. Draw a card. You gain 2 life."):
        abilities, residue, _ = parsed(text)
        assert residue, text


def test_a_second_effect_is_never_added_to_an_ability_that_has_if_you_do_effects():
    abilities, residue, _ = parsed("{2}: You may draw a card. If you do, you gain 1 life. You gain 2 life.")
    assert residue and all(len(a.get("effects", [])) < 3 for a in abilities)


def test_a_lone_gain_life_sentence_is_still_a_spell():
    spell = patterns.parse_text("You gain 2 life.", DSL)[1]
    assert spell["effects"][0]["node"] == "gainLife"


HAND_ABLATIONS = [
    ("zone hand not implemented", lambda m: m["v06"]["abilityKinds"]["activated"]["fields"]["zone"]["implemented"].remove("hand")),
    ("zone since after the stamp", lambda m: m["v06"]["abilityKinds"]["activated"]["fields"]["zone"].update(since="0.26")),
    ("discard cost not implemented", lambda m: m["v06"]["abilityKinds"]["activated"]["costsImplemented"].remove("discard")),
    ("discard scope self", lambda m: m["v06"]["costs"]["kinds"]["discard"]["objectScope"].remove("self")),
    ("discard position activated", lambda m: m["v06"]["costs"]["kinds"]["discard"]["positions"].remove("activated")),
]


@pytest.mark.parametrize("label,mutate", HAND_ABLATIONS, ids=[a[0] for a in HAND_ABLATIONS])
def test_from_hand_ablation_each_manifest_gate_is_named_when_removed(label, mutate):
    assert activated_extras.hand_refusal(MANIFEST, DSL) is None
    m = copy.deepcopy(MANIFEST)
    mutate(m)
    refused = activated_extras.hand_refusal(m, DSL)
    assert isinstance(refused, Refused) and refused.construct == "activated_from_hand", refused


SECOND_ABLATIONS = [
    ("implementedEffectsMax 1", lambda m: m["v06"]["abilityKinds"]["activated"].update(implementedEffectsMax=1)),
    ("gainLife not implemented", lambda m: m["v06"]["abilityKinds"]["activated"]["effectsImplemented"].remove("gainLife")),
    ("activatedTargets gainLife you", lambda m: m["v06"]["activatedTargets"]["gainLife"].remove("you")),
]


@pytest.mark.parametrize("label,mutate", SECOND_ABLATIONS, ids=[a[0] for a in SECOND_ABLATIONS])
def test_second_effect_ablation_each_manifest_gate_is_named_when_removed(label, mutate):
    host = {"kind": "activated", "costs": [], "effects": [{"node": "draw"}]}
    assert activated_extras.second_effect_refusal(host, MANIFEST, DSL) is None
    m = copy.deepcopy(MANIFEST)
    mutate(m)
    refused = activated_extras.second_effect_refusal(host, m, DSL)
    assert isinstance(refused, Refused) and refused.construct == "activated_two_effects", refused


def test_the_whole_card_is_refused_when_the_text_has_a_sentence_nothing_reads():
    abilities, residue, _ = parsed(CHANNEL + " Draw a card.")
    assert residue == ["Draw a card."]
