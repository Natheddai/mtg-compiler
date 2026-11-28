"""The invariants (docs/INVARIANTS.md) on the one compile path. Moved here when the v0.5 live path was
retired (ruling 2026-11-27-4537aa8 item 2)."""

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import corpus_line  # noqa: E402
import deck_report  # noqa: E402
from deck_report import ORACLE_STAMP, build_report, compile_card, render_md  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.patterns import parse_text  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402


def _load(path: str):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


MANIFEST = _load(f"capabilities-{ENGINE_VERSION}.json")


def _scry(text, type_line="Instant", layout="normal", name="Probe Card"):
    return {"oracle_id": "inv-probe", "name": name, "mana_cost": "{2}{U}", "type_line": type_line,
            "oracle_text": text, "color_identity": ["U"], "layout": layout, "set": "tst",
            "set_type": "expansion", "games": ["paper"]}


# --- C2: a construct the schema lacks is named, with the phrase and a proposed shape -----------

def test_a_missing_construct_carries_the_phrase_and_a_proposed_shape():
    text = "Kicker {2}"
    abilities, spell, modes, residue, missing = parse_text(text, ORACLE_STAMP)
    assert missing, "expected a missing-construct detector to fire"
    for m in missing:
        assert m["construct"] and m["oraclePhrase"] and m["proposedNodeShape"]
    card, phrases = compile_card(_scry(text), ORACLE_STAMP, MANIFEST)
    assert card is None and missing[0]["oraclePhrase"] in phrases


# --- C3: support comes from the manifest, never from a version comparison ----------------------

_DOC = _load("data/oracle/corpus-oracle.json")
BOFUR = next(c for c in _DOC["data"] if c["name"] == "Bofur, Reliable Guardian // Concerted Care")
DRAW = {"targets": "none", "effects": [{"node": "draw", "target": {"controller": "you", "of": "player"}, "count": 1}]}


def test_layout_support_comes_from_the_manifest_only():
    card, residue = compile_card(BOFUR, ORACLE_STAMP, MANIFEST)
    assert residue == [] and card["layout"] == "adventure"
    assert ManifestOracle(MANIFEST).check(card, ORACLE_STAMP).supported
    without = copy.deepcopy(MANIFEST)
    without["layouts"].remove("adventure")
    assert not ManifestOracle(without).check(card, ORACLE_STAMP).supported


def test_an_effect_the_manifest_drops_becomes_unsupported():
    card = {"id": "d", "oracleId": "d", "name": "D", "types": ["Sorcery"], "spell": DRAW}
    assert ManifestOracle(MANIFEST).check(card, ORACLE_STAMP).supported
    without = copy.deepcopy(MANIFEST)
    del without["v06"]["effects"]["draw"]
    assert ManifestOracle(without).check(card, ORACLE_STAMP).cause == "Vocabulary"


# --- C4: never a partial card, never a guess, a compiler crash is never a count -----------------

def test_one_unread_sentence_blocks_the_whole_card():
    card, residue = compile_card(_scry("Draw a card.\nDo something nobody has a pattern for."),
                                 ORACLE_STAMP, MANIFEST)
    assert card is None and residue == ["Do something nobody has a pattern for."]


@pytest.mark.parametrize("layout", ["prototype", "mutate", "meld", "case", "xyz_unknown_layout"])
def test_a_layout_the_compiler_does_not_read_is_named_not_guessed(layout):
    card, residue = compile_card(_scry("Draw a card.", type_line="Sorcery", layout=layout), ORACLE_STAMP, MANIFEST)
    assert card is None and residue == [f"layout '{layout}' not implemented"]


@pytest.mark.parametrize("layout", ["normal", "leveler", "saga", "class"])
def test_a_one_face_layout_is_read(layout):
    card, residue = compile_card(_scry("Draw a card.", type_line="Sorcery", layout=layout), ORACLE_STAMP, MANIFEST)
    assert residue == [] and card is not None


def test_a_blocked_card_of_another_layout_still_reports_its_sentences():
    text = "Do something nobody has a pattern for."
    assert compile_card(_scry(text, layout="mutate"), ORACLE_STAMP, MANIFEST) == (None, [text])


def test_a_compiler_crash_stops_the_corpus_run(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("injected")
    monkeypatch.setattr(deck_report, "parse_text", boom)
    with pytest.raises(RuntimeError, match="injected"):
        corpus_line.judge_all([_scry("Draw a card.")], corpus_line.load_context(), jobs=1)


# --- C5: the same inputs give the same bytes ----------------------------------------------------

def test_two_deck_report_runs_are_byte_identical():
    def run():
        report = build_report(ROOT / "data" / "decks", [ROOT / "data" / "oracle" / "corpus-oracle.json"],
                              MANIFEST, _load(f"schema/card-dsl.v{ORACLE_STAMP}.json"), use_checker=False)
        return json.dumps(report, sort_keys=True), render_md(report)
    assert run() == run()


def test_corpus_summary_does_not_depend_on_record_order():
    rec = {"compilerVerdict": None, "checkerVerdict": None, "fullySupported": False}
    records = {n: {**rec, "residue": [f"Line {w}."]} for n, w in (("A", "a"), ("B", "b"), ("C", "c"))}
    decks = {"precon": [], "own": []}
    one = corpus_line.summarise(records, ["A", "B", "C"], decks)
    two = corpus_line.summarise(dict(reversed(list(records.items()))), ["C", "B", "A"], decks)
    assert one == two
