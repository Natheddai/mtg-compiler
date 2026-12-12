# Compiler ruling — workflow and test-tool pinning (the user's 2026-12-12 security check)

Date: 2026-12-12 · Builder model: **Sonnet** (T0: CI and dependency pins only; no recogniser, schema, manifest or output change) · Reviewer model: Opus · Roadmap: none (housekeeping the user asked for). Builds from compiler `main` (`a01f63c` or later; engine pin 0.3.37, DSL 0.26). One compiler builder at a time: if batch 3's compiler half has started when this is picked up, this waits and goes after it.

**In plain terms:** a read-only security check of the compiler (2026-12-12) found nothing serious, but its automatic tests use GitHub add-ons by "latest version 4" and install the test tool at "any version 7 or later", so a bad update to either could slip into a run unnoticed. This slice locks each add-on and each Python package to one exact copy, and gives the runs read-only access to the repository. Nothing about the cards or the compiler's output changes. It costs one short Sonnet session. Nothing is needed from you.

## The slice
1. **Actions pinned** in `ci.yml` and `docs-lint.yml`: every `uses:` (`actions/checkout`, `actions/setup-python`, `actions/setup-dotnet`, and any other) to the full commit SHA its tag points at today, with the tag as a comment (`uses: actions/checkout@<40-hex sha> # v4.x.y`). Resolve each from the action's own repository (`gh api repos/actions/<name>/git/ref/tags/<tag>`, following an annotated tag to its commit) and list them in the report; the reviewer re-resolves them. No Dependabot or other automatic updater; later bumps come with a ruling.
2. **`permissions: contents: read`** at the top of both workflows (they only read the repository; say so if any step needs more, and stop).
3. **Every Python package pinned exactly**, the ones installed for them included: `requirements.txt` lists `jsonschema`, `pytest` and every package they pull in at `==` versions, taken from a clean virtual environment on each CI Python version (3.10 and 3.13); where the two need different packages (for example `tomli` or `exceptiongroup` on 3.10 only), use an environment marker (`; python_version < "3.11"`). Keep `jsonschema==4.26.0`; take today's newest `pytest` that passes. `pyproject.toml` stays consistent with it. No new package (C1, and the CLAUDE.md rule on packages).
4. Docs: `HANDOFF.md`, the CHANGELOG entry, and README or CONTRIBUTING only where they describe installing.

## Process and evidence
1. First commit: this ruling and `rulings/COMPILER-2026-12-12-05d35bd-review.md` (the PR 11 review, not yet committed here), verbatim from `mtg-reviewer` `main` `rulings/compiler/`. Branch from `origin/main`; never push to `main`, never merge your own pull request. Commit message `compiler <version>: CI and test-tool pinning` (a patch version).
2. `bash tools/prepush.sh` before every push. CI green on the PR head on every matrix entry, `corpus-line` and `lint`.
3. Report (`reports/<date>-<head>.md`): `git log -3 --oneline` and `git status --short`; PR link and head; the CI line; the SHA list with tags; the final `requirements.txt`; the `pytest` summary line before and after (same passed and skipped counts); `deck_report` and `corpus_line` outputs byte-identical to `main` (C5; say how you checked). Then stop for review.

## Not in this slice
The engine's release check and its workflow pins (the engine card-text ruling carries them); a limit on numbers in card files (reviewer R-11, parked).
