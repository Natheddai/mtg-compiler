# engine-checkcard-0.3.33

The MTG engine's card checker (`check-card`), published for the compiler's CI (reviewer item R-5). This folder is a
framework-dependent `dotnet publish -c Release` (`-p:UseAppHost=false -p:DebugType=none`) of `src/MtgEngine.Tests`, built
from the code of `91fe4d6` (`main` after engine PR 2; its code tree is `3046746`'s, and the commit that adds this folder changes no
code): engine 0.3.33 / Card DSL 0.24. New in 0.3.33: a card may print more than one card type (manifest `v06.cardTypeSets`; a type
written twice counts once), and a Land with another type is checked as a land. The 40 cards of `src/cards.json` give the same
outcomes as the 0.3.32 checker, engine stamp aside. Run it with the **.NET 8 runtime** (`Microsoft.NETCore.App` 8.0.x):
`dotnet MtgEngine.Tests.dll check-card <file.json>`. It prints a JSON report and exits **0** when every card passes, **2** when at
least one card is unsupported (the reason names the construct) and none fails, **1** when any card fails or the file cannot be read.
It reads no file but its argument, never the network or the clock (I1; its stage cards are built in). Verify the files with
`sha256sum -c SHA256SUMS` (it lists every file in this folder, this README included). A second publish from clean Release outputs
in the same environment (.NET SDK 8.0.134) was byte-identical; reproducibility elsewhere is not verified. Earlier builds are no
longer kept here (ruling 767b7d2); the reviewer's `relay/` keeps the pinned and next versions.
