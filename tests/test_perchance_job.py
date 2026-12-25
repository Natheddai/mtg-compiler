"""docs/PERCHANCE_JOB.md (ruling intake-build, commit 2): the three worked
examples pass intake, the unsure example is declined, the card-list lines are
what `intake-queue` writes, and the vocabulary section is the current
generation from the vendored manifest."""

import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtg_compiler import intake_v06 as iv  # noqa: E402
from mtg_compiler.validate import load_schema  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402

DOC = (ROOT / "docs" / "PERCHANCE_JOB.md").read_text(encoding="utf-8")
MANIFEST_PATH = ROOT / f"capabilities-{ENGINE_VERSION}.json"
MANIFEST = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
ORACLE = [str(ROOT / p) for p in iv.DEFAULT_ORACLE]
# Example 5 (a watcher trigger, engine 0.3.7) is a fictional card: no card of the user's decks is fully expressible
# as one yet, so intake could not accept a real one. It lives in a fixture oracle file, not in sample_bulk.json.
WATCHER_ORACLE = ROOT / "tests" / "fixtures" / "oracle_job_watcher.json"
JOB_ORACLE = ORACLE + [str(WATCHER_ORACLE)]

_spec = importlib.util.spec_from_file_location("perchance_vocab", ROOT / "tools" / "perchance_vocab.py")
pv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pv)


def blocks(kind):
    return {m.group(1): json.loads(m.group(2))
            for m in re.finditer(rf"<!-- {kind}: (\S+) -->\n```json\n(.*?)\n```", DOC, re.S)}


EXAMPLES = blocks("example")
UNSURE = blocks("example-unsure")


def run(tmp_path, docs):
    d = tmp_path / "in"
    d.mkdir()
    for oid, doc in docs.items():
        (d / f"{oid}.json").write_text(json.dumps(doc), encoding="utf-8")
    return iv.run_intake(d, "job", tmp_path / "out", schema=load_schema(ROOT / "schema" / "card-dsl.v0.46.json"),
                         manifest=MANIFEST, oracle_paths=JOB_ORACLE, overrides_dir=None, reviews_dir=None)


def test_the_worked_examples_pass_intake(tmp_path):
    assert len(EXAMPLES) == 5
    assert run(tmp_path, EXAMPLES)["counts"] == {"accepted": 5}


WATCHER_ID = "ashen-chronicler-test-001"


def test_one_example_is_a_watcher_trigger_and_it_is_accepted(tmp_path):
    """Engine 0.3.7: "whenever another nontoken creature you control dies" is a trigger source
    selector, not a word. The example shows the fields and that `token: false` is "nontoken"."""
    doc = EXAMPLES[WATCHER_ID]
    (ab,) = doc["card"]["abilities"]
    assert ab["trigger"] == {"on": "dies", "source": {"controller": "you", "of": "permanent", "other": True,
                                                       "token": False, "types": ["Creature"]}}
    assert doc["oracleText"] == "Whenever another nontoken creature you control dies, draw a card."
    assert run(tmp_path, {WATCHER_ID: doc})["counts"] == {"accepted": 1}
    # negative: the same file with the watcher source left out of its own manifest is not accepted
    import copy
    old = copy.deepcopy(MANIFEST)
    del old["v06"]["watcherSource"]
    d = tmp_path / "in2"
    d.mkdir()
    (d / f"{WATCHER_ID}.json").write_text(json.dumps(doc), encoding="utf-8")
    res = iv.run_intake(d, "job", tmp_path / "out2", schema=load_schema(ROOT / "schema" / "card-dsl.v0.46.json"),
                        manifest=old, oracle_paths=JOB_ORACLE, overrides_dir=None, reviews_dir=None)
    assert res["counts"] == {"unsupported": 1}


def test_the_vocabulary_describes_watcher_sources_from_the_manifest():
    ws = MANIFEST["v06"]["watcherSource"]
    text = pv.generate(MANIFEST, MANIFEST_PATH.name)
    assert "Watcher source" in text
    for f in ws["fields"]:
        assert f"`{f}`" in text.split("Watcher source", 1)[1].split("###", 1)[0], f
    for ev in ws["events"]:
        assert f"`{ev}`" in text.split("Watcher source", 1)[1].split("###", 1)[0], ev
    assert "`trigger.oneOrMore`" in text and "nontoken" in text
    import copy
    old = copy.deepcopy(MANIFEST)
    del old["v06"]["watcherSource"]
    assert "Watcher source" not in pv.generate(old, "capabilities-x.json")


