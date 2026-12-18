# Compiler ruling — C6: publish a per-card pass/fail list

Date: 2026-12-18. **Builder model: Sonnet.** **Reviewer model: Sonnet.** No written walkthrough (§10.5). Advances milestone 3 (choosing long-tail batches by what actually finishes cards; Second Opinion's mechanic-buckets ranking, as the user passed it on 2026-12-18: skip what already works). Follows PR 15 (`COMPILER-2026-12-18-78931d3-review.md`). Pin stays engine 0.3.46 / DSL 0.30; no re-pin in this slice.

**In plain terms:** the compiler already knows, for every Commander-legal card, whether it works. This slice writes that down in one file anyone can read, so the ranking of "which phrase finishes the most cards" can leave out cards that already pass, and so a batch's gain is a diff of two files. Note: the reviewer could not read the ranking file itself (`mtg-management` is not attached to this session); the columns below come from the user's message only. If the ranking needs another column, the next ruling adds it.

## Process
1. Fetch this ruling from `mtg-reviewer` `main`; branch from the compiler's `origin/main`; **first commit:** this ruling verbatim in `rulings/`. One pull request; `bash tools/prepush.sh` on the committed tree before each push; never merge your own pull request; check CI once when it finishes.

## The file
`output/v06/card-status.tsv`, written by the same run that writes the corpus line, from the same verdicts (never a second pass that could disagree with it).
- One row per Commander-legal card of the corpus, sorted by card name (byte order), LF line endings, UTF-8, header row, no timestamps, no timings (C5: byte-stable; CI's `corpus-line` job already runs the stability check, extend it to this file).
- Columns, tab-separated: `name`; `status` (exactly the corpus line's names: `fully-supported`, `residue`, `compiler-unsupported`, `checker-fail`, `checker-unsupported`); `pass` (`1` only for `fully-supported`, else `0`); `blockers` (every blocker phrase of the card, `;`-joined, in the triage's own wording and sorted; empty for a passing card); `reason` (for `checker-fail` and `checker-unsupported`, the checker's one-line message; empty otherwise); `decks` (which of `dain`, `frodo`, `slow_samurai`, `vrondiss` list the card, `,`-joined; empty if none).
- A second, small file `output/v06/card-status.header.md` (≤ 20 lines): the engine pin, the DSL stamp, the status counts (must equal the corpus line, a test checks it), and one sentence per column.
- If the TSV is over 4 MB, say so in the report and stop for the reviewer's answer before adding any compression.

## Tests (C8)
Row count equals the corpus size; status counts equal the corpus line; `pass=1` exactly when `status=fully-supported`; every blocker phrase on a `residue` card also appears in the triage; the four deck files' cards all appear with the right `decks` value; byte-stability (two runs, equal bytes). Name any card whose status disagrees with `deck_report`'s verdict for the same card.

## Also in this slice
- Add `card-status.tsv` and its header to the files the report hashes (SHA-256 in the report).
- Publishing: the reviewer copies both files to `relay/compiler-card-status-<sha>/` after the merge, as it does for the decks; say so in `HANDOFF.md`, do not write to `mtg-reviewer`.
- Nothing else: no new patterns, no re-pin. If a bug turns up in the verdicts while the file is written, report it, don't fold in a fix.

## Report
Usual template (`git log -3 --oneline`, `git status --short`, CI links, gates line, corpus line unchanged from 2998 unless a bug is found and reported, deck lines unchanged), plus the file's size, row count, status counts and SHA-256, and the ten most common single blocker phrases among cards with exactly one blocker (an example for the ranking; the builder's own count, labelled as such).
