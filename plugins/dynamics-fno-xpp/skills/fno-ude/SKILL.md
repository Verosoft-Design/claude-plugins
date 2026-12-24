---
name: fno-ude
description: Develop Dynamics 365 F&O X++ on unified developer environments (UDE) in Power Platform, one environment per agent lane, with a Windows build VM - a capacity check and a one-time provisioning script for a Power Platform admin (pac CLI, PowerShell, or the REST APIs with an Azure CLI sign-in), per-lane accounts, pac auth profiles and Visual Studio metadata configurations, deploying and syncing to the lane's own environment. Use when setting up agent lanes for F&O, provisioning or targeting a UDE, or moving development off LCS cloud-hosted dev VMs.
argument-hint: "[capacity|provision|lane-setup|deploy]"
disable-model-invocation: true
---

# Unified developer environments, one per agent lane

**Our decision (2026-12-10): we develop on UDE, not on LCS cloud-hosted VMs.** Microsoft hasn't shut LCS down: new LCS projects have been frozen since 2026-02-16 for new customers, existing projects keep working, and a self-service move from LCS to the Power Platform admin center is in public preview, with no shutdown date announced. [LCS freeze] Development targets a **UDE**: a Power Platform *Sandbox* environment created from a `D365_FinOps_*` template with developer tools enabled. A UDE runs one AOS with no scaling and is **meant for a single developer**; a Sandbox created without dev tools can't be turned into one later, and the reverse. [Types] [FAQ]

The layout this skill sets up:

- **One UDE per agent lane.** Lanes never share an environment: two developers (or agents) deploying to one UDE overwrite each other's work. [Inner loop]
- **One Windows build VM** in Azure for compiling, holding the downloaded F&O metadata, the xref database and the d365fo MCP. Each lane has its own Windows account on it, so each has its own Visual Studio metadata configuration and its own connection.
- Everything the agents run is scripted; **provisioning happens once, by a Power Platform administrator**, not by the agents.

## 1. Capacity check (admin, before anything else)

Each new environment needs at least **1 GB of available Operations database capacity and 1 GB of Dataverse database capacity**; that is Microsoft's minimum, and a working UDE grows past it. The admin center shows the numbers under *Licensing > Capacity add-ons > Summary*, and on the *Finance and Operations* page for the operations database. [Create env] [F&O capacity]

