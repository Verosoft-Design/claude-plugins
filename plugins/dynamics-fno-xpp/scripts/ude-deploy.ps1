<#
.SYNOPSIS
Deploy compiled X++ modules from a Windows build VM to a unified developer environment (UDE),
without Visual Studio: deployable package, unified package, pac package deploy.

.DESCRIPTION
Runs on the build VM after the modules were built (labelc, xppc) in PackagesLocalDirectory, with
the tools that ship in PackagesLocalDirectory\bin. Each step is timed and prints one line:

1. package  CreatePackage.psm1's New-XppRuntimePackage for each module (a NuGet package of its
            binaries), then Microsoft.Dynamics.AXCreateDeployablePackageBase's CreateMetadataPackage:
            an LCS-format deployable package, <WorkDir>\AXDeployablePackage.zip. The script writes the
            platform version into its HotfixInstallationInfo.xml (see -PlatformVersion).
2. convert  ModelUtil.exe -convertToUnifiedPackage: a Power Platform unified package,
            <WorkDir>\unified\TemplatePackage.dll, with one <module>_<version>_managed.zip per module
            under unified\PackageAssets.
3. auth     the pac profile (-Auth).
4. deploy   -Mode Erp (default), code only: pac package deploy --package-type erp --package
            <WorkDir>\erp\<Module>.zip --release-type Dev --db-sync None --environment <URL>, once per
            module, from the module zips of step 2. It deploys the code and restarts the environment's
            AOS, with no database sync: 96-112 s a module in six runs on 10.0.49.
            -Mode Unified, with a full sync: pac package deploy --package <WorkDir>\unified\TemplatePackage.dll
            --environment <URL>, through Package Deployer, with the sync the package's module definitions
            ask for (a full one): 24.6 min in one run. Use it when a table, view, entity, menu item, form
            or security object changed.
            Module sync (--db-sync Module --modules <Module>) failed twice with pac 2.17.1: pac sends the
            module list wrapped in JSON, Microsoft's sync tool gets -module "{Modules:[MyModel]}", and its
            logger throws FormatException on the braces (pac exited 1 with DBSync FailedDependency after
            173 s, with the code already applied).
            Only the .NET Framework build of pac has `package deploy` (Learn); the dotnet-tool build
            doesn't. The NuGet package Microsoft.PowerApps.CLI holds it under tools\pac.exe.
            A deploy counts only when pac exits 0 AND prints the line the measured runs ended with:
            "Deploy completed successfully" (Erp) or "Package deployed successfully" (Unified).
            Each pac call has a time limit (-TimeoutMinutes); when it runs out, the script kills pac and
            its child processes and fails: the operation may still be running in the environment, so
            check msprov_operationhistory there before deploying again.
            While the environment runs another operation (a deploy or a sync), pac fails with
            ExternalOrchestration in its answer: "Request cannot be accepted on the host environment with
            state: ExternalOrchestration" (Package Deployer, during a sync) or EnvironmentStateInvalid,
            "Current state: 'ExternalOrchestration'" (erp, during a deploy). The script waits a minute and
            tries again, for up to -BusyWaitMinutes. In Erp mode, a failure names the modules
            already deployed: the environment then runs a mix of old and new modules.

Never run `pac package db-sync` without --db-sync: it starts a FULL database sync of the environment
(24.8 min, measured once on 10.0.49, by accident), with no prompt.

Sign-in (-Auth):
  ManagedIdentity  pac auth create --managedIdentity: the VM's system-assigned identity, added to the
                   environment as an application user with System Administrator. No secret, no person.
                   The profile is the script's own, one per work folder: ude-deploy-mi-<WorkDir's folder
                   name>, deleted and created again on each run. The script deletes no other profile.
  Profile          the pac auth profile named by -ProfileName (required), created beforehand, for
                   example for a service principal (pac auth create --applicationId --clientSecret
                   --tenant). The script selects it and never deletes or changes it.
