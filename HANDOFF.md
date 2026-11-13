# MTG Everything — Claude Code handoff

Snapshot date: 2026-11-13. Engine 0.2.16 / DSL schema v0.5. Compiler 0.2.13 (pinned to engine 0.2.13 manifest, schema v0.2).

This file is the bridge from the zip-relay era to Claude Code. It records what was independently verified at handoff, what is still open, and how the three roles (Engine builder, Compiler builder, Reviewer) work from here. Put a copy at the root of each repo.

---

## 1. Project layout in Claude Code

| Role | Where it lives | Why |
|---|---|---|
| **Engine builder** | Its own repo + Claude Code session (`mtg-engine`) | C#/.NET 8 toolchain, its own `docs/` invariant set, `dotnet run` test harness. |
| **Compiler builder** | Its own repo + Claude Code session (`mtg-compiler`) | Python toolchain, pytest, different doc set. Consumes the engine only through the published contract pack. |
| **Reviewer** | Separate chat, not inside either repo session | Independent verification is the whole value. A reviewer that shares the builder's context grades its own work. |

Do **not** merge Engine and Compiler into one session. The only coupling between them is the contract pack (`capabilities.json` + `card-dsl.v0.N.json` + `schema-diff-*.json` + examples). Keeping them apart forces that contract to stay explicit, which is what has kept the compiler honest about engine support so far.

If the Claude Code "project" you created can hold multiple repos, it is fine for both repos to sit under it, as long as each builder runs in its own session with its own `CLAUDE.md`.

**Reviewer recommendation:** a separate claude.ai Project for the reviewer is worth having, with `HANDOFF.md`, `docs/INVARIANTS.md`, `docs/DECISIONS.md`, and `CONTRIBUTING.md` attached as project knowledge. The previous reviewer chat ran out of context once. A project lets each fresh reviewer chat start already knowing the invariants and history, without re-deriving them.

### Contract flow (replaces zip relays)

```
mtg-engine  ──(release tag)──▶  contract/  (capabilities.json, card-dsl.v0.N.json,
                                          schema-diff-*.json, examples/, cards.json)
                                     │
mtg-compiler ◀──(vendored copy, pinned by engine version)──┘
```

Engine publishes the contract pack per release (today: `scratch/zip-0.2.16/`). Compiler vendors a copy and records which engine version it pins in `version.py`. Compiler never edits the schema. Engine never reads compiler code.

---

## 2. Verification record at handoff

All checks below were done by extracting the actual bundles and reading the files. None were taken from builder prose.

### Engine — `mtg-everything-0.2.16.zip` (132 entries)

| Claim | Checked | Result |
|---|---|---|
| 51 `.cs` files | `find` | ✅ 15 engine + 36 tests |
| Schemas v0.1–v0.5 present | `ls src/schema` | ✅ |
| v0.4→v0.5 is a gated MINOR bump | `schema-diff-v04-v05-0.2.16.json` | ✅ `requiredBump: minor`, `actualBump: minor`, 0 breaking, `versionOk: true` |
| Contract pack matches source | `cmp` | ✅ `capabilities.json` and `card-dsl.v0.5.json` in the pack are byte-identical to the live copies |
| 327/327 non-fuzz | `suite_0.2.16.txt` | ✅ log says `327 passed, 0 failed` |
| 1000/1000 fuzz | 10 chunk logs | ✅ seeds 0–999 all `ok` |
| `insteadNodes` gains the cross-kind nodes | manifest | ✅ `skip, moveZone, preventDamage, draw, gainLife, createToken` |
| 18 invariant tests, I1–I18 | `InvariantTests.cs` | ✅ all 18 present, named by item number |
| Exclusion set threaded on every resume shape (the shape fix from the walkthrough) | `Engine.cs:174–185` | ✅ `MoveResume` and `DamageResume` now carry `excluded`/`depth`. Before this they staged `Empty`. |
| Exclusion is one kind-independent id set | `Effects.cs` `ChainExcluded` + `Test_CrossKind_ExclusionThreadedAcrossKinds` | ✅ |
| Token edge is a sink (never routed through `AppendReplaced`) | `RunEmission` `createToken` arm → `CreateTokens` | ✅ |
| Token controller ≠ drawer (Hullbreacher) | emission sites pass the entry `controller`; `Test_CrossKind_DrawToTokenLive` asserts `ControllerIndex == 0` when the opponent draws | ✅ |
| Rule answer: emitting edges read the already-reduced amount (616.1c) | `Effects.cs` damage arm: `if (dd.Amount <= 0) break;` before emitting | ✅ the reduced remainder gates the emission and the count stays fixed. Pinned by `Test_CrossKind_PreventVsEmitBothOrders`. |
| Loader is a closed pairing table | `Dsl.cs` ~984–1035 | ✅ unlisted pairs are named rejections (15-case reject matrix test) |

