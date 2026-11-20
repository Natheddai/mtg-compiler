"""C4/C8 audit: every branch a pattern regex accepts must be consumed by its builder."""
from mtg_compiler.version import ENGINE_VERSION
import json
from pathlib import Path

import pytest

from mtg_compiler import patterns
from mtg_compiler.pipeline import compile_one
from mtg_compiler.patterns import match_pattern
from mtg_compiler.render import roundtrip_diff

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.5.json").read_text(encoding="utf-8"))
CAPS = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
MV = "Exile target creature with mana value 3 or less."


def _card(text, type_line="Instant", name="Audit Probe"):
    return {"oracle_id": "audit-" + name.lower().replace(" ", "-"), "name": name, "mana_cost": "{2}{W}",
            "type_line": type_line, "oracle_text": text, "color_identity": ["W"], "layout": "normal",
            "set": "tst", "set_type": "expansion", "games": ["paper"]}


def _status(text, **kw):
    return compile_one(_card(text, **kw), SCHEMA, CAPS)


@pytest.mark.parametrize("text", [MV, "Return target creature with mana value 3 or less.",
                                  "Exile target creature to its owner's hand."])
def test_p021_rejects_clauses_it_cannot_carry(text):
    assert _status(text)["status"] == "unparseable"


def test_p021_still_matches_bounce():
    assert _status("Return target creature to its owner's hand.")["card"]["spell"]["effects"][0]["destination"] == "hand"


@pytest.mark.parametrize("text", ["Create a 1/1 Goblin creature token with haste.",
                                  "Create a 1/1 Goblin creature token with flying and haste.",
                                  "Create a 1/1 Goblin creature token with vigilance."])
def test_p019_rejects_unconsumed_keywords(text):
    assert _status(text, type_line="Sorcery")["status"] == "unparseable"


def test_p019_flying_still_compiles():
    c = _status("Create a 1/1 Goblin creature token with flying.", type_line="Sorcery")["card"]
    assert c["spell"]["effects"][0]["keywords"] == ["flying"]