- The Power Platform API returns them too: `GET https://api.powerplatform.com/licensing/tenantCapacity?api-version=2024-10-01` (token for `https://api.powerplatform.com`). [Tenant capacity] Measured on a real tenant (2026-12-10): `tenantCapacities[]` has one row per `capacityType` (`Database`, `File`, `Log`, `FinOpsDatabase`, `FinOpsFile`, trial and Microsoft 365 rows), with `totalCapacity` and `consumption.rated` in MB and a `status`. Available = total minus rated use; a sandbox is rated at 1 GB of Dataverse database at least. Per environment: add `$expand=properties.capacity` to the admin environment list.
- **The finance and operations rows can show nothing to provision with:** `FinOpsDatabase` can read 0 entitled and `NotAvailable` while existing finance and operations sandboxes in the tenant use capacity and a `D365_FinOps_*` template is enabled. `capacitySummary.finOpsStatusMessage` calls those figures a preview "for information only". Learn lists licences the report leaves out, such as Dynamics AX (Online) and some sandbox add-ons. Treat 0 available as a stop and let a person decide: buy capacity, delete an environment, or pass the figure their licence gives. [F&O capacity]
- **Measured (2026-12-10): the report isn't what the create checks.** With the finance and operations rows at 0 entitled and nothing in use (`Available`), Microsoft accepted a UDE create and finished it; the script's own check had to be overridden with `-AvailableOperationsDbGB` to let Microsoft decide. Afterwards the rows read `NotAvailable`, and the new environment was rated at the per-environment minimum (`$expand=properties.capacity`, before any use was reported). Over capacity, Microsoft's overage stages apply (below), so a person still decides.
- `scripts/ude-provision.ps1 -Tool Api` reads the figures itself. With pac or PowerShell you pass them (`-AvailableOperationsDbGB`, `-AvailableDataverseDbGB`); a value you pass also wins over the API's. The script multiplies the lane count by `-PerEnvironmentGB` (default 1; set it to what an existing UDE actually uses).
- It reads **every** environment in the tenant (`pac admin list --json`, or the admin API's environment list) and those with finance and operations apps (`--application msdyn_FinanceAndOperationsProvisioningAppAnchor`; with the API, the environments that have `finOpsMetadata`), and matches each lane by display name and by domain. It reuses a lane's environment without asking only if it is a Sandbox with the expected domain and finance and operations apps **and** the lanes file from an earlier run records it for that lane: neither pac nor the PowerShell module shows whether developer tools are on, and a sandbox without them looks the same. A same-named environment without them (a create still running, or one that failed) stops the run, so a rerun never creates a second environment. A domain already used by another environment stops it too, because pac would append a number to the domain. [pac admin]
- Anything else that matches stops the run unless the lane is named in `-ReuseExisting`, which then makes the lane's developer System Administrator there: check in the admin center first that it's this lane's UDE, with developer tools on.
- Going over capacity triggers Microsoft's overage stages (restrictions, then blocked sign-in to sandboxes). Don't provision into a tenant that's already over. [Capacity]

## 2. Provision (admin, once)

Prerequisites: the admin holds Power Platform Administrator or Dynamics 365 Administrator; the tenant owns the licence behind the template; and for `-Tool PowerShell`, **Windows PowerShell 5.1**, not PowerShell 7 (pac and `-Tool Api` run in either). The licence decides the template, so there is no default: [Tutorial] [FAQ]

| Licence | Template |
| --- | --- |
| Dynamics 365 Finance | `D365_FinOps_Finance` |
| Dynamics 365 Supply Chain Management | `D365_FinOps_SCM` |
| Dynamics 365 Project Operations | `D365_FinOps_ProjOps` |
| Dynamics 365 Operations Application Partner Sandbox (partners) | `D365_FinOps_ProjOps` |
| Dynamics 365 Commerce | `D365_FinOps_Commerce` (trials only) |

The dry run lists the `D365_FinOps_*` templates the tenant is offered (`pac admin list-app-templates --region <region>`, `Get-AdminPowerAppCdsDatabaseTemplates -LocationName <region>`, or the admin API's templates for the location) and stops if `-Template` is missing, not listed, or listed as disabled. Run it once without `-Template` to see the list. [pac admin] [PS templates]

Measured on a real tenant (2026-12-10): the admin API (`GET https://api.bap.microsoft.com/providers/Microsoft.BusinessAppPlatform/locations/<region>/templates?api-version=2021-04-01`) groups templates by environment type (`production`, `sandbox`, `developer`, `trial`, `subscriptionBasedTrial`, ...), so read the `sandbox` group. A template the tenant isn't licensed for has `isDisabled: true` and `disabledReason.code: DynamicsEntitlementMissing`. With a Finance licence, the sandbox group offered `D365_FinOps_Finance` and `D365_FinOps_DemoHub_AIO` (a demo all-in-one that isn't in Learn's table; the script accepts only the table's four).

```powershell
# dry run with the Azure CLI's sign-in (az login): reads capacity itself; runs in PowerShell 7 too
pwsh -NoProfile -File scripts/ude-provision.ps1 -Tool Api -Lanes dev1 -NamePrefix <prefix> `
  -Region <region> -Template <D365_FinOps_* for your licence> -Currency <code>

# dry run: lists templates, checks names, existing environments, capacity and the lanes file; changes nothing
powershell -NoProfile -File scripts\ude-provision.ps1 -Lanes lane1,lane2,lane3 -NamePrefix <prefix> `
  -Region <region> -Template <D365_FinOps_* for your licence> `
  -AvailableOperationsDbGB <n> -AvailableDataverseDbGB <n> -PerEnvironmentGB <n>

# provision (inside a Windows PowerShell session, so -Developers can be a hashtable)
.\scripts\ude-provision.ps1 -Lanes lane1,lane2,lane3 -NamePrefix <prefix> -Region <region> `
  -Template <D365_FinOps_* for your licence> -AvailableOperationsDbGB <n> -AvailableDataverseDbGB <n> -PerEnvironmentGB <n> `
  -Developers @{ lane1 = '<upn>'; lane2 = '<upn>'; lane3 = '<upn>' } -TestModules -Apply
```

What it runs, per lane, with the Power Platform CLI (default):

- `pac admin create --name <prefix>-<lane> --type Sandbox --domain <prefix>-<lane> --templates <template> --enable-dev-tools --max-async-wait-time <minutes> [--enable-test-modules] [--enable-demo-data] --region <region> | --macro-region <id> --json`. pac waits 60 minutes by default and provisioning takes longer (the first real create took 2 hours 58 minutes), so the script waits `-WaitMinutes` (default 300). If a create still times out, check the admin center before rerunning: the rerun stops on the half-made environment rather than creating another. `--enable-dev-tools`, `--enable-test-modules` and `--enable-demo-data` are **preview** flags. `--macro-region` (asia-pacific, emea, eu-efta, europe-uk, north-america, the-americas) is for tenants that answer `MacroRegionRequired`. [pac admin]
- `pac admin assign-user --environment <id> --user <upn> --role "System Administrator"` for the lane's account (the Visual Studio tools need System Administrator in the environment). [pac admin] [Install tools]
- `-Tool PowerShell` uses Learn's tutorial instead: `Install-Module Microsoft.PowerApps.Administration.PowerShell`, `Add-PowerAppsAccount -Endpoint prod`, `New-AdminPowerAppEnvironment -DisplayName <name> -EnvironmentSku Sandbox -Templates <template> -TemplateMetadata <PostProvisioningPackages: msdyn_FinanceAndOperationsProvisioningAppAnchor, "DevToolsEnabled=true|DemoDataEnabled=false">` `-LocationName <region> -DomainName <name> -TimeoutInMinutes <WaitMinutes> -ProvisionDatabase [-CurrencyName <Currency>]` (the cmdlet's own timeout is 10080 minutes, a week). No macro region there, and the module can't tell which environments have finance and operations apps, so it reuses an existing environment only for lanes named in `-ReuseExisting`. [Tutorial] [PS create]
  - The cmdlet doesn't throw when a create fails or times out: it returns an object with a `Code` (408 when it stops waiting), and the script treats 400 or more as a failure. Its environment objects keep the URL only in `Internal.properties.linkedEnvironmentMetadata.instanceUrl`, where the script reads it. Both come from the module's source (2.0.220, PowerShell Gallery); Learn doesn't describe them.
- `-Tool Api` calls the REST APIs with tokens from the Azure CLI's sign-in (`az login` as a Power Platform administrator; `-TenantId` for another directory), so it needs no pac sign-in or app registration and runs on Linux too. Tokens stay in memory and are never printed; each is fetched again after 30 minutes or a 401, because a create can outlast a token (about an hour). It gets tokens for `https://service.powerapps.com/` (admin API: environments, templates, currencies) and `https://api.powerplatform.com` (Power Platform API: supported locations, tenant capacity, create). [Tenant capacity] [Locations API] [Provision API]
  - Checks: `locationSelectionMode` must be `Region` (a macro-region tenant needs pac), the region must allow a database, and `-Currency` (required here) must be in the region's `environmentCurrencies`.
  - Create: Learn's *Provision New Environment*, `POST https://api.powerplatform.com/environmentmanagement/provisioning/environments?api-version=2024-10-01` with `displayName`, `environmentSku: Sandbox`, `databaseType: CommonDataService`, `location`, and `linkedEnvironmentMetadata` {`baseLanguageCode: 1033`, `currency.code`, `domainName`, `templates`, `templateMetadata` as above}. It then polls the environment list every minute until the environment is `Succeeded` with `finOpsMetadata`, for up to `-WaitMinutes`. A failed poll (429, a service error) doesn't end the wait; ten in a row do. Learn documents no operation-status call for this API, so a create that fails before the environment appears in the list is only noticed when `-WaitMinutes` runs out. Once a create was sent, the lanes file is written even if the final re-read fails: those lanes are marked unknown and the run exits 2. No user assignment: assign the lane's developer in the admin center.

Names must be **globally unique and under 20 characters**; the script checks length and characters. After a create it checks that the environment got the domain it asked for; a lane whose URL it can't read is marked "URL unknown" rather than guessed at. It records lane → environment name, ID, Dataverse URL (`url`, for pac and Visual Studio), finance and operations URL (`fnoUrl`, for OData, custom services and the web client; `-Tool Api` only, from `finOpsMetadata`), developer and status in `%LOCALAPPDATA%\fno-ude\ude-lanes.json` (or `-LanesFile`), keeping the entries of lanes not in the run. That file has tenant-specific URLs: the script refuses a path git tracks, or one inside a git work tree that git doesn't ignore or can't read (it gives git's reason). Give each lane only its own entry. Provisioning takes a while; `EnvironmentNotInReadyState` on a later operation means wait and retry. [FAQ]