**Could not do here:** run `dotnet` myself, because the sandbox can't reach the .NET SDK host. The 327/1000 figures come from the builder's logs, which are consistent with the source. **The first action in the Engine Claude Code session is to run the full suite locally (see §4).**

### Compiler — `mtg-compiler-0.2.13.zip`

| Claim | Checked | Result |
|---|---|---|
| Test suite green | ran `pytest` myself | ✅ **82 passed** |
| `engine_check.py` hard-coded version floor removed | grep | ✅ no `_engine_at_least` remains, so support is purely manifest-driven |
| Drafts isolated from the live pipeline | `tests/test_drafts.py` isolation test | ✅ |
| Coverage report | `output/report.md` | 66 total: 48 compiled, 4 engine-unsupported, 1 failed-validation, 10 unparseable, 3 excluded |

---

## 3. Open items (carried into Claude Code)

### Engine — small, do first

1. **Token-sink invariant is not in `INVARIANTS.md` and has no test.** DECISIONS (0.2.16) promises "an explicit invariant against future slices routing token creation". Today it exists only as a code comment. Add **I19**: *`TokenCreatedEvent` never routes through `AppendReplaced`/`CandidatesFor`; any slice that routes it must re-prove instead-chain termination.* Pin it with `Test_Inv19_TokenCreationIsAReplacementSink`, for example by asserting `CandidatesFor` returns empty for a `TokenCreatedEvent` even with a draw/damage-replacing entry live, and that the `AppendReplaced` resume switch has no token arm.
2. **`DamageResume` threading has no end-to-end pin.** The fix is visible in code, and the test checks the pure functions. A true pause→resume with a non-empty incoming set on a damage event is unreachable until some edge emits damage (e.g. a future `life→damage`). Record this as a test owed by whichever slice first emits damage. No action now.
3. **Stale docs:** `src/README.md` line 15 still says "runs all 148 tests". The top `CHANGELOG.md` heading is still `[Unreleased] — Changeset 3a` even though 3a shipped. Fix both in a docs-only commit.
4. **`scratch/CURRENT_TASK.md`** is not in the 0.2.16 bundle. In Claude Code, git history plus this file replace it. Either delete the convention from the docs or keep the file at the repo root.

### Engine — deferred slices (need a written walkthrough before any code)

- Infinite shields (no-amount prevention)
- Draw doubling (`mode: double` on draw; currently a named rejection)
- Auras / attachment
- Chosen-target `instead` (`preventDamage` with a chosen target)
- Any edge that **emits damage** (closes item 2 above)

### Compiler — next work

1. **Re-pin to engine 0.2.16.** Vendor `capabilities-0.2.16.json` and `card-dsl.v0.3`–`v0.5.json` from the engine contract pack. Bump `ENGINE_VERSION`. Decide whether the live target stays v0.2 or moves to v0.5. If it moves, the output stamp and goldens change, so do that as its own commit.
2. **Clean up stale manifests.** `capabilities.json` (unversioned) is still the engine 0.2.0 copy. Either delete the unversioned file or make it the current pin, so a bare `--capabilities capabilities.json` can't silently use a 0.2.0 view.
3. **Draft patterns D01a–D05** stay parked until the engine implements their nodes. Promote one only when the manifest lists it, and in the same commit as its goldens.
4. **Process docs gap:** the compiler has no `INVARIANTS.md` or `CONTRIBUTING.md`. A starter set is in its `CLAUDE.md`. Promote it to `docs/INVARIANTS.md` with tests in the first compiler session.

