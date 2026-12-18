---
name: xpp-feedback-loops
description: How to check, build, sync, test, reproduce and look at the UI in Dynamics 365 Finance and Operations X++, ranked by speed, with what each loop proves and what was verified on a real 10.0.46 dev VM. Use whenever a process skill (superpowers test-driven-development, systematic-debugging, verification-before-completion; mattpocock tdd, diagnosing-bugs) asks for a build, a test run, a red-capable repro or verification evidence in an F&O repo, or before claiming X++ work is done or fixed.
---

# X++ feedback loops

Process skills (superpowers, mattpocock-skills) say *when* to build, write a failing test or reproduce a bug. This skill says *how* on F&O. Pick the fastest loop that can actually go red on the thing you care about.

**Status:**
- **Verified on a 10.0.46 dev VM** (platform 7.0.7778.29, 2026-12-10), driven over SSH from a Linux agent box: build (labelc + xppc on one module), partial database sync, AOS recycle, SysTest through an in-AOS runner, xppbp, opening a form with Playwright, and OData and custom-service calls. The timings below are from that run. The loops ran the Microsoft tools directly; the MCP's `build_d365fo_project` and the d365fo.tools wrappers call the same tools but weren't the path used.
- The read-only loops (lint, symbols, where-used, BP on chosen objects) were verified on 2026-10-29 with d365fo-mcp-server 1.21.0.
- **SysTestConsole doesn't run on that VM** (`xpp-run-tests` has the three failures); the in-AOS runner is the working path.
- **Unified developer experience (UDE):** we develop on UDE, not on LCS cloud-hosted VMs (our decision, 2026-12-10; Microsoft froze new LCS projects on 2026-02-16, existing ones keep working: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/lifecycle-services/lcs-project-creation-freeze). Each agent lane gets its own UDE environment, and a Windows Azure VM stays the build box (`fno-ude`). **Verified on a 10.0.49 UDE (2026-12-11):** build on the VM, deploy with `ude-deploy.ps1` (code only, or with a full sync), SysTest through the in-AOS runner, OData and custom services, as an Azure CLI user and as a non-admin Entra app. The UI loop there **needs an interactive sign-in**: the web client sends a bearer-token request to Entra's sign-in page. Timings in "On a UDE" below.

## The loops, fastest first

| Loop | Command | Proves | Needs | Verified |
| --- | --- | --- | --- | --- |
| XML lint | automatic after each edit; `python ${CLAUDE_PLUGIN_ROOT}/scripts/xpp-xml-lint.py <files>` | well-formed XML, CDATA, property styles, control types, patterns, `.rnrproj` registration, prefix, reserved words | Python | yes: 0.2 s; 0 false positives on 5,564 standard files |
| Symbol truth | MCP `search`, `get_object_info`, `extension_info`, `labels`; the `fno-explorer` agent | the table, field, method, label or control exists with that signature | the MCP | yes: 1.6–2.6 s |
| Where-used | MCP `find_references` | what a change reaches, in code and metadata | the MCP with `bridge.xrefDbName` | yes: 2–14 s |
| Code checks | MCP `validate_code` / `analyze_code` on code you pass in | known X++ mistakes, before writing | the MCP | not run |
| BP check | `powershell -File ${CLAUDE_PLUGIN_ROOT}/scripts/xpp-bp-check.ps1 -Package <package> -Targets Table:X,Class:Y` (omit `-Targets` for the whole model) | Microsoft's best-practice rules on those objects | the VM, a build | yes: about 4 s per object; whole model of 25 elements 9.9 s warm, 23 s cold |
| Build | `labelc` then `xppc -modelmodule=<Module>` (`xpp-build`) | it compiles: labels plus X++ | the VM, a module with no one else's uncommitted work | yes: 12.5 s warm (labelc 0.6 s, xppc 8–9 s); first build of the day labelc 6.7 s, xppc 102 s |
| DB sync | `SyncEngine.exe -syncmode=partiallist -synclist=<tables and entities>` (`xpp-db-sync`) | tables, fields and entity views exist in AxDB | the VM, a build | yes: 68.7 s with a new table and view, 40.2 s after; `-syncmode=drop` 9.8 s |
| Load the build | recycle the `AOSService` app pool (`xpp-build` step 3) | the AOS runs the new assemblies | the VM | yes: AOS answers after 12 s; OData `$metadata` 128 s more |
| SysTest | in-AOS runner: `POST /api/services/<group>/TestRunner/RunTests` (`xpp-run-tests`) | behaviour: validation, posting, defaults, events | a build loaded in the AOS, a SysTest class, the dev-only runner service | yes: 3–4 s for 8 tests; goes red with the real message |
| OData | `curl` with an Entra token to `/data/<set>` (`fno-contract-tests`) | the entity's contract: names, keys, company, errors | a build loaded in the AOS, OData warm | yes: 70–110 ms a call |
| Custom service | `POST /api/services/<group>/<service>/<operation>` (`xpp-custom-services`) | the operation's JSON request and response | a build loaded in the AOS | yes: 0.45–1 s a call |
| UI | Playwright, token as a bearer header, `/?cmp=<company>&mi=<menu item>` (`xpp-ui-test`) | the form renders, the grid shows the data, the button does its thing | a build loaded in the AOS, Node and Chromium on the agent box | yes: 12–14 s a form (headless script); the Playwright MCP route is not run |
| Data check | read-only `sqlcmd -E -d AxDB -Q "SELECT … WHERE DATAAREAID = 'usmf'"` | what was actually written | the VM (SQL is local) | sqlcmd verified on `sys.databases` only |

