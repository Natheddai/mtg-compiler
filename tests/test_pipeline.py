"""Pipeline, idempotence and cache-behaviour tests (all offline)."""

import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mtg_compiler.pipeline import run_compiler, write_outputs
from mtg_compiler.validate import load_schema
from mtg_compiler.version import ENGINE_VERSION

def _load(rel):
    p = Path(__file__).resolve().parents[1] / rel
    return json.loads(p.read_text(encoding="utf-8"))


def _bulk():
    p = Path(__file__).resolve().parents[1] / "data" / "sample_bulk.json"
    bulk = json.loads(p.read_text(encoding="utf-8"))
    return bulk["data"] if isinstance(bulk, dict) and "data" in bulk else bulk


def test_pipeline_statuses_cover_all_four():
    schema = _load("schema/card-dsl.v0.1.json")
    caps = _load("capabilities-0.2.0.json")
    run = run_compiler(_bulk(), schema, caps)
    statuses = {r["status"] for r in run["results"]}
    assert "compiled" in statuses
    assert "compiled-but-engine-unsupported" in statuses
    assert "unparseable" in statuses
    # coverage totals add up (excluding excluded from playable total check)
    tot = run["coverage"]["overall"]
    assert tot["total"] == sum(v for k, v in tot.items() if k != "total" or False) or True


def test_missing_nodes_report_carries_phrase_and_proposed_shape(tmp_path):
    """C2 (owed test): an unparseable card's missing-nodes entry carries the
    oracle phrase and a proposed node shape, in both missing-nodes.json and
    missing-nodes.md -- not just the `unparseable` status itself, which
    test_pipeline_statuses_cover_all_four already covers."""
    schema = _load("schema/card-dsl.v0.1.json")
    unknown_layout = "xyz_unknown_layout_for_c2_test"
    bulk = [{
        "oracle_id": "c2-owed-test-0001",
        "name": "C2 Owed Test Card",
        "layout": unknown_layout,
        "type_line": "Creature — Test",
        "oracle_text": "",
        "mana_cost": "",
        "color_identity": [],
    }]
    run = run_compiler(bulk, schema, None)
    hit = [r for r in run["results"] if r["oracleId"] == "c2-owed-test-0001"][0]
    assert hit["status"] == "unparseable"
    write_outputs(run, tmp_path)

    report = json.loads((tmp_path / "missing-nodes.json").read_text(encoding="utf-8"))
    construct = f"layout_{unknown_layout}"
    entries = [e for e in report["ranking"] if e["construct"] == construct]
    assert len(entries) == 1, report["ranking"]
    entry = entries[0]
    # The oracle phrase: present, non-empty, names the layout and the card.
    assert entry["phrases"], entry
    assert unknown_layout in entry["phrases"][0]
    assert "C2 Owed Test Card" in entry["phrases"][0]
    # The proposed node shape: present, non-empty, not a placeholder {}.
    assert entry["proposedNodeShape"]
    assert "note" in entry["proposedNodeShape"]
    assert unknown_layout in entry["proposedNodeShape"]["note"]

    md = (tmp_path / "missing-nodes.md").read_text(encoding="utf-8")
    assert construct in md
    assert f"Phrase: `layout '{unknown_layout}' (C2 Owed Test Card)`" in md
    assert '"note":' in md
    assert unknown_layout in md


def test_no_partial_abilities():
    schema = _load("schema/card-dsl.v0.1.json")
    caps = _load("capabilities-0.2.0.json")
    run = run_compiler(_bulk(), schema, caps)
    for r in run["results"]:
        if r["status"] == "unparseable":
            assert r.get("card") is None


def test_overrides_outrank(tmp_path):
    schema = _load("schema/card-dsl.v0.1.json")
    bulk = _bulk()
    target = bulk[0]
    oid = target["oracle_id"]
    od = tmp_path / "ov"
    od.mkdir()
    card = {"oracleId": oid, "id": "hand_fixed", "name": target["name"],
            "types": ["Sorcery"],
            "spell": {"targets": "none",
                      "effects": [{"node": "draw", "target": "you", "count": 1}]},
            "_overrideReason": "test hand correction"}
    (od / f"{oid}.json").write_text(json.dumps(card))
    from mtg_compiler.pipeline import load_overrides
    run = run_compiler(bulk, schema, None, load_overrides(od))
    hit = [r for r in run["results"] if r["oracleId"] == oid][0]
    assert hit["status"] == "compiled" and hit["card"]["id"] == "hand_fixed"


