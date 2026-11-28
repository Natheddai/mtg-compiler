"""Perchance round-trip pre-screen (tools/perchance_roundtrip.py).

`make` writes one paste file for a batch; `read` turns the pasted answer into
flags and rewrites output/v06/sample-<batch>.md as flagged cards first, then 5
audit cards picked from the batch id. The pre-screen only decides what the
reviewer reads: it never changes a status, the batch report or the store.

Fixture: tests/fixtures/intake/batch-a (8 accepted cards), run through the real
intake into a tmp dir, so ids, rendered text and oracle text are the real ones.
"""

import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtg_compiler import intake_v06 as iv  # noqa: E402
from mtg_compiler.roundtrip_v06 import oracle_clean  # noqa: E402
from mtg_compiler.validate import load_schema  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402

_spec = importlib.util.spec_from_file_location("perchance_roundtrip", ROOT / "tools" / "perchance_roundtrip.py")
pr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pr)

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SCHEMA = load_schema(ROOT / "schema" / "card-dsl.v0.15.json")
BATCH_A = ROOT / "tests" / "fixtures" / "intake" / "batch-a"
ORACLE = [str(ROOT / p) for p in iv.DEFAULT_ORACLE]
INDEX = iv.load_oracle_index(ORACLE)
BATCH = "t1"


@pytest.fixture
def out(tmp_path):
    d = tmp_path / "v06"
    iv.run_intake(BATCH_A, BATCH, d, schema=SCHEMA, manifest=MANIFEST, oracle_paths=ORACLE,
                  overrides_dir=None, reviews_dir=None)
    # Intake marks every card of a first batch with both reasons. Leave only the one the
    # pre-screen does not act on, so the tests below see no kept cards unless they add one.
    set_reasons(d, {r["oracleId"]: [PROMPT_REASON] for r in report(d)["rows"]})
    return d


PROMPT_REASON = "new prompt version 'fixture-1'"
SHAPE_REASON = "first accepted card of shape spell/draw/you"
SOFT_REASON = "soft round-trip divergence"
FALLBACK_REASON = "per-card round-trip fallback"


def set_reasons(out, reasons, batch=BATCH):
    rep = report(out, batch)
    for r in rep["rows"]:
        if r["oracleId"] in reasons:
            r["alwaysSampled"] = reasons[r["oracleId"]]
    (out / "batches" / f"{batch}.json").write_text(json.dumps(rep), encoding="utf-8")


def report(out, batch=BATCH):
    return json.loads((out / "batches" / f"{batch}.json").read_text(encoding="utf-8"))


def pool_ids(out, batch=BATCH):
    rows = [r for r in report(out, batch)["rows"] if r["status"] in ("accepted", "accepted-pending-review")]
    return [r["oracleId"] for r in sorted(rows, key=lambda r: (r["name"], r["oracleId"]))]


def make(out, batch=BATCH):
    return pr.make(batch, out, ORACLE)


def paste_text(out, batch=BATCH):
    return make(out, batch).read_text(encoding="utf-8")


def answer(ids, **verdicts):
    """One `<id> | none` line per id, with per-id overrides (`ids[i]` -> text)."""
    return "\n".join(f"{i} | {verdicts.get(i, 'none')}" for i in ids) + "\n"


def read(out, text, tmp_path, batch=BATCH):
    resp = tmp_path / "response.txt"
    resp.write_text(text, encoding="utf-8")
    return pr.read(batch, resp, out, ORACLE)   # {"flags": {id: reason|None}, "audit": [id], "stray": [id], "path": Path}


# ------------------------------------------------------------------ make

def test_paste_file_has_the_header_once_and_one_block_per_accepted_card(out):
    text = paste_text(out)
    ids = pool_ids(out)
    assert len(ids) == 8
    assert text.startswith(pr.HEADER)
    assert text.count(pr.HEADER) == 1
    assert re.findall(r"^### (\S+)$", text, re.M) == ids  # sorted by (name, id)


def test_each_block_carries_the_id_the_cleaned_oracle_text_and_the_render(out):
    text = paste_text(out)
    rows = {r["oracleId"]: r for r in report(out)["rows"]}
    for oid in pool_ids(out):
        ref = INDEX[oid]
        block = text.split(f"### {oid}\n", 1)[1].split("\n### ", 1)[0]
        assert oracle_clean(ref["oracleText"], ref["name"]) in block
        assert rows[oid]["rendered"] in block
    # the cleaned text, not the raw one: the card's own name is replaced
    assert "Anthem Bearer" not in text.split("### anthem-bearer-test-001\n", 1)[1].split("\n### ", 1)[0]


def test_only_accepted_cards_are_sent(out):
    rep = report(out)
    victim = pool_ids(out)[0]
    pending = pool_ids(out)[1]
    for r in rep["rows"]:
        if r["oracleId"] == victim:
            r["status"] = "unsupported"
        if r["oracleId"] == pending:
            r["status"] = "accepted-pending-review"
    (out / "batches" / f"{BATCH}.json").write_text(json.dumps(rep), encoding="utf-8")
    ids = re.findall(r"^### (\S+)$", paste_text(out), re.M)
    assert victim not in ids          # negative: a rejected card is never sent
    assert pending in ids             # positive: pending-review is still read
    assert len(ids) == 7


