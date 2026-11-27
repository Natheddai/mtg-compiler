# Corpus blocker templates

209 unparseable cards, 346 distinct sentence templates; top 40 by distinct cards. A card counts once per template. `only` = cards for which this is the only remaining template (a lower bound on what fixing it unlocks; a card may also hit an engine or validation check afterwards).

Template: card name -> CARDNAME, digits -> N, mana symbols -> {M} ({T}, {Q}, {X} kept), lower-cased, reminder text dropped. Class: parser = schema has the node, only a pattern is missing; schema = no DSL node (C2); engine = node exists, engine rejects; ? = not verified.

| # | template | cards | only | decks | construct | class | example |
|---|---|---|---|---|---|---|---|
| 1 | `equip {M}` | 43 | 0 | 3 | unmatched_text | schema | Argentum Armor: Equip {6}. |
| 2 | `equipped creature gets +N/+N` | 10 | 0 | 1 | unmatched_text | schema | Argentum Armor: Equipped creature gets +6/+6. |
| 3 | `storied` | 6 | 0 | 1 | unmatched_text | ? | Balin, Loremaster: Storied. |
| 4 | `this land enters tapped` | 5 | 0 | 1 | unmatched_text | schema | Gruul Turf: This land enters tapped. |
| 5 | `{T}: add {M} or {M}` | 5 | 0 | 2 | unmatched_text | schema | Clifftop Retreat: {T}: Add {R} or {W}. |
| 6 | `as an additional cost to cast this spell, discard a card` | 4 | 2 | 1 | cost_discard | schema | Big Score: As an additional cost to cast this spell, discard a card. |
| 7 | `{T}: add one mana of any color` | 4 | 0 | 1 | unmatched_text | schema | Dragon's Hoard: {T}: Add one mana of any color. |
| 8 | `{T}: add one mana of any color in your commander's color identity` | 4 | 2 | 2 | unmatched_text | schema | Arcane Signet: {T}: Add one mana of any color in your commander's color identity. |
| 9 | `{T}: add {M}{M}` | 4 | 1 | 3 | unmatched_text | ? | Fíli and Kíli, Joyous: {T}: Add {R}{R}. |
| 10 | `equip legendary creature {M}` | 3 | 0 | 2 | unmatched_text | schema | Blackblade Reforged: Equip legendary creature {3}. |
| 11 | `activate only as a sorcery` | 2 | 0 | 2 | unmatched_text | schema | The Lonely Mountain: Activate only as a sorcery. |
| 12 | `choose one —` | 2 | 0 | 1 | modal_modes | parser | Return to Nature: Choose one —. |
| 13 | `destroy target permanent` | 2 | 0 | 2 | unmatched_text | schema | Beast Within: Destroy target permanent. |
| 14 | `dragon spells you cast cost {M} less to cast` | 2 | 2 | 1 | unmatched_text | schema | Dragonlord's Servant: Dragon spells you cast cost {1} less to cast. |
| 15 | `enchant creature` | 2 | 0 | 1 | keyword_enchant | schema | Ethereal Armor: Enchant creature. |
| 16 | `equipped creature gets +N/+N and has trample and lifelink` | 2 | 0 | 2 | unmatched_text | schema | Loxodon Warhammer: Equipped creature gets +3/+0 and has trample and lifelink. |
| 17 | `equipped creature gets +N/+N and has vigilance` | 2 | 0 | 2 | unmatched_text | schema | Excalibur, Sword of Eden: Equipped creature gets +10/+0 and has vigilance. |
| 18 | `equipped creature has double strike` | 2 | 0 | 2 | unmatched_text | schema | Fireshrieker: Equipped creature has double strike. |
| 19 | `equipped creature has indestructible` | 2 | 0 | 3 | unmatched_text | schema | Darksteel Plate: Equipped creature has indestructible. |
| 20 | `if you don't, this land enters tapped` | 2 | 0 | 2 | unmatched_text | schema | Furycalm Snarl: If you don't, this land enters tapped. |
| 21 | `other dwarves you control get +N/+N` | 2 | 0 | 1 | variable_x | schema | Depala, Pilot Exemplar: Other Dwarves you control get +1/+1. |
| 22 | `scry N` | 2 | 0 | 1 | keyword_protection | schema | Gods Willing: Scry 1. |
| 23 | `that token gains haste` | 2 | 0 | 2 | unmatched_text | schema | Cadric, Soul Kindler: That token gains haste. |
| 24 | `this ability triggers only once each turn` | 2 | 0 | 1 | cost_sacrifice | schema | Glóin, Dwarf Emissary: This ability triggers only once each turn. |
| 25 | `this land enters tapped unless you control two or more basic lands` | 2 | 2 | 2 | unmatched_text | schema | Cinder Glade: This land enters tapped unless you control two or more basic lands. |
| 26 | `this land enters tapped unless you have two or more opponents` | 2 | 0 | 2 | unmatched_text | schema | Spectator Seating: This land enters tapped unless you have two or more opponents. |
| 27 | `until end of turn, you don't lose this mana as steps and phases end` | 2 | 0 | 1 | unmatched_text | schema | Klauth, Unrivaled Ancient: Until end of turn, you don't lose this mana as steps and phases end. |
| 28 | `when this equipment enters, attach it to target creature you control` | 2 | 0 | 1 | unmatched_text | schema | Celestial Armor: When this Equipment enters, attach it to target creature you control. |
| 29 | `you may choose new targets for the copy` | 2 | 0 | 2 | unmatched_text | ? | Strionic Resonator: You may choose new targets for the copy. |
| 30 | `{M}: this creature gets +N/+N until end of turn` | 2 | 0 | 1 | unmatched_text | schema | Scourge of Valkas: {R}: This creature gets +1/+0 until end of turn. |
| 31 | `{M}{M}, {T}, sacrifice this land: draw a card` | 2 | 0 | 1 | unmatched_text | schema | The Autonomous Furnace: {1}{R}, {T}, Sacrifice this land: Draw a card. |
| 32 | `CARDNAME deals N damage to target creature you control` | 1 | 0 | 1 | unmatched_text | ? | Rile: ~ deals 1 damage to target creature you control. |
| 33 | `CARDNAME deals x damage to each creature without flying and each planeswalker` | 1 | 1 | 1 | variable_x | ? | Magmaquake: ~ deals X damage to each creature without flying and each planeswalker. |
| 34 | `CARDNAME deals x damage to each creature, where x is the number of creatures on the battlefield` | 1 | 1 | 1 | variable_x | ? | Chain Reaction: ~ deals X damage to each creature, where X is the number of creatures on the ba… |
| 35 | `N+ \| you may choose new targets for that spell or ability` | 1 | 0 | 1 | unmatched_text | ? | Wyll's Reversal: 15+ \| You may choose new targets for that spell or ability. |
| 36 | `N—N \| put a component counter on this artifact` | 1 | 0 | 1 | unmatched_text | ? | Component Pouch: 1—9 \| Put a component counter on this artifact. |
| 37 | `N—N \| put two component counters on this artifact` | 1 | 0 | 1 | unmatched_text | ? | Component Pouch: 10—20 \| Put two component counters on this artifact. |
| 38 | `N—N \| you may choose new targets for that spell or ability` | 1 | 0 | 1 | unmatched_text | ? | Wyll's Reversal: 1—14 \| You may choose new targets for that spell or ability. |
| 39 | `[layout_prepare] layout 'prepare'` | 1 | 1 | 1 | layout_prepare | ? | Lorehold Archivist // Restore Relic: [layout_prepare] layout 'prepare' (Lorehold Archivist // Restore Relic) |
| 40 | `activate only during the end of combat step` | 1 | 0 | 1 | unmatched_text | ? | Desert: Activate only during the end of combat step. |

