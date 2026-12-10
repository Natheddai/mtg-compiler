"""tools/perchance_batch.py: the card list for a Perchance translation batch.

It takes the cards of the user's decks that still need a translation (the same
queue `intake-queue` builds), ranks them by how much of each card the pinned
manifest can express, and writes at most 40 as the JSON lines `intake-queue`
writes. The ranking is a heuristic to pick a useful first batch; intake is the
judge. What the engine supports is read from the manifest only (C3).
"""

import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtg_compiler import intake_v06 as iv  # noqa: E402
from mtg_compiler.decks import load_decks  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402

_spec = importlib.util.spec_from_file_location("perchance_batch", ROOT / "tools" / "perchance_batch.py")
pb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pb)

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
OWN_ORACLE = [str(ROOT / "data" / "oracle" / "corpus-oracle.json")]
DECKS = str(ROOT / "data" / "decks")
NO_STORE = "/nonexistent-store"
NO_OVERRIDES = "/nonexistent-overrides"


def covered(text, type_line="Sorcery", name="Test Card", manifest=MANIFEST):
    c, n = pb.coverage(text, name, type_line, manifest)
    return c == n and n > 0


def pick(limit=40, store=NO_STORE, overrides=NO_OVERRIDES, manifest=MANIFEST):
    return pb.select(DECKS, OWN_ORACLE, manifest, store, overrides, limit)


# ------------------------------------------------------------------ coverage: what the manifest can express

@pytest.mark.parametrize("text,type_line", [
    ("Flying, vigilance, lifelink", "Creature — Dwarf"),
    ("{T}: Add {W}.", "Land"),
    ("{T}: Add {R} or {G}.", "Land"),
    ("{3}, {T}: Draw a card.", "Creature — Dwarf"),
    ("Test Card deals 3 damage to any target.", "Instant"),
    ("Test Card deals 2 damage to each opponent.", "Sorcery"),
    ("Destroy target creature.", "Instant"),
    ("Destroy all creatures.", "Sorcery"),
    ("Counter target spell.", "Instant"),
    ("Draw two cards.", "Sorcery"),
    ("You gain 4 life.", "Instant"),
    ("Each opponent loses 2 life.", "Sorcery"),
    ("Whenever Test Card dies, you gain 2 life.", "Creature — Dwarf"),
    ("At the beginning of your upkeep, you draw a card.", "Creature — Elf"),
    ("Whenever Test Card enters, Test Card deals 1 damage to each opponent.", "Creature — Dwarf"),
    ("{R}: Test Card gets +1/+0 until end of turn.", "Creature — Dragon"),
    ("{1}{W}: Target creature gains lifelink until end of turn.", "Creature — Cleric"),
    ("{2}, {T}: Put a +1/+1 counter on target creature.", "Creature — Cleric"),
    ("Other creatures you control get +1/+1.", "Creature — Dwarf"),
])
def test_expressible_lines_are_covered(text, type_line):
    assert covered(text, type_line)


@pytest.mark.parametrize("text,type_line", [
    ("Destroy target artifact.", "Instant"),                       # narrower target than the manifest has
    ("Destroy target creature or planeswalker.", "Instant"),
    ("Test Card deals 3 damage to each creature without flying.", "Sorcery"),
    ("Draw a card, then discard a card.", "Sorcery"),
    ("Target creature gains protection from red until end of turn.", "Instant"),   # not a manifest keyword
    ("Search your library for a basic land card, put it onto the battlefield tapped, then shuffle.", "Sorcery"),
    ("This land enters tapped.", "Land"),
    ("Landfall — Whenever a land enters under your control, draw a card.", "Planeswalker"),
    ("Whenever Test Card attacks, destroy target creature.", "Creature — Dragon"),   # not a trigger shape
    ("{T}: Destroy target creature.", "Artifact"),                                   # not an activated effect
    ("Equip Dwarf {1}", "Artifact — Equipment"),                                     # no shape for a restricted equip
    ("Equipped creature gets +1/+1 and has flying.", "Artifact — Equipment"),
    ("Enchanted creature gets +1/+1.", "Artifact — Equipment"),
    ("Draw a card. You gain 2 life. Test Card deals 1 damage to any target.", "Sorcery"),   # more effects than a spell allows
    ("", "Sorcery"),
])
def test_inexpressible_lines_are_not_covered(text, type_line):
    assert not covered(text, type_line)


@pytest.mark.parametrize("text", [
    "Equip {2}", "Equip {1}{R}",
    "Equipped creature gets +2/+2.", "Equipped creature has flying.", "Equipped creature has deathtouch and lifelink.",
])
def test_equip_and_host_statics_are_covered_from_engine_0_3_5(text):
    assert covered(text, "Artifact — Equipment")
    old = copy.deepcopy(MANIFEST)
    old["v06"]["abilityKinds"]["keyword"]["fields"]["keyword"]["implemented"] = []
    for n in ("modifyPT", "grantKeyword"):
        old["v06"]["staticNodes"][n].pop("hostAffected", None)
    assert not covered(text, "Artifact — Equipment", manifest=old)


def test_sacrifice_self_cost_and_any_color_mana_are_covered_by_the_manifest():
    assert covered("Sacrifice ~: Draw a card.", "Artifact")
    assert covered("{2}, {T}, Sacrifice this artifact: Draw two cards.", "Artifact")
    assert covered("{T}: Add one mana of any color.", "Land")
    assert not covered("Sacrifice a creature: Draw a card.", "Artifact")
    assert not covered("{T}: Add one mana of any color in your commander's color identity.", "Land")
    assert not covered("{T}: Add one mana of any type.", "Land")
    old = copy.deepcopy(MANIFEST)
    old["v06"]["costs"]["kinds"]["sacrifice"]["objectScope"] = []
    del old["v06"]["effects"]["addMana"]["slots"]["orColors"]
    assert not covered("Sacrifice ~: Draw a card.", "Artifact", manifest=old)
    assert not covered("{T}: Add one mana of any color.", "Land", manifest=old)