pac keeps its profiles per Windows user in %LOCALAPPDATA%\Microsoft\PowerAppsCli\authprofiles_v2.json,
and the active profile is per Windows user too: lanes that share a Windows account must all sign in
the same way (the managed identity). A service principal's profile file holds what pac needs to sign
in as it: never copy it into a work folder or a repository. The script never prints a token or a secret.

Lanes share the build VM, so:
- PackagesLocalDirectory is shared. The script packages whatever was last built there: build and
  package a module under one lock (only one lane at a time), or pass the lane's own -PackagesRoot. It
  prints when each module's DLL was written, so a stale or foreign build shows.
- The managed identity is System Administrator in every lane's UDE, so "one UDE per lane" is a
  convention: always pass the lane's own -Environment, or pass -LanesFile, and the script deploys
  only to the environment the lanes file records for the lane.

It reads PackagesLocalDirectory and writes only under -WorkDir, except that New-XppRuntimePackage
creates an empty AdditionalFiles folder in each module's folder. It empties -WorkDir first, and
refuses a folder that has files but no .ude-deploy marker, so a mistyped path is never deleted. The
marker records the packaged modules; -DeployOnly deploys only those. It never builds, syncs the VM's
database or restarts its AOS: a UDE deploy leaves the VM's own F&O as it was.

The package is built with the VM's F&O version. Learn: building with the oldest version in use
keeps the artifacts compatible with higher runtime versions; don't deploy a build from a version
newer than the environment's. (Measured: modules built on 10.0.46 deployed to and ran on a 10.0.49 UDE.)

Exit codes: 0 deployed (or packaged, with -PackageOnly); 1 a step failed, timed out, or the
environment stayed busy; 2 bad arguments, a missing tool, or an environment the lanes file doesn't
record for the lane. PowerShell's own parameter errors (a
missing -Modules, an unknown -Mode) exit 1: run it with -NonInteractive so a missing parameter never
waits for input.

.PARAMETER Modules
The modules to deploy (e.g. MyModel,MyModelTest). Each must be built in PackagesLocalDirectory.

.PARAMETER Environment
The lane's own UDE: its Dataverse URL (https://<org>.crm.dynamics.com/) or environment ID. Required
unless -PackageOnly, or -LanesFile records it.

.PARAMETER LanesFile
Optional: a lanes file as ude-provision.ps1 writes it (lane -> environment name, environmentId, url,
fnoUrl, status). ude-provision.ps1 writes it under the account that ran it, in
%LOCALAPPDATA%\fno-ude\ude-lanes.json there. When the lane deploys as another Windows account, the
admin copies that lane's entry alone into a file the lane's account can read, and the lane passes
that file's full path. With it, the script deploys only to the environment the file records for
-Lane: -Environment must be that entry's Dataverse URL (url, compared without case or a trailing
slash) or its environment ID (environmentId), and when -Environment is left out the entry's url is
used. The entry's status is printed. A missing file, one that can't be read or isn't valid JSON, a
lane it doesn't have, or another environment stops the run (exit 2) before anything is packaged or
pac is called. Ignored with -PackageOnly. Without -LanesFile, nothing is checked.

.PARAMETER Lane
The lane's name in -LanesFile. Default: the work folder's name, as in the profile name. Only with
-LanesFile: alone, it stops the run (exit 2).

.PARAMETER WorkDir
A new, empty or earlier work folder of this script, one per lane: <drive>:\fno-ude\<lane>. Emptied
first, unless -DeployOnly. Its folder name also names the managed identity's pac profile.

.PARAMETER Pac
Path of the .NET Framework pac.exe. Default: pac on PATH.

.PARAMETER Mode
Erp (default): code only, one erp-package deploy per module, no database sync. Unified: one Package
Deployer deploy of every module, with a full database sync.

