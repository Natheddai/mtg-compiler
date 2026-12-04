"""v0.6 intake (ruling intake-build, commit 1): one test per status, each with a
negative, plus byte stability, the store, review rules, the sample cap and the
round-trip phrase tables. Fixtures: tests/fixtures/intake/batch-a (8 real cards
from the vendored oracle data, hand-translated)."""

import copy
import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtg_compiler import intake_v06 as iv  # noqa: E402
from mtg_compiler.cli import main  # noqa: E402
from mtg_compiler.roundtrip_v06 import (COSTS, CONDITIONS, EFFECTS, SELECTOR_FIELDS, STATICS,  # noqa: E402
                                        _TRIGGERS)
from mtg_compiler.roundtrip_v06 import Vocabulary, roundtrip  # noqa: E402
from mtg_compiler.validate import load_schema  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SCHEMA = load_schema(ROOT / "schema" / "card-dsl.v0.24.json")
BATCH_A = ROOT / "tests" / "fixtures" / "intake" / "batch-a"
ORACLE = [str(ROOT / p) for p in iv.DEFAULT_ORACLE]
INDEX = iv.load_oracle_index(ORACLE)
JUDGE = iv.Judge(INDEX, SCHEMA, MANIFEST, None)
VOCAB = Vocabulary(MANIFEST)
F7_DIR = ROOT / "tests" / "fixtures" / "intake" / "f7"
FIXTURES = {json.loads(p.read_text(encoding="utf-8"))["name"]: json.loads(p.read_text(encoding="utf-8"))
            for p in sorted(list(BATCH_A.glob("*.json")) + list(F7_DIR.glob("*.json")))}


def judge(doc, name=None, judge_=JUDGE):
    data = doc if isinstance(doc, bytes) else json.dumps(doc).encode()
    if name is None:
        name = f"{doc['oracleId']}.json" if isinstance(doc, dict) else "x.json"
    return judge_.judge(name, data)


def fx(name):
    return copy.deepcopy(FIXTURES[name])


def run(tmp_path, in_dir, batch="t1", **kw):
    kw.setdefault("overrides_dir", None)
    kw.setdefault("reviews_dir", None)
    kw.setdefault("oracle_paths", ORACLE)
    out = tmp_path / "out"
    res = iv.run_intake(in_dir, batch, out, schema=SCHEMA, manifest=MANIFEST, **kw)
    return out, res


def write_batch(d: Path, docs):
    d.mkdir(parents=True, exist_ok=True)
    for doc in docs:
        (d / f"{doc['oracleId']}.json").write_text(json.dumps(doc), encoding="utf-8")
    return d


def tree_digest(d: Path) -> dict:
    return {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.rglob("*")) if p.is_file()}


# ------------------------------------------------------------------ accepted / store / stability

def test_fixture_batch_all_accepted(tmp_path):
    out, res = run(tmp_path, BATCH_A)
    assert res["counts"] == {"accepted": 8}
    store = sorted((out / "store").glob("*.json"))
    assert len(store) == 8
    for p in store:
        e = json.loads(p.read_text(encoding="utf-8"))
        assert e["provisional"] is True and p.stem == e["oracleTextSha256"] == INDEX[e["oracleId"]]["sha"]
        assert e["file"]["schemaVersion"] == "0.24"
    sample = (out / "sample-t1.md").read_text(encoding="utf-8")
    assert "**PROVISIONAL**" in sample.splitlines()[2]
    report = json.loads((out / "batches" / "t1.json").read_text(encoding="utf-8"))
    assert report["provisional"] is True


def test_rerun_same_batch_is_byte_identical(tmp_path):
    out, _ = run(tmp_path, BATCH_A)
    first = tree_digest(out)
    run(tmp_path, BATCH_A)
    assert tree_digest(out) == first


def test_a_failing_card_leaves_the_store(tmp_path):
    d = tmp_path / "b"
    shutil.copytree(BATCH_A, d)
    out, _ = run(tmp_path, d)
    murder = fx("Murder")
    sha = INDEX[murder["oracleId"]]["sha"]
    assert (out / "store" / f"{sha}.json").is_file()
    murder["card"]["spell"]["effects"][0]["node"] = "exile"  # not a v0.6 node
    write_batch(d, [murder])
    out, res = run(tmp_path, d)
    assert not (out / "store" / f"{sha}.json").exists()
    assert res["counts"]["accepted"] == 7