Remove a lane's environment when the lane ends: `pac admin delete --environment <id>` or `Remove-AdminPowerAppEnvironment -EnvironmentName <guid>`. [pac admin] [Tutorial]

Status: **provisioning with `-Tool Api` is verified; pac and `-Tool PowerShell` are pending.** On 2026-12-10, `-Tool Api` from PowerShell 7 on Linux created one UDE (`D365_FinOps_Finance`, no demo data) in a real tenant: the create was accepted at once, and the environment was `Succeeded` with `finOpsMetadata` 2 hours 58 minutes later (the operation's `Run` stage took nearly all of it), with the domain it asked for. Its finance and operations URL answered OData and custom-service calls with the creator's Azure CLI token, with one legal entity (`dat`). Deleting two older sandboxes took about 5 minutes; they then appear under the admin API's `deletedEnvironments` with `softDeletedTime` and `Recover` allowed, and Learn keeps a deleted sandbox recoverable for 7 days. [Recover] `tests/test_ude_provision.py` runs the script against a stand-in `pac`, a stand-in PowerShell module whose objects have the shape module 2.0.220 returns, and, for `-Tool Api`, a fake `az` and a local HTTP server answering with the shapes that tenant returned. They run under PowerShell 7 with the edition check off, so the handling of pac's stderr under Windows PowerShell 5.1 is untested. pac's JSON output isn't documented field by field, so the script matches environments by display name and reads type and URL from the usual field names.

## 3. Set up a lane on the build VM

**Visual Studio is optional for agents.** The verified loop (section 4) builds with `labelc` and `xppc` against the VM's PackagesLocalDirectory and deploys with `scripts/ude-deploy.ps1`; the managed identity's pac profile (section 4, one-time setup) replaces the per-lane sign-in. A lane needs the steps below when it wants the environment's own metadata (code that uses an API newer than the VM's), the designer, or debugging.

