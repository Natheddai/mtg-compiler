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
    return iv.run_intake(d, "job", tmp_path / "out", schema=load_schema(ROOT / "schema" / "card-dsl.v0.8.json"),
                         manifest=MANIFEST, oracle_paths=ORACLE, overrides_dir=None, reviews_dir=None)


def test_three_worked_examples_pass_intake(tmp_path):
    assert len(EXAMPLES) == 3
    assert run(tmp_path, EXAMPLES)["counts"] == {"accepted": 3}


def test_examples_are_the_accepted_fixtures():
    for oid, doc in EXAMPLES.items():
        fixture = json.loads((ROOT / "tests" / "fixtures" / "intake" / "batch-a" / f"{oid}.json").read_text(encoding="utf-8"))
        assert {k: v for k, v in doc.items() if k != "translator"} == {k: v for k, v in fixture.items() if k != "translator"}
        assert doc["translator"] == {"tool": "perchance", "model": "perchance", "promptVersion": "perchance-v06-1"}


def test_unsure_example_is_declined(tmp_path):
    assert len(UNSURE) == 1
    res = run(tmp_path, UNSURE)
    assert res["counts"] == {"translator-unparseable": 1}


def test_card_list_lines_are_queue_rows():
    queue = {r["oracleId"]: r for r in iv.build_queue(ORACLE, None, None)}
    lines = re.findall(r"Card list line:\n\n```text\n(.*?)\n```", DOC)
    assert len(lines) == 4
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