.PARAMETER ProfileName
-Auth Profile: the profile to select (required). -Auth ManagedIdentity: default ude-deploy-mi-<lane>,
from the work folder's name; another name must start with ude-deploy-mi-, the names this script owns.
pac allows 30 characters, which leaves 16 for the lane. The prefix is the only thing between lanes'
profiles: -ProfileName ude-deploy-mi-<another lane>, or two work folders with the same name under
different parents, share (and recreate) one profile. Keep one <drive>:\fno-ude\<lane> per lane.

.PARAMETER TimeoutMinutes
Time limit for each pac package deploy call. Default: 20 for Erp, 60 for Unified. pac auth calls
get 5 minutes.

.PARAMETER DeployOnly
Skip packaging and deploy what an earlier run left in -WorkDir: in Unified mode exactly the packaged
modules, in Erp mode any of them.

.PARAMETER PackageOnly
Package and convert, then stop.

.PARAMETER BusyWaitMinutes
How long to keep retrying while the environment is busy with another operation. Default: 60.

.PARAMETER Version
Package version (four parts). Default: 1.0.<yyMMdd>.<HHmm>.

.PARAMETER PlatformVersion
The platform version the modules were built with, written into the package's
HotfixInstallationInfo.xml. ModelUtil copies it into each module's fnomoduledefinition.json, and
Package Deployer fails on an empty one ("Value cannot be null. Parameter name: v1").
Default: the file version of ModelUtil.exe in PackagesLocalDirectory\bin, e.g. 7.0.7778.29 on 10.0.46.

.EXAMPLE
powershell -NoProfile -NonInteractive -File ude-deploy.ps1 -Modules MyModel,MyModelTest `
  -Environment https://<org>.crm.dynamics.com/ -WorkDir <drive>:\fno-ude\<lane> -Pac <drive>:\fno-ude\tools\pac\tools\pac.exe

.EXAMPLE
powershell -NoProfile -NonInteractive -File ude-deploy.ps1 -Modules MyModel -WorkDir <drive>:\fno-ude\<lane> `
  -LanesFile C:\Users\<lane account>\AppData\Local\fno-ude\ude-lanes.json -Pac <drive>:\fno-ude\tools\pac\tools\pac.exe
