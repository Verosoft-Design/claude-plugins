---
name: fno-vm-setup
description: Prepare a Dynamics 365 F&O cloud-hosted dev VM (LCS, Windows Server) for coding agents. Installs Node, Python, d365fo.tools, the d365fo-mcp-server with its symbol index and cross-reference settings, the Playwright MCP, and SSH access, records the VM in .claude/fno-vm.json, and copies a build VM to make a second one (restore point, own Tailscale node, rename, hosts guard). Every install step needs the owner's yes.
disable-model-invocation: true
argument-hint: "[check|install|copy|record]"
---

# Set up an F&O dev VM for agents

> We develop on UDE, not on LCS cloud-hosted VMs (our decision, 2026-12-10; Microsoft froze new LCS projects on 2026-02-16 but existing ones keep working: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/lifecycle-services/lcs-project-creation-freeze). For new work, provision one UDE environment per agent lane with `fno-ude`, and use this skill for the tools on the Windows build VM (Node, Python, d365fo.tools, the MCP, SSH).

X++ only compiles on a machine with PackagesLocalDirectory (PLD): there is no Linux compiler and no language server. Agents build, sync, test and drive the UI on the dev VM, and read and edit from anywhere.

**Every install, service or config change on the VM needs the owner's explicit yes, step by step.** Never restart the AOS, IIS, SQL or the VM, and never change Windows settings, without being asked. Record only **names** of secrets, never values.

What follows was done on a 10.0.46 cloud-hosted VM (Windows Server 2022, VS 2022 17.14) on 2026-10-29, with the results noted.

## 1. Check what's there

```powershell
Get-PSDrive -PSProvider FileSystem | Select-Object Name, Used, Free   # C: is small on LCS VMs (~9 GB free): put tools on a data drive
Test-Path <drive>:\AosService\PackagesLocalDirectory\Bin\xppc.exe
Get-ChildItem <PLD>\Bin -Filter *.exe | Where-Object Name -match 'xpp|Sync|LabelC|SysTest'   # 10.0.46: SysTestConsole.17.0.exe
Get-Command node, python, py, git -ErrorAction SilentlyContinue
```

## 2. Install (on a data drive, e.g. `<drive>:\agent-tools`)

| Tool | How | Notes |
| --- | --- | --- |
| Node 24 LTS | zip to `agent-tools\nodejs`, on machine PATH | set `NPM_CONFIG_PREFIX` and `NPM_CONFIG_CACHE` on the data drive |
| Python 3 | `agent-tools\python313`, on PATH | the hooks find `py -3` or `python`; there is no `python3.exe` |
| d365fo.tools | `Install-Module d365fo.tools -Scope AllUsers` | 0.7.36 has build, sync and BP cmdlets; no SysTest cmdlet |
| d365fo-mcp-server | `npm i -g d365fo-mcp`, then `D365FO_MCP_YES=1 d365fo-mcp setup`, or a git checkout plus `npm ci`, `npm run build` | its C# bridge builds against the VM's F&O DLLs |
| Claude Code | `npm i -g @anthropic-ai/claude-code` | the native installer has an open startup-hang issue on Server 2022; sign in per Windows user |
| Playwright MCP | `npm i -g @playwright/mcp`, browsers with `PLAYWRIGHT_BROWSERS_PATH` on the data drive | see `xpp-ui-test` |
| OpenSSH Server | Windows capability, key-only, PowerShell default shell | not reachable from the internet; use a private network such as Tailscale |

Hold Codex back on the VM: its sandbox fails when started from an OpenSSH session.

## 3. Configure the MCP server

`config\d365fo-mcp.json` (set `D365FO_CONFIG` to it):

```json
{
  "environment": { "type": "traditional", "packagePath": "<PLD>", "customModels": ["<Model name>"] },
  "workspace": { "modelName": "<Model name>", "path": "<PLD>\\<Module>\\<Model name>" },
  "naming": { "prefix": "<PFX>" },
  "index": { "extractMode": "all", "includeLabels": true, "labelLanguages": ["en-US"] },
  "bridge": { "xrefDbName": "DYNAMICSXREFDB" }
}
```

