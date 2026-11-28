# Compiler ruling — 4537aa8..b0e43da (corpus line; v0.5 live path retired) → re-pin 0.3.16 + search recognisers

Reviewer model: Claude Sonnet 5.5 · Date: 2026-11-27 · **Builder model: Sonnet.** Fresh chat.

**In plain terms:** both pieces are approved. There's now a progress number over every Commander card (934 fully supported), and the old second pipeline is gone without changing any result. Next, the compiler picks up the engine's new library search, which should add several deck cards. It also fixes three small things, including a mistake in my last ruling that left about 1,000 cards out of the total. It costs one Sonnet session. Nothing is needed from the user.

## Verdict on 69f2bcf
**Approved.** CI success on `69f2bcf` and `b0e43da` (`test` 3.10 and 3.13, `corpus-line`, `lint`). Reviewer reran `tools/corpus_line.py`: **934/31597, 39/652, 30/220**, committed `.md`/`.json` byte-identical. `output/v06/` is identical between `efd482a` and `69f2bcf`; `deck-report.json` is unchanged since `4537aa8`. No duplicate card ids among the supported cards. **Meaning check:** 28 random supported cards with rules text (seed 20261127), DSL read against Oracle text: all 28 correct. (Most are keywords, tap lands, burn and pumps. The checker doesn't test meaning, so the reviewer keeps sampling.) The new layout gate is right.

**Protections not carried over:** all seven accepted.
- 1 and 2 (round-trip gate, semantic checks): residue, negative cases, goldens and the checker replace them. If a sample ever finds a dropped number or restriction, that reopens 1.
- 3 (id collision): add one cheap check (item 3c).
- 4–7: accepted as written.

## This slice
1. **Re-pin to engine 0.3.16** (DSL v0.15): `relay/engine-contract-0.3.16/` + `relay/engine-checkcard-0.3.16/`. Report the coverage delta.
2. **Search recognisers**, general wording (any library-card filter, count, "up to", "any number", each destination, splits, reveal, shuffle order), not one per deck card. Seven deck cards use it: Arid Mesa, Cultivate, Dwarven Recruiter, Open the Armory, Rampant Growth, Steelshaper's Gift, Sylvan Tutor.
   - **Do not emit any search that can put more than one card onto the battlefield** (`count` > 1 or "any number" to the battlefield, or two battlefield destinations). The engine has a reproduced bug there (simultaneous entrants count each other). Leave those cards unsupported with that reason. Cultivate (one to battlefield, one to hand) is fine.
   - "Search your library and/or graveyard", another player's library, and anything the manifest doesn't list stay residue.
3. **Three fixes:**
   a. **Universe (my error):** drop the `"paper" in games` filter. `games` describes one printing, so it removed 1,046 Commander-legal entries, including Plateau and Sylvan Tutor. The universe is `legalities.commander == "legal"` (32,643 entries). Report the line before and after, separately from the re-pin's gain.
   b. **O-14:** `ManifestOracle` must reject mana symbols the engine can't load (hybrid, Phyrexian), read from the manifest or schema (C3). If neither declares them, say so for the engine builder.
   c. The corpus run fails if two supported cards get the same id, with a test.
4. The 263 "Insufficient mana" checker failures are the engine's (in its next slice). No compiler change.

## Report
Per-commit table; corpus and deck lines at each step (re-pin, recognisers, universe fix); cards that changed status and why; for each new search pattern, whether it reads general wording; ablation; CI link; 2–3 Magic scenarios.

Commits: ruling verbatim first. `tools/prepush.sh` before each push. Push, CI green, stop.
