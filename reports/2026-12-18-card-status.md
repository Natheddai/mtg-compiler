# C6: `card-status.tsv`, per-card pass/fail list (engine 0.3.46, DSL 0.30; no re-pin)

```
git log -3 --oneline (before the report commit)
b11bf8a compiler 0.30: card-status.tsv, one row per Commander-legal card (C6)
1f5c27e compiler 0.30: ruling C6 card-status list (verbatim)
20000a5 Reviewer approved: compiler batch 5, 10 of 10 cards, re-pin 0.3.46
git status --short: clean (before the report)
```

Ruling `rulings/COMPILER-2026-12-18-card-status-list.md`. Branch `claude/project-thread-icwti5`. Builder: Sonnet 5.5 (as the ruling names).

**Gates:** `CI=1 bash tools/prepush.sh` on the committed code tree (b11bf8a): all steps passed (corpus line run twice, tree unchanged = byte-stable; 2583 passed). Docs lint ok. **CI:** see the pull request's checks (`corpus-line` now also diffs the two new files).

## Lines (unchanged)
Corpus **2998**/32502, precon 110/652, own 139/280. By status: fully-supported 2998, residue 29445, compiler-unsupported 58, checker-fail 1, checker-unsupported 0. Decks unchanged (no deck-file change).

## The file
- `output/v06/card-status.tsv`: **4,569,248 bytes (about 4.4 MiB), 32,503 lines = 32,502 rows + header**. SHA-256 `817f4143c3c5a8d33da574c280ea68672c67223ea5069743fd0bcdd39cfc003f`.
- `output/v06/card-status.header.md` (19 lines): SHA-256 `4f10d1cbd0723ab84e29dd35c3e8ef1a5711d13997211f0369eeca1d05c68472`.
- **Over 4 MB: stopping for the reviewer's answer.** No compression added. Where the bytes are: 12,582 non-passing cards carry one blocker, the rest carry several long residue sentences.
- Written by `tools/corpus_line.py` from the same `status_of` that feeds the corpus line (one pass, never a second one). Rows sorted by UTF-8 byte order. All 280 own-deck cards are inside the 32,502, so no extra rows.

## Choices to check (reviewer)
1. **"Appears in the triage."** `blocker-triage.json` covers only the four own decks' 141 non-passing cards, not the corpus. So the test is: for every own-deck card, its `blockers` equal the triage's phrases for it; and every failing deck card is in the triage. For all other cards, `blockers` is the triage's own function (`blocker_triage.blockers` + `normalize_phrase`: self-reference to ~, mana runs to {M}, numbers to N, lower case), applied corpus-wide.
2. **Blockers of a non-residue failure** use the triage's wording: `no residue: compiler unsupported (<cause>)`, `no residue: checker fail`.
3. A `;` inside a phrase becomes `,` so the join is unambiguous (the file has 16,922 lines containing `;`, nearly all separators). Tabs and line breaks collapse to a space.
4. `decks` includes basic lands (every deck lists them). The four slugs are the file names in `data/decks`.
5. Status vs `deck_report`: **no card disagrees** (a test compares every deck-report card's verdict with its row).

## Ten most common single blockers (builder's own count; 12,582 cards have exactly one)
123 `layout 'split' not implemented (multi-face card)`; 98 `layout 'modal_dfc' ...`; 85 `cycling {M}.`; 67 `layout 'prepare' ...`; 59 `{M}: regenerate ~.`; 40 `when ~ enters, scry N.`; 36 `morph {M}.`; 35 `draw a card.`; 30 `~ deals N damage to you.`; 30 `target creature gets -N/-N until end of turn.`
Note: a card that fails only on a layout is not a phrase; the ranking will want to drop `layout '...'` rows.

## Bugs in verdicts
None found. Nothing folded in.

## Publishing
After the merge the reviewer copies both files to `relay/compiler-card-status-<sha>/` (noted in `HANDOFF.md`); this repo never writes to mtg-reviewer.
