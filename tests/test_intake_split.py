"""intake-split (ruling 2026-11-19, item 1): split one pasted model-output text into one
file per FILE block. No repair: a block with no header or a duplicate key rejects the
whole run (nothing written) naming the block number; malformed bodies are written
as-is so the intake fails them as `input`."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtg_compiler import intake_v06 as iv  # noqa: E402
from mtg_compiler.cli import main  # noqa: E402
from mtg_compiler.intake_split import SplitError, split_blocks  # noqa: E402

BATCH_A = ROOT / "tests" / "fixtures" / "intake" / "batch-a"


def block(name: str, body: str) -> str:
    return f"FILE: {name}\n```json\n{body}\n```\n"


def test_splits_each_file_block_to_its_own_file():
    text = block("a.json", '{"x": 1}') + "\n" + block("b.json", '{"y": 2}')
    assert split_blocks(text) == [("a.json", '{"x": 1}\n'), ("b.json", '{"y": 2}\n')]


def test_chatter_after_closing_fence_is_dropped_and_preamble_blank_ok():
    text = "\n\n" + block("a.json", "{}") + "Hope that helps!\n"
    assert split_blocks(text) == [("a.json", "{}\n")]


def test_body_without_fence_is_written_verbatim_not_repaired():
    text = "FILE: a.json\n{not json\n"
    assert split_blocks(text) == [("a.json", "{not json\n")]


def test_unclosed_fence_is_written_as_is():
    text = 'FILE: a.json\n```json\n{"x": 1}\n'
    assert split_blocks(text) == [("a.json", '{"x": 1}\n')]


def test_file_line_inside_a_fence_is_not_a_header():
    text = 'FILE: a.json\n```json\n{"x": "\nFILE: b.json\n"}\n```\n'
    assert [n for n, _ in split_blocks(text)] == ["a.json"]


def test_nonblank_text_before_first_header_is_a_headerless_block_1():
    with pytest.raises(SplitError, match=r"block 1: no FILE header"):
        split_blocks("Sure! Here you go:\n" + block("a.json", "{}"))


def test_duplicate_key_names_the_second_block():
    text = block("a.json", "{}") + block("b.json", "{}") + block("a.json", "{}")
    with pytest.raises(SplitError, match=r"block 3: duplicate card key 'a'"):
        split_blocks(text)


@pytest.mark.parametrize("name", ["../evil.json", "a/b.json", "a.txt", ".json", "a b.json", "A.JSON"])
def test_unsafe_or_wrong_file_names_are_rejected(name):
    with pytest.raises(SplitError, match=r"block 1: bad file name"):
        split_blocks(f"FILE: {name}\n{{}}\n")


def test_negative_header_variants_are_not_repaired():
    # bold / lowercase / extra words are not headers, so the text is a headerless block
    for line in ("**FILE: a.json**", "file: a.json", "FILE a.json", "FILE: a.json extra"):
        with pytest.raises(SplitError):
            split_blocks(line + "\n{}\n")


def test_cli_writes_files_and_refuses_to_overwrite(tmp_path, capsys):
    src = tmp_path / "paste.txt"
    src.write_text(block("a.json", '{"x": 1}') + block("b.json", "{}"), encoding="utf-8")
    out = tmp_path / "batch"
    assert main(["intake-split", "--text", str(src), "--out", str(out)]) == 0
    assert sorted(p.name for p in out.iterdir()) == ["a.json", "b.json"]
    assert (out / "a.json").read_text(encoding="utf-8") == '{"x": 1}\n'
    assert "split 2 blocks" in capsys.readouterr().out
    # second run: files exist -> reject, nothing changed
    assert main(["intake-split", "--text", str(src), "--out", str(out)]) == 1
    assert "exists" in capsys.readouterr().out


def test_cli_rejection_writes_nothing(tmp_path, capsys):
    src = tmp_path / "paste.txt"
    src.write_text(block("a.json", "{}") + block("a.json", "{}"), encoding="utf-8")
    out = tmp_path / "batch"
    assert main(["intake-split", "--text", str(src), "--out", str(out)]) == 1
    assert "block 2" in capsys.readouterr().out
    assert not out.exists() or not list(out.iterdir())


def test_malformed_block_reaches_intake_as_input_failure(tmp_path):
    good = (BATCH_A / "bolt-001.json").read_text(encoding="utf-8")
    src = tmp_path / "paste.txt"
    src.write_text(block("bolt-001.json", good.strip()) + block("broken-001.json", "{not json"),
                   encoding="utf-8")
    out = tmp_path / "in"
    assert main(["intake-split", "--text", str(src), "--out", str(out)]) == 0
    res = iv.run_intake(out, "split-1", tmp_path / "o", schema=_schema(), manifest=_manifest(),
                        oracle_paths=[str(ROOT / p) for p in iv.DEFAULT_ORACLE],
                        overrides_dir=None, reviews_dir=None)
    rows = {r["file"]: r for r in json.loads((tmp_path / "o" / "batches" / "split-1.json").read_text())["rows"]}
    assert res["files"] == 2
    assert rows["broken-001.json"]["stage"] == "input"
    assert rows["bolt-001.json"]["status"] == "accepted"


def _schema():
    from mtg_compiler.validate import load_schema
    return load_schema(ROOT / "schema" / "card-dsl.v0.12.json")


def _manifest():
    from mtg_compiler.version import ENGINE_VERSION
    return json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
