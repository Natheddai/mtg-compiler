"""Corpus report: compile the committed deck corpus and summarise it.

Offline (C1). Reads data/oracle/corpus-oracle.json (built from the decks in
data/decks/) and writes a small, byte-stable summary. Per-card output is
written next to it but stays gitignored.
"""

from __future__ import annotations

import unicodedata
from collections import defaultdict

from .pipeline import deterministic_dump

BASIC_NAMES = {"Plains", "Island", "Swamp", "Mountain", "Forest", "Wastes"}
SUPERTYPES = {"Legendary", "Basic", "Snow", "World", "Ongoing", "Elite", "Host"}
ENGINE_TYPE_SETS = ({"Creature"}, {"Land"}, {"Instant"}, {"Sorcery"})
STATUSES = ("compiled", "compiled-but-engine-unsupported", "failed-validation",
            "unparseable", "excluded", "compiler-error")

CAVEAT = (
    "UPPER BOUND: until the engine publishes its real acceptance rules, `compiled` counts "
    "overstate what can be played. The engine rejects every card whose type set is not "
    "exactly Creature, Land, Instant or Sorcery, and the compiler does not check that. "
    "`typeLineCheck` below counts from `type_line` (front face) to show the size of the "
    "overcount; it does not change any status."
)


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def is_basic(name: str) -> bool:
    return name in BASIC_NAMES or name.startswith("Snow-Covered ")


def type_set(type_line: str) -> frozenset[str]:
    """Card types of the front face (supertypes dropped, subtypes after the dash dropped)."""
    front = type_line.split(" // ")[0].split("—")[0]
    return frozenset(w for w in front.split() if w not in SUPERTYPES)


def _bucket(types: frozenset[str]) -> str:
    if any(types == s for s in ENGINE_TYPE_SETS):
        return "accepted-set"
    for t in ("Artifact", "Enchantment", "Planeswalker"):
        if t in types:
            return t
    return "other"


def blockers_of(r: dict) -> list[str]:
    st = r["status"]
    if st == "unparseable":
        keys = {m.get("construct", "unknown") for m in r.get("missing", [])}
        return sorted(f"missing: {k}" for k in keys) or ["missing: unknown"]
    if st == "compiled-but-engine-unsupported":
        return sorted({f"engine: {x}" for x in r.get("reasons", [])})
    if st == "failed-validation":
        return sorted({f"validation: {x[:100]}" for x in r.get("reasons", [])})
    return []


def build_summary(run: dict, decks: list, oracle: dict, oracle_sha: str,
                  oracle_file: str) -> dict:
    by_name = {nfc(r["name"]): r for r in run["results"]}
    types = {nfc(c["name"]): type_set(c.get("type_line", "")) for c in oracle["data"]}

    deck_rows = []
    for d in sorted(decks, key=lambda d: d.slug):
        distinct = sorted({nfc(n) for n in d.names})
        nonbasic = [n for n in distinct if not is_basic(n)]
        basics = [n for n in distinct if is_basic(n)]
        counts = {s: 0 for s in STATUSES}
        for n in nonbasic:
            counts[by_name[n]["status"]] += 1
        deck_rows.append({
            "deck": d.slug, "commander": nfc(d.commander.name), "copies": d.total,
            "nonBasicDistinct": len(nonbasic), "playable": counts["compiled"],
            "byStatus": counts,
            "basics": {"distinct": len(basics),
                       "copies": sum(l.qty for l in d.lines if is_basic(nfc(l.name)))},
        })

    # Blockers across all decks, by distinct cards (basics excluded, like per-deck).
    all_names = sorted({nfc(n) for d in decks for n in d.names if not is_basic(nfc(n))})
    per_blocker: dict[str, set[str]] = defaultdict(set)
    only: dict[str, int] = defaultdict(int)
    deck_of: dict[str, set[str]] = defaultdict(set)
    for d in decks:
        for n in d.names:
            deck_of[nfc(n)].add(d.slug)
    for n in all_names:
        bs = blockers_of(by_name[n])
        for b in bs:
            per_blocker[b].add(n)
        if len(bs) == 1:
            only[bs[0]] += 1
    ranking = [{
        "blocker": b, "cardsAffected": len(cs), "onlyBlockerFor": only.get(b, 0),
        "decks": len({s for c in cs for s in deck_of[c]}), "examples": sorted(cs)[:8],
    } for b, cs in per_blocker.items()]
    ranking.sort(key=lambda e: (-e["cardsAffected"], e["blocker"]))

    overall = {s: 0 for s in STATUSES}
    for n in all_names:
        overall[by_name[n]["status"]] += 1
    buckets = {k: 0 for k in ("accepted-set", "Artifact", "Enchantment", "Planeswalker", "other")}
    compiled_buckets = dict(buckets)
    for n in all_names:
        b = _bucket(types[n])
        buckets[b] += 1
        if by_name[n]["status"] == "compiled":
            compiled_buckets[b] += 1

    cov = run["coverage"]
    return {
        "caveat": CAVEAT,
        "oracle": {"file": oracle_file, "sha256": oracle_sha, "source": oracle["source"],
                   "fetchedAt": oracle["fetchedAt"]},
        "schemaVersion": cov["schemaVersion"], "engineVersion": cov["engineVersion"],
        "distinctNonBasicCards": len(all_names), "overall": overall,
        "typeLineCheck": {"label": "counted from type_line (front face), not engine-verified",
                          "allCards": buckets, "compiledCards": compiled_buckets},
        "decks": deck_rows, "blockers": ranking,
    }


def render_summary_md(s: dict, top: int = 25) -> str:
    L = ["# Corpus summary", "", f"> {s['caveat']}", "",
         f"Oracle: `{s['oracle']['file']}` sha256 `{s['oracle']['sha256']}`  ",
         f"Fetched: {s['oracle']['fetchedAt']}  Schema: {s['schemaVersion']}  "
         f"Engine: {s['engineVersion']}", "",
         f"## Overall ({s['distinctNonBasicCards']} distinct non-basic cards)", ""]
    L += [f"- {k}: {v}" for k, v in s["overall"].items()]
    tl = s["typeLineCheck"]
    L += ["", f"## Type-line check ({tl['label']})", "",
          "| type set | all cards | of which compiled |", "|---|---|---|"]
    L += [f"| {k} | {v} | {tl['compiledCards'][k]} |" for k, v in tl["allCards"].items()]
    L += ["", "## Decks", "",
          "| deck | commander | non-basic | playable | unsupported | invalid | unparseable | excluded | basics (copies) |",
          "|---|---|---|---|---|---|---|---|---|"]
    for d in s["decks"]:
        b = d["byStatus"]
        L.append(f"| {d['deck']} | {d['commander']} | {d['nonBasicDistinct']} | {d['playable']} | "
                 f"{b['compiled-but-engine-unsupported']} | {b['failed-validation']} | "
                 f"{b['unparseable']} | {b['excluded']} | {d['basics']['copies']} |")
    L += ["", f"## Top blockers (by distinct cards affected; top {top})", "",
          "| blocker | cards | only blocker for | decks |", "|---|---|---|---|"]
    L += [f"| {e['blocker']} | {e['cardsAffected']} | {e['onlyBlockerFor']} | {e['decks']} |"
          for e in s["blockers"][:top]]
    L.append("")
    return "\n".join(L)


def write_summary(s: dict, out_dir) -> None:
    from pathlib import Path
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(deterministic_dump(s), encoding="utf-8")
    (out / "summary.md").write_text(render_summary_md(s), encoding="utf-8")
