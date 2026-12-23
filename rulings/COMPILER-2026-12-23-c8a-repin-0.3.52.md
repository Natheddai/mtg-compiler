# Compiler ruling — C8a: re-pin to engine 0.3.52, five deck cards, and "lords"

Date: 2026-12-23 · **Builder model: Sonnet. Reviewer model: Sonnet.** Walkthrough: no (START §10.5). Milestone 3 plan row C7/C8; long-tail order per `COMPILER-2026-12-19-long-tail-ordering.md`.

**In plain terms:** the engine fixed its self-check for about 20 cards, and it already plays several shapes the compiler can't write yet. This slice collects both: five deck cards (Thorin King of Durin's Folk, Giott, Bilbo's Ring, Sword of the Animist, Inventors' Fair) and the common "Other Goblins you control get +1/+1" family. Nothing is needed from you.

## 1. Re-pin 0.3.51 → 0.3.52
Vendor from `relay/engine-contract-0.3.52/` and `relay/engine-checkcard-0.3.52/` (only what code or tests read, unchanged, sums checked). DSL stays 0.35, no schema change; the manifest adds spell `scry`. Expected gains, verified by the reviewer on 0.3.52: Opt, Preordain, Foresee, Deliberate, Introduction to Prophecy, Tamiyo's Epiphany, Sand Augury; Shatter, Smelt, Demystify, Verdigris, Quiet Purity, Skull of Orm, Protomatter Powder, Phyrexian Reclamation; Careful Study, Prying Eyes, Thoughtflare; Whitemane Lion, Shrieking Drake. Still failing: Keymaster Rogue, Storm Sculptor (engine F1, next slice).

## 2. Deck cards the engine already plays (reviewer's probe cards pass the 0.3.52 checker)
| Card | Unread text | Shape |
|---|---|---|
| Thorin, King of Durin's Folk (Dain) | "Other Dwarves you control get +1/+0 for each artifact token you control." | static `modifyPT` on a subtype group, `power` a `count` with `token: true` |
| Giott, King of the Dwarves (Dain) | "Whenever ~ or another Dwarf you control enters and whenever an Equipment you control enters, you may discard a card. If you do, draw a card." | **one** triggered ability, source `anySubtypes: ["Dwarf","Equipment"]`, `discard` optional + `draw` `ifYouDid`. Only because Giott is itself a Dwarf (`resolve_self_or_another`) |
| Bilbo's Ring (Frodo) | "Whenever equipped creature attacks alone, you draw a card and you lose 1 life." | `attacks`, host source, `alone: true`, `[draw, loseLife]` |
| Sword of the Animist (Frodo) | "Whenever equipped creature attacks, you may search your library for a basic land card, put it onto the battlefield tapped, then shuffle." | `attacks`, host source, optional `search` to `battlefieldTapped` |
| Inventors' Fair (Frodo) | "{4}, {T}, Sacrifice ~: Search ... Activate only if you control three or more artifacts." | activated `search` with `activateIf` `controls`, `atLeast: 3` |

## 3. Compiler-only phrases that finish 5 or more cards
- **Lords:** "[Other] <Subtype>s / <Subtype> creatures / artifact creatures you control get +N/+N", "... have <keyword>", or both. 92 cards have it as their only blocker. The manifest accepts one `subtypes`/`types` group (`filteredAffected`); refuse by name what it doesn't (colours, legendary, token or nontoken, tapped, attacking, "A and B"). **A nonlegendary lord of its own type will be `checker-fail` on 0.3.52** ("applies to a buddy outside its selector"): that is an engine checker bug (F3, fixed in the next engine slice). Leave them failing and count them in the report; don't work around it.
- **"Whenever ~ attacks, it gets +N/+N until end of turn."** 17 cards: `attacks` self, `pump` self.
- Then re-rank from the new `card-status.tsv` and add any other phrase the manifest already accepts that finishes 5 or more cards, precon cards first, while the session is short. Not a phrase that waits for the engine.

## 4. Rules
Read the manifest, never a list of your own (C3); never guess (C4); one test per shape and per named refusal (C8). Regenerate `output/v06/`, the deck reports, corpus line and `card-status.tsv`. **Pass bar:** Dain 46 → 48, Frodo 50 → 53, Samurai 37, Vrondiss 48; a named card that misses is reported with the checker's reason.

## Process
Fresh branch from `origin/main`, this ruling verbatim as the first commit. `bash tools/prepush.sh` before each push; tests print a summary plus failures only. Push work in progress about hourly with what's left in `HANDOFF.md`; at about 150k tokens of context do that and stop. One PR, one report (CI link, corpus line was 3765/32502, deck line, status changes with reasons, a random sample of 20 newly supported cards for the reviewer, engine findings), then stop. Never merge.
