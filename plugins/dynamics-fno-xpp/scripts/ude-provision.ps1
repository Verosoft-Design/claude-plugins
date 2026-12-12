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
    list-app-templates, Get-AdminPowerAppCdsDatabaseTemplates, or the admin API's sandbox
    templates for -Tool Api) and stops if -Template is missing, not offered or disabled. There
    is no default template: the licence decides it.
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
    minimum; a real UDE grows beyond it). -Tool Api reads both from the Power Platform API
    (GET /licensing/tenantCapacity: entitled minus rated use). With pac or PowerShell you pass
    the available numbers from the Power Platform admin center: Licensing > Capacity add-ons >
    Summary (Dataverse) and the Finance and Operations page.
  - lanes file: refuses a path git tracks, or one inside a git work tree that git doesn't ignore
    or can't read, and an existing file that isn't valid JSON.

Dry run by default: it prints what it would do. Add -Apply to create environments.

Licence -> template (Learn, "Provision a new environment with an ERP-based template"):
  Dynamics 365 Finance                                -> D365_FinOps_Finance
  Dynamics 365 Supply Chain Management                -> D365_FinOps_SCM
  Dynamics 365 Project Operations                     -> D365_FinOps_ProjOps
  Dynamics 365 Operations Application Partner Sandbox -> D365_FinOps_ProjOps
  Dynamics 365 Commerce (trials only)                 -> D365_FinOps_Commerce

Microsoft's notes this script follows:
  - Use Windows PowerShell, not PowerShell 7 (unified developer experience FAQ). The script
    enforces it for -Tool PowerShell, the admin module's path. pac is a program of its own and
    -Tool Api makes plain REST calls; the -Tool Api checks were run from PowerShell 7.
  - Power Platform Administrator / Dynamics 365 Administrator roles don't need a full licence,
    but the tenant must own the licence behind the template.
  - Display names must be globally unique and under 20 characters (provisioning tutorial).
  - pac admin create appends a number to a domain that's already in use; the script checks
    domains before creating and after.
  - pac admin create waits 60 minutes by default and New-AdminPowerAppEnvironment a week;
    the first real create took almost 3 hours, so the script passes -WaitMinutes (default
    300) as --max-async-wait-time or -TimeoutInMinutes. The module reports a failed or
    timed-out create as a returned object (Code 408 on a timeout), not an error; the script
    checks it.
  - --enable-dev-tools, --enable-demo-data and --enable-test-modules are preview flags.

Status: on 2026-12-10, -Tool Api created one UDE in a real tenant from PowerShell 7 on Linux:
Microsoft accepted the create, and the environment was Succeeded with finance and operations
apps 2 hours 58 minutes later, with the domain it asked for. The tenant's finance and
operations capacity rows read 0 entitled, so the script's own capacity check needed
-AvailableOperationsDbGB to let Microsoft decide. pac and -Tool PowerShell haven't created one
yet. The response shapes the -Tool Api code reads (environments, sandbox templates, locations,
currencies, tenant capacity, the create) are the ones that tenant returned. The JSON that pac returns isn't documented field by field, so the script finds
environments by display name across whatever fields pac returns, and reads the type and URL
from the usual field names.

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

.PARAMETER Currency
Currency code for the new environments, e.g. CAD or USD. Required with -Tool Api, which checks
that the region offers it.

.PARAMETER Developers
Hashtable lane -> UPN or Entra object ID of the account that lane's agent signs in with.
Lanes without an entry get no user assignment (assign one later).

.PARAMETER AvailableOperationsDbGB
Available finance and operations database capacity, from the admin center. With -Tool Api the
script reads it; a value passed here wins (Learn lists licences the finance and operations
capacity report leaves out).

.PARAMETER AvailableDataverseDbGB
Available Dataverse database capacity, from the admin center. Read by -Tool Api, as above.

.PARAMETER PerEnvironmentGB
Capacity to reserve per new environment, for each of the two databases. Default 1 (the
documented minimum); raise it to what your existing UDEs actually use.

