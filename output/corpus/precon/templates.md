# Corpus blocker templates

638 unparseable cards, 1046 distinct sentence templates; top 40 by distinct cards. A card counts once per template. `only` = cards for which this is the only remaining template (a lower bound on what fixing it unlocks; a card may also hit an engine or validation check afterwards).

Template: card name -> CARDNAME, digits -> N, mana symbols -> {M} ({T}, {Q}, {X} kept), lower-cased, reminder text dropped. Class: parser = schema has the node, only a pattern is missing; schema = no DSL node (C2); engine = node exists, engine rejects; ? = not verified.

| # | template | cards | only | decks | construct | class | example |
|---|---|---|---|---|---|---|---|
| 1 | `this land enters tapped` | 37 | 1 | 11 | unmatched_text | schema | Barren Moor: This land enters tapped. |
| 2 | `equip {M}` | 18 | 0 | 9 | unmatched_text | schema | Argentum Armor: Equip {6}. |
| 3 | `{T}: add {M} or {M}` | 18 | 0 | 7 | unmatched_text | schema | Copperline Gorge: {T}: Add {R} or {G}. |
| 4 | `{T}: add {M}{M}` | 15 | 3 | 11 | unmatched_text | ? | Coral Atoll: {T}: Add {C}{U}. |
| 5 | `enchant creature` | 14 | 0 | 6 | keyword_enchant | schema | Bear Umbra: Enchant creature. |
| 6 | `cycling {M}` | 11 | 0 | 7 | unmatched_text | ? | Barren Moor: Cycling {B}. |
| 7 | `choose one —` | 8 | 0 | 6 | modal_modes | parser | Abrade: Choose one —. |
| 8 | `{T}: add one mana of any color` | 8 | 0 | 4 | unmatched_text | schema | Dragon's Hoard: {T}: Add one mana of any color. |
| 9 | `this artifact enters tapped` | 7 | 4 | 5 | unmatched_text | ? | Charcoal Diamond: This artifact enters tapped. |
| 10 | `{M}: this creature gets +N/+N until end of turn` | 7 | 1 | 5 | unmatched_text | schema | Avatar of Fury: {R}: This creature gets +1/+0 until end of turn. |
| 11 | `{M}, {T}: add {M}{M}` | 6 | 6 | 6 | unmatched_text | ? | Gruul Signet: {1}, {T}: Add {R}{G}. |
| 12 | `CARDNAME can be your commander` | 4 | 0 | 4 | cost_sacrifice | ? | Daretti, Scrap Savant: ~ can be your commander. |
| 13 | `choose an opponent` | 4 | 0 | 4 | unmatched_text | ? | Benevolent Offering: Choose an opponent. |
| 14 | `destroy target artifact` | 4 | 0 | 4 | modal_modes | ? | Abrade: Destroy target artifact. |
| 15 | `exile CARDNAME` | 4 | 0 | 3 | effect_tutor | ? | Necromantic Selection: Exile ~. |
| 16 | `if you don't, this land enters tapped` | 4 | 0 | 6 | unmatched_text | schema | Flamekin Village: If you don't, this land enters tapped. |
| 17 | `it can't be regenerated` | 4 | 1 | 4 | unmatched_text | ? | Afterlife: It can't be regenerated. |
| 18 | `when this land enters, return a land you control to its owner's hand` | 4 | 0 | 6 | unmatched_text | ? | Gruul Turf: When this land enters, return a land you control to its owner's hand. |
| 19 | `{T}: add one mana of any color in your commander's color identity` | 4 | 2 | 11 | unmatched_text | schema | Arcane Signet: {T}: Add one mana of any color in your commander's color identity. |
| 20 | `activate only as a sorcery` | 3 | 0 | 3 | variable_x | schema | Grim Hireling: Activate only as a sorcery. |
| 21 | `evoke {M}{M}` | 3 | 0 | 4 | unmatched_text | ? | Faultgrinder: Evoke {4}{R}. |
| 22 | `if you do, draw a card` | 3 | 0 | 3 | unmatched_text | ? | Mentor of the Meek: If you do, draw a card. |
| 23 | `kicker {M}` | 3 | 0 | 3 | additional_cost_kicker | ? | Kor Sanctifiers: Kicker {W}. |
| 24 | `kicker {M}{M}` | 3 | 0 | 3 | additional_cost_kicker | ? | Inscription of Abundance: Kicker {2}{G}. |
| 25 | `rebound` | 3 | 0 | 2 | unmatched_text | ? | Consuming Vapors: Rebound. |
| 26 | `retrace` | 3 | 0 | 3 | unmatched_text | ? | Call the Skybreaker: Retrace. |
| 27 | `split second` | 3 | 0 | 3 | unmatched_text | ? | Celestial Crusader: Split second. |
| 28 | `this land enters tapped with two charge counters on it` | 3 | 0 | 2 | unmatched_text | ? | Vivid Crag: This land enters tapped with two charge counters on it. |
| 29 | `until end of turn, you don't lose this mana as steps and phases end` | 3 | 0 | 2 | unmatched_text | schema | Klauth, Unrivaled Ancient: Until end of turn, you don't lose this mana as steps and phases end. |
| 30 | `until the end of your next turn, you may play those cards` | 3 | 0 | 1 | unmatched_text | ? | Commune with Lava: Until the end of your next turn, you may play those cards. |
| 31 | `you have no maximum hand size` | 3 | 2 | 3 | unmatched_text | ? | Nezahal, Primal Tide: You have no maximum hand size. |
| 32 | `{M}{M}: level N` | 3 | 0 | 3 | unmatched_text | ? | Alchemist's Talent: {1}{R}: Level 2. |
| 33 | `{T}, remove a charge counter from this land: add one mana of any color` | 3 | 0 | 2 | unmatched_text | ? | Vivid Crag: {T}, Remove a charge counter from this land: Add one mana of any color. |
| 34 | `{T}: add {M}{M}{M}` | 3 | 1 | 4 | unmatched_text | ? | Dreamstone Hedron: {T}: Add {C}{C}{C}. |
| 35 | `CARDNAME deals x damage to each creature` | 2 | 1 | 4 | variable_x | ? | Savage Twister: ~ deals X damage to each creature. |
| 36 | `an opponent separates those cards into two piles` | 2 | 0 | 2 | unmatched_text | ? | Fact or Fiction: An opponent separates those cards into two piles. |
| 37 | `ascend` | 2 | 0 | 2 | unmatched_text | ? | Orazca Relic: Ascend. |
| 38 | `cascade` | 2 | 1 | 1 | unmatched_text | ? | Bituminous Blast: Cascade. |
| 39 | `changeling` | 2 | 0 | 2 | keyword_protection | ? | Chameleon Colossus: Changeling. |
| 40 | `choose a creature type` | 2 | 0 | 2 | unmatched_text | ? | Kindred Summons: Choose a creature type. |

