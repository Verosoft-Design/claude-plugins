<#
.SYNOPSIS
One-time provisioning of unified developer environments (UDE) for Dynamics 365 finance and
operations apps: one environment per agent lane. Run by a Power Platform administrator.

.DESCRIPTION
For each lane name, creates a Sandbox environment from a D365_FinOps template with developer
tools enabled (that's what makes it a UDE), assigns the lane's developer account the System
Administrator role, and records lane -> environment in a lanes file for the agents.

Checks first, and changes nothing if one fails:
  - templates: lists the D365_FinOps_* templates the tenant offers (pac admin
    list-app-templates, or Get-AdminPowerAppCdsDatabaseTemplates) and stops if -Template is
    missing, not offered or disabled. There is no default template: the licence decides it.
  - existing environments: looks up every environment in the tenant, not only those with
    finance and operations apps, by display name and by domain. A lane is reused without
    asking only when its environment is a Sandbox with the expected domain and finance and
    operations apps, and the lanes file records it for that lane from an earlier run: neither
    tool shows whether developer tools are on, so a plain sandbox would look the same.
    Anything else stops the run unless the lane is named in -ReuseExisting. A same-named
    environment without finance and operations apps (a create still running, or one that
    failed) always stops the run, so a rerun after a timeout never creates a second one.
  - capacity: each new environment needs at least 1 GB of available Operations database
    capacity and 1 GB of available Dataverse database capacity (Microsoft Learn's documented
    minimum; a real UDE grows beyond it). Learn documents no API or cmdlet that returns tenant
    capacity, so you pass the available numbers from the Power Platform admin center:
    Licensing > Capacity add-ons > Summary (Dataverse) and the Finance and Operations page.
  - lanes file: refuses a path inside a git work tree unless git ignores it, and an existing
    file that isn't valid JSON.

Dry run by default: it prints what it would do. Add -Apply to create environments.

Licence -> template (Learn, "Provision a new environment with an ERP-based template"):
  Dynamics 365 Finance                                -> D365_FinOps_Finance
  Dynamics 365 Supply Chain Management                -> D365_FinOps_SCM
  Dynamics 365 Project Operations                     -> D365_FinOps_ProjOps
  Dynamics 365 Operations Application Partner Sandbox -> D365_FinOps_ProjOps
  Dynamics 365 Commerce (trials only)                 -> D365_FinOps_Commerce

Microsoft's notes this script follows:
  - Use Windows PowerShell, not PowerShell 7 (unified developer experience FAQ).
  - Power Platform Administrator / Dynamics 365 Administrator roles don't need a full licence,
    but the tenant must own the licence behind the template.
  - Display names must be globally unique and under 20 characters (provisioning tutorial).
  - pac admin create appends a number to a domain that's already in use; the script checks
    domains before creating and after.
  - pac admin create waits 60 minutes by default and New-AdminPowerAppEnvironment a week;
    provisioning can take longer than an hour, so the script passes -WaitMinutes (default
    180) as --max-async-wait-time or -TimeoutInMinutes. The module reports a failed or
    timed-out create as a returned object (Code 408 on a timeout), not an error; the script
    checks it.
  - --enable-dev-tools, --enable-demo-data and --enable-test-modules are preview flags.

Status: written from Microsoft Learn (2026-12-10), not yet run against a tenant
("verified: pending"). The JSON that pac returns isn't documented field by field, so the
script finds environments by display name across whatever fields pac returns, and reads the
type and URL from the usual field names.

Exit codes: 0 done (or dry run passed), 1 a check failed (nothing created), 2 a create or an
assignment failed part-way (see the lanes file and the log).

.PARAMETER Lanes
Lane names, e.g. lane1,lane2,lane3. Letters, digits and hyphens.

.PARAMETER NamePrefix
Prefix for environment display names and domains; the name is "<NamePrefix>-<lane>" and must
stay under 20 characters.

.PARAMETER Template
The D365_FinOps_* template for the tenant's licence (see the table above). Leave it out on the
first dry run to see which templates the tenant offers.

.PARAMETER Region
Region code (e.g. canada, unitedstates). Use -MacroRegion instead if the tenant requires one
(error MacroRegionRequired); only the pac tool supports that here. The template list is read
for -Region, or for pac's default region when only -MacroRegion is given.

.PARAMETER MacroRegion
asia-pacific, emea, eu-efta, europe-uk, north-america or the-americas (pac only).

.PARAMETER Developers
Hashtable lane -> UPN or Entra object ID of the account that lane's agent signs in with.
Lanes without an entry get no user assignment (assign one later).

.PARAMETER AvailableOperationsDbGB
Available finance and operations database capacity, from the admin center.

.PARAMETER AvailableDataverseDbGB
Available Dataverse database capacity, from the admin center.

.PARAMETER PerEnvironmentGB
Capacity to reserve per new environment, for each of the two databases. Default 1 (the
documented minimum); raise it to what your existing UDEs actually use.

.PARAMETER Tool
pac (default, Power Platform CLI) or PowerShell (Microsoft.PowerApps.Administration.PowerShell).
With PowerShell the script can't tell whether an environment has finance and operations apps,
so it reuses an existing environment only for lanes named in -ReuseExisting. It reads the
environment URL from the module's raw API object (Internal.properties.linkedEnvironmentMetadata).

.PARAMETER DemoData
Install demo data. Off by default.

.PARAMETER TestModules
Install the F&O test modules (pac only; SysTest needs Application Foundation and Test Essentials).

.PARAMETER ReuseExisting
Lanes whose existing environment may be reused even though the script can't confirm it's this
lane's UDE: another type, another domain, unknown finance and operations status, or not in the
lanes file (developer tools can't be checked from the CLI). The lane's
developer is then made System Administrator there: name a lane here only after checking its
environment in the admin center.

.PARAMETER WaitMinutes
How long each create may take: pac's --max-async-wait-time (its own default is 60) or the
module's -TimeoutInMinutes (its own default is a week). Default 180.

.PARAMETER LanesFile
Where to record lane -> environment. Default: %LOCALAPPDATA%\fno-ude\ude-lanes.json. Entries for
lanes not in this run are kept. It holds environment URLs and IDs, so the script refuses a path
inside a git work tree unless git ignores it.

.PARAMETER Apply
Create environments and assign users. Without it, nothing is changed.

.EXAMPLE
# First dry run: lists the templates the tenant offers, then stops because -Template is missing.
powershell -NoProfile -File ude-provision.ps1 -Lanes lane1,lane2 -NamePrefix fnodev -Region canada -AvailableOperationsDbGB 40 -AvailableDataverseDbGB 25

.EXAMPLE
# From a Windows PowerShell 5.1 session (a hashtable can't be passed through powershell -File):
.\ude-provision.ps1 -Lanes lane1,lane2 -NamePrefix fnodev -Template <D365_FinOps_* from the dry run> -MacroRegion north-america -AvailableOperationsDbGB 40 -AvailableDataverseDbGB 25 -PerEnvironmentGB 5 -Developers @{lane1='agent1@contoso.com'; lane2='agent2@contoso.com'} -TestModules -Apply
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string[]]$Lanes,
    [Parameter(Mandatory = $true)][string]$NamePrefix,
    [string]$Template = '',
    [string]$Region,
    [string]$MacroRegion = '',
    [string]$Currency,
    [hashtable]$Developers = @{},
    [double]$AvailableOperationsDbGB = -1,
    [double]$AvailableDataverseDbGB = -1,
    [double]$PerEnvironmentGB = 1,
    [ValidateSet('pac', 'PowerShell')][string]$Tool = 'pac',
    [switch]$DemoData,
    [switch]$TestModules,
    [string[]]$ReuseExisting = @(),
    [ValidateRange(60, 720)][int]$WaitMinutes = 180,
    [string]$LanesFile = '',
    [switch]$Apply
)

