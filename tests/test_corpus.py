"""corpus subcommand: summary content, caveat, determinism, gitignore rule."""

from mtg_compiler.version import ENGINE_VERSION
import hashlib
import json
import subprocess
from pathlib import Path

from mtg_compiler.cli import main
from mtg_compiler.corpus import blockers_of, is_basic, type_set, build_summary

ROOT = Path(__file__).resolve().parents[1]
ARGS = ["corpus", "--name", "own",
        "--schema", str(ROOT / "schema/card-dsl.v0.5.json"),
        "--capabilities", str(ROOT / f"capabilities-{ENGINE_VERSION}.json"),
        "--overrides", str(ROOT / "overrides")]


def _run(out):
    assert main(ARGS + ["--out", str(out)]) == 0
    return json.loads((out / "summary.json").read_text(encoding="utf-8"))


def test_summary_records_oracle_provenance_and_caveat(tmp_path):
    s = _run(tmp_path)
    raw = (ROOT / "data/oracle/corpus-oracle.json").read_bytes()
    assert s["oracle"]["sha256"] == hashlib.sha256(raw).hexdigest()
    assert s["oracle"]["fetchedAt"] == "2026-11-13" and "oracle-cards-2026" in s["oracle"]["source"]
    assert s["engineVersion"] == ENGINE_VERSION and s["schemaVersion"] == "0.5"
    assert "UPPER BOUND" in s["caveat"] and "UPPER BOUND" in (tmp_path / "summary.md").read_text(encoding="utf-8")
    assert s["typeLineCheck"]["allCards"]["Artifact"] > 0


def test_every_non_basic_card_has_exactly_one_status_per_deck_and_overall(tmp_path):
    s = _run(tmp_path)
    assert sum(s["overall"].values()) == s["distinctNonBasicCards"] == 217
    for d in s["decks"]:
        assert sum(d["byStatus"].values()) == d["nonBasicDistinct"]
        assert d["playable"] == d["byStatus"]["compiled"]
        assert d["basics"]["copies"] > 0


def test_blockers_include_engine_unsupported_and_unparseable(tmp_path):
    s = _run(tmp_path)
    kinds = {b["blocker"].split(":")[0] for b in s["blockers"]}
    assert {"missing", "engine"} <= kinds
    assert [b["cardsAffected"] for b in s["blockers"]] == sorted(
        (b["cardsAffected"] for b in s["blockers"]), reverse=True)
    assert any(b["blocker"] == "missing: layout_prepare" for b in s["blockers"])


def test_blockers_of_each_status():
    assert blockers_of({"status": "compiled"}) == []
    assert blockers_of({"status": "compiled-but-engine-unsupported",
                        "reasons": ["b", "a"]}) == ["engine: a", "engine: b"]
    assert blockers_of({"status": "unparseable",
                        "missing": [{"construct": "x"}, {"construct": "x"}, {"construct": "y"}]}) \
        == ["missing: x", "missing: y"]


def test_type_sets_and_basics():
    assert type_set("Legendary Creature — Dwarf Noble") == frozenset({"Creature"})
    assert type_set("Artifact — Equipment") == frozenset({"Artifact"})
    assert type_set("Creature — Human // Instant — Adventure") == frozenset({"Creature"})
    assert is_basic("Plains") and is_basic("Snow-Covered Island") and not is_basic("Plainsman")


def test_output_is_byte_stable(tmp_path):
    _run(tmp_path / "a")
    _run(tmp_path / "b")
    for f in ("summary.json", "summary.md"):
        assert (tmp_path / "a" / f).read_bytes() == (tmp_path / "b" / f).read_bytes()


def _ignored(path):
    return subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT).returncode == 0


def test_only_summary_is_committable_under_output_corpus():
    for name in ("own", "precon"):
        base = f"output/corpus/{name}/"
        assert _ignored(base + "cards/x.json") and _ignored(base + "index.json") and _ignored(base + "report.md")
        assert not any(_ignored(base + f) for f in ("summary.json", "summary.md", "templates.md"))
    assert not _ignored("output/corpus/templates-combined.md") and _ignored("output/corpus/index.json")


def test_committed_summary_matches_a_fresh_run(tmp_path):
    _run(tmp_path)
    for f in ("summary.json", "summary.md"):
        assert (tmp_path / f).read_bytes() == (ROOT / "output/corpus/own" / f).read_bytes()