Per lane, as that lane's own Windows account (Visual Studio keeps one active metadata configuration and one connection per instance, and the downloaded metadata lives under the user's `AppData\Local\Microsoft\Dynamics365\<version>`): [Install tools] [Inner loop]

1. Visual Studio 2022 with .NET desktop development and the Modeling SDK, the **Power Platform Tools** extension, SQL LocalDB; 16 GB free disk. [Install tools]
2. *Tools > Connect to Dataverse*, sign in as the lane's account, pick **the lane's environment**. Accept the download of the finance and operations assets (`PackagesLocalDirectory.zip`, the cross-reference database backup, the VSIX); *Auto setup* creates the metadata configuration. Name the configuration after the lane.
3. Point *Configure Metadata > custom metadata folder* at the lane's git worktree, so lanes don't build each other's code.
4. `pac auth create --name <lane> --environment <lane environment URL>` (or the VM's managed identity: `--managedIdentity`, verified; or a service principal: `--applicationId`, `--clientSecret`/`--certificateDiskPath`, `--tenant`), then `pac auth select --name <lane>`. **Always pass `--environment` explicitly** to pac commands anyway; never rely on the selected profile. [pac auth]
5. Point the d365fo MCP (`fno-vm-setup`) at the lane's metadata folders, and the Playwright MCP at the lane's finance and operations URL (`fnoUrl` in the lanes file, `https://<domain>.operations.dynamics.com/`), not the Dataverse URL `pac auth` takes.
6. Record the lane's environment in the repo's local, git-ignored settings (`.claude/fno-vm.json` or the session context), not in committed files.

## 4. Build, deploy, sync (per lane, to its own environment)

**Status: verified on one UDE (2026-12-11)**, 10.0.49 (Finance template, no demo data, provisioned without test modules), driven over SSH from a Linux agent box. Two modules (a product and its SysTest module) were built on a 10.0.46 build VM with `labelc` and `xppc`, packaged and deployed by `scripts/ude-deploy.ps1` without Visual Studio, signed in as the VM's managed identity: no person, no secret. A 10.0.46 build ran on the 10.0.49 environment, as Learn says an older build does. [Inner loop] A figure is one run unless a count is given.

| Step | Command | Measured |
| --- | --- | --- |
| Build | on the build VM, `labelc` then `xppc` per module (`xpp-build`) | 271 s for both modules on the first build after a boot (`xppc` took 216 s of it, for the product module); 23 s for the test module warm, copying the change to the VM included |
| Package | `powershell -NoProfile -NonInteractive -File ude-deploy.ps1 -Modules <A>,<B> -WorkDir <drive>:\fno-ude\<lane> -PackageOnly`: `New-XppRuntimePackage` per module, `CreateMetadataPackage`, the platform version, `ModelUtil.exe -convertToUnifiedPackage` | both modules 24.4 s cold and 16.0 s warm (a 0.2 MB package); the test module alone 8.9 s, twice |
| Deploy, code only | `powershell -NoProfile -NonInteractive -File ude-deploy.ps1 -Modules <A>,<B> -WorkDir <drive>:\fno-ude\<lane> -Environment <Dataverse URL> -Pac <pac.exe>` (`-Mode Erp`, the default): per module, `pac package deploy --package-type erp --package <module>.zip --release-type Dev --db-sync None --environment <URL>` | **96–112 s a module, six runs** (110.5, 98.4, 96.3, 112.0, 111.3 and 112.0 s), after pac's sign-in; the AOS restarts, and the first call to the module's entity after it took 28.4 s. **A changed build arrives:** a test method added to the test module passed on the UDE right after its deploy, and was gone after the revert was deployed |
| Deploy with a database sync | `ude-deploy.ps1 … -Mode Unified`: `pac package deploy --package TemplatePackage.dll --environment <URL>` (Package Deployer). The sync is the one the package's module definitions ask for: a full sync | **24.6 min** (first deploy of both modules) |
| Database sync only | **Not run:** `pac package db-sync --db-sync Full --environment <URL>`, the explicit form. **Measured:** the bare `pac package db-sync`, which starts a full sync with no prompt | 24.8 min (the bare command, run once by accident; from the environment's operation history) |
| Module sync | `--db-sync Module --modules <Module>`, on `deploy` or `db-sync` | **fails with pac 2.17.1**, twice: pac exits 1 with DBSync `FailedDependency` after 173 s (173.2 and 173.6 s), with the code already applied. pac wraps the list in JSON, Microsoft's sync tool gets `-module "{Modules:[TAG]}"`, and its logger throws `FormatException` on the braces |
| SysTest | the in-AOS runner (`xpp-run-tests`), unchanged | 14 tests: 69.5 s on the first run after the first deploy. 18 tests: 23.4 s, then 18.3 s and 16.5 s warm, and 21 s right after a code-only deploy |
| OData and custom services | `/data/<set>` and `/api/services/…` on the finance and operations URL, with an Azure CLI token or an Entra app (`fno-contract-tests`, `xpp-custom-services`) | `$metadata` before the modules: 54.9 MB in 15.2 s. The first call to the module's entity: 54.3 s after the first deploy, 28.4 s after a code-only deploy. Warm: GET 0.40–0.53 s, POST 0.42 s (4.1 s the first time), DELETE 0.36–0.93 s; a custom service 0.35 s |
| UI | needs an interactive sign-in (below) | |
| Logs | the Dataverse table `msprov_operationhistory` (the *Finance and Operations Package Manager* app's *Operation History*): one row per deploy or sync, with its payload (`msprov_operationproperties`: sync mode, modules, packages) and `operationlogs.zip` in the file column `msprov_logs` (apply-package, sync-modules and the sync error). Those logs name the environment's SQL server and database: keep them private | |

**Pick the deploy by what changed.** The database sync covers more than tables: the incremental sync list in a deploy's payload names tables, views and their extensions, menu items, forms, reports, KPIs and security roles, duties, privileges and policies. So `-Mode Erp` (about 2 minutes a module) is for changed X++ code and labels in objects the environment already has; a new or changed table, view, data entity, menu item, form or security object goes through `-Mode Unified` (about 25 minutes) until module sync works. [pac package]

**After a deploy that adds a data entity, refresh Data management's entity list.** Learn requires it after a code package lands where data management is already used [DM entities]: until it runs, Data management doesn't list the new entity, and an import or export of it fails. On a new UDE, do it after the first deploy too. It is a batch job, and it took 21 and 27 minutes on two 10.0.49 UDEs (observed, 2026-12-15), longer than one call can wait (section 5). Script it as a dev-only step in the test module: add a `DMFEntityRefreshBatch` task to a `BatchHeader` and save it (what *Framework parameters > Entity settings > Refresh entity list* schedules), then poll the `BatchJob` past the record cache (`disableCache(true)`) for up to 14 minutes. When it still runs, the step says so; call it again, and it waits for the same job instead of scheduling another. It passes when the job finished and `DMFEntity` lists your entity.

**What `ude-deploy.ps1` checks, since agents run it unattended:**

- A deploy counts only when pac exits 0 **and** prints its success line: "Deploy completed successfully." (erp) or "Package deployed successfully" (Package Deployer). Every measured success printed it; the failed module syncs didn't.
- Each pac call has a time limit: `-TimeoutMinutes`, 20 for Erp and 60 for Unified by default, and 5 for the sign-in. When it runs out, the script kills pac's process tree and fails. The operation may still be running in the environment: read `msprov_operationhistory` before deploying again. Run once on the UDE with a 0.2-minute limit: no pac process was left, and the deploy pac had started went on in the environment.
- While the environment runs another operation, pac answers with the state `ExternalOrchestration`: "Request cannot be accepted on the host environment with state: ExternalOrchestration" from Package Deployer, `EnvironmentStateInvalid` … "Current state: 'ExternalOrchestration'" from an erp deploy. The script waits a minute and tries again, for up to `-BusyWaitMinutes`.
- When an Erp deploy fails after earlier modules went in, it names the modules deployed and not deployed: the environment then runs a mix of old and new code.
- `-PackageOnly` records the packaged modules in the work folder's `.ude-deploy` marker. `-DeployOnly` refuses a module the package doesn't hold, and in Unified mode anything but the exact packaged set.
- Before packaging, it prints when each module's DLL was written, so a stale build, or another lane's, shows.
- With `-LanesFile <the lanes file>` (optional), it deploys only to the environment that file records for the lane (`-Lane`, by default the work folder's name): `-Environment` must be the entry's `url` or `environmentId`, or is taken from `url` when left out. A lane the file doesn't have, a file it can't read, or another environment stops the run before anything is packaged, and so does `-Lane` without `-LanesFile`; the entry's status is printed. `ude-provision.ps1` writes the file under the account that ran it. When a lane deploys as its own Windows account, the admin copies that lane's entry alone into a file the lane's account can read, and the lane passes its full path: `$env:LOCALAPPDATA` expands only when the shell that starts `powershell` is PowerShell, not over SSH into `cmd.exe`. Stand-in tests only; not run on the build VM yet.

One-time setup, per build VM and lane environment (done once, for one build VM and one UDE):

1. **pac with `package deploy`:** only the .NET Framework build has it. Download the NuGet package `Microsoft.PowerApps.CLI` (2.17.1 was used), check its Authenticode signature (Microsoft Corporation), unzip it, and pass `tools\pac.exe` as `-Pac` (for example `<drive>:\fno-ude\tools\pac\tools\pac.exe`). The dotnet-tool build (`pac` on Linux) doesn't have `package deploy`. [pac package]
2. **A system-assigned managed identity on the build VM** (`az vm identity assign`, 33 s), and in each lane's environment an **application user** for the identity's application ID with **System Administrator**. It was created through the Dataverse Web API: `POST /api/data/v9.2/systemusers` with `applicationid` and the root business unit, then `POST systemusers(<id>)/systemuserroles_association/$ref` to the System Administrator role. The admin center (*Settings > Users + permissions > Application users*) does the same; it wasn't used. System Administrator because Learn requires that role of the account used for development in the environment [Install tools]; a narrower role wasn't tried.
3. `pac auth create --name ude-deploy-mi-<lane> --managedIdentity --environment <Dataverse URL>`: 11.6 s by hand, 6.9–11.2 s in six script runs. `ude-deploy.ps1 -Auth ManagedIdentity` (the default) deletes and creates that one profile on every deploy. It is named after the work folder's last segment, the lane, and the script deletes no profile whose name doesn't start with `ude-deploy-mi-`. pac allows 30 characters in a profile name, so keep the lane's folder name to 16; the script stops before calling pac when the name is longer. A service principal's profile works with `-Auth Profile -ProfileName <name>`: the script selects it and never creates, changes or deletes it.

**The managed identity is System Administrator in every lane's UDE.** Whoever can run code on the build VM can get its token, so:

- add its application user to the lanes' own UDEs only: never to a sandbox, a production environment or any other environment;
- remove that application user when a lane's environment is retired;
- keep sign-in to the build VM to the people and agents who run lanes.

"One UDE per lane" is therefore a convention, not something the identity enforces: a lane on the VM can deploy to another lane's UDE. Give each lane only its own environment's URL, and pass `-LanesFile` so the script checks it.

**Lanes share the build VM:**

- **PackagesLocalDirectory is shared.** `xpp-build` writes `<PackagesLocalDirectory>\<Module>\bin`, and `ude-deploy.ps1` packages from there, so two lanes building the same module deploy each other's binaries. Build and package a module under one lock, one lane at a time, from the build until `-PackageOnly` or the deploy has packaged it. A lane that needs its own copy builds into its own folder and passes `-PackagesRoot`.
- **One work folder per lane**, `<drive>:\fno-ude\<lane>`: the managed identity's profile is named after it, so lanes don't replace each other's profile. The name prefix is the only separation: two lanes' folders with the same name, or `-ProfileName` set to another lane's profile, share one profile.
- **pac keeps its profiles per Windows user**, in `%LOCALAPPDATA%\Microsoft\PowerAppsCli\` (`authprofiles_v2.json`, with `usersettings.json`): cached tokens and, for a service principal, what pac needs to sign in as it. The active profile is per Windows user too, so lanes that share a Windows account should all use `-Auth ManagedIdentity`; a lane with a service principal's profile uses its own Windows account. Never copy that folder into a work folder or a repository.

Traps, each hit once:

- **The package needs a platform version.** `CreateMetadataPackage` leaves `/HotfixInstallationInfo/PlatformVersion` empty, ModelUtil copies it into each module's `fnomoduledefinition.json`, and Package Deployer fails with "Validating Finance and Operations Module Details … General Failure" ("Value cannot be null. Parameter name: v1" in its log). `ude-deploy.ps1` writes the version of the VM's `ModelUtil.exe`.
- **`--package-type erp` takes a module zip** (`unified\PackageAssets\<module>_<version>_managed.zip`), not `TemplatePackage.dll`: with the DLL, pac fails with "End of Central Directory record could not be found".
- **A bare `pac package db-sync` is a full sync** of the whole environment (24.8 min, run once by accident). Pass `--db-sync` every time.
- **No test modules needed for SysTest classes:** the test module references Test Essentials but uses only the `SysTest*` classes, which are in Application Foundation; it deployed and ran on a UDE provisioned without test modules. A test model that calls code from the test modules isn't covered by this.
- **Compile against the environment's version when it matters:** the VM's metadata is 10.0.46, so code that needs an API added later won't compile there. Visual Studio's *Connect to Dataverse* (section 3) downloads the environment's own metadata.

Rules: build from the lane's own worktree, then package and deploy under the same lock, to the lane's environment only; keep model and module names equal for new models (`module name = model name`); keep what's deployed in git, since switching branches and deploying can leave the environment inconsistent. [Inner loop] [pac package] [FAQ]

Not verified on a UDE: Visual Studio's *Deploy models* and *Build models* with "Deploy to connected online environment", `pac package compile`, `pac package init`, `pac package db-sync --db-sync Full`, and a deploy with `--db-sync Incremental` (it also needs `--argument-file`). [pac package]

### The web client on a UDE needs an interactive sign-in

Measured on 2026-12-11: a UDE's finance and operations host answers every web-client request with a 302 to Microsoft Entra's OpenID Connect sign-in (`response_type=code id_token`), even when the request carries a valid bearer token for the environment. The same token works for OData and custom services. On a 10.0.46 cloud-hosted dev VM the bearer header alone signs Playwright in (`xpp-ui-test`), so that UI loop doesn't carry over. **Until someone decides on a UI account, keep UI checks on the dev VM**, and report the UDE UI loop as "needs an interactive sign-in".

What a dedicated UI-test account would take (not set up; the decision belongs to the tenant's admins):

- A Microsoft Entra user with no Microsoft 365 licence, used for nothing but UI tests. Not someone's own account: a saved session signs in to every app its account can open.
- In each lane's UDE, a finance and operations user for that account (Alias = its UPN, `NetworkDomain` `https://sts.windows.net/`), holding only the roles under test.
- A Conditional Access policy that lets the account sign in to the finance and operations app and nothing else.
- One interactive sign-in with MFA in a Playwright browser by the person who holds the account's MFA: `npx -y playwright@<the repo's version> open --save-storage <state.json> "<fnoUrl>/?cmp=<company>"`, then close the window once the dashboard shows.
- The saved state (cookies for the Entra sign-in and the finance and operations host) on the agent box in `~/.config/verosoft/fno/`, mode 600, never committed or printed. Playwright loads it with `storageState`. It lasts as long as Entra's session lifetime and conditional access allow; a sign-in-frequency policy brings the sign-in back.
- Traces, HAR files and videos from a signed-in run carry the same cookies and tokens: keep them on the agent box, never in git or a PR attachment.

## 5. Limits to plan around

- One AOS, no scaling: no performance tests, no large data migrations. [Types] [FAQ] It runs on Azure SQL, though, as sandboxes and production do, so a statement sent once a row costs a round trip there that a dev VM's local SQL Server hides: count statements on a UDE, and give its time bounds room (`xpp-performance`).
- **The gateway answers 504 after 960 s** while the call goes on running in the AOS (observed on 10.0.49 UDEs, 2026-12-15, on custom service calls: the SysTest runner; OData passes the same gateway, not measured). Keep each unattended call under 16 minutes (split test runs: `xpp-run-tests`), run longer work as a batch job and poll it, and after a 504 don't start the same work again until the first call has ended.
- **Warm up after a deploy, a sync or an AOS restart.** The first heavy call can pass the 960 s on its own: a first posting test and a first purchasing suite each ended in a 504 after 961 s, and the warm rerun of the first took under a minute a test (observed on a 10.0.49 UDE, 2026-12-17). First calls after a sync deploy there: an OData read 65 s, a purchase order 195 s, a requisition submit 224 s, a product receipt 619 s; warm, 1 to 36 s. Each kind of call warms only itself: reading the entity sets doesn't warm a save, and a call that is refused warms no further than its checks. So:
  1. make one call of each kind the suite makes, until each answers;
  2. run the suite;
  3. rerun what ended in a 502 or 504 **once**, after the first call has ended. Report both runs.
- While the AOS restarts or is overloaded, the gateway answers 502 or 504 within seconds. That says nothing about the code: wait for one good answer, then run again.
- **An AOS can stay silent after a deploy.** After one code-only deploy, a one-row read got no answer at all for about 40 minutes, until the same build was deployed again (5 minutes; observed once on a 10.0.49 UDE). A slow start is different: it answers, late, and gets faster. When a one-row read still gets no status line after 15 minutes, deploy the same build again instead of looking for the fault in the code.
- Service protection limits apply: HTTP 429 with `Retry-After`. [FAQ]
- The application and platform version is the template's (pac has preview `--app-version`/`--platform-version` to pin). Don't plan on choosing it: "We currently don't have the capability to provision or update the environment to a specific runtime update or version." Its advice for a matching version: "we suggest using the environment copy feature to get your unified development environment on the same version as the sandbox or production environments". [FAQ] A create that named an application version in the provisioning app's parameters was accepted and got that version (observed once, 2026-12), which doesn't prove that the parameter did it. Read the version after the create. Keep the Visual Studio extension at the environment's version. [pac admin] [Inner loop]

## References (Microsoft Learn, read 2026-12-10)

- [Types] Unified environment types and templates: https://learn.microsoft.com/power-platform/admin/unified-experience/unified-environment-types-and-templates
- [Tutorial] Provision a new environment with an ERP-based template: https://learn.microsoft.com/power-platform/admin/unified-experience/tutorial-deploy-new-environment-with-erp-template
- [Install tools] Install and configure development tools (UDE): https://learn.microsoft.com/power-platform/developer/unified-experience/finance-operations-install-config-tools
- [Inner loop] Write, deploy, and debug X++ code (UDE inner loop): https://learn.microsoft.com/power-platform/developer/unified-experience/finance-operations-innerloop
- [FAQ] Unified developer experience FAQ: https://learn.microsoft.com/power-platform/developer/unified-experience/finance-operations-faq
- [pac admin] Power Platform CLI `pac admin`: https://learn.microsoft.com/power-platform/developer/cli/reference/admin
- [pac auth] Power Platform CLI `pac auth`: https://learn.microsoft.com/power-platform/developer/cli/reference/auth
- [pac package] Power Platform CLI `pac package`: https://learn.microsoft.com/power-platform/developer/cli/reference/package
- [Create env] Create and manage environments (capacity prerequisites): https://learn.microsoft.com/power-platform/admin/create-environment
- [F&O capacity] Finance and operations storage capacity: https://learn.microsoft.com/power-platform/admin/finance-operations-storage-capacity
- [Capacity] Dataverse capacity-based storage details (overage stages): https://learn.microsoft.com/power-platform/admin/capacity-storage
- [Recover] Recover a recently deleted environment (7 days for a sandbox): https://learn.microsoft.com/power-platform/admin/recover-environment
- [Tenant capacity] Power Platform API, Get Tenant Capacity Details: https://learn.microsoft.com/rest/api/power-platform/licensing/tenant-capacity-details/get-tenant-capacity-details
- [Locations API] Power Platform API, Get Supported Locations: https://learn.microsoft.com/rest/api/power-platform/environmentmanagement/environment-provisioning/get-supported-locations
- [Templates API] Power Platform API, Get Provisioning Templates: https://learn.microsoft.com/rest/api/power-platform/environmentmanagement/environment-provisioning/get-provisioning-templates
- [Currencies API] Power Platform API, Get Provisioning Currencies: https://learn.microsoft.com/rest/api/power-platform/environmentmanagement/environment-provisioning/get-provisioning-currencies
- [Provision API] Power Platform API, Provision New Environment: https://learn.microsoft.com/rest/api/power-platform/environmentmanagement/environment-provisioning/provision-new-environment
- [PS create] `New-AdminPowerAppEnvironment`: https://learn.microsoft.com/powershell/module/microsoft.powerapps.administration.powershell/new-adminpowerappenvironment
- [PS templates] `Get-AdminPowerAppCdsDatabaseTemplates`: https://learn.microsoft.com/powershell/module/microsoft.powerapps.administration.powershell/get-adminpowerappcdsdatabasetemplates
- [LCS freeze] Lifecycle Services project creation freeze (updated 2026-12-04): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/lifecycle-services/lcs-project-creation-freeze
- [DM entities] Data entities overview (Refresh entity list after deploying code packages; read 2026-12-15): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/data-entities
- Not on Learn as of 2026-12-10: how many UDEs one licence allows beyond the capacity rule; what *Is Disabled* in `list-app-templates` means exactly (the script treats it as "not available"; the admin API gives a reason such as `DynamicsEntitlementMissing`); the JSON fields `pac admin list --json` returns; the admin API's environment list (`api.bap.microsoft.com`), which the PowerShell module also calls and whose shape the script takes from a real tenant. Templates and currencies **are** on Learn, in the Power Platform API ([Templates API], [Currencies API]); the script still reads the admin API's versions, whose shapes were measured on that tenant, and switching to the documented calls means measuring them first.
