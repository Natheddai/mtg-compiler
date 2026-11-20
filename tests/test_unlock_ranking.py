"""tools/unlock_ranking.py: blocker keys, the greedy unlock curve and the committed report."""

import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
_spec = importlib.util.spec_from_file_location("unlock_ranking", ROOT / "tools" / "unlock_ranking.py")
ur = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ur)
import perchance_batch as pb  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
ORACLE = [str(ROOT / "data" / "oracle" / "corpus-oracle.json")]
DECKS = str(ROOT / "data" / "decks")


def b(text, type_line="Creature — Dwarf", name="Test Card", keywords=(), manifest=MANIFEST):
    return ur.blockers(text, name, type_line, manifest, keywords)


# ------------------------------------------------------------------ blocker keys: one per kind, each with a negative

def test_an_unknown_card_type_or_subtype_blocks_and_known_ones_do_not():
    assert "type:Enchantment" in b("", "Enchantment — Aura")
    assert "type:Artifact" not in b("", "Artifact — Equipment")  # listed since 0.3.5
    assert "subtype:Frobnitz" in b("", "Creature — Frobnitz")
    assert b("", "Creature — Dwarf") == frozenset()
    assert b("", "Legendary Creature — Dwarf") == frozenset()


def test_a_multi_face_card_is_one_layout_blocker():
    assert b("", "Creature — Dwarf // Sorcery") == {"layout:multi-face"}


def test_a_keyword_the_manifest_lacks_is_named_after_the_cards_own_keyword_list():
    assert b("Equip {2}", "Creature — Dwarf", keywords=["Equip"]) == {"keyword:equip"}
    assert b("Flying", keywords=["Flying"]) == frozenset()
    # an ability-word line that merely starts with a keyword word is not a keyword line
    got = b("Landfall — Draw a card.", keywords=["Landfall"])
    assert got and not any(k.startswith("keyword:") for k in got)


def test_a_trigger_event_the_manifest_lacks_blocks_and_a_supported_one_does_not():
    got = b("Whenever you cast an instant or sorcery spell, draw a card.")
    assert got == {"trigger:whenever you cast an instant or sorcery spell"}
    assert b("When this creature enters, draw a card.") == frozenset()
    m = copy.deepcopy(MANIFEST)
    m["triggerEvents"] = [e for e in m["triggerEvents"] if e != "dies"]
    assert b("When this creature dies, draw a card.", manifest=m) == {"trigger:dies"}
    assert b("When this creature dies, draw a card.") == frozenset()


def test_an_effect_node_not_implemented_for_the_ability_kind_blocks():
    m = copy.deepcopy(MANIFEST)
    tk = m["v06"]["abilityKinds"]["triggered"]
    tk["effectsImplemented"] = [e for e in tk["effectsImplemented"] if e != "draw"]
    assert b("When this creature enters, draw a card.", manifest=m) == {"effect:draw"}
    assert b("When this creature enters, draw a card.") == frozenset()


def test_too_many_effects_in_one_ability_is_a_limit_blocker_counted_across_lines():
    assert b("Draw a card.\nYou gain 2 life.", "Sorcery") == {"limit:spell:2"}
    assert b("Draw a card.", "Sorcery") == frozenset()


def test_a_cost_kind_the_manifest_lacks_blocks():
    assert b("Sacrifice ~: Draw a card.") == {"cost:sacrifice ~"}
    assert b("{T}: Add {G}.") == frozenset()
    m = copy.deepcopy(MANIFEST)
    ak = m["v06"]["abilityKinds"]["activated"]
    ak["costsImplemented"] = [c for c in ak["costsImplemented"] if c != "tap"]
    assert b("{T}: Add {G}.", manifest=m) == {"cost:tap"}


def test_a_sentence_no_pattern_recognises_is_an_unparsed_template():
    assert b("~ enters tapped.") == {"unparsed:~ enters tapped"}
    assert b("Test Card enters tapped.") == {"unparsed:~ enters tapped"}      # the name becomes ~
    assert b("Other creatures you control get +1/+1.") == frozenset()


