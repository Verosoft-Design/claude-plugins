"""ude-deploy.ps1 against stand-ins, never an environment.

The script under test is a copy that loads a fake CreateMetadataPackage, runs a fake ModelUtil and
waits 0 s between busy retries; PackagesLocalDirectory is a temporary folder with a fake
CreatePackage.psm1 and placeholder tools, and -Pac points at a fake pac. The fakes record their
calls, so the tests check what would have run: the package steps, the platform version written into
the deployable package, and pac's command lines.

Needs PowerShell: FNO_PWSH, or pwsh or powershell on PATH; skipped otherwise.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile

from fixtures import SCRIPTS, write

PWSH = next((p for p in (os.environ.get('FNO_PWSH'), shutil.which('pwsh'), shutil.which('powershell')) if p and Path(p).exists()), None)
ENVIRONMENT = 'https://lane1.crm.example.invalid/'
PLATFORM = '7.0.7778.29'

RECORD = r'''
function Add-Call($Call) { Add-Content -LiteralPath $env:FNO_TEST_CALLS -Value ($Call | ConvertTo-Json -Depth 5 -Compress) }
'''

FAKE_CREATE_PACKAGE = RECORD + r'''
# Stand-in for PackagesLocalDirectory\bin\CreatePackage.psm1.
function New-XppRuntimePackage {
    param($packageName, $packageDrop, $outputDir, $metadataDir, $packageVersion, $binDir, $enforceVersionCheck)
    Add-Call ([pscustomobject]@{ tool = 'New-XppRuntimePackage'; module = $packageName; version = $packageVersion })
    Set-Content -LiteralPath (Join-Path $outputDir "dynamicsax-$($packageName.ToLower()).$packageVersion.nupkg") -Value 'nupkg'
}
'''

FAKE_METADATA_PACKAGE = RECORD + r'''
# Stand-in for BuildDeployablePackages.CreateMetadataPackage: a zip with the runtime packages and a
# HotfixInstallationInfo.xml without PlatformVersion, as the real one writes it.
function New-FakeMetadataPackage([string]$Files, [string]$Zip) {
    Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
    $archive = [IO.Compression.ZipFile]::Open($Zip, [IO.Compression.ZipArchiveMode]::Create)
    try {
        foreach ($n in Get-ChildItem $Files -Filter '*.nupkg') {
            $null = [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, $n.FullName, "AOSService/Packages/files/$($n.Name)")
        }
        $w = New-Object IO.StreamWriter($archive.CreateEntry('HotfixInstallationInfo.xml').Open())
        $w.Write('<?xml version="1.0" encoding="utf-8"?><HotfixInstallationInfo><Name>AXDeployablePackage</Name><PlatformVersion></PlatformVersion></HotfixInstallationInfo>')
        $w.Close()
    } finally { $archive.Dispose() }
}
'''

FAKE_MODELUTIL = RECORD + r'''
# Stand-in for ModelUtil.exe -convertToUnifiedPackage: reads PlatformVersion from the deployable
# package, as the real one does, and writes TemplatePackage.dll plus one managed zip per module.
$file = ($args | Where-Object { $_ -like '-file=*' }) -replace '^-file=', ''
$outDir = ($args | Where-Object { $_ -like '-outputpath=*' }) -replace '^-outputpath=', ''
Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
$archive = [IO.Compression.ZipFile]::OpenRead($file)
try {
    $r = New-Object IO.StreamReader($archive.GetEntry('HotfixInstallationInfo.xml').Open()); [xml]$info = $r.ReadToEnd(); $r.Close()
    $modules = @($archive.Entries | Where-Object { $_.Name -like '*.nupkg' } | ForEach-Object { ($_.Name -split '\.')[0] -replace '^dynamicsax-', '' })
} finally { $archive.Dispose() }
$platform = $info.HotfixInstallationInfo.PlatformVersion
Add-Call ([pscustomobject]@{ tool = 'ModelUtil'; platform = $platform; modules = $modules })
if ($env:FNO_TEST_MODELUTIL_FAIL) { Write-Output 'Error: conversion failed'; exit 3 }
New-Item -ItemType Directory -Force (Join-Path $outDir 'PackageAssets') | Out-Null
Set-Content -LiteralPath (Join-Path $outDir 'TemplatePackage.dll') -Value 'dll'
foreach ($m in $modules) {
    $definition = @{ Name = $m; Versions = @{ Platform = $platform } } | ConvertTo-Json -Compress
    Set-Content -LiteralPath (Join-Path $outDir "PackageAssets/$($m)_1_0_0_1_managed.zip") -Value $definition
}
exit 0
'''

FAKE_PAC = RECORD + r'''
# Stand-in for pac.exe. State: {"busy": <deploys answered ExternalOrchestration first>, "fail": bool}.
# It writes errors to the output stream: an in-process script's [Console]::Error would bypass 2>&1,
# where the real pac.exe's stderr is captured.
$statePath = $env:FNO_TEST_PAC_STATE
$state = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
Add-Call ([pscustomobject]@{ tool = 'pac'; args = @($args) })
if ($args[0] -eq 'auth') { Write-Output "pac auth $($args[1]): ok"; exit 0 }
if ($args[0] -eq 'package' -and $args[1] -eq 'deploy') {
    if ($state.busy -gt 0) {
        $state.busy = $state.busy - 1
        $state | ConvertTo-Json | Set-Content -LiteralPath $statePath
        Write-Output 'Error: Request cannot be accepted on the host environment with state: ExternalOrchestration'
        exit 1
    }
    if ($state.fail) { Write-Output 'Error: Deploy failed: DS/Sidecar operation: dbsync failed with the error code FailedDependency'; exit 1 }
    Write-Output 'Deploy completed successfully.'
    exit 0
}
Write-Output "unexpected pac call: $args"; exit 9
'''

SUBSTITUTIONS = [
    ("        Add-Type -Path (Join-Path $bin 'Microsoft.Dynamics.AXCreateDeployablePackageBase.dll')\n", '        . $env:FNO_TEST_FAKES\n'),
    ('[Microsoft.Dynamics.AXCreateDeployablePackageBase.BuildDeployablePackages]::CreateMetadataPackage($files, $zip)',
     'New-FakeMetadataPackage $files $zip'),
    ("Invoke-Native (Join-Path $bin 'ModelUtil.exe')", 'Invoke-Native $env:FNO_TEST_MODELUTIL'),
    ('$BusyRetrySeconds = 60', '$BusyRetrySeconds = 0'),
]


def script_copy(root):
    source = (SCRIPTS / 'ude-deploy.ps1').read_text(encoding='utf-8')
    for old, new in SUBSTITUTIONS:
        if source.count(old) != 1:
            raise AssertionError(f'expected once in ude-deploy.ps1: {old}')
        source = source.replace(old, new)
    return write(root / 'deploy.ps1', source)


@unittest.skipUnless(PWSH, 'PowerShell not found: set FNO_PWSH or put pwsh on PATH')
class UdeDeployTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.script = script_copy(self.root)
        self.pld = self.root / 'PackagesLocalDirectory'
        write(self.pld / 'bin' / 'CreatePackage.psm1', FAKE_CREATE_PACKAGE)
        for tool in ('Microsoft.Dynamics.AXCreateDeployablePackageBase.dll', 'ModelUtil.exe', 'BaseMetadataDeployablePackage.zip'):
            write(self.pld / 'bin' / tool, 'placeholder')
        for module in ('TAG', 'TAGTest'):
            write(self.pld / module / 'bin' / f'Dynamics.AX.{module}.dll', 'built')
        self.work = self.root / 'work'
        self.calls = self.root / 'calls.jsonl'
        self.pac_state = self.root / 'pac-state.json'
        self.pac = write(self.root / 'tools' / 'pac.ps1', FAKE_PAC)
        self.env = os.environ.copy()
        self.env.update({
            'FNO_TEST_CALLS': str(self.calls), 'FNO_TEST_PAC_STATE': str(self.pac_state),
            'FNO_TEST_FAKES': str(write(self.root / 'fakes.ps1', FAKE_METADATA_PACKAGE)),
            'FNO_TEST_MODELUTIL': str(write(self.root / 'modelutil.ps1', FAKE_MODELUTIL)),
            'POWERSHELL_TELEMETRY_OPTOUT': '1', 'POWERSHELL_UPDATECHECK': 'Off'})
        self.set_pac()

    def set_pac(self, busy=0, fail=False):
        write(self.pac_state, json.dumps({'busy': busy, 'fail': fail}))

    def run_deploy(self, *extra, modules='TAG,TAGTest', packages=True, environment=True):
        args = ['-Modules', modules, '-WorkDir', str(self.work), '-Pac', str(self.pac), '-Version', '1.0.261211.130']
        if '-PlatformVersion' not in extra:
            args += ['-PlatformVersion', PLATFORM]
        if packages:
            args += ['-PackagesRoot', str(self.pld)]
        if environment:
            args += ['-Environment', ENVIRONMENT]
        r = subprocess.run([PWSH, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(self.script), *args, *extra],
                           text=True, capture_output=True, cwd=self.root, env=self.env, timeout=120)
        return r, r.stdout + r.stderr

    def recorded(self, tool=None):
        if not self.calls.exists():
            return []
        calls = [json.loads(line) for line in self.calls.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
        return [c for c in calls if tool is None or c['tool'] == tool]

    def pac_calls(self, verb=None):
        return [c['args'] for c in self.recorded('pac') if verb is None or c['args'][:2] == verb.split()]

    def test_erp_mode_deploys_each_module_code_only_by_default(self):
        r, out = self.run_deploy()
        self.assertEqual(r.returncode, 0, out)
        self.assertEqual([c['module'] for c in self.recorded('New-XppRuntimePackage')], ['TAG', 'TAGTest'])
        self.assertEqual(self.pac_calls('auth create'), [['auth', 'create', '--name', 'ude-deploy', '--managedIdentity', '--environment', ENVIRONMENT]])
        deploys = self.pac_calls('package deploy')
        self.assertEqual(len(deploys), 2)
        for module, call in zip(('TAG', 'TAGTest'), deploys):
            self.assertEqual(call, ['package', 'deploy', '--package-type', 'erp', '--package', str(self.work / 'erp' / f'{module}.zip'),
                                    '--release-type', 'Dev', '--db-sync', 'None', '--environment', ENVIRONMENT,
                                    '--logFile', str(self.work / f'deploy-{module}.log')])
        self.assertIn('deployed', out)
        self.assertRegex(out, r'deploy TAG: [\d.]+ s')

    def test_platform_version_reaches_the_module_definitions(self):
        # Package Deployer failed on an empty Versions.Platform ("Value cannot be null. Parameter name: v1").
        r, out = self.run_deploy('-PackageOnly', environment=False)
        self.assertEqual(r.returncode, 0, out)
        (convert,) = self.recorded('ModelUtil')
        self.assertEqual(convert['platform'], PLATFORM)
        self.assertEqual(sorted(convert['modules']), ['tag', 'tagtest'])
        with zipfile.ZipFile(self.work / 'AXDeployablePackage.zip') as z:
            self.assertEqual(z.namelist().count('HotfixInstallationInfo.xml'), 1)
            self.assertIn(f'<PlatformVersion>{PLATFORM}</PlatformVersion>', z.read('HotfixInstallationInfo.xml').decode('utf-8'))
        self.assertEqual(self.pac_calls(), [], '-PackageOnly never calls pac')

    def test_unified_mode_deploys_the_template_package_with_no_sync_flags(self):
        r, out = self.run_deploy('-Mode', 'Unified')
        self.assertEqual(r.returncode, 0, out)
        self.assertEqual(self.pac_calls('package deploy'), [[
            'package', 'deploy', '--package', str(self.work / 'unified' / 'TemplatePackage.dll'), '--environment', ENVIRONMENT,
            '--logFile', str(self.work / 'deploy.log')]])

    def test_waits_while_the_environment_is_busy(self):
        self.set_pac(busy=2)
        r, out = self.run_deploy(modules='TAG')
        self.assertEqual(r.returncode, 0, out)
        self.assertEqual(len(self.pac_calls('package deploy')), 3)
        self.assertEqual(out.count('busy with another operation'), 2)

    def test_gives_up_when_the_environment_stays_busy(self):
        self.set_pac(busy=5)
        r, out = self.run_deploy('-BusyWaitMinutes', '0', modules='TAG')
        self.assertEqual(r.returncode, 1, out)
        self.assertIn('stayed busy', out)
        self.assertEqual(len(self.pac_calls('package deploy')), 1)

    def test_a_failed_deploy_exits_1_with_pac_s_error(self):
        self.set_pac(fail=True)
        r, out = self.run_deploy(modules='TAG')
        self.assertEqual(r.returncode, 1, out)
        self.assertIn('FailedDependency', out)
        self.assertIn('pac package deploy failed', out)
        self.assertEqual(len(self.pac_calls('package deploy')), 1, 'a failure that is not "busy" is not retried')

    def test_profile_auth_selects_the_profile_and_creates_none(self):
        r, out = self.run_deploy('-Auth', 'Profile', '-ProfileName', 'lane1', modules='TAG')
        self.assertEqual(r.returncode, 0, out)
        self.assertEqual(self.pac_calls('auth select'), [['auth', 'select', '--name', 'lane1']])
        self.assertEqual(self.pac_calls('auth create') + self.pac_calls('auth delete'), [])

    def test_deploy_only_reuses_the_last_package(self):
        r, out = self.run_deploy('-PackageOnly', environment=False)
        self.assertEqual(r.returncode, 0, out)
        r, out = self.run_deploy('-DeployOnly', packages=False)
        self.assertEqual(r.returncode, 0, out)
        self.assertEqual(len(self.recorded('ModelUtil')), 1, 'nothing packaged again')
        self.assertEqual(len(self.pac_calls('package deploy')), 2)

    def test_deploy_only_without_a_package_is_refused(self):
        r, out = self.run_deploy('-DeployOnly', packages=False)
        self.assertEqual(r.returncode, 2, out)
        self.assertIn('run without -DeployOnly first', out)

    def test_refuses_to_empty_a_folder_it_did_not_make(self):
        keep = write(self.work / 'notes.txt', 'someone else')
        r, out = self.run_deploy()
        self.assertEqual(r.returncode, 2, out)
        self.assertIn('.ude-deploy', out)
        self.assertTrue(keep.exists())
        self.assertEqual(self.recorded(), [])

    def test_empties_its_own_work_folder_on_the_next_run(self):
        r, out = self.run_deploy('-PackageOnly', environment=False)
        self.assertEqual(r.returncode, 0, out)
        stale = write(self.work / 'files' / 'stale.nupkg', 'old')
        r, out = self.run_deploy('-PackageOnly', environment=False)
        self.assertEqual(r.returncode, 0, out)
        self.assertFalse(stale.exists())

    def test_an_unbuilt_module_is_refused(self):
        r, out = self.run_deploy(modules='TAG,NotBuilt')
        self.assertEqual(r.returncode, 2, out)
        self.assertIn('module NotBuilt has no bin', out)
        self.assertEqual(self.recorded(), [])

    def test_a_failed_conversion_stops_before_pac(self):
        self.env['FNO_TEST_MODELUTIL_FAIL'] = '1'
        r, out = self.run_deploy()
        self.assertEqual(r.returncode, 1, out)
        self.assertIn('convertToUnifiedPackage failed (exit 3)', out)
        self.assertEqual(self.pac_calls(), [])

    def test_bad_arguments_exit_2(self):
        for extra, message in ((('-Environment', 'not a url'), 'https URL or an environment ID'),
                               (('-PackageOnly', '-DeployOnly'), 'exclude each other'),
                               (('-PlatformVersion', '7.0'), "isn't four numbers")):
            with self.subTest(extra=extra):
                r, out = self.run_deploy(*extra, environment='-Environment' not in extra)
                self.assertEqual(r.returncode, 2, out)
                self.assertIn(message, out)


if __name__ == '__main__':
    unittest.main()
