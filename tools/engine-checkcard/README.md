# engine-checkcard-0.3.69

The MTG engine's card checker (`check-card`), published for the compiler's CI (reviewer item R-5). This folder is a
framework-dependent `dotnet publish -c Release` (`-p:UseAppHost=false -p:DebugType=none`) of `src/MtgEngine.Tests`, built
from the commit `BUILD.txt` names (the commit that adds this folder changes no code): engine 0.3.69 / Card DSL 0.45. Schema v0.42 added
listed effect lists (kept mana, "that many", dice, exert, counted mana and attack taxes; see `COMPILER_README.md` "Engine 0.3.59"), and "unless that player pays" with "their first spell each turn" ("Engine 0.3.60"); schema v0.43 adds modes and gift ("Engine 0.3.61"), {X} costs ("Engine 0.3.62"), convoke with mana that triggers when spent ("Engine 0.3.63"), Auras ("Engine 0.3.64") and playing cards from exile ("Engine 0.3.65"); schema v0.44 adds casting a spell while something resolves ("Engine 0.3.66"), other ways to pay for a spell ("Engine 0.3.67"); schema v0.45 adds mana in any combination of colours ("Engine 0.3.68") and {X} paid as an ability resolves with Equipment for some creatures and counters counted on entry ("Engine 0.3.69"). Run it
with the **.NET 10 runtime**: `dotnet MtgEngine.Tests.dll check-card <file.json>`. It prints a JSON report and exits **0**
when every card passes, **2** when at least one card is unsupported (the reason names the construct) and none fails, **1**
when any card fails or the file cannot be read. It reads no file but its argument, never the network or the clock (I1).
Verify the files with `sha256sum -c SHA256SUMS` (it lists every file in this folder, this README and `BUILD.txt` included).
`BUILD.txt` gives the commit, the SDK and the command; CI's `dist-check` job rebuilds the folder from them and compares every
file byte for byte. Earlier builds are no longer kept here (ruling 767b7d2); the reviewer's `relay/` keeps the pinned and next
versions.