def test_cli_intake_matches_run_intake(tmp_path, capsys):
    out = tmp_path / "cli"
    rc = main(["intake", "--in", str(BATCH_A), "--batch", "t1", "--out", str(out), "--overrides", str(tmp_path / "none"),
               "--reviews", str(tmp_path / "none"), "--capabilities", str(ROOT / f"capabilities-{ENGINE_VERSION}.json"),
               "--schema", str(ROOT / "schema" / "card-dsl.v0.24.json"), "--oracle", *ORACLE])
    assert rc == 0 and "'accepted': 8" in capsys.readouterr().out
    ref, _ = run(tmp_path / "ref", BATCH_A)
    assert tree_digest(out) == tree_digest(ref)


def test_cli_rejects_a_path_like_batch_id(tmp_path):
    assert main(["intake", "--in", str(BATCH_A), "--batch", "../x", "--out", str(tmp_path)]) == 1


# ------------------------------------------------------------------ input stage

def test_stale_hash():
    doc = fx("Murder")
    doc["oracleText"] = "Destroy target nonblack creature."
    doc["oracleTextSha256"] = iv.text_sha256(doc["oracleText"])
    r = judge(doc)
    assert (r["status"], r["stage"]) == ("failed-validation", "stale")
    assert judge(fx("Murder"))["status"] == "accepted"


def test_corrupted_hash_with_current_text_is_input_not_stale():
    doc = fx("Murder")
    doc["oracleTextSha256"] = "0" * 64
    r = judge(doc)
    assert (r["status"], r["stage"]) == ("failed-validation", "input")
    assert "copy error" in r["reasons"][0]


def test_duplicate_key():
    raw = json.dumps(fx("Murder"))
    dup = raw.replace('"name": "Murder"', '"name": "Murder", "name": "Murder"', 1).encode()
    assert dup != raw.encode()
    r = judge(dup, f"{fx('Murder')['oracleId']}.json")
    assert (r["status"], r["stage"]) == ("failed-validation", "input") and "duplicate key" in r["reasons"][0]
    assert judge(raw.encode(), f"{fx('Murder')['oracleId']}.json")["status"] == "accepted"


def test_nan():
    raw = json.dumps(fx("Elvish Visionary")).replace('"power": 1', '"power": NaN').encode()
    r = judge(raw, f"{fx('Elvish Visionary')['oracleId']}.json")
    assert (r["status"], r["stage"]) == ("failed-validation", "input") and "NaN" in r["reasons"][0]
    assert judge(fx("Elvish Visionary"))["status"] == "accepted"


def test_unknown_format():
    doc = fx("Murder")
    doc["format"] = "mtg-v06-translation/2"
    r = judge(doc)
    assert (r["status"], r["stage"]) == ("failed-validation", "input") and "unknown format" in r["reasons"][0]
    assert judge(fx("Murder"))["status"] == "accepted"


def test_file_name_must_be_the_oracle_id():
    r = judge(fx("Murder"), "murder.json")
    assert (r["status"], r["stage"]) == ("failed-validation", "input")


def test_card_oracle_id_must_match():
    doc = fx("Murder")
    doc["card"]["oracleId"] = fx("Divination")["oracleId"]
    assert judge(doc)["stage"] == "input"


# ------------------------------------------------------------------ schema / semantic

def test_schema_fail():
    doc = fx("Murder")
    doc["card"]["types"] = "Instant"
    r = judge(doc)
    assert (r["status"], r["stage"]) == ("failed-validation", "schema")
    assert "contract F1" not in " ".join(r["reasons"])
    assert judge(fx("Murder"))["status"] == "accepted"


ACTIVATED_DRAW = [{"kind": "activated", "costs": [{"cost": "tap"}],
                   "effects": [{"node": "draw", "count": 1, "target": {"controller": "you", "of": "player"}}]}]


def test_activated_ability_passes_the_v08_schema():
    # Engine F1: v0.6/v0.7's ability oneOf rejected every v0.6 activated ability;
    # v0.8 makes it anyOf, so the card reaches the later stages.
    doc = fx("Elvish Visionary")
    doc["card"]["abilities"] = ACTIVATED_DRAW
    r = judge(doc)
    assert r["stage"] != "schema", r["reasons"]


