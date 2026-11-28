# engine-checkcard-0.3.18

The MTG engine's card checker (`check-card`), published for the compiler's CI (reviewer item R-5). This folder is a
framework-dependent `dotnet publish -c Release` (`-p:UseAppHost=false -p:DebugType=none`) of `src/MtgEngine.Tests`, built
from the commit that adds this folder: engine 0.3.18 / Card DSL 0.15 (slice J part 2: the smoke stage pays the card's own cost, every coloured pip, `{C}` via Wastes,
5+ mana; a search may put any number of cards onto the battlefield, entering as one event; 0.3.17's guard is lifted). Run it with the **.NET 8 runtime** (`Microsoft.NETCore.App` 8.0.x):
`dotnet MtgEngine.Tests.dll check-card <file.json>`. It prints a JSON report and exits **0** when every card passes, **2** when at least one card is unsupported
(the reason names the construct) and none fails, **1** when any card fails or the file cannot be read. It reads no file but
its argument, never the network or the clock (I1; its stage cards are built in). Verify the files with `sha256sum -c
SHA256SUMS`. A second publish in the same environment (.NET SDK 8.0.134) was byte-identical; reproducibility elsewhere is not verified.
