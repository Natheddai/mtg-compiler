"""Perchance round-trip pre-screen: decide which cards of an intake batch the
reviewer reads. It never accepts or rejects a card.

    python tools/perchance_roundtrip.py make --batch <id>
    python tools/perchance_roundtrip.py read --batch <id> <response.txt>

``make`` writes ``output/v06/perchance-<id>.txt``: a fixed instruction header,
then for each accepted card its id, the cleaned oracle text and the English
render of its DSL. Paste it into Perchance. Perchance answers one line per card,
``<id> | none`` or ``<id> | <every difference, at most 40 words>``.

``read`` turns that answer into flags and rewrites ``output/v06/sample-<id>.md``
(the file intake wrote) as: the flagged cards first, then an audit of 5
unflagged cards picked from the batch id. A card is flagged unless exactly one
well-formed ``none`` line names it, so a missing, duplicate or malformed line
flags the card.

The hard round-trip gate is intake's and is unchanged: status, the batch report
and the store are only ever read here. Offline (C1): reads local files only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtg_compiler import intake_v06 as iv  # noqa: E402
from mtg_compiler.roundtrip_v06 import oracle_clean  # noqa: E402

AUDIT_SIZE = 5
# Intake reasons that keep a card in the read list whatever Perchance answers: the intake found a
# concrete risk there. "new prompt version" is deliberately not one (every card of a first batch has
# it; the audit covers that risk), and neither is the per-card round-trip fallback (not ruled in).
KEEP_PREFIX = "first accepted card of shape"
KEEP_EXACT = "soft round-trip divergence"
READ_STATUSES = ("accepted", "accepted-pending-review")

HEADER = """\
You are checking machine translations of Magic: The Gathering cards. Each card below gives its ORACLE text and the ENGLISH RENDER of a translation of it.

For every card, list every difference between the ORACLE text and the ENGLISH RENDER: anything the render drops, adds or changes. "When" and "Whenever" are the same.

Answer with exactly one line per card, in the order given, and nothing else:
<id> | none
<id> | <every difference, at most 40 words>

Use the id exactly as shown after ###. Write none only when there is no difference.

