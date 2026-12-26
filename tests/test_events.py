"""Combat and damage trigger events, `orOn`, a triggered pump and bushido (ruling COMPILER-2026-12-03-095205a item 2;
engine 0.3.26, DSL v0.19): P057 / P058 / P059 and `mtg_compiler/events.py`.

Every form is checked three ways: the exact DSL it emits, the compiler's schema-first oracle verdict, and the real
engine checker where a real card is judged. The ablation of each pattern is its own test: the same sentence with the
manifest entry that gates it removed must stop compiling by a named refusal (C3, C4), never be guessed.
"""

import copy
import gzip
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mtg_compiler import events, patterns  # noqa: E402
from mtg_compiler.normalize import substitute_tilde  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.roundtrip_v06 import render_ability  # noqa: E402
from mtg_compiler.search import Refused  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402
from deck_report import compile_card, judge_card  # noqa: E402
from conftest import require_checker_or_skip  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.47.json").read_text(encoding="utf-8"))
DSL = MANIFEST["dsl"]
ORACLE = ManifestOracle(MANIFEST)

SELF = {"self": True}
YOU = {"controller": "you", "of": "player"}
PUMP = lambda n, m: {"node": "pump", "target": SELF, "power": n, "toughness": m, "duration": "untilEndOfTurn"}  # noqa: E731


def scry(text, type_line="Creature — Human", name="Probe"):
    return {"oracle_id": "evt-" + name.lower().replace(" ", "-"), "name": name, "mana_cost": "{2}{R}",
            "type_line": type_line, "oracle_text": text, "color_identity": ["R"], "layout": "normal", "set": "tst",
            "set_type": "expansion", "games": ["paper"], "power": "2", "toughness": "2",
            "legalities": {"commander": "legal"}}


def compiled(text, type_line="Creature — Human", name="Probe", manifest=MANIFEST):
    return compile_card(scry(text, type_line, name), DSL, manifest)


def abilities(text, **kw):
    card, residue = compiled(text, **kw)
    assert residue == [], residue
    return [a for a in card["abilities"] if a.get("kind") != "keyword" or a.get("keyword") == "bushido"]


def trig(on, effects, source=SELF, **extra):
    return {"kind": "triggered", "trigger": {"on": on, **extra, "source": source}, "effects": effects}


def judge(text, type_line="Creature — Human", name="Probe", checker=False):
    return judge_card(name, scry(text, type_line, name), ORACLE, SCHEMA, DSL, checker, MANIFEST)


# ------------------------------------------------------------------------------------------------- bushido
@pytest.mark.parametrize("text", [
    "Bushido 5", "Bushido 5.",
    "Bushido 5 (Whenever this creature blocks or becomes blocked, it gets +5/+5 until end of turn.)"])
def test_bushido_is_the_keyword_with_n_with_or_without_reminder_text(text):
    assert abilities(text) == [{"kind": "keyword", "keyword": "bushido", "n": 5}]
    assert judge(text)["compilerVerdict"] == "supported"


def test_bushido_takes_no_costs_and_emits_no_trigger_of_its_own():
    # `bushidoTakesNoCosts`, and the engine expands the keyword: a spelled-out trigger would be a third trigger.
    card, _ = compiled("Bushido 2")
    assert card["abilities"] == [{"kind": "keyword", "keyword": "bushido", "n": 2}]
    assert all("costs" not in a for a in card["abilities"])


@pytest.mark.parametrize("text", ["Bushido", "Bushido 0", "Bushido X", "Bushido 1, flying", "Bushido 5 and 6"])
def test_bushido_with_anything_else_is_residue(text):
    card, residue = compiled(text)
    assert card is None or not card.get("abilities")
    assert residue


def test_konda_compiles_and_passes_the_engine_checker():
    require_checker_or_skip()
    row = next(r for r in (json.loads(x) for x in gzip.open(
        next((ROOT / "data" / "oracle").glob("oracle-cards-*.jsonl.gz")), "rt", encoding="utf-8"))
        if r["name"] == "Konda, Lord of Eiganjo")
    rec = judge_card("Konda, Lord of Eiganjo", row, ORACLE, SCHEMA, DSL, True, MANIFEST)
    assert rec["fullySupported"] and rec["residue"] == [] and rec["checkerVerdict"] == "pass", rec