def test_header_states_the_answer_format_and_the_when_whenever_note_and_cites_no_rule_numbers(out):
    h = pr.HEADER
    assert "<id> | none" in h
    assert "<id> | <every difference, at most 40 words>" in h
    assert re.search(r"\bWhen\b.*\bWhenever\b.*same", h, re.S)
    assert not re.search(r"\b\d{3}\.\d+[a-z]?\b", h)   # no 702.15-style rule numbers
    assert not re.search(r"(?i)\brule \d", h)
    assert "<id> | none" not in paste_text(out).split(pr.HEADER, 1)[1]  # the header is the only instruction


def test_paste_file_is_byte_stable(out):
    first = make(out).read_bytes()
    assert make(out).read_bytes() == first
    # row order in the batch report does not matter
    rep = report(out)
    rep["rows"].reverse()
    (out / "batches" / f"{BATCH}.json").write_text(json.dumps(rep), encoding="utf-8")
    assert make(out).read_bytes() == first
    # no timestamps or absolute paths, plain \n, one trailing newline
    assert b"\r" not in first and first.endswith(b"\n") and not first.endswith(b"\n\n")
    assert str(out).encode() not in first
    assert not re.search(rb"20\d\d-\d\d-\d\d", first)


def test_make_fails_without_a_batch_report_or_without_cards(out, tmp_path):
    with pytest.raises(SystemExit):
        pr.make("nope", out, ORACLE)
    rep = report(out)
    for r in rep["rows"]:
        r["status"] = "unsupported"
    (out / "batches" / f"{BATCH}.json").write_text(json.dumps(rep), encoding="utf-8")
    with pytest.raises(SystemExit):
        make(out)


# ------------------------------------------------------------------ parse and flag rules

def flags(out, text, tmp_path):
    return read(out, text, tmp_path)["flags"]


def test_none_is_unflagged_and_case_and_spacing_do_not_matter(out, tmp_path):
    ids = pool_ids(out)
    text = f"{ids[0]} | none\n{ids[1]}|  NONE  \n" + answer(ids[2:])
    f = flags(out, text, tmp_path)
    assert all(v is None for v in f.values())


def test_a_difference_is_flagged_and_keeps_its_text(out, tmp_path):
    ids = pool_ids(out)
    f = flags(out, answer(ids, **{ids[3]: "render drops the draw"}), tmp_path)
    assert f[ids[3]] == "render drops the draw"
    assert all(f[i] is None for i in ids if i != ids[3])


def test_none_followed_by_anything_is_flagged(out, tmp_path):
    ids = pool_ids(out)
    f = flags(out, answer(ids, **{ids[0]: "none, but it drops the draw", ids[1]: "none | extra"}), tmp_path)
    assert f[ids[0]] and f[ids[1]]
    assert all(f[i] is None for i in ids[2:])


def test_a_pipe_inside_the_difference_text_splits_on_the_first_pipe_only(out, tmp_path):
    ids = pool_ids(out)
    f = flags(out, answer(ids, **{ids[0]: "drops X | adds Y"}), tmp_path)
    assert f[ids[0]] == "drops X | adds Y"


def test_a_missing_line_is_flagged(out, tmp_path):
    ids = pool_ids(out)
    f = flags(out, answer(ids[:4] + ids[5:]), tmp_path)
    assert f[ids[4]] and "no line" in f[ids[4]]
    assert all(f[i] is None for i in ids if i != ids[4])


def test_a_duplicate_line_is_flagged_even_when_both_say_none(out, tmp_path):
    ids = pool_ids(out)
    f = flags(out, answer(ids) + f"{ids[2]} | none\n", tmp_path)
    assert f[ids[2]] and "duplicate" in f[ids[2]]
    assert all(f[i] is None for i in ids if i != ids[2])


def test_a_duplicate_keeps_every_text_it_was_given(out, tmp_path):
    ids = pool_ids(out)
    f = flags(out, answer(ids, **{ids[2]: "drops the draw"}) + f"{ids[2]} | adds a target\n", tmp_path)
    assert "drops the draw" in f[ids[2]] and "adds a target" in f[ids[2]]


@pytest.mark.parametrize("bad", ["{id}", "{id} none", "{id} |", "{id} |   ", "{id} - none", "| none"])
def test_a_malformed_line_is_flagged(out, tmp_path, bad):
    ids = pool_ids(out)
    text = answer(ids[1:]) + bad.format(id=ids[0]) + "\n"
    f = flags(out, text, tmp_path)
    assert f[ids[0]]  # no well-formed line for it -> flagged, never silently ok
    assert all(f[i] is None for i in ids[1:])


def test_a_malformed_line_does_not_clear_a_card_that_has_a_good_none_line(out, tmp_path):
    ids = pool_ids(out)
    f = flags(out, answer(ids) + f"{ids[0]} |\n", tmp_path)
    assert f[ids[0]] and "malformed" in f[ids[0]]


def test_blank_lines_crlf_and_surrounding_whitespace_are_ignored(out, tmp_path):
    ids = pool_ids(out)
    text = "\r\n\r\n" + answer(ids).replace("\n", "\r\n") + "\r\n   \r\n"
    f = flags(out, text, tmp_path)
    assert all(v is None for v in f.values())


def test_a_line_for_an_unknown_id_is_stray_and_clears_nothing(out, tmp_path):
    ids = pool_ids(out)
    res = read(out, answer(ids[1:]) + "not-in-batch | none\n", tmp_path)
    f = res["flags"]
    assert "not-in-batch" not in f
    assert f[ids[0]]                       # still missing
    assert res["stray"] == ["not-in-batch"]
    assert "not-in-batch" in (out / f"sample-{BATCH}.md").read_text(encoding="utf-8")