def test_coverage_counts_lines_and_reminder_text_is_ignored():
    c, n = pb.coverage("Flying (This creature can't be blocked except by creatures with flying.)\n"
                       "Whenever Test Card dies, search your library for a card.", "Test Card", "Creature — Dwarf",
                       MANIFEST)
    assert (c, n) == (1, 2)


def test_a_card_with_no_oracle_text_left_has_nothing_to_translate():
    assert pb.coverage("({T}: Add {G}.)", "Forest", "Basic Land — Forest", MANIFEST) == (0, 0)


def _without(manifest, path, value):
    m = copy.deepcopy(manifest)
    node = m
    for k in path[:-1]:
        node = node[k]
    node[path[-1]] = [v for v in node[path[-1]] if v != value]
    return m


def test_support_is_read_from_the_manifest_not_from_the_tool():
    # Each case: the line is covered by the pinned manifest and stops being covered when
    # the manifest stops listing the one entry it depends on (C3: no hard-coded support).
    ak = ("v06", "abilityKinds")
    cases = [
        ("Draw two cards.", "Sorcery", ak + ("spell", "effectsImplemented"), "draw"),
        ("{3}, {T}: Draw a card.", "Creature", ak + ("activated", "costsImplemented"), "tap"),
        ("{3}, {T}: Draw a card.", "Creature", ak + ("activated", "costsImplemented"), "mana"),
        ("{3}, {T}: Draw a card.", "Creature", ak + ("activated", "effectsImplemented"), "draw"),
        ("Whenever Test Card dies, you gain 2 life.", "Creature", ak + ("triggered", "effectsImplemented"), "gainLife"),
        ("Whenever Test Card dies, you gain 2 life.", "Creature", ("v06", "triggerShapes", "gainLife"), "you"),
        ("Whenever Test Card dies, you gain 2 life.", "Creature", ("triggerEvents",), "dies"),
        ("Flying", "Creature", ("keywords",), "flying"),
        ("{1}{W}: Target creature gains lifelink until end of turn.", "Creature",
         ("v06", "activatedTargets", "grantKeyword"), "targetCreature"),
        ("Other creatures you control get +1/+1.", "Creature", ak + ("static", "fields", "static", "implemented"), "modifyPT"),
    ]
    for text, type_line, path, value in cases:
        assert covered(text, type_line), (text, path, value)
        assert not covered(text, type_line, manifest=_without(MANIFEST, path, value)), (text, path, value)


def test_a_spell_may_not_carry_more_effects_than_the_manifest_allows():
    two = "Draw a card. You gain 2 life."
    assert not covered(two, "Sorcery")
    m = copy.deepcopy(MANIFEST)
    m["v06"]["abilityKinds"]["spell"]["implementedEffects"] = 2
    m["v06"]["abilityKinds"]["spell"].pop("implementedEffectsMax", None)
    assert covered(two, "Sorcery", manifest=m)


def test_a_spell_over_two_lines_is_one_ability_and_counts_its_effects_across_the_lines():
    two_lines = "Draw a card.\nYou gain 2 life."
    assert not covered(two_lines, "Sorcery")                       # two effects in one spell
    m = copy.deepcopy(MANIFEST)
    m["v06"]["abilityKinds"]["spell"]["implementedEffects"] = 2
    m["v06"]["abilityKinds"]["spell"].pop("implementedEffectsMax", None)
    assert covered(two_lines, "Sorcery", manifest=m)
    assert covered("Draw a card.", "Sorcery")                      # one effect still passes


@pytest.mark.parametrize("text", [
    "Create a 1/1 white Spirit creature token with flying.",       # colour: the token shape has no slot
    "Create three 1/1 white Soldier creature tokens.",
    "Create an X/X green Elemental creature token.",              # X power/toughness
    "Create a Treasure token.",                                    # no P/T
    "Create a 2/2 Wolf creature token with \"Sacrifice this: draw a card.\"",   # quoted ability
    "Create a 2/2 Wolf creature token with haste until end of turn, then draw a card.",
    "Create a 2/2 Wolf creature token with annihilator.",         # keyword not in the slot's values
    "Create a 2/2 Nonsuch creature token.",                       # subtype not in v06.subtypes
])
def test_a_token_is_not_covered_when_the_token_shape_cannot_say_all_of_it(text):
    assert not covered(text, "Sorcery"), text


@pytest.mark.parametrize("text, subtype, keyword", [
    ("Create a 1/1 Soldier creature token.", "Soldier", None),
    ("Create two 2/2 Wolf creature tokens.", "Wolf", None),
    ("Create a 2/2 Wolf creature token with flying.", "Wolf", "flying"),
    ("Create a 2/2 Wolf creature token with flying and lifelink.", "Wolf", "lifelink"),
])
def test_a_plain_token_is_covered_and_each_part_of_it_comes_from_the_manifest(text, subtype, keyword):
    assert covered(text, "Sorcery"), text
    triple = {"node": "createToken", "target": "you", "targets": "none"}
    assert not covered(text, "Sorcery", manifest=_without(MANIFEST, ("spellTriples",), triple))
    assert not covered(text, "Sorcery", manifest=_without(MANIFEST, ("v06", "subtypes"), subtype))
    if keyword:
        slots = ("v06", "effects", "createToken", "slots", "keywords", "values")
        assert not covered(text, "Sorcery", manifest=_without(MANIFEST, slots, keyword))


# ------------------------------------------------------------------ addMana: only what the slots can carry

@pytest.mark.parametrize("text", [
    "{T}: Add {W}.",
    "{T}: Add {C}{C}.",                # one colour, amount 2
    "{T}: Add {R}{R}{R}.",
    "{T}: Add {R} or {G}.",            # orColors
    "{T}: Add {R} or {G} or {W}.",
])
def test_add_mana_that_one_colour_and_an_amount_or_orColors_can_carry_is_covered(text):
    assert covered(text, "Land")


@pytest.mark.parametrize("text", [
    "{T}: Add {R}{G}.",                        # two different colours at once: no slot holds that
    "{T}: Add {W}{U}{B}.",
    "{T}: Add {R}{R}, {R}{W}, or {W}{W}.",
    "{T}: Add {R}{G} or {W}.",
    "{1}, {T}: Add {R}{G}.",                   # Mossfire Valley, which batch 01 ranked as covered
])
def test_add_mana_with_two_colours_at_once_is_not_covered(text):
    assert not covered(text, "Land")