def test_the_vocabulary_tells_a_translator_how_to_write_equipped_creature_combat_damage_and_enters_or_attacks():
    import copy
    text = pv.generate(MANIFEST, MANIFEST_PATH.name)
    assert '"Whenever equipped creature' in text and '{"of": "permanent", "relation": "host"}' in text
    assert "no `types`" in text
    assert "`trigger.combat`" in text and "`trigger.recipient`" in text
    assert "whenever ~ enters or attacks" in text.lower() and "two abilities" in text
    old = copy.deepcopy(MANIFEST)
    old["v06"]["watcherSource"]["fields"].remove("relation")
    assert "equipped creature" not in pv.generate(old, "capabilities-x.json").split("Watcher source", 1)[1].split("###", 1)[0]
    old = copy.deepcopy(MANIFEST)
    old["triggerEvents"].remove("attacks")
    assert "enters or attacks" not in pv.generate(old, "capabilities-x.json")
    old = copy.deepcopy(MANIFEST)
    del old["v06"]["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]["combat"]
    assert "`trigger.combat`" not in pv.generate(old, "capabilities-x.json")


def test_one_example_is_an_activated_ability_with_a_mana_cost():
    """Perchance answered "no specified JSON shape for (mana) costs" on batch 01; the example
    shows the cost object, in an accepted card (Skyship Stalker, 0.3.3 expresses it)."""
    doc = EXAMPLES["bece52d6-fc25-486a-9811-cfc3aeca285b"]
    abilities = [a for a in doc["card"]["abilities"] if a["kind"] == "activated"]
    assert len(abilities) == 3
    assert all(a["costs"] == [{"cost": "mana", "amount": "{R}"}] for a in abilities)
    assert {e["node"] for a in abilities for e in a["effects"]} == {"pump", "grantKeyword"}
    assert all(e["target"] == {"self": True} for a in abilities for e in a["effects"])
    assert "{R}: This creature gets +1/+0" in doc["oracleText"]


def test_examples_are_the_accepted_fixtures():
    for oid, doc in EXAMPLES.items():
        paths = [ROOT / "tests" / "fixtures" / "intake" / d / f"{oid}.json" for d in ("batch-a", "examples")]
        fixture = json.loads(next(p for p in paths if p.is_file()).read_text(encoding="utf-8"))
        assert {k: v for k, v in doc.items() if k != "translator"} == {k: v for k, v in fixture.items() if k != "translator"}
        assert doc["translator"] == {"tool": "perchance", "model": "perchance", "promptVersion": "perchance-v06-1"}


def test_unsure_example_is_declined(tmp_path):
    assert len(UNSURE) == 1
    res = run(tmp_path, UNSURE)
    assert res["counts"] == {"translator-unparseable": 1}


def test_card_list_lines_are_queue_rows():
    queue = {r["oracleId"]: r for r in iv.build_queue(JOB_ORACLE, None, None)}
    lines = re.findall(r"Card list line:\n\n```text\n(.*?)\n```", DOC)
    assert len(lines) == len(EXAMPLES) + len(UNSURE)
    for line in lines:
        row = json.loads(line)
        assert row == queue[row["oracleId"]]


def test_vocabulary_section_is_generated_from_the_vendored_manifest():
    section = pv.generate(MANIFEST, MANIFEST_PATH.name)
    assert section in DOC, "regenerate: python tools/perchance_vocab.py capabilities-<engine>.json --write"


def test_unsure_rule_is_stated():
    assert 'If unsure, output `{"unsure": "<reason>"}` for that card' in DOC


def _since_versions(node):
    if isinstance(node, dict):
        if isinstance(node.get("since"), str):
            yield node["since"]
        for v in node.values():
            yield from _since_versions(v)
    elif isinstance(node, list):
        for v in node:
            yield from _since_versions(v)


def test_intake_stamp_covers_every_since_entry_the_vocabulary_lists():
    # Ruling f4bff80 finding 4: perchance_vocab.py ignores `since`, so the job
    # lists pump/grantKeyword/gainControl and addMana amount/orColors (since 0.7).
    # That is right only while the intake stamps at least the newest `since`;
    # below it the intake would reject what the job tells the translator to write.
    from mtg_compiler.cli import build_parser
    from mtg_compiler.version import dsl_at_least, schema_version_for
    args = build_parser().parse_args(["intake", "--in", "x", "--batch", "b"])
    stamp = schema_version_for(load_schema(ROOT / args.schema))
    since = sorted(set(_since_versions(MANIFEST["v06"])))
    assert since, "no since entries: this guard is moot, revisit it"
    assert all(dsl_at_least(stamp, v) for v in since), (stamp, since)


# ------------------------------------------------------------------ the steps at the top of the doc

def _steps():
    m = re.search(r"<!-- Steps for the user.*?-->", DOC, re.S)
    assert DOC.index(m.group(0)) < 200 if m else True   # right under the title
    assert m, "the doc must open with the steps for the user"
    return m.group(0)


def test_the_steps_are_at_most_ten_lines_and_cover_the_whole_loop():
    steps = _steps()
    assert len(steps.splitlines()) <= 10
    for needle in ("batch-01-cards.txt", "CARD LIST", "intake-split", "cli intake ", "perchance_roundtrip.py make",
                   "perchance_roundtrip.py read", "perchance-01.txt", "sample-01.md", "reviewer"):
        assert needle in steps, needle
    order = [steps.index(n) for n in ("batch-01-cards.txt", "intake-split", "cli intake ",
                                      "perchance_roundtrip.py make", "perchance_roundtrip.py read", "sample-01.md")]
    assert order == sorted(order)


def test_every_command_in_the_steps_parses_and_every_script_exists():
    from mtg_compiler.cli import build_parser
    import shlex
    cmds = re.findall(r"`(python [^`]+)`", _steps())
    assert len(cmds) >= 5
    for c in cmds:
        argv = shlex.split(c)
        if argv[1] == "-m":
            assert argv[2] == "mtg_compiler.cli"
            build_parser().parse_args(argv[3:])          # exits with an error on a wrong flag
        else:
            assert (ROOT / argv[1]).is_file(), argv[1]


def test_the_batch_file_the_steps_name_is_the_one_the_tool_writes_by_default():
    spec = importlib.util.spec_from_file_location("perchance_batch", ROOT / "tools" / "perchance_batch.py")
    pbm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pbm)
    default = next(a.default for a in pbm.build_arg_parser()._actions if a.dest == "out")
    assert default == "output/v06/batch-01-cards.txt" and default in _steps()
    assert (ROOT / default).is_file()


