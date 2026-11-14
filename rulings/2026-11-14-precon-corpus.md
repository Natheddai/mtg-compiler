# Reviewer ruling — compiler: add 11 precons as a breadth corpus

Base SHA: your head after the P026 commit (state it). First: commit this file verbatim as `rulings/2026-11-14-precon-corpus.md`; report starts with `git log -3 --oneline` + `git status --short`. **This replaces the "pause" in `COMPILER-ruling-c74b54b.md` for this one slice only.**

## 1. Why
Your v0.6 measurement is over 3 decks, two of them equipment decks. Ranking DSL v0.6 features on that alone would design v0.6 for Frodo. 11 more decks make the ranking say what matters across Commander, not just what matters in one deck.

## 2. Data (attached: `COMPILER-precon-data.zip`)
Built by the reviewer, offline, from the user's Scryfall `oracle_cards` bulk file (20261113220158), with your own `load_decks`, `fetch_oracle.py` matching, `trim_card` and writer. Verify every file against the zip's `SHA256SUMS` before committing.
| File | Content |
|---|---|
| `data/decks-precon/*.txt` (11) | animated-army, built-from-scratch, chishiro, draconic-rage, elven-council, forged-in-stone, mirror-mastery, peer-through-time, planar-portal, reap-the-tides, sworn-to-darkness; 100 cards each; all parse with your parser |
| `data/oracle/precon-oracle.json` | 652 distinct names, **0 misses**; sha256 `80e0a73b7318c6e91b3c3818e71f2b17e4fc899008688cca1c782fc7c072c518` |

Source: the user's older JS project's deck files. **Changes the reviewer made (state these in the report):**
- Repeated basic-land lines (same name, different printing) were merged by summing counts; the first line's set/number/tags were kept. Your parser rejects duplicates by design; no non-basic was duplicated.
- Excluded: `deck-dwarves` and `deck-vrondiss` (byte-identical to `dain.txt` / `vrondiss.txt`); `deck-atarka` (no set codes: a guess would be needed, C4).
- Overlap with your 3 decks: 70 cards; 582 new.

## 3. Slice — `compiler: precon breadth corpus` (then stop and idle)
1. Commit the data verbatim (+ a test that the oracle names equal the decks' names, as for `corpus-oracle.json`).
2. `corpus` gets a corpus name: `own` (data/decks + corpus-oracle) and `precon` (data/decks-precon + precon-oracle). Separate outputs under `output/corpus/<name>/`. **Don't merge them**: the user's deck numbers must stay comparable to earlier reports. Per-card output stays gitignored.
3. `templates.md` and `v06_measure` run per corpus, plus one combined template ranking with columns `own` / `precon` / `total` (distinct cards). Unknown templates in the precons print `?` (no guessed classes).
4. Report: per-precon playable counts; the combined top 15 templates; the v0.6 strict/wide cumulative table for `precon`; and **any family that ranks in the precon top 10 but isn't on the wish list**. That's the main output.
No patterns, no wish-list edits beyond adding rows the measurement proves (mark them `?` if unclassified).
