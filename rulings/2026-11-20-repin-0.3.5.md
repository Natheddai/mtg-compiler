# Compiler ruling — re-pin to engine 0.3.5 (AE) and re-run the ranking

Reviewer model: Claude Opus 5.5 · Date: 2026-11-20 · **Builder model: Sonnet.**

The engine shipped slice AE (Artifacts + Equipment) at `edb1cc6`. The user relays the engine's whole `contract/` folder.

## One slice, then stop
1. Commit this ruling and `COMPILER-2026-11-20-5f45a77.md` verbatim to `rulings/` (the earlier one isn't there yet).
2. **Re-pin to 0.3.5:** vendor the manifest and `COMPILER_README.md` unchanged, check them against the pack's SHA256SUMS, and update the CI `--capabilities` file. Note the two new generated keys `staticNodes.<node>.hostAffected` and `selector.v06OnlyShorthands`, and teach the reference oracle and `perchance_vocab.py` to read them (C3), each with a test. Equip and host statics are v0.6+ only.
3. Regenerate `output/`, the Perchance vocabulary and the oracle corpus. Report the coverage delta per status and any card that changed status.
4. **Re-run `unlock_ranking.py`** on the three decks. Report the per-deck covered/total before → after, and the new top 10 by raw count.
5. HANDOFF open items to current state (the docs commit you proposed earlier).