def test_add_mana_support_is_read_from_the_addMana_slots_of_the_manifest():
    def without(slot):
        m = copy.deepcopy(MANIFEST)
        del m["v06"]["effects"]["addMana"]["slots"][slot]
        return m
    assert covered("{T}: Add {C}{C}.", "Land") and not covered("{T}: Add {C}{C}.", "Land", manifest=without("amount"))
    assert covered("{T}: Add {R} or {G}.", "Land") and not covered("{T}: Add {R} or {G}.", "Land", manifest=without("orColors"))
    assert covered("{T}: Add {W}.", "Land", manifest=without("amount"))      # one mana needs neither
    m = copy.deepcopy(MANIFEST)
    m["v06"]["effects"]["addMana"]["slots"]["color"]["values"] = ["W", "U", "B", "R", "G"]
    assert not covered("{T}: Add {C}.", "Land", manifest=m)                    # a colour the manifest does not list


# ------------------------------------------------------------------ card types: read from the manifest

def types_ok(type_line, manifest=MANIFEST):
    return pb.types_ok(type_line, manifest)


@pytest.mark.parametrize("type_line", [
    "Creature — Dwarf Soldier", "Legendary Creature — Dwarf Noble", "Land", "Instant", "Sorcery",
    "Creature — Cat Dragon", "Land — Desert", "Legendary Land",
    "Enchantment", "Legendary Enchantment", "Enchantment — Shrine", "Artifact — Equipment",   # 0.3.6: a plain Enchantment loads
])
def test_type_lines_made_of_listed_words_are_ok(type_line):
    assert types_ok(type_line)


@pytest.mark.parametrize("type_line,field", [
    ("Planeswalker", "card type"),
    ("Enchantment — Aura", "unimplemented subtype"),             # v06.unimplementedSubtypes
    ("Enchantment — Saga", "unimplemented subtype"),
    ("Legendary Enchantment — Background", "unimplemented subtype"),
    ("Artifact Instant", "type set"),                             # the oracle: an `alone` type only by itself
    ("Kindred Creature — Elf", "card type"),                       # Kindred is not in cardTypes
    ("Legendary Planeswalker — Ajani", "card type"),
    ("Snow Land", "supertype"),
    ("Legendary Snow Creature — Elf", "supertype"),
    ("World Enchantment", "supertype"),
    ("Creature — Zzyzx", "subtype"),
    ("Creature — Dwarf Zzyzx", "subtype"),
    ("Land — Zzyzx", "subtype"),
    ("Creature — Dwarf // Creature — Elf", "faces"),
    ("", "nothing"),
])
def test_one_unlisted_word_in_any_field_makes_the_type_line_not_ok(type_line, field):
    assert not types_ok(type_line), field


def test_unimplemented_subtypes_are_read_from_the_manifest_and_only_bind_enchantments():
    assert not types_ok("Enchantment — Aura")
    m = copy.deepcopy(MANIFEST)
    m["v06"]["unimplementedSubtypes"].remove("Aura")
    assert types_ok("Enchantment — Aura", m)                   # the list decides, not the tool
    m["v06"]["unimplementedSubtypes"].append("Shrine")
    assert not types_ok("Enchantment — Shrine", m)
    del m["v06"]["unimplementedSubtypes"]
    assert types_ok("Enchantment — Saga", m)                   # an older manifest has no such list
    assert types_ok("Creature — Zzyzx", MANIFEST) is False
    m2 = copy.deepcopy(MANIFEST)
    m2["v06"]["unimplementedSubtypes"].append("Dwarf")
    assert types_ok("Creature — Dwarf", m2)                    # negative: other card types are not bound


def test_a_multi_word_subtype_is_matched_as_one_subtype():
    multi = next(s for s in MANIFEST["v06"]["subtypes"] if " " in s)
    assert types_ok(f"Creature — {multi}")
    assert types_ok(f"Creature — Dwarf {multi}")
    assert not types_ok(f"Creature — {multi} Zzyzx")


def test_apostrophes_are_normalized_as_the_manifest_says_before_subtypes_are_matched():
    assert MANIFEST["v06"]["subtypeNormalize"]
    odd = next((s for s in MANIFEST["v06"]["subtypes"] if "'" in s), None)
    if odd:
        assert types_ok("Creature — " + odd.replace("'", "\u2019"))


def test_the_type_words_are_read_from_the_manifest_not_from_the_tool():
    m = copy.deepcopy(MANIFEST)
    assert not types_ok("Planeswalker", m) and not types_ok("Snow Land", m) and not types_ok("Creature — Zzyzx", m)
    m["cardTypes"].append("Planeswalker")
    assert types_ok("Planeswalker", m) and not types_ok("Snow Land", m) and not types_ok("Creature — Zzyzx", m)
    m["supertypes"].append("Snow")
    assert types_ok("Snow Land", m) and not types_ok("Creature — Zzyzx", m)
    m["v06"]["subtypes"].append("Zzyzx")
    assert types_ok("Creature — Zzyzx", m)
    m2 = copy.deepcopy(MANIFEST)
    m2["cardTypes"].remove("Land")                       # and the other way: a listed type taken away
    assert not types_ok("Land", m2) and not types_ok("Legendary Land", m2)


def test_a_covered_line_on_a_card_of_an_unlisted_type_is_not_covered():
    # Sol Ring, Ancient Den and Arcane Encyclopedia ranked "fully covered" in batch 01 and could not load.
    assert covered("{T}: Add {W}.", "Land")
    assert covered("{T}: Add {W}.", "Artifact Land")                # since 0.3.33 (v06.cardTypeSets)
    assert not covered("Draw two cards.", "Kindred Sorcery — Elf")
    assert not covered("{3}, {T}: Draw a card.", "Planeswalker")
    assert not covered("{3}, {T}: Draw a card.", "Enchantment — Aura")
    assert not covered("Draw two cards.", "Snow Sorcery")
    assert not covered("Flying", "Creature — Zzyzx")
    assert pb.coverage("{3}, {T}: Draw a card.", "Test Card", "Planeswalker", MANIFEST) == (0, 1)


