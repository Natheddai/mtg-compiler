# engine-checkcard-0.3.38

The MTG engine's card checker (`check-card`), published for the compiler's CI (reviewer item R-5). This folder is a
framework-dependent `dotnet publish -c Release` (`-p:UseAppHost=false -p:DebugType=none`) of `src/MtgEngine.Tests`, built
from the code of `f3b57a1` (the commit that adds this folder changes no code): engine 0.3.38 / Card DSL 0.27. New card
vocabulary (card batch 3, see `COMPILER_README.md` "Engine 0.3.38"): entry choices (reveal, copy, creature type, color),
`optionalCost` reveal and pay life, `unless` opponents, scope `other` entries and entries on tokens, restricted and rider mana
(`spendOnly`, `rider`), `couldProduce`, `combinations`, hybrid costs, faces and transform, `anyKeywords`, `notKeywords`,
`attackedThisTurn`, attacks `atLeast`, each target, random target, damage to each selector; `eachCreatureOpponentsControl` is
kept as a manifest-marked alias. A Phyrexian symbol is reported unsupported (O-45). Run it with the **.NET 10 runtime**:
`dotnet MtgEngine.Tests.dll check-card <file.json>`. It prints a JSON report and exits **0** when every card passes, **2** when at
least one card is unsupported (the reason names the construct) and none fails, **1** when any card fails or the file cannot be read.
It reads no file but its argument, never the network or the clock (I1). Verify the files with `sha256sum -c SHA256SUMS` (it lists
every file in this folder, this README included). Built with .NET SDK 10.0.116; a second publish on the same machine gave the
same files. Earlier builds are no longer kept here (ruling 767b7d2); the reviewer's `relay/` keeps the pinned and next versions.
