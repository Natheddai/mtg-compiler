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
    assert "type:Planeswalker" in b("", "Planeswalker — Ajani")
    assert b("", "Enchantment") == frozenset()                       # listed since 0.3.6
    assert b("", "Enchantment — Aura") == {"subtype:Aura"}           # v06.unimplementedSubtypes
    assert b("", "Enchantment — Saga") == {"subtype:Saga"}
    assert b("", "Artifact — Equipment") == frozenset()              # negative: the rule binds Enchantments only
    assert b("", "Artifact Land") == {"type:multiple"}               # the oracle wants exactly one card type
    assert b("", "Enchantment Creature — Elf") == {"type:multiple"}
    assert "type:Artifact" not in b("", "Artifact — Equipment")  # listed since 0.3.5
    assert "subtype:Frobnitz" in b("", "Creature — Frobnitz")
    assert b("", "Creature — Dwarf") == frozenset()
    assert b("", "Legendary Creature — Dwarf") == frozenset()


def test_a_multi_face_card_is_one_layout_blocker():
    assert b("", "Creature — Dwarf // Sorcery") == {"layout:multi-face"}


def test_a_keyword_the_manifest_lacks_is_named_after_the_cards_own_keyword_list():
    # (equip was the example until 0.3.5, which implements it as a keyword ability)
    assert b("Prowess", "Creature — Dwarf", keywords=["Prowess"]) == {"keyword:prowess"}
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
    assert b("Sacrifice a creature: Draw a card.") == {"cost:sacrifice a creature"}   # no listed selector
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


def test_one_away_groups_the_cards_with_exactly_one_blocker_by_that_blocker():
    cards = {"A": frozenset({"x"}), "B": frozenset({"x"}), "C": frozenset({"x", "y"}), "D": frozenset(),
             "E": frozenset({"y"}), "F": frozenset({"z"})}
    assert ur.one_away(cards) == [("x", ["A", "B"]), ("y", ["E"]), ("z", ["F"])]
    assert ur.one_away({"C": frozenset({"x", "y"}), "D": frozenset()}) == []          # two blockers and covered: neither
    assert ur.one_away({"b": frozenset({"k"}), "a": frozenset({"k"}), "c": frozenset({"j"}), "d": frozenset({"j"})}) == \
        [("j", ["c", "d"]), ("k", ["a", "b"])]                                         # equal sizes: by key, names sorted


def test_the_report_lists_one_blocker_away_cards_by_blocker():
    cards = {"A": frozenset({"x"}), "B": frozenset({"x"}), "C": frozenset({"x", "y"}), "D": frozenset()}
    text = ur.render(cards, {"deck": ["A", "B", "C", "D"]}, "x.json")
    sec = text.split("## One blocker away")[1]
    assert "2 cards" in sec.splitlines()[0] and "| `x` | 2 | A, B |" in sec
    assert "C" not in sec.split("| `x` | 2 | A, B |")[1]


# ------------------------------------------------------------------ the committed report

