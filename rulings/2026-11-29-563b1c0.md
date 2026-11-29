# Compiler ruling — re-pin to engine 0.3.24 (contract + checker relayed), plus two small fixes

Reviewer model: Claude Opus 5.5 · Date: 2026-11-29 · **Builder model: Sonnet** (routine re-pin). Fresh chat. Roadmap: **milestone 1** (the user decided on 2026-11-29 that it ends only when a game runs from the three real decklists, so deck coverage now serves it).

**In plain terms:** the engine has finished the command zone and published a new checker. This re-pins the compiler to it, so "costs {1} less for each creature token you control" now works, and fixes two small things from the last review. Few cards change: expect the deck lines to stay about the same. It costs one Sonnet session. Nothing is needed from the user.

## Inputs (in `Natheddai/mtg-reviewer` `relay/`)
- `engine-contract-0.3.24/`: the engine's whole `contract/` tree at `9571415`, `capabilities-0.3.24.json` = its `capabilities.json`, with `SHA256SUMS` and `SOURCE.txt` (reviewer checked).
- `engine-checkcard-0.3.24/`: the published checker, built from the code of `5f7cf77` (reviewer checked `SHA256SUMS`).
- The 0.3.21 folders are gone; 0.3.22 stays until you have re-pinned.

What changed since 0.3.22 (from `COMPILER_README.md`): selector `token` is legal at `effectCount` (counted cost amounts can name tokens), and a card with 63 or more replacement abilities loads unsupported. Schema v0.17 is unchanged. Engine-side only: the command zone, the tax, 704.6c/d, 903.9b; "controls a commander" now means any player's (INT-16).

## This slice
1. Re-pin to 0.3.24 by the usual rule (CLAUDE.md "When re-pinning"): vendor only what code or tests read, each file unchanged; `ENGINE_VERSION`; regenerate `output/v06/`. Report the coverage delta per status and every card that changed status and why.
2. **Counted cost amounts over tokens:** recognise "for each [creature] token you control" in `costModifier` amounts (`per` with `token: true`) if the manifest now allows it. One pattern, data with tests (C8). Ablate it.
3. `plural_of("Equipment")` → "Equipment" (finding 2 of `563b1c0`). Report any card whose output changes.
4. `unlock-ranking.md` disagrees with the deck report (it lists Dragonlord's Servant, which is fully supported, as blocked). Either make it skip cards the deck report marks fully supported, or retire it in favour of `blocker-triage.md`. Say which, and why.

## Report
The usual template, plus 2 Magic scenarios. For example, a card whose cost now counts tokens, with three Treasure tokens and two creature tokens in play.