def test_a_listed_type_in_a_copy_of_the_manifest_makes_the_same_card_covered():
    m = copy.deepcopy(MANIFEST)
    m["cardTypes"].append("Planeswalker")
    assert covered("{3}, {T}: Draw a card.", "Planeswalker", manifest=m)


def test_no_fully_expressible_card_has_an_unlisted_type():
    for r in pick(limit=1000):
        c, n = pb.coverage(r["oracleText"], r["name"], r["typeLine"], MANIFEST)
        if c == n:
            assert types_ok(r["typeLine"]), r["name"]
    # Sol Ring, Ancient Den and Arcane Encyclopedia were "fully covered" on lines alone in batch 01 and
    # could not load (Artifact was unlisted). Artifact is listed since 0.3.5, so Sol Ring and Arcane
    # Encyclopedia are covered now. Ancient Den is an Artifact Land: the oracle rejects a type set of
    # two (Unimplemented) before 0.3.33; since 0.3.33 v06.cardTypeSets lets Artifact and Land combine.
    by_name = {r["name"]: r for r in pick(limit=1000)}
    assert {"Sol Ring", "Ancient Den", "Arcane Encyclopedia"} <= set(by_name)
    for n in ("Sol Ring", "Arcane Encyclopedia"):
        r = by_name[n]
        c, k = pb.coverage(r["oracleText"], r["name"], r["typeLine"], MANIFEST)
        assert c == k and types_ok(r["typeLine"]), n
    den = by_name["Ancient Den"]
    assert den["typeLine"] == "Artifact Land" and types_ok(den["typeLine"])
    c, k = pb.coverage(den["oracleText"], den["name"], den["typeLine"], MANIFEST)
    assert c == k


# ------------------------------------------------------------------ select

def test_the_list_is_capped_and_comes_from_the_users_decks_only():
    rows = pick()
    deck_names = {n for d in load_decks(DECKS) for n in d.names}
    assert 0 < len(rows) <= 40
    assert {r["name"] for r in rows} <= deck_names
    assert len(pick(limit=7)) == 7


def test_only_cards_of_the_given_decks_are_listed(tmp_path):
    d = tmp_path / "decks"
    d.mkdir()
    (d / "mini.txt").write_text("1x Sol Ring (c21) 263 [Ramp]\n1x Arcane Encyclopedia (m21) 1 [Draw]\n"
                                "1x Aerial Responder (plst) E01-2 [Lifegain]\n"
                                "1x Dáin of the Ancient Halls (hoc) 104 [Commander]\n", encoding="utf-8")
    rows = pb.select(str(d), OWN_ORACLE, MANIFEST, NO_STORE, NO_OVERRIDES, 40)
    got = {r["name"] for r in rows}
    assert got <= {"Aerial Responder", "Arcane Encyclopedia", "Sol Ring", "Dáin of the Ancient Halls"}
    assert {"Aerial Responder", "Arcane Encyclopedia", "Sol Ring"} <= got     # and nothing from the other decks


def test_basic_lands_and_cards_with_no_text_are_never_listed():
    names = {r["name"] for r in pick(limit=1000)}
    assert not names & {"Forest", "Mountain", "Plains", "Island", "Swamp"}
    for r in pick(limit=1000):
        assert pb.coverage(r["oracleText"], r["name"], r["typeLine"], MANIFEST)[1] > 0


def test_rows_are_the_rows_intake_queue_writes():
    queue = {r["oracleId"]: r for r in iv.build_queue(OWN_ORACLE, NO_STORE, NO_OVERRIDES)}
    for r in pick():
        assert r == queue[r["oracleId"]]


def test_fully_expressible_cards_come_before_the_rest():
    rows = pick(limit=1000)
    flags = [pb.coverage(r["oracleText"], r["name"], r["typeLine"], MANIFEST) for r in rows]
    full = [c == n for c, n in flags]
    assert any(full) and not all(full)
    assert full == sorted(full, reverse=True)              # all True, then all False
    rest = [(n - c) / n for (c, n), f in zip(flags, full) if not f]
    assert rest == sorted(rest)                            # then the closest to expressible first


def test_the_selection_is_deterministic_and_does_not_depend_on_input_order(tmp_path):
    first = pick()
    assert pick() == first
    rev = tmp_path / "rev.json"
    doc = json.loads(Path(OWN_ORACLE[0]).read_text(encoding="utf-8"))
    rows = doc["data"]
    doc["data"] = list(reversed(rows))
    rev.write_text(json.dumps(doc), encoding="utf-8")
    assert pb.select(DECKS, [str(rev)], MANIFEST, NO_STORE, NO_OVERRIDES, 40) == first


def test_a_card_with_an_accepted_store_entry_or_an_override_is_left_out(tmp_path):
    first = pick()
    store, over = tmp_path / "store", tmp_path / "overrides"
    store.mkdir(); over.mkdir()
    (store / f"{first[0]['oracleTextSha256']}.json").write_text("{}", encoding="utf-8")
    (over / f"{first[1]['oracleId']}.json").write_text("{}", encoding="utf-8")
    again = pick(store=str(store), overrides=str(over))
    ids = {r["oracleId"] for r in again}
    assert first[0]["oracleId"] not in ids and first[1]["oracleId"] not in ids
    assert len(again) == 40                                 # the gap is filled from further down
    assert {r["oracleId"] for r in first[2:]} <= ids        # and nothing else moved out


