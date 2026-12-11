# engine-checkcard-0.3.37

The MTG engine's card checker (`check-card`), published for the compiler's CI (reviewer item R-5). This folder is a
framework-dependent `dotnet publish -c Release` (`-p:UseAppHost=false -p:DebugType=none`) of `src/MtgEngine.Tests`, built
from the code of `09c4d64` (the commit that adds this folder changes no code): engine 0.3.37 / Card DSL 0.26. New card
vocabulary (card batch 2, see `COMPILER_README.md` "Engine 0.3.37"): `castSpell`, `becomesTapped`, `becomesTarget` `by`,
attacks `alone`, `entered`, `triggerPlayer`, `interveningIf` selectors and `atLeast`, `attachedBy`, `anyOf`, triggered
`addCounters` (p1p1, hone), damage `source` and `eventAmount`. The batch 1 smoke defects (A1/A2/B1/C1) are fixed, so
Brotherhood Regalia, Commander's Plate, Dúnedain Blade and Konda's Hatamoto shapes pass. Run it with the **.NET 10 runtime**:
`dotnet MtgEngine.Tests.dll check-card <file.json>`. It prints a JSON report and exits **0** when every card passes, **2** when at
least one card is unsupported (the reason names the construct) and none fails, **1** when any card fails or the file cannot be read.
It reads no file but its argument, never the network or the clock (I1). Verify the files with `sha256sum -c SHA256SUMS` (it lists
every file in this folder, this README included). Built with .NET SDK 10.0.116. Earlier builds are no longer kept here (ruling
767b7d2); the reviewer's `relay/` keeps the pinned and next versions.
