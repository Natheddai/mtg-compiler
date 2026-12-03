# Design note — the compile pipeline

One pipeline (`tools/deck_report.py::compile_card` then `judge_card`). The deck
report, the corpus line and the blocker triage all go through it.

1. **Normalisation** (`normalize.py`) — substitute `~` for the card name, strip
   reminder text (keyword identity retained), split faces.
2. **Keyword extraction** (`keywords.py`) — keywords, including parameterised
   `ward {2}`, to DSL keyword entries and ward abilities.
3. **Pattern parser** (`patterns.py`) — sentence-level, data-driven patterns,
   version-gated by DSL minor. An unmatched sentence is residue; a recognised
   construct with no shape is a "missing" record with the oracle phrase and a
   proposed node shape. Either one means no card (C4).
4. **Gates** — a card that would compile is still refused if its layout is not one
   the compiler reads (Adventure has its own two-face path; the one-face layouts
   are listed in `SINGLE_FACE_LAYOUTS`), if a permanent would carry a top-level
   spell, or if its land mana cannot be expressed.
5. **Card builder** (`pipeline.build_card_dsl`) — the DSL card object; bare
   target words are then expanded from the manifest's shorthand table.
6. **Manifest check** (`oracle_v06.py`) — schema first, then the engine's
   manifest oracle, judged at the file's stamp. Support is read from the manifest
   only (C3).
7. **Engine checker** (`engine_checkcard.py`) — only for a card the compiler
   calls supported: the engine's own published checker, which loads the card and
   plays a smoke scenario. One card per file, because one load error fails the
   whole file.

There is no model call in the compiler. Translations made outside it arrive as
files and go through the intake checks (`docs/V06_INTAKE.md`).

## Parked drafts

`draft_patterns.py` (with `test_drafts.py`) holds proposals for constructs with no
schema shape and no engine support — tap, fight, kicker, variable X, protection —
as data plus builders, each with a proposed node shape and open questions. A test
proves nothing in the compiler imports it (C7).

## Recogniser rules and blocked-on-purpose lists

