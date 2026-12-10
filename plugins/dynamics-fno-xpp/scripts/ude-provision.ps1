<#
.SYNOPSIS
One-time provisioning of unified developer environments (UDE) for Dynamics 365 finance and
operations apps: one environment per agent lane. Run by a Power Platform administrator.

.DESCRIPTION
For each lane name, creates a Sandbox environment from a D365_FinOps template with developer
tools enabled (that's what makes it a UDE), assigns the lane's developer account the System
Administrator role, and writes a lanes file mapping lane -> environment for the agents.

Before creating anything it runs a capacity check: each new environment needs at least 1 GB of
available Operations database capacity and 1 GB of available Dataverse database capacity
(Microsoft Learn's documented minimum; a real UDE grows beyond it). Learn documents no API or
cmdlet that returns tenant capacity, so you pass the available numbers from the Power Platform
admin center: Licensing > Capacity add-ons > Summary (Dataverse) and the Finance and Operations
page. The script also counts the environments that already have finance and operations apps.

Dry run by default: it prints what it would do. Add -Apply to create environments.

Microsoft's notes this script follows:
  - Use Windows PowerShell, not PowerShell 7 (unified developer experience FAQ).
  - A finance and operations licence (or the partner sandbox licence) must exist in the tenant;
    Power Platform Administrator / Dynamics 365 Administrator roles don't need a full licence.
  - Display names must be globally unique and under 20 characters (provisioning tutorial).
  - pac admin create --enable-dev-tools, --enable-demo-data and --enable-test-modules are
    preview flags.

Status: written from Microsoft Learn (2026-12-10), not yet run against a tenant
("verified: pending"). The JSON that pac returns isn't documented field by field, so the
script finds environments by display name across whatever fields pac returns.

Exit codes: 0 done (or dry run passed), 1 a check failed (nothing created), 2 a create or an
assignment failed part-way (see the lanes file and the log).

.PARAMETER Lanes
Lane names, e.g. lane1,lane2,lane3. Letters, digits and hyphens.

.PARAMETER NamePrefix
Prefix for environment display names and domains; the name is "<NamePrefix>-<lane>" and must
stay under 20 characters.

.PARAMETER Template
D365_FinOps_Finance (default), D365_FinOps_SCM, D365_FinOps_ProjOps, or D365_FinOps_Commerce
(trials only). Must match a licence the tenant owns.

.PARAMETER Region
Region code (e.g. canada, unitedstates). Use -MacroRegion instead if the tenant requires one
(error MacroRegionRequired); only the pac tool supports that here.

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

.PARAMETER DemoData
Install demo data. Off by default.

.PARAMETER TestModules
Install the F&O test modules (pac only; SysTest needs Application Foundation and Test Essentials).

.PARAMETER LanesFile
Where to write the lane -> environment map. Default: .\ude-lanes.json. It holds environment
URLs and IDs: keep it out of public repositories.

.PARAMETER Apply
Create environments and assign users. Without it, nothing is changed.

.EXAMPLE
powershell -NoProfile -File ude-provision.ps1 -Lanes lane1,lane2 -NamePrefix fnodev -Region canada -AvailableOperationsDbGB 40 -AvailableDataverseDbGB 25

.EXAMPLE
# From a Windows PowerShell 5.1 session (a hashtable can't be passed through powershell -File):
.\ude-provision.ps1 -Lanes lane1,lane2 -NamePrefix fnodev -MacroRegion north-america -AvailableOperationsDbGB 40 -AvailableDataverseDbGB 25 -PerEnvironmentGB 5 -Developers @{lane1='agent1@contoso.com'; lane2='agent2@contoso.com'} -TestModules -Apply
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string[]]$Lanes,
    [Parameter(Mandatory = $true)][string]$NamePrefix,
    [ValidateSet('D365_FinOps_Finance', 'D365_FinOps_SCM', 'D365_FinOps_ProjOps', 'D365_FinOps_Commerce')]
    [string]$Template = 'D365_FinOps_Finance',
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
    [string]$LanesFile = (Join-Path (Get-Location).Path 'ude-lanes.json'),
    [switch]$Apply
)

