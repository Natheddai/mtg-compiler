# Card DSL v0.1 → v0.2 — full diff + design note (DRAFT, not implemented)

Status: proposal. No engine, schema, or test change implements any of this.
Phase-3 implementation begins only after approval of THIS revised diff.
Stops before implementation, as instructed.

## 0. Record (confirmed 2026-11-12 — the six-vs-five mismatch resolved)

The earlier gap is closed: it was never five answers to six questions — five
were answered and the sixth (Q6) left implicit. Q6 is now explicit, and it is
where the three amendments belong. The full record, restated back:

**The three amendments, verbatim:**

1. destroyAll effect node — `{node: destroyAll, target: eachCreature}`
   (Wrath of God shape).
2. controlsCommander condition — a boolean predicate, no new effect kind
   required.
3. Target vocabulary additions: `targetAny` (creature, player, or planeswalker
   — strictly wider than `targetCreature`; must never alias to it),
   `targetPlayer`, `targetOpponent`.

**The six open questions, answered in full:**

- **Q1** (active-effects list in state vs. recompute-from-log) — approved as
  proposed: a state list that is purely a fold of logged facts, never
  independently mutated.
- **Q2** (`definePT` constants-only in v0.2) — approved: constants only,
  functional CDA deferred to v0.3.
- **Q3** (Blood Moon's ability-removal: bundled or separate node) — bundle it
  into the same effect as `removeKeyword: all`, no new node.
- **Q4** (`copySpell` with or without X support) — defer X-cost spell copies,
  mark unsupported-with-reason.
- **Q5** (new `ReplacementOrderRequest` decision for 616.1) — approved,
  modeled on the existing trigger APNAP pattern.
- **Q6** (additions/removals to the acceptance set) — add `destroyAll`
  (Wrath of God) and `controlsCommander` (Fierce Guardianship) to the
  acceptance set as worked examples alongside Humility, Rest in Peace, and
  the Clone case. No removals.

Everything in §1–§3 below is updated against this record (supersedes the
unamended-draft basis of the previous version).

## 1. Full v0.1 → v0.2 change inventory (all additive → MINOR bump)

Version rule (spec §versioning): MAJOR==0 must hold; every v0.1 file keeps
loading unchanged on a 0.2 engine, and a 0.1 engine marks v0.2 cards
`Supported=false` naming the new node (forward-compatible by construction).
The inventory below has **zero removals and zero narrowings**, so v0.2 ships
as MINOR. A machine `schema-diff old new` run is owed once a `card-dsl.v0.2.json
is drafted from this inventory (proposed as the first implementation step).

### 1a. Continuous-effect nodes (draft §1; `static` values + `duration`)

| # | change | kind |
|---|---|---|
| 1 | `static: pump` shape migrates to `modifyPT {power, toughness deltas, target, duration}` (same meaning; §6 golden: all 40 v0.1 cards reload identically) | rename-with-compat (loader accepts both during migration, emits `modifyPT`) |
| 2 | `setController {player: you/opponent}` — layer 2 | new node |
| 3 | `changeTypes {add/remove types/subtypes}` — layer 4 | new node |
| 4 | `changeColors {colors}` — layer 5 | new node |
| 5 | `grantKeyword {keyword}` — layer 6 | new node |
| 6 | `removeAllAbilities` (blank the full effective ability list — keywords, triggered, activated/mana, static) + `removeKeyword {keyword}` (single-keyword removal) — layer 6 | new node (`removeAllAbilities`); `removeKeyword` retained for narrow effects |
| 7 | `definePT {power, toughness}` constants only — layer 7a (functional CDA deferred to v0.3) | new node |
| 8 | `setPT {power, toughness}` — layer 7b | new node |
| 9 | `modifyPT` (from #1) — layer 7c | new node |
| 10 | one-shot `addCounters` (already wired 0.2.2) participates at layer 7d — no schema change, engine read-path change | engine-only |
| 11 | `target` teams gain: `eachCreature`, `enchantedCreature` (v0.1 has `you`, `otherCreaturesYouControl`, `targetCreature`, …) | vocab addition |
| 12 | `duration` gains teeth: `untilEndOfTurn`, `whileSourceRemains`, `asLongAs (+while)` move from defined-not-implemented to implemented | manifest flip, no shape change |

### 1b. Replacement & prevention (draft §2; new ability kind)

| # | change | kind |
|---|---|---|
| 13 | ability `kind: replacement {replaces {event, scope, fromZone?, toZone?}, instead {...}, duration, while?}` | new ability kind |
| 14 | `replaces.event` ∈ `draw/damage/dies/zoneChange/lifeGain/lifeLoss`; `scope` ∈ `you/each/self` (note: `each` scope is new vs trigger scopes) | new enums |
| 15 | `instead` nodes: `skip`, `moveZone` (reuse, needs `toZone`), `preventDamage {amount, target}`, `draw`/`gainLife` (reuse) | new node (`preventDamage`, `skip`) + reuse |
| 16 | prevention shields: partial-shield remaining amounts tracked in state | state addition (see §2) |
| 17 | 616.1 choice: new `ReplacementOrderRequest` decision; pick logged as `DecisionLoggedEvent`; once-per-event enforcement (engine rejects re-propose loops with a reason) | protocol + engine rule |

### 1c. Copy effects (draft §3; CR 707)

| # | change | kind |
|---|---|---|
| 18 | `copyPermanent {target: targetCreature, except {keywords/types}, plusCounters {kind/count}}` — copiable values = printed name/types/colors/P-T/keywords + other copy effects (707.2); exceptions at copy time, counters at 7d | new node |
| 19 | `copySpell {target: targetSpell, newTargets: choose/same}` — copy onto stack, not "cast" | new node |
| 20 | `copied` first-class fact (source + copiable snapshot + exceptions) | new event (additive) |

### 1d. Durations + events + migration (draft §§4–6)

| # | change | kind |
|---|---|---|
| 21 | duration expiry/retirement as logged events (`continuousExpired/retired`, never silent edits) | new events (additive) |
| 22 | `continuousCreated` fact (carries timestamp) | new event (additive) |
| 23 | `replacementApplied` fact | new event (additive) |
| 24 | retire `StaticAbilities` "anthem" + `GameObject.ExtraPower/ExtraToughness` + `EffectHooks.StaticPump/FullPower/FullToughness` (keep `HasKeyword` query shape; keywords become layer-6 grants) | engine-only removal (internal, not schema) |
| 25 | acceptance cards expressible: Humility, Rest in Peace, Clone (+plusCounters variant), Giant Growth, Blood Moon, Fog-Bank shield — **plus, per Q6: Wrath of God (`destroyAll`, #26) and Fierce Guardianship (`controlsCommander`, #27)** | coverage goal, §3 |

### 1e. Amendments (folded in — all additive → MINOR preserved)

| # | change | kind |
|---|---|---|
| 26 | **destroyAll** `{node: destroyAll, target: eachCreature}` (Wrath of God shape): one-shot effect node destroying every creature (each SBA/spell death flows through the single `movedZone` death-event shape with the resolving stack as cause). Spell-side; no new trigger semantics. | new effect node |
| 27 | **controlsCommander** condition: boolean predicate (`controls` your commander), usable in `while` clauses and intervening-if positions. No new effect kind; evaluates against state like `controls` + permanent id. Worked example: Fierce Guardianship (free if you control your commander). | new condition |
| 28 | **target vocabulary**: `targetAny` (creature, player, or planeswalker — strictly wider than `targetCreature`; the loader implements it as its own targeting class and **never aliases it to `targetCreature`**), `targetPlayer`, `targetOpponent`. These extend `effectTargets` **and `spellTargets`, and that second addition is load-bearing, not optional**: cast-time prompting reads only the loader-derived top-level fields (`NeedsTargets`/`TargetType` from `spell.targets`; `BeginCast` prompts iff `TargetsRequired > 0`, `SubmitTargets` enforces the count, `LegalTargetOptions`/`ValidateTarget` dispatch per effect). The loader never scans the effects list to infer targeting — so a Fireball draft with `spellTargets: "none"` + a `targetAny` effect is a real gap (today it matches no loader arm and loads unsupported-with-reason; without the `spellTargets` addition it would stay broken). Compiler rule: the top-level `targets` value must agree with the effect's target. Engine work: new `TargetType`-string values, `LegalTargetOptions` arms offering `TargetType.Player` options (the enum member exists; zero offering arms exist today — hexproof does not protect players, ward stays permanents-only per `TotalCastCost`), and per-effect validation arms. v0.2 scope note: the engine has no planeswalker kind (`CardKind` is Land/Creature/Instant/Sorcery), so the `targetAny` arm offers battlefield creatures + players; the vocabulary accepts the word and the arm extends when planeswalkers arrive. | vocab addition + loader/engine arms |
| 29 | Q3 corrected: `removeKeyword` is scoped to the `Keywords` vocabulary and cannot reach triggered, activated/mana, or static abilities — exactly what Humility and Blood Moon both need removed. So: **new `removeAllAbilities` node** (layer 6) that blanks the object's full effective ability list on the derived read (see §2 point 3b), instead of repurposing `removeKeyword`. `removeKeyword` keeps single-keyword semantics. | new node (replaces the earlier bundling answer) |
| 30 | Q4 resolution: `copySpell` with X / additional costs loads **unsupported-with-reason** in v0.2 (same for any X-parameterized copy). No schema row for X support. | loader rule, no change |

`EventSchema` stays v2 (all new facts additive) unless a breaking change proves
unavoidable — then v3 + migration note.

## 2. Design note (implementation plan, not implementation)

1. **Timestamps (613.7).** Continuous effects from resolution/ETB take the
   resolving event's `Seq`; simultaneous ETBs use APNAP order. Files never
   carry timestamps; the engine states them like every other Id/order.
2. **Application order.** Per-object, per-layer: dependency first (613.8 — A
   depends on B if applying B changes A's applicability/values, e.g. Humility
   vs Magus of the Moon), else timestamp (613.7); dependency loops → pure
   timestamp (613.8b). `definePT` is 7a, `setPT` 7b, `modifyPT` 7c, counters 7d.
3. **Derived, not cached.** Post-layer characteristics compute from state + log
   on read. State carries the active-effects list
   `ContinuousEffects[{id, sourceObjectId, node, params, timestamp, duration,
   whileCond?}]` — **Q1 resolved: the list is purely a fold of the
   `continuousCreated/retired/expired` facts, never independently mutated** —
   so replay stays engine-free.
3b. **Ability-removal that actually removes (Q3 corrected).** `removeKeyword`
   is scoped to the `Keywords` vocabulary: it can never touch triggered,
   activated/mana, or static abilities. The engine reads all four categories
   off the definition (`HasKeyword` for keywords; `Triggers` for trigger
   detection; `Produces` for mana abilities; `WardCost` for ward), so the v0.2
   derived read replaces every one of those reads with an *effective-ability
   view*: start from the printed box, fold timestamp-ordered layer-6 ops
   (`grantKeyword` adds, `removeKeyword` removes one), and `removeAllAbilities`
   clears the accumulated set — keywords, trigger list, `Produces`→null,
   `WardCost`→null — at its timestamp. Later-timestamp grants still apply
   (dependency first per 613.8, else timestamp).
   **The "same-Seq exemption," restated narrowly.** The objection is sustained:
   layer 4 always fully resolves before layer 6 begins, so *across* effects
   there is no paradox — a later stripper clears a Moon-granted Mountain mana
   ability by plain timestamp order, no exemption involved. The rule does real
   work in exactly one place: **intra-application ties** — a single effect
   application contributing both a layer-6 grant and a layer-6 removal at the
   same Seq (Blood Moon's own application: layer-4 type change makes the
   Mountain-mana ability exist, and its bundled layer-6 `removeAll` would
   otherwise eat it in the same breath). Tiebreak, precisely stated: *within
   one effect application, same-layer grants materialize before that
   application's own removals apply.* It never fires across applications
   (simultaneous ETBs get distinct Seqs via APNAP order) and never protects
   against a later Seq.
   **Second and third real cards needing the same direction.** Blood Moon is
   not alone — the bundling pattern (type change + ability strip + intrinsic
   mana grant in one application) recurs: *Imprisoned in the Moon* ("enchanted
   permanent is a colorless land with '{T}: Add {C}' and loses all other card
   types and abilities") and *Song of the Dryads* ("enchanted permanent is a
   colorless Forest land," losing all other types and abilities — the Forest
   subtype intrinsically grants '{T}: Add {G}'). In each case the application's
   own layer-6 `removeAll` must spare its own application's mana grant while
   clearing everything else — the identical tiebreak, exercised three times
   over, so the rule is stated globally, not as a Moon-only carve-out.
   (A fourth witness, same pattern: *Darksteel Mutation* — enchanted creature
   becomes a 0/1 Insect artifact creature and loses all abilities.)
   **Opposite-order survey: no real card needs grant-then-retract.** The
   superficially similar wordings all resolve to single filtered removals, not
   grant+retract pairs: Blood Sun-style "loses all abilities except mana
   abilities" is one removal op with an intrinsic filter (no grant op exists
   to conflict with), and every printed "loses all abilities and gains X"
   form pairs the removal with a different layer (Turn/Ovinize/Snakeform set
   P/T at 7b; Lignify/Darksteel Mutation the same) or with control (layer 2)
   — none stages a grant and a removal against each other inside layer 6 of
   one application. A card correctly readable only as "grant, then retract
   that same grant" would be self-negating text; none exists. Conclusion: the
   fixed global direction is safe, and **no per-effect ordering flag is
   added** — if such a card is ever printed, that is the trigger for the flag,
   recorded here so the decision is revisit-able.
   **Validation walkthrough, corrected (acceptance re-lock basis; machine proof
   lands with implementation):**
   - *Humility* (`removeAllAbilities` + `setPT` 1/1, indefinite) is
     creatures-only — it has no opinion on a plain Mountain-land, and the
     previous draft's claim that a later Humility clears Moon-granted mana
     was wrong as stated and is withdrawn. The creature proof, both timestamp
     orders, uses Rancor (+2/+0 and trample, 7c + layer-6 grant) on Grizzly
     Bears: Humility *after* Rancor → 1/1 with no abilities (removal wins);
     Rancor cast *after* Humility → 3/1 with trample (later grant + later-7c
     layer win). Trigger removal: Mire Imp under Humility dying triggers
     nothing; Rune Mare's ETB under Humility draws nothing; an Elves-style
     dork's activation fails "has no mana ability"; ward gone.
   - *Blood Moon* (`changeTypes` nonbasic→Mountain at layer 4 +
     `removeAllAbilities` at layer 6, `whileSourceRemains`, one application)
     on Scalding Tarn: layer 4 makes it a Mountain; layer 6 clears its printed
     box (fetch activation — a non-keyword activated ability, the actual
     Q3 target — gone); the Mountain subtype's `{T}: Add {R}` survives via
     the intra-application tiebreak (same Seq, same application). Net:
     exactly `{T}: Add {R}` and nothing else. No real card strips a plain
     land's abilities after the fact, so the later-stripper-on-land direction
     is not claimed; the later-stripper direction is covered by the
     creature pairs above.
4. **One hook.** Replacement/prevention plug into `EffectHooks.Propose`
   (existing pre-event point). `instead.skip` drops the event; exile-instead-of
   -dying reuses the same `movedZone` hook as SBA/spell deaths (so one
   death-event shape survives). Shield amounts live in state, mutated only by
   logged facts. **Q5 resolved: 616.1 choice is a new `ReplacementOrderRequest`
   decision modeled on the existing trigger APNAP pattern; the pick is a
   `DecisionLoggedEvent`, and each replacement id applies to a given event Seq
   at most once (engine-enforced).**
5. **Durations.** `untilEndOfTurn` expires on the cleanup 514.2 event;
   `whileSourceRemains` retires on the source's battlefield-exit event;
   `asLongAs` re-checks its `while` clause (same shape as v0.1 intervening-if:
   `controls` + permanent id) at application.
6. **Copy.** Snapshot copiable values at copy time into the `copied` fact;
   exceptions applied at copy time; counters/P-T interact through layers
   afterward (clone-of-pumped, copy×counters×setPT edges). **Q4 resolved:
   X-cost / additional-cost spell copies are out of scope — the loader marks
   them unsupported-with-reason naming X.** **Q2 resolved: `definePT` takes
   constants only in v0.2; functional CDA (`power = graveyard count`) is a
   v0.3 expression-language item, not a silent extension later.**
7. **Acceptance (Q6 locked).** Rule-cited unit tests (613 + 614 worked examples,
   CR's own layer examples), 8 scripted scenarios (Humility×Rancor timestamp
   pair + Imp-silence, Rest in Peace, clone-of-pumped, Blood Moon on fetchland,
   Giant Growth expiry, Fog shield partial,
   **Wrath of God `destroyAll`, Fierce Guardianship `controlsCommander`**),
   replay-from-log, 1000 fuzz green. All 148 current tests keep passing
   (anthem migration golden: 40/40 v0.1 cards reload identically).

## 3. Stops / holds (all prior holds cleared — one remains)

- [x] The three amendments — received verbatim 2026-11-12, folded into §1e
  (#26–#30) and the acceptance set.
- [x] Q1–Q6 answers — received in full (Q6 explicit at last); resolutions
  folded into §§1–2.
- [ ] **Approval of THIS revised diff.** First implementation step after
  approval: draft `card-dsl.v0.2.json` from §1, run machine `schema-diff
  v0.1 v0.2`, confirm MINOR-only, then implement in the order:
  vocabulary (`destroyAll`/`controlsCommander`/`targetAny`/`targetPlayer`/
  `targetOpponent`) → durations/expiry → layers/derived reads → replacement
  hook → copy → migration/retirement. The Humility/Blood Moon walkthrough
  (§2 point 3b) is the acceptance basis; their machine proof lands with the
  layer implementation, at which point the acceptance set re-locks.
- The three amendments are standalone: `destroyAll` needs only the existing
  `movedZone` death path, `controlsCommander` rides the existing
  condition-evaluation shape, and the new target kinds extend the existing
  `LegalTargetOptions`/`ValidateTarget` arms. None touches layers, the hook,
  or copy — so they land first, and the compiler can validate Wrath of God
  and Fierce Guardianship against a working engine while the layer and copy
  machinery is still in progress. (Cross-cutting interplay — e.g. an
  exile-instead-of-dying replacement applying to `destroyAll` deaths — is
  covered when the hook lands, not a build dependency of the vocabulary.)

## 4. Open questions — RESOLVED (was: all open; six-vs-five mismatch resolved, Q6 was the implicit one)

Kept here verbatim as asked, each with its recorded answer:

- **Q1.** Active-effects list in state (proposed §1) vs recompute-from-log:
  list is replay-friendly (fold of facts) — OK, or recompute every read?
  → **Approved as proposed: state list, purely a fold of logged facts, never
  independently mutated.**
- **Q2.** `definePT` constants-only in v0.2 (functional CDA deferred to v0.3)?
  → **Approved: constants only; functional CDA deferred to v0.3.**
- **Q3.** `changeTypes` removing abilities (Blood Moon's "lose all abilities")
  — model as `removeKeyword: all` bundled in the same effect, or separate node?
  → **Corrected: neither — `removeKeyword` is scoped to the `Keywords`
  vocabulary and cannot remove triggered, activated/mana, or static
  abilities, which is exactly what Humility and Blood Moon both need gone.
  New `removeAllAbilities` node (layer 6) blanking the full effective ability
  list on the derived read (§1a #6, §1e #29, §2 point 3b — walkthrough since
  corrected: Humility is creatures-only with no opinion on plain lands; the
  exemption narrowed to an intra-application tiebreak — now with second/third
  real cards (Imprisoned in the Moon, Song of the Dryads) needing the same
  direction, and an opposite-order survey finding no grant-then-retract card,
  so no per-effect ordering flag). Corrected pairings
  (Rancor timestamps both orders, Imp-silence, Moon-on-fetchland) validate
  under it; machine proof lands with implementation, at which point the
  acceptance set re-locks.**
- **Q4.** Copy of spells with X / additional costs — v0.2 `copySpell` without
  X support (unsupported-with-reason), or include?
  → **Deferred: X-cost copies mark unsupported-with-reason.**
- **Q5.** 616.1 choice UI: new `ReplacementOrderRequest` decision (like
  trigger APNAP) — agreed?
  → **Approved, modeled on the existing trigger APNAP pattern.**
- **Q6.** Acceptance set above + CR 613/614 worked examples as unit tests —
  any additions/removals before I lock the list?
  → **Add `destroyAll` (Wrath of God) and `controlsCommander` (Fierce
  Guardianship) as worked examples alongside Humility, Rest in Peace, and
  Clone. No removals.**
