---
name: fno-ude
description: Develop Dynamics 365 F&O X++ on unified developer environments (UDE) in Power Platform, one environment per agent lane, with a Windows build VM - a capacity check and a one-time provisioning script for a Power Platform admin (pac CLI or PowerShell), per-lane accounts, pac auth profiles and Visual Studio metadata configurations, deploying and syncing to the lane's own environment. Use when setting up agent lanes for F&O, provisioning or targeting a UDE, or replacing LCS cloud-hosted dev VMs.
argument-hint: "[capacity|provision|lane-setup|deploy]"
disable-model-invocation: true
---

# Unified developer environments, one per agent lane

LCS cloud-hosted dev VMs are gone (Lifecycle Services closed in November 2026). Development now targets a **UDE**: a Power Platform *Sandbox* environment created from a `D365_FinOps_*` template with developer tools enabled. A UDE runs one AOS with no scaling and is **meant for a single developer**; a Sandbox created without dev tools can't be turned into one later, and the reverse. [Types] [FAQ]

The layout this skill sets up:

- **One UDE per agent lane.** Lanes never share an environment: two developers (or agents) deploying to one UDE overwrite each other's work. [Inner loop]
- **One Windows build VM** in Azure for compiling, holding the downloaded F&O metadata, the xref database and the d365fo MCP. Each lane has its own Windows account on it, so each has its own Visual Studio metadata configuration and its own connection.
- Everything the agents run is scripted; **provisioning happens once, by a Power Platform administrator**, not by the agents.

## 1. Capacity check (admin, before anything else)

Each new environment needs at least **1 GB of available Operations database capacity and 1 GB of Dataverse database capacity**; that is Microsoft's minimum, and a working UDE grows past it. Read the available numbers in the Power Platform admin center: *Licensing > Capacity add-ons > Summary*, and the *Finance and Operations* page for the operations database. [Create env] [F&O capacity]

- Learn documents **no API or cmdlet that returns tenant capacity**, so `scripts/ude-provision.ps1` takes the available numbers as parameters (`-AvailableOperationsDbGB`, `-AvailableDataverseDbGB`) and multiplies the lane count by `-PerEnvironmentGB` (default 1; set it to what an existing UDE actually uses).
- It also lists the environments that already have finance and operations apps (`pac admin list --application msdyn_FinanceAndOperationsProvisioningAppAnchor`), and reuses any whose name matches a lane.
- Going over capacity triggers Microsoft's overage stages (restrictions, then blocked sign-in to sandboxes). Don't provision into a tenant that's already over. [Capacity]

## 2. Provision (admin, once)

Prerequisites: a licence that allows the template (Dynamics 365 Finance, Supply Chain Management, Project Operations, or *Dynamics 365 Operations Application Partner Sandbox* for partners); the admin holds Power Platform Administrator or Dynamics 365 Administrator; **Windows PowerShell 5.1**, not PowerShell 7. [Tutorial] [FAQ]

```powershell
# dry run: checks capacity, names and existing environments, changes nothing
powershell -NoProfile -File scripts\ude-provision.ps1 -Lanes lane1,lane2,lane3 -NamePrefix <prefix> `
  -Region <region> -AvailableOperationsDbGB <n> -AvailableDataverseDbGB <n> -PerEnvironmentGB <n>

# provision (inside a Windows PowerShell session, so -Developers can be a hashtable)
.\scripts\ude-provision.ps1 -Lanes lane1,lane2,lane3 -NamePrefix <prefix> -Region <region> `
  -AvailableOperationsDbGB <n> -AvailableDataverseDbGB <n> -PerEnvironmentGB <n> `
  -Developers @{ lane1 = '<upn>'; lane2 = '<upn>'; lane3 = '<upn>' } -TestModules -Apply
