# HANDOFF.md archive

Append only: blocks moved out of `HANDOFF.md` whole, never edited or deleted. Each block is headed with the date and the commit it came from.

## 2026-12-17, from 25ce404 — `## Version and head` (full text)

- Engine pin: `0.3.37` (manifest `capabilities-0.3.37.json`; 0.3.37 is card batch 2: trigger events `castSpell`, `becomesTapped`, `becomesTarget` with `by`; trigger fields `alone`, `entered`; selector `attachedBy`, `anyOf`; ref `triggerPlayer`; amount `eventAmount`; damage `source`; triggered `addCounters`; conditions `is` and `controls` `atLeast`; `triggerTargetAny`, `triggerGroups`); DSL stamp `0.26`, the manifest's `dsl`, and the schema `schema/card-dsl.v0.26.json` (C6). The engine accepts DSL v0.1-v0.26. There is one compile path.
- Engine checker, vendored for R-5: `tools/engine-checkcard/`, the `engine-checkcard-0.3.37` pack byte-exact (a .NET 10 build), pinned by `tests/test_engine_checkcard.py` against its own `SHA256SUMS` (the four binaries and `README.md`). Run as `dotnet MtgEngine.Tests.dll check-card <file.json>` (needs the .NET 10 runtime); `mtg_compiler.engine_checkcard.checker_available()` gates every caller, so a missing runtime is a loud CI failure, never a silent local guess (C4, C1). `KNOWN_ENGINE_DISAGREEMENTS` is empty (ruling batch2 item 2); a new entry needs a reviewer ruling.
- Vendored contract files are listed with their hashes in `VENDORED-engine-0.3.37.sha256`; the engine's own hash list is `contract-SHA256SUMS-0.3.37`. `examples-v06/expected.json` is the engine's own verdicts (30/30 agree). All-cards oracle file: `data/oracle/oracle-cards-20261127.jsonl.gz` (relayed, vendored unchanged). `output/v06/corpus-cards.jsonl` is gitignored.
- One-face cards compile only for the layouts in `SINGLE_FACE_LAYOUTS` (`tools/deck_report.py`); Adventure has its own path. Earlier pins and what each added: `reports/`.

- Branch protection: GitHub ruleset on `main` (repos public since 2026-12-10): pull request required, no force-push, no deletion. The emulated `.claude/settings.json` deny rules and `main-guard` CI check were removed.

## 2026-12-17, from 25ce404 — `## Current ruling` (full text)

