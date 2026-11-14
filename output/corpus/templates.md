# Corpus blocker templates

209 unparseable cards, 358 distinct sentence templates; top 40 by distinct cards. A card counts once per template. `only` = cards for which this is the only remaining template (a lower bound on what fixing it unlocks; a card may also hit an engine or validation check afterwards).

Template: card name -> CARDNAME, digits -> N, mana symbols -> {M} ({T}, {Q}, {X} kept), lower-cased, reminder text dropped. Class: parser = schema has the node, only a pattern is missing; schema = no DSL node (C2); engine = node exists, engine rejects; ? = not verified.

| # | template | cards | only | decks | construct | class | example |
|---|---|---|---|---|---|---|---|
| 1 | `equip {M}` | 43 | 0 | 3 | keyword_equip | schema | Argentum Armor: Equip {6}. |
| 2 | `equipped creature gets +N/+N` | 10 | 0 | 1 | keyword_equip | schema | Argentum Armor: Equipped creature gets +6/+6. |
| 3 | `flying` | 7 | 0 | 1 | unmatched_text | parser | Dragonhawk, Fate's Tempest: Flying |
| 4 | `storied` | 6 | 0 | 1 | unmatched_text | ? | Balin, Loremaster: Storied |
| 5 | `this land enters tapped` | 5 | 0 | 1 | unmatched_text | schema | Gruul Turf: This land enters tapped. |
| 6 | `trample` | 5 | 0 | 2 | unmatched_text | parser | Dragonborn Champion: Trample |
| 7 | `{T}: add {M} or {M}` | 5 | 0 | 2 | unmatched_text | schema | Clifftop Retreat: {T}: Add {R} or {W}. |
| 8 | `as an additional cost to cast this spell, discard a card` | 4 | 2 | 1 | cost_discard | schema | Big Score: As an additional cost to cast this spell, discard a card. |
| 9 | `flash` | 4 | 0 | 3 | keyword_equip | parser | Celestial Armor: Flash |
| 10 | `{T}: add one mana of any color` | 4 | 0 | 1 | unmatched_text | schema | Dragon's Hoard: {T}: Add one mana of any color. |
| 11 | `{T}: add one mana of any color in your commander's color identity` | 4 | 2 | 2 | unmatched_text | schema | Arcane Signet: {T}: Add one mana of any color in your commander's color identity. |
| 12 | `{T}: add {M}{M}` | 4 | 1 | 3 | unmatched_text | ? | Fíli and Kíli, Joyous: {T}: Add {R}{R}. |
| 13 | `double strike` | 3 | 0 | 1 | unmatched_text | parser | Gimli of the Glittering Caves: Double strike |
| 14 | `equip legendary creature {M}` | 3 | 0 | 2 | keyword_equip | schema | Blackblade Reforged: Equip legendary creature {3} |
| 15 | `flying, haste` | 3 | 0 | 1 | unmatched_text | parser | Chaos Dragon: Flying, haste |
| 16 | `activate only as a sorcery` | 2 | 0 | 2 | unmatched_text | schema | The Lonely Mountain: Activate only as a sorcery. |
| 17 | `choose one —` | 2 | 0 | 1 | modal_modes | parser | Return to Nature: Choose one —. |
| 18 | `destroy target permanent` | 2 | 0 | 2 | unmatched_text | parser | Beast Within: Destroy target permanent. |
| 19 | `dragon spells you cast cost {M} less to cast` | 2 | 2 | 1 | unmatched_text | schema | Dragonlord's Servant: Dragon spells you cast cost {1} less to cast. |
| 20 | `enchant creature` | 2 | 0 | 1 | keyword_enchant | schema | Ethereal Armor: Enchant creature |
| 21 | `equipped creature gets +N/+N and has trample and lifelink` | 2 | 0 | 2 | keyword_equip | schema | Loxodon Warhammer: Equipped creature gets +3/+0 and has trample and lifelink. |
| 22 | `equipped creature gets +N/+N and has vigilance` | 2 | 0 | 2 | keyword_equip | schema | Excalibur, Sword of Eden: Equipped creature gets +10/+0 and has vigilance. |
| 23 | `equipped creature has double strike` | 2 | 0 | 2 | keyword_equip | schema | Fireshrieker: Equipped creature has double strike. |
| 24 | `equipped creature has indestructible` | 2 | 0 | 3 | keyword_equip | schema | Darksteel Plate: Equipped creature has indestructible. |
| 25 | `exile target creature` | 2 | 0 | 1 | unmatched_text | parser | Path to Exile: Exile target creature. |
| 26 | `flying, trample` | 2 | 0 | 1 | cost_sacrifice | parser | Atarka, World Render: Flying, trample |
| 27 | `haste` | 2 | 0 | 2 | unmatched_text | parser | Anger: Haste |
| 28 | `if you don't, this land enters tapped` | 2 | 0 | 2 | unmatched_text | schema | Furycalm Snarl: If you don't, this land enters tapped. |
| 29 | `indestructible` | 2 | 0 | 3 | keyword_equip | parser | Darksteel Plate: Indestructible |
| 30 | `other dwarves you control get +N/+N` | 2 | 0 | 1 | variable_x | schema | Depala, Pilot Exemplar: Other Dwarves you control get +1/+1. |
| 31 | `scry N` | 2 | 0 | 1 | keyword_protection | schema | Gods Willing: Scry 1. |
| 32 | `that token gains haste` | 2 | 0 | 2 | keyword_equip | schema | Cadric, Soul Kindler: That token gains haste. |
| 33 | `this ability triggers only once each turn` | 2 | 0 | 1 | cost_sacrifice | schema | Glóin, Dwarf Emissary: This ability triggers only once each turn. |
| 34 | `this land enters tapped unless you control two or more basic lands` | 2 | 2 | 2 | unmatched_text | schema | Cinder Glade: This land enters tapped unless you control two or more basic lands. |
| 35 | `this land enters tapped unless you have two or more opponents` | 2 | 0 | 2 | unmatched_text | schema | Spectator Seating: This land enters tapped unless you have two or more opponents. |
| 36 | `until end of turn, you don't lose this mana as steps and phases end` | 2 | 0 | 1 | unmatched_text | schema | Klauth, Unrivaled Ancient: Until end of turn, you don't lose this mana as steps and phases end. |
| 37 | `when this equipment enters, attach it to target creature you control` | 2 | 0 | 1 | keyword_equip | schema | Celestial Armor: When this Equipment enters, attach it to target creature you control. |
| 38 | `you may choose new targets for the copy` | 2 | 0 | 2 | unmatched_text | ? | Strionic Resonator: You may choose new targets for the copy. |
| 39 | `{M}: this creature gets +N/+N until end of turn` | 2 | 0 | 1 | unmatched_text | schema | Scourge of Valkas: {R}: This creature gets +1/+0 until end of turn. |
| 40 | `{M}{M}, {T}, sacrifice this land: draw a card` | 2 | 0 | 1 | unmatched_text | schema | The Autonomous Furnace: {1}{R}, {T}, Sacrifice this land: Draw a card. |