# ------------------------------------------------------------------------------------------------- self triggers
@pytest.mark.parametrize("text,on,or_on", [
    ("Whenever ~ blocks, draw a card.", "blocks", None),
    ("Whenever ~ becomes blocked, draw a card.", "becomesBlocked", None),
    ("Whenever ~ is dealt damage, draw a card.", "isDealtDamage", None),
    ("Whenever ~ blocks or becomes blocked, draw a card.", "blocks", ["becomesBlocked"]),
    ("Whenever ~ enters or attacks, draw a card.", "entersBattlefield", ["attacks"]),
    ("When ~ enters the battlefield or attacks, draw a card.", "entersBattlefield", ["attacks"]),
    ("Whenever ~ dies or leaves the battlefield, draw a card.", "dies", ["leavesBattlefield"]),
])
def test_a_self_trigger_on_one_or_several_events(text, on, or_on):
    extra = {"orOn": or_on} if or_on else {}
    draw = {"node": "draw", "target": YOU, "count": 1}
    assert abilities(text) == [trig(on, [draw], **extra)]
    assert judge(text)["compilerVerdict"] == "supported"


def test_a_pronoun_right_after_the_trigger_is_the_card_for_every_event_phrase():
    for ev in ("blocks", "becomes blocked", "is dealt damage", "blocks or becomes blocked", "enters or attacks"):
        assert substitute_tilde(f"Whenever Probe {ev}, it gets +1/+1 until end of turn.", "Probe") \
            == f"Whenever ~ {ev}, ~ gets +1/+1 until end of turn."
    # not a pronoun that follows something else
    assert substitute_tilde("Whenever ~ blocks, you gain 1 life, then it dies.", "Probe").endswith("then it dies.")


def test_a_triggered_pump_on_self():
    assert abilities("Whenever ~ blocks or becomes blocked, it gets +2/+3 until end of turn.") == [
        trig("blocks", [PUMP(2, 3)], orOn=["becomesBlocked"])]
    assert abilities("Whenever ~ attacks, it gets +1/+1 until end of turn.") == [trig("attacks", [PUMP(1, 1)])]


def test_a_computed_amount_rides_on_an_or_trigger():
    # Dáin's clause on "enters or attacks": the same amounts grammar, no new rule.
    out = abilities("Whenever ~ enters or attacks, ~ deals damage equal to the number of Dwarves you control to each opponent.")
    assert out[0]["trigger"] == {"on": "entersBattlefield", "orOn": ["attacks"], "source": SELF}
    assert out[0]["effects"][0]["amount"]["kind"] == "count"
    assert judge("Whenever ~ enters or attacks, ~ deals damage equal to the number of Dwarves you control to each opponent.")[
        "compilerVerdict"] == "supported"


@pytest.mark.parametrize("text", [
    "Whenever ~ blocks or blocks, draw a card.",                       # the same event twice
    "Whenever ~ is dealt combat damage, draw a card.",                 # `combat` is dealsDamage-only
    "Whenever ~ blocks or becomes blocked, it gets +X/+X until end of turn.",   # a variable pump: not read
    "Whenever ~ blocks or becomes blocked, it gets -X/-X until end of turn.",   # a variable negative pump: not read
    "Whenever ~ blocks or becomes blocked, it gets +1/+1.",            # no duration: not read
    "Whenever ~ blocks and becomes blocked, draw a card.",             # "and" is not "or"
])
def test_unread_words_leave_the_sentence_as_residue(text):
    card, residue = compiled(text)
    assert residue and (card is None or not card.get("abilities"))


# ------------------------------------------------------------------------------------------------- watchers
@pytest.mark.parametrize("text,on,source", [
    ("Whenever a creature you control blocks, you gain 1 life.", "blocks",
     {"of": "permanent", "controller": "you", "types": ["Creature"]}),
    ("Whenever another creature you control becomes blocked, you gain 1 life.", "becomesBlocked",
     {"of": "permanent", "other": True, "controller": "you", "types": ["Creature"]}),
    ("Whenever a Dragon you control is dealt damage, you gain 1 life.", "isDealtDamage",
     {"of": "permanent", "controller": "you", "subtypes": ["Dragon"]}),
])
def test_a_watcher_of_blocks_becomes_blocked_or_is_dealt_damage(text, on, source):
    gain = {"node": "gainLife", "target": YOU, "amount": 1}
    assert abilities(text) == [trig(on, [gain], source=source)]
    assert judge(text)["compilerVerdict"] == "supported"


def test_a_watcher_may_pump_the_card_itself():
    out = abilities("Whenever another creature you control blocks, ~ gets +1/+1 until end of turn.")
    assert out[0]["effects"] == [PUMP(1, 1)]


@pytest.mark.parametrize("text", [
    "Whenever one or more creatures you control block, you gain 1 life.",       # "one or more" for these events: no
    "Whenever a white creature you control blocks, you gain 1 life.",             # an unread word
])
def test_watcher_words_not_read_are_residue(text):
    card, residue = compiled(text)
    assert residue and (card is None or not card.get("abilities"))