def test_the_committed_report_is_what_the_tool_writes_now(tmp_path):
    out = tmp_path / "r.md"
    assert ur.main(["--decks", DECKS, "--oracle", *ORACLE, "--capabilities", str(ROOT / f"capabilities-{ENGINE_VERSION}.json"),
                    "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == (ROOT / "output" / "v06" / "unlock-ranking.md").read_text(encoding="utf-8")


def test_the_report_has_the_curve_the_raw_table_and_the_deck_split():
    text = (ROOT / "output" / "v06" / "unlock-ranking.md").read_text(encoding="utf-8")
    assert text.count("\n| ") and "## Greedy unlock curve (top 10)" in text
    curve = text.split("## Greedy unlock curve")[1].split("## Top 20")[0]
    assert sum(1 for ln in curve.splitlines() if ln.startswith("| ") and ln.split("|")[1].strip().isdigit()) == 10
    raw = text.split("## Top 20")[1].split("## One blocker away")[0]
    assert sum(1 for ln in raw.splitlines() if ln.startswith("| ") and ln.split("|")[1].strip().isdigit()) == 20
    for slug in ("dain", "frodo", "vrondiss"):
        assert f"| {slug} |" in text


def test_the_report_is_deterministic():
    cards, decks, _ = _deck_rows()
    a = ur.render(cards, decks, "x.json")
    assert a == ur.render(dict(reversed(list(cards.items()))), decks, "x.json")


# ------------------------------------------------------------------ engine 0.3.5 (AE): equip and host statics

EQUIP = "Equip {2}"
ART = "Artifact — Equipment"


def _caps():
    return copy.deepcopy(MANIFEST)


def test_equip_with_a_mana_cost_is_covered_because_the_manifest_lists_the_keyword_ability():
    kw = MANIFEST["v06"]["abilityKinds"]["keyword"]
    assert "equip" in kw["fields"]["keyword"]["implemented"] and "mana" in kw["costsImplemented"]
    assert b(EQUIP, ART, keywords=["Equip"]) == frozenset()
    assert b("Equip {1}{R}", ART, keywords=["Equip"]) == frozenset()


def test_equip_is_a_keyword_blocker_again_when_the_manifest_does_not_list_it():
    m = _caps()
    m["v06"]["abilityKinds"]["keyword"]["fields"]["keyword"]["implemented"] = []
    assert b(EQUIP, ART, keywords=["Equip"], manifest=m) == {"keyword:equip"}
    assert pb.coverage(EQUIP, "Test Card", ART, m) == (0, 1)


def test_equip_is_not_covered_when_its_cost_kind_is_not_listed():
    m = _caps()
    m["v06"]["abilityKinds"]["keyword"]["costsImplemented"] = ["tap"]
    assert b(EQUIP, ART, keywords=["Equip"], manifest=m) != frozenset()
    assert pb.coverage(EQUIP, "Test Card", ART, m) == (0, 1)


@pytest.mark.parametrize("line", [
    "Equip Dwarf {1}", "Equip legendary creature {3}", "Equip—Discard a card", "Equip {T}", "Equip",
])
def test_an_equip_form_without_a_shape_is_unparsed_not_a_missing_keyword(line):
    got = b(line, ART, keywords=["Equip"])
    assert got and not any(k.startswith("keyword:") for k in got), got
    assert any(k.startswith("unparsed:equip") for k in got), got


def test_a_host_pt_static_is_covered_only_where_the_manifest_marks_the_node():
    assert b("Equipped creature gets +2/+2.", ART) == frozenset()
    assert b("Equipped creature gets -1/-1.", ART) == frozenset()
    m = _caps()
    del m["v06"]["staticNodes"]["modifyPT"]["hostAffected"]
    assert b("Equipped creature gets +2/+2.", ART, manifest=m) == {"unparsed:equipped creature gets +N/+N"}


def test_a_host_keyword_static_is_covered_for_one_or_two_keywords():
    assert b("Equipped creature has flying.", ART) == frozenset()
    assert b("Equipped creature has deathtouch and lifelink.", ART) == frozenset()
    assert b("Equipped creature has first strike and trample.", ART) == frozenset()
    m = _caps()
    del m["v06"]["staticNodes"]["grantKeyword"]["hostAffected"]
    assert b("Equipped creature has flying.", ART, manifest=m) == {"unparsed:equipped creature has flying"}


def test_host_statics_need_the_host_word_in_the_manifest():
    m = _caps()
    del m["v06"]["selector"]["shorthands"]["staticAffected"]["equippedCreature"]
    assert b("Equipped creature gets +2/+2.", ART, manifest=m) != frozenset()
    assert b("Equipped creature has flying.", ART, manifest=m) != frozenset()


@pytest.mark.parametrize("line", [
    "Enchanted creature gets +1/+1.",               # an Aura: the host word is not in the manifest
    "Enchanted creature has flying.",
    "Equipped creature gets +1/+1 and has flying.",  # two effects in one line: no shape
    "Equipped creature has ward {1}.",              # a keyword with a cost
    "Equipped creature has zzzzz.",                 # not a manifest keyword
    "Equipped creature has flying and zzzzz.",      # one unknown word blocks the line
    "Equipped creature gets +X/+X.",
    "Creatures you control get +1/+1.",
    "Equipped creature gets +1/+1 until end of turn.",
])
def test_host_static_negatives_stay_blocked(line):
    got = b(line, ART)
    assert got and all(k.startswith("unparsed:") for k in got), (line, got)


def test_a_host_static_is_not_a_blocker_on_a_card_with_an_unlisted_type():
    assert b("Equipped creature gets +2/+2.", "Planeswalker") == {"type:Planeswalker"}


def test_the_report_names_every_fully_covered_card():
    cards = {"A": frozenset(), "B": frozenset({"x"}), "C": frozenset()}
    text = ur.render(cards, {"d": ["A", "B", "C"]}, "m.json")
    assert "## Fully covered cards (2)\n\nA, C\n" in text


# ------------------------------------------------------------------ sacrifice-self cost and "any color"

def test_sacrifice_self_is_a_covered_activated_cost_when_the_manifest_lists_it():
    kind = MANIFEST["v06"]["costs"]["kinds"]["sacrifice"]
    assert "self" in kind["objectScope"] and "activated" in kind["positions"]
    assert b("Sacrifice ~: Draw a card.") == frozenset()
    assert b("{1}, {T}, Sacrifice ~: Draw a card.") == frozenset()
    # "this <type>" reaches the recogniser already as "~" (oracle_clean)
    assert b("Sacrifice this artifact: Draw a card.", ART) == frozenset()
    assert b("Sacrifice this permanent: You gain 2 life.", "Creature — Dwarf") == frozenset()


@pytest.mark.parametrize("line", [
    "Sacrifice a creature: Draw a card.",
    "Sacrifice another creature: Draw a card.",
    "Sacrifice two artifacts: Draw a card.",
    "Sacrifice target creature: Draw a card.",
])
def test_a_sacrifice_cost_with_any_other_selector_stays_blocked(line):
    got = b(line)
    assert got and all(k.startswith("cost:") for k in got), (line, got)


def test_the_sacrifice_cost_follows_the_manifest():
    m = _caps()
    ak = m["v06"]["abilityKinds"]["activated"]
    ak["costsImplemented"] = [c for c in ak["costsImplemented"] if c != "sacrifice"]
    assert b("Sacrifice ~: Draw a card.", manifest=m) == {"cost:sacrifice ~"}
    m = _caps()
    m["v06"]["costs"]["kinds"]["sacrifice"]["objectScope"] = []
    assert b("Sacrifice ~: Draw a card.", manifest=m) == {"cost:sacrifice ~"}
    m = _caps()
    m["v06"]["costs"]["kinds"]["sacrifice"]["positions"] = []
    assert b("Sacrifice ~: Draw a card.", manifest=m) == {"cost:sacrifice ~"}


def test_add_one_mana_of_any_color_is_covered_by_or_colors_with_all_five_colours():
    assert b("{T}: Add one mana of any color.", "Artifact") == frozenset()
    assert b("{T}: Add one mana of any color.", "Land") == frozenset()


@pytest.mark.parametrize("line", [
    "{T}: Add one mana of any color in your commander's color identity.",
    "{T}: Add one mana of any type.",
    "{T}: Add one mana of any one color.",
    "{T}: Add two mana of any color.",
    "{T}: Add one mana of any color that a land you control could produce.",
])
def test_the_other_any_color_mana_wordings_stay_blocked(line):
    got = b(line, "Land")
    assert got and all(k.startswith("unparsed:") or k.startswith("effect:") for k in got), (line, got)


def test_any_color_mana_follows_the_manifest():
    m = _caps()
    del m["v06"]["effects"]["addMana"]["slots"]["orColors"]
    assert b("{T}: Add one mana of any color.", "Land", manifest=m) != frozenset()
    m = _caps()
    m["v06"]["effects"]["addMana"]["slots"]["orColors"]["values"] = ["W", "U", "B", "R"]   # green missing
    assert b("{T}: Add one mana of any color.", "Land", manifest=m) != frozenset()


def test_pay_n_life_cost_unblocks_and_other_life_costs_stay_blocked_in_the_ranking():
    assert b("Pay 2 life: Draw a card.", ART) == frozenset()
    assert b("{T}, Pay 1 life: Add {B}.", "Land") == frozenset()
    for line in ("Pay X life: Draw a card.", "Pay half your life, rounded up: Draw a card."):
        got = b(line, ART)
        assert got and all(k.startswith(("cost:", "unparsed:")) for k in got), (line, got)
    assert b("This land enters tapped.", "Land") != frozenset()          # no enters-tapped replacement yet (C3, C4)


# ------------------------------------------------------------------ watcher triggers (engine 0.3.7, slice E1)

def test_a_watcher_trigger_unblocks_and_names_what_the_manifest_lacks():
    line = "Whenever another nontoken creature you control dies, draw a card."
    many = "Whenever one or more other creatures you control enter, you gain 1 life."
    assert b(line) == frozenset() and b(many) == frozenset()
    m = _caps()
    del m["v06"]["watcherSource"]
    assert b(line, manifest=m) == {"trigger:watcherSource"}
    m = _caps()
    m["v06"]["watcherSource"]["events"].remove("dies")
    assert b(line, manifest=m) == {"trigger:dies"}
    m = _caps()
    m["v06"]["watcherSource"]["fields"].remove("token")
    assert b(line, manifest=m) == {"trigger:watcher token"}
    assert b("Whenever another creature you control dies, draw a card.", manifest=m) == frozenset()
    m = _caps()
    del m["v06"]["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]["oneOrMore"]
    assert b(many, manifest=m) == {"trigger:oneOrMore"}
    assert b(line, manifest=m) == frozenset()


def test_a_watcher_with_an_unexpressible_effect_blocks_on_the_effect_not_the_trigger():
    got = b("Whenever another creature you control dies, destroy target creature.")
    assert got and not any(k.startswith("trigger:") for k in got), got


# ------------------------------------------------------------------ attacks and combat damage (engine 0.3.8, slice E2)

E2_LINES = [
    "Whenever equipped creature attacks, draw a card.",
    "Whenever equipped creature dies, draw a card.",
    "Whenever equipped creature deals combat damage to a player, draw a card.",
    "Whenever ~ deals combat damage to an opponent, draw a card.",
    "Whenever another creature you control attacks, draw a card.",
    "Whenever one or more creatures you control attack, draw a card.",
    "Whenever ~ enters or attacks, draw a card.",
    "Whenever another legendary creature you control dies, draw a card.",
    "Whenever another Dwarf you control dies, draw a card.",
    "Whenever a creature an opponent controls dies, you gain 1 life.",
]


@pytest.mark.parametrize("line", E2_LINES)
def test_e2_triggers_have_no_blockers(line):
    assert b(line, ART) == frozenset(), line


def test_what_the_manifest_lacks_for_e2_is_named_per_field():
    dmg = "Whenever equipped creature deals combat damage to a player, draw a card."
    m = _caps()
    del m["v06"]["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]["combat"]
    assert b(dmg, ART, manifest=m) == {"trigger:combat"}
    assert b("Whenever ~ deals combat damage to a player, draw a card.", manifest=m) == {"trigger:combat"}
    assert b("Whenever another creature you control attacks, draw a card.", manifest=m) == frozenset()
    m = _caps()
    del m["v06"]["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]["recipient"]
    assert b(dmg, ART, manifest=m) == {"trigger:recipient"}
    m = _caps()
    m["v06"]["watcherSource"]["events"].remove("attacks")
    assert b("Whenever another creature you control attacks, draw a card.", manifest=m) == {"trigger:attacks"}
    assert b("Whenever ~ attacks, draw a card.", manifest=m) == frozenset()
    m = _caps()
    m["v06"]["watcherSource"]["fields"].remove("relation")
    assert b("Whenever equipped creature dies, draw a card.", ART, manifest=m) == {"trigger:watcher relation"}
    m = _caps()
    m["triggerEvents"].remove("attacks")
    assert b("Whenever ~ enters or attacks, draw a card.", manifest=m) == {"trigger:attacks"}
    assert b("Whenever ~ enters, draw a card.", manifest=m) == frozenset()
    m = _caps()
    m["v06"]["watcherSource"]["fields"].remove("supertypes")
    assert b("Whenever another legendary creature you control dies, draw a card.", manifest=m) == {"trigger:watcher supertypes"}
    m = _caps()
    m["v06"]["watcherSource"]["fields"].remove("subtypes")
    assert b("Whenever another Dwarf you control dies, draw a card.", manifest=m) == {"trigger:watcher subtypes"}
    m = _caps()
    m["v06"]["selector"]["fields"]["controller"]["values"].remove("opponent")
    assert b("Whenever a creature an opponent controls dies, you gain 1 life.", manifest=m) == {"trigger:watcher controller"}


def test_a_keyword_on_the_watched_creature_is_its_own_blocker():
    assert b("Whenever another creature you control with flying dies, draw a card.") == {"trigger:watcher keyword"}


def test_one_or_more_of_a_subtype_is_named_because_the_round_trip_cannot_write_the_plural():
    assert b("Whenever one or more Dwarves you control attack, draw a card.") == {"trigger:watcher subtypes plural"}
    assert b("Whenever another Dwarf you control attacks, draw a card.") == frozenset()           # singular is fine
    assert b("Whenever one or more creatures you control attack, draw a card.") == frozenset()    # a type plural is fine


def test_e2_negatives_keep_their_generic_blocker():
    assert b("Whenever equipped creature deals combat damage to a creature, draw a card.", ART) == \
        {"trigger:whenever equipped creature deals combat damage to a creature"}
    assert b("Whenever equipped creature enters, draw a card.", ART) == {"trigger:whenever equipped creature enters"}
    assert b("Whenever ~ enters or dies, draw a card.") == {"trigger:whenever ~ enters or dies"}
    assert b("Whenever a player dies, draw a card.") == {"trigger:whenever a player dies"}


# ------------------------------------------------------------------ short-name self-references

def test_a_legendary_short_name_in_the_text_is_its_own_blocker_and_the_line_is_named_as_if_it_said_tilde():
    name = "Dwalin, Weaponmaster"
    assert b("Whenever Dwalin enters or attacks, draw a card.", name=name) == {"name:short-reference"}
    got = b("Whenever Dwalin enters or attacks, destroy target creature.", name=name)
    assert "name:short-reference" in got and not any(k.startswith("trigger:") for k in got), got
    assert b("Equipped creature gets +1/+1.\nWhenever Dwalin attacks, draw a card.", ART, name=name) == {"name:short-reference"}


def test_the_short_name_blocker_needs_the_name_in_a_line():
    name = "Dwalin, Weaponmaster"
    assert b("Whenever ~ enters or attacks, draw a card.", name=name) == frozenset()
    assert b("Whenever Dwalin, Weaponmaster enters or attacks, draw a card.", name=name) == frozenset()   # the full name is substituted
    assert b("Whenever a Dwalinesque creature attacks, draw a card.", name=name) != {"name:short-reference"}
    assert b("Whenever this creature attacks, draw a card.", name=name) == frozenset()
    assert b("Whenever Dwalin attacks, draw a card.", name="Dwalin") == frozenset()          # no comma: the whole name is substituted


def test_the_short_name_inside_reminder_text_is_not_a_reference():
    name = "Dwalin, Weaponmaster"
    assert b("Whenever ~ attacks, draw a card. (Dwalin is a Dwarf.)", name=name) == frozenset()