## Classification notes

- 1. **schema**: no attach node: activated{costs:[mana],effects:[{node:attach,target:targetCreature}]}; manifest has no attach either, so the engine needs it too
- 2. **schema**: no attach/equip node and staticAbility target has no equipped-creature value (teamTarget lacks it); manifest effectNodes has no attach either. Proposed: activated{costs:[mana], effects:[{node:attach,target:targetCreature}]} plus teamTarget 'equippedCreature'
- 3. **parser**: keyword is in the 0.2.18 manifest; the line is only blocked because split_sentences does not split on newlines, so 'Flying\n<next paragraph>' is one unrecognised sentence (all 28 keyword-line hits in the corpus are glued this way)
- 4. **?**: ability word with a persistent player-state ('enduring story') the later sentences test; unclear whether that needs a state node or a condition
- 5. **schema**: no node makes a permanent enter tapped (replacementAbility instead-nodes: skip, moveZone, preventDamage, draw, gainLife, createToken). Proposed: staticAbility/replacement {replaces: enters, instead: {node: enterTapped}}
- 6. **parser**: keyword is in the 0.2.18 manifest; the line is only blocked because split_sentences does not split on newlines, so 'Flying\n<next paragraph>' is one unrecognised sentence (all 28 keyword-line hits in the corpus are glued this way)
- 7. **schema**: addMana is one colour x integer amount; a choice needs addMana.colors[] or a chooseOne wrapper
- 8. **schema**: cost enum is tap|mana (discard is reserved, not defined); also no additional-cost slot on spells. Proposed: cost {cost: discard, what: card}
- 9. **parser**: keyword is in the 0.2.18 manifest; the line is only blocked because split_sentences does not split on newlines, so 'Flying\n<next paragraph>' is one unrecognised sentence (all 28 keyword-line hits in the corpus are glued this way)
- 10. **schema**: addMana.color is a fixed enum; any-colour needs color:'any' or a choice
- 11. **schema**: needs a colour-identity source on addMana; also needs the commander's identity at runtime
- 12. **?**: parser when both symbols are the same colour ({R}{R}, {C}{C}: addMana colour x amount 2 exists); schema when mixed ({R}{G})
- 13. **parser**: keyword is in the 0.2.18 manifest; the line is only blocked because split_sentences does not split on newlines, so 'Flying\n<next paragraph>' is one unrecognised sentence (all 28 keyword-line hits in the corpus are glued this way)
- 14. **schema**: equip with a target restriction: attach node plus a legendary filter on the target (objectTarget has none)
- 15. **parser**: keyword is in the 0.2.18 manifest; the line is only blocked because split_sentences does not split on newlines, so 'Flying\n<next paragraph>' is one unrecognised sentence (all 28 keyword-line hits in the corpus are glued this way)
- 16. **schema**: activatedAbility has no timing-restriction field
- 17. **parser**: schema has modalModes; the compiler's own note says option-effect mapping needs per-option patterns (the option sentences are separate templates)
- 18. **parser**: destroy node with objectTarget targetPermanent exists; no pattern for this sentence
- 19. **schema**: no cost-modification static (staticAbility.static enum has none) and no spell-type filter on targets
- 20. **schema**: no enchant/attach node: keyword_enchant proposed {keyword: enchant, params:{what}}
- 21. **schema**: no attach/equip node and staticAbility target has no equipped-creature value (teamTarget lacks it); manifest effectNodes has no attach either. Proposed: activated{costs:[mana], effects:[{node:attach,target:targetCreature}]} plus teamTarget 'equippedCreature'
- 22. **schema**: no attach/equip node and staticAbility target has no equipped-creature value (teamTarget lacks it); manifest effectNodes has no attach either. Proposed: activated{costs:[mana], effects:[{node:attach,target:targetCreature}]} plus teamTarget 'equippedCreature'
- 23. **schema**: no attach/equip node and staticAbility target has no equipped-creature value (teamTarget lacks it); manifest effectNodes has no attach either. Proposed: activated{costs:[mana], effects:[{node:attach,target:targetCreature}]} plus teamTarget 'equippedCreature'
- 24. **schema**: no attach/equip node and staticAbility target has no equipped-creature value (teamTarget lacks it); manifest effectNodes has no attach either. Proposed: activated{costs:[mana], effects:[{node:attach,target:targetCreature}]} plus teamTarget 'equippedCreature'
- 25. **parser**: moveZone with destination exile and objectTarget targetCreature exists; no pattern for this sentence
- 26. **parser**: keyword is in the 0.2.18 manifest; the line is only blocked because split_sentences does not split on newlines, so 'Flying\n<next paragraph>' is one unrecognised sentence (all 28 keyword-line hits in the corpus are glued this way)
- 27. **parser**: keyword is in the 0.2.18 manifest; the line is only blocked because split_sentences does not split on newlines, so 'Flying\n<next paragraph>' is one unrecognised sentence (all 28 keyword-line hits in the corpus are glued this way)
- 28. **schema**: second half of a pay-life-or-enter-tapped land: needs payLife cost (reserved) and an enter-tapped node
- 29. **parser**: keyword is in the 0.2.18 manifest; the line is only blocked because split_sentences does not split on newlines, so 'Flying\n<next paragraph>' is one unrecognised sentence (all 28 keyword-line hits in the corpus are glued this way)
- 30. **schema**: staticAbility target is a closed enum (otherCreaturesYouControl, ...) with no creature-subtype filter
- 31. **schema**: no scry node in the effect vocabulary
- 32. **schema**: effects have no grant-keyword node (grantKeyword exists only as staticAbility.static) and no reference to the token just created
- 33. **schema**: triggeredAbility has no frequency limit field
- 34. **schema**: condition vocabulary is controls(permanent id) and controlsCommander only; plus no enter-tapped node
- 35. **schema**: no player-count condition; plus no enter-tapped node
- 36. **schema**: no mana-persistence node
- 37. **schema**: needs the attach node (see equip); trigger entersBattlefield exists
- 38. **?**: copySpell has newTargets: choose, but this sentence trails a copy sentence that is not in the corpus top rows; not verified whether pairing them is a pattern or a schema gap
- 39. **schema**: pump exists only as staticAbility.static; activated effects have no pump node
- 40. **schema**: cost enum has no sacrifice (reserved): cost_sacrifice proposed {cost: sacrifice, params:{what}}
