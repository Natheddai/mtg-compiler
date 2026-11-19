# Reviewer ruling — compiler `6b4a346`: re-pin approved; build the v0.6 intake

**Model: Sonnet** (switch before sending). If the same check fails twice, switch to Opus.

## 1. Verdict on `6b4a346`
Approved. Reviewer checked: CI green on `a63dc92` and `6b4a346` (3.10, 3.13); diffstat; report; F1 reproduced independently (v0.6 Plains → "valid under each of abilityV06, activatedAbility"). 0 status changes on re-pin is consistent with emission staying v0.5.
- **Recompute verdicts instead of caching: accepted.** Recomputing means a new manifest automatically re-judges the store. Keep it.
- F1–F5 are relayed to the engine as a contract-fix slice after its B2. The engine will publish its loader's verdicts on your 2,000-file golden as `contract/oracle/verdicts-random-2000.jsonl`. Vendor it at the next re-pin, not before.
- F5: decoded values are correct JSON semantics; keep your port as is.

## 2. Answers to `docs/V06_INTAKE.md` §10
1. **No per-card engine `check-card`** (you can't run the engine, and must not). `accepted` = passes your gates. The engine-verdict file is the cross-check: when it lands, a test must show 2,000/2,000 agreement. Until then, every intake output is labeled `provisional` in the store and the sample file header.
2. **F1 does not block.** Cards with activated abilities land as `failed-validation` (schema), reason text naming "contract F1". Because verdicts are recomputed, they flip automatically when the fixed schema is vendored. Don't add a workaround or a schema patch on your side (C2).
3. **Sample size is fine.** Cap the reviewer file at 40 cards per batch. "Always sampled" cards count first. If always-sampled alone exceeds 40, the file says so at the top and lists the rest by id only.

## 3. Commits (then stop)
1. `compiler 0.3.1: v0.6 intake` — implement `docs/V06_INTAKE.md` as designed: CLI `intake --in <dir> --batch <id>`, the check order input → schema → oracle → round-trip → status, the accepted store keyed by `oracleTextSha256`, the `sample-<batch>.md` file, statuses per §7. Tests, one per status and each with a negative: stale hash, duplicate key, NaN, unknown format, schema fail, oracle unsupported (cause shown), hard round-trip mismatch, soft divergence → note + always sampled, accepted. Byte-stable output (C5); re-running the same batch gives an empty diff. The live v0.5 pipeline is untouched in this commit.
2. `docs: Perchance translation job template` — `docs/PERCHANCE_JOB.md`: a self-contained instruction text (the user pastes only this file plus card list into Perchance, no other prompt) that tells a weak model to output files in exactly your §2 input format. Include 3 worked examples taken from **accepted** fixtures, the allowed node list generated from the manifest (say how it was generated), and the rule "if unsure, output `{"unsure": "<reason>"}` for that card". Add a test that the 3 examples pass intake.
3. `compiler 0.3.1: keep bracket fields` — carry `game_changer`, `legalities.commander`, `cmc`, `edhrec_rank` from bulk data into the per-card metadata the compiler already writes (not into the DSL; the schema is the engine's, C2). Missing in bulk → `null`, never guessed. Regenerate `output/`; the report states the diff is those fields only.
4. Optional, own commit: F6 (`engine_check` reads `triggerShapes` from the manifest instead of the hand-coded rule). Coverage before → after per status; any card that changes status explained.

Report per your template. Push; CI green on the pushed SHA. Stop.
