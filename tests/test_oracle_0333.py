"""Engine 0.3.33's type sets (ruling 5875a72-repin-0.3.33, The re-pin item 3): a type line loads when every
card type on it is in `v06.cardTypeSets.combinable`, or it is exactly one type from `alone` (CR 300.2). Read
from the manifest, never from a list of our own (C3)."""

import copy
import json
from pathlib import Path

import pytest

from mtg_compiler.oracle_v06 import ManifestOracle
from mtg_compiler.version import ENGINE_VERSION

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MANIFEST)


def _card(types, creature=None):
    c = {"id": "p", "oracleId": "o-p", "name": "P", "types": types}
    if creature if creature is not None else "Creature" in types:
        c["power"], c["toughness"] = 1, 1
    return c


def test_the_pinned_manifest_declares_the_table():
    sets = MANIFEST["v06"]["cardTypeSets"]
    assert sets["combinable"] == ["Artifact", "Creature", "Enchantment", "Land"]
    assert sets["alone"] == ["Instant", "Sorcery"]


@pytest.mark.parametrize("types", [
    ["Artifact", "Land"], ["Enchantment", "Creature"], ["Artifact", "Creature"], ["Land", "Creature"],
    ["Artifact", "Enchantment"], ["Artifact", "Artifact"], ["Instant"], ["Sorcery"], ["Land"],
])
def test_combinable_sets_and_a_lone_type_load(types):
    r = ORACLE.check(_card(types))
    assert r.supported, r


@pytest.mark.parametrize("types,named", [
    (["Artifact", "Instant"], "Instant"), (["Sorcery", "Creature"], "Sorcery"), (["Instant", "Sorcery"], "Instant"),
])
def test_an_alone_type_with_another_is_refused_by_name(types, named):
    r = ORACLE.check(_card(types))
    assert list(r.causes) == ["Unimplemented"]
    assert any(repr(named) in d and "alone" in d for d in r.details), r.details


@pytest.mark.parametrize("types", [["Kindred", "Instant"], ["Planeswalker"], ["Battle"]])
def test_a_type_outside_the_table_is_refused_by_name(types):
    r = ORACLE.check(_card(types))
    assert not r.supported
    bad = next(t for t in types if t not in MANIFEST["cardTypes"])
    assert any(repr(bad) in d for d in r.details), r.details


def test_a_cardtypes_entry_outside_both_lists_does_not_combine():
    m = copy.deepcopy(MANIFEST)
    m["cardTypes"].append("Planeswalker")
    r = ManifestOracle(m).check(_card(["Artifact", "Planeswalker"]))
    assert list(r.causes) == ["Unimplemented"]
    assert any("'Planeswalker'" in d and "combinable" in d for d in r.details), r.details


def test_a_manifest_without_the_table_keeps_one_type_only():
    m = copy.deepcopy(MANIFEST)
    del m["v06"]["cardTypeSets"]
    old = ManifestOracle(m)
    assert old.check(_card(["Land"])).supported
    r = old.check(_card(["Artifact", "Land"]))
    assert list(r.causes) == ["Unimplemented"]
