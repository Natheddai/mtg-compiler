<!-- budget total=5000 preamble=300 -->
# MTG card compiler — State

Replaced each slice. Full text of each open item: `docs/archive/handoff-archive.md` (search its `O-n`).

## Version and head <!-- budget 500 -->
- Engine pin `0.3.98` (`capabilities-0.3.98.json`); DSL stamp `0.53`. Checker: `tools/engine-checkcard/` (0.3.98), pinned by `tests/test_engine_checkcard.py`.

## Now <!-- budget 900 -->
- `modes-players` (ruling of 2027-01-01) is built. Corpus: all 7103/32502, precon 218/652, own 278/280. Decks: Dain 77/79, Frodo 76/76, Slow Samurai 73/73, Vrondiss 77/77.
- Next: the engine first (a chosen player, five small shapes), then a re-pin.
- One effect on a described permanent is judged by `oracle_described.py`, on a group by `oracle_grouped.py`, two or three effects by `oracle_composed.py`.
- After a re-pin run every test file, in four processes: `TEST_PART=1/4` to `4/4`.
- The check of all cards runs 140 cards in one checker file; a failed one runs again alone (`corpus_line.check_all`).
- Cycling, prowess and exalted are written out (`written_out.py`); a card that asks about them is refused.
- Before a change: `tools/compare_cards.py --save FILE`; after it, compare. No file over 60 KB (`tests/test_code_map.py`); `pattern_table.py` is at 55 KB.

## Open items <!-- budget 2800 -->
- **O-1** Steel Wrecking Ball fails the checker (engine finding).
- **O-2** parked drafts D01a-D05 (C7). **O-4** `fetch_oracle.py` untested on Windows/macOS.
- **O-5** modal double-faced and other layouts refused by name.
- **O-18** unread: some modal spells, hybrid/Phyrexian costs, Kindred, Artifact Creature tokens, 205.1a "becomes a [type]".
- **O-19** `named` filters, shuffle `none`, more dies/leaves watchers. **O-20** some cost modifiers.
- **O-22** some computed amounts. **O-26** some dice wordings. **O-30** "target creature blocks it".
- **O-37** the checker has no target or event for 5 right cards (Betrayal, Fey Steed, Frostbite Pyromental, Nahiri's Machinations, Skemfar Avenger).
- **O-39** 28 right cards stop at the checker: 12 Auras ("Sequence contains no elements"), 7 for want of something to sacrifice or a card in the graveyard, 9 others; names in the 0.3.96 report.
- **O-41** Aura: "attach this Aura to that creature" is taken by the engine and does nothing (Shielded by Faith); unread on purpose until it is mended.
- **O-42** "It" after a created token is the token (Additive Evolution): unread.
- **O-43** "Other creatures" after a named permanent is other than that one: refused (`finished_card._others`; Exhilarating Elocution, In Oketra's Name).
- **O-44** `looked` has no `anyOf`, color or `notTypes` (8 cards), and `lookTop` stands in triggers only.
- **O-45** four cards wait for an engine shape each: Canoptek Spyder, Gate to Phyrexia, Powerstone Minefield, Security Detail (0.3.98 report).
- **O-31** declared approximations: drop each when the manifest says so.
- **O-32**, **O-34**, **O-35** engine or checker asks, relayed through reports.
- **O-25**, **O-27**, **O-28**, **O-29**, **O-33**, **O-36**, **O-40**: closed or archived.