Working rules a future slice must obey when touching any recogniser, ranking or oracle-reading code — moved here from `HANDOFF.md` (they were never state; they don't go stale with the next re-pin the way a version number does). Verbatim from the old `HANDOFF.md`, item numbers dropped only.

**Done, for reference:** oracle data (`data/oracle/`), the blocker triage (`output/v06/blocker-triage.md`; the unlock ranking was retired by ruling 563b1c0, because it never called the compiler), the all-cards corpus line (`output/v06/corpus-line.md`).

**Ranking recognisers (0.3.5).** `equip {mana}` and the host statics (`equipped creature gets +N/+N`, `has <kw> [and <kw>]`) are read from the manifest (`abilityKinds.keyword`, `staticNodes.<node>.hostAffected`). Equip variants (`equip Dwarf {1}`, non-mana equip costs) stay blocked (the `equipped creature` triggers are 0.3.8, item 4a). Also read: `sacrifice ~` as an activated cost, and "add one mana of any color" (`orColors`, all five colours). 0.3.6 (ruling f528649): `pay N life` is read from `costsImplemented`/`costs.kinds.payLife`; "this Equipment/Aura" is normalised to `~` by `oracle_clean`; `types_ok` and the ranking read `v06.unimplementedSubtypes` (Aura, Saga, ... blocked on an Enchantment) and require exactly one card type (the oracle's rule; Ancient Den, an Artifact Land, was wrongly counted covered at 0.3.5). Still blocked on purpose: `~ enters tapped` (the engine has no enters-tapped replacement yet, slice C; C3/C4). (`unimplementedSubtypes` moved to `v06` in 0.3.7, as our oracle already read it.)

**Watcher and combat triggers (0.3.7, 0.3.8).** The oracle reads `v06.watcherSource`, `trigger.combat`, `trigger.recipient` (position `damageRecipient`, the only line of oracle code E2 needed; everything else is manifest data). Coverage, ranking and round-trip recognise: "whenever [equipped creature | another|a [nontoken] [legendary] <type or subtype> [you control | an opponent controls] | one or more [other] ... ] dies / enters / leaves / attacks / deals combat damage [to a player | an opponent]", "whenever ~ deals combat damage [to a player | an opponent]" and "whenever ~ enters or attacks" (two abilities; the round-trip pairs the one line with both). Each field is gated on `watcherSource.fields`, its position and its value. Blocked on purpose: `with <keyword>` (no keyword field; named `trigger:watcher keyword`), a recipient that no `damageRecipient` word spells, "one or more <subtype>s" when `mtg_compiler/plurals.py` cannot spell the plural (named `trigger:watcher subtypes plural`), a host that is not dies/attacks/combat damage. Worked example 5 in `PERCHANCE_JOB.md` is a fictional card in `tests/fixtures/oracle_job_watcher.json`.

**Short-name self-references (ruling 2026-11-25).** `substitute_tilde(text, name, legendary)` also replaces the part of a legendary card's name before the comma ("Dwalin"), case-sensitively, not inside double quotes, not as part of a longer word and not before a capitalised word (read as another card's name). A non-legendary comma name stays literal. Not covered: legendary names whose short form has no comma (Dáin Ironfoot, Dáin of the Ancient Halls).

**Subtype plurals (ruling 2026-11-25).** `mtg_compiler/plurals.py`: "+s" where the ending is safe, an explicit `IRREGULAR` list (every key a manifest subtype, each tested), nothing else. The round-trip renders only the table's plural and the batch parser accepts only it ("Dwarfs" is not recognised). A subtype with no plural is the named blocker `trigger:watcher subtypes plural`; add it to `IRREGULAR` with a test, never guess.

**Cost modifiers (0.3.21, ruling fb9e670).** `mtg_compiler/cost_modifiers.py` (P053) reads "<spells> cost {M} more/less to cast" as a `costModifier` ability and "This spell costs {M} more/less to cast" as the card field `costModifier`; the self modifier travels through the abilities list under the marker `_selfCostModifier` and `pipeline.build_card_dsl` moves it to the card (a second one on a card stays residue). Everything is gated on the manifest's `costModifiers` and the `costAffected` positions. "your turn" is the modifier's controller's turn and the manifest's `turn` is the caster's, so it is read only for "spells you cast" and for the card's own spell. Refused by name: the "can't reduce ... to less than" floor, "costs N mana", a coloured reduction, any other condition, a field that is not a `costAffected` field. A sentence with a bare X is claimed first by M01 (`variable_x`), except the one form below.

**Counted and activated cost modifiers (0.3.22, ruling f2076dc).** From DSL 0.17. "for each <permanents>" gives `amount {mana, per}`; "{X} less to cast, where X is the total mana value of <permanents>" gives `{totalManaValue}` and is M01's only exception. The count is a `permanent` selector limited to the manifest's `countFields` at the `effectCount` position, and needs a "you control" / "your opponents control" / "on the battlefield" ending unless it says "attacking"; a `notExpressible` word (historic) is refused by name. "This ability costs {M} less to activate [for each ...]" is the host ability's own `costModifier`. It is read only when its host line holds exactly one activated ability; if the host is residue, the cost sentence is still read and the card stays out whole. "[Equip] abilities you activate [that target ...] cost {M} less to activate" is a static `costModifier` with `appliesTo: activated`. "A spells and B spells" is read as "A and B spells"; a negative pair builds nothing. A card's `colors` comes only from Scryfall's `color_indicator`, on single-face cards.

**Computed amounts (0.3.25, ruling 4e19593).** `mtg_compiler/amounts.py` (P054 spell, P055 self trigger, P056 activated; all `since "0.18"`). It reads "equal to / for each / , where X is" followed by a count of permanents (`parse_permanents` from `cost_modifiers.py`, with "times"), "the greatest power|toughness|mana value among", "the total ...", or "its|this creature's power|toughness" / "that creature's ...". Everything is gated on `v06.amount`: `kinds`, `supportedSince`, `implementedPositions`, `countFields` / `countOf`, `computedSlots`, `computedOwners`, and `statOf.of` (source and target only; `triggerObject` is refused by name). `oracle_v06._amount` is a port of the engine's 0.3.25 `ManifestOracle.cs.txt`. A spell with a statOf source is refused (a spell has no power of its own). "its" is read only as the damage subject of a trigger or activated ability, never in a life or draw clause. Spell targets are gated on `spellTriples`; targeted words are refused for triggers and activated abilities. A pronoun right after a self trigger ("Whenever Dáin attacks, he deals ...") becomes `~` in `normalize.substitute_tilde`, one rule for he / she / it. M01 (variable X) now keeps its exceptions in an `excepts` list: P053's counted-cost form (0.17) and `amounts.X_FORM` (0.18).

**Combat and damage trigger events (0.3.26, ruling 095205a).** `mtg_compiler/events.py` (P057 bushido, P058 self event trigger, P059 watcher; all `since "0.19"`). P057: "Bushido N" -> the keyword with `n`, gated on the manifest's keyword `implemented` list and its `n` field; the engine expands it, so neither the reminder text nor a spelled-out trigger is emitted. P058: "When|Whenever ~ <event> [or <event>]..., <effect>": events `attacks`, `enters [the battlefield]`, `dies`, `leaves the battlefield`, `blocks`, `becomes blocked`, `is dealt damage`; the first is `on`, the rest `orOn` (gated on `trigger.on` / `trigger.orOn` values). The effect is a fixed clause of `watchers`, a computed clause of `amounts`, or "~ gets +N/+M until end of turn" (a pump on `self`, gated on `effectsImplemented` and `triggerShapes.pump`). A single old event (attacks, enters, dies, leaves) is read only with the pump: other patterns and rulings own the rest. P059: "Whenever a|another|an <noun phrase> blocks | becomes blocked | is dealt damage" reuses `watchers.parse_source` / `source_refusal(event=...)`; no "one or more", no `orOn`, no computed amounts (a watcher's "it" is the watched creature, not the card). The pronoun rule of `substitute_tilde` covers every event phrase.