## Classification notes

- 1. **schema**: no node makes a permanent enter tapped (replacementAbility instead-nodes: skip, moveZone, preventDamage, draw, gainLife, createToken). Proposed: staticAbility/replacement {replaces: enters, instead: {node: enterTapped}}
- 2. **schema**: no attach node: activated{costs:[mana],effects:[{node:attach,target:targetCreature}]}; manifest has no attach either, so the engine needs it too
- 3. **schema**: addMana is one colour x integer amount; a choice needs addMana.colors[] or a chooseOne wrapper
- 4. **?**: parser when both symbols are the same colour ({R}{R}, {C}{C}: addMana colour x amount 2 exists); schema when mixed ({R}{G})
- 5. **schema**: no enchant/attach node: keyword_enchant proposed {keyword: enchant, params:{what}}
- 7. **parser**: schema has modalModes; the compiler's own note says option-effect mapping needs per-option patterns (the option sentences are separate templates)
- 8. **schema**: addMana.color is a fixed enum; any-colour needs color:'any' or a choice
- 10. **schema**: pump exists only as staticAbility.static; activated effects have no pump node
- 16. **schema**: second half of a pay-life-or-enter-tapped land: needs payLife cost (reserved) and an enter-tapped node
- 19. **schema**: needs a colour-identity source on addMana; also needs the commander's identity at runtime
- 20. **schema**: activatedAbility has no timing-restriction field
- 29. **schema**: no mana-persistence node