def test_the_list_is_varied_not_forty_of_the_same_kind():
    """Fully expressible cards are taken one kind-of-ability group at a time: the first
    N of them (N = number of groups) all differ in the kinds of ability they use.
    Uses the precon decks, which have enough fully covered cards for several groups."""
    rows = pb.select(str(ROOT / "data" / "decks-precon"), [str(ROOT / "data" / "oracle" / "precon-oracle.json")],
                     MANIFEST, NO_STORE, NO_OVERRIDES, 1000)
    full = [r for r in rows if (lambda c: c[0] == c[1])(pb.coverage(r["oracleText"], r["name"], r["typeLine"], MANIFEST))]
    sigs = [pb.kinds_of(r["oracleText"], r["name"], r["typeLine"], MANIFEST) for r in full]
    groups = len(set(sigs))
    assert groups >= 3
    assert len(set(sigs[:groups])) == groups


def test_the_ranking_follows_the_manifest():
    # Skyship Stalker is fully covered through its activated pump and grantKeyword abilities.
    # With the manifest saying the engine implements no activated pump, it must leave the full group.
    def is_full(r, m):
        c, n = pb.coverage(r["oracleText"], r["name"], r["typeLine"], m)
        return c == n

    base = pick(limit=1000)
    stalker = next(r["oracleId"] for r in base if r["name"] == "Skyship Stalker")
    assert is_full(next(r for r in base if r["oracleId"] == stalker), MANIFEST)
    m = copy.deepcopy(MANIFEST)
    ak = m["v06"]["abilityKinds"]["activated"]
    ak["effectsImplemented"] = [e for e in ak["effectsImplemented"] if e != "pump"]
    after = pb.select(DECKS, OWN_ORACLE, m, NO_STORE, NO_OVERRIDES, 1000)
    assert not is_full(next(r for r in after if r["oracleId"] == stalker), m)
    assert after.index(next(r for r in after if r["oracleId"] == stalker)) > \
        max(i for i, r in enumerate(after) if is_full(r, m))


# ------------------------------------------------------------------ exclusions (batch 01 accepted cards)

def test_excluded_cards_are_left_out_by_name_or_by_oracle_id_and_nothing_else_moves():
    base = pick(limit=1000)
    by_name = next(r for r in base if r["name"] == "Aerial Responder")
    by_id = next(r for r in base if r["name"] == "Twinscroll Shaman")
    after = pb.select(DECKS, OWN_ORACLE, MANIFEST, NO_STORE, NO_OVERRIDES, 1000,
                      exclude=["Aerial Responder", by_id["oracleId"]])
    assert by_name["oracleId"] not in {r["oracleId"] for r in after}
    assert by_id["oracleId"] not in {r["oracleId"] for r in after}
    assert after == [r for r in base if r["oracleId"] not in (by_name["oracleId"], by_id["oracleId"])]


def test_a_card_that_is_not_excluded_stays_eligible():
    # batch-01 "unsure" cards are not excluded: with the cost example some may now translate.
    after = pb.select(DECKS, OWN_ORACLE, MANIFEST, NO_STORE, NO_OVERRIDES, 1000,
                      exclude=["Aerial Responder", "Twinscroll Shaman"])
    assert "Skyship Stalker" in {r["name"] for r in after}


def test_an_exclusion_that_names_no_card_is_an_error():
    with pytest.raises(SystemExit):
        pb.select(DECKS, OWN_ORACLE, MANIFEST, NO_STORE, NO_OVERRIDES, 40, exclude=["Aerial Responder", "Aerial Responderr"])


def test_cli_exclude_takes_several_names(tmp_path, capsys):
    out = tmp_path / "b.txt"
    assert pb.main(["--out", str(out), "--store", NO_STORE, "--overrides", NO_OVERRIDES, "--limit", "1000",
                    "--exclude", "Aerial Responder", "Twinscroll Shaman"]) == 0
    names = {json.loads(ln)["name"] for ln in out.read_text(encoding="utf-8").splitlines()}
    assert not names & {"Aerial Responder", "Twinscroll Shaman"} and "Skyship Stalker" in names
    assert "excluded 2" in capsys.readouterr().out


# ------------------------------------------------------------------ the file

def test_write_uses_the_intake_queue_line_format(tmp_path):
    rows = pick(limit=5)
    out = tmp_path / "x" / "batch.txt"
    pb.write(rows, out)
    text = out.read_text(encoding="utf-8")
    assert text == "".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in rows)
    assert "\r" not in text and text.endswith("\n") and not text.endswith("\n\n")


def test_cli_writes_the_file_and_prints_the_count(tmp_path, capsys):
    out = tmp_path / "b.txt"
    assert pb.main(["--out", str(out), "--store", NO_STORE, "--overrides", NO_OVERRIDES]) == 0
    assert len(out.read_text(encoding="utf-8").splitlines()) == len(pick())
    assert f"{len(pick())} cards" in capsys.readouterr().out


PRECON_ORACLE = [str(ROOT / "data" / "oracle" / "precon-oracle.json")]
PRECONS = str(ROOT / "data" / "decks-precon")


@pytest.mark.parametrize("name,cap,decks,oracle", [
    ("batch-01-cards.txt", 40, DECKS, OWN_ORACLE),
    ("batch-02-decks-cards.txt", 20, DECKS, OWN_ORACLE),
    ("batch-02-cards.txt", 15, PRECONS, PRECON_ORACLE),
])
def test_the_committed_card_lists_are_current(name, cap, decks, oracle):
    """output/v06/<name> must still be a valid card list for the committed oracle data: at most
    `cap` lines, every card from the users decks, with the text hash the intake will check.
    Regenerate it with tools/perchance_batch.py if this fails."""
    path = ROOT / "output" / "v06" / name
    lines = path.read_text(encoding="utf-8").splitlines()
    assert 0 < len(lines) <= cap
    index = iv.load_oracle_index(oracle)
    deck_names = {n for d in load_decks(decks) for n in d.names}
    seen = set()
    for ln in lines:
        r = json.loads(ln)
        assert ln == json.dumps(r, sort_keys=True, ensure_ascii=False)
        assert r["oracleId"] not in seen
        seen.add(r["oracleId"])
        assert r["name"] in deck_names
        assert r["oracleTextSha256"] == index[r["oracleId"]]["sha"]
        assert r["oracleText"] == index[r["oracleId"]]["oracleText"]
    assert path.read_text(encoding="utf-8").endswith("\n")


