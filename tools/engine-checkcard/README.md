# engine-checkcard-0.3.26

The MTG engine's card checker (`check-card`), published for the compiler's CI (reviewer item R-5). This folder is a
framework-dependent `dotnet publish -c Release` (`-p:UseAppHost=false -p:DebugType=none`) of `src/MtgEngine.Tests`, built
from the code of `be8fbc9` (the commit that adds this folder changes no code): engine 0.3.26 / Card DSL 0.19 (commander
trigger events: `blocks`, `becomesBlocked`, `isDealtDamage` for the source or a watcher selector; `trigger.orOn`; `pump` in a
triggered ability on its source; keyword `bushido` with `n`; v0.6–v0.18 files keep their verdicts; check-card now drives these
events and attack/combat-damage watchers). Run it with the **.NET 8 runtime** (`Microsoft.NETCore.App` 8.0.x):
`dotnet MtgEngine.Tests.dll check-card <file.json>`. It prints a JSON report and exits **0** when every card passes, **2** when at least one card is unsupported
(the reason names the construct) and none fails, **1** when any card fails or the file cannot be read. It reads no file but
its argument, never the network or the clock (I1; its stage cards are built in). Verify the files with `sha256sum -c
SHA256SUMS`. A second publish from clean Release outputs in the same environment (.NET SDK 8.0.134) was byte-identical; reproducibility elsewhere is not verified.