def test_an_empty_answer_flags_every_card(out, tmp_path):
    ids = pool_ids(out)
    f = flags(out, "", tmp_path)
    assert set(f) == set(ids) and all(f.values())


# ------------------------------------------------------------------ the one tolerance: how `none` is written

def only_first(out, tmp_path, first_line):
    """Answer every card with a plain `none` except the first, whose line is `first_line`."""
    ids = pool_ids(out)
    return ids, flags(out, first_line.format(id=ids[0]) + "\n" + answer(ids[1:]), tmp_path)


@pytest.mark.parametrize("line", [
    "`{id} | none`",            # backticks around the whole line
    "{id} | `none`",            # backticks around the verdict
    "`{id}` | `none`",          # backticks around each part
    "```{id} | none```",        # a run of backticks
    "- {id} | none",            # leading bullets
    "* {id} | none",
    "• {id} | none",
    "-   {id} | none",
    "{id} | none.",             # one trailing period
    "{id} | NONE.",
    "{id} | `none`.",
    "{id} | `none.`",
    "- `{id} | none.`",         # all three together
])
def test_none_written_with_backticks_a_bullet_or_one_trailing_period_is_unflagged(out, tmp_path, line):
    ids, f = only_first(out, tmp_path, line)
    assert f[ids[0]] is None
    assert all(v is None for v in f.values())


@pytest.mark.parametrize("line", [
    "{id} | none, but it drops the draw",
    "{id} | none..",             # only one period
    "{id} | none!",
    "{id} | none;",
    "{id} | **none**",           # other markup stays strict
    "{id} | \"none\"",
    "{id} | (none)",
    "{id} | none (no difference)",
    "{id} | none.\n{id} | none",  # and a duplicate is still a duplicate
    "{id} | no difference",
    "{id} | `none` `none`",
    "{id} | ``",
    "{id} | .",
])
def test_anything_else_near_none_stays_flagged(out, tmp_path, line):
    ids, f = only_first(out, tmp_path, line)
    assert f[ids[0]]
    assert all(v is None for i, v in f.items() if i != ids[0])


def test_a_bullet_or_backticks_do_not_rescue_a_line_that_is_not_none(out, tmp_path):
    ids = pool_ids(out)
    f = flags(out, f"- {ids[0]} | drops the draw\n`{ids[1]} | adds a target`\n" + answer(ids[2:]), tmp_path)
    assert f[ids[0]] and f[ids[1]]          # not read as `none`; the card is flagged either way
    assert not any(f[i] for i in ids[2:])


def test_a_difference_keeps_its_backticks_and_period(out, tmp_path):
    ids = pool_ids(out)
    f = flags(out, answer(ids, **{ids[0]: "`drops the draw`.", ids[1]: "drops the draw."}), tmp_path)
    assert f[ids[0]] == "`drops the draw`." and f[ids[1]] == "drops the draw."


def test_a_bulleted_none_for_an_unknown_id_is_still_stray(out, tmp_path):
    ids = pool_ids(out)
    res = read(out, answer(ids[1:]) + "- not-in-batch | none.\n", tmp_path)
    assert res["flags"][ids[0]] and res["stray"] == ["not-in-batch"]


def test_the_tolerance_does_not_change_a_plain_none_or_a_malformed_line(out, tmp_path):
    ids = pool_ids(out)
    f = flags(out, answer(ids[1:]) + f"{ids[0]} |\n", tmp_path)      # empty verdict: still malformed
    assert f[ids[0]] and "malformed" in f[ids[0]]


# ------------------------------------------------------------------ audit pick

def audit(out, text, tmp_path, batch=BATCH):
    return read(out, text, tmp_path, batch)["audit"]


def test_audit_is_five_unflagged_cards(out, tmp_path):
    ids = pool_ids(out)
    a = audit(out, answer(ids, **{ids[0]: "x", ids[1]: "y"}), tmp_path)
    assert len(a) == 5 and len(set(a)) == 5
    assert not set(a) & {ids[0], ids[1]}


def test_audit_is_the_same_on_every_run_for_the_same_batch_and_answer(out, tmp_path):
    ids = pool_ids(out)
    assert audit(out, answer(ids), tmp_path) == audit(out, answer(ids), tmp_path)


def test_audit_does_not_depend_on_the_order_of_the_answer_lines(out, tmp_path):
    ids = pool_ids(out)
    lines = answer(ids).splitlines()
    assert audit(out, "\n".join(lines) + "\n", tmp_path) == audit(out, "\n".join(reversed(lines)) + "\n", tmp_path)


def test_audit_depends_on_the_batch_id(out, tmp_path):
    ids = pool_ids(out)
    picks = set()
    for b in ("t1", "t2", "t3", "t4", "t5", "t6"):
        (out / "batches" / f"{b}.json").write_text((out / "batches" / f"{BATCH}.json").read_text(encoding="utf-8"),
                                                    encoding="utf-8")
        picks.add(tuple(audit(out, answer(ids), tmp_path, b)))
    assert len(picks) > 1


def test_flagging_a_card_outside_the_audit_leaves_the_audit_unchanged(out, tmp_path):
    ids = pool_ids(out)
    base = audit(out, answer(ids), tmp_path)
    outside = next(i for i in ids if i not in base)
    assert audit(out, answer(ids, **{outside: "drops the draw"}), tmp_path) == base


def test_flagging_an_audit_card_replaces_it_and_only_it(out, tmp_path):
    ids = pool_ids(out)
    base = audit(out, answer(ids), tmp_path)
    again = audit(out, answer(ids, **{base[0]: "drops the draw"}), tmp_path)
    assert base[0] not in again and len(again) == 5
    assert set(base[1:]) <= set(again)