**The inner loop after an X++ change:** build → database sync (only if a table, view or field changed) → recycle the AOS → SysTest, OData or UI. About **3 minutes**, most of it OData rebuilding `$metadata` after the recycle: SysTest and custom services answer 12 s after the recycle; only OData waits. Copying the source to the VM took 2 s.

### On a UDE

The build is the VM's (above); everything after it runs against the lane's environment. Measured on 2026-12-11 on a 10.0.49 UDE with a two-module product built on 10.0.46 (`fno-ude` section 4 has the commands and traps).

| Loop | Command | Verified |
| --- | --- | --- |
| Package | `ude-deploy.ps1 -PackageOnly` on the VM | yes: both modules 16.0 s warm, 24.4 s cold; one module 8.9 s |
| Deploy, code only | `ude-deploy.ps1` (`pac package deploy --package-type erp … --db-sync None`, per module) | yes: 96–112 s a module in six runs, then the AOS restarts (first call to the new entity 28.4 s) |
| Deploy with a sync | `ude-deploy.ps1 -Mode Unified` (Package Deployer, full sync) | yes: 24.6 min |
| Module sync | `--db-sync Module` | **fails with pac 2.17.1** (`fno-ude` section 4) |
| SysTest | in-AOS runner (`xpp-run-tests`), pointed at the UDE's finance and operations URL | yes: 18 tests 16.5–23.4 s, 21 s right after a code-only deploy; 14 tests 69.5 s on the first run after the first deploy |
| OData | `curl` with a token to `/data/<set>` | yes: a GET 0.40–0.53 s warm; 54.3 s for the first call after the first deploy |
| Custom service | `POST /api/services/…` | yes: 0.35 s a call |
| UI | Playwright with a bearer header | **no: needs an interactive sign-in** (`fno-ude`, "The web client on a UDE needs an interactive sign-in"); keep UI checks on a dev VM |

**The inner loop on a UDE:** build on the VM, deploy code only, then SysTest, OData or a custom service: about **2 min 45 s** for one changed test module, the sum of three measured steps: build 23 s (warm, copying the change to the VM included), package and deploy 132 s (`ude-deploy.ps1 -Modules <test module>`, Erp mode, over SSH), the changed test class 10 s right after the deploy. A change to a table, view, entity, menu item, form or security object needs the full-sync deploy instead: about **25 minutes**.

A clean BP check is not a build: xppbp reads the last *compiled* metadata and does not diagnose compiler errors. A build is not behaviour: it says nothing about defaults, validation or posting. Most X++ bugs are behaviour bugs.

## Mapping process steps to loops

- **TDD red/green:** the red step is a SysTest method (`xpp-write-test`) run by `xpp-run-tests` that fails on the assertion you expect, not on a compile error or missing data. The in-AOS runner went red with the real failure message when a test broke (an update outside a transaction). Without a run, say "test written, not run" and stop claiming red/green.
- **Debugging / building a repro loop**, in order of preference:
  1. a failing SysTest that reproduces the symptom;
  2. a Playwright script of the user's click path (`xpp-ui-test`);
  3. a read-only SQL query that shows the wrong data;
  4. the user's exact steps, data and company.

  A repro that only runs in someone's head is not a loop.
