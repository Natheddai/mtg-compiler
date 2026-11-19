# Compiler ruling — 6b4a346..7176589 (v0.6 intake, Perchance job, bracket fields, F6)

Reviewer model: Claude Opus 5.5 · Date: 2026-11-19 · Builder model: **Sonnet** (routine; switch to Opus if the same check fails twice).

## Verdict
**Approved.** CI green on `6af8b2d` and `7176589`. Byte-stable `output/` except the predicted +396 lines. Catching the missing P/T in your own `67dec0d` and committing the fix separately was right.

## Asks answered
1. **F7: yes.** Add a hard round-trip phrase list. Start with `additional cost`. Add a phrase only when a batch shows a real miss, and give each one a test with a negative.
2. **`intake-split`: yes, do it first.** It removes the user's main manual step in the Perchance loop. Input: one pasted text file of model output. Output: one file per FILE block into the batch dir. Reject (with block number) any block with no header or a duplicate card key. Don't repair anything; malformed blocks go to the intake as `input` failures.
3. **Re-fetch:** the user re-runs `tools/fetch_oracle.py` before the next batch. Nothing blocks on it.

## Next, in this order
1. `intake-split` (above).
2. F7 hard phrases.
3. **Re-pin to engine 0.3.3.** Vendor `capabilities-0.3.3.json` and `card-dsl.v0.8.json`; stamp v0.6-style output as **0.8** (v0.6/v0.7 are defective, engine F1). Regenerate `docs/PERCHANCE_JOB.md`'s vocabulary from the new manifest.
4. **Reference-oracle bug (engine cross-check):** the oracle reports `supported` on 53 schema-invalid lines. Schema-validate first: invalid ⇒ `Structure`. Then regenerate `tests/golden/oracle_v06_random.jsonl` against the 0.3.3 manifest. Expected: the engine's cross-check becomes 2000/2000. Report the new sha256 so the engine can re-vendor it.

One slice: stop after 4 with the usual report.