def test_fewer_than_five_unflagged_cards_are_all_audited(out, tmp_path):
    ids = pool_ids(out)
    verdicts = {i: "differs" for i in ids[:5]}      # 5 flagged, 3 unflagged
    a = audit(out, answer(ids, **verdicts), tmp_path)
    assert sorted(a) == sorted(ids[5:])


def test_nothing_unflagged_means_an_empty_audit(out, tmp_path):
    ids = pool_ids(out)
    assert audit(out, answer(ids, **{i: "differs" for i in ids}), tmp_path) == []


# ------------------------------------------------------------------ sample file

def sections(md):
    """Card headings in file order: [(section, oracleId)]."""
    sec, res = None, []
    for ln in md.splitlines():
        if ln.startswith("# "):
            continue
        m = re.match(r"^## (Flagged|Kept|Audit)\b", ln)
        if m:
            sec = m.group(1)
        m = re.match(r"^### \d+\. .* — `(.+)`$", ln)
        if m:
            res.append((sec, m.group(1)))
    return res


def test_sample_file_lists_flagged_cards_first_then_the_audit(out, tmp_path):
    ids = pool_ids(out)
    res = read(out, answer(ids, **{ids[6]: "drops the draw", ids[2]: "adds a target"}), tmp_path)
    got = sections((out / f"sample-{BATCH}.md").read_text(encoding="utf-8"))
    assert [g for g in got if g[0] == "Flagged"] == [("Flagged", ids[2]), ("Flagged", ids[6])]
    assert got[:2] == [("Flagged", ids[2]), ("Flagged", ids[6])]
    assert [g[1] for g in got[2:]] == sorted(res["audit"], key=ids.index) and len(got) == 2 + 5
    assert all(g[0] == "Audit" for g in got[2:])


def test_flagged_cards_show_perchances_text_oracle_render_and_json(out, tmp_path):
    ids = pool_ids(out)
    read(out, answer(ids, **{ids[0]: "drops the draw"}), tmp_path)
    md = (out / f"sample-{BATCH}.md").read_text(encoding="utf-8")
    card = md.split(f"`{ids[0]}`", 1)[1].split("\n### ", 1)[0]
    ref = INDEX[ids[0]]
    assert "drops the draw" in card
    assert oracle_clean(ref["oracleText"], ref["name"]) in card
    assert {r["oracleId"]: r for r in report(out)["rows"]}[ids[0]]["rendered"] in card
    assert '"schemaVersion"' not in card and '"name"' in card   # the card JSON, from the store


def test_unflagged_cards_outside_the_audit_are_not_shown_but_are_counted(out, tmp_path):
    ids = pool_ids(out)
    res = read(out, answer(ids), tmp_path)
    md = (out / f"sample-{BATCH}.md").read_text(encoding="utf-8")
    shown = {g[1] for g in sections(md)}
    assert len(shown) == 5 and shown == set(res["audit"])
    assert "Flagged: 0" in md and "Unflagged: 8" in md and "audit: 5" in md.lower()


def test_a_missing_line_is_shown_as_flagged_with_its_reason(out, tmp_path):
    ids = pool_ids(out)
    read(out, answer(ids[1:]), tmp_path)
    md = (out / f"sample-{BATCH}.md").read_text(encoding="utf-8")
    assert sections(md)[0] == ("Flagged", ids[0])
    assert "no line" in md


def test_card_without_a_store_entry_still_shows_and_says_so(out, tmp_path):
    ids = pool_ids(out)
    for p in (out / "store").glob("*.json"):
        p.unlink()
    read(out, answer(ids, **{ids[0]: "differs"}), tmp_path)
    md = (out / f"sample-{BATCH}.md").read_text(encoding="utf-8")
    assert sections(md)[0] == ("Flagged", ids[0])
    assert "not in the store" in md


def test_read_is_byte_stable(out, tmp_path):
    ids = pool_ids(out)
    text = answer(ids, **{ids[1]: "differs"})
    read(out, text, tmp_path)
    first = (out / f"sample-{BATCH}.md").read_bytes()
    read(out, text, tmp_path)
    assert (out / f"sample-{BATCH}.md").read_bytes() == first
    assert str(tmp_path).encode() not in first


# ------------------------------------------------------------------ cards intake already wants read

def test_a_new_shape_card_is_kept_whatever_perchance_answers(out, tmp_path):
    ids = pool_ids(out)
    set_reasons(out, {ids[3]: [SHAPE_REASON, PROMPT_REASON]})
    res = read(out, answer(ids), tmp_path)
    md = (out / f"sample-{BATCH}.md").read_text(encoding="utf-8")
    assert sections(md)[0] == ("Kept", ids[3])
    assert res["kept"] == [ids[3]] and res["flags"][ids[3]] is None
    card = md.split(f"`{ids[3]}`", 1)[1].split("\n### ", 1)[0]
    assert SHAPE_REASON in card                  # marked with its intake reason
    assert PROMPT_REASON not in card             # not with the one that is dropped


def test_a_soft_divergence_card_is_kept_whatever_perchance_answers(out, tmp_path):
    ids = pool_ids(out)
    set_reasons(out, {ids[0]: [SOFT_REASON]})
    res = read(out, answer(ids), tmp_path)
    assert res["kept"] == [ids[0]]
    md = (out / f"sample-{BATCH}.md").read_text(encoding="utf-8")
    assert sections(md)[0] == ("Kept", ids[0]) and SOFT_REASON in md