(A full path: $env:LOCALAPPDATA expands only when the shell that starts powershell is PowerShell,
not over SSH into cmd.exe.)
#>
param(
    [Parameter(Mandatory = $true)][string[]]$Modules,
    [string]$Environment,
    [Parameter(Mandatory = $true)][string]$WorkDir,
    [string]$LanesFile,
    [string]$Lane,
    [string]$PackagesRoot,
    [string]$Pac = 'pac',
    [ValidateSet('ManagedIdentity', 'Profile')][string]$Auth = 'ManagedIdentity',
    [string]$ProfileName,
    [ValidateSet('Erp', 'Unified')][string]$Mode = 'Erp',
    [double]$TimeoutMinutes,
    [string]$Version,
    [string]$PlatformVersion,
    [switch]$PackageOnly,
    [switch]$DeployOnly,
    [int]$BusyWaitMinutes = 60
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$BusyRetrySeconds = 60
$AuthTimeoutMinutes = 5
$Modules = @($Modules | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$script:Deployed = @()

function Fail([string]$Message, [int]$Code = 1) { Write-Output "FAILED: $Message"; exit $Code }

function Step([string]$Name, [scriptblock]$Body) {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    & $Body
    Write-Output ("{0}: {1:N1} s" -f $Name, $sw.Elapsed.TotalSeconds)
}

# Runs a native tool and returns its output as strings; $script:NativeExit gets the exit code.
# Windows PowerShell 5.1 turns a native tool's stderr into errors, which 'Stop' would throw on.
function Invoke-Native([string]$Exe, [string[]]$Arguments) {
    $ErrorActionPreference = 'Continue'
    $out = @(& $Exe @Arguments 2>&1 | ForEach-Object { [string]$_ })
    $script:NativeExit = $LASTEXITCODE
    return $out
}

# Quotes arguments for a Windows command line (the rules CommandLineToArgvW and .NET follow).
function ConvertTo-ArgLine([string[]]$Arguments) {
    ($Arguments | ForEach-Object {
        if ($_ -ne '' -and $_ -notmatch '[\s"]') { $_ }
        else { '"' + (($_ -replace '(\\*)"', '$1$1\"') -replace '(\\+)$', '$1$1') + '"' }
    }) -join ' '
}

# Runs pac as its own process with a time limit; returns stdout then stderr as strings. Sets
# $script:PacExit, and $script:PacTimedOut when the limit ran out and pac's process tree was killed.
function Invoke-Pac([string[]]$Arguments, [double]$Minutes) {
    $id = [guid]::NewGuid().ToString('N')
    $stdout = Join-Path $WorkDir ".pac-$id.out"; $stderr = Join-Path $WorkDir ".pac-$id.err"
    $p = Start-Process -FilePath $Pac -ArgumentList (ConvertTo-ArgLine $Arguments) -NoNewWindow -PassThru `
        -RedirectStandardOutput $stdout -RedirectStandardError $stderr
    $null = $p.Handle  # keeps ExitCode readable once the process has ended
    $script:PacTimedOut = -not $p.WaitForExit([int][Math]::Min([double][int]::MaxValue, $Minutes * 60000))
    if ($script:PacTimedOut) {
        if ($env:OS -eq 'Windows_NT') { $null = & taskkill.exe /PID $p.Id /T /F 2>&1 } else { try { $p.Kill() } catch { } }
        $null = $p.WaitForExit(15000)
        $script:PacExit = -1
    } else {
        $p.WaitForExit()
        $script:PacExit = $p.ExitCode
    }
    $out = @(Get-Content -LiteralPath $stdout -ErrorAction SilentlyContinue) + @(Get-Content -LiteralPath $stderr -ErrorAction SilentlyContinue)
    Remove-Item -LiteralPath $stdout, $stderr -Force -ErrorAction SilentlyContinue
    return @($out | ForEach-Object { [string]$_ })
}

function Show-Tail([string[]]$Lines, [int]$Count) {
    $Lines | Where-Object { $_ -match '\S' } | Select-Object -Last $Count | ForEach-Object { Write-Output "  $_" }
}

function Fail-Deploy([string]$Message) {
    if ($Mode -eq 'Erp' -and $Modules.Count -gt 1) {
        $left = @($Modules | Where-Object { $script:Deployed -notcontains $_ })
        Write-Output ("  deployed before this failure: {0}; not deployed: {1}. The environment now runs a mix of old and new modules." -f `
            $(if ($script:Deployed) { $script:Deployed -join ', ' } else { 'none' }), ($left -join ', '))
    }
    Fail $Message
}

# -- arguments -----------------------------------------------------------------------------------

