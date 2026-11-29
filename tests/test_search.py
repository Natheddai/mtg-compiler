"""Library searches (ruling COMPILER-2026-11-27-b0e43da item 2): the DSL 0.15 `search` effect, read by one
grammar (mtg_compiler/search.py) behind patterns P049 (spell), P050 (activated) and P051 (enters trigger).

The seven deck cards are the ruling's examples; the rest is the general wording they stand for."""

import gzip
import json
import re
import sys
from pathlib import Path

import pytest

from conftest import require_checker_or_skip
from mtg_compiler.oracle_v06 import ManifestOracle
from mtg_compiler.patterns import MISSING_PATTERNS, match_pattern, parse_activation_costs, parse_text
from mtg_compiler.roundtrip_v06 import Unrenderable, render_effect, render_selector, selector_keys
from mtg_compiler.search import CLAUSE, Refused, build_search, parse_filter
from mtg_compiler.version import ENGINE_VERSION

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from deck_report import compile_card, judge_card  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.16.json").read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MANIFEST)
DSL = "0.16"


def _card(text, type_line="Sorcery", name="Search Probe"):
    return {"oracle_id": "probe-" + name.lower().replace(" ", "-"), "name": name, "mana_cost": "{1}{G}",
            "type_line": type_line, "oracle_text": text, "color_identity": ["G"], "layout": "normal",
            "set": "tst", "set_type": "expansion", "games": ["paper"]}


def _real(names):
    """The real all-cards entries (data/oracle, the user's own fetch) for the names."""
    found = {}
    with gzip.open(ROOT / "data" / "oracle" / "oracle-cards-20261127.jsonl.gz", "rt", encoding="utf-8") as f:
        for line in f:
            if any(f'"name": "{n}"' in line[:400] or f'"name":"{n}"' in line[:400] for n in names):
                c = json.loads(line)
                if c["name"] in names:
                    found[c["name"]] = c
    return found


def _effect(clause: str):
    """The built effect (or Refused / None) for the text after 'Search your library for '."""
    m = re.fullmatch(CLAUSE + r"\.?", clause, re.IGNORECASE)
    return build_search(m) if m else "no-match"


# ------------------------------------------------------------------ the seven deck cards

DECK_CARDS = {
    "Arid Mesa": ("Land", "{T}, Pay 1 life, Sacrifice this land: Search your library for a Mountain or Plains card, "
                          "put it onto the battlefield, then shuffle."),
    "Cultivate": ("Sorcery", "Search your library for up to two basic land cards, reveal those cards, put one onto "
                             "the battlefield tapped and the other into your hand, then shuffle."),
    "Dwarven Recruiter": ("Creature — Dwarf", "When this creature enters, search your library for any number of "
                                              "Dwarf cards, reveal them, then shuffle and put those cards on top in any order."),
    "Open the Armory": ("Sorcery", "Search your library for an Aura or Equipment card, reveal it, put it into your hand, "
                                   "then shuffle."),
    "Rampant Growth": ("Sorcery", "Search your library for a basic land card, put that card onto the battlefield "
                                  "tapped, then shuffle."),
    "Steelshaper's Gift": ("Sorcery", "Search your library for an Equipment card, reveal that card, put it into your "
                                      "hand, then shuffle."),
    "Sylvan Tutor": ("Sorcery", "Search your library for a creature card, reveal it, then shuffle and put that card on top."),
}

EXPECTED = {
    "Arid Mesa": {"node": "search", "filter": {"of": "card", "anySubtypes": ["Mountain", "Plains"]},
                  "destination": "battlefield", "shuffle": "after"},
    "Cultivate": {"node": "search", "filter": {"of": "card", "types": ["Land"], "supertypes": ["Basic"]}, "count": 2,
                  "upTo": True, "reveal": True, "destinations": ["battlefieldTapped", "hand"], "shuffle": "after"},
    "Dwarven Recruiter": {"node": "search", "filter": {"of": "card", "subtypes": ["Dwarf"]}, "anyNumber": True,
                          "reveal": True, "destination": "libraryTop", "shuffle": "beforePlacing"},
    "Open the Armory": {"node": "search", "filter": {"of": "card", "anySubtypes": ["Aura", "Equipment"]},
                        "reveal": True, "destination": "hand", "shuffle": "after"},
    "Rampant Growth": {"node": "search", "filter": {"of": "card", "types": ["Land"], "supertypes": ["Basic"]},
                       "destination": "battlefieldTapped", "shuffle": "after"},
    "Steelshaper's Gift": {"node": "search", "filter": {"of": "card", "subtypes": ["Equipment"]}, "reveal": True,
                           "destination": "hand", "shuffle": "after"},
    "Sylvan Tutor": {"node": "search", "filter": {"of": "card", "types": ["Creature"]}, "reveal": True,
                     "destination": "libraryTop", "shuffle": "beforePlacing"},
}


