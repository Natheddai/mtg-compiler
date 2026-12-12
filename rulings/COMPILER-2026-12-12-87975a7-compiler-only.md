# Compiler ruling — side job: the triage's "compiler-only" wordings (mana of any colour, two-symbol mana, "enters tapped unless you control a [noun]", "Activate only as a sorcery"), before batch 3's compiler half

Date: 2026-12-12 · Builder model: **Sonnet** (routine: recognisers over keys the pinned manifest already declares; no re-pin, no schema change) · Reviewer model: Opus · Roadmap: milestone 3 (the compiler side of 11 deck cards) and the corpus line. Not one of `notes/card-push-plan.md`'s six batches: the user's choice (2026-12-12, "Start both", after being told it runs alongside milestone 3 and plays no new deck card by itself). Builds from compiler `main` `87975a7` (engine pin 0.3.37, DSL 0.26).

**In plain terms:** the compiler's blocker list has rows where the engine already plays the wording and only the compiler can't read it yet: "add one mana of any color", "add {R}{R}" or "{R}{G}", "enters tapped unless you control a Mountain" (or a basic land, or an Equipment), and "Activate only as a sorcery". They sit on 12 of your deck cards. This slice teaches the compiler those wordings as general rules. **No deck card starts playing from this slice alone:** each of the 12 still has an engine piece from a later batch (Fíli and Kíli, for example, waits for batch 3's spending restriction). What it buys: those cards then need only their engine piece, and a few hundred cards outside your decks (mana rocks, two-colour lands) should start working now. A fifth row, The Wandering Emperor's "You gain 2 life", needs no compiler work: the compiler already reads it, and only the planeswalker it sits on is missing. What could go wrong: a mana line with a "spend this mana only" sentence must not be read without that sentence; the tests below pin that. Nothing is needed from you.

## Order (must)
This PR must **merge before batch 3's compiler half starts**. Both edit the same recognisers (`patterns.py` mana and entry rows, the sentence that follows an activated ability), and batch 3 builds on this one: Temple of the False God's "Activate only if you control five or more lands" uses the same binding as "Activate only as a sorcery", and Fíli and Kíli's restriction sits on the `{R}{R}` row added here. If engine batch 3 merges first, its compiler ruling waits for this merge.

## Process
1. Fetch this ruling from `mtg-reviewer` `main`. Branch from the compiler's `origin/main`; never push to `main`, never merge your own pull request.
2. **First commit:** this ruling and `rulings/COMPILER-2026-12-11-49d2391-review.md` (the batch 2 approval, not yet committed here), verbatim from `mtg-reviewer` `main` `rulings/compiler/`.
3. Read `DESIGN_NOTE.md` "Recogniser rules" before touching a recogniser. Then the patterns, `data/blocker_triage.json`, regenerated `output/`, `HANDOFF.md` and the report, in one pull request. `bash tools/prepush.sh` on the committed tree, push, open the PR, wait for CI on its head, stop for one review.

## What to build (each a general rule, data with tests, C8; gated on the manifest, C3)
Reviewer check on `87975a7` (`parse_text(..., "0.26")`): each wording below leaves residue today, alone on a card.
1. **"Add one mana of any color."** (any cost before the colon): `addMana` `color` + `orColors` covering W, U, B, R, G (`v06.effects.addMana.slots.orColors`), never C (105.1: five colours; 106.1b: colorless is a type of mana, not a colour). Fix one order (W first, then U, B, R, G) for C5.
2. **Two mana symbols:** "Add {A}{A}." → one `addMana` with `amount` 2 (slot `amount`); "Add {A}{B}." with A ≠ B → two `addMana` effects in one ability (`implementedEffectsMax` 2). Any of W U B R G C. Three or more symbols, or more effects than the manifest allows, are refused by name.
3. **"[~|This land] enters tapped unless you control a/an [noun]."** → the self entry replacement with `unless` `controls` `atLeast` 1 and a selector from the noun parser, limited to `entryReplacements.unless.selectorFields` (a basic land = `supertypes` Basic + `types` Land; a Mountain = Land + subtype; an Equipment = Artifact + subtype). A noun the table can't express is refused by name. Extend the existing entry rows; don't add a second path beside P075.
4. **Restriction sentences after an activated ability on its line:** "Activate only as a sorcery." → the ability's `timing` sorcery; "Activate only once each turn." → `limit` oncePerTurn (both declared implemented in `v06.abilityKinds.activated.fields`; the second is the same binding, so build it here). Bind like `_bind_ability_costs` / `_bind_second_effect`: the sentence joins its host only when the host itself compiles, otherwise both stay residue. "Activate only if …" stays residue (`activateIf` beyond the current table is batch 3, engine gap `activate-if-any`).
5. **Never read a mana line without what follows it.** A "Spend this mana only …" or "If that mana is spent …" sentence on the line keeps the card refused, with that sentence as residue (C4). Test it on Haven of the Spirit Dragon and Fíli and Kíli, Joyous: both stay not fully supported.
6. **Triage label:** The Wandering Emperor's "You gain N life." row is `activated-two-effects` (compiler-only) today, but the binding is already built (`{1}, {T}: Draw a card. You gain 2 life.` compiles); it is residue only because its host is a loyalty ability. Label it `planeswalker` in `data/blocker_triage.json` so the triage stops promising compiler work.

Each shape gets a test, each named refusal a test, and one witness card per shape passes the 0.3.37 `check-card` in the test suite (R-5). Pattern IDs from P076.

## The 12 deck cards (from `output/v06/blocker-triage.md` at `87975a7`)
| Kind | Cards | Still blocked by (engine) |
|---|---|---|
| any colour (1) | Dragon's Hoard, Haven of the Spirit Dragon, Patchwork Banner, Vexing Puzzlebox | trigger counters, remove-counter cost; spend restriction, return from graveyard; choose a creature type; dice, search |
| two symbols (2) | Fíli and Kíli, Joyous; Gruul Turf | spend restriction (batch 3); return a land to hand |
| enters tapped unless (3) | Abandoned Air Temple, Arena of Glory, The Lonely Mountain | counters on each creature; exert cost, haste rider; token from an activated ability |
| as a sorcery (4) | Sensei Golden-Tail, The Lonely Mountain, Underdark Rift | the host ability (training counter, token, dice) |
| ruled out (6) | The Wandering Emperor | planeswalker |

**Expected (not targets):** the deck line does not change (Dain 32/79, Frodo 32/76, Slow Samurai 25/73, Vrondiss 26/77). The four sorcery-line cards' sentence stays residue until its host compiles; say so per card. Corpus: the triage's compiler-only rows for these cards are gone; the corpus line rises (Commander-legal cards with these wordings, reviewer count from the oracle file: any colour 256, two symbols 99, "unless you control a/an" 38, as a sorcery 491, once each turn 98; most also need other pieces). List every card that changes status, both directions, with why; a card that loses support is a finding.

## Not in scope
Re-pin (stays 0.3.37); spend restrictions and riders, "Activate only if …", hybrid, choose on entry (batch 3); loyalty abilities; "any color in your commander's color identity" (already built, unchanged).

## Report
Usual template: `git log -3 --oneline`, `git status --short`; CI links; gates line; corpus line (was all 2567/32502, precon 89/652, own 100/280); deck line; coverage delta per status; the status-change list; the four deck files' SHA-256s (expected unchanged; say why if not); `tools/card_push_plan.py` re-run; **"Magic scenarios to check"**, checked against each card's Oracle text before writing it (K1), only with cards that are fully supported after this slice, e.g. "Manalith taps for one blue mana", "Rakdos Signet: pay {1} and tap it for one black and one red", and one land that enters tapped without its noun and untapped with it.