def test_batch_02_decks_list_leaves_out_the_cards_batch_01_accepted_and_keeps_its_unsure_ones():
    names = [json.loads(ln)["name"] for ln in (ROOT / "output" / "v06" / "batch-02-decks-cards.txt").read_text(encoding="utf-8").splitlines()]
    assert not set(names) & {"Aerial Responder", "Twinscroll Shaman"}        # accepted in batch 01
    assert names[0] == "Skyship Stalker"                                       # unsure in batch 01 (no cost example), covered now
    full = [n for n in names if pb.coverage(*_text(n), MANIFEST)[0] == pb.coverage(*_text(n), MANIFEST)[1]]
    assert full == names[:len(full)]                                           # fully covered cards come first


def _text(name):
    r = next(r for r in iv.build_queue(OWN_ORACLE, NO_STORE, NO_OVERRIDES) if r["name"] == name)
    return r["oracleText"], r["name"], r["typeLine"]


# ------------------------------------------------------------------ --covered-only

def test_covered_only_returns_just_the_fully_covered_cards_and_never_pads():
    every = pb.select(PRECONS, PRECON_ORACLE, MANIFEST, NO_STORE, NO_OVERRIDES, 1000)
    only = pb.select(PRECONS, PRECON_ORACLE, MANIFEST, NO_STORE, NO_OVERRIDES, 1000, covered_only=True)
    assert 0 < len(only) < len(every)
    assert all(pb.coverage(r["oracleText"], r["name"], r["typeLine"], MANIFEST)[0]
               == pb.coverage(r["oracleText"], r["name"], r["typeLine"], MANIFEST)[1] for r in only)
    assert [r["oracleId"] for r in only] == [r["oracleId"] for r in every][:len(only)]


def test_the_precon_batch_is_fully_covered_and_spans_several_kinds_of_ability():
    rows = [json.loads(ln) for ln in (ROOT / "output" / "v06" / "batch-02-cards.txt").read_text(encoding="utf-8").splitlines()]
    kinds = set()
    for r in rows:
        c, n = pb.coverage(r["oracleText"], r["name"], r["typeLine"], MANIFEST)
        assert c == n, r["name"]
        kinds |= pb.kinds_of(r["oracleText"], r["name"], r["typeLine"], MANIFEST)
    assert len(kinds) >= 3, kinds


def test_cli_covered_only(tmp_path, capsys):
    out = tmp_path / "c.txt"
    assert pb.main(["--decks", PRECONS, "--oracle", *PRECON_ORACLE, "--limit", "15", "--covered-only",
                    "--store", NO_STORE, "--overrides", NO_OVERRIDES, "--out", str(out)]) == 0
    n = len(out.read_text(encoding="utf-8").splitlines())
    assert f"{n} cards ({n} fully expressible" in capsys.readouterr().out


# ------------------------------------------------------------------ the paste file

JOB = ROOT / "docs" / "PERCHANCE_JOB.md"


def test_paste_text_is_the_job_doc_without_the_steps_comment_then_the_card_list():
    doc = JOB.read_text(encoding="utf-8")
    cards = '{"a": 1}\n{"b": 2}\n'
    text = pb.paste_text(doc, cards)
    assert "Steps for the user" not in text and "intake-split" not in text      # the steps comment is gone
    assert "<!-- BEGIN GENERATED VOCABULARY" in text and "<!-- example:" in text   # the doc's own markers stay
    assert text.startswith(doc.split("\n", 1)[0] + "\n")           # title line kept
    assert text.endswith("## CARD LIST\n" + cards)
    assert text.count("## CARD LIST") == 1
    assert doc.split("<!--")[0] + doc.split("-->\n", 1)[1].lstrip("\n") + cards == text


def test_paste_text_refuses_a_doc_that_does_not_end_at_the_card_list_marker():
    with pytest.raises(ValueError):
        pb.paste_text("# T\n\nno marker here\n", "{}\n")


def test_committed_batch_02_paste_file_equals_job_doc_plus_list():
    out = ROOT / "output" / "v06"
    expected = pb.paste_text(JOB.read_text(encoding="utf-8"), (out / "batch-02-cards.txt").read_text(encoding="utf-8"))
    assert (out / "batch-02-paste.txt").read_text(encoding="utf-8") == expected


def test_cli_paste_writes_the_paste_file(tmp_path):
    lst, paste = tmp_path / "l.txt", tmp_path / "p.txt"
    assert pb.main(["--decks", PRECONS, "--oracle", *PRECON_ORACLE, "--covered-only", "--limit", "3",
                    "--store", NO_STORE, "--overrides", NO_OVERRIDES, "--out", str(lst), "--paste", str(paste)]) == 0
    assert paste.read_text(encoding="utf-8") == pb.paste_text(JOB.read_text(encoding="utf-8"), lst.read_text(encoding="utf-8"))


# ------------------------------------------------------------------ pay N life cost (0.3.6 slice)

def test_pay_n_life_is_a_covered_activated_cost_when_the_manifest_lists_it():
    kind = MANIFEST["v06"]["costs"]["kinds"]["payLife"]
    assert "activated" in kind["positions"] and "payLife" in MANIFEST["v06"]["abilityKinds"]["activated"]["costsImplemented"]
    assert covered("Pay 2 life: Draw a card.", "Artifact")
    assert covered("{T}, Pay 1 life: Add {B}.", "Land")
    assert covered("{1}, Pay 3 life, Sacrifice ~: Draw a card.", "Artifact")
    old = copy.deepcopy(MANIFEST)
    old["v06"]["abilityKinds"]["activated"]["costsImplemented"].remove("payLife")
    assert not covered("Pay 2 life: Draw a card.", "Artifact", manifest=old)       # the manifest decides
    old2 = copy.deepcopy(MANIFEST)
    old2["v06"]["costs"]["kinds"]["payLife"]["positions"] = []
    assert not covered("Pay 2 life: Draw a card.", "Artifact", manifest=old2)


