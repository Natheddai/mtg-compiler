"""Blocker-template grouping (measurement only; no patterns)."""
import json
from pathlib import Path
from types import SimpleNamespace

from mtg_compiler.corpus import CLASSES, build_templates, render_templates_md, sentences_of, template_of


def test_template_normalisation():
    assert template_of("Dáin, Lord of the Iron Hills deals 3 damage.", "Dáin, Lord of the Iron Hills") == "CARDNAME deals N damage"
    assert template_of("Dáin deals 3 damage.", "Dáin, Lord of the Iron Hills") == "CARDNAME deals N damage"
    assert template_of("~ gets +2/+2.", "Foo") == "CARDNAME gets +N/+N"
    assert template_of("{2}{R}, {T}: Add {G}. (Reminder text.)", "Foo") == "{M}{M}, {T}: add {M}"
    assert template_of("Flying, haste", "Foo") == "flying, haste"
    assert template_of("Equip {X}", "Foo") == "equip {X}"


def test_residue_lines_are_split_and_layout_fallback():
    assert sentences_of({"residue": ["Haste\nAs long as x."]}) == ["Haste", "As long as x."]
    assert sentences_of({"residue": [], "missing": [{"construct": "layout_prepare", "oraclePhrase": "p"}]}) == ["[layout_prepare] p"]


def _run(*cards):
    return {"results": [{"name": n, "status": "unparseable", "residue": r, "missing": []} for n, r in cards]}


def test_counts_distinct_cards_and_only_blocker():
    decks = [SimpleNamespace(slug="d", names=["A", "B", "C", "Plains"])]
    run = _run(("A", ["Scry 1."]), ("B", ["Scry 2.", "Haste"]), ("C", ["Scry 3.", "Scry 3."]))
    run["results"].append({"name": "Plains", "status": "compiled"})
    t = build_templates(run, decks, {"scry n": {"class": "schema", "note": "n"}})
    top = t["rows"][0]
    assert (top["template"], top["cards"], top["onlyBlockerFor"], top["class"]) == ("scry N", 3, 2, "?")  # key is the template, not the sentence
    t = build_templates(run, decks, {"scry N": {"class": "schema", "note": "n"}})
    assert t["rows"][0]["class"] == "schema"
    assert "| 1 | `scry N` | 3 | 2 | 1 |" in render_templates_md(t)


def test_committed_classes_are_valid():
    data = json.loads((Path(__file__).parent.parent / "data" / "blocker_classes.json").read_text(encoding="utf-8"))
    assert data and all(v["class"] in CLASSES and v["note"] for v in data.values())
    md = (Path(__file__).parent.parent / "output" / "corpus" / "own" / "templates.md").read_text(encoding="utf-8")
    assert all(f"`{k}`" in md for k in data)  # every classified key is a row of the committed table