REAL = None


def real(name):
    global REAL
    if REAL is None:
        REAL = _real(set(DECK_CARDS))
    return REAL[name]


def test_the_typed_texts_are_the_real_oracle_texts():
    for name, (type_line, text) in DECK_CARDS.items():
        assert real(name)["oracle_text"] == text and real(name)["type_line"] == type_line


def _search_of(card: dict) -> dict:
    body = card.get("spell") or card["abilities"][0]
    return body["effects"][0]


@pytest.mark.parametrize("name", sorted(DECK_CARDS))
def test_deck_card_compiles_to_the_documented_search(name):
    card, residue = compile_card(real(name), DSL, MANIFEST)
    assert residue == [] and card is not None
    assert _search_of(card) == EXPECTED[name]


@pytest.mark.parametrize("name", sorted(DECK_CARDS))
def test_deck_card_is_supported_by_the_oracle_and_passes_the_checker(name):
    require_checker_or_skip()
    rec = judge_card(name, real(name), ORACLE, SCHEMA, DSL, True, MANIFEST)
    assert rec["compilerVerdict"] == "supported" and rec["fullySupported"], rec


def test_the_wrapper_shapes():
    spell, _ = compile_card(real("Rampant Growth"), DSL, MANIFEST)
    assert spell["spell"]["targets"] == "none"
    etb, _ = compile_card(real("Dwarven Recruiter"), DSL, MANIFEST)
    assert etb["abilities"][0]["trigger"] == {"on": "entersBattlefield", "source": {"self": True}}
    act, _ = compile_card(real("Arid Mesa"), DSL, MANIFEST)
    assert act["abilities"][0]["costs"] == [{"cost": "tap"}, {"cost": "payLife", "amount": 1},
                                            {"cost": "sacrifice", "selector": {"self": True}}]


# ------------------------------------------------------------------ general wording (not one card each)

@pytest.mark.parametrize("filter_text,selector", [
    ("a card", {"of": "card"}),
    ("a land card", {"of": "card", "types": ["Land"]}),
    ("a basic land card", {"of": "card", "types": ["Land"], "supertypes": ["Basic"]}),
    ("a legendary creature card", {"of": "card", "types": ["Creature"], "supertypes": ["Legendary"]}),
    ("an artifact card", {"of": "card", "types": ["Artifact"]}),
    ("an instant or sorcery card", {"of": "card", "anyTypes": ["Instant", "Sorcery"]}),
    ("an artifact or creature card", {"of": "card", "anyTypes": ["Artifact", "Creature"]}),
    ("a nonland card", {"of": "card", "notTypes": ["Land"]}),
    ("a noncreature artifact card", {"of": "card", "types": ["Artifact"], "notTypes": ["Creature"]}),
    ("a Forest card", {"of": "card", "subtypes": ["Forest"]}),
    ("a Swamp or Island card", {"of": "card", "anySubtypes": ["Swamp", "Island"]}),
    ("an Elf creature card", {"of": "card", "subtypes": ["Elf"], "types": ["Creature"]}),
    ("a Wizard or Elf creature card", {"of": "card", "anySubtypes": ["Wizard", "Elf"], "types": ["Creature"]}),
])
def test_any_filter_the_manifest_names_is_read(filter_text, selector):
    got = _effect(f"{filter_text}, put it into your hand, then shuffle.")
    assert got == {"node": "search", "filter": selector, "destination": "hand", "shuffle": "after"}


@pytest.mark.parametrize("qty,extra", [
    ("a", {}), ("an", {}), ("one", {}), ("two", {"count": 2}), ("three", {"count": 3}),
    ("up to one", {"count": 1, "upTo": True}), ("up to two", {"count": 2, "upTo": True}),
    ("any number of", {"anyNumber": True}),
])
def test_every_quantity(qty, extra):
    plural = qty in ("two", "three", "up to two", "any number of")
    word = "an" if qty == "an" else qty
    noun = "creature cards" if plural else "creature card"
    refs = "them" if plural else "it"
    got = _effect(f"{word} {noun}, put {refs} into your hand, then shuffle.")
    assert got == {"node": "search", "filter": {"of": "card", "types": ["Creature"]}, **extra,
                   "destination": "hand", "shuffle": "after"}


