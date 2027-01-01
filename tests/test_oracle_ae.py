"""Engine 0.3.5 (slice AE): the two new generated manifest keys, read by the oracle and the vocabulary.

`staticNodes.<node>.hostAffected` (written only when true) and `selector.v06OnlyShorthands`
(position -> words). C3: both are read from the vendored manifest, never from a literal; each test
flips the key in a copy of the manifest and watches the answer follow it.
"""

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402
import perchance_vocab as pv  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
V = MANIFEST["v06"]
DSL = MANIFEST["dsl"]


def sel(pos, word):
    return json.loads(V["selector"]["shorthands"][pos][word])


def verdict(card, manifest=MANIFEST):
    r = ManifestOracle(manifest).check(card, DSL)
    return (r.supported, r.cause)


def static_card(node, affected, **slots):
    return {"id": "s", "oracleId": "o-s", "name": "S", "types": ["Artifact"], "subtypes": ["Equipment"],
            "abilities": [{"kind": "static", "static": node, "affected": affected,
                           "duration": "indefinite", **slots}]}


def host_nodes():
    return sorted(n for n, r in V["staticNodes"].items() if r.get("hostAffected"))


SLOTS = {"modifyPT": {"power": 1, "toughness": 1}, "grantKeyword": {"keyword": "flying"},
         "changeTypes": {"addSubtypes": ["Samurai"]},
         "grantAbility": {"ability": {"kind": "activated", "costs": [{"cost": "mana", "amount": "{3}"}, {"cost": "tap"}],
                                      "effects": [{"node": "tap", "target": {"mode": "target", "of": "permanent",
                                                                             "types": ["Creature"]}}]}}}
EQUIPPED = sel("staticAffected", "equippedCreature")


# --------------------------------------------------------------- staticNodes.<node>.hostAffected

def test_the_host_nodes_in_the_manifest_are_the_ones_the_engine_names():
    # Engine 0.3.36 (DSL 0.25): changeTypes (from its `hostAffectedSince`) and grantAbility join.
    assert host_nodes() == ["changeTypes", "grantAbility", "grantKeyword", "modifyPT"]
    assert V["staticNodes"]["changeTypes"]["hostAffectedSince"] == "0.25"


def test_a_host_node_from_a_later_minor_is_unimplemented_before_it():
    card = static_card("changeTypes", EQUIPPED, addSubtypes=["Samurai"])
    assert verdict(card) == (True, None)
    assert ManifestOracle(MANIFEST).check(card, "0.24").cause == "Unimplemented"


def test_an_equipped_creature_static_is_supported_on_every_host_node():
    for n in host_nodes():
        assert verdict(static_card(n, EQUIPPED, **SLOTS[n])) == (True, None), n


def test_an_equipped_creature_static_is_unimplemented_on_a_node_that_is_not_a_host_node():
    # Negative: the same affected object on nodes without the flag.
    assert V["staticNodes"]["setPT"].get("hostAffected") is None
    assert verdict(static_card("setPT", EQUIPPED, power=1, toughness=1)) == (False, "Unimplemented")
    assert verdict(static_card("removeKeyword", EQUIPPED, keyword="flying")) == (False, "Unimplemented")
    # ...while an ordinary affected word on those nodes is untouched by the rule.
    assert verdict(static_card("setPT", sel("staticAffected", "eachCreature"), power=1, toughness=1)) == (True, None)


def test_the_flag_is_read_from_the_manifest_not_from_the_node_names():
    m = copy.deepcopy(MANIFEST)
    del m["v06"]["staticNodes"]["modifyPT"]["hostAffected"]
    assert verdict(static_card("modifyPT", EQUIPPED, **SLOTS["modifyPT"]), m) == (False, "Unimplemented")
    m = copy.deepcopy(MANIFEST)
    m["v06"]["staticNodes"]["setPT"]["hostAffected"] = True
    assert verdict(static_card("setPT", EQUIPPED, power=1, toughness=1), m) == (True, None)


def test_a_false_flag_counts_as_absent():
    m = copy.deepcopy(MANIFEST)
    m["v06"]["staticNodes"]["modifyPT"]["hostAffected"] = False
    assert verdict(static_card("modifyPT", EQUIPPED, **SLOTS["modifyPT"]), m) == (False, "Unimplemented")


# --------------------------------------------------------------- the attachment selector position

def _attach(attachment):
    return {"id": "a", "oracleId": "o-a", "name": "A", "types": ["Artifact"], "subtypes": ["Equipment"],
            "abilities": [{"kind": "activated", "costs": [{"cost": "mana", "amount": "{2}"}], "timing": "instant",
                           "effects": [{"node": "attach", "attachment": attachment,
                                        "to": sel("target", "targetCreatureYouControl")}]}]}


def test_the_equip_attach_shape_is_supported():
    assert verdict(_attach(sel("attachment", "self"))) == (True, None)


def test_an_equip_written_out_is_refused():
    # Engine 0.3.57 (702.6a, manifest writtenOutEquip): from 0.40 equip is the keyword, never a plain activated ability.
    card = _attach(sel("attachment", "self"))
    card["abilities"][0]["timing"] = "sorcery"
    assert verdict(card) == (False, "Unimplemented")