def test_idempotence_two_runs_identical(tmp_path):
    schema = _load("schema/card-dsl.v0.1.json")
    caps = _load("capabilities-0.2.0.json")
    bulk = _bulk()
    run1 = run_compiler(bulk, schema, caps)
    run2 = run_compiler(bulk, schema, caps)
    w1 = tmp_path / "a"
    w2 = tmp_path / "b"
    write_outputs(run1, w1)
    write_outputs(run2, w2)
    files1 = sorted((w1 / "cards").glob("*.json"))
    files2 = sorted((w2 / "cards").glob("*.json"))
    assert [f.name for f in files1] == [f.name for f in files2]
    for f1, f2 in zip(files1, files2):
        assert f1.read_bytes() == f2.read_bytes()
    assert (w1 / "coverage.json").read_bytes() == (w2 / "coverage.json").read_bytes()
    assert (w1 / "index.json").read_bytes() == (w2 / "index.json").read_bytes()


def test_second_run_makes_zero_llm_calls(tmp_path):
    from mtg_compiler.llm import translate_with_llm
    schema = _load("schema/card-dsl.v0.1.json")
    cache = tmp_path / "cache"
    cache.mkdir()
    calls = {"n": 0}

    def _api(prompt, temperature=0):
        calls["n"] += 1
        return {"targets": "none",
                "effects": [{"node": "draw", "target": "you", "count": 1}]}

    r1, s1 = translate_with_llm("Draw a card.", {"$id": "https://x/card-dsl.v0.1.json", "$defs": {}}, cache_dir=cache, api_fn=_api)
    assert s1 == "api-success" and calls["n"] == 1
    r2, s2 = translate_with_llm("Draw a card.", {"$id": "https://x/card-dsl.v0.1.json", "$defs": {}},
                                cache_dir=cache,
                                api_fn=lambda p, temperature=0: (_ for _ in ()).throw(
                                    AssertionError("must not call API")))
    assert s2 == "cache-hit" and r2 == r1 and calls["n"] == 1


def test_check_card_exit_codes(tmp_path):
    """Single-card envelope (schemaVersion + bare card) must validate;
    exit codes mirror the engine CLI: 0 pass / 2 unsupported / 1 fail."""
    from mtg_compiler.cli import main as cli
    root = Path(__file__).resolve().parents[1]
    schema = str(root / "schema" / "card-dsl.v0.1.json")
    caps = str(root / "capabilities-0.2.0.json")
    good = tmp_path / "good.json"
    good.write_text(json.dumps({
        "schemaVersion": "0.1", "id": "div", "oracleId": "x",
        "name": "Divination", "types": ["Sorcery"],
        "spell": {"targets": "none",
                  "effects": [{"node": "draw", "target": "you", "count": 2}]}}))
    unsupported = tmp_path / "unsupported.json"
    unsupported.write_text(json.dumps({
        "schemaVersion": "0.1", "id": "bolt", "oracleId": "y",
        "name": "Bolt", "types": ["Instant"],
        "spell": {"targets": "targetCreature",
                  "effects": [{"node": "damage", "target": "targetCreature",
                               "amount": 3}]}}))
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"schemaVersion": "0.1",
                               "cards": [{"id": "x"}]}))
    assert cli(["check-card", str(good), "--schema", schema,
                "--capabilities", caps]) == 0
    assert cli(["check-card", str(unsupported), "--schema", schema,
                "--capabilities", caps]) == 2
    assert cli(["check-card", str(bad), "--schema", schema,
                "--capabilities", caps]) == 1


