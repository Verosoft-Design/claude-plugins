---
name: xpp-build
description: Build (compile) a Dynamics 365 F&O X++ module on the dev VM with labelc and xppc, read the compiler's XML log, and recycle the AOS so the new build is loaded. Covers an AOS that answers HTTP 500 for an ambiguous type after a recycle. Checks first that nobody else's uncommitted work is in the module. Verified on a 10.0.46 dev VM with timings; the MCP's build_d365fo_project and d365fo.tools are alternatives. Use after editing X++ or metadata, before tests, and as verification evidence.
argument-hint: "[module name] [full]"
---

# Build an X++ module

**Status: verified on a 10.0.46 dev VM** (platform 7.0.7778.29, 2026-12-10), running `labelc` and `xppc` directly over SSH for one module: **12.5 s warm** (labelc 0.6 s, xppc 8–9 s); the first build of the day took labelc 6.7 s and xppc 102 s. The MCP's `build_d365fo_project` and `Invoke-D365ModuleBuild` run the same two tools (captured with `-OutputCommandOnly` on 2026-10-29) but weren't the path used. On UDE the build goes through Visual Studio or `pac package compile` (`fno-ude`), still **verified: pending**.

A build compiles the **whole module** (xppc reads every object in the package), then its labels. It writes `<PLD>\<Module>\bin`, `XppMetadata`, `Resources` and the `BuildModelResult.*` files. On a dev VM where PackagesLocalDirectory *is* the checkout, that means the live environment.

## 0. Gate: whose changes are in the module?

```powershell
git -C <PLD>\<Module> --no-optional-locks status --porcelain
```

`--no-optional-locks` keeps git from rewriting `.git\index`. If anything is listed that this task didn't change, **stop and ask** the person who owns the VM. Their half-finished work would be compiled into the running environment. One build at a time per machine. Better still, keep new work in its own module, so a build never touches anyone else's package (`fno-vm-setup`).

## 1. Build

**Labels, then X++** (PowerShell on the VM; this is what was verified):

```powershell
$pld = '<PLD>'; $mod = '<Module>'; $logs = '<a log folder>'
& "$pld\bin\labelc.exe" "-metadata=$pld" "-modelmodule=$mod" "-output=$pld\$mod\Resources" "-outlog=$logs\labelc.log" "-errlog=$logs\labelc.err"
& "$pld\bin\xppc.exe" "-metadata=$pld" "-modelmodule=$mod" "-output=$pld\$mod\bin" "-referencefolder=$pld" "-log=$logs\xppc.log" "-xmlLog=$logs\xppc.xml" -verbose
```

- `-modelmodule` takes the **module** name (the package folder), not the model's display name.
- Labels first, so the X++ build and the UI see new label IDs.
- Over SSH, send the script as `-EncodedCommand` or a `.ps1` file: PowerShell 5.1 drops multi-line blocks read from stdin (`fno-vm-setup`).

**MCP** (`build_d365fo_project { "modelName": "<Module>", "bpCheck": true }`): the same tools. `fullBuild: true` fixes "not been successfully compiled since it was last changed" (stale symbols). The call blocks until done (default timeout 30 min); call it once, don't poll. `dbSync` and `restartAos` options exist; this skill's own steps for them are the verified ones.

**d365fo.tools:** `Invoke-D365ModuleBuild -Module <Module>`, then `Get-D365CompilerResult -Path <the xppc .xml log> -ErrorsOnly -OutputTotals`. Logs land under `C:\temp\d365fo.tools\Logs\ModuleCompile\<Module>\`. `Invoke-D365ModuleCompile -XRefGeneration` also refreshes the cross-reference database that `find_references` reads.

## 2. Read the result

The xppc XML log lists `Diagnostic` elements with `Severity` (`Error`, `Warning`), `ElementType`, `Path`, `Line`, `Column` and `Message`. Count errors and warnings from there; xppc's exit code alone isn't the evidence. `labelc.err` has one line per label error.

- **Errors** block everything: fix each one, using `get_knowledge` (kind `error`) for the meaning. A cascade often starts at the first error; fix from the top.
- **"A reference to 'Dynamics.AX.<Module>' is required"**: the module's `Descriptor\<Module>.xml` lacks that module in `ModuleReferences`. Add it and build again.
- **"Qualifier 'X' not valid"** right after adding an enum: build once more (the enum compiles first).
- **Warnings that aren't yours:** on the 10.0.46 dev VM one warning is always there, a Commerce assembly (`AttributeBasedPricing`) missing from the VM. Note the baseline once and compare against it.
- **Warnings and BP findings on your objects:** fix the ones on objects you touched; don't sweep the whole module.
- **Evidence to quote:** the error and warning totals, the build time, and the module name.

## 3. Load the build: recycle the AOS

The AOS keeps the old assemblies until its app pool recycles, so SysTest, OData, custom services and the web client still run the previous build. Recycle it after every build (an admin PowerShell on the VM; it changes no IIS setting):

```powershell
& "$env:windir\System32\inetsrv\appcmd.exe" recycle apppool /apppool.name:AOSService
```

Then wait until the environment URL answers (HTTP below 500): **12 s** on the 10.0.46 dev VM. SysTest and custom services work from then on. OData rebuilds `$metadata` on its first call, **128 s more**; make that call once before running OData tests.

**The batch service keeps its own copy.** Restart `DynamicsAxBatch` as well when a batch job runs your code, or a job queued after the build runs the old classes (observed on a 10.0.46 dev VM, 2026-12-16).

**Every page answers HTTP 500, "The type '…' is ambiguous".** ASP.NET compiled the web root's `App_Code` twice, and both copies are in its temporary folder: "it could come from …\Temporary ASP.NET Files\root\…\App_Code.<x>.DLL or from …\App_Code.<y>.DLL". It's a cache fault, not your code. The fix that worked twice on a 10.0.46 dev VM (2026-12-17), with the VM owner's OK:

1. Stop the AOS app pool: `appcmd stop apppool /apppool.name:AOSService`.
2. Delete `C:\Windows\Microsoft.NET\Framework64\v4.0.30319\Temporary ASP.NET Files\root`. Nothing else: not the web root, not `web.config`.
3. Start the pool again and call the environment. The AOS answered after 43 s, and `$metadata` 164 s later.

A recycle alone doesn't clear it.

Recycling interrupts anyone using that environment: it's fine on your own lane's VM, ask first on a shared one.

## 4. Then

- Tables, fields or entities changed: `xpp-db-sync`, before the recycle.
- Behaviour: `xpp-run-tests`. UI: `xpp-ui-test`. API: `fno-contract-tests`.
- Build leftovers (`BuildModelResult.*`, `BuildProjectResult.*`, `CompileLabels.xml`, `*.xref`, `Resources\*.delete`) are not source: don't commit them.