"""


def _pool(batch: str, out_dir: Path) -> list[dict]:
    path = Path(out_dir) / "batches" / f"{batch}.json"
    if not path.is_file():
        raise SystemExit(f"no batch report at {path}; run `intake --batch {batch}` first")
    rows = json.loads(path.read_text(encoding="utf-8"))["rows"]
    pool = sorted((r for r in rows if r["status"] in READ_STATUSES), key=lambda r: (r["name"], r["oracleId"]))
    if not pool:
        raise SystemExit(f"batch {batch!r} has no accepted cards to pre-screen")
    return pool


def _oracle_text(row: dict, index: dict) -> str:
    ref = index.get(row["oracleId"])
    if ref is None:
        raise SystemExit(f"{row['oracleId']} is not in the oracle data")
    return oracle_clean(ref["oracleText"], ref["name"], type_line=ref["typeLine"])


def _oracle_paths(paths) -> list[str]:
    return [str(p) for p in paths] if paths else [str(ROOT / p) for p in iv.DEFAULT_ORACLE]


# ------------------------------------------------------------------ make

def make(batch: str, out_dir, oracle_paths=None, paste_path=None) -> Path:
    out_dir = Path(out_dir)
    pool = _pool(batch, out_dir)
    index = iv.load_oracle_index(_oracle_paths(oracle_paths))
    blocks = [f"### {r['oracleId']}\nORACLE:\n{_oracle_text(r, index)}\nRENDER:\n{r['rendered'] or ''}" for r in pool]
    path = Path(paste_path) if paste_path else out_dir / f"perchance-{batch}.txt"
    path.write_text(HEADER + "\n\n".join(blocks) + "\n", encoding="utf-8", newline="\n")
    return path


# ------------------------------------------------------------------ read

_BULLET = re.compile(r"^[-*\u2022]\s*")


def none_line(line: str) -> str | None:
    """The id of a line that says `none`, allowing three ways of writing it and nothing else:
    surrounding backticks, one leading bullet (`-`, `*`, `\u2022`) and one trailing period after the
    verdict. Returns None for every other line, which then gets the strict reading."""
    t = line.strip("` \t")
    t = _BULLET.sub("", t, count=1).strip("` \t")
    left, sep, right = t.partition("|")
    if not sep:
        return None
    v = right.strip().strip("`")
    if v.endswith("."):
        v = v[:-1]
    if v.strip("`").lower() != "none":
        return None
    return left.strip("` \t") or None


def parse_answer(text: str, ids: set[str]) -> tuple[dict[str, list[tuple[str, str]]], list[str]]:
    """({id: [("ok", verdict) | ("malformed", line), ...]}, stray lines).

    A line is well-formed when it is ``<id> | <verdict>`` with a non-empty verdict
    (split on the first pipe). The only tolerance is in how ``none`` is written
    (see ``none_line``). A line that names a card of the batch but is not
    well-formed is recorded against that card; a line that names nothing in the
    batch is stray."""
    recs: dict[str, list[tuple[str, str]]] = {}
    stray: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        nid = none_line(line)
        if nid is not None:
            if nid in ids:
                recs.setdefault(nid, []).append(("ok", "none"))
            else:
                stray.append(nid)
            continue
        left, sep, right = line.partition("|")
        oid, verdict = left.strip(), right.strip()
        if sep and oid in ids and verdict:
            recs.setdefault(oid, []).append(("ok", verdict))
            continue
        named = oid if oid in ids else line.split()[0]
        if named in ids:
            recs.setdefault(named, []).append(("malformed", line))
        else:
            stray.append(oid or line)
    return recs, stray


def _flag(records: list[tuple[str, str]]) -> str | None:
    """None when exactly one well-formed `none` names the card, else why it is flagged."""
    if not records:
        return "no line in the answer"
    if len(records) == 1 and records[0][0] == "ok":
        v = records[0][1]
        return None if v.lower() == "none" else v
    why = []
    if any(k == "malformed" for k, _ in records):
        why.append("malformed line: " + " / ".join(t for k, t in records if k == "malformed"))
    if len(records) > 1:
        why.append("duplicate lines: " + " / ".join(t for k, t in records if k == "ok"))
    return "; ".join(why)


def kept_reasons(row: dict) -> list[str]:
    """The intake reasons of this row that keep it in the read list."""
    return [w for w in row.get("alwaysSampled") or [] if w.startswith(KEEP_PREFIX) or w == KEEP_EXACT]


def audit_pick(batch: str, unflagged: list[str]) -> list[str]:
    """The AUDIT_SIZE unflagged cards with the smallest sha256(batch, id). Ranking
    each card by its own hash makes the pick a pure function of the batch id and
    the set of unflagged cards: answer order does not matter, and flagging a card
    that is not in the audit leaves the audit unchanged."""
    rank = sorted(unflagged, key=lambda i: hashlib.sha256(f"{batch}\n{i}".encode()).hexdigest())
    return rank[:AUDIT_SIZE]


def read(batch: str, response_path, out_dir, oracle_paths=None) -> dict:
    out_dir = Path(out_dir)
    pool = _pool(batch, out_dir)
    ids = [r["oracleId"] for r in pool]
    recs, stray = parse_answer(Path(response_path).read_text(encoding="utf-8"), set(ids))
    flags = {i: _flag(recs.get(i, [])) for i in ids}
    kept_all = {r["oracleId"] for r in pool if kept_reasons(r)}
    kept = [i for i in ids if i in kept_all and flags[i] is None]   # already-flagged cards show under Flagged
    # Kept cards are read anyway, so they are not audit candidates; the pick stays a pure function of
    # the batch id and the report.
    unflagged = [i for i in ids if flags[i] is None and i not in kept_all]
    chosen = set(audit_pick(batch, unflagged))
    audit = [i for i in ids if i in chosen]
    index = iv.load_oracle_index(_oracle_paths(oracle_paths))
    path = out_dir / f"sample-{batch}.md"
    path.write_text(_render(batch, pool, flags, kept, audit, stray, index, out_dir),
                    encoding="utf-8", newline="\n")
    return {"flags": flags, "kept": kept, "audit": audit, "stray": stray, "path": path}


def _store_card(batch: str, row: dict, out_dir: Path) -> dict | None:
    p = out_dir / "store" / f"{row['oracleTextSha256']}.json"
    if not p.is_file():
        return None
    e = json.loads(p.read_text(encoding="utf-8"))
    return e["file"]["cards"][0] if e.get("batch") == batch else None


def _render(batch, pool, flags, kept, audit, stray, index, out_dir: Path) -> str:
    flagged = [r for r in pool if flags[r["oracleId"]] is not None]
    kept_rows = [r for r in pool if r["oracleId"] in set(kept)]
    audited = [r for r in pool if r["oracleId"] in set(audit)]
    n_unflagged = len(pool) - len(flagged)
    n_candidates = len([r for r in pool if flags[r["oracleId"]] is None and not kept_reasons(r)])
    out = [f"# v0.6 round-trip pre-screen — batch `{batch}`", "",
           "Perchance compared each card's oracle text with the English render of its DSL. Read the flagged "
           "cards, the cards intake keeps for a reason of its own (a new shape or a soft divergence), then the "
           "audit cards, which are unflagged cards picked from the batch id to check that Perchance's "
           "`none` can be trusted. This file only chooses what to read: it accepts and rejects nothing, "
           "and statuses are still intake's.", "",
           f"Flagged: {len(flagged)}. Kept by intake: {len(kept_rows)}. Unflagged: {n_unflagged}. "
           f"Audit: {len(audited)} of {n_candidates}.", ""]
    if stray:
        out += ["Stray lines (id not in this batch, ignored): " + ", ".join(f"`{s}`" for s in stray), ""]
    n = 0

    def card(r, why):
        nonlocal n
        n += 1
        ref_text = _oracle_text(r, index)
        lines = [f"### {n}. {r['name']} — `{r['oracleId']}`", "", f"Status: {r['status']}."]
        if why is not None:
            lines.append(f"Perchance: {why}")
        if kept_reasons(r):
            lines.append("Kept by intake: " + "; ".join(kept_reasons(r)))
        lines += ["", "Oracle text:", "", "```text", ref_text, "```", "",
                  "Rendered DSL:", "", "```text", r["rendered"] or "", "```", ""]
        doc = _store_card(batch, r, out_dir)
        if doc is None:
            lines += ["JSON: not in the store for this batch.", ""]
        else:
            lines += ["JSON:", "", "```json", json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False), "```", ""]
        return lines

    out += ["## Flagged", ""]
    if not flagged:
        out += ["None.", ""]
    for r in flagged:
        out += card(r, flags[r["oracleId"]])
    out += ["## Kept by intake (unflagged)", ""]
    if not kept_rows:
        out += ["None.", ""]
    for r in kept_rows:
        out += card(r, None)
    out += ["## Audit (unflagged)", ""]
    if not audited:
        out += ["None.", ""]
    for r in audited:
        out += card(r, None)
    return "\n".join(out).rstrip("\n") + "\n"


# ------------------------------------------------------------------ CLI

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("make", "read"):
        p = sub.add_parser(name)
        p.add_argument("--batch", required=True)
        p.add_argument("--out", default="output/v06")
        p.add_argument("--oracle", nargs="+", default=None, help="oracle data files (default: the vendored ones)")
        if name == "read":
            p.add_argument("response", help="the text Perchance answered with")
    args = ap.parse_args(argv)
    if args.cmd == "make":
        print(make(args.batch, args.out, args.oracle))
        return 0
    res = read(args.batch, args.response, args.out, args.oracle)
    flagged = sum(v is not None for v in res["flags"].values())
    print(f"Flagged: {flagged}. Unflagged: {len(res['flags']) - flagged}. Audit: {len(res['audit'])}. "
          f"Stray: {len(res['stray'])}.")
    print(res["path"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
