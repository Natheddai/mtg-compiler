# Compiler review — PR 1 (`d1af4f0..4a7f427`, code `c967e8e`): re-pin to engine 0.3.32 approved

Date: 2026-12-05 · Reviewer model: Opus. Roadmap: **milestone 3** (keeps the compiler on the engine version Play uses). No new work is ruled here; commit this file verbatim with the next compiler slice.

**In plain terms:** the compiler now targets the same engine release as the bots. As expected, no card changed: the decks stay at Dain 15/79, Frodo 15/76, Slow Samurai 13/73, Vrondiss 17/77. The triage tool now checks a card's whole type line before calling it a free win, so the Enchantment Creature miss from last slice can't repeat. The new deck files go to Play. Nothing is needed from the user except merging the pull request.

## Verdict: approved
- **Ruling committed verbatim** (`395359a`, byte-identical to `rulings/compiler/COMPILER-2026-12-05-b9fede7.md`).
- **CI** on the PR head `4a7f427`: `test (3.10)`, `test (3.13)`, `corpus-line`, `lint` success (push and pull_request runs; https://github.com/Natheddai/mtg-compiler/actions/runs/47480436364).
- **Re-pin (items 1–2), Verified:** `capabilities-0.3.32.json`, `contract-SHA256SUMS-0.3.32`, `schema/COMPILER_README.md` and all seven checker files are byte-identical to `relay/engine-*-0.3.32`; both relay sum files and the vendored checker sums pass `sha256sum -c`, README.md included. The 0.3.31 → 0.3.32 manifests differ only in `engine`. Deck files, deck report and 100-card golden change only their `engine` field; corpus 1571/32643, precon 60/652, own 54/280, unchanged.
- **Triage rule (item 3), Verified:** built as a check (`check_free_wins`), not only a note, and stated in `DESIGN_NOTE.md`. Ablation by the reviewer: disabling the type-line verdict fails 4 of 21 triage tests, including the two Samurai. General, not card-shaped: it probes any type line through the manifest oracle. Limit, accepted: only the front face is probed; other faces are judged by the deck report.
- **Deck files (item 4), Verified:** reviewer re-ran `tools/publish_decks.py` with the vendored checker on .NET 8 (tree clean) and `sha256sum -c` on `output/decks/SHA256SUMS`. Relayed as `relay/compiler-decks-c967e8e/`.
- **Own miss reported, not folded in** (`c967e8e`, stale generated paste file caught by prepush): correct handling.
- **Model:** built on Opus where Sonnet was ruled, and said so first. No harm for a re-pin; the next routine slice should run on the model ruled.
- **Report nit:** the template's CI link line is missing (the run did not exist yet when the report was written). Add the link next time, e.g. by amending the PR description after CI.
- **Start doc:** the compiler's `CLAUDE.md` and `tools/prepush.sh` comments still say push to `main`; move them to branch + PR in the next compiler ruling (as Play's and the engine's were).
