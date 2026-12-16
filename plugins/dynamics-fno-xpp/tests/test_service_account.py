"""fno-service-account.py against a local stand-in for F&O's OData and the Entra token endpoint.

The stand-in keeps users, role assignments and Entra application records in memory and behaves as
F&O did on 10.0.46 and on a UDE: a new user gets the System user role, an unknown role is absent
from SecurityRoles, and the app's calls only answer with the app token.
"""
import base64
import contextlib
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import patch

from fixtures import load

sa = load('fno_service_account', 'fno-service-account.py')

CLIENT_ID = '11111111-2222-3333-4444-555555555555'
SECRET = 'not-a-real-secret-value'
ROLES = {'SYSTEMUSER': 'System user', 'CONTOSOINTEGRATION': 'Contoso integration', '-SYSADMIN-': 'System administrator'}
ADMIN_UPN = 'admin@contoso.example'
# The az CLI user's token: the script reads only the upn claim from its payload.
ADMIN_TOKEN = 'e30.' + base64.urlsafe_b64encode(json.dumps({'upn': ADMIN_UPN.upper()}).encode()).decode().rstrip('=') + '.sig'


class FakeFno(http.server.BaseHTTPRequestHandler):
    state = None

    def log_message(self, *a):
        pass

    def reply(self, status, body=None):
        raw = b'' if body is None else json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def body(self):
        n = int(self.headers.get('Content-Length') or 0)
        return self.rfile.read(n) if n else b''

    def filter_value(self, query, field):
        f = urllib.parse.parse_qs(query).get('$filter', [''])[0]
        m = re.search(field + r" eq '((?:[^']|'')*)'", f)
        return m.group(1).replace("''", "'") if m else None

    def do_POST(self):
        s = self.state
        url = urllib.parse.urlsplit(self.path)
        raw = self.body()
        s['calls'].append(('POST', url.path))
        if url.path.endswith('/oauth2/v2.0/token'):
            form = urllib.parse.parse_qs(raw.decode())
            s['token_forms'].append(form)
            if form.get('client_secret') != [SECRET]:
                return self.reply(401, {'error': 'invalid_client'})
            return self.reply(200, {'access_token': 'app-token', 'token_type': 'Bearer'})
        if self.headers.get('Authorization') != 'Bearer ' + ADMIN_TOKEN:
            return self.reply(401)
        b = json.loads(raw)
        if url.path == '/data/SystemUsers':
            missing = [f for f in ('UserInfo_language', 'Helplanguage') if not b.get(f)]
            if missing:  # as F&O answers on a UDE
                return self.reply(400, {'error': {'message': f"Write validation failed. Infolog: Warning: Field '{missing[0]}' must be filled in."}})
            s['users'][b['UserID']] = b
            s['assoc'].add((b['UserID'], 'SYSTEMUSER'))  # F&O gives every new user System user
            return self.reply(201, b)
        if url.path == '/data/SecurityUserRoleAssociations':
            s['assoc'].add((b['UserId'], b['SecurityRoleIdentifier'].upper()))
            return self.reply(201, b)
        if url.path == '/data/SysAADClients':
            s['clients'][b['AADClientId']] = b
            return self.reply(201, b)
        self.reply(404)

    def do_DELETE(self):
        s = self.state
        s['calls'].append(('DELETE', urllib.parse.unquote(self.path)))
        m = re.match(r"/data/SecurityUserRoleAssociations\(UserId='([^']+)',SecurityRoleIdentifier='([^']+)'\)", urllib.parse.unquote(self.path))
        if not m or self.headers.get('Authorization') != 'Bearer ' + ADMIN_TOKEN:
            return self.reply(404)
        s['assoc'].discard((m.group(1), m.group(2)))
        self.reply(204)

    def do_GET(self):
        s = self.state
        url = urllib.parse.urlsplit(self.path)
        s['calls'].append(('GET', url.path))
        auth = self.headers.get('Authorization')
        if url.path == '/data/ContosoReasonCodes':
            if auth != 'Bearer app-token':
                return self.reply(401)
            if s.get('app_forbidden'):
                return self.reply(403, {'error': {'message': 'User is not authorized to read view ContosoReasonCodeEntity'}})
            return self.reply(200, {'value': [{'code': 'A'}]})
        if auth != 'Bearer ' + ADMIN_TOKEN:
            return self.reply(401)
        if url.path == '/data/SecurityRoles':
            rid = self.filter_value(url.query, 'SecurityRoleIdentifier')
            rows = [{'SecurityRoleIdentifier': rid, 'SecurityRoleName': ROLES[rid]}] if rid in ROLES and rid in s['roles'] else []
            return self.reply(200, {'value': rows})
        if url.path == '/data/SystemUsers':
            uid = self.filter_value(url.query, 'UserID')
            u = s['users'].get(uid)
            return self.reply(200, {'value': [{'UserID': uid, 'UserName': u['UserName'], 'Alias': u['Alias'], 'Enabled': True,
                                               'Company': u['Company']}] if u else []})
        if url.path == '/data/SecurityUserRoleAssociations':
            uid = self.filter_value(url.query, 'UserId')
            return self.reply(200, {'value': [{'SecurityRoleIdentifier': r} for (u, r) in sorted(s['assoc']) if u == uid]})
        if url.path == '/data/SysAADClients':
            cid = self.filter_value(url.query, 'AADClientId')
            c = s['clients'].get(cid)
            return self.reply(200, {'value': [{'Name': c['Name'], 'UserId': c['UserId']}] if c else []})
        self.reply(404)


