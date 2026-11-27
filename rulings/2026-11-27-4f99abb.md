# Compiler ruling — 574f06c..4f99abb (R-5 deck report) → Equipment recognisers (+ Sol Ring)

Reviewer model: Claude Opus 5.5 · Date: 2026-11-27 · **Builder model: Sonnet.**

**In plain terms:** the deck numbers are now real: Dain 5/79, Frodo 0/76, Vrondiss 3/77, each card checked by the compiler *and* the engine's own checker, with no disagreements. The biggest blocker by far is Equipment: "Equip {N}" alone appears 88 times across the decks' text, and "Equipped creature gets +N/+N" another 10. The engine has supported Equipment since 0.3.5, so this is purely the compiler learning to read it. This slice does that, plus Sol Ring's "{T}: Add {C}{C}." It costs one Sonnet session. The numbers should go up, especially for Dain's equipment deck. What could go wrong is an Equipment line being read as supported when part of it isn't (e.g. a trigger on the equipped creature); the engine checker in CI now catches any card the engine rejects. Nothing is needed from the user except the scenario check.

## Verdict on 4f99abb
**Approved.** CI green on `bd5aff7` and `4f99abb` (both test runs, `lint`). Ruling verbatim. Both ablations real. Zero R-5 disagreements. The reviewer checked the deck report's JSON: Cinder Glade, Radiant Summit and Command Tower all compiled with no residue and the engine checker passed them. Frodo's 0 is real (75 of 76 cards leave residue).
- `0ff2646` was pushed knowing CI would fail, because only CI has .NET; the report said so and linked the run. Acceptable while the sandbox can't install .NET. Keep declaring it the same way.
**Findings (report accuracy):**
- The scenarios quote Cinder Glade as "As ~ enters, you may pay 3 life. If you don't, ~ enters tapped." The data, and what was compiled, is "This land enters tapped unless you control two or more basic lands."
- Radiant Summit is called a checkland; it is a battle land (same text as Cinder Glade).
- The "storied" description doesn't match anything checked.

The user checks the scenarios, so a wrong quote defeats them. **From now on, every oracle text in a report is copied from the local oracle data, never written from memory,** and a card's family (battle land, checkland and so on) is named only if the text shows it.

## This slice
1. **Equipment recognisers**, emitting only the shapes the 0.3.11 manifest declares (`COMPILER_README.md`, "Engine 0.3.5 slice AE" and later sections; `abilityKinds.keyword.keyword.implemented` has `equip`; `activatedTargets.attach` = `targetCreatureYouControl`; "equipped creature" = `affected` host / `equippedCreature`):
   - "Equip {N}" (and any other implemented activated cost list the manifest allows) → the equip keyword. The card must have the Equipment subtype (constraint `equipNeedsEquipmentSubtype`).
   - "Equipped creature gets +N/+M." → the host static.
   - "Equipped creature has <keyword>[, <keyword>] [and <keyword>]." → the host keyword grant, only for keywords the manifest lists as grantable.
   - "Equipped creature gets +N/+M and has <keyword>." → both.
   - **Stays unparseable unless the manifest declares it:** "Equip legendary creature {N}" (restricted equip), "equip only as a sorcery" variants beyond the default, X or variable bonuses ("+1/+0 for each…"), "Whenever equipped creature…" triggers unless the manifest's watcher shapes cover that exact form, living weapon, reconfigure.
2. **Sol Ring (O-8):** "{T}: Add {C}{C}." → `addMana` two colorless, if the manifest's `manaPattern` allows a multi-symbol cost. If it doesn't, record it as a finding for the engine with the proposed shape (C2) and leave it unparseable.
3. **C8:** negative cases for each new pattern, at least: "Equip legendary creature {3}", "Equipped creature gets +1/+0 for each artifact you control.", an "equipped creature has" line naming a keyword the manifest doesn't grant, and "{T}: Add {C}{C}{C}." if only two is declared (or whatever the manifest bounds are).
4. Regenerate the deck report; the CI engine-checker run is the verdict. Any card the compiler now calls supported that the engine rejects is a cross-check failure to fix or report, not to allowlist.
5. Commits: ruling verbatim, `compiler 0.3.11: Equipment recognisers`, `compiler 0.3.11: Sol Ring two-colorless mana` (or the finding), the deck-report reconcile commit if it's again only possible from CI, then the report.

## Report
As last time, plus: the deck line with each card that moved, by deck, and why, with **its oracle text copied from the data**; the new top 5 blocker phrases; ablation: loosen one Equipment pattern so its negative case matches, shown failing; **Magic scenarios (2–3)**: real Equipment from the decks, oracle text copied, compiled shape in one line, engine checker verdict.

Push, CI green (both workflows), stop.
