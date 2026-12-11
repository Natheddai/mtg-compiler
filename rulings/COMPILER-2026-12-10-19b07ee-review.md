# Compiler review — PR 8 (`19b07ee`): Un-set ban in the card pool, 33 named Unfinity exceptions — **approved**

Date: 2026-12-10 · **Builder model: none** (a review verdict; the next compiler slice commits it verbatim first). Reviewer model: Opus. Ruling built: `COMPILER-2026-12-10-unset-ban.md` (the user's direction decision, 2026-12-10 21:20 UTC; reviewer PR 30). Roadmap: milestone 3 (card pool).

**In plain terms:** approved and merged. Cards from the joke sets no longer count toward the card pool, except the 33 Unfinity cards you allowed. Those are exactly the Commander-legal Unfinity cards that need no stickers, tickets or Attractions, which I checked against the card data. The pool goes from 32,643 to 32,502 cards. Nothing that worked before was lost, and your four decks and the precons are untouched. The 33 still show as unsupported for now: most of them roll dice, which the engine can't do yet.

## Ruling (reviewer PR 30): sound, merged first as `954fe06`
- The ban reads Scryfall's own `set_type == "funny"` (no hand-kept banned list), on top of Commander legality. The declared limit (one printing per card in the Oracle Cards file) is real and accepted.
- **The 33 names (reviewer check on `oracle-cards-20261127`):** all 33 exist, distinct, set `unf`, `set_type` `funny`, Commander-legal. They are **exactly** the Commander-legal `unf` cards whose text and type line mention no sticker, ticket, `{TK}`, Attraction or "visit": 0 of the 33 mention one, and 0 of the 93 other legal `unf` cards are free of them. So the list matches its stated reason.
- **Count:** 174 Commander-legal `funny` cards (126 `unf`, 48 `sunf`), 141 leave, 33 stay: 32,643 − 141 = 32,502, as the report says.

## Build: approved (T1)
- **PR:** https://github.com/Natheddai/mtg-compiler/pull/8, head `19b07ee` (code `4209f32`), report `reports/2026-12-10-4209f32.md`. Merged as `ade22ee`.
- **CI on `19b07ee`:** `ci` success on push (48655050799) and pull_request (48655086552), `docs-lint` success (48655050827): `test (3.10)`, `test (3.13)`, `corpus-line`, `lint` all success; nothing failed.
- **Verbatim:** `COMPILER-2026-12-10-5e5c105-review.md` equals reviewer `main`; `COMPILER-2026-12-10-unset-ban.md` equals PR 30's head `b434e42` (now on `main`, unchanged).
- **Code:** one function (`card_pool.unset_ban_reason`) with the list as data (`data/card-pool/unset-exceptions.json`); both pool filters call it (`corpus_line.universe_of`, `normalize.is_playable`, whose old blanket `funny` drop and Un-set code list are replaced, since they would have dropped the 33 too). Tests: a banned card out, each of the 33 in, a normal card unaffected, the list checked against the oracle file (C8).
- **Coverage:** universe 32,643 → 32,502; fully supported 1,766 → 1,766; residue 30,792 → 30,651; nothing else moved. All 141 removed cards were residue. Decks and precons hold no `funny` card.
- **Own bug reported:** the committed-summary test still expected 32,643 and was fixed before the push (`4209f32`), caught by `prepush.sh`.
