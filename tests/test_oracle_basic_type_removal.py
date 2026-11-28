"""Engine 0.3.15 slice H1 (schema/COMPILER_README.md): a `changeTypes` that removes a basic land type is
unsupported (CR 305.7's "set" form isn't implemented). The vendored reference oracle did not change in this
pack; the rule is the README's, and the 0.3.15 checker enforces it."""

import copy
import json
from pathlib import Path

import pytest

from conftest import require_checker_or_skip
from mtg_compiler.oracle_v06 import ManifestOracle, schema_first_verdicts
from mtg_compiler.version import ENGINE_VERSION

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.15.json").read_text(encoding="utf-8"))


def _doc(subtype: str) -> dict:
    ability = {"kind": "static", "static": "changeTypes", "duration": "whileSourceRemains",
               "affected": {"mode": "each", "of": "permanent", "controller": "you", "types": ["Creature"]},
               "removeSubtypes": [subtype]}
    card = {"id": "probe", "oracleId": "probe", "name": "Probe", "manaCost": "{1}",
            "types": ["Enchantment"], "colorIdentity": [], "abilities": [ability]}
    return {"schemaVersion": "0.15", "cards": [card]}


def _verdict(manifest: dict, subtype: str):
    valid, verdicts = schema_first_verdicts(ManifestOracle(manifest), _doc(subtype), SCHEMA)
    assert valid
    return verdicts[0]


@pytest.mark.parametrize("subtype", sorted(MANIFEST["v06"]["intrinsicLandMana"]["basicLandTypes"]))
def test_removing_a_basic_land_type_is_unimplemented(subtype):
    v = _verdict(MANIFEST, subtype)
    assert (v.supported, v.cause) == (False, "Unimplemented")


def test_removing_another_subtype_stays_supported():
    assert _verdict(MANIFEST, "Goblin").supported


def test_the_rejection_comes_from_the_manifest_not_the_engine_version():
    older = copy.deepcopy(MANIFEST)
    del older["v06"]["intrinsicLandMana"]
    assert _verdict(older, "Plains").supported


@pytest.mark.parametrize("subtype,status", [("Plains", "unsupported"), ("Goblin", "pass")])
def test_the_checker_agrees(subtype, status, tmp_path):
    require_checker_or_skip()
    from mtg_compiler.engine_checkcard import run_checker
    path = tmp_path / "c.json"
    path.write_text(json.dumps(_doc(subtype)), encoding="utf-8")
    assert run_checker(path).status == status