@pytest.mark.parametrize("line", [
    "Pay X life: Draw a card.",                    # variable amount: the cost's amount is an int >= 1
    "Pay 0 life: Draw a card.",                    # below the cost's min
    "Pay half your life, rounded up: Draw a card.",
    "Pay 2 life or sacrifice ~: Draw a card.",
    "Pay life: Draw a card.",
    "Pay 2 energy: Draw a card.",
    "Pay 2 life, Discard a card: Draw a card.",     # a discard cost with no listed selector shape stays blocked
])
def test_pay_life_costs_outside_the_listed_shape_stay_blocked(line):
    assert not covered(line, "Artifact"), line


def test_enters_tapped_stays_blocked_because_the_engine_has_no_replacement_for_it():
    # Slice C of the engine is where an enters-tapped replacement would land (C3, C4): not recognised here.
    assert not covered("~ enters tapped.", "Land")
    assert not covered("This land enters tapped.", "Land")
    assert not covered("{T}: Add {G}.\n~ enters tapped.", "Land")
    assert not covered("Enchant creature\n~ enters tapped.", "Enchantment")


# ------------------------------------------------------------------ watcher triggers (engine 0.3.7, slice E1)

WATCHERS = [
    "Whenever another creature you control dies, draw a card.",
    "Whenever a creature you control dies, you gain 1 life.",
    "Whenever another nontoken creature you control dies, draw a card.",
    "Whenever another creature you control enters, draw a card.",
    "Whenever a creature enters, you gain 1 life.",
    "Whenever another creature you control leaves the battlefield, draw a card.",
    "When another creature you control dies, draw a card.",
    "Whenever one or more creatures you control die, draw a card.",
    "Whenever one or more other nontoken creatures you control enter, you gain 2 life.",
    "Whenever another artifact you control dies, draw a card.",
]


@pytest.mark.parametrize("line", WATCHERS)
def test_watcher_triggers_are_covered_when_the_manifest_has_watcherSource(line):
    assert covered(line, "Creature — Dwarf"), line


@pytest.mark.parametrize("line", [
    "Whenever another creature you control deals damage, draw a card.",
    "Whenever another creature you control dies, draw two cards and gain 1 life.",     # two effects: one allowed
    "Whenever another creature you control dies, destroy target creature.",            # no such trigger effect shape
    "Whenever a player dies, draw a card.",
    "Whenever another creature you control dies during your turn, draw a card.",
    "Whenever one or more another creature you control dies, draw a card.",             # malformed
])
def test_watcher_negatives_stay_blocked(line):
    assert not covered(line, "Creature — Dwarf"), line