$ErrorActionPreference = 'Stop'
$FnoAnchor = 'msdyn_FinanceAndOperationsProvisioningAppAnchor'
$KnownTemplates = @('D365_FinOps_Finance', 'D365_FinOps_SCM', 'D365_FinOps_ProjOps', 'D365_FinOps_Commerce')

function Fail([string]$Message) {
    Write-Host "CHECK FAILED: $Message" -ForegroundColor Red
    exit 1
}

function Split-List([string[]]$Values) {
    # powershell -File passes "a,b" as one string: split comma-separated values.
    return @($Values | ForEach-Object { "$_" -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
}

# Runs a native command and returns its exit code, stdout and stderr separately. Windows
# PowerShell 5.1 turns every redirected stderr line into an ErrorRecord, and with
# $ErrorActionPreference = 'Stop' the first one would end the script before the exit code is
# read, so this function lowers the preference for its own scope only.
function Invoke-Native([string]$Exe, [string[]]$Arguments) {
    $ErrorActionPreference = 'Continue'
    $out = & $Exe @Arguments 2>&1
    $code = $LASTEXITCODE
    $stdout = @(); $stderr = @()
    foreach ($line in @($out)) {
        if ($line -is [System.Management.Automation.ErrorRecord]) { $stderr += "$($line.Exception.Message)" }
        elseif ($null -ne $line) { $stdout += "$line" }
    }
    return [pscustomobject]@{ Code = $code; Out = ($stdout -join "`n"); Err = ($stderr -join "`n") }
}

function Invoke-Pac([string[]]$PacArgs) {
    $r = Invoke-Native 'pac' $PacArgs
    if ($r.Code -ne 0) {
        $message = "pac $($PacArgs[0..1] -join ' ') failed (exit $($r.Code)): $($r.Out) $($r.Err)"
        throw $message.Trim()
    }
    if ($r.Err) { Write-Host "  pac $($PacArgs[0..1] -join ' ') wrote to stderr: $($r.Err)" -ForegroundColor Yellow }
    return $r
}

function Invoke-PacJson([string[]]$PacArgs) {
    $r = Invoke-Pac $PacArgs
    $text = $r.Out
    $start = $text.IndexOfAny([char[]]'[{')
    if ($start -lt 0) { return @() }
    try { $parsed = $text.Substring($start) | ConvertFrom-Json }
    catch { throw "pac $($PacArgs[0..1] -join ' ') returned output that isn't JSON: $text" }
    # Windows PowerShell 5.1 returns a JSON array as one object; piping enumerates it.
    $list = @($parsed | ForEach-Object { $_ })
    # pac --json may wrap the list; unwrap a single object holding an array.
    if ($list.Count -eq 1 -and -not (Get-Prop $list[0] @('EnvironmentId', 'Id', 'Name', 'DisplayName'))) {
        $inner = $list[0].PSObject.Properties | Where-Object { $_.Value -is [System.Array] } | Select-Object -First 1
        if ($inner) { $list = @($inner.Value) }
    }
    return $list
}

function Get-Prop($Item, [string[]]$Names) {
    if ($null -eq $Item) { return $null }
    foreach ($n in $Names) {
        $p = $Item.PSObject.Properties | Where-Object { $_.Name -ieq $n } | Select-Object -First 1
        if ($p -and $p.Value) { return "$($p.Value)" }
    }
    return $null
}

function Test-HasName($Item, [string]$Name) {
    foreach ($p in $Item.PSObject.Properties) { if ("$($p.Value)" -eq $Name) { return $true } }
    return $false
}

function Get-EnvId($Item) { return Get-Prop $Item @('EnvironmentId', 'EnvironmentName', 'Id', 'Name') }
function Get-EnvUrl($Item) {
    $url = Get-Prop $Item @('EnvironmentUrl', 'Url', 'InstanceUrl')
    # Get-AdminPowerAppEnvironment keeps the URL only in the raw API object it wraps.
    if (-not $url -and $null -ne $Item -and $null -ne $Item.Internal) {
        $url = Get-Prop $Item.Internal.properties.linkedEnvironmentMetadata @('instanceUrl')
    }
    return $url
}
function Get-EnvType($Item) { return Get-Prop $Item @('Type', 'EnvironmentType', 'EnvironmentSku', 'Sku') }

# The first label of the environment URL's host: the domain pac was given (or was given a suffix).
function Get-Domain([string]$Url) {
    if (-not $Url) { return $null }
    try { return ([System.Uri]$Url).Host.Split('.')[0] } catch { return $null }
}

function Get-AllEnvironments {
    if ($Tool -eq 'pac') { return Invoke-PacJson @('admin', 'list', '--json') }
    return @(Get-AdminPowerAppEnvironment)
}

function Get-FnoEnvironmentIds {
    if ($Tool -ne 'pac') { return $null }   # unknown with the PowerShell module
    $ids = @(Invoke-PacJson @('admin', 'list', '--application', $FnoAnchor, '--json') | ForEach-Object { Get-EnvId $_ } | Where-Object { $_ })
    return , $ids   # the comma keeps an empty list a list (not $null, which means unknown)
}

# D365_FinOps_* templates the tenant is offered: name, disabled flag, the line as printed.
function Get-OfferedTemplates {
    $rows = @()
    if ($Tool -eq 'pac') {
        $tplArgs = @('admin', 'list-app-templates')
        if ($Region) { $tplArgs += @('--region', $Region) }
        $r = Invoke-Pac $tplArgs
        foreach ($line in ($r.Out -split "`r?`n")) {
            if ($line -match '^\s*(D365_FinOps_\w+)\s.*\s(True|False)\s*$') {
                $rows += [pscustomobject]@{ Name = $Matches[1]; Disabled = ($Matches[2] -eq 'True'); Line = $line.Trim() }
            }
        }
    } else {
        foreach ($tpl in @(Get-AdminPowerAppCdsDatabaseTemplates -LocationName $Region)) {
            $json = $tpl | ConvertTo-Json -Depth 6 -Compress
            $m = [regex]::Match($json, 'D365_FinOps_\w+')
            if (-not $m.Success) { continue }
            $disabled = (Get-Prop $tpl @('IsDisabled', 'Disabled')) -eq 'True'
            $rows += [pscustomobject]@{ Name = $m.Value; Disabled = $disabled; Line = $m.Value + $(if ($disabled) { ' (disabled)' } else { '' }) }
        }
    }
    return $rows
}

function Get-GitRoot([string]$Path) {
    $d = $Path
    while ($d) {
        if (Test-Path -LiteralPath (Join-Path $d '.git')) { return $d }   # a folder, or a file in a worktree
        $parent = Split-Path -Parent $d
        if (-not $parent -or $parent -eq $d) { break }
        $d = $parent
    }
    return $null
}

# ---------------------------------------------------------------- checks (no changes)

if ($PSVersionTable.PSEdition -ne 'Desktop') {
    Fail "run this in Windows PowerShell 5.1 (powershell.exe), not PowerShell $($PSVersionTable.PSVersion). Microsoft's UDE FAQ: provisioning fails under PowerShell 7."
}

$Lanes = Split-List $Lanes
$ReuseExisting = Split-List $ReuseExisting
if ($Lanes.Count -eq 0) { Fail 'pass at least one lane name.' }

$names = @{}
foreach ($lane in $Lanes) {
    if ($lane -notmatch '^[A-Za-z0-9]+(-[A-Za-z0-9]+)*$') { Fail "lane name '$lane': use letters, digits and single hyphens." }
    $name = "$NamePrefix-$lane"
    if ($name.Length -ge 20) { Fail "environment name '$name' is $($name.Length) characters; Microsoft requires under 20. Shorten -NamePrefix or the lane names." }
    if ($name -notmatch '^[A-Za-z0-9]+(-[A-Za-z0-9]+)*$') { Fail "environment name '$name' can't be used as a domain: letters, digits and single hyphens only." }
    $names[$lane] = $name
}
foreach ($lane in $ReuseExisting) { if ($Lanes -notcontains $lane) { Fail "-ReuseExisting names '$lane', which isn't in -Lanes." } }

if ($Template -and ($KnownTemplates -notcontains $Template)) { Fail "-Template '$Template' isn't one of: $($KnownTemplates -join ', ')." }
if (-not $Region -and -not $MacroRegion) { Fail 'pass -Region (e.g. canada) or -MacroRegion (e.g. north-america).' }
$knownMacroRegions = @('asia-pacific', 'emea', 'eu-efta', 'europe-uk', 'north-america', 'the-americas')
if ($MacroRegion -and ($knownMacroRegions -notcontains $MacroRegion)) { Fail "-MacroRegion '$MacroRegion' isn't one of: $($knownMacroRegions -join ', ')." }
if ($MacroRegion -and $Tool -ne 'pac') { Fail '-MacroRegion needs -Tool pac (the PowerShell module has no macro region parameter).' }
if ($TestModules -and $Tool -ne 'pac') { Fail '-TestModules needs -Tool pac.' }

# Lanes file: outside any git work tree unless ignored, and readable if it exists.
if (-not $LanesFile) {
    $base = if ($env:LOCALAPPDATA) { $env:LOCALAPPDATA } else { $HOME }
    $LanesFile = Join-Path (Join-Path $base 'fno-ude') 'ude-lanes.json'
}
$LanesFile = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($LanesFile)
$gitRoot = Get-GitRoot (Split-Path -Parent $LanesFile)
if ($gitRoot) {
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        Fail "the lanes file $LanesFile is inside the git work tree $gitRoot, and git isn't available to confirm it's ignored. Pass -LanesFile outside the repository."
    }
    $ignored = Invoke-Native 'git' @('-C', $gitRoot, 'check-ignore', '-q', '--', $LanesFile)
    if ($ignored.Code -ne 0) {
        Fail "the lanes file $LanesFile is inside the git work tree $gitRoot and isn't git-ignored. It holds environment URLs and IDs: pass -LanesFile outside the repository, or ignore it first."
    }
}
$previousLanes = $null
if (Test-Path -LiteralPath $LanesFile) {
    try { $previousLanes = Get-Content -LiteralPath $LanesFile -Raw | ConvertFrom-Json }
    catch { Fail "the existing lanes file $LanesFile isn't valid JSON; fix or move it first." }
}

if ($Tool -eq 'pac') {
    if (-not (Get-Command pac -ErrorAction SilentlyContinue)) {
        Fail 'pac (Power Platform CLI) not found. Install it, sign in with "pac auth create" as a Power Platform administrator, then rerun.'
    }
} else {
    if (-not (Get-Module -ListAvailable -Name Microsoft.PowerApps.Administration.PowerShell)) {
        Fail 'Microsoft.PowerApps.Administration.PowerShell is not installed: Install-Module -Name Microsoft.PowerApps.Administration.PowerShell'
    }
    Import-Module Microsoft.PowerApps.Administration.PowerShell
    Add-PowerAppsAccount -Endpoint prod | Out-Null
}

# Templates the tenant offers
$regionShown = if ($Region) { $Region } else { "pac's default region" }
Write-Host "Finance and operations templates offered ($regionShown):"
$offered = @(Get-OfferedTemplates)
if ($offered.Count -eq 0) {
    Fail 'the tenant is offered no D365_FinOps_* template. It needs a finance and operations licence (Finance, Supply Chain Management, Project Operations, or the Operations Application Partner Sandbox).'
}
foreach ($row in $offered) { Write-Host "  $($row.Line)" }
if (-not $Template) { Fail 'choose -Template from the list above: the one for the licence the tenant owns.' }
$chosen = $offered | Where-Object { $_.Name -eq $Template } | Select-Object -First 1
if (-not $chosen) { Fail "$Template isn't offered to this tenant here. Pick one from the list above." }
if ($chosen.Disabled) { Fail "$Template is listed as disabled for this tenant. Pick an enabled one from the list above." }

# Existing environments: every environment, by display name and by domain
Write-Host ""
Write-Host 'Reading every environment in the tenant...'
$all = @(Get-AllEnvironments)
$fnoIds = Get-FnoEnvironmentIds
Write-Host ("  {0} environment(s); {1} with finance and operations apps." -f $all.Count, $(if ($null -eq $fnoIds) { 'unknown how many' } else { @($fnoIds).Count }))

$toCreate = @()
$reuse = @{}
foreach ($lane in $Lanes) {
    $name = $names[$lane]
    $hits = @($all | Where-Object { (Test-HasName $_ $name) -or ((Get-Domain (Get-EnvUrl $_)) -ieq $name) })
    if ($hits.Count -eq 0) { $toCreate += $lane; continue }
    if ($hits.Count -gt 1) { Fail "$name matches $($hits.Count) environments by name or domain. Sort it out in the admin center first." }
    $env0 = $hits[0]
    $id = Get-EnvId $env0; $url = Get-EnvUrl $env0; $type = Get-EnvType $env0
    if (-not (Test-HasName $env0 $name)) {
        Fail "the domain '$name' is already used by another environment ($url). A new environment can't have it (pac appends a number); choose another -NamePrefix."
    }
    $hasFno = if ($null -eq $fnoIds) { $null } else { $fnoIds -contains $id }
    if ($hasFno -eq $false) {
        Fail "$name exists but has no finance and operations apps yet: a create still running, or one that failed. Check it in the admin center and rerun when it's ready (or delete it). Nothing was created."
    }
    $looksRight = ($type -ieq 'Sandbox') -and ((Get-Domain $url) -ieq $name) -and ($hasFno -eq $true)
    # Neither tool shows whether developer tools are on, and a sandbox without them looks the
    # same, so reuse without asking only an environment an earlier run recorded for this lane.
    $recorded = $null
    if ($previousLanes) { $recorded = $previousLanes.PSObject.Properties | Where-Object { $_.Name -eq $lane } | Select-Object -First 1 }
    $recordedHere = $id -and $recorded -and ("$($recorded.Value.environmentId)" -eq $id)
    if ($looksRight -and $recordedHere) {
        $reuse[$lane] = 'reuse (in lanes file)'
    } elseif ($ReuseExisting -contains $lane) {
        $reuse[$lane] = 'reuse (-ReuseExisting)'
        Write-Host "  $name : reusing on your say-so (type '$type', URL '$url'; developer tools not checked)." -ForegroundColor Yellow
    } elseif ($looksRight) {
        Fail "$name is a Sandbox with domain '$name' and finance and operations apps, but the lanes file doesn't record it for $lane, and the CLI can't tell a UDE from a sandbox without developer tools. Confirm developer tools are on in the admin center, then name the lane in -ReuseExisting."
    } else {
        Fail "$name matches an existing environment that isn't clearly this lane's UDE (type '$type', URL '$url', finance and operations apps: $(if ($null -eq $hasFno) { 'unknown' } else { $hasFno })). Check it in the admin center; to use it anyway, name the lane in -ReuseExisting."
    }
}

# Capacity check
$need = $toCreate.Count * $PerEnvironmentGB
Write-Host ""
Write-Host "Capacity check: $($toCreate.Count) new environment(s) x $PerEnvironmentGB GB = $need GB of each database."
if ($toCreate.Count -gt 0) {
    if ($AvailableOperationsDbGB -lt 0 -or $AvailableDataverseDbGB -lt 0) {
        Fail 'pass -AvailableOperationsDbGB and -AvailableDataverseDbGB from the Power Platform admin center (Licensing > Capacity add-ons). Learn documents no API that returns them.'
    }
    if ($AvailableOperationsDbGB -lt $need) { Fail "Operations database capacity: $AvailableOperationsDbGB GB available, $need GB needed." }
    if ($AvailableDataverseDbGB -lt $need) { Fail "Dataverse database capacity: $AvailableDataverseDbGB GB available, $need GB needed." }
    Write-Host "  OK: Operations $AvailableOperationsDbGB GB, Dataverse $AvailableDataverseDbGB GB available."
}

# ---------------------------------------------------------------- plan

Write-Host ""
Write-Host "Plan (template $Template, tool $Tool):"
foreach ($lane in $Lanes) {
    $action = if ($toCreate -contains $lane) { 'create' } else { $reuse[$lane] }
    $dev = if ($Developers.ContainsKey($lane)) { "System Administrator -> $($Developers[$lane])" } else { 'no user assignment' }
    Write-Host ("  {0,-12} {1,-20} {2,-24} {3}" -f $lane, $names[$lane], $action, $dev)
}
$merge = if ($previousLanes) { ' (keeps its entries for other lanes)' } else { '' }
Write-Host "Lanes file: $LanesFile$merge"

if (-not $Apply) {
    Write-Host ""
    Write-Host 'Dry run: nothing was created. Rerun with -Apply to provision.'
    exit 0
}

# ---------------------------------------------------------------- apply

$failed = $false
foreach ($lane in $toCreate) {
    $name = $names[$lane]
    Write-Host ""
    Write-Host "Creating $name (this can take an hour or more; waiting up to $WaitMinutes minutes)..."
    try {
        if ($Tool -eq 'pac') {
            $pacArgs = @('admin', 'create', '--name', $name, '--type', 'Sandbox', '--domain', $name,
                '--templates', $Template, '--enable-dev-tools', '--max-async-wait-time', "$WaitMinutes", '--json')
            if ($Region) { $pacArgs += @('--region', $Region) }
            if ($MacroRegion) { $pacArgs += @('--macro-region', $MacroRegion) }
            if ($Currency) { $pacArgs += @('--currency', $Currency) }
            if ($DemoData) { $pacArgs += '--enable-demo-data' }
            if ($TestModules) { $pacArgs += '--enable-test-modules' }
            Invoke-Pac $pacArgs | Out-Null
        } else {
            $parameters = 'DevToolsEnabled=true'
            if ($DemoData) { $parameters += '|DemoDataEnabled=true' }
            $metadata = [pscustomobject]@{
                PostProvisioningPackages = @([pscustomobject]@{
                        applicationUniqueName = $FnoAnchor
                        parameters            = $parameters
                    })
            }
            $created = @(New-AdminPowerAppEnvironment -DisplayName $name -EnvironmentSku Sandbox -Templates $Template `
                    -TemplateMetadata $metadata -LocationName $Region -DomainName $name -TimeoutInMinutes $WaitMinutes `
                    -ProvisionDatabase)
            # The module doesn't throw on an HTTP error or a timeout: it returns an object with a
            # Code (408 when it stops waiting).
            foreach ($r in $created) {
                $code = Get-Prop $r @('Code')
                if ($code -and ($code -as [int]) -ge 400) {
                    $detail = if ($r.Error) { $r.Error | ConvertTo-Json -Depth 4 -Compress } else { '' }
                    $message = "New-AdminPowerAppEnvironment returned $code $(Get-Prop $r @('Description')) $detail"
                    throw $message.Trim()
                }
            }
        }
        Write-Host "  create returned."
    } catch {
        Write-Host "  FAILED or timed out: $($_.Exception.Message)" -ForegroundColor Red
        Write-Host "  Don't rerun until the admin center shows what happened to $name; a rerun stops on a half-made environment." -ForegroundColor Red
        $failed = $true
    }
}

# Re-read so the lanes file has IDs and URLs for created and reused environments.
$all = @(Get-AllEnvironments)
$fnoIds = Get-FnoEnvironmentIds
$result = [ordered]@{}
foreach ($lane in $Lanes) {
    $name = $names[$lane]
    $found = $all | Where-Object { Test-HasName $_ $name } | Select-Object -First 1
    $id = Get-EnvId $found
    $url = Get-EnvUrl $found
    $entry = [ordered]@{ environment = $name; environmentId = $id; url = $url; developer = $null; status = 'ready' }
    if (-not $found) {
        $entry.status = 'missing: check the admin center'; $failed = $true
    } elseif (-not $url) {
        $entry.status = "URL unknown: check in the admin center that the domain is '$name', and put its URL in this entry before using this lane."
        $failed = $true
    } elseif (($toCreate -contains $lane) -and ((Get-Domain $url) -ine $name)) {
        $entry.status = "domain is '$(Get-Domain $url)', not '$name': the domain was taken, so the environment got another. Fix it in the admin center before using this lane."
        $failed = $true
    } elseif ($null -ne $fnoIds -and $fnoIds -notcontains $id) {
        $entry.status = 'finance and operations apps still installing: rerun the dry run later to check'
        $failed = $true
    } elseif ($Developers.ContainsKey($lane)) {
        $entry.developer = $Developers[$lane]
        if ($Tool -eq 'pac' -and $id) {
            try { Invoke-Pac @('admin', 'assign-user', '--environment', $id, '--user', $Developers[$lane], '--role', 'System Administrator') | Out-Null }
            catch { $entry.status = "user not assigned: $($_.Exception.Message)"; $failed = $true }
        } else {
            $entry.status = 'assign the developer the System Administrator role in the admin center'
        }
    }
    $result[$lane] = $entry
}

# Merge with the lanes recorded earlier, then write.
$merged = [ordered]@{}
if ($previousLanes) { foreach ($p in $previousLanes.PSObject.Properties) { $merged[$p.Name] = $p.Value } }
foreach ($lane in $Lanes) { $merged[$lane] = $result[$lane] }
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $LanesFile) | Out-Null
$merged | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $LanesFile -Encoding UTF8
Write-Host ""
Write-Host "Wrote $LanesFile. Keep it out of public repositories; give each lane only its own entry."
if ($failed) { exit 2 }
exit 0