.PARAMETER Tool
pac (default, Power Platform CLI), PowerShell (Microsoft.PowerApps.Administration.PowerShell)
or Api.
With PowerShell the script can't tell whether an environment has finance and operations apps,
so it reuses an existing environment only for lanes named in -ReuseExisting. It reads the
environment URL from the module's raw API object (Internal.properties.linkedEnvironmentMetadata).
Api calls the Power Platform admin API and the Power Platform API with tokens from the Azure
CLI's sign-in (az login as a Power Platform administrator; no pac sign-in or app registration).
Tokens stay in memory and are never printed; each is fetched again after 30 minutes or a 401,
so a create that outlasts a token keeps polling. An environment has finance and operations
apps when the admin API returns finOpsMetadata for it. It creates through Learn's Provision New
Environment call (location, not macro region) and polls the environment list until the
environment is Succeeded with finance and operations apps. A failed poll doesn't end the wait,
and once a create was sent the lanes file is written even if the final re-read fails (exit 2).

.PARAMETER TenantId
-Tool Api: the directory to get tokens for, when it isn't az's default subscription's tenant.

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
module's -TimeoutInMinutes (its own default is a week). Default 300: the first real create
(-Tool Api, 2026-12-10) took 2 hours 58 minutes.

.PARAMETER LanesFile
Where to record lane -> environment. Default: %LOCALAPPDATA%\fno-ude\ude-lanes.json. Entries for
lanes not in this run are kept. It holds environment URLs and IDs, so the script refuses a path
git tracks, or one inside a git work tree that git doesn't ignore or can't read.

.PARAMETER Apply
Create environments and assign users. Without it, nothing is changed.

.EXAMPLE
# First dry run: lists the templates the tenant offers, then stops because -Template is missing.
powershell -NoProfile -File ude-provision.ps1 -Lanes lane1,lane2 -NamePrefix fnodev -Region canada -AvailableOperationsDbGB 40 -AvailableDataverseDbGB 25

.EXAMPLE
# With the Azure CLI's sign-in instead of pac (reads capacity itself; dry run):
pwsh -NoProfile -File ude-provision.ps1 -Tool Api -Lanes dev1 -NamePrefix fnodev -Template D365_FinOps_Finance -Region unitedstates -Currency USD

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
    [ValidateSet('pac', 'PowerShell', 'Api')][string]$Tool = 'pac',
    [string]$TenantId = '',
    [switch]$DemoData,
    [switch]$TestModules,
    [string[]]$ReuseExisting = @(),
    [ValidateRange(60, 720)][int]$WaitMinutes = 300,
    [string]$LanesFile = '',
    [switch]$Apply
)

$ErrorActionPreference = 'Stop'
$FnoAnchor = 'msdyn_FinanceAndOperationsProvisioningAppAnchor'
$KnownTemplates = @('D365_FinOps_Finance', 'D365_FinOps_SCM', 'D365_FinOps_ProjOps', 'D365_FinOps_Commerce')
# -Tool Api: the Power Platform admin API (BAP), the Power Platform API, and the token resources.
$BapBase = 'https://api.bap.microsoft.com'
$PpApiBase = 'https://api.powerplatform.com'
$BapResource = 'https://service.powerapps.com/'
$PpApiResource = 'https://api.powerplatform.com'
$PollSeconds = 60
$PollErrorLimit = 10
$TokenMaxAgeMinutes = 30
$script:Tokens = @{}
$script:ApiEnvironments = @()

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
    return Split-NativeOutput $out $LASTEXITCODE
}

# Runs git from the work tree $Root on one path. PowerShell on Linux and macOS expands wildcards in a
# native command's bare, variable or splatted arguments against the file system, so ude-lanes[1].json
# would reach git as ude-lanes1.json when that file exists; it leaves a quoted argument as it is,
# which is why the root and the path are quoted here.
function Invoke-GitOnPath([string]$Root, [string[]]$Arguments, [string]$Path) {
    $ErrorActionPreference = 'Continue'
    $out = & git -C "$Root" @Arguments -- "$Path" 2>&1
    return Split-NativeOutput $out $LASTEXITCODE
}

