"""ude-provision.ps1 against stand-ins, never a tenant.

The -Tool PowerShell path runs against a fake Microsoft.PowerApps.Administration.PowerShell
module whose objects have the properties module 2.0.220 builds (CreateEnvironmentObject,
CreateTemplateObject, CreateHttpResponse): the environment URL is only under
Internal.properties.linkedEnvironmentMetadata.instanceUrl, and a failed or timed-out create
returns an object with a Code instead of throwing. The pac path runs against a fake pac.
The -Tool Api path runs against a fake az and a local HTTP server that answers with the shapes
a real tenant returned on 2026-12-10 (admin environment list with nextLink, sandbox templates
grouped by type, locations, currencies, tenant capacity).

Needs PowerShell: FNO_PWSH, or pwsh or powershell on PATH; skipped otherwise. The script under
test is a copy that skips the Windows PowerShell edition check and calls the stand-ins by path,
so a real pac, module, az or tenant is never used.
"""
import http.server
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.parse
from unittest.mock import patch

from fixtures import SCRIPTS, write

PWSH = next((p for p in (os.environ.get('FNO_PWSH'), shutil.which('pwsh'), shutil.which('powershell')) if p and Path(p).exists()), None)

FAKE_MODULE = r'''
# Stand-in for Microsoft.PowerApps.Administration.PowerShell (shapes from module 2.0.220).
function Read-State { Get-Content -LiteralPath $env:FNO_TEST_STATE -Raw | ConvertFrom-Json }
function Add-Call($Call) { Add-Content -LiteralPath $env:FNO_TEST_CALLS -Value ($Call | ConvertTo-Json -Depth 10 -Compress) }

function ConvertTo-EnvObject($Raw) {
    $o = [pscustomobject]@{
        EnvironmentName = $Raw.name; DisplayName = $Raw.properties.displayName; Description = $Raw.properties.description
        IsDefault = $false; Location = $Raw.location; CreatedTime = '2026-12-01T00:00:00Z'; CreatedBy = $null
        LastModifiedTime = '2026-12-01T00:00:00Z'; LastModifiedBy = $null; CreationType = 'User'
        EnvironmentType = $Raw.properties.environmentSku
        CommonDataServiceDatabaseProvisioningState = $Raw.properties.provisioningState
        CommonDataServiceDatabaseType = 'Common Data Service for Apps'
        Internal = $Raw; InternalCds = $null
    }
    if ($Raw.properties.linkedEnvironmentMetadata) {
        $o | Add-Member -NotePropertyName OrganizationId -NotePropertyValue $Raw.properties.linkedEnvironmentMetadata.resourceId
    }
    return $o
}

function Add-PowerAppsAccount { param([string]$Endpoint) }

function Get-AdminPowerAppEnvironment {
    param([string]$EnvironmentName, [bool]$ReturnCdsDatabaseType)
    foreach ($raw in @((Read-State).environments | Where-Object { $_ })) {
        if (-not $EnvironmentName -or $raw.name -eq $EnvironmentName) { ConvertTo-EnvObject $raw }
    }
}

function Get-AdminPowerAppCdsDatabaseTemplates {
    param([string]$LocationName)
    foreach ($t in @((Read-State).templates | Where-Object { $_ })) {
        [pscustomobject]@{ TemplateName = $t.name; TemplateLocation = $LocationName; TemplateDisplayName = $t.displayName; IsDisabled = $t.isDisabled }
    }
}

function New-AdminPowerAppEnvironment {
    param([string]$DisplayName, [string]$LocationName, [string]$RegionName, [string]$EnvironmentSku,
        [switch]$ProvisionDatabase, [string]$CurrencyName, [string]$LanguageName, [string[]]$Templates,
        [object]$TemplateMetadata, [string]$SecurityGroupId = $null, [string]$DomainName = $null,
        [string]$Description = $null, [bool]$WaitUntilFinished = $true, [int]$TimeoutInMinutes = 10080)
    Add-Call ([pscustomobject]@{ DisplayName = $DisplayName; DomainName = $DomainName; TimeoutInMinutes = $TimeoutInMinutes; CurrencyName = $CurrencyName
            EnvironmentSku = $EnvironmentSku; LocationName = $LocationName; Templates = @($Templates)
            ProvisionDatabase = [bool]$ProvisionDatabase; TemplateMetadata = $TemplateMetadata })
    $state = Read-State
    if ($state.create -eq 'error') {
        return [pscustomobject]@{ Code = 400; Description = 'Bad Request'; Headers = @{}
            Error = [pscustomobject]@{ code = 'BadRequest'; message = 'The request is not valid.' }; Errors = $null; Internal = $null }
    }
    # Without a domain the service picks one, so the stand-in does too.
    $domain = if ($DomainName) { $DomainName } else { 'org0a1b2c3d' }
    $meta = [pscustomobject]@{ resourceId = '00000000-0000-0000-0000-0000000000aa'; type = 'Dynamics365Instance'; domainName = $domain }
    if ($state.create -notin @('nourl', 'timeout')) {
        $meta | Add-Member -NotePropertyName instanceUrl -NotePropertyValue "https://$domain.crm.example.invalid/"
    }
    $name = '00000000-0000-0000-0000-0000000000a' + @($state.environments | Where-Object { $_ }).Count
    $raw = [pscustomobject]@{ id = "/providers/Microsoft.BusinessAppPlatform/environments/$name"; name = $name; location = $LocationName
        properties = [pscustomobject]@{ displayName = $DisplayName; environmentSku = $EnvironmentSku
            provisioningState = $(if ($state.create -eq 'timeout') { 'Provisioning' } else { 'Succeeded' })
            linkedEnvironmentMetadata = $meta } }
    $state.environments = @(@($state.environments | Where-Object { $_ }) + $raw)
    $state | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $env:FNO_TEST_STATE -Encoding UTF8
    if ($state.create -eq 'timeout') {
        return [pscustomobject]@{ Code = 408; Description = 'Request Timeout'; Headers = @{}
            Error = "Provision timeout ($TimeoutInMinutes minutes)."; Internal = $null }
    }
    return Get-AdminPowerAppEnvironment -EnvironmentName $name -ReturnCdsDatabaseType $true
}
'''

