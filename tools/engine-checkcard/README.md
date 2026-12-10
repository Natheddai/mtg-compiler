# engine-checkcard-0.3.35

The MTG engine's card checker (`check-card`), published for the compiler's CI (reviewer item R-5). This folder is a
framework-dependent `dotnet publish -c Release` (`-p:UseAppHost=false -p:DebugType=none`) of `src/MtgEngine.Tests`, built
from the code of `421e3e5` (the commit that adds this folder changes no code): engine 0.3.35 / Card DSL 0.24. New card vocabulary in
the manifest: `v06.triggerTarget.implementsAlso` (an Equipment's trigger attaches it to a chosen creature), `supertypes` in
`triggerTarget.fields`, and spellTriples {grantKeyword, targetCreature} and {pump, targetCreature} (see `COMPILER_README.md`). Run it
with the **.NET 10 runtime** (`Microsoft.NETCore.App` 10.0.x):
`dotnet MtgEngine.Tests.dll check-card <file.json>`. It prints a JSON report and exits **0** when every card passes, **2** when at
least one card is unsupported (the reason names the construct) and none fails, **1** when any card fails or the file cannot be read.
It reads no file but its argument, never the network or the clock (I1; its stage cards are built in). Verify the files with
`sha256sum -c SHA256SUMS` (it lists every file in this folder, this README included). Built with .NET SDK 10.0.115; a second publish was not compared this time,
and reproducibility elsewhere is not verified. Earlier builds are no
longer kept here (ruling 767b7d2); the reviewer's `relay/` keeps the pinned and next versions.
