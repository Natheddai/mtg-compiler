"""The all-cards progress line: every Commander-legal card through the v0.6 path (ruling
2026-11-27-4537aa8, item 1; universe corrected by ruling COMPILER-2026-11-27-b0e43da item 3a).

Universe: entries of the vendored Scryfall "Oracle Cards" file (``data/oracle/``, the user's own fetch,
C1) with ``legalities.commander == "legal"``, minus the Un-set ban (``mtg_compiler.card_pool``, ruling
COMPILER-2026-12-10-unset-ban: every ``set_type == "funny"`` card except 33 named ones). There is no ``games`` filter: ``games`` describes the one
printing Scryfall chose for the entry, so a paper card whose chosen printing is digital-only (Plateau,
Sylvan Tutor) would be dropped. Every card is judged by
``deck_report.judge_card``: compiled, judged by ``ManifestOracle`` and, only when the compiler calls it
supported, run through the vendored engine checker (``check_all``: many cards per file, and a card that fails
there once more alone). A card is fully supported only when the checker passes it.

The two deck numbers are over the distinct cards of ``data/decks-precon`` and ``data/decks`` (basics
included), judged from the same file. A deck card is looked up in the whole file, so a deck card the
universe does not hold is still judged.

    python tools/corpus_line.py      # -> output/v06/corpus-line.md + .json

The summary is byte-stable and committed. Per-card records go to ``output/v06/corpus-cards.jsonl``
(gitignored). Needs the .NET runtime: without it the tool fails and writes nothing (C4).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import multiprocessing
import os
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from blocker_triage import blockers, normalize_phrase  # noqa: E402
from deck_report import ORACLE_STAMP, check_cards, compile_card, judge_card  # noqa: E402
from mtg_compiler.card_pool import in_card_pool  # noqa: E402
from mtg_compiler.corpus import nfc, template_of  # noqa: E402
from mtg_compiler.decks import load_decks  # noqa: E402
from mtg_compiler.engine_checkcard import EXIT_PASS, checker_available  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402

ORACLE_FILE = ROOT / "data" / "oracle" / "oracle-cards-20261127.jsonl.gz"
DECK_DIRS = {"precon": ROOT / "data" / "decks-precon", "own": ROOT / "data" / "decks"}
STATUSES = ("residue", "compiler-unsupported", "checker-unsupported", "checker-fail", "fully-supported")
TOP_RESIDUE = 25
STATUS_COLUMNS = ("name", "status", "pass", "blockers", "reason", "decks")
OWN_DECKS = ("dain", "frodo", "slow_samurai", "vrondiss")   # the user's four decks, by file slug


def read_oracle(path: Path) -> list[dict]:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def universe_of(entries: list[dict]) -> list[dict]:
    """Commander-legal and in the card pool (Un-set ban, ruling COMPILER-2026-12-10-unset-ban)."""
    return [c for c in entries if c.get("legalities", {}).get("commander") == "legal" and in_card_pool(c)]


def deck_names(decks_dir: Path) -> list[str]:
    return sorted({nfc(n) for d in load_decks(decks_dir) for n in d.names})


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def input_record(oracle_file: Path) -> dict:
    """What the summary was built from; a test fails when the committed summary names anything else."""
    paths = {"oracle": oracle_file, "manifest": ROOT / f"capabilities-{ENGINE_VERSION}.json",
             "schema": ROOT / "schema" / f"card-dsl.v{ORACLE_STAMP}.json",
             "checker": ROOT / "tools" / "engine-checkcard" / "MtgEngine.dll"}
    return {"engineVersion": ENGINE_VERSION, "dsl": ORACLE_STAMP,
            **{k: {"file": p.relative_to(ROOT).as_posix(), "sha256": _sha(p)} for k, p in paths.items()}}


def load_context() -> dict:
    manifest = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
    schema = json.loads((ROOT / "schema" / f"card-dsl.v{ORACLE_STAMP}.json").read_text(encoding="utf-8"))
    return {"manifest": manifest, "schema": schema, "oracle": ManifestOracle(manifest)}


# Cards in one checker file. A run of the checker costs most of a second to start and little per card.
BATCH = 140
_worker: dict = {}


def _start_worker(manifest: dict, schema: dict) -> None:
    """`ManifestOracle.check` keeps its findings on the instance, so every process has its own (C5)."""
    _worker.update(manifest=manifest, schema=schema, oracle=ManifestOracle(manifest))


def _compile_one(c: dict) -> dict:
    return judge_card(c["name"], c, _worker["oracle"], _worker["schema"], ORACLE_STAMP, False, _worker["manifest"])


def _passed_together(cards: list[dict]) -> list[dict | None]:
    """The report of each card that passes in one checker run of them all, None for every other card. A card passes when
    its own row and the row of every token it makes ("<id>::token::0") pass."""
    result = check_cards(cards, ORACLE_STAMP, timeout=600.0)
    rows = result.report.get("results", []) if isinstance(result.report, dict) else []
    by_id: dict[str, list[dict]] = {}
    for r in rows:
        by_id.setdefault(r["card"].split("::")[0], []).append(r)
    if [r["card"] for r in rows if "::" not in r["card"]] != [c["id"] for c in cards] or len(by_id) != len(cards):
        return [None] * len(cards)
    return [{**result.report, "results": own} if all(r["outcome"] == "pass" for r in own) else None
            for own in (by_id[c["id"]] for c in cards)]


def check_all(records: dict[str, dict], jobs: int) -> None:
    """The engine checker's verdict on every record the compiler calls supported, set in place. Many cards share a run;
    one that doesn't pass there is run again alone, and that verdict and reason count: the checker takes its helper cards
    from the file, so a neighbour can spoil a card's turn (ruling COMPILER-2027-01-01-costs-and-triggers)."""
    asked = [n for n in records if records[n]["compilerVerdict"] == "supported"]
    batches = [asked[i:i + BATCH] for i in range(0, len(asked), BATCH)]
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        together = pool.map(lambda names: _passed_together([records[n]["card"] for n in names]), batches)
        reports = {n: r for names, rows in zip(batches, together) for n, r in zip(names, rows)}
        alone = [n for n in asked if reports[n] is None]
        for n, result in zip(alone, pool.map(lambda n: check_cards([records[n]["card"]], ORACLE_STAMP), alone)):
            records[n].update(checkerVerdict=result.status, fullySupported=result.exit_code == EXIT_PASS,
                              checkerReport=result.stdout.strip() if result.report is None else result.report)
    for n, report in reports.items():
        if report is not None:
            records[n].update(checkerVerdict="pass", fullySupported=True, checkerReport=report)


