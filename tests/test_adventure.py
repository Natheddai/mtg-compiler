"""Adventurer cards on the v0.6 path and the three engine 0.3.14 slice G shapes (ruling 2026-11-27-1ae8518,
items 3-4). Card text is read from data/oracle/corpus-oracle.json, not retyped."""

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from mtg_compiler.patterns import parse_text  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402
from deck_report import ORACLE_STAMP, compile_card, judge_card  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schema" / f"card-dsl.v{ORACLE_STAMP}.json").read_text(encoding="utf-8"))
_DOC = json.loads((ROOT / "data" / "oracle" / "corpus-oracle.json").read_text(encoding="utf-8"))
BY_NAME = {c["name"]: c for c in (_DOC.get("data", _DOC) if isinstance(_DOC, dict) else _DOC)}
BOFUR = "Bofur, Reliable Guardian // Concerted Care"
GLOIN = "Glóin the Mighty // Easy Pickings"
YOU = {"controller": "you", "of": "player"}
CARE_TARGET = {"anyTypes": ["Artifact", "Creature"], "controller": "you", "mode": "target", "of": "permanent"}


def _compile(scry, dsl=ORACLE_STAMP):
    return compile_card(scry, dsl, MANIFEST)


def test_bofur_compiles_to_the_readme_shape():
    card, residue = _compile(BY_NAME[BOFUR])
    assert residue == []
    assert (card["name"], card["id"], card["manaCost"], card["layout"]) == (
        "Bofur, Reliable Guardian", "bofur_reliable_guardian", "{W}", "adventure")
    assert (card["types"], card["power"], card["toughness"], card["keywords"]) == (["Creature"], 1, 1, ["lifelink"])
    assert "spell" not in card and "faces" not in card
    assert card["adventure"] == {
        "name": "Concerted Care", "manaCost": "{1}{W}", "types": ["Instant"], "subtypes": ["Adventure"],
        "text": BY_NAME[BOFUR]["card_faces"][1]["oracle_text"],
        "spell": {"targets": "targetArtifactOrCreatureYouControl", "effects": [
            {"node": "grantKeyword", "keywords": ["hexproof", "indestructible"], "duration": "untilEndOfTurn",
             "target": CARE_TARGET}]}}


def test_gloin_compiles_to_the_readme_shape():
    card, residue = _compile(BY_NAME[GLOIN])
    assert residue == []
    assert (card["name"], card["manaCost"], card["power"], card["toughness"]) == ("Glóin the Mighty", "{3}{R}", 4, 3)
    assert card["abilities"] == [{
        "kind": "triggered", "trigger": {"on": "firstMainPhase", "source": {"controller": "you", "of": "any"}},
        "effects": [{"node": "addMana", "color": "R", "amount": 2, "target": YOU}]}]
    assert card["adventure"]["types"] == ["Sorcery"]
    assert card["adventure"]["spell"] == {"targets": "none", "effects": [
        {"node": "damage", "amount": 1,
         "target": {"controller": "opponent", "mode": "each", "of": "permanent", "types": ["Creature"]}}]}


@pytest.mark.parametrize("name", [BOFUR, GLOIN])
def test_real_adventurers_pass_the_compiler_oracle(name):
    rec = judge_card(name, BY_NAME[name], ManifestOracle(MANIFEST), SCHEMA, ORACLE_STAMP, False, MANIFEST)
    assert (rec["compilerVerdict"], rec["residue"]) == ("supported", [])


@pytest.mark.parametrize("name", [BOFUR, GLOIN])
def test_adventure_reminder_sentence_is_never_residue(name):
    assert "(Then exile this card." in BY_NAME[name]["card_faces"][1]["oracle_text"]
    assert not any("exile this card" in r.lower() for r in _compile(BY_NAME[name])[1])


def _with_face(name, i, **over):
    scry = copy.deepcopy(BY_NAME[name])
    scry["card_faces"][i].update(over)
    return scry


@pytest.mark.parametrize("face", [0, 1])
def test_residue_in_either_half_rejects_the_whole_card(face):
    text = BY_NAME[BOFUR]["card_faces"][face]["oracle_text"] + "\nFrobnicate."
    card, residue = _compile(_with_face(BOFUR, face, oracle_text=text))
    assert card is None and residue == ["Frobnicate."]


@pytest.mark.parametrize("face,over", [
    (1, {"oracle_text": "Flying"}),                                   # a keyword is not a spell body
    (1, {"oracle_text": ""}),                                         # no spell at all
    (1, {"type_line": "Instant"}),                                    # not subtype Adventure
    (1, {"type_line": "Creature — Adventure"}),
    (0, {"type_line": "Sorcery"}),                                    # normal half must be a nonland permanent
    (0, {"type_line": "Land"}),
    (0, {"oracle_text": "You gain 2 life."}),                         # a spell sentence on the permanent half
])
def test_adventure_halves_of_the_wrong_kind_are_rejected(face, over):
    card, residue = _compile(_with_face(BOFUR, face, **over))
    assert card is None and residue


def test_adventure_is_not_emitted_before_0_13():
    card, residue = _compile(BY_NAME[BOFUR], "0.12")
    assert card is None and residue == ["layout 'adventure' not implemented (multi-face card)"]


def test_other_multi_face_layouts_stay_rejected():
    scry = copy.deepcopy(BY_NAME[BOFUR])
    scry["layout"] = "split"
    assert _compile(scry) == (None, ["layout 'split' not implemented (multi-face card)"])


# --- the three slice G shapes: over-match guards ------------------------------------------------------

@pytest.mark.parametrize("text", [
    "Target creature gains hexproof until end of turn.",
    "Target creature you control gains hexproof until end of turn.",
    "Target artifact or creature gains hexproof until end of turn.",
    "Target artifact, creature, or enchantment you control gains hexproof until end of turn.",
    "Target artifact or creature you control gains hexproof.",
    "Target artifact or creature you control gains protection from red until end of turn.",
    "Target artifact or creature you control gains hexproof and protection from red until end of turn.",
    "Target artifact or creature you control gains hexproof and hexproof until end of turn.",
    "~ deals 1 damage to each creature.",
    "~ deals 1 damage to each creature you control.",
    "~ deals 1 damage to each creature and each planeswalker your opponents control.",
    "~ deals 0 damage to each creature your opponents control.",
    "At the beginning of each main phase, add {R}{R}.",
    "At the beginning of your precombat main phase, add {R}{R}.",
    "At the beginning of your second main phase, add {R}{R}.",
    "At the beginning of each player's first main phase, add {R}{R}.",
    "At the beginning of your first main phase, add {R}{G}.",
    "At the beginning of your first main phase, add {R} or {G}.",
    "At the beginning of your first main phase, you may add {R}{R}.",
])
def test_slice_g_shapes_do_not_over_match(text):
    abilities, spell, _modes, residue, _missing = parse_text(text, ORACLE_STAMP)
    assert (abilities, spell, residue) == ([], None, [text])


@pytest.mark.parametrize("text", [
    "Target artifact or creature you control gains hexproof and indestructible until end of turn.",
    "~ deals 1 damage to each creature your opponents control.",
    "At the beginning of your first main phase, add {R}{R}.",
])
def test_slice_g_shapes_need_a_0_14_stamp(text):
    assert parse_text(text, "0.13")[3] == [text]
    assert parse_text(text, "0.14")[3] == []