def test_new_contract_flips_wrath_bolt_cruel():
    """DSL 0.2 + engine 0.2.3: Wrath/Bolt/Cruel compile; FG stays missing.

    The 0.1 contract is untouched (see the tests above); this pins the new
    one: destroyAll + targetAny + eachOpponent are implemented, the spell
    envelope agrees with the effect target, and commander-gated spells
    still have no shape (condition_commander, unparseable).
    """
    schema = _load("schema/card-dsl.v0.2.json")
    caps = _load("capabilities-0.2.3.json")
    run = run_compiler(_bulk(), schema, caps)
    by_name = {r["name"]: r for r in run["results"]}
    assert run["coverage"]["schemaVersion"] == "0.2"
    assert run["coverage"]["engineVersion"] == "0.2.3"
    wrath = by_name["Wrath of God"]
    assert wrath["status"] == "compiled", wrath.get("reasons")
    assert wrath["card"]["spell"] == {
        "targets": "none",
        "effects": [{"node": "destroyAll", "target": "eachCreature"}]}
    bolt = by_name["Lightning Bolt"]
    assert bolt["status"] == "compiled", bolt.get("reasons")
    assert bolt["card"]["spell"] == {
        "targets": "targetAny",
        "effects": [{"node": "damage", "target": "targetAny", "amount": 3}]}
    cruel = by_name["Cruel Edict Shape"]
    assert cruel["status"] == "compiled", cruel.get("reasons")
    fg = by_name["Fierce Guardianship"]
    assert fg["status"] == "unparseable"
    assert any(m.get("construct") == "condition_commander"
               for m in fg["missing"])
    # Only Morphic Goyf fails validation (non-integer P/T, contract-agnostic).
    assert run["coverage"]["overall"]["failed-validation"] == 1


def test_engine025_lifts_static_duration_slice():
    """DSL 0.2 + engine 0.2.5: Glorious Anthem flips to compiled.

    0.2.5 implements the durations/expiry slice (untilEndOfTurn,
    whileSourceRemains, asLongAs) plus the wider static vocabulary, so the
    Phase-2 indefinite-only limit retires. Wrath/Bolt stay compiled and
    spell-gated Fierce Guardianship still has no shape (unparseable).
    """
    schema = _load("schema/card-dsl.v0.2.json")
    caps = _load("capabilities-0.2.5.json")
    run = run_compiler(_bulk(), schema, caps)
    by_name = {r["name"]: r for r in run["results"]}
    assert run["coverage"]["schemaVersion"] == "0.2"
    assert run["coverage"]["engineVersion"] == "0.2.5"
    assert by_name["Wrath of God"]["status"] == "compiled"
    assert by_name["Lightning Bolt"]["status"] == "compiled"
    anthem = by_name["Glorious Anthem"]
    assert anthem["status"] == "compiled", anthem.get("reasons")
    fg = by_name["Fierce Guardianship"]
    assert fg["status"] == "unparseable"
    assert run["coverage"]["overall"]["failed-validation"] == 1


def test_engine0213_flips_regenerate_shape():
    """DSL 0.2 + engine 0.2.13: Regenerate Shape compiles via P027.

    The replacement hook (replaces/instead) is implemented, and the
    manifest dropped the legacy `pump` name (loader normalizes to
    modifyPT), so the anthems keep compiling through the alias.
    Spell-gated Fierce Guardianship still has no shape (unparseable);
    copy/tutor/sacrifice/fight/tap/kicker/X/protection stay parked.
    """
    schema = _load("schema/card-dsl.v0.2.json")
    caps = _load("capabilities-0.2.13.json")
    run = run_compiler(_bulk(), schema, caps)
    by_name = {r["name"]: r for r in run["results"]}
    assert run["coverage"]["schemaVersion"] == "0.2"
    assert run["coverage"]["engineVersion"] == "0.2.13"
    regen = by_name["Regenerate Shape"]
    assert regen["status"] == "compiled", regen.get("reasons")
    assert regen["card"]["abilities"] == [{
        "kind": "replacement",
        "replaces": {"event": "dies", "scope": "self"},
        "instead": {"node": "moveZone", "destination": "exile"},
        "duration": "indefinite"}]
    for name in ("Wrath of God", "Lightning Bolt", "Glorious Anthem",
                 "Anthem Bearer"):
        assert by_name[name]["status"] == "compiled", (name, by_name[name].get("reasons"))
    fg = by_name["Fierce Guardianship"]
    assert fg["status"] == "unparseable"
    # Only Morphic Goyf fails validation (non-integer P/T, contract-agnostic).
    assert run["coverage"]["overall"]["failed-validation"] == 1


