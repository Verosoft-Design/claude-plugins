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

Names must be **globally unique and under 20 characters**; the script checks length and characters. After a create it checks that the environment got the domain it asked for; a lane whose URL it can't read is marked "URL unknown" rather than guessed at. It records lane → environment name, ID, Dataverse URL (`url`, for pac and Visual Studio), finance and operations URL (`fnoUrl`, for OData, custom services and the web client; `-Tool Api` only, from `finOpsMetadata`), developer and status in `%LOCALAPPDATA%\fno-ude\ude-lanes.json` (or `-LanesFile`), keeping the entries of lanes not in the run. That file has tenant-specific URLs: the script refuses a path inside a git work tree unless git ignores it. Give each lane only its own entry. Provisioning takes a while; `EnvironmentNotInReadyState` on a later operation means wait and retry. [FAQ]

Remove a lane's environment when the lane ends: `pac admin delete --environment <id>` or `Remove-AdminPowerAppEnvironment -EnvironmentName <guid>`. [pac admin] [Tutorial]

Status: **provisioning with `-Tool Api` is verified; pac and `-Tool PowerShell` are pending.** On 2026-12-10, `-Tool Api` from PowerShell 7 on Linux created one UDE (`D365_FinOps_Finance`, no demo data) in a real tenant: the create was accepted at once, and the environment was `Succeeded` with `finOpsMetadata` 2 hours 58 minutes later (the operation's `Run` stage took nearly all of it), with the domain it asked for. Its finance and operations URL answered OData and custom-service calls with the creator's Azure CLI token, with one legal entity (`dat`). Deleting two older sandboxes took about 5 minutes; they then appear under the admin API's `deletedEnvironments` with `softDeletedTime` and `Recover` allowed, and Learn keeps a deleted sandbox recoverable for 7 days. [Recover] `tests/test_ude_provision.py` runs the script against a stand-in `pac`, a stand-in PowerShell module whose objects have the shape module 2.0.220 returns, and, for `-Tool Api`, a fake `az` and a local HTTP server answering with the shapes that tenant returned. They run under PowerShell 7 with the edition check off, so the handling of pac's stderr under Windows PowerShell 5.1 is untested. pac's JSON output isn't documented field by field, so the script matches environments by display name and reads type and URL from the usual field names.

## 3. Set up a lane on the build VM

Per lane, as that lane's own Windows account (Visual Studio keeps one active metadata configuration and one connection per instance, and the downloaded metadata lives under the user's `AppData\Local\Microsoft\Dynamics365\<version>`): [Install tools] [Inner loop]

1. Visual Studio 2022 with .NET desktop development and the Modeling SDK, the **Power Platform Tools** extension, SQL LocalDB; 16 GB free disk. [Install tools]
2. *Tools > Connect to Dataverse*, sign in as the lane's account, pick **the lane's environment**. Accept the download of the finance and operations assets (`PackagesLocalDirectory.zip`, the cross-reference database backup, the VSIX); *Auto setup* creates the metadata configuration. Name the configuration after the lane.
3. Point *Configure Metadata > custom metadata folder* at the lane's git worktree, so lanes don't build each other's code.
4. `pac auth create --name <lane> --environment <lane environment URL>` (or a service principal: `--applicationId`, `--clientSecret`/`--certificateDiskPath`, `--tenant`), then `pac auth select --name <lane>`. **Always pass `--environment` explicitly** to pac commands anyway; never rely on the selected profile. [pac auth]
5. Point the d365fo MCP (`fno-vm-setup`) at the lane's metadata folders, and the Playwright MCP at the lane's finance and operations URL (`fnoUrl` in the lanes file, `https://<domain>.operations.dynamics.com/`), not the Dataverse URL `pac auth` takes.
6. Record the lane's environment in the repo's local, git-ignored settings (`.claude/fno-vm.json` or the session context), not in committed files.

## 4. Build, deploy, sync (per lane, to its own environment)

| Step | How | Verified |
| --- | --- | --- |
| Build | Visual Studio *Dynamics 365 > Build models*, or `pac package compile --package-type erp --model <Model>` (preview; compiles, builds labels, runs BP unless `--skip-bp`) | pending |
| Deploy | Visual Studio *Deploy models* (optionally with sync), *Build models* with "Deploy to connected online environment", or `pac package deploy --package-type erp --environment <id or URL> --package <zip> --db-sync Module --modules <Module>` (needs the .NET Framework build of pac). `--db-sync Incremental` also needs `--argument-file <IncrementalSyncParameters JSON>` | pending |
| DB sync only | Visual Studio *Synchronize database* (long), or `pac package db-sync --db-sync Module --modules <Module> --environment <id or URL>` (preview) | pending |
| Project file | `pac package compile` without `--model`, and solution-mode deploy without `--package`, read the models from the solution's `.erp/xpp.json`; `pac package init --package-type erp --model <Model>` scaffolds an X++ package project (preview; the reference page doesn't list the files it writes) | pending |
| SysTest | deploy the test model with the in-AOS runner (`xpp-run-tests`); needs Application Foundation and Test Essentials (`--enable-test-modules` at provisioning) | pending |
| Logs | *Finance and Operations Package Manager* app > *Operation History* in the environment; `Microsoft.PowerPlatformVSExtension*.log` on the VM | pending |

Rules: deploy only from the lane's worktree to the lane's environment; keep model and module names equal for new models (`module name = model name`); keep what's deployed in git, since switching branches and deploying can leave the environment inconsistent. [Inner loop] [pac package] [FAQ]

The commands above are written from Learn and the CLI reference and stay **verified: pending** until a lane runs them on a real UDE. On a 10.0.46 dev VM, build, sync, AOS recycle, SysTest, UI and OData are verified (`xpp-feedback-loops`). Three of them need only the environment URL and a token, so they should carry over to UDE unchanged: SysTest through the in-AOS runner (`xpp-run-tests`), Playwright with a bearer token (`xpp-ui-test`) and OData.

## 5. Limits to plan around

- One AOS, no scaling: no performance tests, no large data migrations. [Types] [FAQ]
- Service protection limits apply: HTTP 429 with `Retry-After`. [FAQ]
- The application and platform version is the template's (pac has preview `--app-version`/`--platform-version` to pin). Keep the Visual Studio extension at the environment's version. [pac admin] [Inner loop]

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
- Not on Learn as of 2026-12-10: how many UDEs one licence allows beyond the capacity rule; what *Is Disabled* in `list-app-templates` means exactly (the script treats it as "not available"; the admin API gives a reason such as `DynamicsEntitlementMissing`); the JSON fields `pac admin list --json` returns; the admin API's environment list (`api.bap.microsoft.com`), which the PowerShell module also calls and whose shape the script takes from a real tenant. Templates and currencies **are** on Learn, in the Power Platform API ([Templates API], [Currencies API]); the script still reads the admin API's versions, whose shapes were measured on that tenant, and switching to the documented calls means measuring them first.
