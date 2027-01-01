<!-- budget total=5000 preamble=300 -->
# MTG card compiler — State

Replaced each slice. Full text of each open item: `docs/archive/handoff-archive.md` (search its `O-n`).

## Version and head <!-- budget 500 -->
- Engine pin `0.3.90` (`capabilities-0.3.90.json`); DSL stamp `0.49`. Checker: `tools/engine-checkcard/` (0.3.90), pinned by `tests/test_engine_checkcard.py`; two engine disagreements (O-37).

## Now <!-- budget 900 -->
- `costs-and-triggers` (ruling of 2027-01-01) is built. Corpus: all 5738/32502, precon 198/652, own 278/280. Decks: Dain 77/79, Frodo 76/76, Slow Samurai 73/73, Vrondiss 77/77.
- Next: a re-pin to the newest engine in `relay/` (0.3.91 or later); cards that compile and wait on the engine come with it.
- The check of all cards runs 140 cards in one checker file; one that fails there runs again alone (`corpus_line.check_all`).
- Cycling, prowess and exalted are written out (`written_out.py`); a card that asks about them is refused.
- Before a change: `tools/compare_cards.py --save FILE`; after it, compare. No file over 60 KB (`tests/test_code_map.py`); `pattern_table.py` is at 55 KB.
- `spells with a target per sentence` (Agony Warp) stay refused.

## Open items <!-- budget 2800 -->
- **O-1** Steel Wrecking Ball fails the checker (engine finding).
- **O-2** parked drafts D01a-D05 (C7). **O-4** `fetch_oracle.py` untested on Windows/macOS.
- **O-5** modal double-faced and other layouts refused by name.
- **O-18** unread: most modal spells, hybrid/Phyrexian costs, Kindred, Artifact Creature tokens, 205.1a "becomes a [type]".
- **O-19** `named` filters, shuffle `none`, more dies/leaves watchers. **O-20** some cost modifiers.
- **O-22** some computed amounts. **O-26** some dice wordings. **O-30** "target creature blocks it".
- **O-37** the checker refuses two shapes the manifest allows (Grassland Crusader, Romantic Rendezvous) and has no target or event for 10 right cards.
- **O-39** 35 right cards stop at the checker: 24 in `reports/2027-01-01-7231faa.md`, 8 because its board has nothing else to sacrifice, 3 others (`reports/2027-01-01-5ffd73c.md`).
- **O-40** Infernal Scarring is refused by name (`finished_card.granted_farewell`): the engine misses a given "when this creature dies" when its bearer leaves alone (to 0.3.90). Delete the refusal when the pin has the repair.
- **O-31** declared approximations: drop each when the manifest says so.
- **O-32**, **O-34**, **O-35** engine or checker asks, relayed through reports.
- **O-25**, **O-27**, **O-28**, **O-29**, **O-33**, **O-36**: closed or archived.
