# Compiler ruling — Un-sets are out of the card pool, except 33 Unfinity cards

Date: 2026-12-10 · **Builder model: Opus** (small slice, written in the same thread as the build). Policy: **the user's direction decision, 2026-12-10 21:20 UTC** ("blanket ban all unsets, and make a 33 card exclusion to the ban"). Roadmap: milestone 3 (card pool).

**In plain terms:** every card from the joke sets (Unglued, Unhinged, Unstable, Unsanctioned, Unfinity with its Attractions and sticker sheets, Unknown Event, holiday and playtest promos) leaves the pool the compiler counts and builds, even where Commander rules allow it. Thirty-three Unfinity cards stay, because they need no stickers, tickets, Attractions or anything outside the game. Many of the 33 roll dice; the engine can't do that yet (engine O-32), so they stay unsupported until it can.

## The rule
1. **Banned:** every card whose entry in the vendored Scryfall Oracle Cards file (`data/oracle/oracle-cards-<date>.jsonl.gz`) has `set_type == "funny"`. That is Scryfall's own grouping of the Un-sets and the joke promos (in `oracle-cards-20261127`: `ugl`, `unh`, `ust`, `und`, `unf`, `sunf`, `unk`, `ounk`, `punk`, `cmb2`, `hho`, `h17`, `ph17`–`ph23`, `phtr`, `ptg`). This is on top of Commander legality, never instead of it.
2. **Allowed anyway (exactly these 33, exact Oracle names, all `unf`, all Commander-legal, all checked in `oracle-cards-20261127`):** Atomwheel Acrobats; Attempted Murder; Bamboozling Beeble; Boing!; Captain Rex Nebula; Celebr-8000; Centaur of Attention; Circuits Act; Clown Car; Clowning Around; Comet, Stellar Pup; Dissatisfied Customer; Eelectrocute; Embiggen; Exchange of Words; Magar of the Magic Strings; Monoxa, Midway Manager; Night Shift of the Living Dead; Non-Human Cannonball; One-Clown Band; Pair o' Dice Lost; Priority Boarding; Resolute Veggiesaur; Saw in Half; Six-Sided Die; Slight Malfunction; Space Beleren; Starlight Spectacular; Strength-Testing Hammer; The Space Family Goblinson; Vedalken Squirrel-Whacker; Vegetation Abomination; Xenosquirrels.
3. The list is data (one file), named in one function that every pool filter uses. A name on the list that the oracle file doesn't hold, or holds outside a `funny` set, fails a test: the list never silently goes stale on a new oracle file. Changing the list takes a new ruling.
4. **Known limit:** the Oracle Cards file carries one printing per card. A card first printed in an Un-set whose chosen printing is in a normal set is not caught. That is accepted: Scryfall's `set_type` is the only source, and there is no hand-kept list of banned names.

## The build (mtg-compiler)
1. First commit: `rulings/COMPILER-2026-12-10-5e5c105-review.md` (approval of PR 7, not yet committed) and this ruling, verbatim.
2. One pool filter applied in the corpus universe (`tools/corpus_line.py`) and in `normalize.is_playable` (which already drops all `funny` sets: it must let the 33 through, with the same function). Tests: a banned Un-card is out, each of the 33 is in, a normal card is unaffected, the list check in rule 3.
3. Regenerate `output/v06/`; report the corpus count before → after per status. The four decks hold no Un-card today; say so.
4. `HANDOFF.md`, report, branch + PR as usual.