def test_a_new_prompt_version_alone_keeps_nothing(out, tmp_path):
    ids = pool_ids(out)                           # the fixture gives every card only that reason
    res = read(out, answer(ids), tmp_path)
    assert res["kept"] == []
    md = (out / f"sample-{BATCH}.md").read_text(encoding="utf-8")
    assert {g[0] for g in sections(md)} == {"Audit"} and PROMPT_REASON not in md


def test_a_per_card_fallback_alone_keeps_nothing(out, tmp_path):
    ids = pool_ids(out)                           # ruled: only new shape and soft divergence are kept
    set_reasons(out, {ids[0]: [FALLBACK_REASON]})
    assert read(out, answer(ids), tmp_path)["kept"] == []


def test_a_kept_card_that_is_also_flagged_is_shown_once_under_flagged_with_both(out, tmp_path):
    ids = pool_ids(out)
    set_reasons(out, {ids[2]: [SHAPE_REASON]})
    res = read(out, answer(ids, **{ids[2]: "drops the draw"}), tmp_path)
    md = (out / f"sample-{BATCH}.md").read_text(encoding="utf-8")
    assert [g for g in sections(md) if g[1] == ids[2]] == [("Flagged", ids[2])]
    card = md.split(f"`{ids[2]}`", 1)[1].split("\n### ", 1)[0]
    assert "drops the draw" in card and SHAPE_REASON in card
    assert res["kept"] == []                      # kept lists only the cards that are not already flagged


def test_the_section_order_is_flagged_then_kept_then_audit(out, tmp_path):
    ids = pool_ids(out)
    set_reasons(out, {ids[5]: [SOFT_REASON], ids[1]: [SHAPE_REASON]})
    read(out, answer(ids, **{ids[7]: "differs"}), tmp_path)
    got = sections((out / f"sample-{BATCH}.md").read_text(encoding="utf-8"))
    assert [g[0] for g in got] == ["Flagged", "Kept", "Kept"] + ["Audit"] * 5
    assert [g[1] for g in got[:3]] == [ids[7], ids[1], ids[5]]


def test_kept_cards_are_not_audit_candidates(out, tmp_path):
    ids = pool_ids(out)
    set_reasons(out, {i: [SHAPE_REASON] for i in ids[:3]})
    res = read(out, answer(ids), tmp_path)
    assert res["kept"] == ids[:3]
    assert not set(res["audit"]) & set(ids[:3])
    assert len(res["audit"]) == 5 and set(res["audit"]) == set(ids[3:])   # all that remain


def test_audit_stays_stable_when_a_kept_card_is_flagged_instead(out, tmp_path):
    ids = pool_ids(out)
    set_reasons(out, {ids[0]: [SHAPE_REASON]})
    base = read(out, answer(ids), tmp_path)["audit"]
    assert read(out, answer(ids, **{ids[0]: "differs"}), tmp_path)["audit"] == base


def test_the_summary_counts_kept_cards(out, tmp_path):
    ids = pool_ids(out)
    set_reasons(out, {ids[0]: [SHAPE_REASON]})
    read(out, answer(ids, **{ids[1]: "differs"}), tmp_path)
    md = (out / f"sample-{BATCH}.md").read_text(encoding="utf-8")
    assert "Flagged: 1." in md and "Kept by intake: 1." in md and "Unflagged: 7." in md and "Audit: 5 of 6." in md


# ------------------------------------------------------------------ the pre-screen never gates

