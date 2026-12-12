"""ude-deploy.ps1 against stand-ins, never an environment.

The script under test is a copy that loads a fake CreateMetadataPackage, runs a fake ModelUtil and
waits 0 s between busy retries; PackagesLocalDirectory is a temporary folder with a fake
CreatePackage.psm1 and placeholder tools, and -Pac points at a fake pac: a Python executable, so pac
runs as its own process as on Windows (stderr, the time limit, argument quoting). What the stand-ins
can't show: Windows PowerShell 5.1 itself, taskkill's process-tree kill, and the default
-PlatformVersion (the file version of a real ModelUtil.exe); those ran on the build VM. The fakes record their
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
LANE_ID = '11111111-aaaa-4bbb-8ccc-111111111111'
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

FAKE_PAC = r'''#!/usr/bin/env python3
# Stand-in for pac.exe, run as its own process like the real one, so the script's process runner,
# stderr capture, time limit and argument quoting are exercised. Errors go to stderr.
# State: busy (deploys answered ExternalOrchestration first), fail, fail_module, silent_fail
# (exit 0 with an error and no success line), sleep (seconds before answering a deploy).
import json, os, sys, time
args = sys.argv[1:]
state_path = os.environ['FNO_TEST_PAC_STATE']
with open(state_path) as f:
    state = json.load(f)
with open(os.environ['FNO_TEST_CALLS'], 'a') as f:
    f.write(json.dumps({'tool': 'pac', 'args': args}) + '\n')
if args[:1] == ['auth']:
    if '--name' in args and not 1 <= len(args[args.index('--name') + 1]) <= 30:  # pac's documented limit
        print('Error: The length of the name should be between 1 and 30', file=sys.stderr)
        sys.exit(1)
    print(f'pac auth {args[1]}: ok')
    sys.exit(0)
if args[:2] == ['package', 'deploy']:
    time.sleep(state.get('sleep', 0))
    if state.get('busy', 0) > 0:
        state['busy'] -= 1
        with open(state_path, 'w') as f:
            json.dump(state, f)
        if state.get('busy_form') == 'erp':  # as pac answered an erp deploy during another deploy
            print('Error: Deploy failed: {"errors": [{"code": "EnvironmentStateInvalid", "message": "Environment with id '
                  "'00000000-0000-0000-0000-000000000000' is not in valid state. Current state: 'ExternalOrchestration'.\"}]}",
                  file=sys.stderr)
        else:  # as Package Deployer answered during a sync
            print('Error: Request cannot be accepted on the host environment with state: ExternalOrchestration', file=sys.stderr)
        sys.exit(1)
    package = args[args.index('--package') + 1]
    if state.get('fail') or (state.get('fail_module') and package.endswith(state['fail_module'] + '.zip')):
        print('Error: Deploy failed: DS/Sidecar operation: dbsync failed with the error code FailedDependency', file=sys.stderr)
        sys.exit(1)
    if state.get('silent_fail'):
        print('Error: Deploy failed: FailedDependency')
        sys.exit(0)
    print('Deploy completed successfully.' if '--package-type' in args else 'Package deployed successfully')
    sys.exit(0)
print('unexpected pac call: ' + ' '.join(args))
sys.exit(9)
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
        for module in ('MyModel', 'MyModelTest', 'MyModel_Ext'):
            write(self.pld / module / 'bin' / f'Dynamics.AX.{module}.dll', 'built')
        self.work = self.root / 'lane 1'  # a space, so pac's command line must be quoted
        self.calls = self.root / 'calls.jsonl'
        self.pac_state = self.root / 'pac-state.json'
        self.pac = write(self.root / 'tools' / 'pac', FAKE_PAC)
        self.pac.chmod(0o755)
        self.env = os.environ.copy()
        self.env.update({
            'FNO_TEST_CALLS': str(self.calls), 'FNO_TEST_PAC_STATE': str(self.pac_state),
            'FNO_TEST_FAKES': str(write(self.root / 'fakes.ps1', FAKE_METADATA_PACKAGE)),
            'FNO_TEST_MODELUTIL': str(write(self.root / 'modelutil.ps1', FAKE_MODELUTIL)),
            'POWERSHELL_TELEMETRY_OPTOUT': '1', 'POWERSHELL_UPDATECHECK': 'Off'})
        self.set_pac()

    def set_pac(self, **state):
        write(self.pac_state, json.dumps(state))

    def run_deploy(self, *extra, modules='MyModel,MyModelTest', packages=True, environment=True):
        args = ['-Modules', modules, '-WorkDir', str(self.work), '-Pac', str(self.pac), '-Version', '1.0.261211.130']
        if '-PlatformVersion' not in extra:
            args += ['-PlatformVersion', PLATFORM]
        if packages:
            args += ['-PackagesRoot', str(self.pld)]
        if environment:
            args += ['-Environment', ENVIRONMENT]
        r = subprocess.run([PWSH, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(self.script), *args, *extra],
                           text=True, capture_output=True, cwd=self.root, env=self.env, timeout=180)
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
        self.assertEqual([c['module'] for c in self.recorded('New-XppRuntimePackage')], ['MyModel', 'MyModelTest'])
        # The lane's own profile, named after the work folder: the only profile the script deletes.
        self.assertEqual(self.pac_calls()[:2], [['auth', 'delete', '--name', 'ude-deploy-mi-lane-1'],
                                                ['auth', 'create', '--name', 'ude-deploy-mi-lane-1', '--managedIdentity', '--environment', ENVIRONMENT]])
        deploys = self.pac_calls('package deploy')
        self.assertEqual(len(deploys), 2)
        for module, call in zip(('MyModel', 'MyModelTest'), deploys):
            self.assertEqual(call, ['package', 'deploy', '--package-type', 'erp', '--package', str(self.work / 'erp' / f'{module}.zip'),
                                    '--release-type', 'Dev', '--db-sync', 'None', '--environment', ENVIRONMENT,
                                    '--logFile', str(self.work / f'deploy-{module}.log')])
        self.assertIn('deployed', out)
        self.assertRegex(out, r'deploy MyModel: [\d.]+ s')
        self.assertRegex(out, r'MyModel: Dynamics.AX.MyModel.dll written \d{4}-\d\d-\d\d ')
        marker = json.loads((self.work / '.ude-deploy').read_text(encoding='utf-8-sig'))
        self.assertEqual(marker['modules'], ['MyModel', 'MyModelTest'])

    def test_platform_version_reaches_the_module_definitions(self):
        # Package Deployer failed on an empty Versions.Platform ("Value cannot be null. Parameter name: v1").
        r, out = self.run_deploy('-PackageOnly', environment=False)
        self.assertEqual(r.returncode, 0, out)
        (convert,) = self.recorded('ModelUtil')
        self.assertEqual(convert['platform'], PLATFORM)
        self.assertEqual(sorted(convert['modules']), ['mymodel', 'mymodeltest'])
        with zipfile.ZipFile(self.work / 'AXDeployablePackage.zip') as z:
            self.assertEqual(z.namelist().count('HotfixInstallationInfo.xml'), 1)
            self.assertIn(f'<PlatformVersion>{PLATFORM}</PlatformVersion>', z.read('HotfixInstallationInfo.xml').decode('utf-8'))
        self.assertEqual(self.pac_calls(), [], '-PackageOnly never calls pac')

    def test_unified_mode_deploys_the_template_package_with_its_full_sync(self):
        r, out = self.run_deploy('-Mode', 'Unified')
        self.assertEqual(r.returncode, 0, out)
        self.assertEqual(self.pac_calls('package deploy'), [[
            'package', 'deploy', '--package', str(self.work / 'unified' / 'TemplatePackage.dll'), '--environment', ENVIRONMENT,
            '--logFile', str(self.work / 'deploy.log')]])

    def test_waits_while_the_environment_is_busy(self):
        self.set_pac(busy=2)
        r, out = self.run_deploy(modules='MyModel')
        self.assertEqual(r.returncode, 0, out)
        self.assertEqual(len(self.pac_calls('package deploy')), 3)
        self.assertEqual(out.count('busy with another operation'), 2)

    def test_waits_on_the_erp_form_of_busy_too(self):
        self.set_pac(busy=1, busy_form='erp')
        r, out = self.run_deploy(modules='MyModel')
        self.assertEqual(r.returncode, 0, out)
        self.assertEqual(len(self.pac_calls('package deploy')), 2)

    def test_gives_up_when_the_environment_stays_busy(self):
        self.set_pac(busy=5)
        r, out = self.run_deploy('-BusyWaitMinutes', '0', modules='MyModel')
        self.assertEqual(r.returncode, 1, out)
        self.assertIn('stayed busy', out)
        self.assertEqual(len(self.pac_calls('package deploy')), 1)

    def test_a_failed_deploy_exits_1_with_pac_s_error(self):
        self.set_pac(fail=True)
        r, out = self.run_deploy(modules='MyModel')
        self.assertEqual(r.returncode, 1, out)
        self.assertIn('FailedDependency', out)
        self.assertIn('pac package deploy failed', out)
        self.assertEqual(len(self.pac_calls('package deploy')), 1, 'a failure that is not "busy" is not retried')

    def test_exit_0_without_the_success_line_is_a_failure(self):
        self.set_pac(silent_fail=True)
        r, out = self.run_deploy(modules='MyModel')
        self.assertEqual(r.returncode, 1, out)
        self.assertIn("pac exited 0 without 'Deploy completed successfully'", out)
        self.assertNotIn('\ndeployed', out)

    def test_a_hung_pac_is_killed_at_the_time_limit(self):
        self.set_pac(sleep=60)
        r, out = self.run_deploy('-TimeoutMinutes', '0.05', modules='MyModel')
        self.assertEqual(r.returncode, 1, out)
        self.assertIn('pac timed out after 0.05 minutes and was stopped', out)
        self.assertIn('msprov_operationhistory', out)

    def test_a_failure_names_the_modules_already_deployed(self):
        self.set_pac(fail_module='MyModelTest')
        r, out = self.run_deploy()
        self.assertEqual(r.returncode, 1, out)
        self.assertIn('deployed before this failure: MyModel; not deployed: MyModelTest', out)

    def test_a_module_zip_is_matched_by_its_whole_name(self):
        # MyModel must not also pick up MyModel_Ext's zip.
        r, out = self.run_deploy(modules='MyModel,MyModel_Ext')
        self.assertEqual(r.returncode, 0, out)
        packages = [c[c.index('--package') + 1] for c in self.pac_calls('package deploy')]
        self.assertEqual(packages, [str(self.work / 'erp' / 'MyModel.zip'), str(self.work / 'erp' / 'MyModel_Ext.zip')])

    def test_profile_auth_selects_the_profile_and_creates_none(self):
        r, out = self.run_deploy('-Auth', 'Profile', '-ProfileName', 'lane1', modules='MyModel')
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

    def test_deploy_only_checks_the_packaged_modules(self):
        r, out = self.run_deploy('-PackageOnly', environment=False)
        self.assertEqual(r.returncode, 0, out)
        r, out = self.run_deploy('-DeployOnly', '-Mode', 'Unified', packages=False, modules='MyModel')
        self.assertEqual(r.returncode, 2, out)
        self.assertIn('-Mode Unified deploys the whole package, which holds MyModel,MyModelTest', out)
        r, out = self.run_deploy('-DeployOnly', packages=False, modules='MyModel_Ext')
        self.assertEqual(r.returncode, 2, out)
        self.assertIn('packaged MyModel,MyModelTest, not MyModel_Ext', out)
        self.assertEqual(self.pac_calls(), [])
        r, out = self.run_deploy('-DeployOnly', packages=False, modules='MyModelTest')  # Erp: any packaged module
        self.assertEqual(r.returncode, 0, out)
        self.assertEqual(len(self.pac_calls('package deploy')), 1)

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
        r, out = self.run_deploy(modules='MyModel,NotBuilt')
        self.assertEqual(r.returncode, 2, out)
        self.assertIn('module NotBuilt has no bin', out)
        self.assertEqual(self.recorded(), [])

    def test_a_failed_conversion_stops_before_pac(self):
        self.env['FNO_TEST_MODELUTIL_FAIL'] = '1'
        r, out = self.run_deploy()
        self.assertEqual(r.returncode, 1, out)
        self.assertIn('convertToUnifiedPackage failed (exit 3)', out)
        self.assertEqual(self.pac_calls(), [])
        del self.env['FNO_TEST_MODELUTIL_FAIL']
        r, out = self.run_deploy()  # the half-made folder carries the marker, so the next run may empty it
        self.assertEqual(r.returncode, 0, out)

    def test_profile_names_protect_other_profiles(self):
        r, out = self.run_deploy('-ProfileName', 'my-service-principal', modules='MyModel')
        self.assertEqual(r.returncode, 2, out)
        self.assertIn('must start with ude-deploy-mi-', out)
        r, out = self.run_deploy('-Auth', 'Profile', modules='MyModel')
        self.assertEqual(r.returncode, 2, out)
        self.assertIn('-Auth Profile needs -ProfileName', out)
        self.assertEqual(self.pac_calls(), [])

    def test_a_profile_name_over_pacs_30_characters_stops_before_pac(self):
        self.work = self.root / 'customer-integration-lane'  # ude-deploy-mi- + 25 characters = 39
        r, out = self.run_deploy(modules='MyModel')
        self.assertEqual(r.returncode, 2, out)
        self.assertIn("'ude-deploy-mi-customer-integration-lane' has 39 characters and pac allows 30", out)
        self.assertEqual(self.pac_calls(), [])
        self.assertFalse(self.work.exists())  # stopped before making the work folder
        r, out = self.run_deploy('-ProfileName', 'ude-deploy-mi-cust-int', modules='MyModel')
        self.assertEqual(r.returncode, 0, out)
        self.assertEqual(self.pac_calls('auth create')[0][:4], ['auth', 'create', '--name', 'ude-deploy-mi-cust-int'])
        self.work = self.root / 'sixteen-chars-ok'  # exactly 30 with the prefix
        self.calls.unlink()
        r, out = self.run_deploy(modules='MyModel')
        self.assertEqual(r.returncode, 0, out)
        self.assertEqual(self.pac_calls('auth create')[0][3], 'ude-deploy-mi-sixteen-chars-ok')

    def lanes_file(self, **lanes):
        """A lanes file as ude-provision.ps1 writes it: lane -> environment, ID, Dataverse URL, F&O URL."""
        entries = {lane: {'environment': f'fnodev-{lane}', 'environmentId': entry[0], 'url': entry[1],
                          'fnoUrl': entry[1] and entry[1].replace('.crm.', '.operations.'), 'developer': None,
                          'status': entry[2] if len(entry) > 2 else 'ready'}
                   for lane, entry in lanes.items()}
        return write(self.root / 'state' / 'ude-lanes.json', json.dumps(entries, indent=2))

    def test_lanes_file_accepts_the_lanes_own_environment(self):
        other = 'https://lane2.crm.example.invalid/'
        lanes = self.lanes_file(**{'lane-1': (LANE_ID, ENVIRONMENT), 'lane2': ('22222222-2222-2222-2222-222222222222', other)})
        r, out = self.run_deploy('-LanesFile', str(lanes), modules='MyModel')  # the lane is the work folder's name
        self.assertEqual(r.returncode, 0, out)
        self.assertIn("lane lane-1: https://lane1.crm.example.invalid/, as the lanes file records (status: ready)", out)
        self.assertEqual(self.pac_calls('package deploy')[0][-3], ENVIRONMENT)
        # The URL compared without case or a trailing slash, or the environment ID.
        for environment in ('HTTPS://LANE1.crm.example.invalid', LANE_ID.upper()):
            with self.subTest(environment=environment):
                r, out = self.run_deploy('-LanesFile', str(lanes), '-Environment', environment, modules='MyModel', environment=False)
                self.assertEqual(r.returncode, 0, out)

    def test_lanes_file_gives_the_environment_when_it_is_left_out(self):
        lanes = self.lanes_file(**{'lane-1': (LANE_ID, ENVIRONMENT)})
        r, out = self.run_deploy('-LanesFile', str(lanes), modules='MyModel', environment=False)
        self.assertEqual(r.returncode, 0, out)
        self.assertEqual(self.pac_calls('auth create')[0][-1], ENVIRONMENT)
        self.assertEqual(self.pac_calls('package deploy')[0][-3], ENVIRONMENT)

    def test_lanes_file_prints_a_status_other_than_ready_and_deploys(self):
        status = 'assign the developer the System Administrator role in the environment'
        lanes = self.lanes_file(**{'lane-1': (LANE_ID, ENVIRONMENT, status)})
        r, out = self.run_deploy('-LanesFile', str(lanes), modules='MyModel', environment=False)
        self.assertEqual(r.returncode, 0, out)
        self.assertIn(f'(status: {status})', out)

    def test_lane_without_a_lanes_file_stops_the_run(self):
        r, out = self.run_deploy('-Lane', 'lane2', modules='MyModel')
        self.assertEqual(r.returncode, 2, out)
        self.assertIn('-Lane names a lane in -LanesFile', out)
        self.assertEqual(self.recorded(), [])

    def test_lanes_file_refuses_another_lanes_environment_before_anything_runs(self):
        other = 'https://lane2.crm.example.invalid/'
        lanes = self.lanes_file(**{'lane-1': (LANE_ID, ENVIRONMENT), 'lane2': ('22222222-2222-2222-2222-222222222222', other)})
        r, out = self.run_deploy('-LanesFile', str(lanes), '-Environment', other, environment=False)
        self.assertEqual(r.returncode, 2, out)
        self.assertIn("isn't lane lane-1's environment", out)
        self.assertIn(ENVIRONMENT, out)
        self.assertEqual(self.recorded(), [], 'nothing packaged, pac never called')
        r, out = self.run_deploy('-LanesFile', str(lanes), '-Lane', 'lane2', '-Environment', other, modules='MyModel', environment=False)
        self.assertEqual(r.returncode, 0, out)  # -Lane names the entry

    def test_lanes_file_problems_stop_the_run(self):
        missing = self.root / 'state' / 'none.json'
        broken = write(self.root / 'state' / 'broken.json', '{not json')
        no_url = self.lanes_file(**{'lane-1': (LANE_ID, None)})
        other_lane = write(self.root / 'state' / 'other.json', json.dumps({'lane9': {'url': ENVIRONMENT}}))
        cases = [(missing, (), "doesn't exist"), (broken, (), "isn't valid JSON"),
                 (other_lane, (), "has no lane 'lane-1'"),
                 (no_url, ('-Environment', ENVIRONMENT), "isn't lane lane-1's environment"),
                 (no_url, (), 'records no URL for lane lane-1')]
        if os.name != 'nt' and os.geteuid() != 0:  # root reads any file
            unreadable = write(self.root / 'state' / 'unreadable.json', json.dumps({'lane-1': {'url': ENVIRONMENT}}))
            unreadable.chmod(0)
            cases.append((unreadable, (), "can't be read"))
        for path, extra, message in cases:
            with self.subTest(file=path.name, extra=extra):
                r, out = self.run_deploy('-LanesFile', str(path), *extra, modules='MyModel', environment=False)
                self.assertEqual(r.returncode, 2, out)
                self.assertIn(message, out)
        self.assertEqual(self.recorded(), [])

    def test_package_only_ignores_the_lanes_file(self):
        r, out = self.run_deploy('-PackageOnly', '-LanesFile', str(self.root / 'state' / 'none.json'), environment=False)
        self.assertEqual(r.returncode, 0, out)

    def test_bad_arguments_exit_2(self):
        for extra, message in ((('-Environment', 'not a url'), 'https URL or an environment ID'),
                               (('-PackageOnly', '-DeployOnly'), 'exclude each other'),
                               (('-PlatformVersion', '7.0'), "isn't four numbers"),
                               (('-TimeoutMinutes', '0'), 'must be more than 0')):
            with self.subTest(extra=extra):
                r, out = self.run_deploy(*extra, environment='-Environment' not in extra)
                self.assertEqual(r.returncode, 2, out)
                self.assertIn(message, out)


if __name__ == '__main__':
    unittest.main()
