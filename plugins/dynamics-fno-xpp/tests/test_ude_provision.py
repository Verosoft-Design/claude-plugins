"""ude-provision.ps1 against stand-ins, never a tenant.

The -Tool PowerShell path runs against a fake Microsoft.PowerApps.Administration.PowerShell
module whose objects have the properties module 2.0.220 builds (CreateEnvironmentObject,
CreateTemplateObject, CreateHttpResponse): the environment URL is only under
Internal.properties.linkedEnvironmentMetadata.instanceUrl, and a failed or timed-out create
returns an object with a Code instead of throwing. The pac path runs against a fake pac.

Needs PowerShell: FNO_PWSH, or pwsh or powershell on PATH; skipped otherwise. The script under
test is a copy that skips the Windows PowerShell edition check and calls the stand-ins by path,
so a real pac or module on the machine is never used.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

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
    Add-Call ([pscustomobject]@{ DisplayName = $DisplayName; DomainName = $DomainName; TimeoutInMinutes = $TimeoutInMinutes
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

# The copy under test: no edition check, stand-ins by path. Each pair must match exactly once.
SUBSTITUTIONS = [
    ("if ($PSVersionTable.PSEdition -ne 'Desktop') {", 'if ($false) {'),
    ('Get-Command pac -ErrorAction SilentlyContinue', 'Get-Command $env:FNO_TEST_PAC -ErrorAction SilentlyContinue'),
    ("Invoke-Native 'pac' $PacArgs", 'Invoke-Native $env:FNO_TEST_PAC $PacArgs'),
    ('    Import-Module Microsoft.PowerApps.Administration.PowerShell\n', '    Import-Module $env:FNO_TEST_MODULE\n'),
]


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
        source = (SCRIPTS / 'ude-provision.ps1').read_text(encoding='utf-8')
        for old, new in SUBSTITUTIONS:
            self.assertEqual(source.count(old), 1, old)
            source = source.replace(old, new)
        self.script = write(self.root / 'ude.ps1', source)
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
        r, out = self.run_ps('-WaitMinutes', '90', '-Apply')
        self.assertEqual(r.returncode, 0, out)
        (call,) = self.recorded_calls()
        self.assertEqual(call['DisplayName'], self.NAME)
        self.assertEqual(call['DomainName'], self.NAME)
        self.assertEqual(call['TimeoutInMinutes'], 90)
        self.assertEqual((call['EnvironmentSku'], call['LocationName'], call['Templates']), ('Sandbox', 'canada', ['D365_FinOps_Finance']))
        self.assertTrue(call['ProvisionDatabase'])
        self.assertIn('DevToolsEnabled=true', json.dumps(call['TemplateMetadata']))
        entry = self.lane_entry()
        self.assertEqual(entry['url'], f'https://{self.NAME}.crm.example.invalid/')
        self.assertTrue(entry['environmentId'])
        self.assertEqual(entry['status'], 'ready')

    def test_error_object_from_create_is_a_failure(self):
        self.set_state(create='error')
        r, out = self.run_ps('-Apply')
        self.assertEqual(r.returncode, 2, out)
        self.assertIn('returned 400', out)
        self.assertNotIn('create returned.', out)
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


if __name__ == '__main__':
    unittest.main()