def test_every_watcher_rule_is_read_from_the_manifest():
    line = "Whenever another nontoken creature you control dies, draw a card."
    one = "Whenever one or more other creatures you control die, draw a card."
    assert covered(line, "Creature") and covered(one, "Creature")
    m = copy.deepcopy(MANIFEST)
    del m["v06"]["watcherSource"]
    assert not covered(line, "Creature", manifest=m) and not covered(one, "Creature", manifest=m)
    assert covered("Whenever ~ dies, draw a card.", "Creature", manifest=m)               # the self trigger is untouched
    m = copy.deepcopy(MANIFEST)
    m["v06"]["watcherSource"]["events"].remove("dies")
    assert not covered(line, "Creature", manifest=m)
    assert covered("Whenever another creature you control enters, draw a card.", "Creature", manifest=m)
    m = copy.deepcopy(MANIFEST)
    m["v06"]["watcherSource"]["fields"].remove("token")
    assert not covered(line, "Creature", manifest=m)                                        # nontoken needs the field
    assert covered("Whenever another creature you control dies, draw a card.", "Creature", manifest=m)
    m = copy.deepcopy(MANIFEST)
    m["v06"]["watcherSource"]["fields"].remove("other")
    assert not covered("Whenever another creature you control dies, draw a card.", "Creature", manifest=m)
    assert covered("Whenever a creature you control dies, draw a card.", "Creature", manifest=m)
    m = copy.deepcopy(MANIFEST)
    del m["v06"]["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]["oneOrMore"]
    assert not covered(one, "Creature", manifest=m)
    assert covered(line, "Creature", manifest=m)
    m = copy.deepcopy(MANIFEST)
    m["triggerEvents"].remove("leavesBattlefield")
    assert not covered("Whenever another creature you control leaves the battlefield, draw a card.", "Creature", manifest=m)
    m = copy.deepcopy(MANIFEST)
    m["v06"]["selector"]["fields"]["types"]["values"].remove("Artifact")
    assert not covered("Whenever another artifact you control dies, draw a card.", "Creature", manifest=m)


# ------------------------------------------------------------------ attacks and combat damage (engine 0.3.8, slice E2)

E2_COVERED = [
    "Whenever equipped creature attacks, draw a card.",
    "Whenever equipped creature dies, draw a card.",
    "Whenever equipped creature deals combat damage to a player, draw a card.",
    "Whenever equipped creature deals combat damage to an opponent, you gain 1 life.",
    "Whenever ~ deals combat damage to a player, draw a card.",
    "Whenever ~ deals combat damage to an opponent, draw a card.",
    "Whenever another creature you control attacks, draw a card.",
    "Whenever a creature you control attacks, you gain 1 life.",
    "Whenever one or more creatures you control attack, draw a card.",
    "Whenever one or more creatures you control deal combat damage to a player, draw a card.",
    "Whenever ~ enters or attacks, draw a card.",
    "Whenever ~ enters the battlefield or attacks, draw a card.",
    "Whenever ~ attacks, draw a card.",
    # the wider watcher grammar: exactly the fields watcherSource lists
    "Whenever another legendary creature you control dies, draw a card.",
    "Whenever another Dwarf you control dies, draw a card.",
    "Whenever a creature an opponent controls dies, you gain 1 life.",
    "Whenever one or more creatures an opponent controls enter, you gain 1 life.",
]


@pytest.mark.parametrize("line", E2_COVERED)
def test_e2_triggers_are_covered(line):
    assert covered(line, "Creature — Dwarf"), line


@pytest.mark.parametrize("line", [
    "Whenever equipped creature deals combat damage to a creature, draw a card.",     # no recipient word
    "Whenever equipped creature deals damage, draw a card.",                           # a watcher of damage needs combat
    "Whenever equipped creature enters, draw a card.",                                 # the narrow host events only
    "Whenever equipped creature attacks, destroy target creature.",                    # no such trigger effect shape
    "Whenever another creature you control with flying dies, draw a card.",            # no keyword field on a watcher
    "Whenever another creature you control deals damage, draw a card.",
    "Whenever ~ deals combat damage to a creature, draw a card.",
    "Whenever ~ enters or dies, draw a card.",                                         # only "enters or attacks" is taught
    "Whenever ~ attacks or blocks, draw a card.",
    "Whenever one or more creatures you control attack a player, draw a card.",
    "Whenever another Zorblax you control dies, draw a card.",                          # not a known subtype
    "Whenever one or more Dwarfs you control attack, draw a card.",                     # not the table's plural (Dwarves)
    "Whenever another permanent you control dies, draw a card.",                        # not a selector type
    "Whenever another creature you control attacks, draw two cards and gain 1 life.",
])
def test_e2_negatives_stay_blocked(line):
    assert not covered(line, "Creature — Dwarf"), line


def _minus(path, value=None, *, key=None):
    """A copy of the manifest with `value` removed from the list at `path`, or the dict `key` deleted there."""
    m = copy.deepcopy(MANIFEST)
    node = m
    for p in path:
        node = node[p]
    if key is not None:
        del node[key]
    else:
        node.remove(value)
    return m


TRIG = ["v06", "abilityKinds", "triggered", "fields", "trigger", "fields"]


def test_every_e2_rule_is_read_from_the_manifest():
    atk, host, many = ("Whenever another creature you control attacks, draw a card.",
                       "Whenever equipped creature attacks, draw a card.",
                       "Whenever one or more creatures you control attack, draw a card.")
    dmg, selfdmg = ("Whenever equipped creature deals combat damage to a player, draw a card.",
                    "Whenever ~ deals combat damage to a player, draw a card.")
    m = _minus(["v06", "watcherSource", "events"], "attacks")
    assert not covered(atk, "Creature", manifest=m) and not covered(host, "Creature", manifest=m)
    assert not covered(many, "Creature", manifest=m)
    assert covered("Whenever ~ attacks, draw a card.", "Creature", manifest=m)                 # the self trigger is not a watcher
    m = _minus(["v06", "watcherSource", "events"], "dealsDamage")
    assert not covered(dmg, "Creature", manifest=m) and covered(selfdmg, "Creature", manifest=m)
    m = _minus(["v06", "watcherSource", "fields"], "relation")
    assert not covered(host, "Creature", manifest=m) and covered(atk, "Creature", manifest=m)
    m = _minus(["triggerEvents"], "attacks")
    assert not covered(atk, "Creature", manifest=m) and not covered("Whenever ~ attacks, draw a card.", "Creature", manifest=m)
    assert not covered("Whenever ~ enters or attacks, draw a card.", "Creature", manifest=m)
    assert covered("Whenever ~ enters, draw a card.", "Creature", manifest=m)
    m = _minus(["triggerEvents"], "entersBattlefield")
    assert not covered("Whenever ~ enters or attacks, draw a card.", "Creature", manifest=m)
    assert covered("Whenever ~ attacks, draw a card.", "Creature", manifest=m)
    m = _minus(["triggerEvents"], "dealsDamage")
    assert not covered(dmg, "Creature", manifest=m) and not covered(selfdmg, "Creature", manifest=m)
    assert covered(atk, "Creature", manifest=m)
    m = _minus(TRIG, key="combat")
    assert not covered(dmg, "Creature", manifest=m) and not covered(selfdmg, "Creature", manifest=m)
    assert covered(atk, "Creature", manifest=m) and covered(many, "Creature", manifest=m)
    m = _minus(TRIG, key="recipient")
    assert not covered(dmg, "Creature", manifest=m) and not covered(selfdmg, "Creature", manifest=m)
    assert covered(atk, "Creature", manifest=m)
    m = copy.deepcopy(MANIFEST)
    del m["v06"]["selector"]["shorthands"]["damageRecipient"]["opponent"]
    assert not covered("Whenever ~ deals combat damage to an opponent, draw a card.", "Creature", manifest=m)
    assert covered(selfdmg, "Creature", manifest=m)                                            # "a player" has its word
    m = _minus(["v06", "selector", "shorthands", "damageRecipient"], key="player")
    assert not covered(selfdmg, "Creature", manifest=m)
    assert covered("Whenever ~ deals combat damage to an opponent, draw a card.", "Creature", manifest=m)


def test_every_wider_grammar_rule_is_read_from_the_manifest():
    legend = "Whenever another legendary creature you control dies, draw a card."
    sub = "Whenever another Dwarf you control dies, draw a card."
    opp = "Whenever a creature an opponent controls dies, you gain 1 life."
    mine = "Whenever another creature you control dies, draw a card."
    m = _minus(["v06", "watcherSource", "fields"], "supertypes")
    assert not covered(legend, "Creature", manifest=m) and covered(mine, "Creature", manifest=m)
    m = _minus(["v06", "watcherSource", "fields"], "subtypes")
    assert not covered(sub, "Creature", manifest=m) and covered(mine, "Creature", manifest=m)
    m = _minus(["v06", "selector", "fields", "controller", "values"], "opponent")
    assert not covered(opp, "Creature", manifest=m) and covered(mine, "Creature", manifest=m)
    m = _minus(["v06", "selector", "fields", "supertypes", "values"], "Legendary")
    assert not covered(legend, "Creature", manifest=m)
    m = _minus(["v06", "subtypes"], "Dwarf")
    assert not covered(sub, "Creature", manifest=m) and covered(legend, "Creature", manifest=m)
    m = copy.deepcopy(MANIFEST)
    m["v06"]["selector"]["fields"]["subtypes"]["positions"].remove("triggerSource")
    assert not covered(sub, "Creature", manifest=m)
    m = _minus(["v06", "selector", "fields", "relation", "positions"], "triggerSource")
    assert not covered("Whenever equipped creature dies, draw a card.", "Creature", manifest=m)
