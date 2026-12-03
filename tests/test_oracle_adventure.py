"""Engine 0.3.13/0.3.14 reference-oracle rules (schema/oracle/ManifestOracle.cs.txt): the adventurer card
(`v06.adventure`, `v06.cardFieldsSince`, the layout's own `since`) and `valuesSince` on an enum field."""

import copy
import json
from pathlib import Path

import pytest

from mtg_compiler.oracle_v06 import ManifestOracle
from mtg_compiler.version import ENGINE_VERSION

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MANIFEST)

GAIN = {"targets": "none", "effects": [{"node": "gainLife", "amount": 2,
                                        "target": {"controller": "you", "of": "player"}}]}


def knight(**over):
    # The README's own test card (slice F).
    card = {"id": "k", "oracleId": "o-k", "name": "Test Knight", "manaCost": "{1}{W}", "types": ["Creature"],
            "layout": "adventure", "power": 2, "toughness": 2, "abilities": [],
            "adventure": {"name": "Knight's Gift", "manaCost": "{W}", "types": ["Instant"],
                          "subtypes": ["Adventure"], "text": "You gain 2 life.", "spell": copy.deepcopy(GAIN)}}
    card.update(over)
    return card


def causes(card, dsl="0.18"):
    return ORACLE.check(card, dsl).causes


def adv(**over):
    a = knight()["adventure"]
    a.update(over)
    return knight(adventure=a)


@pytest.mark.parametrize("dsl", ["0.13", "0.18"])
def test_readme_adventurer_card_is_supported(dsl):
    assert causes(knight(), dsl) == ()


def test_adventure_before_its_version():
    # README: "A 0.12 file with layout `adventure` is still Unimplemented"; the field is unknown there.
    assert causes(knight(), "0.12") == ("Unimplemented", "Structure")


def test_layout_and_field_need_each_other():
    no_field = knight()
    del no_field["adventure"]
    assert causes(no_field) == ("Structure",)
    assert causes(knight(layout="normal")) == ("Structure",)


@pytest.mark.parametrize("card,want", [
    (knight(types=["Instant"]), "Structure"),
    (knight(types=["Land"]), "Unimplemented"),
    (knight(adventure="x"), "Structure"),
    (adv(manaValue=1), "Structure"),
    (adv(name=3), "Structure"),
    (adv(text=3), "Structure"),
    (adv(types=["Creature"]), "Structure"),
    (adv(types=["Instant", "Sorcery"]), "Structure"),
    (adv(subtypes=[]), "Structure"),
    (adv(subtypes=["Adventure", "Adventure"]), "Structure"),
    (adv(spell="x"), "Structure"),
])
def test_adventure_shape_rejections(card, want):
    assert want in causes(card)


def test_adventure_requires_every_required_key():
    for key in MANIFEST["v06"]["adventure"]["required"]:
        card = knight()
        del card["adventure"][key]
        assert "Structure" in causes(card), key


def test_adventure_spell_is_judged_as_a_spell():
    spell = copy.deepcopy(GAIN)
    spell["effects"][0]["node"] = "bogus"
    assert causes(adv(spell=spell)) != ()


def test_first_main_phase_is_gated_by_values_since():
    card = {"id": "g", "oracleId": "o-g", "name": "G", "types": ["Creature"], "power": 1, "toughness": 1,
            "abilities": [{"kind": "triggered",
                           "trigger": {"on": "firstMainPhase", "source": {"controller": "you", "of": "any"}},
                           "effects": [{"node": "addMana", "color": "R", "amount": 2,
                                        "target": {"controller": "you", "of": "player"}}]}]}
    assert causes(card) == ()
    assert "Vocabulary" in causes(card, "0.13")


def test_spell_targets_value_is_gated_by_values_since():
    spell = {"targets": "targetArtifactOrCreatureYouControl", "effects": [
        {"node": "grantKeyword", "keywords": ["hexproof", "indestructible"], "duration": "untilEndOfTurn",
         "target": {"anyTypes": ["Artifact", "Creature"], "controller": "you", "mode": "target",
                    "of": "permanent"}}]}
    card = {"id": "c", "oracleId": "o-c", "name": "C", "types": ["Instant"], "spell": spell}
    assert causes(card) == ()
    assert "Vocabulary" in causes(card, "0.13")
