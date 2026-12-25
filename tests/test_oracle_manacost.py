"""O-14 (ruling COMPILER-2026-11-27-b0e43da item 3b): a card's own `manaCost` must match the manifest's
`v06.manaPattern`. The engine's loader rejects hybrid and Phyrexian symbols ("Unknown mana symbol"); the
reference C# applies the pattern only to mana slots, so the oracle reads it for the card too (C3)."""

import copy
import gzip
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

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.46.json").read_text(encoding="utf-8"))
SCHEMA_26 = json.loads((ROOT / "schema" / "card-dsl.v0.26.json").read_text(encoding="utf-8"))
SCHEMA_27 = json.loads((ROOT / "schema" / "card-dsl.v0.27.json").read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MANIFEST)
NAMES = {"Slippery Bogle", "Gut Shot", "Boros Recruit", "Grizzly Bears", "Plains", "Sol Ring"}


@pytest.fixture(scope="module")
def cards():
    out = {}
    with gzip.open(ROOT / "data" / "oracle" / "oracle-cards-20261127.jsonl.gz", "rt", encoding="utf-8") as f:
        for line in f:
            c = json.loads(line)
            if c["name"] in NAMES:
                out[c["name"]] = c
    return out






@pytest.mark.parametrize("name,cost", [("Slippery Bogle", "{G/U}"), ("Boros Recruit", "{R/W}")])
def test_a_hybrid_cost_is_supported_from_dsl_0_27_and_named_before(cards, name, cost):
    """Engine 0.3.38 (manifest `manaPatternHybrid`, since 0.27): hybrid reads; before its `since` the symbol is named
    (`manaSymbolUnknown`), never a crash (O-45)."""
    assert cards[name]["mana_cost"] == cost
    rec = judge_card(name, cards[name], ORACLE, SCHEMA, "0.46", False, MANIFEST)
    assert rec["compilerVerdict"] == "supported", rec
    rec = judge_card(name, cards[name], ORACLE, SCHEMA_26, "0.26", False, MANIFEST)
    assert rec["compilerVerdict"] == "unsupported" and rec["compilerReason"] == "Unimplemented", rec


def test_a_phyrexian_cost_is_supported_from_dsl_0_28_and_named_before(cards):
    """Engine 0.3.42 (manifest `manaPatternPhyrexian`, since 0.28, `where` manaCost and attackCost.cost; 107.4f): a card's
    own Phyrexian cost reads; before its `since` the symbol is named (`manaSymbolUnknown`)."""
    assert cards["Gut Shot"]["mana_cost"] == "{R/P}"
    rec = judge_card("Gut Shot", cards["Gut Shot"], ORACLE, SCHEMA, "0.46", False, MANIFEST)
    assert rec["compilerVerdict"] == "supported", rec
    rec = judge_card("Gut Shot", cards["Gut Shot"], ORACLE, SCHEMA_27, "0.27", False, MANIFEST)
    assert rec["compilerVerdict"] == "unsupported" and rec["compilerReason"] == MANIFEST["v06"]["manaSymbolUnknown"], rec


def test_a_phyrexian_symbol_outside_the_listed_places_is_named():
    """`manaPatternPhyrexian.where` lists the places; an activation's mana cost is not one of them."""
    card = {"id": "p", "oracleId": "o-p", "name": "P", "types": ["Artifact"], "manaCost": "{1}",
            "abilities": [{"kind": "activated", "costs": [{"cost": "mana", "amount": "{W/P}"}],
                           "effects": [{"node": "draw", "count": 1, "target": {"of": "player", "controller": "you"}}]}]}
    r = ORACLE.check(card, "0.46")
    assert (r.supported, r.cause) == (False, MANIFEST["v06"]["manaSymbolUnknown"])
    assert ORACLE.check(dict(card, abilities=[]), "0.46").supported
    narrow = copy.deepcopy(MANIFEST)
    narrow["v06"]["manaPatternPhyrexian"]["where"] = ["attackCost.cost"]
    assert not ManifestOracle(narrow).check(dict(card, manaCost="{W/P}", abilities=[]), "0.46").supported


@pytest.mark.parametrize("name", ["Grizzly Bears", "Plains", "Sol Ring"])
def test_ordinary_and_absent_costs_are_unchanged(cards, name):
    rec = judge_card(name, cards[name], ORACLE, SCHEMA, "0.46", False, MANIFEST)
    assert rec["compilerVerdict"] == "supported", rec


def test_the_pattern_is_read_from_the_manifest_not_named_here(cards):
    """A manifest without `manaPattern` makes the check a no-op (every manifest key is, when absent)."""
    older = copy.deepcopy(MANIFEST)
    del older["v06"]["manaPattern"]
    rec = judge_card("Gut Shot", cards["Gut Shot"], ManifestOracle(older), SCHEMA, "0.46", False, older)
    assert rec["compilerVerdict"] == "supported"
    looser = copy.deepcopy(MANIFEST)
    looser["v06"]["manaPattern"] = r"^(\{([0-9]+|[WUBRGC]|[WUBRG]/[WUBRGP])\})+$"
    rec = judge_card("Gut Shot", cards["Gut Shot"], ManifestOracle(looser), SCHEMA, "0.46", False, looser)
    assert rec["compilerVerdict"] == "supported"


def test_the_engine_agrees_the_rejected_cost_does_not_load(cards):
    """The checker is the reason for the check: with the oracle's verdict bypassed, the loader refuses it."""
    require_checker_or_skip()
    older = copy.deepcopy(MANIFEST)
    del older["v06"]["manaPattern"]
    # 0.3.42: a Phyrexian cost loads from 0.28 (107.4f), so the rejected file is the 0.27 stamp (I13).
    rec = judge_card("Gut Shot", cards["Gut Shot"], ManifestOracle(older), SCHEMA_27, "0.27", True, older)
    assert rec["checkerVerdict"] != "pass", rec["checkerReport"]
    rec = judge_card("Gut Shot", cards["Gut Shot"], ORACLE, SCHEMA, "0.46", True, MANIFEST)
    assert rec["checkerVerdict"] == "pass", rec["checkerReport"]
    rec = judge_card("Slippery Bogle", cards["Slippery Bogle"], ORACLE, SCHEMA, "0.46", True, MANIFEST)
    assert rec["checkerVerdict"] == "pass", rec["checkerReport"]