FAKE_PAC = r'''
# Stand-in for pac: the admin verbs ude-provision.ps1 calls.
$a = @($args)
Add-Content -LiteralPath $env:FNO_TEST_CALLS -Value (ConvertTo-Json -InputObject @($a) -Compress)
$state = Get-Content -LiteralPath $env:FNO_TEST_STATE -Raw | ConvertFrom-Json
$envs = @($state.pac | Where-Object { $_ })
function Get-Opt([string]$Name) { $i = [array]::IndexOf($a, $Name); if ($i -ge 0) { return $a[$i + 1] } }
switch ("$($a[0]) $($a[1])") {
    'admin list' {
        if ($a -contains '--application') { $envs = @($envs | Where-Object { $_.fno }) }
        ConvertTo-Json -Depth 5 -InputObject @($envs | ForEach-Object { $_ | Select-Object -Property * -ExcludeProperty fno })
        exit 0
    }
    'admin list-app-templates' {
        'Template Name          Template Location  Template Display Name  Is Disabled'
        'D365_FinOps_Finance    canada             Finance                False'
        exit 0
    }
    'admin create' {
        $domain = Get-Opt '--domain'
        $new = [pscustomobject]@{ DisplayName = (Get-Opt '--name'); EnvironmentId = "00000000-0000-0000-0000-00000000000$($envs.Count + 1)"
            Type = 'Sandbox'; fno = $true }
        if ($state.create -ne 'nourl') { $new | Add-Member -NotePropertyName EnvironmentUrl -NotePropertyValue "https://$domain.crm.example.invalid/" }
        $state.pac = @($envs + $new)
        $state | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $env:FNO_TEST_STATE -Encoding UTF8
        '{"result":"ok"}'
        exit 0
    }
    'admin assign-user' { 'ok'; exit 0 }
}
Write-Output "unknown pac verb: $($a -join ' ')"
exit 3
'''

FAKE_AZ = r'''
# Stand-in for az account get-access-token: prints a fake token, or fails like a signed-out az.
$a = @($args)
Add-Content -LiteralPath $env:FNO_TEST_CALLS -Value (ConvertTo-Json -InputObject (@('az') + $a) -Compress)
if ($env:FNO_TEST_AZ_FAIL) { exit 1 }
$resource = $a[[array]::IndexOf($a, '--resource') + 1]
# A new token on every call, as if az refreshed it: the server can tell them apart.
$n = @(Get-Content -LiteralPath $env:FNO_TEST_CALLS).Count
'fake-token-' + ($resource -replace '[^a-z]', '') + "-$n"
exit 0
'''

# The copy under test: no edition check, stand-ins by path. Each pair must match exactly once.
SUBSTITUTIONS = [
    ("if ($Tool -eq 'PowerShell' -and $PSVersionTable.PSEdition -ne 'Desktop') {", 'if ($false) {'),
    ('Get-Command pac -ErrorAction SilentlyContinue', 'Get-Command $env:FNO_TEST_PAC -ErrorAction SilentlyContinue'),
    ("Invoke-Native 'pac' $PacArgs", 'Invoke-Native $env:FNO_TEST_PAC $PacArgs'),
    ('    Import-Module Microsoft.PowerApps.Administration.PowerShell\n', '    Import-Module $env:FNO_TEST_MODULE\n'),
    ('Get-Command az -ErrorAction SilentlyContinue', 'Get-Command $env:FNO_TEST_AZ -ErrorAction SilentlyContinue'),
    ("Invoke-Native 'az' $azArgs", 'Invoke-Native $env:FNO_TEST_AZ $azArgs'),
    ("$BapBase = 'https://api.bap.microsoft.com'", '$BapBase = $env:FNO_TEST_API'),
    ("$PpApiBase = 'https://api.powerplatform.com'", '$PpApiBase = $env:FNO_TEST_API'),
    ('$PollSeconds = 60', '$PollSeconds = 1'),
    ('$clock.Elapsed.TotalMinutes -ge $WaitMinutes) { throw', '$clock.Elapsed.TotalSeconds -ge 3) { throw'),
]