def snapshot(out):
    return {str(p.relative_to(out)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(out.rglob("*")) if p.is_file() and p.name != f"sample-{BATCH}.md"
            and not p.name.startswith("perchance-")}


def test_make_and_read_change_no_status_report_or_store_entry(out, tmp_path):
    before = snapshot(out)
    ids = pool_ids(out)
    make(out)
    read(out, answer(ids, **{i: "differs" for i in ids}), tmp_path)   # flag everything
    assert snapshot(out) == before
    assert {r["status"] for r in report(out)["rows"]} == {"accepted"}


def test_the_prescreen_does_not_touch_the_hard_round_trip_gate(out):
    src = (ROOT / "tools" / "perchance_roundtrip.py").read_text(encoding="utf-8")
    assert "roundtrip(" not in src.replace("oracle_clean", "")        # it never re-judges a card
    assert "status\"] =" not in src and "status'] =" not in src       # and never assigns a status


# ------------------------------------------------------------------ CLI

def test_cli_make_then_read(out, tmp_path, capsys):
    ids = pool_ids(out)
    assert pr.main(["make", "--batch", BATCH, "--out", str(out), "--oracle", *ORACLE]) == 0
    paste = Path(capsys.readouterr().out.strip().splitlines()[-1])
    assert paste.read_text(encoding="utf-8").startswith(pr.HEADER)
    resp = tmp_path / "r.txt"
    resp.write_text(answer(ids, **{ids[0]: "differs"}), encoding="utf-8")
    assert pr.main(["read", "--batch", BATCH, str(resp), "--out", str(out), "--oracle", *ORACLE]) == 0
    assert "Flagged: 1" in capsys.readouterr().out
    assert sections((out / f"sample-{BATCH}.md").read_text(encoding="utf-8"))[0] == ("Flagged", ids[0])


# ------------------------------------------------------------------ "this Equipment" / "this Aura" (0.3.6 slice)

@pytest.mark.parametrize("text,want", [
    ("Sacrifice this Equipment: Draw a card.", "Sacrifice ~: Draw a card."),
    ("When this Aura enters, draw a card.", "When ~ enters, draw a card."),
    ("Sacrifice this artifact: Draw a card.", "Sacrifice ~: Draw a card."),                   # already so
    ("Sacrifice this enchantment: Draw a card.", "Sacrifice ~: Draw a card."),
    ("Sacrifice this Vehicle: Draw a card.", "Sacrifice this Vehicle: Draw a card."),          # not in the set: left alone
])
def test_this_equipment_and_this_aura_are_self_references(text, want):
    assert oracle_clean(text, "Some Name") == want


@pytest.mark.parametrize("text", [
    "Equipped creature gets +1/+1.",                      # a host word is not a self-reference
    "Enchanted creature gets +1/+1.",
    "Destroy target Equipment.",                          # no "this"
    "Attach target Equipment you control to this creature's controller.".replace("this creature's", "this player's"),
    "Until end of turn, this equipment-like effect lasts.",   # "equipment-like" is not the word "Equipment"
    "Return this turn's Auras.",                          # "this turn's"
])
def test_other_this_phrases_are_not_rewritten(text):
    assert "~" not in oracle_clean(text, "Some Name")


# ------------------------------------------------------------------ watcher triggers (engine 0.3.7, slice E1)

from mtg_compiler import roundtrip_v06 as rt  # noqa: E402

_VOCAB = rt.Vocabulary(MANIFEST)
_WATCH = {"of": "permanent", "other": True, "controller": "you", "types": ["Creature"]}


def _watch_card(src, on="dies", one_or_more=False):
    trig = {"on": on, "source": src}
    if one_or_more:
        trig["oneOrMore"] = True
    return {"name": "Zed Watcher", "abilities": [{"kind": "triggered", "trigger": trig, "effects": [
        {"node": "draw", "target": {"controller": "you", "of": "player"}, "count": 1}]}]}


def test_a_nontoken_watcher_selector_renders_and_keys():
    s = {**_WATCH, "token": False}
    assert rt.render_selector(s) == "another nontoken creature you control"
    assert "non:token" in rt.selector_keys(s)
    assert rt.render_selector({**_WATCH, "token": True}) == "another token creature you control"
    assert "non:token" not in rt.selector_keys({**_WATCH, "token": True})      # negative: `token: true` is not "non"
    assert "non:token" not in rt.selector_keys(_WATCH)


@pytest.mark.parametrize("src,text", [
    (_WATCH, "Whenever another creature you control dies, draw a card."),
    ({**_WATCH, "token": False}, "Whenever another nontoken creature you control dies, draw a card."),
    ({"of": "permanent", "controller": "you", "types": ["Creature"]}, "Whenever a creature you control dies, draw a card."),
])
def test_a_watcher_trigger_round_trips(src, text):
    r = rt.roundtrip(_watch_card(src), text, _VOCAB)
    assert r["hard"] == [], r


@pytest.mark.parametrize("on,verb", [("dies", "dies"), ("entersBattlefield", "enters"), ("leavesBattlefield", "leaves the battlefield")])
def test_the_three_watcher_events_render(on, verb):
    r = rt.roundtrip(_watch_card(_WATCH, on), f"Whenever another creature you control {verb}, draw a card.", _VOCAB)
    assert r["hard"] == [], r


def test_a_nontoken_word_in_the_oracle_text_but_not_in_the_dsl_is_a_hard_mismatch():
    r = rt.roundtrip(_watch_card(_WATCH), "Whenever another nontoken creature you control dies, draw a card.", _VOCAB)
    assert any("non:token" in h for h in r["hard"]), r
    r2 = rt.roundtrip(_watch_card({**_WATCH, "token": False}), "Whenever another creature you control dies, draw a card.", _VOCAB)
    assert any("non:token" in h for h in r2["hard"]), r2


def test_one_or_more_renders_plural_and_round_trips():
    c = _watch_card(_WATCH, "dies", one_or_more=True)
    assert rt.render_ability(c["abilities"][0]).startswith("whenever one or more other creatures you control die,")
    assert rt.roundtrip(c, "Whenever one or more other creatures you control die, draw a card.", _VOCAB)["hard"] == []
    e = _watch_card(_WATCH, "entersBattlefield", one_or_more=True)
    assert rt.roundtrip(e, "Whenever one or more other creatures you control enter, draw a card.", _VOCAB)["hard"] == []


def test_one_or_more_in_one_side_only_is_a_hard_mismatch():
    r = rt.roundtrip(_watch_card(_WATCH, one_or_more=True), "Whenever another creature you control dies, draw a card.", _VOCAB)
    assert any("oneormore" in h for h in r["hard"]), r
    r2 = rt.roundtrip(_watch_card(_WATCH), "Whenever one or more other creatures you control die, draw a card.", _VOCAB)
    assert any("oneormore" in h for h in r2["hard"]), r2
    # negative: "one or more" in an effect is not a trigger key
    spell = {"name": "S", "spell": {"effects": [{"node": "draw", "target": {"controller": "you", "of": "player"}, "count": 1}]}}
    assert "oneormore" not in " ".join(rt.roundtrip(spell, "Draw a card. Discard one or more cards.", _VOCAB)["hard"])


def test_a_plural_the_renderer_cannot_spell_is_unrenderable_not_guessed():
    c = _watch_card({"of": "permanent", "controller": "you", "subtypes": ["Nautilus"]}, one_or_more=True)   # no table plural for it: no guess
    r = rt.roundtrip(c, "Whenever one or more other Nautiluses you control die, draw a card.", _VOCAB)
    assert r["hard"] and r["hard"][0].startswith("unrenderable"), r


# ------------------------------------------------------------------ "equipped creature" is the host word (bug in the 0.3.5 round-trip)

_HOST = {"of": "permanent", "relation": "host"}          # the engine's `equippedCreature`: no `types`


def _hard(card, text):
    return rt.roundtrip(card, text, _VOCAB)["hard"]


def test_equipped_creature_with_the_engine_host_selector_has_no_creature_mismatch():
    static = {"name": "Blade", "abilities": [{"kind": "static", "static": "modifyPT", "affected": _HOST,
                                              "power": 1, "toughness": 1, "duration": "indefinite"}]}
    assert _hard(static, "Equipped creature gets +1/+1.") == []
    assert _hard(_watch_card(_HOST, on="dies"), "Whenever equipped creature dies, draw a card.") == []


def test_a_creature_elsewhere_in_the_line_is_still_checked():
    card = {"name": "Blade", "abilities": [{"kind": "triggered", "trigger": {"on": "dies", "source": _HOST}, "effects": [
        {"node": "destroy", "target": {"mode": "target", "of": "permanent"}}]}]}
    assert "type:creature: oracle only (ability 0)" in _hard(card, "Whenever equipped creature dies, destroy target creature.")
    typed = {"name": "Blade", "abilities": [{"kind": "triggered", "trigger": {"on": "dies", "source": _HOST}, "effects": [
        {"node": "destroy", "target": {"mode": "target", "of": "permanent", "types": ["Creature"]}}]}]}
    assert _hard(typed, "Whenever equipped creature dies, destroy target creature.") == []


def test_a_host_phrase_does_not_excuse_a_type_the_dsl_invents():
    typed = {"name": "Blade", "abilities": [{"kind": "triggered", "trigger": {"on": "dies", "source": {**_HOST, "types": ["Land"]}},
                                             "effects": [{"node": "draw", "target": {"controller": "you", "of": "player"}, "count": 1}]}]}
    assert "type:land: DSL only (ability 0)" in _hard(typed, "Whenever equipped creature dies, draw a card.")


# ------------------------------------------------------------------ attacks and combat damage (engine 0.3.8, slice E2)

_DRAW = {"node": "draw", "target": {"controller": "you", "of": "player"}, "count": 1}
_SELF = {"self": True}
_YOURS = {"of": "permanent", "controller": "you", "types": ["Creature"]}


def _trig(on, src, effects=None, **t):
    return {"kind": "triggered", "trigger": {"on": on, "source": src, **t}, "effects": effects or [_DRAW]}


def _card(*abilities):
    return {"name": "Zed Watcher", "abilities": list(abilities)}


@pytest.mark.parametrize("ability,head", [
    (_trig("attacks", _SELF), "whenever ~ attacks, "),
    (_trig("attacks", _YOURS), "whenever creature you control attacks, "),            # E1 renders no article without `other`
    (_trig("attacks", {**_YOURS, "other": True}), "whenever another creature you control attacks, "),
    (_trig("attacks", _YOURS, oneOrMore=True), "whenever one or more creatures you control attack, "),
    (_trig("dealsDamage", _SELF, combat=True, recipient={"of": "player"}), "whenever ~ deals combat damage to a player, "),
    (_trig("dealsDamage", _SELF, combat=True, recipient={"controller": "opponent", "of": "player"}),
     "whenever ~ deals combat damage to an opponent, "),
    (_trig("dealsDamage", _YOURS, combat=True, recipient={"of": "player"}, oneOrMore=True),
     "whenever one or more creatures you control deal combat damage to a player, "),
    (_trig("dealsDamage", _SELF, combat=True), "whenever ~ deals combat damage, "),
    (_trig("dealsDamage", _SELF), "whenever ~ deals damage, "),
])
def test_attack_and_combat_damage_triggers_render(ability, head):
    assert rt.render_ability(ability).startswith(head)


def test_a_one_or_more_trigger_still_refuses_a_self_or_host_source():
    for src in (_SELF, {"of": "permanent", "relation": "host"}):
        with pytest.raises(rt.Unrenderable):
            rt.render_ability(_trig("attacks", src, oneOrMore=True))


def test_one_or_more_of_a_subtype_renders_the_table_plural_and_is_unrenderable_without_one():
    assert rt.render_ability(_trig("attacks", {"of": "permanent", "controller": "you", "subtypes": ["Dwarf"]}, oneOrMore=True)) \
        .startswith("whenever one or more Dwarves you control attack, ")
    with pytest.raises(rt.Unrenderable):
        rt.render_ability(_trig("attacks", {"of": "permanent", "controller": "you", "subtypes": ["Nautilus"]}, oneOrMore=True))


@pytest.mark.parametrize("ability,text", [
    (_trig("attacks", _YOURS), "Whenever a creature you control attacks, draw a card."),
    (_trig("attacks", _YOURS, oneOrMore=True), "Whenever one or more creatures you control attack, draw a card."),
    (_trig("attacks", {"of": "permanent", "relation": "host"}), "Whenever equipped creature attacks, draw a card."),
    (_trig("dealsDamage", {"of": "permanent", "relation": "host"}, combat=True, recipient={"of": "player"}),
     "Whenever equipped creature deals combat damage to a player, draw a card."),
    (_trig("dealsDamage", _SELF, combat=True, recipient={"controller": "opponent", "of": "player"}),
     "Whenever ~ deals combat damage to an opponent, draw a card."),
    (_trig("dealsDamage", _YOURS, combat=True, recipient={"of": "player"}, oneOrMore=True),
     "Whenever one or more creatures you control deal combat damage to a player, draw a card."),
    (_trig("dies", {"of": "permanent", "controller": "opponent", "types": ["Creature"]}),
     "Whenever a creature an opponent controls dies, draw a card."),
    (_trig("dies", {"of": "permanent", "other": True, "controller": "you", "supertypes": ["Legendary"], "types": ["Creature"]}),
     "Whenever another legendary creature you control dies, draw a card."),
    (_trig("dies", {"of": "permanent", "other": True, "controller": "you", "subtypes": ["Dwarf"]}),
     "Whenever another Dwarf you control dies, draw a card."),
])
def test_e2_translations_round_trip_clean(ability, text):
    assert _hard(_card(ability), text) == [], text


@pytest.mark.parametrize("ability,text,expected", [
    (_trig("dealsDamage", _SELF, recipient={"of": "player"}),
     "Whenever ~ deals combat damage to a player, draw a card.", "combat: oracle only (ability 0)"),
    (_trig("dealsDamage", _SELF, combat=True), "Whenever ~ deals damage to a player, draw a card.", "combat: DSL only (ability 0)"),
    (_trig("dealsDamage", _SELF, combat=True, recipient={"of": "player"}),
     "Whenever ~ deals combat damage to an opponent, draw a card.", "opponent: oracle only (ability 0)"),
    (_trig("dealsDamage", _SELF, combat=True, recipient={"controller": "opponent", "of": "player"}),
     "Whenever ~ deals combat damage to a player, draw a card.", "opponent: DSL only (ability 0)"),
    (_trig("attacks", _YOURS), "Whenever one or more creatures you control attack, draw a card.", "oneormore: oracle only (ability 0)"),
    (_trig("attacks", _YOURS, oneOrMore=True), "Whenever a creature you control attacks, draw a card.", "oneormore: DSL only (ability 0)"),
    (_trig("attacks", {"of": "permanent", "types": ["Creature"]}), "Whenever a creature you control attacks, draw a card.",
     "ctl:you: oracle only (ability 0)"),
])
def test_e2_mismatches_are_hard(ability, text, expected):
    assert expected in _hard(_card(ability), text)


def test_the_combat_key_is_a_trigger_phrase_not_the_word_combat_anywhere():
    fog = {"name": "Fog", "spell": {"effects": [{"node": "damage", "amount": 1, "target": {"controller": "you", "of": "player"}}]}}
    assert "combat: oracle only (spell)" not in rt.roundtrip(fog, "Prevent all combat damage that would be dealt this turn.", _VOCAB)["hard"]
    assert "combat" not in rt.oracle_keys("prevent all combat damage that would be dealt this turn.", _VOCAB)
    assert "combat" in rt.oracle_keys("whenever ~ deals combat damage to a player, draw a card.", _VOCAB)
    assert "combat" in rt.unit_keys(_trig("dealsDamage", _SELF, combat=True))
    assert "combat" not in rt.unit_keys(_trig("dealsDamage", _SELF))


# "Whenever ~ enters or attacks" is one oracle line and two abilities (engine COMPILER_README, ruling 4ff86d6)

def _pair(eff1=None, eff2=None):
    return [_trig("entersBattlefield", _SELF, eff1), _trig("attacks", _SELF, eff2)]


def test_enters_or_attacks_pairs_one_oracle_line_with_two_abilities():
    r = rt.roundtrip(_card(*_pair()), "Whenever Zed Watcher enters or attacks, draw a card.", _VOCAB)
    assert r["hard"] == [] and r["perCardFallback"] is False
    r = rt.roundtrip(_card(*_pair()), "Whenever ~ enters the battlefield or attacks, draw a card.", _VOCAB)
    assert r["hard"] == [] and r["perCardFallback"] is False
    two = "Whenever ~ enters or attacks, draw a card.\nWhenever ~ dies, draw a card."
    r = rt.roundtrip(_card(*_pair(), _trig("dies", _SELF)), two, _VOCAB)
    assert r["hard"] == [] and r["perCardFallback"] is False


def test_enters_or_attacks_needs_both_abilities_with_the_same_effects():
    text = "Whenever ~ enters or attacks, draw a card."
    only_one = rt.roundtrip(_card(_trig("entersBattlefield", _SELF)), text, _VOCAB)["hard"]
    assert any(h.startswith("enters or attacks:") for h in only_one), only_one
    only_attacks = rt.roundtrip(_card(_trig("attacks", _SELF)), text, _VOCAB)["hard"]
    assert any(h.startswith("enters or attacks:") for h in only_attacks), only_attacks
    other = [{"node": "gainLife", "amount": 1, "target": {"controller": "you", "of": "player"}}]
    differ = rt.roundtrip(_card(*_pair(None, other)), text, _VOCAB)["hard"]
    assert any(h.startswith("enters or attacks:") for h in differ), differ
    watcher = rt.roundtrip(_card(_trig("entersBattlefield", _YOURS), _trig("attacks", _YOURS)), text, _VOCAB)["hard"]
    assert any(h.startswith("enters or attacks:") for h in watcher), watcher      # both must be the card itself


def test_two_separate_oracle_lines_are_not_an_enters_or_attacks_line():
    two = "Whenever ~ enters, draw a card.\nWhenever ~ attacks, draw a card."
    r = rt.roundtrip(_card(*_pair()), two, _VOCAB)
    assert r["hard"] == [] and r["perCardFallback"] is False