def judge_all(cards: list[dict], ctx: dict, jobs: int) -> dict[str, dict]:
    """name -> deck_report record. Any exception ends the run: a compiler crash is never a count (C4)."""
    names = [nfc(c["name"]) for c in cards]
    if len(set(names)) != len(names):
        raise ValueError("two cards share a name: records would overwrite each other")
    method = "fork" if "fork" in multiprocessing.get_all_start_methods() else "spawn"
    with multiprocessing.get_context(method).Pool(jobs, _start_worker, (ctx["manifest"], ctx["schema"])) as pool:
        records = dict(zip(names, pool.map(_compile_one, cards, chunksize=50)))
    check_all(records, jobs)
    return records


def duplicate_ids(ids_by_name: dict[str, str]) -> dict[str, list[str]]:
    """id -> the card names that compile to it, for every id two or more cards share (ruling b0e43da 3c).
    The engine keys a card by `id`; two supported cards with one id would load as one."""
    by_id: dict[str, list[str]] = {}
    for name, cid in sorted(ids_by_name.items()):
        by_id.setdefault(cid, []).append(name)
    return {cid: names for cid, names in by_id.items() if len(names) > 1}


def supported_ids(cards: dict[str, dict], records: dict[str, dict], ctx: dict) -> dict[str, str]:
    """name -> compiled `id` for every card the compiler calls supported (the checker may still reject it:
    a collision matters for any card the engine could be asked to load)."""
    return {n: compile_card(cards[n], ORACLE_STAMP, ctx["manifest"])[0]["id"]
            for n in sorted(cards) if records[n]["compilerVerdict"] == "supported"}


def status_of(name: str, rec: dict) -> str:
    if rec["fullySupported"]:
        return "fully-supported"
    if rec["compilerVerdict"] is None:
        return "residue"
    if rec["compilerVerdict"] == "unsupported":
        return "compiler-unsupported"
    # A verdict needs the checker's own per-card report; a crash or a usage error has none.
    if rec["checkerVerdict"] in ("fail", "unsupported") and isinstance(rec.get("checkerReport"), dict):
        return f"checker-{rec['checkerVerdict']}"
    raise RuntimeError(f"{name}: no checker verdict ({rec['checkerVerdict']}): {rec.get('checkerReport')!r}")