if (-not $Modules) { Fail 'no -Modules' 2 }
foreach ($m in $Modules) { if ($m -notmatch '^[A-Za-z][A-Za-z0-9_]*$') { Fail "bad module name '$m'" 2 } }
if ($PackageOnly -and $DeployOnly) { Fail '-PackageOnly and -DeployOnly exclude each other' 2 }
# The lane: its folder name names the pac profile, and its entry in -LanesFile names its environment.
$folderLane = (Split-Path -Leaf $WorkDir.TrimEnd('\', '/')) -replace '[^A-Za-z0-9_-]', '-'
if ($Lane -and -not $LanesFile) { Fail '-Lane names a lane in -LanesFile: pass -LanesFile too' 2 }
if ($LanesFile -and -not $PackageOnly) {
    if (-not $Lane) { $Lane = $folderLane }
    if (-not (Test-Path -LiteralPath $LanesFile -PathType Leaf)) { Fail "the lanes file '$LanesFile' doesn't exist" 2 }
    $recorded = $null
    $lanesText = $null
    try { $lanesText = Get-Content -LiteralPath $LanesFile -Raw -ErrorAction Stop } catch { Fail "the lanes file '$LanesFile' can't be read: $($_.Exception.Message)" 2 }
    try { $recorded = $lanesText | ConvertFrom-Json -ErrorAction Stop } catch { Fail "the lanes file '$LanesFile' isn't valid JSON" 2 }
    $entry = $null
    if ($recorded) { $entry = @($recorded.PSObject.Properties | Where-Object { $_.Name -eq $Lane }) | Select-Object -First 1 }
    if (-not $entry) { Fail "the lanes file '$LanesFile' has no lane '$Lane': pass -Lane with the lane's name there" 2 }
    $recordedUrl = "$($entry.Value.url)".Trim(); $recordedId = "$($entry.Value.environmentId)".Trim()
    if (-not $Environment) {
        if (-not $recordedUrl) { Fail "the lanes file records no URL for lane $Lane (status: $($entry.Value.status)): fix its entry, or pass -Environment" 2 }
        $Environment = $recordedUrl
    } else {
        $given = $Environment.Trim().TrimEnd('/')
        $same = ($recordedUrl -and $given -ieq $recordedUrl.TrimEnd('/')) -or ($recordedId -and $given -ieq $recordedId)
        if (-not $same) {
            Fail ("-Environment $Environment isn't lane $Lane's environment: the lanes file records " +
                "$(if ($recordedUrl) { $recordedUrl } else { 'no URL' }) ($(if ($recordedId) { $recordedId } else { 'no ID' })). Deploy only to the lane's own UDE") 2
        }
    }
    $recordedStatus = "$($entry.Value.status)".Trim()
    Write-Output "lane ${Lane}: $Environment, as the lanes file records (status: $(if ($recordedStatus) { $recordedStatus } else { 'none recorded' }))"
}
if (-not $PackageOnly -and -not $Environment) { Fail '-Environment is required unless -PackageOnly (or pass -LanesFile)' 2 }
if ($Environment -and $Environment -notmatch '^(https://[A-Za-z0-9.-]+/?|[0-9a-fA-F-]{36})$') {
    Fail '-Environment must be an https URL or an environment ID' 2
}
if (-not $Version) { $Version = '1.0.' + (Get-Date).ToString('yyMMdd') + '.' + [int](Get-Date).ToString('HHmm') }
if ($Version -notmatch '^\d+\.\d+\.\d+\.\d+$') { Fail '-Version must have four numeric parts' 2 }
if (-not $PSBoundParameters.ContainsKey('TimeoutMinutes')) { $TimeoutMinutes = $(if ($Mode -eq 'Erp') { 20 } else { 60 }) }
if ($TimeoutMinutes -le 0) { Fail '-TimeoutMinutes must be more than 0' 2 }
if ($Auth -eq 'ManagedIdentity') {
    if (-not $ProfileName) { $ProfileName = "ude-deploy-mi-$folderLane" }
    if ($ProfileName -notlike 'ude-deploy-mi-*') { Fail "-Auth ManagedIdentity deletes and creates its profile, so its name must start with ude-deploy-mi- (got '$ProfileName')" 2 }
} elseif (-not $ProfileName) {
    Fail '-Auth Profile needs -ProfileName: the pac profile to select' 2
}
if ($ProfileName.Length -gt 30) {  # pac auth --name takes 1 to 30 characters (Learn, pac auth)
    Fail ("the pac profile name '$ProfileName' has $($ProfileName.Length) characters and pac allows 30: " +
        'name the work folder with 16 characters or fewer, or pass a shorter -ProfileName ude-deploy-mi-<name>') 2
}

$files = Join-Path $WorkDir 'files'
$unified = Join-Path $WorkDir 'unified'
$erp = Join-Path $WorkDir 'erp'
$zip = Join-Path $WorkDir 'AXDeployablePackage.zip'
$marker = Join-Path $WorkDir '.ude-deploy'
$templatePackage = Join-Path $unified 'TemplatePackage.dll'

if ($DeployOnly) {
    if (-not (Test-Path $templatePackage)) { Fail "no earlier package in '$WorkDir': run without -DeployOnly first" 2 }
    $packaged = $null
    try { $packaged = @((Get-Content -LiteralPath $marker -Raw | ConvertFrom-Json).modules) } catch { }
    if (-not $packaged) { Fail "'$WorkDir' doesn't record which modules it packaged: package again (run without -DeployOnly)" 2 }
    $missing = @($Modules | Where-Object { $packaged -notcontains $_ })
    if ($missing) { Fail ("'{0}' packaged {1}, not {2}: package again" -f $WorkDir, ($packaged -join ','), ($missing -join ',')) 2 }
    if ($Mode -eq 'Unified' -and @($packaged | Where-Object { $Modules -notcontains $_ }).Count) {
        Fail ("-Mode Unified deploys the whole package, which holds {0}: pass -Modules {0}, or package {1} alone" -f ($packaged -join ','), ($Modules -join ',')) 2
    }
} else {
    if (-not $PackagesRoot) {
        foreach ($drive in 'K', 'J', 'C', 'D', 'E', 'F', 'G', 'I') {
            $candidate = "${drive}:\AosService\PackagesLocalDirectory"
            if (Test-Path "$candidate\bin\ModelUtil.exe") { $PackagesRoot = $candidate; break }  # Join-Path throws on a missing drive
        }
        if (-not $PackagesRoot) { Fail 'PackagesLocalDirectory not found: pass -PackagesRoot' 2 }
    }
    $bin = Join-Path $PackagesRoot 'bin'
    foreach ($tool in 'CreatePackage.psm1', 'Microsoft.Dynamics.AXCreateDeployablePackageBase.dll', 'ModelUtil.exe', 'BaseMetadataDeployablePackage.zip') {
        if (-not (Test-Path (Join-Path $bin $tool))) { Fail "$tool not found in '$bin' (pass -PackagesRoot)" 2 }
    }
    if (-not $PlatformVersion) { $PlatformVersion = (Get-Item (Join-Path $bin 'ModelUtil.exe')).VersionInfo.FileVersion }
    if ($PlatformVersion -notmatch '^\d+\.\d+\.\d+\.\d+$') { Fail "platform version '$PlatformVersion' isn't four numbers: pass -PlatformVersion" 2 }
    $built = @{}
    foreach ($m in $Modules) {
        $dll = Join-Path (Join-Path (Join-Path $PackagesRoot $m) 'bin') "Dynamics.AX.$m.dll"
        if (-not (Test-Path $dll)) { Fail "module $m has no bin\Dynamics.AX.$m.dll in '$PackagesRoot': build it first" 2 }
        $built[$m] = (Get-Item $dll).LastWriteTimeUtc.ToString('yyyy-MM-dd HH:mm:ss') + 'Z'
    }
    if ((Test-Path $WorkDir) -and (Get-ChildItem -LiteralPath $WorkDir -Force | Select-Object -First 1) -and -not (Test-Path $marker)) {
        Fail "'$WorkDir' has files and isn't a work folder of this script (no .ude-deploy): pass a new or empty folder" 2
    }
}
if (-not $PackageOnly) {
    $pacCmd = Get-Command $Pac -ErrorAction SilentlyContinue
    if (-not $pacCmd) { Fail "pac not found ('$Pac'): unpack the NuGet package Microsoft.PowerApps.CLI and pass -Pac <folder>\tools\pac.exe" 2 }
    $Pac = $pacCmd.Source
}

# -- package and convert -------------------------------------------------------------------------

if (-not $DeployOnly) {
    if (Test-Path $WorkDir) { Remove-Item -LiteralPath $WorkDir -Recurse -Force }
    New-Item -ItemType Directory -Force $files, $unified | Out-Null
    # The marker first, so a run that fails while packaging still leaves a folder the next run may empty.
    '{"note": "work folder of ude-deploy.ps1: emptied on each run"}' | Set-Content -LiteralPath $marker
    Write-Output ("modules {0}, version {1}, platform {2}, from {3}" -f ($Modules -join ','), $Version, $PlatformVersion, $PackagesRoot)
    foreach ($m in $Modules) { Write-Output "  ${m}: Dynamics.AX.$m.dll written $($built[$m])" }

    Step 'package' {
        Import-Module (Join-Path $bin 'CreatePackage.psm1') -Force
        foreach ($m in $Modules) {
            $null = New-XppRuntimePackage -packageName $m -packageDrop (Join-Path $PackagesRoot $m) -outputDir $files `
                -metadataDir $PackagesRoot -packageVersion $Version -binDir $bin -enforceVersionCheck $true *>&1 |
                Out-File -Append (Join-Path $WorkDir 'package.log')
        }
        $nupkgs = @(Get-ChildItem $files -Filter '*.nupkg')
        if ($nupkgs.Count -ne $Modules.Count) { Fail ("expected {0} runtime packages in {1}, found {2}; see package.log" -f $Modules.Count, $files, $nupkgs.Count) }
        Add-Type -Path (Join-Path $bin 'Microsoft.Dynamics.AXCreateDeployablePackageBase.dll')
        [Microsoft.Dynamics.AXCreateDeployablePackageBase.BuildDeployablePackages]::CreateMetadataPackage($files, $zip)
        if (-not (Test-Path $zip)) { Fail "no $zip" }
        # ModelUtil -convertToUnifiedPackage copies /HotfixInstallationInfo/PlatformVersion into each module's
        # fnomoduledefinition.json (Versions.Platform). CreateMetadataPackage doesn't write it, and Package Deployer
        # then fails on the empty version ("Value cannot be null. Parameter name: v1" in System.Version.op_LessThanOrEqual).
        Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
        $archive = [IO.Compression.ZipFile]::Open($zip, [IO.Compression.ZipArchiveMode]::Update)
        try {
            $entry = $archive.GetEntry('HotfixInstallationInfo.xml')
            if (-not $entry) { Fail "no HotfixInstallationInfo.xml in $zip" }
            $reader = New-Object IO.StreamReader($entry.Open()); [xml]$info = $reader.ReadToEnd(); $reader.Close()
            $node = $info.SelectSingleNode('/HotfixInstallationInfo/PlatformVersion')
            if (-not $node) { $node = $info.DocumentElement.AppendChild($info.CreateElement('PlatformVersion')) }
            $node.InnerText = $PlatformVersion
            $entry.Delete()
            $writer = New-Object IO.StreamWriter($archive.CreateEntry('HotfixInstallationInfo.xml').Open(), (New-Object Text.UTF8Encoding($false)))
            $info.Save($writer); $writer.Close()
        } finally { $archive.Dispose() }
    }
    Write-Output ("deployable package: {0:N1} MB" -f ((Get-Item $zip).Length / 1MB))

    Step 'convert' {
        $out = Invoke-Native (Join-Path $bin 'ModelUtil.exe') @('-convertToUnifiedPackage', "-file=$zip", "-outputpath=$unified")
        $out | Out-File (Join-Path $WorkDir 'convert.log')
        if ($script:NativeExit -ne 0 -or -not (Test-Path $templatePackage)) {
            Show-Tail $out 15
            Fail "ModelUtil -convertToUnifiedPackage failed (exit $script:NativeExit); see convert.log"
        }
    }
    [pscustomobject]@{ note = 'work folder of ude-deploy.ps1: emptied on each run'; modules = $Modules; version = $Version
        platform = $PlatformVersion; built = $built; packagedAt = (Get-Date).ToUniversalTime().ToString('s') + 'Z' } |
        ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $marker
}
if ($PackageOnly) { Write-Output "packaged: $templatePackage"; exit 0 }

# -- deploy --------------------------------------------------------------------------------------

$targets = @()
if ($Mode -eq 'Erp') {
    New-Item -ItemType Directory -Force $erp | Out-Null
    foreach ($m in $Modules) {
        $pattern = '^' + [regex]::Escape($m) + '_[\d_.]+_managed\.zip$'
        $asset = @(Get-ChildItem (Join-Path $unified 'PackageAssets') -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -match $pattern })
        if ($asset.Count -ne 1) { Fail ("expected one {0}_<version>_managed.zip in {1}, found {2}" -f $m, (Join-Path $unified 'PackageAssets'), $asset.Count) }
        Copy-Item -LiteralPath $asset[0].FullName (Join-Path $erp "$m.zip") -Force
        $targets += @{ Module = $m; Name = "deploy $m"; Log = (Join-Path $WorkDir "deploy-$m.log"); Success = 'Deploy completed successfully'
            Args = @('package', 'deploy', '--package-type', 'erp', '--package', (Join-Path $erp "$m.zip"), '--release-type', 'Dev',
                '--db-sync', 'None', '--environment', $Environment) }
    }
} else {
    $targets += @{ Module = $null; Name = 'deploy'; Log = (Join-Path $WorkDir 'deploy.log'); Success = 'Package deployed successfully'
        Args = @('package', 'deploy', '--package', $templatePackage, '--environment', $Environment) }
}

Step 'auth' {
    if ($Auth -eq 'ManagedIdentity') {
        $null = Invoke-Pac @('auth', 'delete', '--name', $ProfileName) $AuthTimeoutMinutes  # this script's own profile
        $out = Invoke-Pac @('auth', 'create', '--name', $ProfileName, '--managedIdentity', '--environment', $Environment) $AuthTimeoutMinutes
    } else {
        $out = Invoke-Pac @('auth', 'select', '--name', $ProfileName) $AuthTimeoutMinutes
    }
    if ($script:PacTimedOut) { Fail "pac auth ($Auth) timed out after $AuthTimeoutMinutes minutes" }
    if ($script:PacExit -ne 0) { Show-Tail $out 10; Fail "pac auth ($Auth) failed (exit $script:PacExit)" }
}

foreach ($t in $targets) {
    Step $t.Name {
        $console = $t.Log -replace '\.log$', '.console.log'
        $clock = [Diagnostics.Stopwatch]::StartNew()
        while ($true) {
            $out = Invoke-Pac ($t.Args + @('--logFile', $t.Log)) $TimeoutMinutes
            $out | Out-File -Append $console
            if ($script:PacTimedOut) {
                Fail-Deploy "pac timed out after $TimeoutMinutes minutes and was stopped. The operation may still be running in the environment: check msprov_operationhistory there before deploying again"
            }
            if ($script:PacExit -eq 0 -or ($out -join "`n") -notmatch 'ExternalOrchestration') { break }
            if ($clock.Elapsed.TotalMinutes -ge $BusyWaitMinutes) { Fail-Deploy "the environment stayed busy with another operation for $BusyWaitMinutes minutes" }
            Write-Output "  the environment is busy with another operation; trying again in $BusyRetrySeconds s"
            Start-Sleep -Seconds $BusyRetrySeconds
        }
        Show-Tail $out 6
        if ($script:PacExit -ne 0) { Fail-Deploy "pac package deploy failed (exit $script:PacExit); see $console and $($t.Log)" }
        if (($out -join "`n") -notmatch [regex]::Escape($t.Success)) {
            Fail-Deploy "pac exited 0 without '$($t.Success)': treat the deploy as failed and check msprov_operationhistory in the environment; see $console"
        }
        if ($t.Module) { $script:Deployed += $t.Module }
    }
}
Write-Output 'deployed'
exit 0