- **Locate before you fix:** `find_references` and `extension_info` (modes `coc`, `events`) show who else touches the code path. Another model's CoC wrapper or event handler is often the real cause.
- **Verification before completion:** quote the evidence:
  - the lint result;
  - the build summary (errors 0) from `xpp-build`;
  - the SysTest totals from `xpp-run-tests`;
  - the UI check for UI changes.

  When the VM isn't available, or the build is blocked by someone's uncommitted work, the honest status is "XML lint clean, BP check clean on X and Y; not compiled; not run".

## F&O traps that make loops lie

- **The model folder is shared.** A build or sync on the dev VM compiles everything in `PackagesLocalDirectory\<Package>`, including other people's uncommitted edits. Before building, run `git -C <package> --no-optional-locks status --porcelain`. If any change isn't yours, stop and ask. Better: put new work in its own module (`fno-vm-setup`), build only that module, and sync only its objects. **Never run a full database sync** on a shared VM: it picks up every package's half-done metadata.
- **Module name ≠ model name** (`TheAssetGuardian` vs `The Asset Guardian`). The MCP's `run_bp_check` then fails, or reports "clean" without checking. Use `xpp-bp-check.ps1`, and give `build_d365fo_project` the module name. See `${CLAUDE_PLUGIN_ROOT}/reference/d365fo-mcp.md`.
- **Stale compiled metadata:** xppbp and the cross-reference database reflect the last build. Objects edited since then give mixed answers until you build again.
- **Labels:** `labelc` compiles label files into `<package>\Resources`. A label created by hand-editing shows as a literal ID until labels compile. Builds and the MCP's `labels` tool do it.
- **New enums:** the first build after adding an enum and code that uses it can fail with "Qualifier not valid". Build again before calling it a bug.
- **The AOS keeps the old assemblies** until its app pool recycles. After every build, recycle `AOSService` (`xpp-build` step 3) before SysTest, OData, custom services or the UI: they all run what the AOS has loaded, not what you just compiled.
- **OData's first call after a recycle rebuilds `$metadata`** (about 2 minutes; 51.7 MB and 4,464 entity sets on 10.0.46). Warm it once before timing anything, and never fetch it per request.
- **A dev VM hides round trips.** Its SQL Server is on the same machine; a UDE's, a sandbox's and production's is Azure SQL. A call that sends a statement a row passed its time on the VM and ran 7 to 11 times slower on a UDE. Count statements and check on a UDE before calling a large read or write fast (`xpp-performance`).
- **On a UDE, a call that runs past 960 s answers 504** and goes on running (`fno-ude` section 5): split long test runs (`xpp-run-tests`).
- **The first heavy call after a deploy, a sync or a restart can end in a 504** while the server still works on it. Warm up first (one read, then one posting), and rerun a timed-out call **once**, after the first one has ended. It's a real failure only when the warm rerun fails too (`fno-ude` section 5).
- **An HTTP 500 that names an ambiguous type** is ASP.NET's temporary folder, not your code (`xpp-build` section 3).
- **A changed computed column that still gives its old answer**, or a blank one, is an entity view the sync didn't rebuild (`xpp-db-sync`, Traps).
- **A dev VM can fail in standard code.** One 10.0.46 VM refused every call that calculates tax: "The requested Performance Counter is not a custom counter, it has to be initialized as ReadOnly." Posting an invoice, firming an order and some journals went through it. The same tests passed on a UDE: run them there before you change your code.
- **The first build of the day is slow** (xppc 102 s against 8–9 s warm). Don't read it as a regression.
- **An expired SSL certificate on a dev VM** breaks every HTTPS loop. Skip certificate checks (`curl -k`, Playwright's `ignoreHTTPSErrors`) only while it's expired, and only against that VM.
- **Company and data:** demo companies (`usmf`…) hold different data. Tests create their own data (Acceptance Test Library or their own setup); don't rely on demo records.
- **Schema sync only adds.** Dropping, renaming or retyping a field that holds data needs the user to name it, the same as `ForceSync` in AL.
- **Secrets in command lines:** `Invoke-D365DbSync* -OutputCommandOnly` prints the AxDB SQL password. Never paste that output anywhere. The verified sync connects with Windows integrated security instead (`xpp-db-sync`), so there is no password to print. Keep Entra tokens in environment variables or header files, never on a command line or in a log.
