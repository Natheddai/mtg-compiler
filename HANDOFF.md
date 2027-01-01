<!-- budget total=5000 preamble=300 -->
# MTG card compiler — State

Replaced each slice. Full text of each open item: `docs/archive/handoff-archive.md` (search its `O-n`).

## Version and head <!-- budget 500 -->
- Engine pin `0.3.94` (`capabilities-0.3.94.json`); DSL stamp `0.50`. Checker: `tools/engine-checkcard/` (0.3.94), pinned by `tests/test_engine_checkcard.py`.

## Now <!-- budget 900 -->
- `return-exile-clue` (ruling of 2027-01-01) is built. Corpus: all 6400/32502, precon 206/652, own 278/280. Decks: Dain 77/79, Frodo 76/76, Slow Samurai 73/73, Vrondiss 77/77.
- Next: the engine first (two or three effects in one ability, about 390 cards), then a re-pin.
- Clue and Food tokens carry their ability written out (`joined_parts.py`).
- One effect on a described permanent is judged by `oracle_described.py`; two effects stay refused.
- After a re-pin run every test file.
- The check of all cards runs 140 cards in one checker file; a failed one runs again alone (`corpus_line.check_all`).
- Cycling, prowess and exalted are written out (`written_out.py`); a card that asks about them is refused.
- Before a change: `tools/compare_cards.py --save FILE`; after it, compare. No file over 60 KB (`tests/test_code_map.py`); `pattern_table.py` is at 55 KB.

## Open items <!-- budget 2800 -->
- **O-1** Steel Wrecking Ball fails the checker (engine finding).
- **O-2** parked drafts D01a-D05 (C7). **O-4** `fetch_oracle.py` untested on Windows/macOS.
- **O-5** modal double-faced and other layouts refused by name.
- **O-18** unread: most modal spells, hybrid/Phyrexian costs, Kindred, Artifact Creature tokens, 205.1a "becomes a [type]".
- **O-19** `named` filters, shuffle `none`, more dies/leaves watchers. **O-20** some cost modifiers.
- **O-22** some computed amounts. **O-26** some dice wordings. **O-30** "target creature blocks it".
- **O-37** the checker has no target or event for 5 right cards (Betrayal, Fey Steed, Frostbite Pyromental, Hurly-Burly, Nahiri's Machinations).
- **O-39** 32 right cards stop at the checker: 12 Auras that return to hand or pump their host ("Sequence contains no elements"; names in the newest report), 13 because its board has nothing else to sacrifice, 3 Auras with an ability in the graveyard, 4 group bonuses; names in `reports/2027-01-01-be7b2ae.md`.
- **O-31** declared approximations: drop each when the manifest says so.
- **O-32**, **O-34**, **O-35** engine or checker asks, relayed through reports.
- **O-25**, **O-27**, **O-28**, **O-29**, **O-33**, **O-36**, **O-40**: closed or archived.
