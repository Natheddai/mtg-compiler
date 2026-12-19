# Compiler ruling — C7: long-tail batch order (precon cards first), and batch 7

Date: 2026-12-19. **Builder model: Sonnet.** **Reviewer model: Sonnet.** No written walkthrough (START §10.5). Advances milestone 5 (the long tail), done while the compiler is otherwise idle; REVIEWER_STATUS "Next 3 slices" item 2. Follows C6 (`COMPILER-2026-12-19-6932ea9-review.md`). Pin stays engine 0.3.51 / DSL 0.35; **no re-pin in this slice.**

**In plain terms:** the compiler now publishes which of the 32,502 Commander-legal cards work (`card-status.tsv`). This ruling fixes the order the rest get built in: first the cards in the eleven precon decks (652 cards, 129 pass today), then the phrases that finish the most other cards, always computed from the current status file, so what already works is never rebuilt. It also orders batch 7, the first batch under that rule.

## The order (standing rule for every long-tail batch)
1. **Source of truth is the latest `card-status.tsv`** (relay `compiler-card-status-<sha>/`, or the one the compiler's own run just wrote), never an estimate. Second Opinion's ranking (`mtg-management` `proposals/2026-12-18-mechanic-buckets.md`) is a cross-check only: its starting point was an estimate, and its phrase wording differs from the triage's. Re-running its script needs the user's local Forge files; **do not** try to.
2. **Tier 1, precon cards.** Cards listed in `data/decks-precon/` (652 distinct; 129 pass, 518 residue, 2 compiler-unsupported, 2 checker-unsupported, 1 checker-fail at `6932ea9`). Order within the tier: greedy by **precon cards finished**: pick the blocker phrase (or small group of phrases) that makes the most still-failing precon cards pass, remove them, repeat. Cards whose only blocker set is a phrase group count for the group.
3. **Tier 2, everything else.** Same greedy rule over all failing Commander-legal cards, by **cards finished** (a card finishes when every blocker it has is taken), not by how many cards merely mention a phrase. Break ties by the proposal's order, then by fewest engine shapes needed.
4. **Only what the engine accepts.** A phrase is buildable only if the 0.3.51 manifest has the shape (C3, C2: the compiler never extends the schema). A phrase that needs a new engine shape is **not skipped silently**: it goes in the report's "engine asks" list with its card count (precon / all), ordered the same way, for the reviewer to relay.
5. **Multi-face layouts** (`split` 123 and `modal_dfc` 98 single-blocker cards, `prepare` 67, `flip` 19): these are layout work, not phrases. Treat each layout as one phrase in the ordering, with the engine ask if the manifest lacks it.
6. **Re-rank after each batch** from the new status file; the order changes as phrases land. A batch is **at most 25 phrases or the point where the next phrase finishes fewer than 5 cards**, whichever comes first (precon tier: fewer than 2 precon cards).

## Batch 7 (this slice)
Builder takes tiers 1 and 2 by the rule above, with these starting facts from `6932ea9` (the builder recounts; these only show the shape of the list):
- **Precon, single blocker, most finished first:** `cycling {M}.` 10, `~ enters tapped.` 5, `evoke {M}.` 3, `~ deals N damage to you.` 3, `{T}: add {M}.` 2, additional land play (two wordings) 2+1. Most-mentioned precon phrases beyond those: `enchant creature.` (14), modal "choose one" (8), `morph {M}.`, `kicker {M}.` (6 each).
- **All cards, single blocker:** `cycling {M}.` 94, `{M}: regenerate ~.` 59, `morph {M}.` 37, `target creature gets -N/-N until end of turn.` 35, `flashback {M}.` 33, `convoke.` 33, `crew N.` 32, `prowess.` 31, `~ deals N damage to you.` 30, `when ~ enters, surveil N.` 25, `echo {M}.` 25, `~ can't block.` 25, `~ enters tapped.` 24, `exalted.` 22.
- **Already done, skip:** reach, defender, deathtouch, menace, landwalk (Second Opinion's list ranked them; the status file shows 0–1 cards left on each).
- Compiler-unsupported cards (`Slot` 48, `Unimplemented` 38, `Vocabulary` 33, `Constraint` 19 single-blocker): read the reason, take the ones a general pattern fixes; one-card special cases wait.

## Process
1. Fetch this ruling from `mtg-reviewer` `main`. Branch from the compiler's `origin/main`; never push to `main`, never merge your own pull request. **First commit:** this ruling verbatim in `rulings/`.
2. Each phrase: a recogniser as data with tests (C8), written in general wording, one test per shape and per named refusal; never guess or emit partial abilities (C4). `bash tools/prepush.sh` on the committed tree before every push; open the PR; check CI on its head once when it finishes.
3. Stop for review after the PR. One batch per ruling.

## Report
Usual template: `git log -3 --oneline`, `git status --short`, CI links, gates line; corpus line and deck line before and after (was all 3346/32502, precon 129/652, own 163/280; Dain 46/79, Frodo 50/76, Slow Samurai 37/73, Vrondiss 48/77); coverage delta per status; `card-status.tsv` diff (cards that changed status, with the reason for any that did not make it); the phrases taken in order with cards finished each (precon / all); **engine asks** list as in rule 4 above; the SHA-256s of the deck files and `card-status.tsv`. Say if the next batch's ranking changed order. After merge the reviewer relays the decks and the status file; do not write to `mtg-reviewer`.
