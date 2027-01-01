<!-- budget total=5000 preamble=300 -->
# MTG card compiler — State

Replaced each slice. Full text of each open item: `docs/archive/handoff-archive.md` (search its `O-n`).

## Version and head <!-- budget 500 -->
- Engine pin `0.3.91` (`capabilities-0.3.91.json`); DSL stamp `0.50`. Checker: `tools/engine-checkcard/` (0.3.91), pinned by `tests/test_engine_checkcard.py`.

## Now <!-- budget 900 -->
- `engine-0.3.91` (ruling of 2027-01-01) is built. Corpus: all 6211/32502, precon 203/652, own 278/280. Decks: Dain 77/79, Frodo 76/76, Slow Samurai 73/73, Vrondiss 77/77.
- Next: a re-pin to 0.3.92 when its contract and checker are in `relay/` (Infernal Scarring comes back, O-40).
- One effect on a described permanent is judged by `oracle_described.py`; in a list of two effects it stays refused.
- Review repair: three old-pin tests. After a re-pin run every test file once.
- The check of all cards runs 140 cards in one checker file; one that fails there runs again alone (`corpus_line.check_all`).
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
- **O-39** 20 right cards stop at the checker: 13 because its board has nothing else to sacrifice, 3 Auras with an ability in the graveyard, 4 group bonuses; names in `reports/2027-01-01-be7b2ae.md`.
- **O-40** Infernal Scarring is refused by name (`finished_card.granted_farewell`): the engine misses a given "when this creature dies" when its bearer leaves alone (to 0.3.91). Delete the refusal when the pin has the repair.
- **O-31** declared approximations: drop each when the manifest says so.
- **O-32**, **O-34**, **O-35** engine or checker asks, relayed through reports.
- **O-25**, **O-27**, **O-28**, **O-29**, **O-33**, **O-36**: closed or archived.