$ErrorActionPreference = 'Stop'
$FnoAnchor = 'msdyn_FinanceAndOperationsProvisioningAppAnchor'

function Fail([string]$Message) {
    Write-Host "CHECK FAILED: $Message" -ForegroundColor Red
    exit 1
}

function Get-Lines($Value) {
    if ($null -eq $Value) { return @() }
    return @($Value | ForEach-Object { "$_" })
}

# Finds the first object in pac/PowerShell output whose properties contain $Name exactly.
function Find-ByName($Items, [string]$Name) {
    foreach ($item in @($Items)) {
        if ($null -eq $item) { continue }
        foreach ($p in $item.PSObject.Properties) {
            if ("$($p.Value)" -eq $Name) { return $item }
        }
    }
    return $null
}

function Get-Prop($Item, [string[]]$Names) {
    if ($null -eq $Item) { return $null }
    foreach ($n in $Names) {
        $p = $Item.PSObject.Properties | Where-Object { $_.Name -ieq $n } | Select-Object -First 1
        if ($p -and $p.Value) { return "$($p.Value)" }
    }
    return $null
}

function Invoke-PacJson([string[]]$PacArgs) {
    $out = & pac @PacArgs 2>&1
    $code = $LASTEXITCODE
    $text = (Get-Lines $out) -join "`n"
    if ($code -ne 0) { throw "pac $($PacArgs -join ' ') failed (exit $code): $text" }
    $start = $text.IndexOfAny([char[]]'[{')
    if ($start -lt 0) { return @() }
    try { $parsed = $text.Substring($start) | ConvertFrom-Json }
    catch { throw "pac $($PacArgs[0..1] -join ' ') returned output that isn't JSON: $text" }
    # Windows PowerShell 5.1 returns a JSON array as one object; piping enumerates it.
    return @($parsed | ForEach-Object { $_ })
}

function Get-FnoEnvironments {
    if ($Tool -eq 'pac') {
        $list = Invoke-PacJson @('admin', 'list', '--application', $FnoAnchor, '--json')
        # pac --json may wrap the list; unwrap a single object holding an array.
        if ($list.Count -eq 1 -and -not (Get-Prop $list[0] @('EnvironmentId', 'Id', 'Name'))) {
            $inner = $list[0].PSObject.Properties | Where-Object { $_.Value -is [System.Array] } | Select-Object -First 1
            if ($inner) { $list = @($inner.Value) }
        }
        return $list
    }
    return @(Get-AdminPowerAppEnvironment)
}

# ---------------------------------------------------------------- checks (no changes)

if ($PSVersionTable.PSEdition -ne 'Desktop') {
    Fail "run this in Windows PowerShell 5.1 (powershell.exe), not PowerShell $($PSVersionTable.PSVersion). Microsoft's UDE FAQ: provisioning fails under PowerShell 7."
}