function Split-NativeOutput($Out, $Code) {
    $stdout = @(); $stderr = @()
    foreach ($line in @($Out)) {
        if ($line -is [System.Management.Automation.ErrorRecord]) { $stderr += "$($line.Exception.Message)" }
        elseif ($null -ne $line) { $stdout += "$line" }
    }
    return [pscustomobject]@{ Code = $Code; Out = ($stdout -join "`n"); Err = ($stderr -join "`n") }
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

# -Tool Api: a token from the Azure CLI's sign-in, kept in memory, never printed. An access token
# lasts about an hour and a create can take longer, so a token is reused for at most
# $TokenMaxAgeMinutes (az then hands back its cached token or a refreshed one), and -Fresh asks
# again after a 401.
function Get-ApiToken([string]$Resource, [switch]$Fresh) {
    $cached = $script:Tokens[$Resource]
    if ($Fresh -or -not $cached -or ((Get-Date) - $cached.At).TotalMinutes -ge $TokenMaxAgeMinutes) {
        $azArgs = @('account', 'get-access-token', '--resource', $Resource, '--query', 'accessToken', '--output', 'tsv')
        if ($TenantId) { $azArgs += @('--tenant', $TenantId) }
        $r = Invoke-Native 'az' $azArgs
        # Only stderr goes into the message: stdout is the token.
        if ($r.Code -ne 0 -or -not "$($r.Out)".Trim()) { throw "az account get-access-token --resource $Resource failed (exit $($r.Code)): $($r.Err)" }
        $script:Tokens[$Resource] = [pscustomobject]@{ Value = "$($r.Out)".Trim(); At = Get-Date }
    }
    return $script:Tokens[$Resource].Value
}

# -Tool Api: one call. Returns the status, the headers and the parsed JSON body; throws with the
# service's error body on an HTTP error (Invoke-WebRequest throws on 4xx and 5xx in both editions).
# A 401 is retried once with a fresh token: the service didn't act on the request.
function Invoke-Api([string]$Method, [string]$Url, [string]$Resource, $Body = $null) {
    for ($attempt = 1; ; $attempt++) {
        $request = @{ Method = $Method; Uri = $Url; UseBasicParsing = $true
            Headers = @{ Authorization = "Bearer $(Get-ApiToken $Resource -Fresh:($attempt -gt 1))"; Accept = 'application/json' } }
        if ($null -ne $Body) { $request.Body = ($Body | ConvertTo-Json -Depth 20); $request.ContentType = 'application/json' }
        try { $response = Invoke-WebRequest @request; break }
        catch {
            $status = if ($_.Exception.Response) { [int]$_.Exception.Response.StatusCode } else { 'no answer' }
            if ($status -eq 401 -and $attempt -eq 1) { continue }
            $detail = if ($_.ErrorDetails -and $_.ErrorDetails.Message) { $_.ErrorDetails.Message } else { $_.Exception.Message }
            throw "$Method $(([System.Uri]$Url).AbsolutePath) failed (HTTP $status): $detail"
        }
    }
    $json = $null
    if ($response.Content -is [string] -and $response.Content.Trim()) { $json = $response.Content | ConvertFrom-Json }
    return [pscustomobject]@{ Status = [int]$response.StatusCode; Headers = $response.Headers; Json = $json }
}

# -Tool Api: an admin API environment, flattened to the fields the checks read. The domain is
# left out on purpose: Test-HasName matches any field, and a domain match isn't a name match.
function ConvertFrom-ApiEnvironment($Raw) {
    $p = $Raw.properties
    return [pscustomobject]@{
        EnvironmentId     = "$($Raw.name)"
        DisplayName       = "$($p.displayName)"
        EnvironmentUrl    = "$($p.linkedEnvironmentMetadata.instanceUrl)"
        FnoUrl            = "$($p.finOpsMetadata.url)"
        Type              = "$($p.environmentSku)"
        ProvisioningState = "$($p.provisioningState)"
        HasFno            = [bool]$p.finOpsMetadata
    }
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
    if ($Tool -eq 'Api') {
        $list = @()
        $url = "$BapBase/providers/Microsoft.BusinessAppPlatform/scopes/admin/environments?api-version=2021-04-01"
        while ($url) {
            $page = (Invoke-Api 'GET' $url $BapResource).Json
            $list += @($page.value | Where-Object { $_ } | ForEach-Object { ConvertFrom-ApiEnvironment $_ })
            $url = "$($page.nextLink)"
        }
        $script:ApiEnvironments = $list
        return $list
    }
    return @(Get-AdminPowerAppEnvironment)
}

function Get-FnoEnvironmentIds {
    if ($Tool -eq 'Api') {
        # From the list Get-AllEnvironments just read: finOpsMetadata marks finance and operations apps.
        $ids = @($script:ApiEnvironments | Where-Object { $_.HasFno } | ForEach-Object { $_.EnvironmentId })
        return , $ids
    }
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
    } elseif ($Tool -eq 'Api') {
        # The admin API groups templates by environment type; a UDE is a Sandbox.
        $groups = (Invoke-Api 'GET' "$BapBase/providers/Microsoft.BusinessAppPlatform/locations/$Region/templates?api-version=2021-04-01" $BapResource).Json
        foreach ($tpl in @($groups.sandbox | Where-Object { $_ })) {
            if ("$($tpl.name)" -notlike 'D365_FinOps_*') { continue }
            $disabled = [bool]$tpl.properties.isDisabled
            $why = if ($disabled -and $tpl.properties.disabledReason) { ": $($tpl.properties.disabledReason.code)" } else { '' }
            $shown = "$($tpl.name)  $($tpl.properties.displayName)" + $(if ($disabled) { " (disabled$why)" } else { '' })
            $rows += [pscustomobject]@{ Name = "$($tpl.name)"; Disabled = $disabled; Line = $shown }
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

if ($Tool -eq 'PowerShell' -and $PSVersionTable.PSEdition -ne 'Desktop') {
    Fail "run -Tool PowerShell in Windows PowerShell 5.1 (powershell.exe), not PowerShell $($PSVersionTable.PSVersion). Microsoft's UDE FAQ: provisioning fails under PowerShell 7. -Tool pac and -Tool Api run in either."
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
if ($MacroRegion -and $Tool -ne 'pac') { Fail '-MacroRegion needs -Tool pac (the PowerShell module has no macro region parameter, and -Tool Api lists templates by region).' }
if ($TestModules -and $Tool -ne 'pac') { Fail '-TestModules needs -Tool pac.' }
if ($Tool -eq 'Api' -and -not $Currency) { Fail '-Tool Api needs -Currency (the API requires a currency code), e.g. -Currency USD.' }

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
    # Both commands read their argument as a pathspec, where ude-lanes[1].json would match a tracked
    # ude-lanes1.json. ls-files takes --literal-pathspecs. check-ignore refuses it, and looks at the
    # index only to skip tracked files: with --no-index it matches the path itself against the ignore
    # patterns (tracking is ls-files' answer). Both answer 0 or 1; anything else means git couldn't
    # read the repository.
    $tracked = Invoke-GitOnPath $gitRoot @('--literal-pathspecs', 'ls-files', '--error-unmatch') $LanesFile
    $ignored = Invoke-GitOnPath $gitRoot @('check-ignore', '-q', '--no-index') $LanesFile
    foreach ($answer in @($tracked, $ignored)) {
        if ($answer.Code -ne 0 -and $answer.Code -ne 1) {
            $reason = @("$($answer.Err)" -split "`n" | Where-Object { $_.Trim() }) | Select-Object -First 1
            if (-not $reason) { $reason = "exit $($answer.Code)" }
            Fail "the lanes file $LanesFile is inside the git work tree $gitRoot, and git couldn't answer for ${gitRoot}: $($reason.Trim()). Pass -LanesFile outside the repository, or fix what git reports."
        }
    }
    if ($tracked.Code -eq 0) {
        Fail "the lanes file $LanesFile is tracked by git in $gitRoot. It holds environment URLs and IDs, and if a commit with it was pushed, the history keeps them: pass -LanesFile outside the repository, or untrack it (git rm --cached) and ignore it."
    }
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
} elseif ($Tool -eq 'Api') {
    if (-not (Get-Command az -ErrorAction SilentlyContinue)) {
        Fail 'az (Azure CLI) not found. -Tool Api uses its sign-in: install it and run "az login" as a Power Platform administrator.'
    }
    if ($PSVersionTable.PSEdition -eq 'Desktop') {
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    }
    try { Get-ApiToken $BapResource | Out-Null; Get-ApiToken $PpApiResource | Out-Null }
    catch { Fail "$($_.Exception.Message) Sign in with az login as a Power Platform administrator (for another directory: az login --tenant, and pass -TenantId)." }
    $locations = (Invoke-Api 'GET' "$PpApiBase/environmentmanagement/provisioning/locations?api-version=2024-10-01" $PpApiResource).Json
    if ("$($locations.locationSelectionMode)" -eq 'MacroRegion') {
        Fail 'this tenant provisions by macro region (Get Supported Locations): use -Tool pac with -MacroRegion.'
    }
    $location = @($locations.collection | Where-Object { $_.name -eq $Region }) | Select-Object -First 1
    if (-not $location -or $location.isDisabled -or -not $location.canProvisionDatabase) {
        Fail "-Region '$Region' isn't a location where this tenant can create an environment with a database."
    }
    $currencies = (Invoke-Api 'GET' "$BapBase/providers/Microsoft.BusinessAppPlatform/locations/$Region/environmentCurrencies?api-version=2020-08-01" $BapResource).Json
    if (-not @($currencies.value | Where-Object { $_.name -eq $Currency })) { Fail "-Currency '$Currency' isn't offered in $Region." }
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

# Capacity check. -Tool Api reads the tenant's capacity: available = entitled - rated use (the
# admin center's billing figure; a sandbox is rated at 1 GB of Dataverse database at least).
if ($Tool -eq 'Api') {
    $capacity = (Invoke-Api 'GET' "$PpApiBase/licensing/tenantCapacity?api-version=2024-10-01" $PpApiResource).Json
    Write-Host ""
    Write-Host 'Tenant capacity (Power Platform API, MB):'
    $availableGB = @{}
    foreach ($type in @('Database', 'File', 'FinOpsDatabase', 'FinOpsFile')) {
        $c = @($capacity.tenantCapacities | Where-Object { $_.capacityType -eq $type }) | Select-Object -First 1
        if (-not $c) { Write-Host "  $type : not reported"; continue }
        $total = [double]$c.totalCapacity; $used = [double]$c.consumption.rated
        $availableGB[$type] = [math]::Round(($total - $used) / 1024, 2)
        Write-Host ("  {0,-15} entitled {1,12:N0}  used {2,12:N0}  available {3,12:N0}  ({4})" -f $type, $total, $used, ($total - $used), $c.status)
    }
    # The service's own note, e.g. that the finance and operations figures are a preview.
    if ($capacity.capacitySummary.finOpsStatusMessage) { Write-Host "  Finance and operations: $($capacity.capacitySummary.finOpsStatusMessage)" }
    $unreported = @()
    foreach ($pair in @(@('AvailableDataverseDbGB', 'Database'), @('AvailableOperationsDbGB', 'FinOpsDatabase'))) {
        $param, $type = $pair
        $read = if ($availableGB.ContainsKey($type)) { "$($availableGB[$type]) GB" } else { 'nothing' }
        if ($PSBoundParameters.ContainsKey($param)) {
            Write-Host "  -$param $((Get-Variable $param).Value) given: it replaces what the API reports ($read)." -ForegroundColor Yellow
        } elseif ($availableGB.ContainsKey($type)) {
            Set-Variable -Name $param -Value $availableGB[$type]
        } else {
            $unreported += "-$param"
        }
    }
}
$need = $toCreate.Count * $PerEnvironmentGB
Write-Host ""
Write-Host "Capacity check: $($toCreate.Count) new environment(s) x $PerEnvironmentGB GB = $need GB of each database."
if ($toCreate.Count -gt 0) {
    if ($Tool -eq 'Api' -and $unreported.Count -gt 0) {
        Fail "the Power Platform API reports no figure for $($unreported -join ' or '); pass it from the admin center."
    }
    if ($Tool -ne 'Api' -and ($AvailableOperationsDbGB -lt 0 -or $AvailableDataverseDbGB -lt 0)) {
        Fail 'pass -AvailableOperationsDbGB and -AvailableDataverseDbGB from the Power Platform admin center (Licensing > Capacity add-ons), or use -Tool Api, which reads them.'
    }
    if ($AvailableOperationsDbGB -lt $need) {
        $hint = if ($Tool -eq 'Api' -and -not $PSBoundParameters.ContainsKey('AvailableOperationsDbGB')) { ' If the tenant owns finance and operations capacity this report leaves out (Learn names Dynamics AX (Online) and some sandbox add-ons), pass -AvailableOperationsDbGB from your licence.' } else { '' }
        Fail "Operations database capacity: $AvailableOperationsDbGB GB available, $need GB needed.$hint"
    }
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
    Write-Host "Creating $name (this can take 3 hours; waiting up to $WaitMinutes minutes)..."
    $clock = [System.Diagnostics.Stopwatch]::StartNew()
    # Template parameters for -Tool PowerShell and -Tool Api (Learn's ERP-template tutorial).
    $parameters = 'DevToolsEnabled=true|DemoDataEnabled=' + $(if ($DemoData) { 'true' } else { 'false' })
    $metadata = [pscustomobject]@{
        PostProvisioningPackages = @([pscustomobject]@{
                applicationUniqueName = $FnoAnchor
                parameters            = $parameters
            })
    }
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
        } elseif ($Tool -eq 'Api') {
            # Learn: Provision New Environment (Power Platform API). CommonDataService needs a
            # location, linkedEnvironmentMetadata.baseLanguageCode and currency.code.
            $body = [ordered]@{
                displayName               = $name
                environmentSku            = 'Sandbox'
                databaseType              = 'CommonDataService'
                location                  = $Region
                linkedEnvironmentMetadata = [ordered]@{
                    baseLanguageCode = 1033
                    currency         = @{ code = $Currency }
                    domainName       = $name
                    templates        = @($Template)
                    templateMetadata = $metadata
                }
            }
            $created = Invoke-Api 'POST' "$PpApiBase/environmentmanagement/provisioning/environments?api-version=2024-10-01" $PpApiResource $body
            $opStatus = "$($created.Json.status)"
            if ($opStatus -in @('Failed', 'ValidationFailed')) {
                throw "the create answered $opStatus $($created.Json.errorDetail | ConvertTo-Json -Depth 6 -Compress)"
            }
            Write-Host "  accepted (HTTP $($created.Status)$(if ($opStatus) { ", $opStatus" })); polling the environment list every $PollSeconds s..."
            # Learn documents no operation-status call for this API, so the poll reads the
            # environment list. A failed poll (throttled, a service error, a token that won't
            # refresh) doesn't end the wait; $PollErrorLimit failures in a row do.
            $state = 'not listed yet'
            $pollErrors = 0
            while ($true) {
                $seen = $null
                try {
                    $seen = @(Get-AllEnvironments | Where-Object { Test-HasName $_ $name }) | Select-Object -First 1
                    $pollErrors = 0
                } catch {
                    $pollErrors++
                    $state = "the last poll failed: $($_.Exception.Message)"
                    Write-Host "  poll failed ($pollErrors in a row): $($_.Exception.Message)" -ForegroundColor Yellow
                    if ($pollErrors -ge $PollErrorLimit) { throw "$PollErrorLimit polls in a row failed ($state)." }
                }
                if ($seen) {
                    $state = "$($seen.ProvisioningState)$(if (-not $seen.HasFno) { ', finance and operations apps not there yet' })"
                    if ($seen.ProvisioningState -eq 'Succeeded' -and $seen.HasFno) { break }
                    if ($seen.ProvisioningState -eq 'Failed') { throw "the environment's provisioning state is Failed." }
                }
                if ($clock.Elapsed.TotalMinutes -ge $WaitMinutes) { throw "not ready after $WaitMinutes minutes ($state)." }
                Start-Sleep -Seconds $PollSeconds
            }
        } else {
            $newArgs = @{ DisplayName = $name; EnvironmentSku = 'Sandbox'; Templates = @($Template); TemplateMetadata = $metadata
                LocationName = $Region; DomainName = $name; TimeoutInMinutes = $WaitMinutes; ProvisionDatabase = $true }
            if ($Currency) { $newArgs.CurrencyName = $Currency }
            $created = @(New-AdminPowerAppEnvironment @newArgs)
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
        Write-Host ("  create returned after {0:N0} minutes." -f $clock.Elapsed.TotalMinutes)
    } catch {
        Write-Host ("  FAILED or timed out after {0:N0} minutes: {1}" -f $clock.Elapsed.TotalMinutes, $_.Exception.Message) -ForegroundColor Red
        Write-Host "  Don't rerun until the admin center shows what happened to $name; a rerun stops on a half-made environment." -ForegroundColor Red
        $failed = $true
    }
}

# Re-read so the lanes file has IDs and URLs for created and reused environments. A create may
# have been sent, so a failed re-read still writes the lanes file (lanes marked unknown) and
# exits 2, never 1 ("nothing created").
$all = @()
$fnoIds = $null
$rereadError = $null
try {
    $all = @(Get-AllEnvironments)
    $fnoIds = Get-FnoEnvironmentIds
} catch {
    $rereadError = $_.Exception.Message
    $failed = $true
    Write-Host "Couldn't re-read the environments: $rereadError" -ForegroundColor Red
}
$result = [ordered]@{}
foreach ($lane in $Lanes) {
    $name = $names[$lane]
    $found = $all | Where-Object { Test-HasName $_ $name } | Select-Object -First 1
    $id = Get-EnvId $found
    $url = Get-EnvUrl $found
    # url is the Dataverse URL (pac auth, Visual Studio); fnoUrl is the finance and operations
    # URL (OData, custom services, the web client), known only with -Tool Api (finOpsMetadata).
    $entry = [ordered]@{ environment = $name; environmentId = $id; url = $url; fnoUrl = (Get-Prop $found @('FnoUrl')); developer = $null; status = 'ready' }
    if ($rereadError) {
        $entry.status = "unknown: the environments couldn't be re-read ($rereadError). Check $name in the admin center, then rerun the dry run."
    } elseif (-not $found) {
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