@pytest.mark.parametrize("dest_text,dest", [
    ("onto the battlefield", "battlefield"), ("onto the battlefield tapped", "battlefieldTapped"),
    ("into your hand", "hand"), ("into your graveyard", "graveyard"),
])
def test_every_destination_for_a_single_card(dest_text, dest):
    for ref in ("it", "that card"):
        got = _effect(f"a land card, reveal {ref}, put {ref} {dest_text}, then shuffle.")
        assert got["destination"] == dest and got["reveal"] is True and got["shuffle"] == "after"


def test_exile_and_the_two_shuffle_orders():
    assert _effect("a card, exile it, then shuffle.")["destination"] == "exile"
    top = _effect("an instant card, reveal it, then shuffle and put it on top of your library.")
    assert (top["destination"], top["shuffle"]) == ("libraryTop", "beforePlacing")
    many = _effect("any number of Elf cards, then shuffle and put those cards on top.")
    assert many["anyNumber"] is True and many["shuffle"] == "beforePlacing"


def test_the_split_names_each_card_in_written_order():
    got = _effect("two cards, put one into your hand and the other into your graveyard, then shuffle.")
    assert got["destinations"] == ["hand", "graveyard"] and got["count"] == 2


# ------------------------------------------------------------------ more than one card onto the battlefield

MANY = [
    "up to two basic land cards, put them onto the battlefield tapped, then shuffle.",
    "two basic land cards, reveal them, put them onto the battlefield, then shuffle.",
    "any number of Elf cards, put them onto the battlefield, then shuffle.",
    "up to two basic land cards, put one onto the battlefield and the other onto the battlefield tapped, then shuffle.",
]


def test_the_pinned_manifest_declares_no_search_limit():
    from mtg_compiler.search import battlefield_limit
    assert battlefield_limit() is None


@pytest.mark.parametrize("clause", MANY)
def test_a_search_for_several_cards_onto_the_battlefield_is_emitted_when_the_manifest_has_no_limit(clause):
    got = _effect(clause)
    assert isinstance(got, dict) and got["node"] == "search"
    assert (got.get("destination") or got["destinations"][0]).startswith("battlefield")
    _a, spell, _m, residue, missing = parse_text("Search your library for " + clause, DSL)
    assert spell is not None and residue == [] and missing == []


@pytest.mark.parametrize("clause", MANY)
def test_a_manifest_that_declares_a_limit_makes_the_same_searches_refused_with_a_reason(clause, monkeypatch):
    monkeypatch.setattr("mtg_compiler.search.battlefield_limit", lambda: 1)
    got = _effect(clause)
    assert isinstance(got, Refused) and got.construct == "search_multiple_battlefield"
    _a, spell, _m, residue, missing = parse_text("Search your library for " + clause, DSL)
    assert spell is None and residue == ["Search your library for " + clause]
    assert [m["construct"] for m in missing] == ["search_multiple_battlefield"]


def test_a_limit_of_two_refuses_three_cards_but_not_two(monkeypatch):
    monkeypatch.setattr("mtg_compiler.search.battlefield_limit", lambda: 2)
    assert not isinstance(_effect("two basic land cards, reveal them, put them onto the battlefield, then shuffle."), Refused)
    assert isinstance(_effect("three basic land cards, put them onto the battlefield, then shuffle."), Refused)


def test_the_several_card_search_is_supported_end_to_end():
    text = "Search your library for up to two basic land cards, put them onto the battlefield tapped, then shuffle."
    card, residue = compile_card(_card(text), DSL, MANIFEST)
    assert card is not None and residue == []


def test_one_card_to_the_battlefield_and_one_elsewhere_is_fine():
    assert not isinstance(_effect(DECK_CARDS["Cultivate"][1].split("for ")[1]), Refused)


# ------------------------------------------------------------------ wordings that stay residue (C4)

