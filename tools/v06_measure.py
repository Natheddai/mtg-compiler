"""Greedy v0.6 unlock simulation over data/v06_families.json (offline, measurement only).

"Assume family N parses" = every sentence whose template is listed in that family counts as
covered. Nothing else changes: other sentences stay uncovered, status checks (validation,
engine) are not run. A card is "fully parseable" when it is unparseable today and every one of
its sentence templates is covered by families 1..N. Cards with any sentence outside all
families (including class `?`) never become parseable.

Usage: python tools/v06_measure.py [--corpus own|precon] [--write missing-nodes.md]
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mtg_compiler.corpus import CORPORA, is_basic, nfc, sentences_of, template_of  # noqa: E402
from mtg_compiler.decks import load_decks  # noqa: E402
from mtg_compiler.engine_check import load_capabilities  # noqa: E402
from mtg_compiler.pipeline import load_overrides, run_compiler  # noqa: E402
from mtg_compiler.validate import load_schema  # noqa: E402




def _table(per, fams, decks, deck_of, wide: bool) -> list[str]:
    covered: set[str] = set()
    pats = []
    L = ["| + family | cumulative cards | " + " | ".join(d.slug for d in decks) + " | new |",
         "|---|---|" + "---|" * len(decks) + "---|"]
    prev = 0
    for i, f in enumerate(fams, 1):
        covered |= set(f["templates"])
        if wide and f.get("wide"):
            pats.append(re.compile(f["wide"]))
        def cov(t):
            return t in covered or any(p.search(t) for p in pats)
        ok = [n for n, ts in per.items() if all(cov(t) for t in ts)]
        row = [sum(1 for n in ok if d.slug in deck_of[n]) for d in decks]
        L.append(f"| {i}. {f['family']} | {len(ok)} | " + " | ".join(map(str, row)) + f" | +{len(ok) - prev} |")
        prev = len(ok)
    return L


def markers(name: str) -> tuple[str, str]:
    return f"<!-- v06-measure:{name}:begin -->", f"<!-- v06-measure:{name}:end -->"


def measure(name: str = "own") -> str:
    BEGIN, END = markers(name)
    o = json.loads((ROOT / CORPORA[name]["oracle"]).read_text(encoding="utf-8"))
    run = run_compiler(o["data"], load_schema(ROOT / "schema/card-dsl.v0.5.json"),
                       load_capabilities(ROOT / "capabilities-0.2.18.json"),
                       load_overrides(ROOT / "overrides"), oracle_version=o["fetchedAt"])
    decks = sorted(load_decks(ROOT / CORPORA[name]["decks"]), key=lambda d: d.slug)
    by = {nfc(r["name"]): r for r in run["results"]}
    deck_of = defaultdict(set)
    for d in decks:
        for n in d.names:
            deck_of[nfc(n)].add(d.slug)
    per = {}
    for n in sorted(deck_of):
        if not is_basic(n) and by[n]["status"] == "unparseable":
            per[n] = {template_of(s, n) for s in sentences_of(by[n])}
    fams = json.loads((ROOT / "data/v06_families.json").read_text(encoding="utf-8"))
    L = [BEGIN, "",
         f"Corpus `{name}`: {len(per)} cards are unparseable today. Greedy order = family numbers above. "
         "Cumulative = cards whose every sentence template is covered by families 1..N. "
         "Per-deck columns can sum to more than the total (a card can be in several decks).", "",
         "**Strict**: only the templates listed in `data/v06_families.json` count as covered (a floor).", ""]
    L += _table(per, fams, decks, deck_of, False)
    L += ["", "**Wide**: families 1-3 also cover same-shape long-tail sentences by regex "
          "(`wide` field in the same file: other equip/equipped-creature lines without quoted "
          "abilities, other enters-tapped-unless lines, other `{T}: add` lines); the rest stay strict.", ""]
    L += _table(per, fams, decks, deck_of, True)
    allf = set().union(*[set(f["templates"]) for f in fams])
    blocked = [n for n, ts in per.items() if ts & {t for t in ts if t not in allf}]
    L += ["", f"Strict: {len(blocked)} of {len(per)} cards keep at least one sentence outside every listed "
          "template (long tail, `?` rows, layouts) and cannot become parseable from this list.", "", END]
    return "\n".join(L)


if __name__ == "__main__":
    name = sys.argv[sys.argv.index("--corpus") + 1] if "--corpus" in sys.argv else "own"
    out = measure(name)
    if "--write" in sys.argv:
        BEGIN, END = markers(name)
        p = Path(sys.argv[sys.argv.index("--write") + 1])
        s = p.read_text(encoding="utf-8")
        a, b = s.index(BEGIN), s.index(END) + len(END)
        p.write_text(s[:a] + out + s[b:], encoding="utf-8")
    else:
        print(out)