---

## 4. First session in each project

### Engine — paste as the first message

> Read `CLAUDE.md`, `HANDOFF.md`, `docs/INVARIANTS.md`, `docs/ARCHITECTURE.md`, and `CONTRIBUTING.md` first. Then, before changing anything:
> 1. `git init` if needed and commit the 0.2.16 tree as the baseline (`baseline: engine 0.2.16 from zip handoff`).
> 2. Run `dotnet run --project src/MtgEngine.Tests` and the full 1000-seed fuzz. Report exact pass/fail counts. If anything differs from 327/327 + 1000/1000, stop and report. Do not fix anything.
> 3. Run `capabilities` and diff it against `scratch/capabilities-0.2.16.json`. Report any difference.
>
> Then stop and wait. After review, the first change will be HANDOFF §3 items 1 and 3 (I19 token-sink invariant + stale docs), as one guardrails changeset with no game-behaviour change.

### Compiler — paste as the first message

> Read `CLAUDE.md` and `HANDOFF.md` first. Then, before changing anything:
> 1. `git init` if needed and commit the 0.2.13 tree as the baseline.
> 2. Run `python -m pytest`. Report the exact count (expected 82 passed).
> 3. Regenerate `output/` with the README quickstart command and confirm `git diff output/` is empty (byte-stability check).
>
> Then stop and wait. The next task is HANDOFF §3 compiler item 1 (re-pin to engine 0.2.16). Write a short plan first: which files get vendored, whether the live schema target moves, and the expected coverage delta.

---

## 5. Working discipline that carries over unchanged

These rules caught every real bug in this project's history. Claude Code changes the transport, not the rules.

- **Verify artifacts, not reports.** Review is done against `git diff` and test output, never against the builder's summary. Every bug caught so far (the `AppendReplaced` Seq order, the 707.10a cease leak, the manifest drift, the Fireball `any target` aliasing, the stale 0.2.14 bundle) was invisible in the prose.
- **Walkthrough before code** for anything touching commit-path plumbing: replacement/pause-resume, layers, copy, instead-chains, decision staging. Written design first, reviewer go-ahead, then code. No exceptions for "small" changes in these areas.
- **Schema gate:** `schema-diff` says `versionOk: false` ⇒ new version name. Never absorb a change into an existing version (I13).
- **Manifest is generated, never hand-edited** (I12). Compiler support checks read the manifest only, with no hard-coded version floors.
- **One slice, then stop.** Each slice ends with suite + fuzz + docs (CHANGELOG, DECISIONS when architectural, ARCHITECTURE when structural) and a stop for review.
- **Proof tests over assertion:** both-orders tests for any 616.1-relevant change, replay-from-log + `ValidateState` on every new scenario, and ablation tests when a rule is claimed to be load-bearing.

### What changes in Claude Code

- Zip bundles → **git commits/tags**. A "delivery" is a commit range. The reviewer gets `git log --stat` + `git diff <base>..HEAD` + the test-output tail, all pasted, not summarised.
- `scratch/zip-0.2.N/` → a `contract/` folder (or release tag) that the compiler vendors.
- The builder may use subagents inside its own session for exploration. Those are **not** a substitute for the external reviewer. A subagent spawned by the builder still works from the builder's framing.

### How to relay to the reviewer from now on

For each slice, paste into the reviewer chat:
1. The builder's report
2. `git diff --stat <base>..HEAD`
3. The full diff for any file under `Effects.cs`, `Engine.cs`, `ReplacementOrder.cs`, `Dsl.cs`, or `src/schema/` (or attach a `git format-patch` / zip of the tree if large)
4. The last ~20 lines of the suite + fuzz output

If something can't be attached, say so. The reviewer will ask for the files rather than approve from prose.