@pytest.mark.parametrize("text", [
    "You may search your library for a basic land card, put it onto the battlefield tapped, then shuffle.",
    "Search your library for a creature card with mana value 3 or less, put it onto the battlefield, then shuffle.",
    "Search your library for a card named Sol Ring, put it into your hand, then shuffle.",
    "Search target opponent's library for a card, put it onto the battlefield under your control, then shuffle.",
    "Search your library and/or graveyard for a card named Gideon, put it into your hand, then shuffle.",
    "Search your library for a permanent card, put it into your hand, then shuffle.",
    "Search your library for a basic card, put it into your hand, then shuffle.",
    "Search your library for a nonbasic land card, put it into your hand, then shuffle.",
    "Search your library for a legendary artifact or creature card, put it into your hand, then shuffle.",
    "Search your library for a Frobnitz card, put it into your hand, then shuffle.",
    "Search your library for X cards, put them into your hand, then shuffle.",
    "Search your library for a card, put it into your hand.",
    "Search your library for a card, put it into your hand. Then shuffle.",
    "Search your library for two cards, reveal it, put them into your hand, then shuffle.",     # ref/plurality mismatch
    "Search your library for a card, put them into your hand, then shuffle.",
    "Search your library for an Elf card, put it on the battlefield, then shuffle.",
])
def test_unread_wording_is_not_compiled(text):
    card, residue = compile_card(_card(text), DSL, MANIFEST)
    assert card is None and residue


def test_search_is_not_emitted_before_0_15():
    card, residue = compile_card(_card(DECK_CARDS["Rampant Growth"][1]), "0.14", MANIFEST)
    assert card is None and residue


def test_the_legacy_detectors_stand_down_only_from_0_15():
    from mtg_compiler.patterns import match_missing
    assert match_missing("Search your library for a card.", "0.14")["construct"] == "effect_tutor"
    assert match_missing("Search your library for a card.", DSL) is None
    assert match_missing("{T}, Pay 1 life: Draw a card.", "0.14")["construct"] == "cost_payLife"
    assert match_missing("{T}, Pay 1 life: Draw a card.", DSL) is None
    assert {p["id"] for p in MISSING_PATTERNS if "until" in p} == {"M09_paylife_cost", "M12_search_library"}


# ------------------------------------------------------------------ pay life as an activation cost

def test_pay_life_is_read_once_and_only_as_a_number():
    assert parse_activation_costs("{T}, Pay 2 life") == [{"cost": "tap"}, {"cost": "payLife", "amount": 2}]
    assert parse_activation_costs("Pay 1 life, Pay 1 life") is None
    assert parse_activation_costs("Pay X life") is None
    assert parse_activation_costs("Pay 0 life") is None


def test_pay_life_in_another_activated_pattern_compiles_and_the_manifest_accepts_it():
    card, residue = compile_card(_card("{T}, Pay 1 life: Draw a card.", "Artifact"), DSL, MANIFEST)
    assert residue == [] and card["abilities"][0]["costs"][1] == {"cost": "payLife", "amount": 1}
    rec = judge_card("Probe", _card("{T}, Pay 1 life: Draw a card.", "Artifact"), ORACLE, SCHEMA, DSL, False, MANIFEST)
    assert rec["compilerVerdict"] == "supported"


# ------------------------------------------------------------------ vocabulary comes from the manifest (C3)

def test_filter_words_are_the_manifests():
    types = MANIFEST["v06"]["selector"]["fields"]["types"]["values"]
    assert parse_filter("land") == {"of": "card", "types": ["Land"]}
    for t in types:
        assert parse_filter(t.lower())["types"] == [t]
    assert parse_filter("planeswalker") is None            # not in the manifest's `types`
    assert parse_filter("Zzyzx") is None


# ------------------------------------------------------------------ render rows (intake round trip)

def test_the_search_effect_and_new_selector_fields_render():
    e = EXPECTED["Cultivate"]
    text = render_effect(e)
    assert "up to 2" in text and "basic land cards" in text and "battlefield tapped" in text and "hand" in text
    assert render_selector({"of": "card", "anySubtypes": ["Mountain", "Plains"]}) == "Mountain or Plains card"
    assert render_selector({"of": "card", "name": "Sol Ring"}) == "card named Sol Ring"
    assert selector_keys({"of": "card", "anySubtypes": ["Aura", "Equipment"]}) >= {"sub:Aura", "sub:Equipment"}
    with pytest.raises(Unrenderable):
        render_effect({"node": "search", "filter": {"of": "card"}, "destination": "elsewhere", "shuffle": "after"})
