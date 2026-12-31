<!-- budget total=5000 preamble=300 -->
# MTG card compiler — State

Replaced each slice. Full text of each open item: `docs/archive/handoff-archive.md` (search its `O-n`).

## Version and head <!-- budget 500 -->
- Engine pin `0.3.86` (`capabilities-0.3.86.json`); DSL stamp `0.49`. Checker: `tools/engine-checkcard/` (0.3.86), pinned by `tests/test_engine_checkcard.py`; no known engine disagreements.

## Now <!-- budget 900 -->
- Groundwork (ruling COMPILER-2026-12-31-groundwork) is built. Corpus: all 4528/32502, precon 175/652, own 278/280. Decks: Dain 77/79, Frodo 76/76, Slow Samurai 73/73, Vrondiss 77/77.
- Next: `combine-known-parts`, then `auras-cycling-groups` (rulings of 2026-12-31).
- Before a change: `tools/compare_cards.py --save FILE`; after it, compare. No file over 60 KB (`tests/test_code_map.py`); `pattern_table.py` is at 55 KB, so new rows need a second table soon.
- Tests reuse the checker's answer for identical card files (`tests/conftest.py`).
- CI limits: `corpus-line` 35 min, `test` 40 min; both grow each slice.
- `spells with a target per sentence` (Agony Warp) stay refused.

## Open items <!-- budget 2800 -->
- **O-1** Steel Wrecking Ball fails the checker (engine finding).
- **O-2** parked drafts D01a-D05 (C7). **O-4** `fetch_oracle.py` untested on Windows/macOS.
- **O-5** modal double-faced and other layouts refused by name.
- **O-18** unread: most modal spells, hybrid/Phyrexian costs, Kindred, Artifact Creature tokens, 205.1a "becomes a [type]".
- **O-19** `named` filters, shuffle `none`, more dies/leaves watchers. **O-20** some cost modifiers.
- **O-22** some computed amounts. **O-26** some dice wordings. **O-30** "target creature blocks it".
- **O-31** declared approximations: drop each when the manifest says so.
- **O-32**, **O-34**, **O-35** engine or checker asks, relayed through reports.
- **O-25**, **O-27**, **O-28**, **O-29**, **O-33**, **O-36**: closed or archived.