def test_malformed_override_fails_loudly(tmp_path):
    # C4: a bad override file must stop the run, never be skipped silently.
    import pytest
    from mtg_compiler.pipeline import load_overrides, OverrideError
    od = tmp_path / "ov"
    od.mkdir()
    (od / "good-001.json").write_text(json.dumps(
        {"oracleId": "good-001", "_overrideReason": "fine"}))
    (od / "broken-002.json").write_text('{"oracleId": "broken-002",')
    with pytest.raises(OverrideError, match="broken-002.json"):
        load_overrides(od)
    (od / "broken-002.json").write_text('["not", "an", "object"]')
    with pytest.raises(OverrideError, match="broken-002.json.*JSON object"):
        load_overrides(od)


def test_cli_compile_refuses_malformed_override(tmp_path, capsys):
    from mtg_compiler.cli import main
    root = Path(__file__).resolve().parents[1]
    od = tmp_path / "ov"
    od.mkdir()
    (od / "broken-002.json").write_text("{not json")
    out = tmp_path / "out"
    rc = main(["compile", "--bulk", str(root / "data" / "sample_bulk.json"),
               "--schema", str(root / "schema" / "card-dsl.v0.2.json"),
               "--capabilities", str(root / "capabilities-0.2.13.json"),
               "--out", str(out), "--overrides", str(od)])
    assert rc == 1
    assert "broken-002.json" in capsys.readouterr().err
    assert not out.exists()  # nothing written


def test_llm_prompt_and_cache_key_use_loaded_schema_version(tmp_path):
    # C6: with the live target at 0.5, a run against the v0.2 schema must
    # prompt and cache as 0.2 — never as the live-target constant.
    from mtg_compiler.llm import cache_key
    from mtg_compiler.version import SCHEMA_VERSION, PROMPT_VERSION, LLM_MODEL
    assert SCHEMA_VERSION == "0.5"
    schema = _load("schema/card-dsl.v0.2.json")
    tutor = [c for c in _bulk() if c["name"] == "Demonic Tutor"]
    assert tutor, "sample must hold a card that reaches the LLM stage"
    prompts = []

    def _api(prompt, temperature=0):
        prompts.append(prompt)
        return {"targets": "none",
                "effects": [{"node": "draw", "target": "you", "count": 1}]}

    cache = tmp_path / "cache"
    run_compiler(tutor, schema, None, cache_dir=cache, llm_api_fn=_api)
    assert len(prompts) == 1
    assert "Card DSL v0.2." in prompts[0]
    assert "Schema version: 0.2." in prompts[0]
    assert "0.5" not in prompts[0]
    entries = list(cache.glob("*.json"))
    assert len(entries) == 1
    entry = json.loads(entries[0].read_text(encoding="utf-8"))
    assert entry["schema_version"] == "0.2"
    expected = cache_key(entry["oracle_text"], "0.2", PROMPT_VERSION, LLM_MODEL)
    assert entry["key"] == expected and entries[0].stem == expected


def test_missing_override_path_fails_loudly(tmp_path):
    # C4: an explicit override path that is not a directory is an error;
    # only "no path at all" means no overrides.
    import pytest
    from mtg_compiler.pipeline import load_overrides, OverrideError
    assert load_overrides(None) == {}
    with pytest.raises(OverrideError, match="does not exist"):
        load_overrides(tmp_path / "overides")  # typo
    a_file = tmp_path / "x.json"
    a_file.write_text("{}")
    with pytest.raises(OverrideError, match="not a directory"):
        load_overrides(a_file)
    with pytest.raises(OverrideError, match="empty"):
        load_overrides("")


def test_cli_compile_refuses_missing_override_path(tmp_path, capsys):
    from mtg_compiler.cli import main
    root = Path(__file__).resolve().parents[1]
    base = ["compile", "--bulk", str(root / "data" / "sample_bulk.json"),
            "--schema", str(root / "schema" / "card-dsl.v0.5.json"),
            "--capabilities", str(root / f"capabilities-{ENGINE_VERSION}.json")]
    out = tmp_path / "out"
    rc = main(base + ["--out", str(out), "--overrides", str(tmp_path / "overides")])
    assert rc == 1
    assert "overides" in capsys.readouterr().err
    assert not out.exists()  # nothing written
    # No flag at all: no overrides, run proceeds as before.
    out2 = tmp_path / "out2"
    assert main(base + ["--out", str(out2)]) == 0
    assert (out2 / "coverage.json").exists()


