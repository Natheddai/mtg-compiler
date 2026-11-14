"""DSL version gates: monotone `>= 0.2` comparisons, never exact matches.

Every gate on DSL vocabulary goes through version.dsl_at_least. These tests
pin that (a) no exact-match version comparison survives anywhere in
mtg_compiler/, and (b) the parser emits the same fragments at every later
MINOR as at 0.2 — so moving the live target past 0.2 cannot silently fall
back to the frozen 0.1 shapes (the Fireball any-target aliasing bug).
"""

import ast
import json
import re
from pathlib import Path

import pytest

from mtg_compiler.normalize import normalize_card
from mtg_compiler.patterns import (PATTERNS, build_from_match, match_missing,
                                   match_pattern, parse_text)
from mtg_compiler.version import dsl_at_least, dsl_tuple, schema_version_for

ROOT = Path(__file__).resolve().parents[1]
LATER_MINORS = ["0.3", "0.4", "0.5"]
_VERSION_LITERAL = re.compile(r"^\d+\.\d+(\.\d+)?$")


# --- guard: no version-literal comparison left in the package ------------

def _is_version_literal(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return bool(_VERSION_LITERAL.match(node.value))
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return any(_is_version_literal(e) for e in node.elts)
    return False


def _version_comparisons(source: str, filename: str) -> list[str]:
    """Every comparison (==, !=, <, <=, in, ...) with a version literal
    anywhere inside either side — including nested ones such as the default
    in `pat.get("since", "0.1") <= dsl`."""
    hits = []
    for node in ast.walk(ast.parse(source, filename)):
        if isinstance(node, ast.Compare):
            sides = [node.left, *node.comparators]
            if any(_is_version_literal(n) for s in sides for n in ast.walk(s)):
                hits.append(f"{filename}:{node.lineno}: {ast.unparse(node)}")
    return hits


def test_guard_detects_exact_version_comparisons():
    # Negative control: the scanner must flag every shape the refactor removed.
    for snippet in ('dsl == "0.2"', 'dsl != "0.2"', 'caps.get("dsl") == "0.2"',
                    'dsl not in ("0.1", "0.2")', 'pat.get("since", "0.1") <= dsl'):
        assert _version_comparisons(snippet, "<snippet>"), snippet
    # ...and must not flag the replacement form or plain data.
    for snippet in ('dsl_at_least(dsl, "0.2")', 'x = {"since": "0.2"}'):
        assert not _version_comparisons(snippet, "<snippet>"), snippet


def test_no_version_literal_comparisons_in_package():
    hits = []
    for path in sorted((ROOT / "mtg_compiler").glob("*.py")):
        hits += _version_comparisons(path.read_text(encoding="utf-8"),
                                     str(path.relative_to(ROOT)))
    assert hits == [], "use version.dsl_at_least instead:\n" + "\n".join(hits)


# --- version helpers -------------------------------------------------------

def test_dsl_at_least_is_numeric_and_monotone():
    assert dsl_tuple("0.2") == (0, 2) and dsl_tuple("0.2.1") == (0, 2)
    assert dsl_at_least("0.2", "0.2") and dsl_at_least("0.5", "0.2")
    assert not dsl_at_least("0.1", "0.2")
    # A string compare would get this wrong ("0.10" < "0.2").
    assert dsl_at_least("0.10", "0.2")


@pytest.mark.parametrize("bad", ["", "0", "0.x", "v0.2", None])
def test_dsl_tuple_rejects_malformed(bad):
    with pytest.raises(ValueError):
        dsl_tuple(bad)


def test_dsl_at_least_refuses_major_mismatch():
    with pytest.raises(ValueError):
        dsl_at_least("1.0", "0.2")


def test_schema_version_for_later_minors():
    sid = "https://perchance.org/mtg-engine/schema/card-dsl.v0.5.json"
    assert schema_version_for({"$id": sid}) == "0.5"
    assert schema_version_for({"title": "MTG Engine Card DSL v0.5"}) == "0.5"
    assert schema_version_for({"title": "MTG Engine Card DSL v0.1"}) == "0.1"


# --- parser output is identical at 0.2 and every later MINOR ---------------

def _sample_oracle_texts() -> list[str]:
    bulk = json.loads((ROOT / "data" / "sample_bulk.json").read_text(encoding="utf-8"))
    golden = json.loads((ROOT / "tests" / "golden" / "golden_100.json").read_text(encoding="utf-8"))
    scry = list(bulk["data"]) + [g["scry"] for g in golden]
    texts = set()
    for card in scry:
        for face in normalize_card(card)["faces"]:
            if face.get("oracle_text"):
                texts.add(face["oracle_text"])
    return sorted(texts)


SAMPLE_TEXTS = _sample_oracle_texts()


def test_sample_corpus_exercises_the_02_gates():
    # The equality test below is only meaningful if the corpus reaches the
    # 0.2-gated shapes; fail loudly if the samples ever stop covering them.
    hit = set()
    for t in SAMPLE_TEXTS:
        ab, sp, mo, _res, _miss = parse_text(t, "0.2")
        if (ab, sp, mo) != parse_text(t, "0.1")[:3]:
            hit.add(t)
    assert len(hit) >= 3, sorted(hit)


@pytest.mark.parametrize("later", LATER_MINORS)
def test_parse_text_identical_to_02_at_later_minors(later):
    diffs = [t for t in SAMPLE_TEXTS if parse_text(t, later) != parse_text(t, "0.2")]
    assert diffs == []


@pytest.mark.parametrize("later", LATER_MINORS)
def test_since_02_patterns_match_at_later_minors(later):
    since02 = [p for p in PATTERNS if p.get("since") == "0.2"]
    assert since02, "expected 0.2-gated patterns in the library"
    for sentence, pid in [
            ("Destroy all creatures.", "P025_destroy_all"),
            ("When ~ enters the battlefield, if you control your commander, draw a card.",
             "P026_commander_trigger"),
            ("If ~ would die, exile it instead.", "P027_replacement_dies_exile")]:
        pat, m = match_pattern(sentence, dsl=later)
        assert pat and pat["id"] == pid, (later, sentence)
        assert build_from_match(pid, m, sentence, dsl=later) == \
            build_from_match(pid, match_pattern(sentence, dsl="0.2")[1], sentence, dsl="0.2")
        # Still gated off on the frozen 0.1 contract.
        p01, _ = match_pattern(sentence, dsl="0.1")
        assert p01 is None or p01["id"] != pid


@pytest.mark.parametrize("later", LATER_MINORS)
def test_P018_never_aliases_any_target_at_later_minors(later):
    # The regression found when running the old code with dsl="0.5".
    for text, want in [("~ deals 3 damage to any target.", "targetAny"),
                       ("~ deals 3 damage to target creature.", "targetCreature"),
                       ("~ deals 3 damage to target player.", "targetPlayer"),
                       ("~ deals 3 damage to target opponent.", "targetOpponent")]:
        pat, m = match_pattern(text, dsl=later)
        assert pat and pat["id"] == "P018_damage_spell"
        assert build_from_match(pat["id"], m, text, dsl=later) == {"spell": {
            "targets": want,
            "effects": [{"node": "damage", "target": want, "amount": 3}]}}


@pytest.mark.parametrize("later", LATER_MINORS)
def test_missing_detectors_identical_at_later_minors(later):
    from mtg_compiler.normalize import split_sentences
    sents = sorted({s for t in SAMPLE_TEXTS for s in split_sentences(t)})
    assert [match_missing(s, later) for s in sents] == \
        [match_missing(s, "0.2") for s in sents]


# --- live target ------------------------------------------------------------

def test_live_target_constants_match_vendored_schema():
    from mtg_compiler.version import SCHEMA_ID, SCHEMA_VERSION
    schema = json.loads((ROOT / "schema" / f"card-dsl.v{SCHEMA_VERSION}.json")
                        .read_text(encoding="utf-8"))
    assert schema["$id"] == SCHEMA_ID
    assert schema_version_for(schema) == SCHEMA_VERSION


def test_live_v05_compiles_sample_same_as_v02():
    # Moving the live target must not change any card's status or content:
    # only the stamp differs (every bump v0.2 -> v0.5 is minor, 0 breaking).
    from mtg_compiler.pipeline import load_overrides, run_compiler
    from mtg_compiler.version import ENGINE_VERSION
    bulk = json.loads((ROOT / "data" / "sample_bulk.json").read_text(encoding="utf-8"))["data"]
    caps = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
    ov = load_overrides(ROOT / "overrides")

    def run(v):
        schema = json.loads((ROOT / "schema" / f"card-dsl.v{v}.json").read_text(encoding="utf-8"))
        res = run_compiler(bulk, schema, caps, ov)
        return {r["oracleId"]: (r["status"], r.get("card"), r["reasons"])
                for r in res["results"]}

    v02, v05 = run("0.2"), run("0.5")
    assert v02.keys() == v05.keys()
    assert [k for k in v02 if v02[k] != v05[k]] == []
