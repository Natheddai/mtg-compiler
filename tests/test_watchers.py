"""Triggers on another permanent entering (ruling COMPILER-2026-11-28-726f174 item 2, O-19): pattern P052, read by
`mtg_compiler/watchers.py`. Real cards first, then the general wording, the named refusals and the unread words."""

import copy
import gzip
import json
import re
import sys
from pathlib import Path

import pytest

from conftest import require_checker_or_skip
from mtg_compiler.oracle_v06 import ManifestOracle
from mtg_compiler.patterns import match_pattern
from mtg_compiler.search import Refused
from mtg_compiler.version import ENGINE_VERSION
from mtg_compiler.watchers import REGEX, build_watcher_enters

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from deck_report import compile_card, judge_card  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.26.json").read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MANIFEST)
DSL = "0.26"

YOU = {"controller": "you", "of": "player"}
EACH_OPP = {"controller": "opponent", "mode": "each", "of": "player"}


def _build(text, manifest=None):
    m = re.match(REGEX, text, re.IGNORECASE)
    return build_watcher_enters(m, manifest) if m else "no-match"


# ------------------------------------------------------------------ real cards, one per trigger shape

REAL_CARDS = {
    "Soul Warden": ({"of": "permanent", "other": True, "types": ["Creature"]},
                    {"node": "gainLife", "target": YOU, "amount": 1}),
    "Corpse Knight": ({"of": "permanent", "other": True, "controller": "you", "types": ["Creature"]},
                      {"node": "loseLife", "target": EACH_OPP, "amount": 1}),
    "Impact Tremors": ({"of": "permanent", "controller": "you", "types": ["Creature"]},
                       {"node": "damage", "target": EACH_OPP, "amount": 1}),
    "Obyra, Dreaming Duelist": ({"of": "permanent", "other": True, "controller": "you", "subtypes": ["Faerie"]},
                                {"node": "loseLife", "target": EACH_OPP, "amount": 1}),
    "Fateful Discovery": ({"of": "permanent", "controller": "you", "types": ["Artifact"]},
                          {"node": "draw", "target": YOU, "count": 1}),
    "Wretched Anurid": ({"of": "permanent", "other": True, "types": ["Creature"]},
                        {"node": "loseLife", "target": YOU, "amount": 1}),
}

_REAL = {}


def real(name):
    if not _REAL:
        with gzip.open(ROOT / "data" / "oracle" / "oracle-cards-20261127.jsonl.gz", "rt", encoding="utf-8") as f:
            for line in f:
                c = json.loads(line)
                if c["name"] in REAL_CARDS and c["name"] not in _REAL:
                    _REAL[c["name"]] = c
    return _REAL[name]


def _watcher_of(card):
    out = [a for a in card["abilities"] if a.get("kind") == "triggered"
           and not a["trigger"].get("source", {}).get("self")]
    assert len(out) == 1
    return out[0]


@pytest.mark.parametrize("name", sorted(REAL_CARDS))
def test_real_card_compiles_to_the_watcher_trigger(name):
    card, residue = compile_card(real(name), DSL, MANIFEST)
    assert residue == [] and card is not None
    source, effect = REAL_CARDS[name]
    assert _watcher_of(card) == {"kind": "triggered", "trigger": {"on": "entersBattlefield", "source": source},
                                 "effects": [effect]}


@pytest.mark.parametrize("name", sorted(REAL_CARDS))
def test_real_card_is_supported_by_the_oracle_and_passes_the_checker(name):
    require_checker_or_skip()
    rec = judge_card(name, real(name), ORACLE, SCHEMA, DSL, True, MANIFEST)
    assert rec["compilerVerdict"] == "supported" and rec["fullySupported"], rec


# ------------------------------------------------------------------ the general wording