def test_v06_schema_still_names_contract_f1_and_stamps_06():
    j = iv.Judge(INDEX, load_schema(ROOT / "schema" / "card-dsl.v0.6.json"), MANIFEST, None)
    assert j.stamp == "0.6"
    doc = fx("Elvish Visionary")
    doc["card"]["abilities"] = ACTIVATED_DRAW
    r = j.judge(f"{doc['oracleId']}.json", json.dumps(doc).encode())
    assert (r["status"], r["stage"]) == ("failed-validation", "schema")
    assert any("contract F1" in x for x in r["reasons"])


def test_intake_refuses_a_pre_06_schema():
    with pytest.raises(ValueError):
        iv.Judge({}, load_schema(ROOT / "schema" / "card-dsl.v0.5.json"), MANIFEST, None)


def test_semantic_creature_needs_pt():
    doc = fx("Elvish Visionary")
    del doc["card"]["power"]
    r = judge(doc)
    assert (r["status"], r["stage"]) == ("failed-validation", "semantic")
    assert judge(fx("Elvish Visionary"))["status"] == "accepted"


# ------------------------------------------------------------------ oracle

def test_oracle_unsupported_shows_cause():
    doc = fx("Murder")
    doc["card"]["spell"]["targets"] = "none"  # destroy/targetCreature/none is not a spell triple
    r = judge(doc)
    assert (r["status"], r["stage"], r["cause"]) == ("unsupported", "oracle", "Constraint")
    assert "unsupported (Constraint)" in r["reasons"][0]
    assert judge(fx("Murder"))["status"] == "accepted"


# ------------------------------------------------------------------ round-trip

def test_hard_round_trip_mismatch_dropped_another():
    doc = fx("Anthem Bearer")
    aff = doc["card"]["abilities"][0]["affected"]
    del aff["other"]
    r = judge(doc)
    assert (r["status"], r["stage"]) == ("round-trip-mismatch", "round-trip")
    assert "another: oracle only (ability 0)" in r["reasons"]
    assert judge(fx("Anthem Bearer"))["status"] == "accepted"


def test_hard_round_trip_mismatch_added_another():
    # Through the intake, an `other` the shorthands lack is already Unimplemented
    # (oracle step), so the DSL-only direction is checked on the round-trip itself.
    card = fx("Anthem Bearer")["card"]
    rt = roundtrip(card, "Creatures you control get +1/+1.", VOCAB)
    assert rt["hard"] == ["another: DSL only (ability 0)"]
    assert roundtrip(card, "Other creatures you control get +1/+1.", VOCAB)["hard"] == []


def test_hard_round_trip_mismatch_number():
    doc = fx("Lightning Bolt")
    doc["card"]["spell"]["effects"][0]["amount"] = 2
    r = judge(doc)
    assert r["status"] == "round-trip-mismatch"
    assert {"number 3: oracle only (spell)", "number 2: DSL only (spell)"} <= set(r["reasons"])


def test_hard_phrase_additional_cost_blocks_a_dropped_cost():
    # F7: Thrill of Possibility translated as just "draw two" used to be accepted with a
    # soft note. v0.6 has no additional-cost construct, so the phrase can never render.
    r = judge(fx("Thrill of Possibility"))
    assert r["status"] == "round-trip-mismatch"
    assert r["reasons"] == ["phrase 'additional cost': oracle only"]


def test_hard_phrase_does_not_over_match():
    card = fx("Divination")["card"]
    assert roundtrip(card, "Draw two cards.", VOCAB)["hard"] == []
    # "additional" in another sense, and "cost" alone, are not the phrase
    assert roundtrip(card, "Draw two cards. You may reveal an additional card.", VOCAB)["hard"] == []
    assert roundtrip(card, "Draw two cards. This costs less.", VOCAB)["hard"] == []
    assert roundtrip(card, "As an additional cost to cast this spell, discard a card.\nDraw two cards.",
                     VOCAB)["hard"] == ["phrase 'additional cost': oracle only"]
    assert roundtrip(card, "Additional costs you pay are doubled.\nDraw two cards.",
                     VOCAB)["hard"] == ["phrase 'additional cost': oracle only"]