def _rejection_reason(rec: dict) -> str:
    """The checker's reason with the card-specific parts generalised, so like failures group."""
    reason = rec["checkerReport"]["results"][0]["reason"]
    if "Insufficient mana to pay" in reason:
        return "Cast mana failed: the smoke scenario's mana pool cannot pay the cost"
    if "Unknown mana symbol" in reason:
        return "load: unknown mana symbol (hybrid or Phyrexian)"
    return reason


def summarise(records: dict[str, dict], universe: list[str], decks: dict[str, list[str]]) -> dict:
    statuses = {n: status_of(n, records[n]) for n in universe}
    residue: Counter = Counter()
    rejections: Counter = Counter()
    for n in universe:
        lines = {ln.strip() for x in records[n]["residue"] for ln in x.split("\n") if ln.strip()}
        residue.update({t for t in (template_of(ln, n) for ln in lines) if t})
        if statuses[n].startswith("checker-"):
            rejections[_rejection_reason(records[n])] += 1
    counts = Counter(statuses.values())

    def ranked(c: Counter) -> list[tuple[str, int]]:
        return sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))

    line = {"all": [counts["fully-supported"], len(universe)]}
    for key, names in decks.items():
        line[key] = [sum(records[n]["fullySupported"] for n in names), len(names)]
    return {
        "line": line,
        "byStatus": {s: counts[s] for s in STATUSES},
        "checkerRejections": [{"reason": r, "cards": c} for r, c in ranked(rejections)],
        "topResidue": [{"phrase": p, "cards": c} for p, c in ranked(residue)[:TOP_RESIDUE]],
    }


def _cell(text: str) -> str:
    """One TSV cell: tabs and line breaks collapse to a space, so a row never splits."""
    return " ".join(text.split())


def deck_membership(decks_dir: Path, slugs: tuple[str, ...] = OWN_DECKS) -> dict[str, list[str]]:
    """card name (NFC) -> the slugs of the decks in `slugs` that list it, in the order of `slugs`."""
    by_slug = {d.slug: {nfc(n) for n in d.names} for d in load_decks(decks_dir)}
    missing = [s for s in slugs if s not in by_slug]
    if missing:
        raise ValueError(f"deck files not found: {', '.join(missing)}")
    out: dict[str, list[str]] = {}
    for slug in slugs:
        for n in by_slug[slug]:
            out.setdefault(n, []).append(slug)
    return out


def status_rows(records: dict[str, dict], universe: list[str], membership: dict[str, list[str]]) -> list[dict]:
    """One row per card of `universe` plus any deck card outside it, sorted by name in byte order (ruling C6).

    Verdicts come from `status_of`, the one function that also feeds the corpus line, so the two cannot
    disagree. `blockers` is `blocker_triage.blockers` in `normalize_phrase` wording (the triage's own),
    de-duplicated and sorted; a `;` inside a phrase becomes `,` so the join stays unambiguous."""
    names = sorted(set(universe) | set(membership), key=lambda n: n.encode("utf-8"))
    rows = []
    for n in names:
        rec = records[n]
        status = status_of(n, rec)
        passing = status == "fully-supported"
        phrases = [] if passing else sorted({_cell(normalize_phrase(p)).replace(";", ",") for p in blockers(rec)})
        reason = ""
        if status.startswith("checker-"):
            reason = _cell(rec["checkerReport"]["results"][0]["reason"])
        rows.append({"name": n, "status": status, "pass": "1" if passing else "0",
                     "blockers": ";".join(phrases), "reason": reason, "decks": ",".join(membership.get(n, []))})
    return rows


def render_tsv(rows: list[dict]) -> str:
    lines = ["\t".join(STATUS_COLUMNS)]
    lines += ["\t".join(_cell(r[c]) for c in STATUS_COLUMNS) for r in rows]
    return "\n".join(lines) + "\n"