# powershell -File passes "lane1,lane2" as one string: split comma-separated values.
$Lanes = @($Lanes | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
if ($Lanes.Count -eq 0) { Fail 'pass at least one lane name.' }

$names = @{}
foreach ($lane in $Lanes) {
    if ($lane -notmatch '^[A-Za-z0-9]+(-[A-Za-z0-9]+)*$') { Fail "lane name '$lane': use letters, digits and single hyphens." }
    $name = "$NamePrefix-$lane"
    if ($name.Length -ge 20) { Fail "environment name '$name' is $($name.Length) characters; Microsoft requires under 20. Shorten -NamePrefix or the lane names." }
    if ($name -notmatch '^[A-Za-z0-9]+(-[A-Za-z0-9]+)*$') { Fail "environment name '$name' can't be used as a domain: letters, digits and single hyphens only." }
    $names[$lane] = $name
}

if (-not $Region -and -not $MacroRegion) { Fail 'pass -Region (e.g. canada) or -MacroRegion (e.g. north-america).' }
$knownMacroRegions = @('asia-pacific', 'emea', 'eu-efta', 'europe-uk', 'north-america', 'the-americas')
if ($MacroRegion -and ($knownMacroRegions -notcontains $MacroRegion)) { Fail "-MacroRegion '$MacroRegion' isn't one of: $($knownMacroRegions -join ', ')." }
if ($MacroRegion -and $Tool -ne 'pac') { Fail '-MacroRegion needs -Tool pac (the PowerShell module has no macro region parameter).' }
if ($TestModules -and $Tool -ne 'pac') { Fail '-TestModules needs -Tool pac.' }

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

Write-Host "Reading environments that have finance and operations apps..."
$existing = Get-FnoEnvironments
Write-Host ("  {0} environment(s) with finance and operations apps in the tenant." -f @($existing).Count)

$toCreate = @()
foreach ($lane in $Lanes) {
    $hit = Find-ByName $existing $names[$lane]
    if ($hit) { Write-Host "  $($names[$lane]) exists already: lane $lane will reuse it." }
    else { $toCreate += $lane }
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
    $action = if ($toCreate -contains $lane) { 'create' } else { 'reuse' }
    $dev = if ($Developers.ContainsKey($lane)) { "System Administrator -> $($Developers[$lane])" } else { 'no user assignment' }
    Write-Host ("  {0,-12} {1,-20} {2,-7} {3}" -f $lane, $names[$lane], $action, $dev)
}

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
    Write-Host "Creating $name (this can take an hour)..."
    try {
        if ($Tool -eq 'pac') {
            $pacArgs = @('admin', 'create', '--name', $name, '--type', 'Sandbox', '--domain', $name,
                '--templates', $Template, '--enable-dev-tools', '--json')
            if ($Region) { $pacArgs += @('--region', $Region) }
            if ($MacroRegion) { $pacArgs += @('--macro-region', $MacroRegion) }
            if ($Currency) { $pacArgs += @('--currency', $Currency) }
            if ($DemoData) { $pacArgs += '--enable-demo-data' }
            if ($TestModules) { $pacArgs += '--enable-test-modules' }
            Invoke-PacJson $pacArgs | Out-Null
        } else {
            $parameters = 'DevToolsEnabled=true'
            if ($DemoData) { $parameters += '|DemoDataEnabled=true' }
            $metadata = [pscustomobject]@{
                PostProvisioningPackages = @([pscustomobject]@{
                        applicationUniqueName = $FnoAnchor
                        parameters            = $parameters
                    })
            }
            New-AdminPowerAppEnvironment -DisplayName $name -EnvironmentSku Sandbox -Templates $Template `
                -TemplateMetadata $metadata -LocationName $Region -ProvisionDatabase | Out-Null
        }
        Write-Host "  created."
    } catch {
        Write-Host "  FAILED: $($_.Exception.Message)" -ForegroundColor Red
        $failed = $true
    }
}

# Re-read so the lanes file has IDs and URLs for created and reused environments.
$existing = Get-FnoEnvironments
$result = [ordered]@{}
foreach ($lane in $Lanes) {
    $found = Find-ByName $existing $names[$lane]
    $id = Get-Prop $found @('EnvironmentId', 'EnvironmentName', 'Id', 'Name')
    $url = Get-Prop $found @('EnvironmentUrl', 'Url', 'InstanceUrl')
    $entry = [ordered]@{ environment = $names[$lane]; environmentId = $id; url = $url; developer = $null; status = 'ready' }
    if (-not $found) { $entry.status = 'missing: check the admin center'; $failed = $true }
    elseif ($Developers.ContainsKey($lane)) {
        $entry.developer = $Developers[$lane]
        if ($Tool -eq 'pac' -and $id) {
            try {
                & pac admin assign-user --environment $id --user $Developers[$lane] --role 'System Administrator' | Out-Null
                if ($LASTEXITCODE -ne 0) { throw "pac admin assign-user exit $LASTEXITCODE" }
            } catch {
                $entry.status = "user not assigned: $($_.Exception.Message)"; $failed = $true
            }
        } else {
            $entry.status = 'assign the developer the System Administrator role in the admin center'
        }
    }
    $result[$lane] = $entry
}

$result | ConvertTo-Json -Depth 4 | Set-Content -Path $LanesFile -Encoding UTF8
Write-Host ""
Write-Host "Wrote $LanesFile. Keep it out of public repositories; give each lane only its own entry."
if ($failed) { exit 2 }
exit 0