`rulings/COMPILER-2026-12-12-ci-hardening.md` (workflow and test-tool pinning, the user's 2026-12-12 security check), with the PR 11 approval `rulings/COMPILER-2026-12-12-05d35bd-review.md` (merged as `a01f63c`). Report `reports/2026-12-12-383f8e2.md`, PR from `claude/project-thread-bu2ear`, waiting for review. Every `uses:` in `ci.yml` and `docs-lint.yml` is a full commit SHA with its tag as a comment, both workflows have `permissions: contents: read`, and `requirements.txt` pins every package at `==` (environment markers for the 3.10-only ones); `tests/test_hardening.py` checks the `==` pins. No Dependabot or other updater: a later bump of an action or a package comes with a ruling. Nothing in the compiler or its output changed.

Corpus (distinct cards fully supported, compiler + engine checker): **all Commander-legal 2675/32502 (Un-set ban: 32643 legal - 141), precon 90/652, own 100/280**.
Decks (basics excluded): **Dain 32/79, Frodo 32/76, Slow Samurai 25/73, Vrondiss 26/77** (from `output/v06/deck-report.md`). Every commander of the four decks is supported.
Standing rules: new patterns read general wording; a pattern that fits only one card's exact sentence is said so in the report, with the general form proposed. A search is refused (`search_multiple_battlefield`) only when the pinned manifest declares `v06.searchLimits.maxBattlefieldCards`. Turn-gated prevention (P062) is gated on the manifest's `prevention` table and the replacement tables; every other "prevent all [combat] damage" wording is refused by name (M17). A replacement body keeps the pre-0.6 shape (`_v06ify_targets` skips it). A watcher (P052) is gated on `v06.watcherSource` and `triggerShapes`; a cost modifier (P053) on `costModifiers`, the `costAffected` positions and, for counts and activated abilities, `v06.costModifier`; "you may" on `v06.optionalEffects` and the node's `optional` slot; a triggered attach on `v06.triggerTarget`, a batch 2 trigger (P074) on the trigger event and field tables, `triggerTargetAny` (a chosen target with no shorthand word; a word must be in `triggerShapes[node]`), `triggerGroups` and `counterKindsImplemented`, and the Equipment attaching itself (P064, `trigger_targets.build_attach_self`) on its `implementsAlso`; a spell on target creature (P065, `spell_targets.py`) on its `spellTriples` row; what they cannot say is refused by name, any unread word leaves residue. The self cost modifier travels as the marker `_selfCostModifier` in the abilities list until `pipeline.build_card_dsl` moves it to the card field. Affinity (P063) is the card's `costModifier` with the same count as "for each" (`cost_modifiers._count_selector`); "[Channel — ]<costs>, Discard this card: <effect>" is read as "<costs>: <effect>" and then made `zone hand` with the self discard cost (`patterns._read_from_hand`, `activated_extras.py`); "You gain N life." after an activated ability is its second effect (`patterns._bind_second_effect`). A "This ability costs" sentence is attached to its host ability by `_bind_ability_costs`, and an "If you do" sentence by `_bind_if_you_do` (`DESIGN_NOTE.md`). Which card-type sets load is read only from `v06.cardTypeSets` by `oracle_v06.type_set_refusal` (one function, used by the oracle, `perchance_batch.types_ok` and the ranking helper). Dice are gated in `dice.py`; a roll on a card whose text depends on the result is refused with it by a post-pass at the end of `parse_text` (C4).
Triage: `tools/blocker_triage.py` fails if a claimed free win's type line does not load (`check_free_wins`, ruling b9fede7). Published decks: `python tools/publish_decks.py` (needs the checker; refuses to write without it). A deck file's `list` is the decklist line by line with the deck report's status; `cards` holds only fully supported names, an Adventure card under its front face's name. Re-run it after every re-pin or pattern slice.
Pre-push: `bash tools/prepush.sh`, then push the slice branch and open a PR (needs the .NET 10 runtime, see CLAUDE.md Commands; about 9 minutes with the corpus line).

## 2026-12-18, batch 5 trim — Open items moved whole
- **O-27 — Triage follow-ups, done** (ruling 03b91df): affinity, Channel and the second activated effect are built; the old labels are in line (`multi-effect` 20 cards, `tap-untap` 4). Left: two-effect triggers were not checked for `multi-effect`; Tyvar's Stand, Heroic Intervention, Cloudshift and Eerie Interlude are untagged on purpose (report §4). Slow Samurai's oracle file is built offline by `tools/oracle_from_bulk.py`; `fetch_oracle.py` would rebuild `corpus-oracle.json` for all four decks (network, by the user).
- **O-28 — Side job left over** (report `2026-12-12-d40992e` §7): selector for a land or artifact subtype is `subtypes` alone (declared deviation); Chromatic Star passes the 0.3.38 checker. Read since batch 3: "Activate only if you control/have", spend restrictions and riders, fixed mana combinations. Read since batch 4: "Activate only during the end of combat step", granted mana abilities. Still unread: other "Activate only during/as an instant", three or more mana symbols in one `{A}{B}{C}`.
- **O-29 — Batch 3 left over:** entry choices on tokens (engine O-47, `token_entry_choice`); an "other" entry group of two types (`entry_other`); copies of anything but a permanent (`entry_copy_source`); the engine's `b3-card-*.json` shape files were not in the relay, so the tests' expected shapes are written from COMPILER_README.

## 2026-12-19, batch 6 trim — Open items moved whole
- **O-1 — Engine findings for relay** (report 2026-12-18-batch5): the 0.3.46 checker fails a `dealsDamage` watcher on "a creature you control" (Old Gnawbone: never placed, probe grizzly); a Destroy-first effect list (Destroy + gain life/draw) fails its smoke ("no Destroy resolution in log") though `effectLists` lists it, so P099 reads Exile only; Planeswalker is in selector `types` but not `cardTypes`, so conditions that need one fail; a keyword filter works on `attacks`/`entersBattlefield` only (manifest silent); the C# oracle's list fallback lacks the DeclaredSequence exemption (O-31). `addDamage` has no smoke probe.
- **O-18 — Left over:** about 19 one-turn team-pump instants ("Creatures you control get +N/+M until end of turn") are compiler-unsupported: since 0.3.35 the manifest has a spell `pump`, but only on target creature (`spellTriples`; the group form is `Constraint`, relay to the engine). Left: "gets +N/+M and gains <keyword>", negative pumps, modal spells with the new rows (Go Forth, Professor's Warning: `Unimplemented`), and hybrid/Phyrexian costs (Mutagenic Growth, Double Cleave: `Parameter`). (The two-type cards that waited here are supported since the 0.3.33 re-pin.) Still not loadable: Kindred (not in `cardTypes`), an Artifact Creature token (`createToken` `types` takes one entry), and 205.1a "becomes a [type]" (no node; leave Unimplemented).

## 2026-12-24, C12 trim
- **O-25 — Optional wording, not done:** "you may" in a spell, over more than one effect, in front of a cost ("you may pay {1}. When you do ..."), or as "you may have <self> deal ..." to anything but itself (54 residue lines); "If you do" after a trigger (the engine's O-31) and "If you don't". An ability word in front of an activated ability is not dropped (Boast carries its restriction in reminder text the normaliser removes; Tymora's Invoker's "Sleight of Hand" is a plain label): a later ruling could allow it from a list of the plain labels.

## 2026-12-27 trim (milestone 4): HANDOFF.md as it stood at `298f6de`

Replaced each slice, not appended. Finished items move to `reports/` (this repo's report history is its CHANGELOG).

#### Version and head <!-- budget 600 -->
- Engine pin `0.3.82` (`capabilities-0.3.82.json`); DSL stamp `0.49`, schema `schema/card-dsl.v0.49.json` (C6). One compile path.
- Checker: `tools/engine-checkcard/` (0.3.82 pack), pinned by `tests/test_engine_checkcard.py`; `KNOWN_ENGINE_DISAGREEMENTS`: none.
- Branch protection: ruleset on `main` (PR required, no force-push, no deletion).
- Full text of older heads: archive block "2026-12-17, from 25ce404 — Version and head".

#### Current ruling <!-- budget 900 -->
C18 (`rulings/compiler/COMPILER-2026-12-26-yojimbo-lorehold.md` + `CHECKLIST.md` in `mtg-reviewer`) is built: report `reports/2026-12-26-c18.md`. Long-tail order: `rulings/COMPILER-2026-12-19-long-tail-ordering.md`; card-status list `rulings/COMPILER-2026-12-18-card-status-list.md`; credit rules `rulings/COMPILER-2026-12-17-credit-rules.md` stand. `corpus_line.py` also writes `output/v06/card-status.tsv` (+ `.header.md`). After merge the reviewer copies it and the decks to `relay/`; never write to mtg-reviewer.

Corpus (compiler + engine checker): **all Commander-legal 4522/32502, precon 175/652, own 276/280**.
Decks (basics excluded): **Dain 76/79, Frodo 76/76, Slow Samurai 72/73, Vrondiss 77/77**.
Standing rules, triage, published decks and pre-push: archive block "2026-12-17, from 25ce404 — Current ruling".

#### This slice touches <!-- budget 1200 -->
C18, branch `claude/project-thread-p0yfsa`, PR open for review. New: `mtg_compiler/sagas.py` (P225-P228: chapters, Yojimbo's three effects), `mtg_compiler/prepared.py` (P229-P230: "becomes prepared", the copied card); `deck_report.py` compiles layout `prepare`. CI limits are 35 min (`corpus-line`) and 40 min (`test`); both jobs grow with every slice.

#### Open items <!-- budget 5000 -->
- **O-1 — Engine findings for relay** (report 2026-12-23-c8b): Steel Wrecking Ball fails; Sachi passes at 0.3.69; Seshiro the Anointed and Old Gnawbone pass at 0.3.65; no card is checker-unsupported (`corpus-line.md`).
- **O-2 — Parked drafts D01a-D05** (X, kicker, protection, fight, tap): stay isolated under C7 until the manifest declares the exact capability. No manifest declares variable amounts, so D01a/D01b stay parked specifically.
- **O-4 — Untested:** `fetch_oracle.py` on Windows/macOS (stdlib only, Python 3.10+).
- **O-5 — Faces and modes.** Adventure, `prepare` and transforming double-faced cards (`dfc`) are compiled (a `prepare` card is refused by the missing shape); modal DFCs and other layouts stay refused by layout name.
- **O-18 — Left over:** group pump and keyword spells are read (spell groups, 0.3.49); read: the C11 "Choose one" shapes only; not read: other modal spells (Go Forth, Professor's Warning), hybrid/Phyrexian costs (Mutagenic Growth, Double Cleave), Kindred, an Artifact Creature token, 205.1a "becomes a [type]". Engine leftovers not worked around: Forge Anew (O-54), Flawless Maneuver (E7a). A token in an activated ability is read but the manifest has no such effect (The Lonely Mountain: compiler-unsupported, Slot). Earlier O-18 text: archive block "2026-12-19, batch 6 trim".
- **O-19 — Not done:** `named` filters (card name not passed to the builder), shuffle `none`. Watcher `stats` are read from 0.26 (`watcherSource.fieldsSince`). Still unread: dies/leaves watchers beyond P074's heads.
- **O-20 — Cost modifiers, not done:** "that target ..." on spells, "from your graveyard", "the first ... each turn" (unread); the "can't reduce ... to less than" floor, conditions, coloured reductions (refused by name); a second "This ability costs" sentence on one host (Plate Armor).
- **O-22 — Computed amounts, not done:** pump `+X/+0` amounts, `statOf` of `triggerObject` (read only in P095's reflexive damage), X in a mana cost outside C11's listed shapes, "this way", "its controller gains" ("that much damage" is read in P074 as `eventAmount`). Die results are read only in the listed 0.42 shapes (C10); any other stays refused (`dice_result`).
- **O-26 — Dice:** "roll a six-sided die" with a trigger-object result is read (Strength-Testing Hammer); not read: X dice, "whenever you roll a die", an opponent's roll, Attractions, a roll as a cost, results tables other than the listed counter rows.
- **O-25 — moved whole to `docs/archive/handoff-archive.md`, block "2026-12-24, C12 trim".**

- **O-27, O-28, O-29 — moved whole to `docs/archive/handoff-archive.md`, block "2026-12-18, batch 5 trim".**
- **O-30 — Batch 4 left over:** "target creature blocks it" after a self-trigger head: unread; "or planeswalkers" is read on attack taxes (C14a); elsewhere it still reads as "you". (Torbran, Reaver Cleaver, Dragonborn Champion, Opal-Eye: done in batch 5.)
- **O-31 — Declared approximations (batch 5):** `oracle_v06` keeps the DeclaredSequence exemption in the 0.3.46 list fallback (Celestial Armor, Genji Glove, Silver Shroud Costume pass the real checker); keyword filters on watchers only for `attacks`/`entersBattlefield`; "as long as/unless you control a planeswalker" unread until `cardTypes` has it; "this creature or another X" (not for keyword, stat or `anySubtypes` filters, nor on a `dies` trigger with a power, toughness, keyword or legendary filter: engine ask, ruling E10) is a marker resolved against the card's own types (C4); a card that is the noun, with a filter it passes itself (Loran, "legendary"), keeps the one-selector shape, as the checker cannot drive its targeted trigger, and so misses a nonlegendary copy of itself. Drop each when the manifest says so.
- **O-32 — Engine asks of batch 7** (report 2026-12-19-batch7, ordered by precon then all cards): cycling, evoke, morph, flashback, prowess, crew, regenerate, surveil, exalted, `untap`/`counter` in spell effect lists, `pump`/`grantKeyword` with a chosen target in a trigger, target word land, modes and Auras beyond C11's shapes, multi-face layouts (split 123, modal_dfc 98, flip 19). The reviewer relays.
- **O-33:** Shattered Angel passes at 0.3.65. Spells with a target per sentence (Agony Warp) stay refused.
- **O-34 — Engine ask (C11):** `destroy` and exile on the word `targetArtifactOrEnchantment` are built only for "destroy up to X" (28 cards, compiler-unsupported; Disenchant, Naturalize).
- **O-35 — Checker asks (C12):** the checker fails six non-deck cards with flashback: it casts the spell again with no legal target (Ancient Grudge, Bash to Bits, Ray of Revelation), with too little mana (Fervent Denial), taps a summoning-sick creature for an ability (Omnispell Adept), or offers Orc Sureshot's trigger no opposing creature (603.3d).
- **O-36 — Checker ask (C17):** Battle-Mad Ronin fails 0.3.80, "creature has a blocks trigger but cannot block" (bushido alone passes).
- **O-38** 23 right cards are refused by name (`activated_extras.unoffered_target`), 21 the checker passed and Tawnos's Wand and Whalebone Glider: the engine never offers an activated ability that targets by power, toughness or mana value (`QualityMatches` without `full: true`, up to 0.3.88). When the pin has the repair, delete the refusal and its tests. Closed 2027-01-01: the pin has the repair.
- **O-39** 24 right cards stop at the checker: it casts a noncreature permanent, then looks for its hand ability in the hand (16), can't find what an opponents' group reaches (4), runs out of mana or has no target (4). `reports/2027-01-01-7231faa.md`.

#### Next <!-- budget 1500 -->
1. Reviewer: C18 PR, then relay the decks and card status.

From "Now", moved 2027-01-01:
- `spells with a target per sentence` (Agony Warp) stay refused.

Closed 2027-01-01 (engine 0.3.94, mended in 0.3.92; the refusal is deleted, a script plays the card):
- **O-40** Infernal Scarring is refused by name (`finished_card.granted_farewell`): the engine misses a given "when this creature dies" when its bearer leaves alone (to 0.3.91). Delete the refusal when the pin has the repair.

From "Open items", replaced 2027-01-01 (engine 0.3.96):
- **O-39** 32 right cards stop at the checker: 12 Auras that return to hand or pump their host ("Sequence contains no elements"; names in the newest report), 13 because its board has nothing else to sacrifice, 3 Auras with an ability in the graveyard, 4 group bonuses; names in `reports/2027-01-01-be7b2ae.md`.

From "Now", moved 2027-01-01:
- Clue and Food tokens carry their ability written out (`joined_parts.py`).

From "Open items", replaced 2027-01-01 (engine 0.3.97):
- **O-39** 33 right cards stop at the checker: 12 Auras ("Sequence contains no elements"), 12 for want of something to sacrifice or a card in the graveyard, 9 others; names in the newest report.
- **O-43** (0.3.97) "Zombies you control get +2/+1. Other creatures you control get +1/+1" means other than the Zombies; the engine's `other` is other than the source. `finished_card._others` refuses a group with `other` after an effect on other permanents, whichever reader read it. Exhilarating Elocution, In Oketra's Name.
- **O-44** (0.3.97) `lookTop`'s filter (`looked`) takes types, subtypes and supertypes, no `anyOf`, color or `notTypes`: Boromir, Definitely Not a Turtle, Dragonologist, Frontier Seeker, Skalla Wolf, Staunch Crewmate, Tezzeret's Gatebreaker, Wandering Mind wait. In a spell or an activated ability `lookTop` isn't taken at all (about 12).

From "Open items", replaced 2027-01-01 (engine 0.3.98):
- **O-18** unread: most modal spells,
- **O-37** the checker has no target or event for 5 right cards (Betrayal, Fey Steed, Frostbite Pyromental, Hurly-Burly, Nahiri's Machinations).
- **O-45** (0.3.98) Canoptek Spyder: `anyOf` in a trigger's source. Powerstone Minefield: damage to the trigger's object. Security Detail: `not` in `activateIf`. Gate to Phyrexia: "during your upkeep" in `activateIf`.