def test_an_attachment_selector_with_no_shorthand_word_is_unimplemented():
    # Any other attachment selector has no engine shape (README, slice AE).
    assert verdict(_attach({"of": "permanent"})) == (False, "Unimplemented")
    assert verdict(_attach({"of": "permanent", "types": ["Artifact"]})) == (False, "Unimplemented")
    assert verdict(_attach({"of": "permanent", "controller": "you"})) == (False, "Unimplemented")


def test_the_attachment_words_come_from_the_manifest():
    m = copy.deepcopy(MANIFEST)
    del m["v06"]["selector"]["shorthands"]["attachment"]["self"]
    assert verdict(_attach({"self": True}), m) == (False, "Unimplemented")


# --------------------------------------------------------------- selector.v06OnlyShorthands

def test_the_v06_only_words_are_read_from_the_manifest():
    o = ManifestOracle(MANIFEST)
    assert o.v06_only == {p: frozenset(ws) for p, ws in V["selector"]["v06OnlyShorthands"].items()}
    assert o.v06_only["staticAffected"] == {"equippedCreature", "self"}  # 0.3.36: self


def test_a_v06_only_word_is_not_applied_below_0_6_and_other_words_are():
    o = ManifestOracle(MANIFEST)
    for pos, words in V["selector"]["v06OnlyShorthands"].items():
        for w in words:
            assert not o.shorthand_applies(pos, w, "0.5"), (pos, w)
            assert o.shorthand_applies(pos, w, "0.6") and o.shorthand_applies(pos, w, DSL), (pos, w)
    assert o.shorthand_applies("staticAffected", "eachCreature", "0.5")  # an ordinary word: always
    assert o.shorthand_applies("target", "you", "0.1")


def test_a_manifest_without_the_key_has_no_v06_only_words():
    m = copy.deepcopy(MANIFEST)
    del m["v06"]["selector"]["v06OnlyShorthands"]
    o = ManifestOracle(m)
    assert o.v06_only == {}
    assert o.shorthand_applies("staticAffected", "equippedCreature", "0.5")


def test_the_older_pinned_manifest_has_neither_key():
    old = json.loads((ROOT / "capabilities-0.3.3.json").read_text(encoding="utf-8"))
    assert "v06OnlyShorthands" not in old["v06"]["selector"]
    assert not any("hostAffected" in r for r in old["v06"]["staticNodes"].values())
    assert ManifestOracle(old).v06_only == {}


# --------------------------------------------------------------- the Perchance vocabulary

def _vocab(manifest=MANIFEST):
    return pv.generate(manifest, "m.json")


def test_vocabulary_lists_the_host_word_only_on_host_nodes():
    lines = {l.split(":")[0]: l for l in _vocab().splitlines() if l.startswith("- `") and "needs" in l}
    for n in host_nodes():
        assert "`affected` may also be `equippedCreature`" in lines[f"- `{n}`"], n
    assert all("equippedCreature" not in l for k, l in lines.items() if k not in {f"- `{n}`" for n in host_nodes()})


def test_vocabulary_host_words_follow_the_flag():
    m = copy.deepcopy(MANIFEST)
    for r in m["v06"]["staticNodes"].values():
        r.pop("hostAffected", None)
    assert "may also be" not in _vocab(m)


MARK = "(files stamped 0.6 or later only)"


def test_vocabulary_marks_v06_only_words_and_lists_the_attachment_words():
    text = _vocab()
    assert "Attach `attachment`:" in text
    for pos, words in V["selector"]["v06OnlyShorthands"].items():
        for w in words:
            # a word can exist at several positions (`self`); the marked line is the one of `pos`
            lines = [l for l in text.splitlines() if l.startswith(f"- `{w}`: `") and l.endswith(MARK)]
            assert lines, (pos, w)
    assert sum(l.endswith(MARK) for l in text.splitlines()) == sum(len(w) for w in V["selector"]["v06OnlyShorthands"].values())
    ordinary = next(l for l in text.splitlines() if l.startswith("- `you`: `"))
    assert not ordinary.endswith(MARK)


def test_vocabulary_without_the_key_marks_nothing():
    m = copy.deepcopy(MANIFEST)
    del m["v06"]["selector"]["v06OnlyShorthands"]
    assert "files stamped 0.6 or later only" not in _vocab(m)


# =================================================================== engine 0.3.6: plain Enchantment, T1 target by position

def _card(types, subtypes=(), abilities=(), **extra):
    c = {"id": "x", "oracleId": "o-x", "name": "Made-up Card", "types": list(types), "abilities": list(abilities), **extra}
    if subtypes:
        c["subtypes"] = list(subtypes)
    return c


def test_a_plain_enchantment_is_supported_and_a_multi_type_enchantment_follows_the_type_sets():
    assert "Enchantment" in MANIFEST["cardTypes"]
    assert verdict(_card(["Enchantment"])) == (True, None)
    # since 0.3.33 (v06.cardTypeSets): Enchantment combines with Creature, never with an `alone` type
    assert verdict(_card(["Enchantment", "Creature"], power=1, toughness=1)) == (True, None)
    assert verdict(_card(["Enchantment", "Instant"])) == (False, "Unimplemented")


