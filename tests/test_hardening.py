"""Hardening guards (audit #8, #9, #11, #14). Each test fails if its guard is removed."""

from mtg_compiler.version import ENGINE_VERSION
import inspect
import json
import sys
from pathlib import Path

import pytest

from mtg_compiler import pipeline
from mtg_compiler.pipeline import IdCollisionError, slug_id, write_outputs

ROOT = Path(__file__).resolve().parents[1]


def _run(*cards):
    """A minimal run: cards = (oracleId, id, status)."""
    results = [{"oracleId": o, "name": o, "status": s, "reasons": [],
                "card": {"id": i, "name": o}} for o, i, s in cards]
    return {"results": results, "coverage": {"schemaVersion": "0.5"},
            "missing_ranking": []}


def _quiet(monkeypatch):
    # write_outputs also renders reports; give it the minimal coverage shape.
    monkeypatch.setattr(pipeline, "render_report", lambda *a, **k: "r\n")
    monkeypatch.setattr(pipeline, "render_missing_report", lambda *a, **k: "m\n")


def test_slug_id_folds_accents_but_stays_lossy_elsewhere():
    assert slug_id("Glóin") == "gloin"
    assert slug_id("Lim-Dûl's Vault") == "lim_dul_s_vault"
    assert slug_id("Fi\ufb01") == "fifi"  # NFKD expands compatibility ligatures
    # NFKD leaves Æ/Œ alone, so an explicit fold table handles them.
    assert slug_id("Æther Vial") == "aether_vial"
    assert slug_id("Lim-Dûl's Æther") == "lim_dul_s_aether"
    assert slug_id("Cœur") == "coeur" and slug_id("Œ") == "oe" and slug_id("æ") == "ae"
    assert slug_id("Gl in") == slug_id("Gl-in") == "gl_in"  # still lossy: collisions must be caught


def test_id_collision_fails_before_anything_is_written(tmp_path, monkeypatch):
    _quiet(monkeypatch)
    run = _run(("oid-1", "gl_in", "compiled"), ("oid-2", "gl_in", "compiled"))
    with pytest.raises(IdCollisionError, match="gl_in"):
        write_outputs(run, tmp_path)
    assert not (tmp_path / "cards").exists() and not (tmp_path / "index.json").exists()


def test_same_card_twice_is_not_a_collision(tmp_path, monkeypatch):
    _quiet(monkeypatch)
    write_outputs(_run(("oid-1", "a", "compiled"), ("oid-1", "a", "compiled")), tmp_path)
    assert (tmp_path / "cards" / "a.json").exists()


def test_stale_card_files_are_removed(tmp_path, monkeypatch):
    _quiet(monkeypatch)
    write_outputs(_run(("o1", "keep", "compiled"), ("o2", "gone", "compiled")), tmp_path)
    assert (tmp_path / "cards" / "gone.json").exists()
    write_outputs(_run(("o1", "keep", "compiled")), tmp_path)
    assert sorted(p.name for p in (tmp_path / "cards").glob("*.json")) == ["keep.json"]


def test_cli_collision_exits_1_and_writes_nothing(tmp_path, capsys):
    from mtg_compiler.cli import main
    base = {"layout": "normal", "set": "tst", "set_type": "expansion", "games": ["paper"],
            "type_line": "Basic Land — Plains", "oracle_text": "{T}: Add {W}.",
            "mana_cost": "", "color_identity": ["W"]}
    bulk = tmp_path / "bulk.json"
    bulk.write_text(json.dumps({"data": [
        {**base, "oracle_id": "a-1", "name": "Gl-in"},
        {**base, "oracle_id": "a-2", "name": "Gl in"}]}), encoding="utf-8")
    out = tmp_path / "out"
    rc = main(["compile", "--bulk", str(bulk), "--schema", str(ROOT / "schema" / "card-dsl.v0.5.json"),
               "--capabilities", str(ROOT / f"capabilities-{ENGINE_VERSION}.json"), "--out", str(out)])
    assert rc == 1
    assert "gl_in" in capsys.readouterr().err
    assert not out.exists()


def test_ci_fails_on_untracked_or_modified_output():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "git diff --exit-code output/" in ci
    assert "git status --porcelain output/" in ci


# --- small code guards ----------------------------------------------------

def test_schema_version_for_raises_without_a_version():
    from mtg_compiler.version import schema_version_for
    for schema in ({}, {"$defs": {}}, {"title": "no version here"}):
        with pytest.raises(ValueError):
            schema_version_for(schema)
    assert schema_version_for({"$id": "https://x/card-dsl.v0.5.json"}) == "0.5"


def test_finalise_has_no_default_dsl():
    sig = inspect.signature(pipeline._finalise)
    assert sig.parameters["dsl"].default is inspect.Parameter.empty


def test_validator_fails_loudly_without_jsonschema(monkeypatch):
    from mtg_compiler.validate import validate_against_schema
    monkeypatch.setitem(sys.modules, "jsonschema", None)  # import raises ImportError
    file = {"schemaVersion": "0.5", "cards": []}
    with pytest.raises(RuntimeError, match="jsonschema"):
        validate_against_schema(file, {})
    assert validate_against_schema(file, {}, allow_fallback=True) == []


def test_one_parse_per_card(monkeypatch):
    import json as _json
    import mtg_compiler.patterns as patterns
    calls = []
    real = patterns.parse_text

    def counting(text, dsl, *a, **k):
        calls.append(text)
        return real(text, dsl, *a, **k)
    monkeypatch.setattr(patterns, "parse_text", counting)
    schema = _json.loads((ROOT / "schema" / "card-dsl.v0.5.json").read_text(encoding="utf-8"))
    card = {"oracle_id": "d-1", "name": "Divination", "mana_cost": "{2}{U}",
            "type_line": "Sorcery", "oracle_text": "Draw two cards.",
            "color_identity": ["U"], "layout": "normal", "set": "tst",
            "set_type": "expansion", "games": ["paper"]}
    pipeline.compile_one(card, schema, None)
    assert len(calls) == 1


def test_requirements_pin_jsonschema_exactly():
    import re
    req = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert re.search(r"^jsonschema==\d+\.\d+\.\d+$", req, re.M)
    assert not (ROOT / "VENDORED-engine-0.2.16.sha256").exists()


def test_unknown_layout_is_named_not_guessed():
    import json as _json
    schema = _json.loads((ROOT / "schema" / "card-dsl.v0.5.json").read_text(encoding="utf-8"))
    caps = _json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
    faces = [{"name": "A", "mana_cost": "{R}", "type_line": "Creature — Dwarf",
              "oracle_text": "Haste", "power": "1", "toughness": "1"},
             {"name": "B", "mana_cost": "{W}", "type_line": "Sorcery", "oracle_text": "Draw a card."}]
    card = {"oracle_id": "p-1", "name": "A // B", "layout": "prepare", "card_faces": faces,
            "type_line": "Creature — Dwarf", "mana_cost": "{R} // {W}", "oracle_text": "",
            "color_identity": ["R"], "set": "tst", "set_type": "expansion", "games": ["paper"]}
    r = pipeline.compile_one(card, schema, caps)
    assert r["status"] == "unparseable" and r["card"] is None
    assert "unknown layout 'prepare'" in r["reasons"][0]
    assert r["missing"][0]["construct"] == "layout_prepare"
    # a known layout is unaffected
    assert pipeline.compile_one({**card, "layout": "adventure"}, schema, caps)["status"] != "unparseable"
