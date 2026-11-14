"""Round-trip: a dropped number or restriction phrase blocks the card (C4)."""
import json
from pathlib import Path

from mtg_compiler import patterns
from mtg_compiler.pipeline import compile_one
from mtg_compiler.render import roundtrip_diff

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.5.json").read_text(encoding="utf-8"))
CAPS = json.loads((ROOT / "capabilities-0.2.18.json").read_text(encoding="utf-8"))
MV = "Exile target creature with mana value 3 or less."


def _status(text, type_line="Instant"):
    return compile_one({"oracle_id": "rt-probe", "name": "Audit Probe", "mana_cost": "{2}{W}", "type_line": type_line,
                        "oracle_text": text, "color_identity": ["W"], "layout": "normal", "set": "tst",
                        "set_type": "expansion", "games": ["paper"]}, SCHEMA, CAPS)


def test_roundtrip_flags_a_dropped_restriction():
    dropped = {"name": "X", "spell": {"targets": "targetCreature", "effects": [
        {"node": "moveZone", "target": "targetCreature", "destination": "exile"}]}}
    rt = roundtrip_diff(MV, dropped)
    assert rt["hard"] and "3" in rt["detail"]
    assert not roundtrip_diff("Exile target creature.", dropped)["hard"]
    # number words are not a divergence
    assert not roundtrip_diff("Draw two cards.", {"name": "X", "spell": {"effects": [
        {"node": "draw", "target": "you", "count": 2}]}})["hard"]


def test_reintroduced_p021_bug_is_rejected_by_roundtrip(monkeypatch):
    old = r"^(Return|Exile) target creature (to its owner's hand|with mana value \d+ or less)\.$"
    pat = next(p for p in patterns.PATTERNS if p["id"] == "P021_movezone")
    monkeypatch.setitem(pat, "regex", old)
    r = _status(MV)
    assert r["status"] == "failed-validation" and r["card"] is None
    assert r["reasons"][0].startswith("round-trip:")
