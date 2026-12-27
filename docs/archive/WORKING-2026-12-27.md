# Working in this repo

Moved whole out of `CLAUDE.md`, which every thread of the project loads. Read it before you change, run or push anything here.

## Commands
```bash
# before the first dotnet call in a new session (the checker half needs it):
apt-get update -qq && apt-get install -y -qq dotnet-sdk-10.0 >/dev/null
# if package restore is blocked: dotnet restore --source <empty dir>
python -m pytest | tail -n 1            # all tests, offline; addopts has -q, a second -q hides the summary
python tools/deck_report.py             # the decks: compiler + engine checker -> output/v06/deck-report.*
python tools/blocker_triage.py
python tools/corpus_line.py             # every Commander-legal card -> output/v06/corpus-line.* (a few minutes)
python tools/play_cards.py              # play every scripted card on the pinned engine (tools/card-play/)
python -m mtg_compiler.cli --help       # intake of external translations
```
There is one compile pipeline. The engine pin is `ENGINE_VERSION` in `mtg_compiler/version.py`; it names the manifest `capabilities-<engine>.json`, and the manifest's `dsl` is the stamp. The checker half needs the .NET 10 runtime. CI runs on pull requests and on pushes to `main`: `pytest` and the byte-stability check (C5) of the deck reports in the `test` job, and the byte-stability check and the text check of the corpus line in the `corpus-line` job; a red run blocks review. Builders run the tests of what they changed; CI runs everything. A separate `docs-lint` job runs on the same events, but only checks this file and `docs/INVARIANTS.md` (see "Docs lint" below) — it never blocks the other two, and they never block it.

If you pass `--capabilities` to a tool, name a versioned file. There is no unversioned `capabilities.json`.

## Docs lint
A CI workflow (`docs-lint`, `tools/docs_lint.py`) checks two things: `CLAUDE.md` has no version number and no commit hash outside a line marked `<!-- lint-ok -->` (for the rare legitimate case), and every "Hard rules" one-liner in it exactly matches a non-retired heading in `docs/INVARIANTS.md`.

## Where everything else is
- `HANDOFF.md` — **State**: current version, head, current ruling, "this slice touches", open items (`O-n`). Read every session, second. Replaced each slice, not appended.
- `docs/INVARIANTS.md` — **Reference**: full text of C1–C8 and their tests. Read on demand.
- `README.md`, `DESIGN_NOTE.md` — only when the slice touches the pipeline. `DESIGN_NOTE.md` "Recogniser rules": read before changing any recogniser, ranking or oracle code.
- `rulings/` — older rulings, kept as they were received; new ones are no longer copied here. History; never read unless a ruling or `HANDOFF.md` names one.
- `reports/` — one short record per finished slice (`<date>-<head>.md`): result, deviations, findings, skips; where finished `HANDOFF.md` items move to. History; never read unless you need a specific one.
- `docs/archive/handoff-archive.md` — history moved out of `HANDOFF.md`. Read only when a pointer there names a block.
- Never read `schema/` or `output/v06/corpus-cards.jsonl` (large, not in git) unless the slice needs a specific part.

## How work is done here
- One change per commit set, then stop for external review. Work runs as threads in one claude.ai project: its coordinator starts your thread with a ruling and starts a separate review thread when you open a pull request. The reviewer reads GitHub only: pull requests, commits, CI, `reports/`. The user relays nothing: ask them only Magic or direction questions. Never print full logs; use `| tail -n 5` (`| tail -n 1` for pytest, whose addopts already has `-q`).
- **Branch and pull request:** work on a branch from `origin/main` (the one your session is given), push it, and open a pull request against `main`. Never push to `main` and never merge your own pull request: the reviewer reviews the pull request's head, and the review thread merges it (a merge commit) once its verdict approves and CI is green on the head; the user decides direction and Magic rules, not merges. Fixes asked in review go on the same branch.
- Before every push, commit, then run `bash tools/prepush.sh && git push -u origin HEAD:<branch>`. Never push after it fails.
- Push before reporting. Never force-push `main`; never rewrite pushed history. The last commit of a slice adds its `reports/<date>-<head>.md`. One slice per session.
- After a slice, tell the user: `PR <link>, CI green at <SHA>, report in reports/`.
- When re-pinning to a new engine version: vendor only what code or tests read (manifest, schemas, `COMPILER_README.md`, examples, hash list), each file unchanged, bump `ENGINE_VERSION`, regenerate `output/v06/`, and report the coverage delta (before → after per status) plus any card that changed status and why.
- Run the code before claiming a fix works. Silent Python bugs (e.g. missing commas in adjacent string literals) have slipped past prose review before.
- Rulings live in `Natheddai/mtg-reviewer` under `rulings/compiler/` (read-only for builders). When your thread is started with a ruling ("new ruling `<file>`"), attach that repo read-only and read the file from `main`; don't copy it here, the report links it at its commit. Never write to `mtg-reviewer`.
- Never read or edit the engine repo. If the engine contract is wrong or missing something, write it up in the report; the reviewer relays it.
- `HANDOFF.md` holds only what the next builder needs, nothing that repeats the report.
- Commit messages: `compiler <version>: <change>`.
- **Model:** every ruling names its builder model at the top. Opus only for engine work on replacement, layers, copy, pause/resume, decision types or the DSL schema; Sonnet for everything else. If your session runs on another model than the ruling names, say so in your first reply.
- **State size:** `HANDOFF.md` keeps the byte budgets written in its own headings (at most 10000 bytes in all). What doesn't fit moves whole to `docs/archive/handoff-archive.md` with a one-line pointer, never deleted; a trim is its own commit with no decisions in it. CI (`tools/state-budget/`, vendored from the relay) fails when the file or a section is over budget, an `O-n` vanishes without staying in the file or the archive, or the archive loses a line.
- **Skills:** load only these plugin skills, each when it applies, and no others by default (each costs credit): `superpowers:systematic-debugging` when a test fails or something behaves unexpectedly; `superpowers:verification-before-completion` before calling a slice done or opening a pull request.