class FakeFnoCase(unittest.TestCase):
    def setUp(self):
        self.state = {'users': {}, 'assoc': set(), 'clients': {}, 'calls': [], 'token_forms': [],
                      'roles': set(ROLES)}
        handler = type('Handler', (FakeFno,), {'state': self.state})
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'
        self.tmp = tempfile.TemporaryDirectory()
        self.creds = Path(self.tmp.name) / 'app.json'
        self.creds.write_text(json.dumps({'clientId': CLIENT_ID, 'clientSecret': SECRET, 'tenantId': 'tenant-x',
                                          'displayName': 'Contoso app (dev)'}))
        self.creds.chmod(0o600)
        self.patches = [patch.object(sa, 'az_token', lambda resource: ADMIN_TOKEN),
                        patch.object(sa, 'LOGIN_BASE', self.base)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def seed_user(self, uid, *roles, alias=None):
        self.state['users'][uid] = {'UserID': uid, 'UserName': uid, 'Alias': alias or f'{uid}@contoso.example', 'Company': 'dat'}
        self.state['assoc'] |= {(uid, r) for r in roles}

    def changes(self):
        return [c for c in self.state['calls'] if c[0] != 'GET']

    def run_script(self, *extra, role='CONTOSOINTEGRATION', user='ContosoSvc', url=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = sa.main(['--url', url or self.base, '--credentials', str(self.creds), '--user', user,
                            '--user-name', 'Contoso service account', '--company', 'dat', '--role', role, *extra])
        text = out.getvalue()
        self.assertNotIn(SECRET, text)
        self.assertNotIn(CLIENT_ID, text)
        return code, text


class ServiceAccountTest(FakeFnoCase):
    def held(self, user='ContosoSvc'):
        return {r for (u, r) in self.state['assoc'] if u == user}

    def test_creates_user_with_the_role_and_system_user_and_maps_the_app(self):
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state['users']['ContosoSvc']['Company'], 'dat')
        self.assertEqual(self.state['users']['ContosoSvc']['AccountType'], 'ClaimsUser')
        self.assertEqual(self.state['users']['ContosoSvc']['UserInfo_language'], 'en-us')
        # F&O gives every new user System user, and the account keeps it.
        self.assertEqual(self.held(), {'CONTOSOINTEGRATION', 'SYSTEMUSER'})
        self.assertIn('roles: CONTOSOINTEGRATION, SYSTEMUSER', out)
        self.assertNotIn('removed', out)
        self.assertEqual(self.state['clients'][CLIENT_ID], {'AADClientId': CLIENT_ID, 'Name': 'Contoso app (dev)', 'UserId': 'ContosoSvc'})

    def test_second_run_changes_nothing(self):
        self.run_script()
        before = len([c for c in self.state['calls'] if c[0] != 'GET'])
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertEqual(len([c for c in self.state['calls'] if c[0] != 'GET']), before)
        self.assertIn('exists', out)
        self.assertIn('already mapped', out)

    def test_a_rerun_gives_system_user_back(self):
        # An account an earlier version left without System user gets it back from a plain rerun.
        self.run_script()
        self.state['assoc'].discard(('ContosoSvc', 'SYSTEMUSER'))
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.held(), {'CONTOSOINTEGRATION', 'SYSTEMUSER'})
        self.assertIn(('POST', '/data/SecurityUserRoleAssociations'), self.changes()[-1:])

    def test_system_user_stays_whatever_roles_are_named(self):
        self.run_script()
        for roles in (['SYSTEMUSER'], ['CONTOSOINTEGRATION', 'SYSTEMUSER'], ['systemuser', 'CONTOSOINTEGRATION']):
            with self.subTest(roles=roles):
                code, out = self.run_script(*[a for r in roles[1:] for a in ('--role', r)], role=roles[0])
                self.assertEqual(code, 0, out)
                self.assertIn('SYSTEMUSER', self.held())
                self.assertEqual(self.held(), {r.upper() for r in roles} | {'SYSTEMUSER'})
        self.assertNotIn(('DELETE', "/data/SecurityUserRoleAssociations(UserId='ContosoSvc',SecurityRoleIdentifier='SYSTEMUSER')"),
                         self.state['calls'])

    def test_unknown_role_stops_before_any_change(self):
        self.state['roles'].discard('CONTOSOINTEGRATION')
        code, out = self.run_script()
        self.assertEqual(code, 2)
        self.assertIn('does not exist', out)
        self.assertEqual([c for c in self.state['calls'] if c[0] != 'GET'], [])

    def test_app_mapped_to_another_user_stops(self):
        self.state['clients'][CLIENT_ID] = {'AADClientId': CLIENT_ID, 'Name': 'x', 'UserId': 'Admin'}
        code, out = self.run_script()
        self.assertEqual(code, 2)
        self.assertIn('already mapped to the F&O user Admin', out)
        self.assertNotIn('ContosoSvc', self.state['users'])

    def test_existing_user_not_mapped_to_the_app_is_left_alone(self):
        # A mistyped --user must not strip someone's roles or hand their account to the app.
        self.seed_user('ContosoSvc', 'SYSTEMUSER', 'CONTOSOINTEGRATION')
        code, out = self.run_script()
        self.assertEqual(code, 2, out)
        self.assertIn("already exists (holding CONTOSOINTEGRATION, SYSTEMUSER) and isn't mapped to this app", out)
        self.assertIn('--replace-roles', out)
        self.assertIn('its roles becoming exactly CONTOSOINTEGRATION, SYSTEMUSER', out)
        self.assertEqual(self.changes(), [])
        self.assertEqual(self.state['clients'], {})

    def test_replace_roles_takes_over_an_existing_user(self):
        self.seed_user('ContosoSvc', 'SYSTEMUSER', 'OLDROLE')
        code, out = self.run_script('--replace-roles')
        self.assertEqual(code, 0, out)
        self.assertEqual(self.held(), {'CONTOSOINTEGRATION', 'SYSTEMUSER'})
        self.assertIn('(removed OLDROLE)', out)
        self.assertEqual(self.state['clients'][CLIENT_ID]['UserId'], 'ContosoSvc')

    def test_a_system_administrator_is_never_taken_over(self):
        self.seed_user('Admin2', '-SYSADMIN-')
        code, out = self.run_script('--replace-roles', user='Admin2')
        self.assertEqual(code, 2, out)
        self.assertIn('holds System administrator', out)
        self.assertEqual(self.changes(), [])
        self.assertIn(('Admin2', '-SYSADMIN-'), self.state['assoc'])

    def test_the_callers_own_user_is_never_taken_over(self):
        self.seed_user('Me', 'SYSTEMUSER', alias=ADMIN_UPN)
        code, out = self.run_script('--replace-roles', user='Me')
        self.assertEqual(code, 2, out)
        self.assertIn('your own F&O user', out)
        self.assertEqual(self.changes(), [])

    def test_system_administrator_is_never_granted(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):  # argparse needs --role=<value> for a value that starts with '-'
            code = sa.main(['--url', self.base, '--credentials', str(self.creds), '--user', 'ContosoSvc', '--role=-SYSADMIN-'])
        out = out.getvalue()
        self.assertEqual(code, 2, out)
        self.assertIn('never holds System administrator', out)
        self.assertEqual(self.changes(), [])

    def test_url_host_must_be_https_or_exactly_loopback(self):
        for url in ('http://127.0.0.1.example.invalid', 'http://fno.example.invalid', 'ftp://127.0.0.1'):
            with self.subTest(url=url), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as e:
                    sa.main(['--url', url, '--credentials', str(self.creds), '--user', 'x', '--role', 'CONTOSOINTEGRATION'])
                self.assertEqual(e.exception.code, 2)
        self.assertEqual(self.state['calls'], [])

    def test_check_calls_as_the_app(self):
        code, out = self.run_script('--check', '/data/ContosoReasonCodes?$top=1')
        self.assertEqual(code, 0, out)
        self.assertIn('check as the app: GET /data/ContosoReasonCodes HTTP 200', out)
        self.assertIn('1 rows', out)
        form = self.state['token_forms'][0]
        self.assertEqual(form['grant_type'], ['client_credentials'])
        self.assertEqual(form['scope'], [self.base + '/.default'])

    def test_check_that_is_refused_fails(self):
        self.state['app_forbidden'] = True
        code, out = self.run_script('--check', '/data/ContosoReasonCodes?$top=1')
        self.assertEqual(code, 1)
        self.assertIn('HTTP 403 User is not authorized', out)