- `bridge.xrefDbName` turns `find_references` from a name scan into exact code-plus-metadata results. Check the database exists first, read-only: `sqlcmd -E -S localhost -Q "SELECT name FROM sys.databases"`. `sqlcmd` lives under `C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn`.
- **Build the index in the background:** a scheduled task running the server's index build. On 10.0.46 (16 cores) it indexed 1,153,870 symbols and 1,055,152 labels in 42 minutes, including metadata extraction. Then run `d365fo-mcp doctor` (or `node dist\cli\index.js doctor` in a checkout), which should say "No blocking problems found".
- Known 1.21.0 quirks: module vs model name in `run_bp_check` and `build_d365fo_project`, `run_systest_class` not finding `SysTestConsole.17.0.exe`, and `run_bp_check` compiling labels. See `${CLAUDE_PLUGIN_ROOT}/reference/d365fo-mcp.md`.

**Register it for Claude Code on the VM** (per Windows user). The plugin's `.mcp.json` starts it through `mcp-launch.mjs`, which needs `D365FO_MCP_ENTRY` (a checkout's `dist\index.js`) or the global npm install, plus `D365FO_CONFIG`, as machine environment variables. Without the plugin, use flags rather than JSON (PowerShell 5.1 strips the quotes): `claude mcp add --scope user d365fo -e D365FO_CONFIG=<config> -e MCP_SERVER_MODE=full -- node <checkout>\dist\index.js`.

## 4. Remote access gotchas (PowerShell 5.1 over SSH)

- Native commands lose double quotes in their arguments. Write JSON arguments to files.
- `powershell -Command -` with the script on stdin **silently skips multi-line blocks** (`foreach { … }` across lines). Send scripts as `-EncodedCommand` (UTF-16LE, base64), or copy a `.ps1` over and use `-File`.
- `az vm run-command` blocks until every child process exits. Never start something that waits (`tailscale up` without `--timeout`).

## 5. Your own module, beside other people's (verified 2026-12-10)

On a VM where another package holds someone's uncommitted work, keep new work in **its own module** and build, sync and test only that one (`xpp-build`, `xpp-db-sync`, `xpp-run-tests`). Done on a 10.0.46 dev VM:

- The module's source lives in a checkout on the VM (a folder the agent box mirrors with `rsync` or `scp`: 2 s), in the PackagesLocalDirectory layout: `Descriptor\<Module>.xml` and `<Module>\Ax*`.
- `<PLD>\<Module>` is a **junction** to that folder, so the compiler, the AOS and Visual Studio see the package:

  ```powershell
  New-Item -ItemType Junction -Path <PLD>\<Module> -Target <the package folder in the checkout>
  ```
- To remove the module: drop its views and tables (`xpp-db-sync`, drop mode), remove the junction (`cmd /c rmdir <PLD>\<Module>`, which leaves the target alone), recycle the AOS.
- Change nothing else: IIS settings, SQL beyond your module's tables, Windows settings, Microsoft's files in `<PLD>\bin`.
- A new object's name must be free in **every** package, and the old model may already use your prefix. Search the packages (the MCP's `search`, or a file search over `<PLD>\*\*\Ax*\<Name>.xml`, about 1.5 minutes) before creating it.

**Start and stop an Azure dev VM:** `az vm start` took 2 min 43 s, and SSH answered about a minute later; the AOS, IIS and SQL start with Windows, and the first OData call rebuilds `$metadata` (about 2 minutes). `az vm deallocate` blocks for about 12 minutes: run it in the background, or with `--no-wait` and poll the power state. Deallocate whenever you stop, even after a failure.

## 6. A second build VM: copy the first

When lanes queue on one build VM's lock, copy it. Done once, from a 10.0.46 LCS dev VM in Azure (2026-12-15); every step below needs the owner's yes, like section 2.