## Classification notes

- 1. **schema**: no attach node: activated{costs:[mana],effects:[{node:attach,target:targetCreature}]}; manifest has no attach either, so the engine needs it too
- 2. **schema**: no attach/equip node and staticAbility target has no equipped-creature value (teamTarget lacks it); manifest effectNodes has no attach either. Proposed: activated{costs:[mana], effects:[{node:attach,target:targetCreature}]} plus teamTarget 'equippedCreature'
- 3. **?**: ability word with a persistent player-state ('enduring story') the later sentences test; unclear whether that needs a state node or a condition
- 4. **schema**: no node makes a permanent enter tapped (replacementAbility instead-nodes: skip, moveZone, preventDamage, draw, gainLife, createToken). Proposed: staticAbility/replacement {replaces: enters, instead: {node: enterTapped}}
- 5. **schema**: addMana is one colour x integer amount; a choice needs addMana.colors[] or a chooseOne wrapper
- 6. **schema**: cost enum is tap|mana (discard is reserved, not defined); also no additional-cost slot on spells. Proposed: cost {cost: discard, what: card}
- 7. **schema**: addMana.color is a fixed enum; any-colour needs color:'any' or a choice
- 8. **schema**: needs a colour-identity source on addMana; also needs the commander's identity at runtime
- 9. **?**: parser when both symbols are the same colour ({R}{R}, {C}{C}: addMana colour x amount 2 exists); schema when mixed ({R}{G})
- 10. **schema**: equip with a target restriction: attach node plus a legendary filter on the target (objectTarget has none)
- 11. **schema**: activatedAbility has no timing-restriction field
- 12. **parser**: schema has modalModes; the compiler's own note says option-effect mapping needs per-option patterns (the option sentences are separate templates)
- 13. **schema**: CORRECTED (was parser): destroy+targetPermanent exists for objectTarget, but a spell's cast-time targets (spellTarget) has no targetPermanent and validate rejects targets:none with a targetPermanent effect. Proposed: spellTarget gains 'targetPermanent'
- 14. **schema**: no cost-modification static (staticAbility.static enum has none) and no spell-type filter on targets
- 15. **schema**: no enchant/attach node: keyword_enchant proposed {keyword: enchant, params:{what}}
- 16. **schema**: no attach/equip node and staticAbility target has no equipped-creature value (teamTarget lacks it); manifest effectNodes has no attach either. Proposed: activated{costs:[mana], effects:[{node:attach,target:targetCreature}]} plus teamTarget 'equippedCreature'
- 17. **schema**: no attach/equip node and staticAbility target has no equipped-creature value (teamTarget lacks it); manifest effectNodes has no attach either. Proposed: activated{costs:[mana], effects:[{node:attach,target:targetCreature}]} plus teamTarget 'equippedCreature'
- 18. **schema**: no attach/equip node and staticAbility target has no equipped-creature value (teamTarget lacks it); manifest effectNodes has no attach either. Proposed: activated{costs:[mana], effects:[{node:attach,target:targetCreature}]} plus teamTarget 'equippedCreature'
- 19. **schema**: no attach/equip node and staticAbility target has no equipped-creature value (teamTarget lacks it); manifest effectNodes has no attach either. Proposed: activated{costs:[mana], effects:[{node:attach,target:targetCreature}]} plus teamTarget 'equippedCreature'
- 20. **schema**: second half of a pay-life-or-enter-tapped land: needs payLife cost (reserved) and an enter-tapped node
- 21. **schema**: staticAbility target is a closed enum (otherCreaturesYouControl, ...) with no creature-subtype filter
- 22. **schema**: no scry node in the effect vocabulary
- 23. **schema**: effects have no grant-keyword node (grantKeyword exists only as staticAbility.static) and no reference to the token just created
- 24. **schema**: triggeredAbility has no frequency limit field
- 25. **schema**: condition vocabulary is controls(permanent id) and controlsCommander only; plus no enter-tapped node
- 26. **schema**: no player-count condition; plus no enter-tapped node
- 27. **schema**: no mana-persistence node
- 28. **schema**: needs the attach node (see equip); trigger entersBattlefield exists
- 29. **?**: copySpell has newTargets: choose, but this sentence trails a copy sentence that is not in the corpus top rows; not verified whether pairing them is a pattern or a schema gap
- 30. **schema**: pump exists only as staticAbility.static; activated effects have no pump node
- 31. **schema**: cost enum has no sacrifice (reserved): cost_sacrifice proposed {cost: sacrifice, params:{what}}