def test_soft_divergence_is_a_note_and_always_sampled(tmp_path):
    # Divination whose oracle text also says "Discard a card." (soft word, not a hard phrase)
    bulk = json.loads((ROOT / "data" / "sample_bulk.json").read_text(encoding="utf-8"))
    rows = bulk.get("data", bulk) if isinstance(bulk, dict) else bulk
    text = "Draw two cards.\nDiscard a card."
    for c in rows:
        if c.get("oracle_id") == "divination-test-001":
            c["oracle_text"] = text
    oracle = tmp_path / "bulk.json"
    oracle.write_text(json.dumps(bulk), encoding="utf-8")
    doc = fx("Divination")
    doc["oracleText"], doc["oracleTextSha256"] = text, iv.text_sha256(text)
    r = judge(doc, judge_=iv.Judge(iv.load_oracle_index([str(oracle)]), SCHEMA, MANIFEST, None))
    assert r["status"] == "accepted" and r["notes"] == ["round-trip review: 'discard' not rendered"]
    assert judge(fx("Divination"))["notes"] == []
    inp = write_batch(tmp_path / "in", [doc])
    out, _ = run(tmp_path, inp, oracle_paths=[str(oracle)])
    got = json.loads((out / "batches" / "t1.json").read_text(encoding="utf-8"))["rows"]
    assert "soft round-trip divergence" in got[0]["alwaysSampled"]
    assert "'discard' not rendered" in (out / "sample-t1.md").read_text(encoding="utf-8")
    ref, _ = run(tmp_path / "ref", BATCH_A)
    rows = {x["name"]: x for x in json.loads((ref / "batches" / "t1.json").read_text(encoding="utf-8"))["rows"]}
    assert "soft round-trip divergence" not in rows["Divination"]["alwaysSampled"]


# ------------------------------------------------------------------ declined / override / review

def test_translator_unsure():
    doc = fx("Murder")
    del doc["card"]
    doc["unsure"] = "no node for this"
    r = judge(doc)
    assert (r["status"], r["reasons"]) == ("translator-unparseable", ["translator declined: no node for this"])
    both = fx("Murder")
    both["unsure"] = "x"
    assert judge(both)["stage"] == "input"


def test_override_outranks(tmp_path):
    ov = tmp_path / "ov"
    ov.mkdir()
    (ov / f"{fx('Murder')['oracleId']}.json").write_text("{}", encoding="utf-8")
    j = iv.Judge(INDEX, SCHEMA, MANIFEST, ov)
    assert judge(fx("Murder"), judge_=j)["status"] == "overridden"
    assert judge(fx("Divination"), judge_=j)["status"] == "accepted"


def test_review_bad_rejects_and_drops_from_store(tmp_path):
    rv = tmp_path / "rv"
    rv.mkdir()
    oid = fx("Murder")["oracleId"]
    (rv / "v06-t1.json").write_text(json.dumps({"bad": {oid: "wrong target"}}), encoding="utf-8")
    out, res = run(tmp_path, BATCH_A, reviews_dir=rv)
    assert res["counts"] == {"accepted": 7, "rejected-by-review": 1}
    assert not (out / "store" / f"{INDEX[oid]['sha']}.json").exists()


def test_two_bad_in_an_earlier_batch_suspend_the_prompt_version(tmp_path):
    rv = tmp_path / "rv"
    rv.mkdir()
    a, b = fx("Murder")["oracleId"], fx("Divination")["oracleId"]
    run(tmp_path, BATCH_A, batch="t1", reviews_dir=rv)
    (rv / "v06-t1.json").write_text(json.dumps({"bad": {a: "x", b: "y"}}), encoding="utf-8")
    d = write_batch(tmp_path / "t2", [fx("Lightning Bolt")])
    out, res = run(tmp_path, d, batch="t2", reviews_dir=rv)
    assert res["counts"] == {"accepted-pending-review": 1}
    assert "Suspended: ['fixture-1']" in (out / "sample-t2.md").read_text(encoding="utf-8")
    # One bad only escalates; nothing is suspended.
    (rv / "v06-t1.json").write_text(json.dumps({"bad": {a: "x"}}), encoding="utf-8")
    out, res = run(tmp_path, d, batch="t2", reviews_dir=rv)
    assert res["counts"] == {"accepted": 1}
    assert "Escalated prompt versions: ['fixture-1']" in (out / "sample-t2.md").read_text(encoding="utf-8")


# ------------------------------------------------------------------ sampling

def _rows(n, always):
    return [{"oracleId": f"id{i:03d}", "promptVersion": "p", "alwaysSampled": ["new"] if i < always else [],
             "name": f"N{i}"} for i in range(n)]