@pytest.mark.parametrize("text", [
    "When ~ enters, draw a card.",
    "Whenever ~ dies, you gain 2 life.",
    "Whenever a creature you control blocks or becomes blocked, you gain 1 life.",
    "Whenever a creature you control blocks, it gets +1/+1 until end of turn.",
])
def test_sentences_these_patterns_leave_are_read_by_batch_2_only_from_dsl_0_26(text):
    """P058/P059 still do not read these (an old single event, orOn on a watcher, the watched creature's pump); batch 2's
    P074 does, from DSL 0.26 (`tests/test_batch2.py`)."""
    assert patterns.batch2.read(text, DSL)[0] == "P074_batch2_trigger"
    assert judge(text)["compilerVerdict"] == "supported"
    _card, residue = compile_card(scry(text, "Creature — Human", "Probe"), "0.25", MANIFEST)
    assert residue


# ------------------------------------------------------------------------------------------------- the dsl gate
@pytest.mark.parametrize("sentence", ["Bushido 5", "Whenever ~ blocks, draw a card.",
                                      "Whenever a creature you control blocks, you gain 1 life."])
def test_the_patterns_are_not_offered_before_dsl_0_19(sentence):
    pat, _ = patterns.match_pattern(sentence, dsl="0.18")
    assert pat is None or pat["id"] not in {"P057_keyword_bushido", "P058_self_event_trigger",
                                            "P059_watcher_combat_event"}
    pat, _ = patterns.match_pattern(sentence, dsl="0.19")
    assert pat["id"] in {"P057_keyword_bushido", "P058_self_event_trigger", "P059_watcher_combat_event"}


# ------------------------------------------------------------------------------------------------- ablations (C3)
def _ablated(mutate):
    m = copy.deepcopy(MANIFEST)
    mutate(m)
    return m


def _built(pid, sentence, manifest):
    pat, m = patterns.match_pattern(sentence, dsl="0.19")
    assert pat["id"] == pid
    if pid == "P057_keyword_bushido":
        return events.build_bushido(m, manifest)
    if pid == "P058_self_event_trigger":
        return events.build_self(m, manifest, "0.19")
    return events.build_watcher(m, manifest, "0.19")


def _tr(m):
    return m["v06"]["abilityKinds"]["triggered"]


def _tf(m):
    return _tr(m)["fields"]["trigger"]["fields"]


ABLATIONS = [
    ("P057_keyword_bushido", "Bushido 5", "keyword_bushido",
     lambda m: m["v06"]["abilityKinds"]["keyword"]["fields"]["keyword"]["implemented"].remove("bushido")),
    ("P057_keyword_bushido", "Bushido 5", "keyword_bushido",
     lambda m: m["v06"]["abilityKinds"]["keyword"]["fields"].pop("n")),
    ("P058_self_event_trigger", "Whenever ~ blocks, draw a card.", "trigger_event",
     lambda m: _tf(m)["on"]["values"].remove("blocks")),
    ("P058_self_event_trigger", "Whenever ~ becomes blocked, draw a card.", "trigger_event",
     lambda m: _tf(m)["on"]["values"].remove("becomesBlocked")),
    ("P058_self_event_trigger", "Whenever ~ is dealt damage, draw a card.", "trigger_event",
     lambda m: _tf(m)["on"]["values"].remove("isDealtDamage")),
    ("P058_self_event_trigger", "Whenever ~ enters or attacks, draw a card.", "trigger_event",
     lambda m: _tf(m).pop("orOn")),
    ("P058_self_event_trigger", "Whenever ~ enters or attacks, draw a card.", "trigger_event",
     lambda m: _tf(m)["orOn"]["values"].remove("attacks")),
    ("P058_self_event_trigger", "Whenever ~ blocks, ~ gets +1/+1 until end of turn.", "trigger_pump",
     lambda m: _tr(m)["effectsImplemented"].remove("pump")),
    ("P058_self_event_trigger", "Whenever ~ blocks, ~ gets +1/+1 until end of turn.", "trigger_pump",
     lambda m: m["v06"]["triggerShapes"]["pump"].remove("self")),
    ("P059_watcher_combat_event", "Whenever a creature you control blocks, you gain 1 life.",
     "trigger_watcher_event", lambda m: m["v06"]["watcherSource"]["events"].remove("blocks")),
    ("P059_watcher_combat_event", "Whenever a creature you control is dealt damage, you gain 1 life.",
     "trigger_watcher_event", lambda m: m["triggerEvents"].remove("isDealtDamage")),
    ("P059_watcher_combat_event", "Whenever a creature you control blocks, you gain 1 life.",
     "trigger_watcher_effect", lambda m: m["v06"]["triggerShapes"]["gainLife"].remove("you")),
]