def test_template_replaces_name_numbers_and_mana_symbols():
    assert ur.template("Dragon spells you cast cost {2}{R} less to cast.") == "dragon spells you cast cost {M}{M} less to cast"
    assert ur.template("Torbran, Thane of Red Fell deals 3 damage. Torbran gains two life.", "Torbran, Thane of Red Fell") \
        == "~ deals N damage. ~ gains N life"
    assert ur.template("{T}: Add {C}.") == "{t}: add {M}"


# ------------------------------------------------------------------ agreement with the batch selector

def _deck_rows():
    doc = json.loads(Path(ORACLE[0]).read_text(encoding="utf-8"))
    by = {}
    for c in (doc.get("data", doc) if isinstance(doc, dict) else doc):
        by.setdefault(c["name"], c)
    cards, decks = ur.deck_cards(DECKS, ORACLE, MANIFEST)
    return cards, decks, by


def test_blockers_agree_with_the_batch_coverage_on_every_single_face_deck_card():
    cards, _, by = _deck_rows()
    checked = 0
    for name, blk in cards.items():
        c = by[name]
        if c.get("card_faces") or c.get("oracle_text") is None:
            continue
        cv, n = pb.coverage(c["oracle_text"], name, c["type_line"], MANIFEST)
        assert (cv == n and pb.types_ok(c["type_line"], MANIFEST)) == (not blk), (name, sorted(blk))
        checked += 1
    assert checked > 150


# ------------------------------------------------------------------ the greedy curve

def test_greedy_picks_the_blocker_that_fully_unlocks_the_most_cards_each_step():
    cards = {"A": frozenset({"x"}), "B": frozenset({"x"}), "C": frozenset({"y"}),
             "D": frozenset({"x", "y"}), "E": frozenset({"z", "w"})}
    steps = ur.greedy(cards)
    assert [s["blocker"] for s in steps] == ["x", "y", "w", "z"]
    assert [s["unlocked"] for s in steps] == [["A", "B"], ["C", "D"], [], ["E"]]
    assert [s["cumulative"] for s in steps] == [2, 4, 4, 5]


def test_greedy_prefers_fully_unlocking_over_the_most_common_blocker_and_stops_at_the_limit():
    cards = {"A": frozenset({"common", "p"}), "B": frozenset({"common", "q"}), "C": frozenset({"common", "r"}),
             "D": frozenset({"solo"})}
    assert [s["blocker"] for s in ur.greedy(cards, 1)] == ["solo"]          # unlocks 1; "common" alone unlocks 0
    assert len(ur.greedy(cards, 2)) == 2


def test_raw_counts_orders_by_number_of_cards_then_key():
    cards = {"A": frozenset({"x", "y"}), "B": frozenset({"x"}), "C": frozenset({"z"})}
    assert [(k, len(v)) for k, v in ur.raw_counts(cards)] == [("x", 2), ("y", 1), ("z", 1)]


# ------------------------------------------------------------------ the committed report

def test_the_committed_report_is_what_the_tool_writes_now(tmp_path):
    out = tmp_path / "r.md"
    assert ur.main(["--decks", DECKS, "--oracle", *ORACLE, "--capabilities", str(ROOT / f"capabilities-{ENGINE_VERSION}.json"),
                    "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == (ROOT / "output" / "v06" / "unlock-ranking.md").read_text(encoding="utf-8")


def test_the_report_has_the_curve_the_raw_table_and_the_deck_split():
    text = (ROOT / "output" / "v06" / "unlock-ranking.md").read_text(encoding="utf-8")
    assert text.count("\n| ") and "## Greedy unlock curve (top 30)" in text
    curve = text.split("## Greedy unlock curve")[1].split("## Top 20")[0]
    assert sum(1 for ln in curve.splitlines() if ln.startswith("| ") and ln.split("|")[1].strip().isdigit()) == 30
    raw = text.split("## Top 20")[1]
    assert sum(1 for ln in raw.splitlines() if ln.startswith("| ") and ln.split("|")[1].strip().isdigit()) == 20
    for slug in ("dain", "frodo", "vrondiss"):
        assert f"| {slug} |" in text


def test_the_report_is_deterministic():
    cards, decks, _ = _deck_rows()
    a = ur.render(cards, decks, "x.json")
    assert a == ur.render(dict(reversed(list(cards.items()))), decks, "x.json")