def git(*args, cwd):
    subprocess.run(['git', *args], cwd=cwd, check=True, capture_output=True, text=True)


class CredentialsFileTest(FakeFnoCase):
    """The app's secret file: readable by its owner only, and never in a git work tree unless git ignores it."""

    def assert_stopped_before_any_call(self, code, out, *expected):
        self.assertEqual(code, 2, out)
        self.assertIn('STOPPED:', out)
        for text in expected:
            self.assertIn(text, out)
        self.assertEqual(self.state['calls'], [], 'nothing is called before the file is checked')

    @unittest.skipIf(os.name == 'nt', 'POSIX file modes')
    def test_a_file_others_can_read_is_refused(self):
        for mode in (0o644, 0o640, 0o604, 0o660):
            with self.subTest(mode=oct(mode)):
                self.creds.chmod(mode)
                code, out = self.run_script()
                self.assert_stopped_before_any_call(code, out, 'other users', f'{mode:o}', 'chmod 600')

    @unittest.skipIf(os.name == 'nt', 'POSIX file modes')
    def test_owner_only_modes_are_accepted(self):
        for mode in (0o600, 0o400):
            with self.subTest(mode=oct(mode)):
                self.creds.chmod(mode)
                self.assertIsNone(sa.credentials_file_problem(str(self.creds)))

    def test_file_modes_are_not_read_on_windows(self):
        self.creds.chmod(0o644)
        self.assertIsNone(sa.credentials_file_problem(str(self.creds), posix=False))

    @unittest.skipUnless(shutil.which('git'), 'git not found')
    def test_a_file_inside_a_git_work_tree_is_refused(self):
        git('init', '-q', cwd=self.tmp.name)
        code, out = self.run_script()
        self.assert_stopped_before_any_call(code, out, "inside the git work tree", "isn't ignored")

    @unittest.skipUnless(shutil.which('git'), 'git not found')
    def test_a_file_git_tracks_is_refused_even_when_a_pattern_ignores_it(self):
        git('init', '-q', cwd=self.tmp.name)
        git('add', 'app.json', cwd=self.tmp.name)
        (Path(self.tmp.name) / '.gitignore').write_text('app.json\n')
        code, out = self.run_script()
        self.assert_stopped_before_any_call(code, out, 'tracked by git', 'git rm --cached')

    @unittest.skipUnless(shutil.which('git'), 'git not found')
    def test_an_ignored_file_inside_a_work_tree_is_accepted(self):
        git('init', '-q', cwd=self.tmp.name)
        (Path(self.tmp.name) / '.gitignore').write_text('*.json\n')
        code, out = self.run_script()
        self.assertEqual(code, 0, out)

    @unittest.skipUnless(shutil.which('git'), 'git not found')
    def test_a_file_name_git_could_read_as_a_wildcard_is_taken_literally(self):
        # app[1].json would match a tracked app1.json as a pathspec pattern.
        repo = Path(self.tmp.name)
        git('init', '-q', cwd=self.tmp.name)
        (repo / 'app1.json').write_text('{}')
        git('add', 'app1.json', cwd=self.tmp.name)
        (repo / '.gitignore').write_text('*.json\n')
        self.creds = self.creds.rename(repo / 'app[1].json')
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertNotIn('tracked by git', out)

    @unittest.skipUnless(shutil.which('git'), 'git not found')
    def test_git_that_cannot_read_the_repository_is_named_as_the_reason(self):
        repo = Path(self.tmp.name)
        git('init', '-q', cwd=self.tmp.name)
        (repo / '.gitignore').write_text('*.json\n')
        self.assertIsNone(sa.credentials_file_problem(str(self.creds)), 'ignored, while git can read the repository')
        with self.subTest('a repository git takes for another user\'s'):
            with patch.dict(os.environ, {'GIT_TEST_ASSUME_DIFFERENT_OWNER': '1'}):
                if subprocess.run(['git', '-C', str(repo), 'status'], capture_output=True).returncode != 128:
                    self.skipTest("this git doesn't simulate another owner")
                code, out = self.run_script()
            self.assert_stopped_before_any_call(code, out, "git couldn't answer", 'dubious ownership')
            self.assertNotIn("isn't ignored", out)
        with self.subTest('a broken .git'):
            shutil.rmtree(repo / '.git')
            (repo / '.git').write_text('gitdir: ' + str(repo / 'gone') + '\n')
            code, out = self.run_script()
            self.assert_stopped_before_any_call(code, out, "git couldn't answer", 'not a git repository')
            self.assertNotIn("isn't ignored", out)

    def test_a_work_tree_without_git_to_ask_is_refused(self):
        (Path(self.tmp.name) / '.git').mkdir()
        with patch.object(sa, 'GIT', 'git-that-does-not-exist'):
            code, out = self.run_script()
        self.assert_stopped_before_any_call(code, out, "git isn't available")

    @unittest.skipIf(os.name == 'nt', 'symbolic links')
    def test_a_link_is_judged_by_the_file_it_points_to(self):
        repo = Path(self.tmp.name) / 'repo'
        repo.mkdir()
        (repo / '.git').mkdir()
        target = repo / 'app.json'
        self.creds.rename(target)
        self.creds.symlink_to(target)
        with patch.object(sa, 'GIT', 'git-that-does-not-exist'):
            code, out = self.run_script()
        self.assert_stopped_before_any_call(code, out, str(repo))


if __name__ == '__main__':
    unittest.main()