```

What it runs, per lane, with the Power Platform CLI (default):

- `pac admin create --name <prefix>-<lane> --type Sandbox --domain <prefix>-<lane> --templates D365_FinOps_Finance --enable-dev-tools [--enable-test-modules] [--enable-demo-data] --region <region> | --macro-region <id> --json`. `--enable-dev-tools`, `--enable-test-modules` and `--enable-demo-data` are **preview** flags. `--macro-region` (asia-pacific, emea, eu-efta, europe-uk, north-america, the-americas) is for tenants that answer `MacroRegionRequired`. [pac admin]
- `pac admin assign-user --environment <id> --user <upn> --role "System Administrator"` for the lane's account (the Visual Studio tools need System Administrator in the environment). [pac admin] [Install tools]
- `-Tool PowerShell` uses Learn's tutorial instead: `Install-Module Microsoft.PowerApps.Administration.PowerShell`, `Add-PowerAppsAccount -Endpoint prod`, `New-AdminPowerAppEnvironment -DisplayName <name> -EnvironmentSku Sandbox -Templates D365_FinOps_Finance -TemplateMetadata <PostProvisioningPackages: msdyn_FinanceAndOperationsProvisioningAppAnchor, "DevToolsEnabled=true">` `-LocationName <region> -ProvisionDatabase`. No macro region there. [Tutorial]

Names must be **globally unique and under 20 characters**; the script checks length and characters. It writes `ude-lanes.json` (lane → environment name, ID, URL, developer, status). That file has tenant-specific URLs: keep it **out of public repositories** and give each lane only its own entry. Provisioning takes a while; `EnvironmentNotInReadyState` on a later operation means wait and retry. [FAQ]

Remove a lane's environment when the lane ends: `pac admin delete --environment <id>` or `Remove-AdminPowerAppEnvironment -EnvironmentName <guid>`. [pac admin] [Tutorial]

Status: the script is written from Learn and **verified: pending** (not yet run against a tenant). pac's JSON output isn't documented field by field, so it matches environments by display name.

## 3. Set up a lane on the build VM

Per lane, as that lane's own Windows account (Visual Studio keeps one active metadata configuration and one connection per instance, and the downloaded metadata lives under the user's `AppData\Local\Microsoft\Dynamics365\<version>`): [Install tools] [Inner loop]

1. Visual Studio 2022 with .NET desktop development and the Modeling SDK, the **Power Platform Tools** extension, SQL LocalDB; 16 GB free disk. [Install tools]
2. *Tools > Connect to Dataverse*, sign in as the lane's account, pick **the lane's environment**. Accept the download of the finance and operations assets (`PackagesLocalDirectory.zip`, the cross-reference database backup, the VSIX); *Auto setup* creates the metadata configuration. Name the configuration after the lane.
3. Point *Configure Metadata > custom metadata folder* at the lane's git worktree, so lanes don't build each other's code.
4. `pac auth create --name <lane> --environment <lane environment URL>` (or a service principal: `--applicationId`, `--clientSecret`/`--certificateDiskPath`, `--tenant`), then `pac auth select --name <lane>`. **Always pass `--environment` explicitly** to pac commands anyway; never rely on the selected profile. [pac auth]
5. Point the d365fo MCP (`fno-vm-setup`) at the lane's metadata folders, and the Playwright MCP at the lane's environment URL.
6. Record the lane's environment in the repo's local, git-ignored settings (`.claude/fno-vm.json` or the session context), not in committed files.

## 4. Build, deploy, sync (per lane, to its own environment)

| Step | How | Verified |
| --- | --- | --- |
| Build | Visual Studio *Dynamics 365 > Build models*, or `pac package compile --package-type erp --model <Model>` (preview; compiles, builds labels, runs BP unless `--skip-bp`) | pending |
| Deploy | Visual Studio *Deploy models* (optionally with sync), *Build models* with "Deploy to connected online environment", or `pac package deploy --package-type erp --environment <id or URL> --package <zip> --db-sync Incremental` (needs the .NET Framework build of pac) | pending |
| DB sync only | Visual Studio *Synchronize database* (long), or `pac package db-sync --db-sync Module --modules <Module> --environment <id or URL>` (preview) | pending |
| SysTest | deploy the test model; needs Application Foundation and Test Essentials (`--enable-test-modules` at provisioning) | pending |
| Logs | *Finance and Operations Package Manager* app > *Operation History* in the environment; `Microsoft.PowerPlatformVSExtension*.log` on the VM | pending |

Rules: deploy only from the lane's worktree to the lane's environment; keep model and module names equal for new models (`module name = model name`); keep what's deployed in git, since switching branches and deploying can leave the environment inconsistent. [Inner loop] [pac package] [FAQ]

The commands above are written from Learn and the CLI reference. **Build, sync, SysTest and UI loops stay "verified: pending"** until another worker proves them on a real UDE; `xpp-feedback-loops` will then carry the exact commands.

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
- Not on Learn as of 2026-12-10: an API or cmdlet for tenant capacity; how many UDEs one licence allows beyond the capacity rule.