@pytest.mark.parametrize("pid,sentence,construct,mutate", ABLATIONS)
def test_ablation_the_manifest_entry_that_gates_each_form_is_named_when_removed(pid, sentence, construct, mutate):
    assert not isinstance(_built(pid, sentence, MANIFEST), Refused) and _built(pid, sentence, MANIFEST) is not None
    refused = _built(pid, sentence, _ablated(mutate))
    assert isinstance(refused, Refused) and refused.construct == construct, refused


def test_ablation_each_pattern_removed_leaves_its_sentence_as_residue():
    for pid, sentence in (("P057_keyword_bushido", "Bushido 5"),
                          ("P058_self_event_trigger", "Whenever ~ blocks or becomes blocked, draw a card."),
                          ("P059_watcher_combat_event", "Whenever a creature you control blocks, you gain 1 life.")):
        _, residue = compiled(sentence)
        assert residue == []
        saved, fallback = list(patterns.PATTERNS), patterns.batch2.read
        try:
            patterns.PATTERNS[:] = [p for p in saved if p["id"] != pid]
            patterns.batch2.read = lambda s, dsl: None          # batch 2 reads what no pattern reads: off here
            _, residue = compiled(sentence)
        finally:
            patterns.PATTERNS[:] = saved
            patterns.batch2.read = fallback
        assert residue, pid


# ------------------------------------------------------------------------------------------------- oracle port
def _card(ab):
    return {"id": "k", "oracleId": "o-k", "name": "K", "types": ["Creature"], "power": 1, "toughness": 1,
            "abilities": [ab]}


def test_the_0_3_26_oracle_rules_effectsSince_valuesSince_and_the_n_expansion():
    bushido = _card({"kind": "keyword", "keyword": "bushido", "n": 5})
    assert ORACLE.check(bushido, "0.19").supported
    assert not ORACLE.check(bushido, "0.18").supported            # a v0.19 field and value in an older file
    # a triggered pump, judged below 0.19 with the file's own shape (no orOn, so the schema is not the reason)
    pump = _card(trig("attacks", [PUMP(1, 1)]))
    assert ORACLE.check(pump, "0.19").supported
    assert ORACLE.check(pump, "0.18").cause == "Slot"             # abilityKinds.triggered.effectsSince.pump = 0.19
    # $n is the keyword's number: the expansion is judged with it (a 0 would not be a legal pump of +0/+0 trigger)
    no_n = _card({"kind": "keyword", "keyword": "bushido"})
    assert ORACLE.check(no_n, "0.19").cause == "Constraint"       # bushidoNeedsN
    costs = _card({"kind": "keyword", "keyword": "bushido", "n": 1, "costs": [{"cost": "tap"}]})
    assert ORACLE.check(costs, "0.19").cause == "Constraint"      # bushidoTakesNoCosts
    # ablate the manifest's `effectsSince`: the pump is no longer a Slot at 0.18
    bare = copy.deepcopy(MANIFEST)
    _tr(bare).pop("effectsSince")
    assert ManifestOracle(bare).check(pump, "0.18").cause != "Slot"


def test_a_witness_for_each_new_trigger_constraint():
    def card(trigger):
        return _card({"kind": "triggered", "trigger": {"source": SELF, **trigger},
                      "effects": [{"node": "draw", "count": 1, "target": YOU}]})
    assert ORACLE.check(card({"on": "blocks", "orOn": ["becomesBlocked"]}), "0.19").supported
    assert ORACLE.check(card({"on": "upkeep", "orOn": ["attacks"]}), "0.19").cause == "Constraint"   # orOnNeedsObjectEvent
    assert ORACLE.check(card({"on": "attacks", "orOn": ["blocks"], "combat": True}), "0.19").cause == "Constraint"
    assert ORACLE.check(card({"on": "isDealtDamage", "orOn": ["dealsDamage"]}), "0.19").cause == "Constraint"


# ------------------------------------------------------------------------------------------------- round trip
def test_the_round_trip_renders_the_new_shapes():
    assert render_ability({"kind": "keyword", "keyword": "bushido", "n": 5}) == "bushido 5"
    assert render_ability(trig("entersBattlefield", [PUMP(1, 1)], orOn=["attacks"])) \
        == "whenever ~ enters or attacks, ~ gets +1/+1 until end of turn"
    assert render_ability(trig("isDealtDamage", [PUMP(1, 1)])).startswith("whenever ~ is dealt damage")
