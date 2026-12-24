# MTG card compiler — Start

Offline Python compiler: Scryfall-style oracle text → Card DSL JSON for a separate C# MTG rules engine (a different repo; never read or edit it — write up anything you need from it in your report; the reviewer relays it). Engine files the reviewer places in `Natheddai/mtg-reviewer` `relay/` for you may be read, vendored and run as given, never changed. In mtg-reviewer, read only your own rulings and the relay files addressed to you.

This doc is **Start**: read every session, first, before anything else. It carries no state — no version numbers, no commit hashes, no open items — enforced by the `docs-lint` CI workflow. If a line here would be wrong after the next slice, it doesn't belong here; it belongs in `HANDOFF.md`. The full text of every hard rule below, with its tests, lives in `docs/INVARIANTS.md`.

## Session start
Attach `Natheddai/mtg-compiler` (push) and `Natheddai/mtg-reviewer` (read) with `add_repo` if they are not attached; refused → tell the user which repo, and to check the Claude GitHub App row in claude.ai's GitHub settings. Never work around it. Then, at session start and again after any resume, before reading anything past this doc:
```bash
bash tools/session_start.sh    # one line: heads, State fresh or stale, push dry-run, CI
```
Exit 0 → start your first reply with that line. Anything else → read the line and the script, and report what failed.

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

## Working in this repo
Before you change, run or push anything here, read `docs/WORKING.md`: commands, where everything else is, and how work is done. These bind from the start:
- Never push to `main` or merge your own pull request. Before every push, commit, then run `bash tools/prepush.sh && git push -u origin HEAD:<branch>`.
- Never read or edit the engine repo. Never write to `mtg-reviewer`.
- `HANDOFF.md` is **State**: read it second, every session.