- **One restore point, under a short lock.** Hold the original's lock with nothing building, syncing or deploying, take one VM restore point, and release the lock (held 2 min 17 s; the restore point took 93 s). Make a disk from each disk restore point and attach them at the same LUNs. A restore point snapshots every disk together [Restore points]. Snapshots taken disk by disk don't fit together when the data disks are one striped Storage Spaces pool, as on this VM. Azure refused a crash-consistent restore point of the running VM, so it was application-consistent (VSS). Delete the restore point once the copy builds.
- **A new Tailscale node, never the original's.** The copied disk carries the original's node identity (`C:\ProgramData\Tailscale\server-state.conf`, with its keys), and the service connects at boot: two machines on one node key [Tailscale duplicates]. Boot the copy with outbound internet denied on its NIC, delete that state through `az vm run-command`, then allow outbound and sign the copy in as a node of its own. Never run `tailscale logout` on the copy: it logs the original out.
- **`Rename-D365ComputerName` leaves the old name behind.** The d365fo.tools cmdlet renamed Windows, SQL Server's own name (`@@SERVERNAME`) and the SSRS database connection [Rename]. The AOS `web.config` still named the old computer in five keys (`DataAccess.DbServer`, `DataAccess.ReadOnlySecondaryDbServers`, `BiReporting.DWServer` and two `PersistentVirtualMachineIPAddress` keys), and `<PLD>\bin\DynamicsDevConfig.xml` in one (the cross-reference database server). Point all six at the copy, keep the old files, restart, then check `@@SERVERNAME`, that the AOS answers, and that the batch service registered the copy as a batch server of its own.
- **A hosts guard, so the copy never reaches the original's SQL.** The VNet's DNS, and Tailscale's section of the hosts file, resolve the original's computer name to the original. Map that name to `127.0.0.1` in the copy's hosts file, above Tailscale's section. Then a setting the rename missed points at the copy itself, not at the original's database.
- **The F&O host name still resolves to the original.** The copy keeps the environment's URL, which points at the original's load balancer. To reach the copy's AOS, keep the host name and swap the address: `curl --connect-to <fno-host>:443:<copy-address>:443`, Chromium's `--host-resolver-rules="MAP <fno-host> <copy-address>"`. A browser, or a tool that resolves the name itself, lands on the original: make such tools refuse a lane that holds the copy, so they never test the wrong VM quietly.
- **The security agent's onboarding is copied too.** Defender for Endpoint's onboarding comes with the disk, so the copy can show as the same device as the original [Defender clones]. Tell whoever runs it, and re-onboard the copy if they ask.
- **The rest:** new ssh host keys (`ssh-keygen -A`; the admin user and `administrators_authorized_keys` come with the copy, so the same key opens both); the copy's own managed identity, added as an application user to every lane's UDE (`fno-ude` section 4; a copied managed-identity pac profile signs in as the VM that runs it); LCS's diagnostics client (`LCSDiagnosticClientService`) disabled, since it would report as the original's environment; one lock per VM, and a build that stays on the VM that made it.

References: [Restore points] https://learn.microsoft.com/azure/virtual-machines/virtual-machines-create-restore-points; [Defender clones] https://learn.microsoft.com/defender-endpoint/configure-endpoints-vdi ("Cloning an onboarded image can duplicate its senseGuid"); [Tailscale duplicates] https://tailscale.com/docs/reference/troubleshooting/network-configuration/multiple-devices-same-100-x-ip-address; [Rename] https://github.com/d365collaborative/d365fo.tools/wiki/Rename-D365ComputerName (all read 2026-12-15).

## 7. Record

Write `.claude/fno-vm.json` in the repo, after showing it to the user:

```json
{
  "kind": "lcs-cloud-hosted",
  "version": "10.0.46",
  "url": "https://<environment URL as LCS shows it>/",
  "packagesRoot": "<drive>:\\AosService\\PackagesLocalDirectory",
  "module": "<Module>",
  "model": "<Model name>",
  "company": "usmf",
  "ssh": "<ssh config host alias>",
  "mcpConfig": "<path to d365fo-mcp.json on the VM>"
}
```

No passwords, keys or tokens. In a public repo, keep this file out of git; the URL and host alias identify the environment.