def script_copy(root):
    source = (SCRIPTS / 'ude-provision.ps1').read_text(encoding='utf-8')
    for old, new in SUBSTITUTIONS:
        if source.count(old) != 1:
            raise AssertionError(f'expected once in ude-provision.ps1: {old}')
        source = source.replace(old, new)
    return write(root / 'ude.ps1', source)


def raw_env(n, display_name, domain, sku='Sandbox', url=True):
    """An environment as the admin API returns it, which the module keeps under Internal."""
    meta = {'resourceId': f'00000000-0000-0000-0000-0000000000b{n}', 'type': 'Dynamics365Instance', 'domainName': domain}
    if url:
        meta['instanceUrl'] = f'https://{domain}.crm.example.invalid/'
    name = f'00000000-0000-0000-0000-0000000000c{n}'
    return {'id': f'/providers/Microsoft.BusinessAppPlatform/environments/{name}', 'name': name, 'location': 'canada',
            'properties': {'displayName': display_name, 'environmentSku': sku, 'provisioningState': 'Succeeded',
                           'linkedEnvironmentMetadata': meta}}


def pac_env(n, display_name, domain, sku='Sandbox', fno=True):
    return {'DisplayName': display_name, 'EnvironmentId': f'00000000-0000-0000-0000-0000000000d{n}',
            'EnvironmentUrl': f'https://{domain}.crm.example.invalid/', 'Type': sku, 'fno': fno}


