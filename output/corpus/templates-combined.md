# Combined blocker templates

780 distinct unparseable cards across own, precon; 1259 distinct templates; top 40 by `total`. Columns are distinct cards; a card in two corpora counts once in `total`. Template normalisation and classes as in `output/corpus/<name>/templates.md`; `?` = not classified (no guessed classes).

| # | template | own | precon | total | construct | class | example |
|---|---|---|---|---|---|---|---|
| 1 | `equip {M}` | 43 | 18 | 51 | unmatched_text | schema | Argentum Armor: Equip {6}. |
| 2 | `this land enters tapped` | 5 | 37 | 39 | unmatched_text | schema | Gruul Turf: This land enters tapped. |
| 3 | `{T}: add {M} or {M}` | 5 | 18 | 22 | unmatched_text | schema | Clifftop Retreat: {T}: Add {R} or {W}. |
| 4 | `enchant creature` | 2 | 14 | 16 | keyword_enchant | schema | Ethereal Armor: Enchant creature. |
| 5 | `{T}: add {M}{M}` | 4 | 15 | 16 | unmatched_text | ? | Fíli and Kíli, Joyous: {T}: Add {R}{R}. |
| 6 | `cycling {M}` | 0 | 11 | 11 | unmatched_text | ? | Barren Moor: Cycling {B}. |
| 7 | `equipped creature gets +N/+N` | 10 | 2 | 11 | unmatched_text | schema | Argentum Armor: Equipped creature gets +6/+6. |
| 8 | `{T}: add one mana of any color` | 4 | 8 | 10 | unmatched_text | schema | Dragon's Hoard: {T}: Add one mana of any color. |
| 9 | `choose one —` | 2 | 8 | 9 | modal_modes | parser | Return to Nature: Choose one —. |
| 10 | `this artifact enters tapped` | 0 | 7 | 7 | unmatched_text | ? | Charcoal Diamond: This artifact enters tapped. |
| 11 | `{M}: this creature gets +N/+N until end of turn` | 2 | 7 | 7 | unmatched_text | schema | Scourge of Valkas: {R}: This creature gets +1/+0 until end of turn. |
| 12 | `storied` | 6 | 0 | 6 | unmatched_text | ? | Balin, Loremaster: Storied. |
| 13 | `{M}, {T}: add {M}{M}` | 1 | 6 | 6 | unmatched_text | ? | Mossfire Valley: {1}, {T}: Add {R}{G}. |
| 14 | `if you don't, this land enters tapped` | 2 | 4 | 5 | unmatched_text | schema | Furycalm Snarl: If you don't, this land enters tapped. |
| 15 | `CARDNAME can be your commander` | 0 | 4 | 4 | cost_sacrifice | ? | Daretti, Scrap Savant: ~ can be your commander. |
| 16 | `activate only as a sorcery` | 2 | 3 | 4 | variable_x | schema | The Lonely Mountain: Activate only as a sorcery. |
| 17 | `as an additional cost to cast this spell, discard a card` | 4 | 1 | 4 | cost_discard | schema | Big Score: As an additional cost to cast this spell, discard a card. |
| 18 | `choose an opponent` | 0 | 4 | 4 | unmatched_text | ? | Benevolent Offering: Choose an opponent. |
| 19 | `destroy target artifact` | 1 | 4 | 4 | modal_modes | ? | Return to Nature: Destroy target artifact. |
| 20 | `exile CARDNAME` | 0 | 4 | 4 | effect_tutor | ? | Necromantic Selection: Exile ~. |
| 21 | `if you do, draw a card` | 1 | 3 | 4 | unmatched_text | ? | Giott, King of the Dwarves: If you do, draw a card. |
| 22 | `it can't be regenerated` | 0 | 4 | 4 | unmatched_text | ? | Afterlife: It can't be regenerated. |
| 23 | `this ability triggers only once each turn` | 2 | 2 | 4 | unmatched_text | schema | Glóin, Dwarf Emissary: This ability triggers only once each turn. |
| 24 | `when this land enters, return a land you control to its owner's hand` | 1 | 4 | 4 | unmatched_text | ? | Gruul Turf: When this land enters, return a land you control to its own… |
| 25 | `you may choose new targets for the copy` | 2 | 2 | 4 | unmatched_text | ? | Strionic Resonator: You may choose new targets for the copy. |
| 26 | `{T}: add one mana of any color in your commander's color identity` | 4 | 4 | 4 | unmatched_text | schema | Arcane Signet: {T}: Add one mana of any color in your commander's color id… |
| 27 | `equip legendary creature {M}` | 3 | 1 | 3 | unmatched_text | schema | Blackblade Reforged: Equip legendary creature {3}. |
| 28 | `equip {M}{M}` | 1 | 2 | 3 | unmatched_text | ? | Celestial Armor: Equip {3}{W}. |
| 29 | `evoke {M}{M}` | 0 | 3 | 3 | unmatched_text | ? | Faultgrinder: Evoke {4}{R}. |
| 30 | `kicker {M}` | 0 | 3 | 3 | additional_cost_kicker | ? | Kor Sanctifiers: Kicker {W}. |
| 31 | `kicker {M}{M}` | 0 | 3 | 3 | additional_cost_kicker | ? | Inscription of Abundance: Kicker {2}{G}. |
| 32 | `rebound` | 0 | 3 | 3 | unmatched_text | ? | Consuming Vapors: Rebound. |
| 33 | `retrace` | 0 | 3 | 3 | unmatched_text | ? | Call the Skybreaker: Retrace. |
| 34 | `scry N` | 2 | 1 | 3 | unmatched_text | schema | Gods Willing: Scry 1. |
| 35 | `split second` | 0 | 3 | 3 | unmatched_text | ? | Celestial Crusader: Split second. |
| 36 | `this land enters tapped unless you control two or more basic lands` | 2 | 2 | 3 | unmatched_text | schema | Cinder Glade: This land enters tapped unless you control two or more basi… |
| 37 | `this land enters tapped unless you have two or more opponents` | 2 | 1 | 3 | unmatched_text | schema | Spectator Seating: This land enters tapped unless you have two or more opponen… |
| 38 | `this land enters tapped with two charge counters on it` | 0 | 3 | 3 | unmatched_text | ? | Vivid Crag: This land enters tapped with two charge counters on it. |
| 39 | `until end of turn, you don't lose this mana as steps and phases end` | 2 | 3 | 3 | unmatched_text | schema | Klauth, Unrivaled Ancient: Until end of turn, you don't lose this mana as steps and ph… |
| 40 | `until the end of your next turn, you may play that card` | 1 | 2 | 3 | unmatched_text | ? | Cori Mountain Monastery: Until the end of your next turn, you may play that card. |
