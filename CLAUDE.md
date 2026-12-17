# MTG card compiler — Start

Offline Python compiler: Scryfall-style oracle text → Card DSL JSON for a separate C# MTG rules engine (a different repo; never read or edit it — write up anything you need from it in your report; the reviewer relays it). Engine files the reviewer places in `Natheddai/mtg-reviewer` `relay/` for you may be read, vendored and run as given, never changed. In mtg-reviewer, read only your own rulings and the relay files addressed to you.

This doc is **Start**: read every session, first, before anything else. It carries no state — no version numbers, no commit hashes, no open items — enforced by the `docs-lint` CI workflow. If a line here would be wrong after the next slice, it doesn't belong here; it belongs in `HANDOFF.md`. The full text of every hard rule below, with its tests, lives in `docs/INVARIANTS.md`.

## Connect-and-verify checklist
Run this at session start, and again after any resume, before reading anything past this doc:
1. **Attach and fetch:** `add_repo` `Natheddai/mtg-compiler` (push) + `Natheddai/mtg-reviewer` (read). `git fetch`. Refused → tell the user which repo, and to check the Claude GitHub App row in claude.ai's GitHub settings. Never work around it.
2. **State freshness:** run `git fetch --depth=50 origin main` first. The anchor is the last commit that touched `HANDOFF.md`: `git log -1 --format=%H origin/main -- HANDOFF.md`. Every commit after it must be docs-only (every file in `git diff --name-only <anchor>..origin/main` is a `*.md` file or under `reports/` or `rulings/`). If the anchor has no parent in the clone (`git rev-parse <anchor>^` fails), fetch deeper before you judge: in a shallow clone the boundary commit looks like it touched every file. Anything else → say State is stale.
3. **Push check:** a dry-run push to the branch you'll actually push to (your working branch, never `main`) — `git push --dry-run origin HEAD:<branch>`.
4. **CI:** on the latest SHA of `main` **and** on the head of any open pull request of yours. CI runs on both `push` and `pull_request`, so a PR head has two runs; both count. Check-runs are created once per `git push`, against that push's final SHA — not against every commit the push contains. If a push lands several commits at once, only the last one gets check-runs; the others show none, which is normal and not evidence CI didn't run on them. `ci.yml` has no path filter, so the `test` job runs on every push, docs-only included — expect `test (<each matrix entry>)` success on that SHA, never "skipped". Check: the `test` job completed with success on every matrix entry, the `corpus-line` job succeeded, and no run on that commit failed. A green `lint` job is not CI evidence on its own, and a red `lint` job is a failure to report. Valid results: success, "not run yet", or the failure — never a bare "ok".
5. **Fallback, only if step 1 or step 3 fails:** the GitHub plugin tools (`mcp__github__*`). Plugin present but erroring = "failed"; absent = "unavailable". Writing through the plugin is a declared fallback only, with `push_files` as **one commit for the whole slice**, never per-file commits. Afterwards, fetch and confirm the remote head equals the commit the plugin returned, **and** `git diff <local commit> origin/main` is empty, so the tested tree is the pushed tree.
6. **First line of the first reply:** the evidence, not "ok" — e.g. `access: anchor <sha> (last HANDOFF.md commit), N docs-only commits since, head <sha>, push dry-run ok to <branch>, CI success on <sha> (M runs), plugin not needed`.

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

## Commands
```bash
# before the first dotnet call in a new session (the checker half needs it):
apt-get update -qq && apt-get install -y -qq dotnet-sdk-10.0 >/dev/null
# if package restore is blocked: dotnet restore --source <empty dir>
python -m pytest | tail -n 1            # all tests, offline; addopts has -q, a second -q hides the summary
python tools/deck_report.py             # the decks: compiler + engine checker -> output/v06/deck-report.*
python tools/blocker_triage.py
python tools/corpus_line.py             # every Commander-legal card -> output/v06/corpus-line.* (a few minutes)
python -m mtg_compiler.cli --help       # intake of external translations
```
There is one compile pipeline. The engine pin is `ENGINE_VERSION` in `mtg_compiler/version.py`; it names the manifest `capabilities-<engine>.json`, and the manifest's `dsl` is the stamp. The checker half needs the .NET 10 runtime. CI runs `pytest` and the byte-stability check (C5) of the deck reports in the `test` job, and the byte-stability check of the corpus line in the `corpus-line` job, on every push; a red run blocks review. A separate `docs-lint` job also runs on every push, but only checks this file and `docs/INVARIANTS.md` (see "Docs lint" below) — it never blocks the other two, and they never block it.

If you pass `--capabilities` to a tool, name a versioned file. There is no unversioned `capabilities.json`.

## Docs lint
A CI workflow (`docs-lint`, `tools/docs_lint.py`) checks two things on every push: this file has no version number and no commit hash outside a line marked `<!-- lint-ok -->` (for the rare legitimate case), and every "Hard rules" one-liner above exactly matches a non-retired heading in `docs/INVARIANTS.md`.

## Where everything else is
- `HANDOFF.md` — **State**: current version, head, current ruling, "this slice touches", open items (`O-n`). Read every session, second. Replaced each slice, not appended.
- `docs/INVARIANTS.md` — **Reference**: full text of C1–C8 and their tests. Read on demand.
- `README.md`, `DESIGN_NOTE.md` — only when the slice touches the pipeline. `DESIGN_NOTE.md` "Recogniser rules": read before changing any recogniser, ranking or oracle code.
- `rulings/` — every ruling this repo has received, committed verbatim. History; never read unless a ruling or `HANDOFF.md` names one.
- `reports/` — one file per finished slice (`<date>-<head>.md`); where finished `HANDOFF.md` items move to. History; never read unless you need a specific one.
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
- Rulings live in `Natheddai/mtg-reviewer` under `rulings/compiler/` (read-only for builders). When your thread is started with a ruling ("new ruling `<file>`"), attach that repo read-only, fetch the file from `main`, and commit it verbatim to `rulings/` here as the slice's first commit. Never write to `mtg-reviewer`.
- Never read or edit the engine repo. If the engine contract is wrong or missing something, write it up in the report; the reviewer relays it.
- Commit messages: `compiler <version>: <change>`.
- **Model:** every ruling names its builder model at the top. Opus only for engine work on replacement, layers, copy, pause/resume, decision types or the DSL schema; Sonnet for everything else. If your session runs on another model than the ruling names, say so in your first reply.
- **State size:** `HANDOFF.md` keeps the byte budgets written in its own headings (at most 10000 bytes in all). What doesn't fit moves whole to `docs/archive/handoff-archive.md` with a one-line pointer, never deleted; a trim is its own commit with no decisions in it. CI (`tools/state-budget/`, vendored from the relay) fails when the file or a section is over budget, an `O-n` vanishes without staying in the file or the archive, or the archive loses a line.
- **Skills:** load only these plugin skills, each when it applies, and no others by default (each costs credit): `superpowers:systematic-debugging` when a test fails or something behaves unexpectedly; `superpowers:verification-before-completion` before calling a slice done or opening a pull request.