def test_sample_cap_when_always_sampled_exceeds_it():
    rows = _rows(60, 45)
    always, rnd = iv.select_sample(rows, "b", set())
    assert len(always) == 45 and rnd == []
    assert [r["sampled"] for r in always].count("always") == iv.SAMPLE_CAP
    assert [r["oracleId"] for r in always] == [f"id{i:03d}" for i in range(45)]


def test_sample_header_says_over_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(iv, "SAMPLE_CAP", 3)
    out, _ = run(tmp_path, BATCH_A)  # first batch: every card is always-sampled (new prompt version)
    md = (out / "sample-t1.md").read_text(encoding="utf-8")
    assert "**8 cards are always-sampled, over the cap of 3.**" in md
    assert md.count("\n## ") == 3 + 1  # 3 full cards + the by-id list
    assert "## Always-sampled, listed by id (over the cap)" in md


def test_random_share_fills_room_under_the_cap():
    rows = _rows(400, 5)
    always, rnd = iv.select_sample(rows, "b", set())
    assert len(always) == 5 and len(rnd) == 20  # max(10, ceil(sqrt(395)))
    _, rnd2 = iv.select_sample(_rows(400, 5), "b", {"p"})
    assert len(rnd2) == 35  # doubled share 40, capped at 40 - 5
    _, again = iv.select_sample(_rows(400, 5), "b", set())
    assert [r["oracleId"] for r in again] == [r["oracleId"] for r in rnd]


# ------------------------------------------------------------------ phrase tables cover the manifest

def test_every_manifest_name_has_a_render_row():
    V = MANIFEST["v06"]
    assert set(V["selector"]["fields"]) <= set(SELECTOR_FIELDS)
    assert set(V["effects"]) <= set(EFFECTS)
    assert set(V["costs"]["kinds"]) <= set(COSTS)
    assert set(V["conditions"]["kinds"]) <= set(CONDITIONS)
    assert set(V["staticNodes"]) <= set(STATICS)
    on = V["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]["on"]["values"]
    assert set(on) <= set(_TRIGGERS)


# ------------------------------------------------------------------ queue

def test_queue_skips_stored_and_overridden(tmp_path):
    out, _ = run(tmp_path, BATCH_A)
    ov = tmp_path / "ov"
    ov.mkdir()
    (ov / f"{fx('Cruel Edict Shape')['oracleId']}.json").write_text("{}", encoding="utf-8")
    q = iv.build_queue(ORACLE, out / "store", ov)
    names = {r["name"] for r in q}
    assert not names & {fx(n)['name'] for n in FIXTURES if n != 'Thrill of Possibility'}
    assert "Concentrate" in names
    assert q == sorted(q, key=lambda r: (r["name"], r["oracleId"]))
    assert all(r["oracleTextSha256"] == iv.text_sha256(r["oracleText"]) for r in q)
    full = iv.build_queue(ORACLE, tmp_path / "empty", None)
    assert set(FIXTURES) <= {r["name"] for r in full}


def test_queue_carries_power_and_toughness_as_printed():
    rows = {r["name"]: r for r in iv.build_queue(ORACLE, None, None)}
    assert (rows["Elvish Visionary"]["power"], rows["Elvish Visionary"]["toughness"]) == ("1", "1")
    assert (rows["Counterspell"]["power"], rows["Counterspell"]["toughness"]) == (None, None)


# ------------------------------------------------------------------ render rows for engine 0.3.14 (slice G)

def test_render_any_types_keyword_list_and_first_main_phase():
    from mtg_compiler.roundtrip_v06 import render_ability, render_selector, selector_keys
    sel = {"anyTypes": ["Artifact", "Creature"], "controller": "you", "mode": "target", "of": "permanent"}
    assert render_selector(sel) == "target artifact or creature you control"
    assert {"type:artifact", "type:creature"} <= selector_keys(sel)
    spell = {"kind": "spell", "effects": [{"node": "grantKeyword", "keywords": ["hexproof", "indestructible"],
                                           "duration": "untilEndOfTurn", "target": sel}]}
    assert render_ability(spell) == ("target artifact or creature you control gains hexproof and "
                                     "indestructible until end of turn")
    trigger = {"kind": "triggered", "trigger": {"on": "firstMainPhase", "source": {"controller": "you", "of": "any"}},
               "effects": [{"node": "addMana", "color": "R", "amount": 2, "target": {"controller": "you", "of": "player"}}]}
    assert render_ability(trigger).startswith("at the beginning of your first main phase, ")
