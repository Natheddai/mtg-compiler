"""Ruling 2026-11-27-2b10b4d item 2 (lifts O-10): engine 0.3.15 derives a basic-typed land's mana from its
land types (CR 305.6; manifest `v06.intrinsicLandMana`). The compiler still strips the reminder text and
emits no ability for it. Real oracle text from data/oracle/corpus-oracle.json."""

import copy
import json
import sys
from pathlib import Path

import pytest

from conftest import require_checker_or_skip
from mtg_compiler.oracle_v06 import ManifestOracle
from mtg_compiler.version import ENGINE_VERSION

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from deck_report import compile_card, judge_card  # noqa: E402


def _load(path: str):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


MANIFEST = _load(f"capabilities-{ENGINE_VERSION}.json")
SCHEMA = _load("schema/card-dsl.v0.16.json")
_DOC = _load("data/oracle/corpus-oracle.json")
BY_NAME = {c["name"]: c for c in (_DOC.get("data", _DOC) if isinstance(_DOC, dict) else _DOC)}

LANDS = ["Plateau", "Radiant Summit", "Cinder Glade", "Mountain"]
LOST = "stripped reminder text has a {T}: ability and no basic land type gives it"

OLDER = copy.deepcopy(MANIFEST)
del OLDER["v06"]["intrinsicLandMana"]


def _no_mana_ability(card: dict) -> bool:
    return "addMana" not in json.dumps(card.get("abilities", []))


@pytest.mark.parametrize("name", LANDS)
def test_a_basic_typed_land_compiles_without_a_mana_ability(name):
    card, residue = compile_card(BY_NAME[name], "0.16", MANIFEST)
    assert residue == [] and card is not None
    assert _no_mana_ability(card)  # never the stripped reminder text (CR 305.7)


@pytest.mark.parametrize("name", LANDS)
def test_the_checker_passes_it_and_taps_for_mana(name):
    require_checker_or_skip()
    rec = judge_card(name, BY_NAME[name], ManifestOracle(MANIFEST), SCHEMA, "0.16", True, MANIFEST)
    assert rec["fullySupported"], rec
    assert "mana: " in rec["checkerReport"]["results"][0]["reason"]


@pytest.mark.parametrize("manifest", [OLDER, None], ids=["older-manifest", "no-manifest"])
def test_without_the_manifest_declaration_the_land_stays_blocked(manifest):
    card, residue = compile_card(BY_NAME["Plateau"], "0.16", manifest)
    assert card is None and "needs intrinsic mana, CR 305.6" in residue


def test_a_basic_type_the_manifest_does_not_list_stays_blocked():
    partial = copy.deepcopy(MANIFEST)
    del partial["v06"]["intrinsicLandMana"]["basicLandTypes"]["Plains"]
    card, residue = compile_card(BY_NAME["Plateau"], "0.16", partial)
    assert card is None and "needs intrinsic mana, CR 305.6" in residue


# Made-up card: no real card in either oracle file has this shape.
NO_TYPE = {"oracle_id": "t-notype", "name": "Typeless Land", "mana_cost": "", "type_line": "Land",
           "oracle_text": "({T}: Add {C}.)", "color_identity": [], "layout": "normal",
           "set": "tst", "set_type": "expansion", "games": ["paper"]}


def test_reminder_mana_on_a_land_without_a_basic_type_stays_unsupported():
    card, residue = compile_card(NO_TYPE, "0.16", MANIFEST)
    assert card is None and LOST in residue


def test_a_quoted_ability_inside_reminder_text_is_not_a_loss():
    # A token's reminder text quotes the token's ability, not the land's.
    text = '{T}: Add {C}.\n(A Powerstone has "{T}: Add {C}.")'
    card, residue = compile_card(dict(NO_TYPE, oracle_text=text), "0.16", MANIFEST)
    assert residue == [] and card is not None