@pytest.mark.parametrize("text,source,one_or_more", [
    ("Whenever another nontoken creature you control enters, you gain 1 life.",
     {"of": "permanent", "other": True, "controller": "you", "token": False, "types": ["Creature"]}, False),
    ("Whenever a legendary creature you control enters, draw a card.",
     {"of": "permanent", "controller": "you", "supertypes": ["Legendary"], "types": ["Creature"]}, False),
    ("Whenever a nonartifact permanent you control enters, you gain 1 life.",
     {"of": "permanent", "controller": "you", "notTypes": ["Artifact"]}, False),
    ("Whenever a creature an opponent controls enters, you gain 1 life.",
     {"of": "permanent", "controller": "opponent", "types": ["Creature"]}, False),
    ("Whenever a creature token you control enters, you gain 1 life.",
     {"of": "permanent", "controller": "you", "token": True, "types": ["Creature"]}, False),
    ("Whenever a land enters the battlefield, you gain 1 life.", {"of": "permanent", "types": ["Land"]}, False),
    ("Whenever another permanent you control enters, you gain 1 life.",
     {"of": "permanent", "other": True, "controller": "you"}, False),
    ("Whenever one or more other creatures you control enter, draw a card.",
     {"of": "permanent", "other": True, "controller": "you", "types": ["Creature"]}, True),
    ("Whenever one or more tokens you control enter, draw a card.",
     {"of": "permanent", "controller": "you", "token": True}, True),
    ("Whenever one or more creature tokens you control enter, draw a card.",
     {"of": "permanent", "controller": "you", "token": True, "types": ["Creature"]}, True),
    ("Whenever one or more Elves you control enter, you gain 2 life.",
     {"of": "permanent", "controller": "you", "subtypes": ["Elf"]}, True),
])
def test_the_source_words(text, source, one_or_more):
    built = _build(text)
    assert isinstance(built, dict), built
    trigger = {"on": "entersBattlefield", "source": source}
    if one_or_more:
        trigger["oneOrMore"] = True
    assert built["trigger"] == trigger


@pytest.mark.parametrize("body,effect", [
    ("you gain 3 life", {"node": "gainLife", "target": "you", "amount": 3}),
    ("draw two cards", {"node": "draw", "target": "you", "count": 2}),
    ("you lose 1 life", {"node": "loseLife", "target": "you", "amount": 1}),
    ("each opponent loses 2 life", {"node": "loseLife", "target": "eachOpponent", "amount": 2}),
    ("each player loses 1 life", {"node": "loseLife", "target": "eachPlayer", "amount": 1}),
    ("~ deals 2 damage to each opponent", {"node": "damage", "target": "eachOpponent", "amount": 2}),
    ("this creature deals 1 damage to each player", {"node": "damage", "target": "eachPlayer", "amount": 1}),
])
def test_the_effects(body, effect):
    built = _build(f"Whenever another creature enters, {body}.")
    assert built["effects"] == [effect]


def test_a_compiled_watcher_card_is_supported_by_the_oracle():
    card = {"oracle_id": "probe-watch", "name": "Watch Probe", "mana_cost": "{1}{W}", "type_line": "Creature — Human",
            "oracle_text": "Whenever one or more other creatures you control enter, you gain 1 life.",
            "power": "1", "toughness": "1", "color_identity": ["W"], "layout": "normal", "set": "tst",
            "set_type": "expansion", "games": ["paper"]}
    rec = judge_card("Watch Probe", card, ORACLE, SCHEMA, DSL, False, MANIFEST)
    assert rec["compilerVerdict"] == "supported", rec


# ------------------------------------------------------------------ named refusals (read in full, manifest can't say it)

def test_a_stats_filter_is_refused_by_name_before_dsl_0_26_and_read_from_it():
    text = "Whenever another creature you control with power 2 or less enters, you gain 1 life."
    got = build_watcher_enters(re.match(REGEX, text, re.IGNORECASE), None, "0.25")
    assert isinstance(got, Refused) and got.construct == "trigger_watcher_field" and got.reason.startswith("stats")
    got = _build(text)                       # watcherSource.fieldsSince: stats from 0.26 (engine 0.3.37)
    assert got["trigger"]["source"]["stats"] == [{"stat": "power", "op": "<=", "value": 2}]
    sentences = ["Whenever another creature you control with power 2 or less enters, you gain 1 life."]
    pat, m = match_pattern(sentences[0], DSL)
    assert pat["id"] == "P052_watcher_enters"


