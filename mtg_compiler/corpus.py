"""Corpus report: compile the committed deck corpus and summarise it.

Offline (C1). Reads data/oracle/corpus-oracle.json (built from the decks in
data/decks/) and writes a small, byte-stable summary. Per-card output is
written next to it but stays gitignored.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from .pipeline import deterministic_dump

CORPORA = {
    "own": {"decks": "data/decks", "oracle": "data/oracle/corpus-oracle.json"},
    "precon": {"decks": "data/decks-precon", "oracle": "data/oracle/precon-oracle.json"},
}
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


# ---------------------------------------------------------------------------
# Blocker templates: group every sentence the patterns did not cover.
# ---------------------------------------------------------------------------

CLASSES = ("parser", "schema", "engine", "?")
_REMINDER = re.compile(r"\([^)]*\)")
_BRACE = re.compile(r"\{[^}]*\}")
# Kept literal: {T}/{Q} (a tap cost is its own blocker) and {X} (variable_x).
_KEEP_SYMBOLS = {"{T}", "{Q}", "{X}"}


def self_names(name: str) -> list[str]:
    """Ways a card refers to itself: full name, a comma-short name, and "~"."""
    names = {nfc(name)}
    for face in nfc(name).split(" // "):
        names.add(face)
        if ", " in face:
            names.add(face.split(", ")[0])
    return sorted(names, key=lambda n: (-len(n), n))


def template_of(sentence: str, name: str) -> str:
    """Card name -> CARDNAME, digits -> N, mana/cost symbols -> {M}, lower-cased,
    reminder text dropped, whitespace collapsed."""
    t = _REMINDER.sub("", nfc(sentence))
    for n in self_names(name):
        t = t.replace(n, "\x00")
    t = t.replace("~", "\x00").lower().replace("\x00", "CARDNAME")
    t = _BRACE.sub(lambda m: m.group(0).upper() if m.group(0).upper() in _KEEP_SYMBOLS else "{M}", t)
    t = re.sub(r"\d+", "N", t)
    t = re.sub(r"\s+", " ", t).strip(" .")
    return t


def sentences_of(r: dict) -> list[str]:
    """The sentences that blocked an unparseable card. Residue entries can hold
    several lines (e.g. a keyword line glued to the next paragraph): split on
    newlines. Cards with no residue (layout reasons) fall back to the missing
    phrases, tagged so they are not mistaken for oracle sentences."""
    out = [ln.strip() for x in r.get("residue") or [] for ln in x.split("\n") if ln.strip()]
    if out:
        return out
    return [f"[{m.get('construct', 'unknown')}] {m.get('oraclePhrase', '')}"
            for m in r.get("missing", [])] or ["[no residue]"]


def load_classes(path) -> dict:
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _scan(run: dict, decks: list):
    """Per unparseable non-basic card: its set of sentence templates, plus the
    bookkeeping both the per-corpus and the combined ranking need."""
    by_name = {nfc(r["name"]): r for r in run["results"]}
    all_names = sorted({nfc(n) for d in decks for n in d.names if not is_basic(nfc(n))})
    deck_of: dict[str, set[str]] = defaultdict(set)
    for d in decks:
        for n in d.names:
            deck_of[nfc(n)].add(d.slug)
    example: dict[str, tuple[str, str]] = {}
    constructs: dict[str, Counter] = defaultdict(Counter)
    per_card: dict[str, set[str]] = {}
    for n in all_names:
        r = by_name[n]
        if r["status"] != "unparseable":
            continue
        ts = set()
        for sent in sentences_of(r):
            t = template_of(sent, n)
            ts.add(t)
            example.setdefault(t, (n, sent))
        per_card[n] = ts
        for t in ts:
            for m in r.get("missing", []):
                constructs[t][m.get("construct", "unknown")] += 1
    return per_card, deck_of, example, constructs


def build_templates(run: dict, decks: list, classes: dict | None = None) -> dict:
    classes = classes or {}
    per_card, deck_of, example, constructs = _scan(run, decks)
    cards_of: dict[str, set[str]] = defaultdict(set)
    for n, ts in per_card.items():
        for t in ts:
            cards_of[t].add(n)
    only = Counter(next(iter(ts)) for ts in per_card.values() if len(ts) == 1)
    rows = []
    for t, cs in cards_of.items():
        c = classes.get(t, {})
        rows.append({
            "template": t, "cards": len(cs), "onlyBlockerFor": only.get(t, 0),
            "decks": len({s for c_ in cs for s in deck_of[c_]}),
            "construct": min(constructs[t], key=lambda k: (-constructs[t][k], k), default="unmatched_text"),
            "class": c.get("class", "?"), "note": c.get("note", ""),
            "exampleCard": example[t][0], "exampleSentence": example[t][1],
        })
    rows.sort(key=lambda e: (-e["cards"], e["template"]))
    return {"unparseableCards": len(per_card), "distinctTemplates": len(rows), "rows": rows}


def build_combined_templates(parts: dict, classes: dict | None = None) -> dict:
    """parts: corpus name -> (run, decks). Columns are distinct cards per corpus;
    `total` counts a card once even if it is in several corpora."""
    classes = classes or {}
    cards_in: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    example: dict[str, tuple[str, str]] = {}
    constructs: dict[str, Counter] = defaultdict(Counter)
    all_cards: set[str] = set()
    for name, (run, decks) in parts.items():
        per_card, _, ex, cons = _scan(run, decks)
        all_cards |= set(per_card)
        for n, ts in per_card.items():
            for t in ts:
                cards_in[t][name].add(n)
        for t, e in ex.items():
            example.setdefault(t, e)
        for t, cnt in cons.items():
            constructs[t].update(cnt)
    names = list(parts)
    rows = []
    for t, by in cards_in.items():
        c = classes.get(t, {})
        rows.append({
            "template": t, **{n: len(by.get(n, ())) for n in names},
            "total": len(set().union(*by.values())),
            "construct": min(constructs[t], key=lambda k: (-constructs[t][k], k), default="unmatched_text"),
            "class": c.get("class", "?"), "note": c.get("note", ""),
            "exampleCard": example[t][0], "exampleSentence": example[t][1],
        })
    rows.sort(key=lambda e: (-e["total"], e["template"]))
    return {"corpora": names, "distinctCards": len(all_cards), "distinctTemplates": len(rows), "rows": rows}


def render_combined_md(t: dict, top: int = 40) -> str:
    def cell(x: str, n: int = 90) -> str:
        x = x.replace("|", "\\|").replace("\n", " ")
        return x if len(x) <= n else x[: n - 1] + "…"
    cols = t["corpora"]
    L = ["# Combined blocker templates", "",
         f"{t['distinctCards']} distinct unparseable cards across {', '.join(cols)}; "
         f"{t['distinctTemplates']} distinct templates; top {top} by `total`. Columns are distinct cards; "
         "a card in two corpora counts once in `total`. Template normalisation and classes as in "
         "`output/corpus/<name>/templates.md`; `?` = not classified (no guessed classes).", "",
         "| # | template | " + " | ".join(cols) + " | total | construct | class | example |",
         "|---|---|" + "---|" * len(cols) + "---|---|---|---|"]
    for i, e in enumerate(t["rows"][:top], 1):
        L.append(f"| {i} | `{cell(e['template'])}` | " + " | ".join(str(e[c]) for c in cols) +
                 f" | {e['total']} | {e['construct']} | {e['class']} | {e['exampleCard']}: {cell(e['exampleSentence'], 60)} |")
    L.append("")
    return "\n".join(L)


def write_combined_templates(t: dict, out_dir) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "templates-combined.md").write_text(render_combined_md(t), encoding="utf-8")


def render_templates_md(t: dict, top: int = 40) -> str:
    def cell(x: str, n: int = 110) -> str:
        x = x.replace("|", "\\|").replace("\n", " ")
        return x if len(x) <= n else x[: n - 1] + "…"
    L = ["# Corpus blocker templates", "",
         f"{t['unparseableCards']} unparseable cards, {t['distinctTemplates']} distinct sentence templates; "
         f"top {top} by distinct cards. A card counts once per template. "
         "`only` = cards for which this is the only remaining template (a lower bound on "
         "what fixing it unlocks; a card may also hit an engine or validation check afterwards).", "",
         "Template: card name -> CARDNAME, digits -> N, mana symbols -> {M} ({T}, {Q}, {X} kept), "
         "lower-cased, reminder text dropped. Class: parser = schema has the node, only a pattern "
         "is missing; schema = no DSL node (C2); engine = node exists, engine rejects; ? = not verified.", "",
         "| # | template | cards | only | decks | construct | class | example |",
         "|---|---|---|---|---|---|---|---|"]
    for i, e in enumerate(t["rows"][:top], 1):
        L.append(f"| {i} | `{cell(e['template'])}` | {e['cards']} | {e['onlyBlockerFor']} | {e['decks']} | "
                 f"{e['construct']} | {e['class']} | {e['exampleCard']}: {cell(e['exampleSentence'], 80)} |")
    notes = [(i, e) for i, e in enumerate(t["rows"][:top], 1) if e["note"]]
    if notes:
        L += ["", "## Classification notes", ""]
        L += [f"- {i}. **{e['class']}**: {e['note']}" for i, e in notes]
    L.append("")
    return "\n".join(L)


def write_templates(t: dict, out_dir) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "templates.md").write_text(render_templates_md(t), encoding="utf-8")
