# engine-checkcard-0.3.54

The MTG engine's card checker (`check-card`), published for the compiler's CI (reviewer item R-5). This folder is a
framework-dependent `dotnet publish -c Release` (`-p:UseAppHost=false -p:DebugType=none`) of `src/MtgEngine.Tests`, built
from the commit `BUILD.txt` names (the commit that adds this folder changes no code): engine 0.3.54 / Card DSL 0.37. Schema v0.37 adds the chosen type in
statics and cast triggers, named counters, counted static bonuses, `removeKeyword` on a group and "cast or copy" (see `COMPILER_README.md` "Engine 0.3.54"). Run it
with the **.NET 10 runtime**: `dotnet MtgEngine.Tests.dll check-card <file.json>`. It prints a JSON report and exits **0**
when every card passes, **2** when at least one card is unsupported (the reason names the construct) and none fails, **1**
when any card fails or the file cannot be read. It reads no file but its argument, never the network or the clock (I1).
Verify the files with `sha256sum -c SHA256SUMS` (it lists every file in this folder, this README and `BUILD.txt` included).
`BUILD.txt` gives the commit, the SDK and the command; CI's `dist-check` job rebuilds the folder from them and compares every
file byte for byte. Earlier builds are no longer kept here (ruling 767b7d2); the reviewer's `relay/` keeps the pinned and next
versions.