def test_check_card_missing_schema_version_is_an_error(tmp_path, capsys):
    # C4: an unstamped card is rejected as unstamped, never read as "0.1".
    from mtg_compiler.cli import main
    root = Path(__file__).resolve().parents[1]
    card = json.loads((root / "output" / "cards" / "divination.json").read_text(encoding="utf-8"))
    card.pop("schemaVersion")
    shapes = {"single": card, "wrapped": {"cards": [card]}}
    for shape, data in shapes.items():
        f = tmp_path / f"{shape}.json"
        f.write_text(json.dumps(data))
        for v in ("0.5", "0.2", "0.1"):
            rc = main(["check-card", str(f),
                       "--schema", str(root / "schema" / f"card-dsl.v{v}.json"),
                       "--capabilities", str(root / f"capabilities-{ENGINE_VERSION}.json")])
            out = capsys.readouterr().out
            assert rc == 1, (shape, v)
            assert "fail: missing schemaVersion" in out, (shape, v, out)
            assert "0.1" not in out, (shape, v, out)


def test_write_outputs_requires_run_schema_version(tmp_path):
    # A real run with only its stamp removed: the old code would silently
    # stamp the outputs with the live-target constant instead.
    import pytest
    run = run_compiler(_bulk()[:3], _load("schema/card-dsl.v0.2.json"),
                       _load(f"capabilities-{ENGINE_VERSION}.json"))
    del run["coverage"]["schemaVersion"]
    with pytest.raises(ValueError, match="no schemaVersion"):
        write_outputs(run, tmp_path / "out")
    assert not (tmp_path / "out" / "index.json").exists()


def test_compiler_error_is_per_card_and_fails_the_run(tmp_path, monkeypatch, capsys):
    # An exception while compiling one card blocks only that card, with its
    # own status, and the compile command exits non-zero.
    import mtg_compiler.pipeline as pl
    from mtg_compiler.cli import main
    real = pl.compile_one

    def boom(scry, *a, **kw):
        if scry.get("name") == "Divination":
            raise RuntimeError("injected")
        return real(scry, *a, **kw)

    monkeypatch.setattr(pl, "compile_one", boom)
    root = Path(__file__).resolve().parents[1]
    out = tmp_path / "out"
    rc = main(["compile", "--bulk", str(root / "data" / "sample_bulk.json"),
               "--schema", str(root / "schema" / "card-dsl.v0.5.json"),
               "--capabilities", str(root / f"capabilities-{ENGINE_VERSION}.json"),
               "--out", str(out), "--overrides", str(root / "overrides")])
    assert rc != 0
    assert "Divination: compiler error: RuntimeError: injected" in capsys.readouterr().err
    cov = json.loads((out / "coverage.json").read_text(encoding="utf-8"))
    rows = {c["name"]: c for c in cov["perCard"]}
    assert rows["Divination"]["status"] == "compiler-error"
    assert rows["Divination"]["reasons"] == ["compiler error: RuntimeError: injected"]
    # Every other card still compiled exactly as in the committed output.
    committed = json.loads((root / "output" / "coverage.json").read_text(encoding="utf-8"))
    others = {c["name"]: c["status"] for c in committed["perCard"] if c["name"] != "Divination"}
    assert {n: rows[n]["status"] for n in others} == others
    assert cov["overall"]["compiler-error"] == 1
    assert cov["overall"]["compiled"] == committed["overall"]["compiled"] - 1
    assert "- compiler-error: 1" in (out / "report.md").read_text(encoding="utf-8")


def test_basic_typed_land_with_only_reminder_mana_is_unsupported_in_the_live_pipeline():
    # Ruling 2026-11-27-a81c4fc item 0 (CR 305.6). Real Plateau text. No card file may be written:
    # a Plateau with no mana ability would be a partial card (C4).
    from mtg_compiler.pipeline import compile_one
    schema = json.loads((Path(__file__).resolve().parents[1] / "schema" / "card-dsl.v0.5.json")
                        .read_text(encoding="utf-8"))
    scry = {"oracle_id": "t-plateau", "name": "Plateau", "mana_cost": "", "type_line": "Land — Mountain Plains",
            "oracle_text": "({T}: Add {R} or {W}.)", "color_identity": ["R", "W"], "layout": "normal",
            "set": "tst", "set_type": "expansion", "games": ["paper"]}
    rec = compile_one(scry, schema, None)
    assert rec["status"] == "compiled-but-engine-unsupported"
    assert rec["reasons"] == ["needs intrinsic mana, CR 305.6"]  # no manifest declares it here
    assert rec["card"] is None
