# Coverage report

Schema: 0.1  Oracle: 2026-11-11
Duplicates dropped: 0

## Overall

- total: 50
- compiled: 28
- compiled-but-engine-unsupported: 9
- failed-validation: 1
- unparseable: 9
- excluded (non-playable): 3

## Per card

- [compiled] Adamant Golem
- [compiled] Anthem Bearer
- [compiled] Ashen Giant
- [compiled] Blood Scribe
- [compiled-but-engine-unsupported] Brazen Borrower — layout 'adventure'/modes not implemented
- [compiled] Cancel
- [compiled] Colossal Dreadmaw
- [compiled-but-engine-unsupported] Cruel Edict Shape — effect node 'loseLife' not implemented (spell effect); round-trip review: missing words/phrases: ['each opponent']; missing numbers: []
- [compiled] Dawn Priest
- [compiled-but-engine-unsupported] Delver of Secrets — layout 'dfc'/modes not implemented
- [unparseable] Demonic Tutor — no pattern covered: Search your library for a card, put that card into your hand, then shuffle.
- [compiled] Divination
- [compiled] Dusk Rogue
- [unparseable] Fierce Guardianship — no pattern covered: If you control a commander, counter target spell.
- [compiled-but-engine-unsupported] Fire // Ice — layout 'split'/modes not implemented
- [unparseable] Fireball — no pattern covered: ~ deals X damage to any target.
- [compiled] First Blade
- [compiled] Flash Spirit
- [compiled] Fleeing Scout
- [compiled] Forest
- [compiled] Frail Mite
- [unparseable] Frost Breath — no pattern covered: Tap up to two target creatures.
- [unparseable] Giant Growth — no pattern covered: Target creature gets +3/+3 until end of turn.
- [compiled] Giant Spider
- [compiled-but-engine-unsupported] Glorious Anthem — static target 'creaturesYouControl' not implemented (Phase 2: otherCreaturesYouControl only)
- [excluded] Goblin Token — excluded layout 'token'
- [compiled] Grizzly Bears
- [compiled-but-engine-unsupported] Healing Salve — layout 'mdfc'/modes not implemented; round-trip review: missing words/phrases: ['choose one']; missing numbers: []
- [compiled-but-engine-unsupported] Howlpack Hunger — effect node 'addCounters' not implemented (spell effect); round-trip review: missing words/phrases: ['counter']; missing numbers: []
- [compiled] Island
- [unparseable] Kicker Elf — no pattern covered: Kicker {2}{G}.
- [compiled-but-engine-unsupported] Lightning Bolt — effect node 'damage' not implemented (spell effect)
- [compiled] Loyal Squire
- [compiled] Mire Imp
- [failed-validation] Morphic Goyf — creature missing integer power/toughness
- [compiled] Mountain
- [compiled] Murder
- [compiled] Omen Heron
- [compiled] Pacifist Wall
- [compiled] Plains
- [excluded] Plains Art Card — excluded layout 'art_series'
- [unparseable] Prey Upon — no pattern covered: Target creature you control fights target creature you don't control.
- [compiled-but-engine-unsupported] Raise the Alarm — effect node 'createToken' not implemented (spell effect)
- [unparseable] Regenerate Shape — no pattern covered: If ~ would die, exile it instead.
- [compiled] Rune Mare
- [unparseable] Sac Outlet — no pattern covered: Sacrifice a creature: You gain 1 life.
- [compiled] Sage Owl
- [compiled] Shroud Elf
- [excluded] Silly Squirrel — excluded set_type 'funny'
- [compiled] Sky Drake

## Missing constructs (top 10)

- effect_tutor: 1 cards (e.g. Demonic Tutor)
- condition_commander: 1 cards (e.g. Fierce Guardianship)
- variable_x: 1 cards (e.g. Fireball)
- effect_tap: 1 cards (e.g. Frost Breath)
- effect_single_pump: 1 cards (e.g. Giant Growth)
- additional_cost_kicker: 1 cards (e.g. Kicker Elf)
- effect_fight: 1 cards (e.g. Prey Upon)
- replacement_effect: 1 cards (e.g. Regenerate Shape)
- cost_sacrifice: 1 cards (e.g. Sac Outlet)

