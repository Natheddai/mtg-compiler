# Compiler ruling — batch 1: the four R-5 disagreements (option 1) and the engine defects behind them

Date: 2026-12-11 · Reviewer model: Opus · Applies to the compiler half of batch 1 (`COMPILER-2026-12-11-f8029c7-batch1.md`), same PR. Commit this file verbatim with the slice (after the batch 1 ruling).

**In plain terms:** four batch cards compile correctly, but the engine's card checker trips over its own test harness on them, so they can't count yet. The compiler records them as known disagreements so its pull request can go green; they stay out of the deck counts until the engine fixes its checker in batch 2. Four more cards wait on the engine declaring what it already supports. Nothing is needed from the user.

## The question (relayed from the builder)
R-5 (`tests/test_r5_cross_check.py`) fails on Brotherhood Regalia, Commander's Plate, Dúnedain Blade and Konda's Hatamoto: the compiler's oracle says supported, the engine's `check-card` 0.3.36 says fail. Builder's diagnosis: the checker's smoke game activates the first equip ability with a probe creature that never meets the equip quality (passes with plain Equip listed first); Konda's smoke expects statics on a buddy creature and miscounts bushido ("continuous effects created 4 != 2").

## Ruling: option 1
1. Add the four cards to `KNOWN_ENGINE_DISAGREEMENTS`, each with a one-line comment naming the engine defect (smoke harness: equip quality probe; Konda: smoke count with bushido) and this ruling's file name. The test's own rule allows it with a reviewer ruling; this is that ruling.
2. **Counts stay honest:** `fullySupported` needs the checker to pass (`tools/deck_report.py`), so the four do **not** count for the decks or the corpus line until the engine checker passes them. Say so in the report, with the four checker reports quoted (one line each).
3. Not option 2: refusing shapes the engine supports would be a C3 breach in the other direction (the manifest says they are implemented) and churn to undo in batch 2.
4. **Remove the entries when the engine fixes the smoke** (the batch 2 re-pin): a stale entry is a finding.
5. **(B) cards stay unsupported** (Anger, Celestial Armor, Silver Shroud Costume, Nagao): the manifest doesn't declare their shapes, and the compiler reads support only from the manifest (C3). Don't work around it; name each with the missing manifest key in the report.

## Engine defects scheduled for batch 2 (reviewer finding against the 0.3.36 review)
The batch 1 engine review (`ENGINE-2026-12-11-522e9a2-review.md`) checked the scenario tests and the version gates but did not run `check-card` on compiled batch cards (none existed yet). These go into the batch 2 engine ruling as must-fix, each with a test:
- **A1** `check-card` smoke: equip abilities with a quality (702.6c) must be exercised with a host that meets it, whatever the equip order (Regalia, Plate, Dúnedain Blade).
- **A2** `check-card` smoke for a static with `affected` self and a `controls` condition, with bushido on the card (Konda's Hatamoto): the expected count of continuous effects is wrong.
- **B1** manifest: static `zone` (Anger) must appear where the manifest lists the static node's allowed fields; the attach-then-grant triggered shape (Celestial Armor, Silver Shroud Costume) and the group pump (Nagao) need their manifest declaration (`triggerShapes`/implemented-effects), so a compiler reading only the manifest can emit them. Also Nagao's smoke ("DrawUntilHas(grizzly)").
- **C1** `contract/oracle/ManifestOracle.cs.txt`: a case for field type `ability` (`grantAbility`).
- Gate: engine CI runs `check-card` on one compiled card of each batch shape (as R-5(b) does for the deck cards), so a smoke defect fails the engine's own CI next time.
