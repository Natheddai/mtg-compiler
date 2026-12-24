"""Published decks (ruling COMPILER-2026-12-04-d3a955c, slice 6, compiler half): ``tools/publish_decks.py``.

The four files in ``output/decks/`` must load, list exactly the decklist, carry only cards the real engine
checker passes, and agree with the deck report's own supported count. Needs the .NET runtime;
require_checker_or_skip() (tests/conftest.py) makes this fail in CI rather than quietly skip there.
"""

import hashlib
import json
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mtg_compiler.corpus import is_basic  # noqa: E402
from mtg_compiler.decks import load_decks  # noqa: E402
from mtg_compiler.engine_checkcard import EXIT_PASS, run_checker  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402
import publish_decks  # noqa: E402
from conftest import require_checker_or_skip  # noqa: E402

OUT = ROOT / "output" / "decks"
DECKS = ["dain", "frodo", "slow_samurai", "vrondiss"]
MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schema" / f"card-dsl.v{publish_decks.ORACLE_STAMP}.json").read_text(encoding="utf-8"))
ORACLE = [ROOT / "data" / "oracle" / "corpus-oracle.json", ROOT / "data" / "oracle" / "slow-samurai-oracle.json"]


def _load(slug: str) -> dict:
    return json.loads((OUT / f"{slug}.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def rebuilt() -> dict:
    require_checker_or_skip()
    return publish_decks.build_decks(ROOT / "data" / "decks", ORACLE, MANIFEST, SCHEMA)


def test_the_four_files_load_and_name_their_pin():
    assert sorted(p.stem for p in OUT.glob("*.json")) == sorted(DECKS)
    for slug in DECKS:
        doc = _load(slug)
        assert list(doc) == ["engine", "dsl", "deck", "commander", "colorIdentity", "list", "cards"]
        assert (doc["engine"], doc["deck"]) == (ENGINE_VERSION, slug)
        assert doc["dsl"] == MANIFEST["dsl"]


def test_sha256sums_cover_the_four_files():
    lines = (OUT / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    assert [ln.split("  ")[1] for ln in lines] == sorted(f"{s}.json" for s in DECKS)
    for ln in lines:
        digest, name = ln.split("  ")
        assert hashlib.sha256((OUT / name).read_bytes()).hexdigest() == digest


def test_committed_files_are_what_the_tool_writes_now(rebuilt):
    """C5: byte-stable. Same bytes as a fresh build, and the sums line matches them."""
    files = {f"{slug}.json": publish_decks.render(doc) for slug, doc in rebuilt.items()}
    for name, data in files.items():
        assert (OUT / name).read_bytes() == data, f"{name} is stale: run tools/publish_decks.py"
    assert (OUT / "SHA256SUMS").read_bytes() == publish_decks.sha256sums(files)


@pytest.mark.parametrize("slug", DECKS)
def test_list_is_the_decklist_in_order_and_sums_to_100(slug):
    doc = _load(slug)
    deck = next(d for d in load_decks(ROOT / "data" / "decks") if d.slug == slug)
    assert [(e["name"], e["count"]) for e in doc["list"]] == [(l.name, l.qty) for l in deck.lines]
    assert sum(e["count"] for e in doc["list"]) == 100
    assert doc["commander"] == deck.commander.name
    for e in doc["list"]:
        if e["status"] == "supported":
            assert set(e) == {"name", "count", "status"}
        else:  # an unsupported card says why, by the first blocker phrase and the report's refusal name
            assert set(e) == {"name", "count", "status", "blocker", "refusal"} and e["blocker"]


@pytest.mark.parametrize("slug", DECKS)
def test_cards_are_exactly_the_supported_distinct_names_in_decklist_order(slug):
    doc = _load(slug)
    supported = [e["name"] for e in doc["list"] if e["status"] == "supported"]
    # An Adventure or double-faced card is compiled under its front face's name; its decklist line keeps "A // B" whole.
    assert [c["name"] for c in doc["cards"]] == [n.split(" // ")[0] for n in supported]
    assert len(set(supported)) == len(supported)


@pytest.mark.parametrize("slug", DECKS)
def test_every_published_card_passes_the_real_checker(slug):
    require_checker_or_skip()
    doc = _load(slug)
    failures = []
    for card in doc["cards"]:
        with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as f:
            json.dump({"schemaVersion": doc["dsl"], "cards": [card]}, f)
        try:
            result = run_checker(f.name)
        finally:
            Path(f.name).unlink(missing_ok=True)
        if result.exit_code != EXIT_PASS:
            failures.append(f"{card['name']}: {result.status}")
    assert not failures, "\n".join(failures)


@pytest.mark.parametrize("slug", DECKS)
def test_supported_count_equals_the_deck_report_line(slug):
    """Basics are not in the deck report (it excludes them); the non-basic supported names are its line."""
    report = json.loads((ROOT / "output" / "v06" / "deck-report.json").read_text(encoding="utf-8"))
    doc = _load(slug)
    nonbasic = [e for e in doc["list"] if e["status"] == "supported" and not is_basic(e["name"])]
    assert len(nonbasic) == report["decks"][slug]["fullySupported"]
    unsupported = {e["name"] for e in doc["list"] if e["status"] != "supported" and not is_basic(e["name"])}
    assert unsupported == {n for n in report["decks"][slug]["names"] if not report["cards"][n]["fullySupported"]}


def test_ablation_an_unsupported_card_is_absent_from_cards():
    """Dain's Cadric, Soul Kindler is listed, never compiled; Frodo's commander (engine 0.3.31, P062) is now published,
    and so is Ancient Den (an Artifact Land, engine 0.3.33 v06.cardTypeSets)."""
    doc = _load("dain")
    entry = next(e for e in doc["list"] if e["name"] == "Cadric, Soul Kindler")
    assert entry["status"] != "supported"
    assert "Cadric, Soul Kindler" not in [c["name"] for c in doc["cards"]]
    assert "Ancient Den" in [c["name"] for c in doc["cards"]]
    frodo = _load("frodo")
    assert next(e for e in frodo["list"] if e["name"] == "Frodo, Determined Hero")["status"] == "supported"
    assert "Frodo, Determined Hero" in [c["name"] for c in frodo["cards"]]


def test_ablation_a_card_the_report_marks_unsupported_leaves_cards(rebuilt, monkeypatch):
    """Force one supported card to read as unsupported in the judge: it must drop out of `cards`."""
    victim = next(c["name"] for c in rebuilt["vrondiss"]["cards"] if not is_basic(c["name"]))
    real = publish_decks.judge_card

    def judge(name, *a, **kw):
        rec = real(name, *a, **kw)
        return {**rec, "fullySupported": False, "checkerVerdict": "unsupported"} if name == victim else rec

    real_build = publish_decks.build_report

    def build(*a, **kw):
        rep = real_build(*a, **kw)
        rep["cards"][victim] = {**rep["cards"][victim], "fullySupported": False, "checkerVerdict": "unsupported"}
        return rep

    monkeypatch.setattr(publish_decks, "build_report", build)
    monkeypatch.setattr(publish_decks, "judge_card", judge)
    again = publish_decks.build_decks(ROOT / "data" / "decks", ORACLE, MANIFEST, SCHEMA)
    assert victim.split(" // ")[0] not in [c["name"] for c in again["vrondiss"]["cards"]]
    entry = next(e for e in again["vrondiss"]["list"] if e["name"] == victim)
    assert entry["status"] == "checker_unsupported"
    assert len(again["vrondiss"]["cards"]) == len(rebuilt["vrondiss"]["cards"]) - 1
