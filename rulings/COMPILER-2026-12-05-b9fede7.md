# Compiler ruling — `b9fede7` approved; next: re-pin to engine 0.3.32

Date: 2026-12-05 · **Builder model: Sonnet** (a routine re-pin; no vocabulary change). Fresh chat. Roadmap: **milestone 3** ("Your decks play"); the re-pin keeps the compiler on the engine version Play uses.

**In plain terms:** last slice's three new shapes are correct and already make 10 cards outside the decks playable. The two Slow Samurai cards were blocked by something the triage missed: they are Enchantment Creatures, and the engine only handles one card type. That is now the engine's next job. This slice moves the compiler to the new engine release, which adds no card vocabulary, so the numbers should not change. It costs one Sonnet session. Nothing is needed from the user.

## Verdict on `03b91df..d1af4f0`
- CI on `d1af4f0`: `test (3.10)`, `test (3.13)`, `corpus-line`, `lint` success. Ruling committed verbatim.
- **Stopping at the expected-outcome miss was right.** The cause is the engine's `multi-type` gap, and you showed it: the one-type form passes the vendored checker. The miss was in the triage claim ("would unblock completely") that the reviewer accepted; checking a free win's whole card, not only its witness phrase, is now part of the triage rule (below).
- Corpus 1561 → 1571 (10 newly supported; their Oracle text and your scenarios read: Somber Hoverguard, Mnemonic Sphere and Pristine Talisman match Oracle). 12 more two-type cards wait on `multi-type`; relayed to the engine as its next slice.
- Judgement calls: (a) tagging Explore and Rishkar's Expertise `multi-effect`: accepted; (b) one-clause compounds left untagged: accepted; (c) triggers with two effects not checked: fine, the ruling asked only for spells.
- `multi-effect` 8 → 20 and `tap-untap` 3 → 4 noted.

## This slice: re-pin to 0.3.32
1. Vendor from `relay/engine-contract-0.3.32/` and `relay/engine-checkcard-0.3.32/` in `Natheddai/mtg-reviewer` exactly as your Start doc's re-pin rule says (only what code or tests read, each file unchanged, sums checked). Bump `ENGINE_VERSION` to 0.3.32; regenerate `output/v06/` and the deck files.
2. **Expected:** `capabilities` is unchanged apart from the engine version (the reviewer compared them), so no card changes status. If any does, list it and why. The checker's `SHA256SUMS` now lists `README.md`; vendor that line too.
3. **Triage rule, added:** a `compiler-only` free-win claim of the form "would unblock card X" must be checked on the whole card (its type line and every other sentence), not only the witness phrase. Add a check to the triage tool if it is cheap; otherwise state the rule in `DESIGN_NOTE.md`.
4. **Relay the decks:** the deck files after the re-pin (stamped 0.3.32) are what Play will load next. Say their SHA-256s in the report so the reviewer can relay them.

## Report
The usual template with the CI link line, corpus line and deck line (expected unchanged: Dain 15/79, Frodo 15/76, Slow Samurai 13/73, Vrondiss 17/77), the coverage delta (expected none), the four deck files' SHA-256s, and "Magic scenarios to check": none needed if nothing changed status. Say so.
