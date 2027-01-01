# MTG card compiler (Start)

Offline Python compiler: Scryfall-style oracle text → Card DSL JSON for a separate C# rules engine. No versions, commits or open items here (`docs-lint`): those are in `HANDOFF.md`.

## Session start (and after a resume)
1. `add_repo` `Natheddai/mtg-compiler` (push) and `Natheddai/mtg-reviewer` (read). Refused → tell the user which repo, and to check the Claude GitHub App row in claude.ai's GitHub settings. Never work around it.
2. `bash tools/session_start.sh`; its one line opens your first reply. Exit non-zero: report what failed.
3. Read `HANDOFF.md`, your ruling and `rulings/compiler/CHECKLIST.md` (both in `mtg-reviewer` on `main`).

## Hard rules
Each line below is the exact heading of its entry in `docs/INVARIANTS.md` — read the full text and test names there, not here.
- C1 — No network by default.
- C2 — The compiler never extends the schema.
- C3 — Engine support is read only from the vendored manifest.
- C4 — Never guess, never emit partial abilities.
- C5 — Deterministic, byte-stable output.
- C6 — Stamp matches the schema validated against.
- C7 — Draft patterns stay isolated.
- C8 — Each pattern is data with tests.

## Hard limits
- One slice per session, then stop for external review: branch from `origin/main`, pull request against `main`. Never push to `main`, merge your own pull request or rewrite pushed history.
- Before every push: commit, then `bash tools/prepush.sh && git push -u origin HEAD:<branch>`. Never push after it fails. CI is the full gate (both byte-stability checks and the text check).
- Never read or edit the engine repo. Engine files in `mtg-reviewer` `relay/` may be read, vendored and run as given, never changed. A contract gap goes in your report; the reviewer relays it. Never write to `mtg-reviewer`; read only your rulings, the checklist and relay files meant for you.
- The ruling names the builder model (Sonnet unless it says Opus); say if yours differs.
- The repo is public: no personal details.
- Skills: only `superpowers:systematic-debugging` and `superpowers:verification-before-completion`, when they apply.

## Commands
```bash
apt-get update -qq && apt-get install -y -qq dotnet-sdk-10.0 >/dev/null   # the checker needs it (restore blocked: dotnet restore --source <empty dir>)
python -m pytest | tail -n 1       # offline; addopts has -q already
python tools/deck_report.py        # decks -> output/v06/deck-report.*
python tools/blocker_triage.py
python tools/corpus_line.py        # all cards -> output/v06/corpus-line.* and card-status.tsv; about 3 min
python tools/compare_cards.py <saved run or checkout>   # compiler result of all cards, before and after, under a minute; --save FILE first
python tools/play_cards.py         # plays every scripted card on the pinned engine
```
Run tests for what you changed, then run the code before claiming a fix works. Never print full logs.

## Working
- Code: find the module in `docs/CODE_MAP.md` and open that one.
- The engine pin is `ENGINE_VERSION` in `mtg_compiler/version.py`; it names `capabilities-<engine>.json`, whose `dsl` is the stamp. A re-pin vendors only what code or tests read, unchanged, regenerates `output/v06/`, and reports the coverage change per status and every card that changed status, with why.
- Long-tail order: the mechanic bucket that finishes the most cards first, whatever deck they are in (user, 2026-12-31). Rank from the newest `card-status.tsv`; the ruling names the bucket. Only shapes the manifest has; the rest go in the report as engine asks with card counts.
- Commit messages: `compiler <version>: <change>`. The last commit adds `reports/<date>-<head>.md` (result, ruling link at its commit, deviations, findings, skips) and replaces `HANDOFF.md`. Then tell the user: `PR <link>, CI green at <SHA>, report in reports/`. Ask the user only Magic or direction questions.
- `HANDOFF.md` keeps its headings' byte budgets (CI `tools/state-budget/`); overflow moves whole to `docs/archive/handoff-archive.md`, never deleted.

## Read when needed
`docs/INVARIANTS.md` (rule text and tests); `README.md` and `DESIGN_NOTE.md` when the slice touches the pipeline (read "Recogniser rules" before changing a recogniser, ranking or oracle code). Not `rulings/`, `reports/`, `docs/archive/`, `schema/` or `output/v06/corpus-cards.jsonl` unless something names a part.