@unittest.skipUnless(PWSH, 'PowerShell not found: set FNO_PWSH or put pwsh on PATH')
class UdeProvisionTests(unittest.TestCase):
    LANE, NAME = 'lane1', 'fnot-lane1'

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.script = script_copy(self.root)
        module = write(self.root / 'modules' / 'Microsoft.PowerApps.Administration.PowerShell'
                       / 'Microsoft.PowerApps.Administration.PowerShell.psm1', FAKE_MODULE)
        self.state = self.root / 'state.json'
        self.calls = self.root / 'calls.jsonl'
        self.lanes = self.root / 'lanes' / 'ude-lanes.json'
        self.env = os.environ.copy()
        self.env.update({
            'PSModulePath': str(self.root / 'modules') + os.pathsep + os.environ.get('PSModulePath', ''),
            'FNO_TEST_STATE': str(self.state), 'FNO_TEST_CALLS': str(self.calls),
            'FNO_TEST_PAC': str(write(self.root / 'bin' / 'pac.ps1', FAKE_PAC)), 'FNO_TEST_MODULE': str(module),
            'POWERSHELL_TELEMETRY_OPTOUT': '1', 'POWERSHELL_UPDATECHECK': 'Off'})
        self.set_state()

    def set_state(self, environments=(), pac=(), create='ok'):
        templates = [{'name': 'D365_FinOps_Finance', 'displayName': 'Finance', 'isDisabled': False}]
        write(self.state, json.dumps({'environments': list(environments), 'pac': list(pac), 'templates': templates, 'create': create}))

    def run_ps(self, *extra, tool='PowerShell'):
        args = ['-Lanes', self.LANE, '-NamePrefix', 'fnot', '-Template', 'D365_FinOps_Finance', '-Region', 'canada',
                '-AvailableOperationsDbGB', '10', '-AvailableDataverseDbGB', '10', '-LanesFile', str(self.lanes),
                '-Tool', tool, *extra]
        r = subprocess.run([PWSH, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(self.script), *args],
                           text=True, capture_output=True, cwd=self.root, env=self.env, timeout=120)
        return r, r.stdout + r.stderr

    def recorded_calls(self):
        if not self.calls.exists():
            return []
        return [json.loads(line) for line in self.calls.read_text(encoding='utf-8-sig').splitlines() if line.strip()]

    def lane_entry(self):
        return json.loads(self.lanes.read_text(encoding='utf-8-sig'))[self.LANE]

    # -- -Tool PowerShell ----------------------------------------------------------------------

    def test_creates_with_domain_and_timeout_and_finds_the_url(self):
        r, out = self.run_ps('-WaitMinutes', '90', '-Currency', 'CAD', '-Apply')
        self.assertEqual(r.returncode, 0, out)
        (call,) = self.recorded_calls()
        self.assertEqual(call['DisplayName'], self.NAME)
        self.assertEqual(call['DomainName'], self.NAME)
        self.assertEqual(call['TimeoutInMinutes'], 90)
        self.assertEqual(call['CurrencyName'], 'CAD')
        self.assertEqual((call['EnvironmentSku'], call['LocationName'], call['Templates']), ('Sandbox', 'canada', ['D365_FinOps_Finance']))
        self.assertTrue(call['ProvisionDatabase'])
        self.assertIn('DevToolsEnabled=true|DemoDataEnabled=false', json.dumps(call['TemplateMetadata']))
        entry = self.lane_entry()
        self.assertEqual(entry['url'], f'https://{self.NAME}.crm.example.invalid/')
        self.assertIsNone(entry['fnoUrl'], 'the module has no finOpsMetadata, so no finance and operations URL')
        self.assertTrue(entry['environmentId'])
        self.assertEqual(entry['status'], 'ready')

    def test_waits_300_minutes_by_default(self):
        # The first real create (2026-12-10) took 2 h 58 min: 180 left one minute to spare.
        r, out = self.run_ps('-Currency', 'CAD', '-Apply')
        self.assertEqual(r.returncode, 0, out)
        (call,) = self.recorded_calls()
        self.assertEqual(call['TimeoutInMinutes'], 300)

    def test_error_object_from_create_is_a_failure(self):
        self.set_state(create='error')
        r, out = self.run_ps('-Apply')
        self.assertEqual(r.returncode, 2, out)
        self.assertIn('returned 400', out)
        self.assertNotIn('create returned', out)
        self.assertTrue(self.lane_entry()['status'].startswith('missing'))

    def test_timeout_object_from_create_is_a_failure(self):
        self.set_state(create='timeout')
        r, out = self.run_ps('-Apply')
        self.assertEqual(r.returncode, 2, out)
        self.assertIn('returned 408', out)
        self.assertTrue(self.lane_entry()['status'].startswith('URL unknown'))

    def test_missing_url_is_reported_not_called_a_suffix(self):
        self.set_state(create='nourl')
        r, out = self.run_ps('-Apply')
        self.assertEqual(r.returncode, 2, out)
        status = self.lane_entry()['status']
        self.assertTrue(status.startswith('URL unknown'), status)
        self.assertNotIn('suffix', status)

    def test_domain_in_use_is_found_through_internal(self):
        self.set_state(environments=[raw_env(1, 'someone-else', self.NAME)])
        r, out = self.run_ps('-Apply')
        self.assertEqual(r.returncode, 1, out)
        self.assertIn('already used by another environment', out)
        self.assertEqual(self.recorded_calls(), [])

    def test_existing_environment_needs_reuse_flag(self):
        self.set_state(environments=[raw_env(1, self.NAME, self.NAME)])
        r, out = self.run_ps()
        self.assertEqual(r.returncode, 1, out)
        self.assertIn('finance and operations apps: unknown', out)
        r, out = self.run_ps('-ReuseExisting', self.LANE, '-Apply')
        self.assertEqual(r.returncode, 0, out)
        self.assertIn('developer tools not checked', out)
        self.assertEqual(self.recorded_calls(), [])
        self.assertEqual(self.lane_entry()['url'], f'https://{self.NAME}.crm.example.invalid/')

    # -- -Tool pac: reuse needs the lanes file or -ReuseExisting ---------------------------------

    def test_pac_sandbox_not_in_lanes_file_needs_reuse_flag(self):
        self.set_state(pac=[pac_env(1, self.NAME, self.NAME)])
        r, out = self.run_ps(tool='pac')
        self.assertEqual(r.returncode, 1, out)
        self.assertIn("lanes file doesn't record it", out)
        r, out = self.run_ps('-ReuseExisting', self.LANE, tool='pac')
        self.assertEqual(r.returncode, 0, out)
        self.assertIn('developer tools not checked', out)

    def test_pac_rerun_reuses_what_it_created(self):
        r, out = self.run_ps('-Apply', tool='pac')
        self.assertEqual(r.returncode, 0, out)
        self.assertEqual(self.lane_entry()['status'], 'ready')
        r, out = self.run_ps(tool='pac')
        self.assertEqual(r.returncode, 0, out)
        self.assertIn('reuse (in lanes file)', out)
        # A record for another environment doesn't vouch for this one.
        recorded = json.loads(self.lanes.read_text(encoding='utf-8-sig'))
        recorded[self.LANE]['environmentId'] = '00000000-0000-0000-0000-0000000000ff'
        write(self.lanes, json.dumps(recorded))
        r, out = self.run_ps(tool='pac')
        self.assertEqual(r.returncode, 1, out)

    def test_pac_create_without_url_is_reported_not_called_a_suffix(self):
        self.set_state(create='nourl')
        r, out = self.run_ps('-Apply', tool='pac')
        self.assertEqual(r.returncode, 2, out)
        self.assertTrue(self.lane_entry()['status'].startswith('URL unknown'), out)

    # -- a lanes file inside a git work tree (dry runs: nothing is created) -----------------------

    def git(self, *args):
        subprocess.run(['git', *args], cwd=self.root, check=True, capture_output=True, text=True)

    @unittest.skipUnless(shutil.which('git'), 'git not found')
    def test_a_lanes_file_inside_a_work_tree_must_be_ignored(self):
        self.git('init', '-q')
        r, out = self.run_ps()
        self.assertEqual(r.returncode, 1, out)
        self.assertIn("isn't git-ignored", out)
        write(self.root / '.gitignore', '*.json\n')
        r, out = self.run_ps()
        self.assertEqual(r.returncode, 0, out)

    @unittest.skipUnless(shutil.which('git'), 'git not found')
    def test_a_tracked_lanes_file_is_refused_even_when_a_pattern_ignores_it(self):
        self.git('init', '-q')
        write(self.lanes, '{}')
        self.git('add', 'lanes/ude-lanes.json')
        write(self.root / '.gitignore', '*.json\n')
        r, out = self.run_ps()
        self.assertEqual(r.returncode, 1, out)
        self.assertIn('tracked by git', out)
        self.assertIn('the history keeps them', out)
        self.assertIn('git rm --cached', out)

    @unittest.skipUnless(shutil.which('git'), 'git not found')
    def test_a_lanes_file_name_git_could_read_as_a_wildcard_is_taken_literally(self):
        # ude-lanes[1].json would match a tracked ude-lanes1.json as a pathspec pattern.
        self.git('init', '-q')
        write(self.root / 'lanes' / 'ude-lanes1.json', '{}')
        self.git('add', 'lanes/ude-lanes1.json')
        write(self.root / '.gitignore', '*.json\n')
        self.lanes = self.root / 'lanes' / 'ude-lanes[1].json'
        r, out = self.run_ps()
        self.assertEqual(r.returncode, 0, out)
        self.assertNotIn('tracked by git', out)

    @unittest.skipUnless(shutil.which('git'), 'git not found')
    def test_git_that_cannot_read_the_repository_is_named_as_the_reason(self):
        self.git('init', '-q')
        write(self.root / '.gitignore', '*.json\n')
        r, out = self.run_ps()
        self.assertEqual(r.returncode, 0, 'ignored, while git can read the repository: ' + out)
        with self.subTest("a repository git takes for another user's"):
            with patch.dict(self.env, {'GIT_TEST_ASSUME_DIFFERENT_OWNER': '1'}):
                if subprocess.run(['git', '-C', str(self.root), 'status'], capture_output=True, env=self.env).returncode != 128:
                    self.skipTest("this git doesn't simulate another owner")
                r, out = self.run_ps()
            self.assertEqual(r.returncode, 1, out)
            self.assertIn("git couldn't answer", out)
            self.assertIn('dubious ownership', out)
            self.assertNotIn("isn't git-ignored", out)
        with self.subTest('a broken .git'):
            shutil.rmtree(self.root / '.git')
            write(self.root / '.git', 'gitdir: ' + str(self.root / 'gone') + '\n')
            r, out = self.run_ps()
            self.assertEqual(r.returncode, 1, out)
            self.assertIn("git couldn't answer", out)
            self.assertIn('not a git repository', out)
            self.assertNotIn("isn't git-ignored", out)