**Tokens, a token's own ability, "sacrifice it" (0.3.27, ruling 28d0a7a).** `mtg_compiler/tokens.py` holds two clause readers, not new patterns: they ride in P058/P059 (a trigger's effect clause, next to the pump) and in P054/P055 (`... for each ...`, via `amounts.build_effect`). "create a|N <P>/<T> [colours] <Subtypes> <types> token[s] [with <keywords>] [with \"<ability>\"] [for each <permanents>]" -> `createToken` (`colors`, `keywords`, `count` as a number or a computed amount, target `you`), gated on `effectsImplemented`, `effectsImplementedSince`, `v06.triggerShapes.createToken`, the slot tables (`types.implemented`, `colors.values`, `keywords.values`, `abilities.since`) and `v06.amount.computedSlots.createToken`. The quoted ability is read by `patterns.parse_text` itself (so it is judged as a card's ability, 111.3) with "this token" as the card word `~`; it must come out as exactly one ability with nothing left, else the whole sentence is unread. "sacrifice ~" / "sacrifice it" -> `sacrifice` on `self`; "it" only after a self trigger. `deals damage` is a self event (`dealsDamage`); it cannot share a trigger with `is dealt damage` (named refusal). The missing-node pattern M07 (a sacrifice cost) has an `excepts` for "When|Whenever ~ <event>, sacrifice ~." from 0.20, otherwise it would claim the sentence first. "you may", X counts, ward, tapped/attacking/attached, copies and predefined tokens stay unread. Ability words (\"Enrage — \") are stripped only by the cost-modifier pattern, so a trigger behind one stays residue.


### Module notes (moved from README)

- `patterns.py`: each pattern is data with tests (C8); a pattern carries the
  first DSL minor it may be emitted at.
- `version.py`: `ENGINE_VERSION` names the vendored manifest, `manifest_dsl()` is
  the stamp the pipeline compiles at, and `schema_version_for` derives a stamp from
  a loaded schema's `$id` (C6).
- `draft_patterns.py`: stays parked under C7.