def test_the_enchantment_subtypes_the_manifest_lists_are_unimplemented():
    # 0.43 (v06.subtypesImplementedSince): a listed subtype the manifest gives a version is implemented from it
    listed = [s for s in V["unimplementedSubtypes"] if s not in V.get("subtypesImplementedSince", {})]
    assert {"Saga", "Class"} <= set(listed)
    for sub in listed:
        assert verdict(_card(["Enchantment"], [sub])) == (False, "Unimplemented"), sub


def test_the_subtype_rule_follows_the_manifest_and_the_enchantment_type():
    m = copy.deepcopy(MANIFEST)
    m["v06"]["unimplementedSubtypes"] = [s for s in V["unimplementedSubtypes"] if s != "Saga"]
    assert verdict(_card(["Enchantment"], ["Saga"]), m) == (False, "Unimplemented")   # 0.49: a Saga needs chapters
    del m["v06"]["sagas"]
    assert verdict(_card(["Enchantment"], ["Saga"]), m) == (True, None)
    assert verdict(_card(["Enchantment"], ["Class"]), m) == (False, "Unimplemented")
    # negative: the rule is about Enchantment cards only
    assert verdict(_card(["Creature"], ["Role"], power=1, toughness=1)) != (False, "Unimplemented")


def test_a_manifest_without_the_key_has_no_enchantment_subtype_rule():
    old = json.loads((ROOT / "capabilities-0.3.5.json").read_text(encoding="utf-8"))
    assert "unimplementedSubtypes" not in old["v06"]
    ManifestOracle(old).check(_card(["Creature"], power=1, toughness=1), old["dsl"])    # no KeyError


def test_the_new_card_constraints():
    spell = {"targets": "targetAny", "effects": [{"node": "damage", "amount": 2, "target": sel("target", "targetAny")}]}
    assert verdict(_card(["Enchantment"], spell=spell)) == (False, "Constraint")      # spellBodyNotOnEnchantment
    assert verdict(_card(["Artifact"], spell=spell)) == (False, "Constraint")         # spellBodyNotOnArtifact
    assert verdict(_card(["Instant"], spell=spell)) == (True, None)
    equip = {"kind": "keyword", "keyword": "equip", "costs": [{"cost": "mana", "amount": "{2}"}]}
    assert verdict(_card(["Artifact"], ["Equipment"], [equip])) == (True, None)
    assert verdict(_card(["Artifact"], [], [equip])) == (False, "Constraint")         # equipNeedsEquipmentSubtype


# ---- T1: the chosen target is the slot at selector position `target`, not the field named `target`

def _attach_to(word):
    return {"id": "a", "oracleId": "o-a", "name": "A", "types": ["Artifact"], "subtypes": ["Equipment"],
            "abilities": [{"kind": "activated", "costs": [{"cost": "mana", "amount": "{2}"}], "timing": "instant",
                           "effects": [{"node": "attach", "attachment": sel("attachment", "self"),
                                        "to": sel("target", word)}]}]}


def test_attach_to_is_checked_against_activated_targets_attach():
    listed = V["activatedTargets"]["attach"]
    assert listed == ["targetCreatureYouControl"]
    assert verdict(_attach_to("targetCreatureYouControl")) == (True, None)
    # A `to` word the table does not list is a Constraint. The old by-name rule never looked at `to`
    # and answered supported, so this fails on it.
    assert verdict(_attach_to("targetCreature")) == (False, "Constraint")
    assert verdict(_attach_to("targetAny")) == (False, "Constraint")


def test_the_attach_table_is_read_from_the_manifest():
    m = copy.deepcopy(MANIFEST)
    m["v06"]["activatedTargets"]["attach"] = ["targetCreatureYouControl", "targetCreature"]
    assert verdict(_attach_to("targetCreature"), m) == (True, None)
    m["v06"]["activatedTargets"]["attach"] = []
    assert verdict(_attach_to("targetCreatureYouControl"), m) == (False, "Constraint")


def test_a_target_named_field_is_still_checked():
    # damage names its chosen target `target` (targetArtifact: not a damage target before D127 takes it from 0.50 on)
    def damage(dsl, **more):
        card = {"id": "d", "oracleId": "o-d", "name": "D", "types": ["Creature"], "power": 1, "toughness": 1,
                "abilities": [{"kind": "activated", "costs": [{"cost": "tap"}], "effects": [
                    {"node": "damage", "amount": 1, "target": {**sel("target", "targetArtifact"), **more}}]}]}
        r = ManifestOracle(MANIFEST).check(card, dsl)
        return (r.supported, r.cause)

    assert verdict(_attach_to("targetCreatureYouControl")) == (True, None)
    assert damage("0.49") == (False, "Constraint") and damage("0.50") == (True, None)
    assert damage("0.50", supertypes=["Snow"]) == (False, "Vocabulary")     # a word the engine doesn't have
    assert damage("0.50", zone="graveyard") == (False, "Unimplemented")     # a field the table doesn't take