# ------------------------------------------------------------------ cost objects

def _cost_shapes():
    """{kind: (json text, rest of the line)} from the "Cost objects" list of the activated section."""
    sec = DOC.split("Cost objects", 1)[1].split("\n\n", 2)[1]
    return {m.group(1): (m.group(2), m.group(3))
            for m in re.finditer(r"^- `(\w+)`: `(.*?)`(.*)$", sec, re.M)}


def test_every_implemented_cost_has_a_shape_line_in_the_doc():
    implemented = MANIFEST["v06"]["abilityKinds"]["activated"]["costsImplemented"]
    shapes = _cost_shapes()
    assert sorted(shapes) == sorted(implemented)
    for kind, (text, _) in shapes.items():
        assert json.loads(text)["cost"] == kind


def test_a_mana_cost_amount_in_the_doc_matches_the_manifests_mana_pattern():
    amount = json.loads(_cost_shapes()["mana"][0])["amount"]
    assert re.fullmatch(MANIFEST["v06"]["manaPattern"], amount)
    assert not re.fullmatch(MANIFEST["v06"]["manaPattern"], "{T}")        # tap is its own cost
    assert "{T}" in DOC.split("Cost objects", 1)[1].split("\n\n", 1)[0]  # and the doc says so


def _hypothetical(costs):
    card = {"schemaVersion": "0.46", "cards": [{
        "id": "cost_probe", "oracleId": "cost-probe-001", "name": "Cost Probe", "types": ["Creature"],
        "subtypes": ["Dwarf"], "power": 1, "toughness": 1,
        "abilities": [{"kind": "activated", "costs": costs,
                       "effects": [{"node": "draw", "count": 1, "target": {"controller": "you", "of": "player"}}]}]}]}
    if any(c["cost"] == "loyalty" for c in costs):      # D107: only a planeswalker has a loyalty cost
        c = card["cards"][0]
        del c["power"], c["toughness"]
        c.update(types=["Planeswalker"], supertypes=["Legendary"], loyalty=3)
    return card


def _judge(doc):
    from mtg_compiler.oracle_v06 import ManifestOracle, schema_first_verdicts
    return schema_first_verdicts(ManifestOracle(MANIFEST), doc, load_schema(ROOT / "schema" / "card-dsl.v0.46.json"))