def test_a_manifest_without_watchers_refuses_the_event():
    man = copy.deepcopy(MANIFEST)
    del man["v06"]["watcherSource"]
    got = _build("Whenever another creature enters, you gain 1 life.", man)
    assert isinstance(got, Refused) and got.construct == "trigger_watcher_event"


def test_a_manifest_without_one_or_more_refuses_the_plural():
    man = copy.deepcopy(MANIFEST)
    del man["v06"]["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]["oneOrMore"]
    assert isinstance(_build("Whenever one or more creatures enter, you gain 1 life.", man), Refused)
    assert isinstance(_build("Whenever a creature enters, you gain 1 life.", man), dict)


@pytest.mark.parametrize("field,text", [
    ("other", "Whenever another creature enters, you gain 1 life."),
    ("token", "Whenever a nontoken creature enters, you gain 1 life."),
    ("controller", "Whenever a creature you control enters, you gain 1 life."),
    ("subtypes", "Whenever a Zombie enters, you gain 1 life."),
])
def test_a_watcher_field_the_manifest_drops_is_refused_by_name(field, text):
    man = copy.deepcopy(MANIFEST)
    man["v06"]["watcherSource"]["fields"].remove(field)
    got = _build(text, man)
    assert isinstance(got, Refused) and got.construct == "trigger_watcher_field" and got.reason.startswith(field)


def test_an_effect_player_the_manifest_drops_is_refused_by_name():
    man = copy.deepcopy(MANIFEST)
    man["v06"]["triggerShapes"]["loseLife"].remove("eachOpponent")
    got = _build("Whenever another creature enters, each opponent loses 1 life.", man)
    assert isinstance(got, Refused) and got.construct == "trigger_watcher_effect"


def test_a_refused_sentence_keeps_the_card_out():
    card = {"oracle_id": "probe-mentor", "name": "Mentor Probe", "mana_cost": "{W}", "type_line": "Creature — Human",
            "oracle_text": "Whenever another creature you control with power 2 or less enters, draw a card.",
            "power": "1", "toughness": "1", "color_identity": ["W"], "layout": "normal", "set": "tst",
            "set_type": "expansion", "games": ["paper"]}
    built, residue = compile_card(card, "0.25", MANIFEST)      # stats joined the watcher at 0.26
    assert built is None and residue


# ------------------------------------------------------------------ unread words build nothing

@pytest.mark.parametrize("text", [
    "Whenever another creature you control enters, you may gain 1 life.",          # "you may": no optional slot
    "Whenever another white creature you control enters, you gain 1 life.",        # a colour: no selector field
    "Whenever another Warrior your team controls enters, you gain 1 life.",        # "your team"
    "Whenever another creature you control enters, put a +1/+1 counter on it.",    # an effect not read here
    "Whenever another creature you control enters, you gain 1 life and draw a card.",  # two effects
    "Whenever a creature enter, you gain 1 life.",                                 # number agreement
    "Whenever one or more creatures enters, you gain 1 life.",
    "Whenever one or more Dwarfs you control enter, draw a card.",                 # not the table's plural
    "Whenever a planeswalker you control enters, you gain 1 life.",                # not a selector type
    "Whenever a creature named Bob enters, you gain 1 life.",                      # `named` stays out
    "Whenever a creature you control enters from your graveyard, you gain 1 life.",
    "Whenever another creature you control enters, you gain life equal to its toughness.",
    "Whenever another creature you control enters, target player loses 1 life.",
])
def test_unread_wording_builds_nothing(text):
    pat, m = match_pattern(text, DSL)
    if pat is not None and pat["id"] == "P052_watcher_enters":
        assert build_watcher_enters(m) is None


def test_the_watcher_is_not_emitted_before_0_9():
    pat, _m = match_pattern("Whenever another creature enters, you gain 1 life.", "0.8")
    assert pat is None or pat["id"] != "P052_watcher_enters"


def test_the_card_itself_entering_is_not_a_watcher():
    assert _build("Whenever ~ enters, you gain 1 life.") == "no-match"
    assert _build("When this creature enters, you gain 1 life.") == "no-match"