def render_status_header(summary: dict, rows: list[dict]) -> str:
    i = summary["inputs"]
    counts = Counter(r["status"] for r in rows)
    out = ["# card-status.tsv", "",
           "Generated by `tools/corpus_line.py` from the same verdicts as the corpus line; do not edit.", "",
           f"Engine pin {i['engineVersion']}, DSL stamp {i['dsl']}, {len(rows)} rows, one per Commander-legal card in the pool (sorted by name, byte order).", ""]
    out += [f"- {s}: {counts[s]}" for s in sorted(STATUSES)]
    out += ["", "Columns (tab-separated, UTF-8, LF, header row):",
            "- `name`: the card's Oracle name (NFC).",
            "- `status`: one of the five names above; the same as the corpus line's.",
            "- `pass`: `1` only for `fully-supported`, else `0`.",
            "- `blockers`: every blocker phrase of a card that does not pass, in the blocker triage's wording, sorted, `;`-joined.",
            "- `reason`: the engine checker's one-line message for `checker-fail` and `checker-unsupported`, else empty.",
            "- `decks`: which of dain, frodo, slow_samurai, vrondiss list the card, `,`-joined, else empty."]
    return "\n".join(out) + "\n"


def line_text(line: dict) -> str:
    a, p, o = (f"{x}/{y}" for x, y in (line["all"], line["precon"], line["own"]))
    return ("Corpus (distinct cards fully supported, compiler + engine checker): "
            f"all Commander-legal {a}, precon {p}, own {o}")


def render_md(s: dict) -> str:
    i = s["inputs"]
    out = ["# Corpus line", "",
           "Generated by `tools/corpus_line.py`; do not edit.", "",
           f"**{line_text(s['line'])}**", "",
           f"Oracle `{i['oracle']['file']}` sha256 `{i['oracle']['sha256']}`; engine {i['engineVersion']}, "
           f"dsl {i['dsl']}.", "",
           "## All Commander-legal cards by status", "", "| status | cards |", "|---|---:|"]
    out += [f"| {k} | {v} |" for k, v in s["byStatus"].items()]
    out += ["", "## Compiler says supported, engine checker rejects", "", "| reason | cards |", "|---|---:|"]
    out += [f"| {r['reason']} | {r['cards']} |" for r in s["checkerRejections"]]
    out += ["", f"## Top {TOP_RESIDUE} residue phrases", "",
            "Distinct cards per sentence template (card name -> CARDNAME, digits -> N, mana -> {M}).", "",
            "| # | phrase | cards |", "|---:|---|---:|"]
    out += [f"| {n} | `{r['phrase'].replace('|', chr(92) + '|')}` | {r['cards']} |"
            for n, r in enumerate(s["topResidue"], 1)]
    return "\n".join(out) + "\n"


def build(jobs: int) -> tuple[dict, dict[str, dict], list[str]]:
    if not checker_available():
        raise SystemExit("corpus_line: engine checker unavailable (needs the .NET 10 runtime)")
    entries = read_oracle(ORACLE_FILE)
    universe = universe_of(entries)
    decks = {k: deck_names(d) for k, d in DECK_DIRS.items()}
    by_name = {nfc(c["name"]): c for c in universe}
    wanted = {n for names in decks.values() for n in names} - set(by_name)
    for c in entries:
        if nfc(c["name"]) in wanted and c.get("legalities", {}).get("commander") == "legal":
            by_name[nfc(c["name"])] = c
    missing = sorted(wanted - set(by_name))
    if missing:
        raise SystemExit(f"corpus_line: deck cards not in the oracle file: {', '.join(missing)}")
    ctx = load_context()
    records = judge_all(list(by_name.values()), ctx, jobs)
    clashes = duplicate_ids(supported_ids(by_name, records, ctx))
    if clashes:
        raise SystemExit("corpus_line: supported cards share an id: "
                         + "; ".join(f"{cid}: {', '.join(names)}" for cid, names in sorted(clashes.items())))
    summary = summarise(records, [nfc(c["name"]) for c in universe], decks)
    return {"inputs": input_record(ORACLE_FILE), **summary}, records, [nfc(c["name"]) for c in universe]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", default=str(ROOT / "output" / "v06" / "corpus-line.md"))
    p.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    args = p.parse_args(argv)
    summary, records, universe = build(args.jobs)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_md(summary), encoding="utf-8")
    out.with_suffix(".json").write_text(
        json.dumps(summary, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    rows = status_rows(records, universe, deck_membership(DECK_DIRS["own"]))
    (out.parent / "card-status.tsv").write_bytes(render_tsv(rows).encode("utf-8"))
    (out.parent / "card-status.header.md").write_text(render_status_header(summary, rows), encoding="utf-8")
    with (out.parent / "corpus-cards.jsonl").open("w", encoding="utf-8") as f:
        for n in sorted(records):
            f.write(json.dumps(records[n], sort_keys=True, ensure_ascii=False) + "\n")
    print(line_text(summary["line"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