def test_each_cost_shape_in_the_doc_is_accepted_by_the_schema_and_the_oracle():
    for kind, (text, _) in _cost_shapes().items():
        valid, verdicts = _judge(_hypothetical([json.loads(text)]))
        assert valid and verdicts[0].supported, (kind, text, verdicts)


def test_tap_and_a_mana_cost_together_are_accepted():
    """The manifest allows {N}, {T}: ... No vendored card fits as a worked example (each has an
    enters-tapped line, a sacrifice or an effect the manifest does not list), so the combined
    shape is checked here from the doc's own two cost objects."""
    shapes = _cost_shapes()
    costs = [json.loads(shapes["mana"][0]), json.loads(shapes["tap"][0])]
    valid, verdicts = _judge(_hypothetical(costs))
    assert valid and verdicts[0].supported
    assert "`mana` and `tap` together" in DOC or "mana, tap" in DOC.split("Cost objects", 1)[1].split("\n\n", 1)[0]


def test_a_wrong_cost_shape_is_rejected_so_the_checks_above_can_fail():
    valid, verdicts = _judge(_hypothetical([{"cost": "mana", "amount": "{T}"}]))
    assert not (valid and verdicts[0].supported)
    valid, verdicts = _judge(_hypothetical([{"cost": "mana", "amount": "1R"}]))
    assert not (valid and verdicts[0].supported)


# ------------------------------------------------------------------ effect limits come from the manifest

def _limit_line(manifest, kind_heading):
    sec = pv.generate(manifest, "m.json").split(kind_heading, 1)[1].split("### ", 1)[0]
    return next(ln for ln in sec.splitlines() if "Allowed (node, target word" in ln)


def _with_ak(kind, **changes):
    import copy
    m = copy.deepcopy(MANIFEST)
    ak = m["v06"]["abilityKinds"][kind]
    for k, v in changes.items():
        if v is None:
            ak.pop(k, None)
        else:
            ak[k] = v
    return m


ACTIVATED = "### Activated abilities"
TRIGGERED = "### Triggered abilities"
SPELL = "### Instants and sorceries"


def test_the_activated_limit_is_one_or_two_effects_with_at_most_one_targeted():
    line = _limit_line(MANIFEST, ACTIVATED)
    assert line.startswith("1 or 2 effects; at most 1 targeted. Allowed")
    assert "Exactly 1 effect" not in line
    assert "1 or 2 effects; at most 1 targeted" in DOC.split(ACTIVATED, 1)[1].split("### ", 1)[0]


def test_the_activated_limit_in_the_doc_does_not_exceed_the_manifests_effects_per_ability():
    n = MANIFEST["effectsPerAbility"]["activated"]
    assert MANIFEST["v06"]["abilityKinds"]["activated"]["implementedEffectsMax"] <= n
    assert f"1 or {n} effects" in _limit_line(MANIFEST, ACTIVATED)


def test_spells_and_triggers_still_say_exactly_one_effect():
    assert _limit_line(MANIFEST, SPELL).startswith("Exactly 1 effect.")
    assert _limit_line(MANIFEST, TRIGGERED).startswith("Exactly 1 effect.")


def test_the_limit_text_follows_the_manifests_numbers_not_the_tool():
    assert _limit_line(_with_ak("activated", implementedEffectsMax=3, maxTargetedEffects=2), ACTIVATED) \
        .startswith("1 to 3 effects; at most 2 targeted.")
    assert _limit_line(_with_ak("activated", implementedEffectsMax=2, maxTargetedEffects=None), ACTIVATED) \
        .startswith("1 or 2 effects. Allowed")                                    # no targeted clause without the key
    assert _limit_line(_with_ak("activated", implementedEffectsMax=1), ACTIVATED).startswith("Exactly 1 effect; at most 1 targeted.")
    # Without a max the oracle demands exactly implementedEffects, so the text does too.
    assert _limit_line(_with_ak("activated", implementedEffectsMax=None), ACTIVATED) \
        .startswith("Exactly 1 effect; at most 1 targeted.")
    assert _limit_line(_with_ak("triggered", implementedEffects=2), TRIGGERED).startswith("Exactly 2 effects.")
    assert _limit_line(_with_ak("spell", implementedEffects=1, implementedEffectsMax=2), SPELL).startswith("1 or 2 effects.")