# -- -Tool Api: a local stand-in for the Power Platform admin API and the Power Platform API -----

BAP = '/providers/Microsoft.BusinessAppPlatform'


def api_env(n, display_name, domain, sku='Sandbox', fno=True, state='Succeeded'):
    """An environment as GET /scopes/admin/environments returned it (fields trimmed)."""
    name = f'00000000-0000-0000-0000-0000000000e{n}'
    props = {'displayName': display_name, 'environmentSku': sku, 'provisioningState': state,
             'linkedEnvironmentMetadata': {'domainName': domain, 'instanceUrl': f'https://{domain}.crm.example.invalid/'}}
    if fno:
        props['finOpsMetadata'] = {'type': 'Internal', 'id': '00000000-0000-0000-0000-0000000000f0',
                                   'url': f'https://{domain}.operations.example.invalid/', 'scaleUnits': []}
    return {'id': f'{BAP}/environments/{name}', 'name': name, 'location': 'unitedstates', 'properties': props}


def capacity_row(kind, total, rated, status='Available'):
    return {'capacityType': kind, 'capacityUnits': 'MB', 'totalCapacity': total, 'maxCapacity': 0.0,
            'consumption': {'actual': rated, 'rated': rated}, 'status': status, 'overflowCapacity': []}


class FakePowerPlatform(http.server.ThreadingHTTPServer):
    def __init__(self):
        super().__init__(('127.0.0.1', 0), FakePowerPlatformHandler)
        self.base = f'http://127.0.0.1:{self.server_address[1]}'
        self.calls = []
        self.environments = []
        self.mode = 'Region'
        self.finops_total = 102400.0
        self.create_fno = True
        self.post_answer = (202, {})
        self.posted = False
        self.polls = 0               # first-page environment reads after the POST
        self.ready_after_polls = 0   # >0: the new environment is Creating until then
        self.expire_at_poll = 0      # >0: every admin-API token seen so far expires at that poll
        self.admin_api_down = False  # True: every admin-API call after the POST answers 401
        self.admin_tokens = set()
        self.expired = set()

    def answer(self, method, path, query, body, auth):
        admin = path.startswith(BAP)
        if self.posted and method == 'GET' and path == f'{BAP}/scopes/admin/environments' and 'page=2' not in query:
            self.polls += 1
            if self.polls == self.expire_at_poll:
                self.expired |= self.admin_tokens | {auth}
            if self.ready_after_polls and self.polls > self.ready_after_polls:
                props = self.environments[-1]['properties']
                props['provisioningState'] = 'Succeeded'
                props['finOpsMetadata'] = {'type': 'Internal', 'url': 'https://new.operations.example.invalid/'}
        if auth in self.expired or (admin and self.posted and self.admin_api_down):
            return 401, {'error': {'code': 'ExpiredAuthenticationToken', 'message': 'The access token has expired.'}}
        if admin:
            self.admin_tokens.add(auth)
        if method == 'GET' and path == f'{BAP}/scopes/admin/environments':
            # Two pages when there are two environments or more, so nextLink is followed.
            if 'page=2' in query:
                return 200, {'value': self.environments[1:]}
            page = {'value': self.environments[:1]}
            if len(self.environments) > 1:
                page['nextLink'] = f'{self.base}{path}?api-version=2021-04-01&page=2'
            return 200, page
        if method == 'GET' and path == f'{BAP}/locations/unitedstates/templates':
            finance = {'name': 'D365_FinOps_Finance', 'location': 'unitedstates',
                       'properties': {'displayName': 'Finance', 'isDisabled': False}}
            scm = {'name': 'D365_FinOps_SCM', 'location': 'unitedstates',
                   'properties': {'displayName': 'Supply Chain Management', 'isDisabled': True,
                                  'disabledReason': {'code': 'DynamicsEntitlementMissing', 'message': 'licence missing'}}}
            sample = {'name': 'D365_CDSSampleApp', 'location': 'unitedstates',
                      'properties': {'displayName': 'Sample App', 'isDisabled': False}}
            return 200, {'standard': [], 'developer': [sample], 'production': [finance, scm], 'sandbox': [finance, scm, sample]}
        if method == 'GET' and path == f'{BAP}/locations/unitedstates/environmentCurrencies':
            return 200, {'value': [{'name': code, 'properties': {'code': code}} for code in ('CAD', 'USD')]}
        if method == 'GET' and path == '/environmentmanagement/provisioning/locations':
            return 200, {'locationSelectionMode': self.mode, 'macroRegions': [],
                         'collection': [{'name': 'unitedstates', 'isDisabled': False, 'canProvisionDatabase': True}]}
        if method == 'GET' and path == '/licensing/tenantCapacity':
            return 200, {'licenseModelType': 'StorageDriven',
                         'capacitySummary': {'finOpsStatusMessage': 'Finance and Operations reporting is in preview.'},
                         'tenantCapacities': [capacity_row('Database', 400000.0, 50000.0), capacity_row('File', 7000000.0, 250000.0),
                                              capacity_row('FinOpsDatabase', self.finops_total, 20992.0,
                                                           'Available' if self.finops_total > 20992.0 else 'NotAvailable')]}
        if method == 'POST' and path == '/environmentmanagement/provisioning/environments':
            self.posted = True
            status, payload = self.post_answer
            if status < 300 and payload.get('status') not in ('Failed', 'ValidationFailed'):
                meta = body['linkedEnvironmentMetadata']
                slow = self.ready_after_polls > 0
                self.environments.append(api_env(len(self.environments) + 1, body['displayName'], meta['domainName'],
                                                 fno=self.create_fno and not slow, state='Creating' if slow else 'Succeeded'))
            return status, payload
        return 404, {'error': {'code': 'NotFound', 'message': f'{method} {path}'}}


class FakePowerPlatformHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.reply('GET')

    def do_POST(self):
        self.reply('POST')

    def reply(self, method):
        url = urllib.parse.urlsplit(self.path)
        length = int(self.headers.get('Content-Length') or 0)
        body = json.loads(self.rfile.read(length)) if length else None
        auth = self.headers.get('Authorization')
        status, payload = self.server.answer(method, url.path, url.query, body, auth)
        self.server.calls.append({'method': method, 'path': url.path, 'query': url.query, 'auth': auth, 'body': body, 'status': status})
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@unittest.skipUnless(PWSH, 'PowerShell not found: set FNO_PWSH or put pwsh on PATH')
class UdeProvisionApiTests(unittest.TestCase):
    LANE, NAME = 'dev1', 'fnot-dev1'

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.script = script_copy(self.root)
        self.server = FakePowerPlatform()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.calls = self.root / 'calls.jsonl'
        self.lanes = self.root / 'lanes' / 'ude-lanes.json'
        self.env = os.environ.copy()
        self.env.update({
            'FNO_TEST_AZ': str(write(self.root / 'bin' / 'az.ps1', FAKE_AZ)), 'FNO_TEST_API': self.server.base,
            'FNO_TEST_CALLS': str(self.calls), 'NO_PROXY': '127.0.0.1', 'no_proxy': '127.0.0.1',
            'POWERSHELL_TELEMETRY_OPTOUT': '1', 'POWERSHELL_UPDATECHECK': 'Off'})

    def run_api(self, *extra, env=None, currency='CAD'):
        args = ['-Tool', 'Api', '-Lanes', self.LANE, '-NamePrefix', 'fnot', '-Template', 'D365_FinOps_Finance',
                '-Region', 'unitedstates', '-Currency', currency, '-LanesFile', str(self.lanes), *extra]
        r = subprocess.run([PWSH, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(self.script), *args],
                           text=True, capture_output=True, cwd=self.root, env=self.env | (env or {}), timeout=120)
        out = r.stdout + r.stderr
        self.assertNotIn('fake-token', out)
        return r, out

    def posts(self):
        return [c for c in self.server.calls if c['method'] == 'POST']

    def test_reads_capacity_and_stops_without_operations_capacity(self):
        self.server.finops_total = 0.0
        self.server.environments = [api_env(1, 'Finance sandbox', 'fin-sandbox'), api_env(2, 'Plain', 'plain', fno=False)]
        r, out = self.run_api('-Apply')
        self.assertEqual(r.returncode, 1, out)
        self.assertIn('D365_FinOps_SCM  Supply Chain Management (disabled: DynamicsEntitlementMissing)', out)
        self.assertNotIn('D365_CDSSampleApp', out)
        self.assertIn('2 environment(s); 1 with finance and operations apps.', out)
        self.assertIn('Operations database capacity: -20.5 GB available, 1 GB needed.', out)
        self.assertIn('reporting is in preview', out)
        self.assertEqual(self.posts(), [])
        self.assertTrue(any('page=2' in c['query'] for c in self.server.calls), 'nextLink not followed')
        tokens = {c['path'].split('/')[1]: c['auth'] for c in self.server.calls}
        self.assertTrue(tokens['providers'].startswith('Bearer fake-token-httpsservicepowerappscom-'), tokens)
        self.assertTrue(tokens['licensing'].startswith('Bearer fake-token-httpsapipowerplatformcom-'), tokens)
        self.assertFalse(self.lanes.exists())

    def test_capacity_given_by_hand_replaces_the_api_figure(self):
        self.server.finops_total = 0.0
        r, out = self.run_api('-AvailableOperationsDbGB', '20')
        self.assertEqual(r.returncode, 0, out)
        self.assertIn('-AvailableOperationsDbGB 20 given: it replaces what the API reports (-20.5 GB)', out)
        # A dry run of a lane to create sends nothing.
        self.assertIn('Dry run: nothing was created.', out)
        self.assertEqual(self.posts(), [])
        self.assertFalse(self.lanes.exists())

    def test_creates_sandbox_with_dev_tools_and_records_it(self):
        r, out = self.run_api('-Apply')
        self.assertEqual(r.returncode, 0, out)
        (post,) = self.posts()
        self.assertEqual(post['body'], {
            'displayName': self.NAME, 'environmentSku': 'Sandbox', 'databaseType': 'CommonDataService', 'location': 'unitedstates',
            'linkedEnvironmentMetadata': {
                'baseLanguageCode': 1033, 'currency': {'code': 'CAD'}, 'domainName': self.NAME, 'templates': ['D365_FinOps_Finance'],
                'templateMetadata': {'PostProvisioningPackages': [{
                    'applicationUniqueName': 'msdyn_FinanceAndOperationsProvisioningAppAnchor',
                    'parameters': 'DevToolsEnabled=true|DemoDataEnabled=false'}]}}})
        self.assertIn('create returned after', out)
        entry = json.loads(self.lanes.read_text(encoding='utf-8-sig'))[self.LANE]
        self.assertEqual((entry['status'], entry['url']), ('ready', f'https://{self.NAME}.crm.example.invalid/'))
        # The Dataverse URL and the finance and operations URL differ; lanes need both.
        self.assertEqual(entry['fnoUrl'], f'https://{self.NAME}.operations.example.invalid/')
        self.assertTrue(entry['environmentId'])
        r, out = self.run_api()
        self.assertEqual(r.returncode, 0, out)
        self.assertIn('reuse (in lanes file)', out)

    def test_create_that_never_gets_fno_times_out(self):
        self.server.create_fno = False
        r, out = self.run_api('-Apply')   # the copy under test waits 3 seconds, not -WaitMinutes
        self.assertEqual(r.returncode, 2, out)
        self.assertIn('not ready after', out)
        self.assertTrue(json.loads(self.lanes.read_text(encoding='utf-8-sig'))[self.LANE]['status'].startswith('finance and operations apps still installing'), out)

    def test_same_name_without_fno_stops_before_creating(self):
        self.server.environments = [api_env(1, self.NAME, self.NAME, fno=False, state='Creating')]
        r, out = self.run_api('-Apply')
        self.assertEqual(r.returncode, 1, out)
        self.assertIn('exists but has no finance and operations apps yet', out)
        self.assertEqual(self.posts(), [])

    def test_currency_macro_region_and_sign_in_are_checked(self):
        # With -Apply: a failed check sends no POST.
        r, out = self.run_api('-Apply', currency='XYZ')
        self.assertEqual(r.returncode, 1, out)
        self.assertIn("-Currency 'XYZ' isn't offered in unitedstates", out)
        self.server.mode = 'MacroRegion'
        r, out = self.run_api('-Apply')
        self.assertEqual(r.returncode, 1, out)
        self.assertIn('provisions by macro region', out)
        r, out = self.run_api('-Apply', env={'FNO_TEST_AZ_FAIL': '1'})
        self.assertEqual(r.returncode, 1, out)
        self.assertIn('az login', out)
        self.assertEqual(self.posts(), [])
        self.assertFalse(self.lanes.exists())

    def entry(self):
        return json.loads(self.lanes.read_text(encoding='utf-8-sig'))[self.LANE]

    def az_calls(self, resource):
        lines = self.calls.read_text(encoding='utf-8-sig').splitlines() if self.calls.exists() else []
        return [c for c in map(json.loads, lines) if c[:1] == ['az'] and resource in c]

    def test_token_expiring_mid_poll_is_refreshed(self):
        # The environment is Creating at the first poll; at the second, every admin-API token
        # handed out so far expires, as one would during a create longer than an hour.
        self.server.ready_after_polls = 2
        self.server.expire_at_poll = 2
        r, out = self.run_api('-Apply')
        self.assertEqual(r.returncode, 0, out)
        self.assertIn(401, [c['status'] for c in self.server.calls])
        self.assertEqual(len(self.az_calls('https://service.powerapps.com/')), 2, 'one token at the start, a fresh one after the 401')
        self.assertEqual(self.entry()['status'], 'ready')
        self.assertNotIn('poll failed', out)

    def test_failed_polls_and_reread_still_write_the_lanes_file(self):
        # After the POST the admin API refuses every token, fresh ones too.
        self.server.ready_after_polls = 99
        self.server.admin_api_down = True
        r, out = self.run_api('-Apply')
        self.assertEqual(r.returncode, 2, out)   # not 1, "nothing created": a create was sent
        self.assertIn('poll failed (1 in a row)', out)
        self.assertIn("Couldn't re-read the environments", out)
        self.assertTrue(self.entry()['status'].startswith("unknown: the environments couldn't be re-read"), self.entry())

    def test_create_answering_an_error_is_a_failure(self):
        self.server.post_answer = (400, {'errorDetail': {'code': 'DomainNameInUse', 'fieldErrors': {}}})
        r, out = self.run_api('-Apply')
        self.assertEqual(r.returncode, 2, out)
        self.assertIn('failed (HTTP 400)', out)
        self.assertIn('DomainNameInUse', out)
        self.assertNotIn('create returned', out)
        self.assertTrue(self.entry()['status'].startswith('missing'), self.entry())
        self.server.post_answer = (201, {'status': 'ValidationFailed', 'errorDetail': {'code': 'TemplateNotAvailable'}})
        r, out = self.run_api('-Apply')
        self.assertEqual(r.returncode, 2, out)
        self.assertIn('the create answered ValidationFailed', out)
        self.assertIn('TemplateNotAvailable', out)
        self.assertEqual(len(self.posts()), 2)


if __name__ == '__main__':
    unittest.main()
