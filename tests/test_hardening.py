"""Hardening guards (audit #8, #9, #11, #14). Each test fails if its guard is removed."""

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


def test_slug_id_is_lossy_so_collisions_must_be_caught():
    assert slug_id("Glóin") == slug_id("Gl in") == "gl_in"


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
        {**base, "oracle_id": "a-1", "name": "Glóin"},
        {**base, "oracle_id": "a-2", "name": "Gl in"}]}), encoding="utf-8")
    out = tmp_path / "out"
    rc = main(["compile", "--bulk", str(bulk), "--schema", str(ROOT / "schema" / "card-dsl.v0.5.json"),
               "--capabilities", str(ROOT / "capabilities-0.2.18.json"), "--out", str(out)])
    assert rc == 1
    assert "gl_in" in capsys.readouterr().err
    assert not out.exists()


def test_ci_fails_on_untracked_or_modified_output():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "git diff --exit-code output/" in ci
    assert "git status --porcelain output/" in ci
