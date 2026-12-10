# Compiler review — PR 6 (head `91f8106`, code `6a51e39`): Frodo deck v2 approved and merged

Date: 2026-12-10 · Reviewer model: Opus. Roadmap: **milestone 3** ("Your decks play"). No ruling: the user asked in the project thread for the Frodo deck to be exactly their uploaded `frodo_100_v2.txt`. No new work is ruled here; commit this file verbatim with the next compiler slice.

**In plain terms:** the Frodo deck is now exactly the list you uploaded, all 100 cards. Seven cards were swapped. Two cards that the engine could already play left the deck (Defense Grid and Kor Halberd), and none of the seven new ones can be played yet, so Frodo goes from 16 to 14 playable cards out of 76. The new Frodo file is relayed for Play. Nothing is needed from the user.

## Verdict: approved, merged as `664d531`
- **The list, Verified:** `data/decks/frodo.txt` at `91f8106` is byte-identical to the user's upload (`cmp`); quantities sum to 100; 77 lines, 24 Plains, commander Frodo, Determined Hero. Denominator stays **76** (77 distinct names minus Plains), so the fixed deck-line denominator (REVIEWER_START §9) is unchanged even though the list changed.
- **Swaps:** out Apostle's Blessing, Defense Grid, Generous Gift, Gods Willing, Knight's Pledge, Kor Halberd, Trailblazer's Boots; in Dawn's Truce, Rule of Law, Winds of Abandon, Flawless Maneuver, All That Glitters, Sword of Fire and Ice, Maul of the Skyclaves.
- **Parser deviation (accepted):** a deck line may leave out the printing (`1x Rule of Law [Stax]`). The printing is provenance only; the name is still matched exactly (NFC) against the oracle data, so a misspelt name fails loudly (C4 holds). New test `test_a_line_may_leave_out_the_printing`; the old hard-error case moved to `1x Card [Ramp] (cmr) 1`.
- **Oracle data, Verified:** all 7 new cards' rows in `corpus-oracle.json` equal the vendored `oracle-cards-20261127.jsonl.gz` rows field for field (reviewer script). No other card's text moved.
- **Triage, checked against the CR:** gift → `additional-cost` matches CR 702.174a ("As an additional cost to cast this spell, you may choose an opponent"). Rule of Law → `rules-effects` (same bucket as Silence). Sword of Fire and Ice protection from red and from blue → `keywords-new` (702.16a), its damage-and-draw trigger → `multi-effect` + `trigger-targets`. Team hexproof/indestructible until end of turn → `spell-continuous`. All That Glitters → `aura` + `static-counted`. The 4 phrases removed belonged only to cards that left every deck.
- **Deck file, Verified:** `output/decks/frodo.json` sha256 `28ece413f797cf096abb5de1e0738bb90b8e5e01f624d030547dbc0e855bd731` (report and recomputed). Compared with the previous file, only Defense Grid and Kor Halberd left the supported list; 15 supported entries (14 non-basic + Plains); the 7 new cards are `residue` with their first blocker named. Dain, Slow Samurai, Vrondiss unchanged.
- **Coverage:** **Dain 16/79, Frodo 14/76 (was 16; the user changed the list), Slow Samurai 15/73, Vrondiss 17/77.** Own 57 → 55/280; all Commander-legal 1720/32643 and precon 65/652 unchanged.
- **CI** on `91f8106`: push run https://github.com/Natheddai/mtg-compiler/actions/runs/48575549330 and pull_request run https://github.com/Natheddai/mtg-compiler/actions/runs/48575594137: `test (3.10)`, `test (3.13)`, `corpus-line`, `lint` all success (both runs). Merged as `664d531` (merge commit, tree equal to `91f8106`).

## Findings (none blocks)
1. **Flawless Maneuver's free cast is an alternative cost** (CR 118.9: "you may cast this spell without paying its mana cost"), not an additional cost, though it sits in the `additional-cost` bucket. Overload (702.96a) and sneak already sit there, so it is consistent; when the bucket is built, name it "alternative and additional costs" or split it.
2. **Report CI links missing a fourth time** ("the pull request's check-runs"). Put the run links in the report or PR description.
3. Oracle rows for new cards now come from the 2026-11-27 bulk while the rest are from 2026-11-13. Accepted (a full rebuild would move other cards' text); the `source` field says so.

## Relay
`relay/compiler-decks-6a51e39/` (all five files byte-for-byte; only `frodo.json` differs from `compiler-decks-f98d87b`) for Play's next re-pin. Older deck folders stay until Play re-pins (REVIEWER_START §4).

## Status lines for the status editor
Compiler: PR 6 (head `91f8106`, code `6a51e39`, Frodo v2 list) approved and merged as `664d531`; decks relayed as `relay/compiler-decks-6a51e39`. Coverage: Dain 16/79, Frodo 14/76 (was 16; user changed the list), Slow Samurai 15/73, Vrondiss 17/77; own 55/280. Play's next deck re-pin should take `compiler-decks-6a51e39`.
