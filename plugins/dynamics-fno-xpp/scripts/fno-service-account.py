#!/usr/bin/env python3
"""Give a Microsoft Entra app a service account in Dynamics 365 F&O, then call F&O as the app.

The account is an F&O user holding the roles you name and System user, mapped to the app as in
System administration > Setup > Microsoft Entra applications. Everything goes through F&O's
standard OData entities (SystemUsers, SecurityRoles, SecurityUserRoleAssociations, SysAADClients)
as the az CLI user, who must be an F&O system administrator: the token comes from
`az account get-access-token --resource <F&O URL>`. --check then takes a client-credentials token
for the app and calls one path, which proves the mapping and the role.

    python3 -I fno-service-account.py --url <F&O URL> --credentials <app JSON> \
        --user ContosoSvc --user-name "Contoso integration service account" \
        --role CONTOSOINTEGRATION --company <dataAreaId> --check '/data/<set>?$top=1'

The app's JSON file holds clientId, and for --check also tenantId and clientSecret: keep it outside
any repository, readable by you only (mode 600). Before reading it, the script stops (exit 2, nothing
called) when the file, or the file a link points to:
- can be read or written by other users (any group or other permission bit; not checked on Windows,
  where the file's ACL decides);
- is tracked by git, or sits in a git work tree without git ignoring it, or in a work tree where git
  isn't there to ask or can't read the repository (the message gives git's own reason). The file's
  name is taken literally: app[1].json is not a pattern.
On WSL, keep the file in the Linux file system: under a Windows drive (/mnt/c) modes come from Windows
permissions unless the drive is mounted with metadata, and chmod 600 may not hold.
Nothing from it is printed; the app is named by --app-name or the file's displayName. Tokens stay
in memory. The F&O URL may come from FNO_URL instead of --url.

It can be run again: once the app is mapped to the user, a rerun keeps the user's name and settings
and makes its roles exactly --role plus System user. F&O gives System user to every new user, and the
account always keeps it, named or not: without it a service account can't render a report (an SSRS
report answered "RDCE process failed" on 10.0.49), and F&O's own SysTest security context never
removes it from a test user. A rerun gives it back to an account that lost it. A role
assigned without legal entities covers every company; one scoped to some companies empties
cross-company reads (measured on 10.0.46).

It never takes over someone's account by accident. It stops, changing nothing, when:
- the app is already mapped to another user;
- --user exists and isn't mapped to this app, unless --replace-roles says to take it over;
- --user holds System administrator (-SYSADMIN-), or is the az CLI user's own F&O user (its Alias is
  the token's UPN), even with --replace-roles.

Exit codes: 0 done (and --check answered 2xx); 1 an F&O call failed, or --check didn't answer 2xx;
2 bad input, a role that doesn't exist, or one of the stops above.
"""
import argparse
import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

LOGIN_BASE = 'https://login.microsoftonline.com'
NETWORK_DOMAIN = 'https://sts.windows.net/'
SYSADMIN = '-SYSADMIN-'  # the System administrator role's identifier (SecurityRoles, measured on a UDE)
SYSTEM_USER = 'SYSTEMUSER'  # System user, which F&O gives every new user and the account always keeps
GIT = 'git'


class CallFailed(Exception):
    pass


def git_root(path):
    """The work tree holding path: the nearest folder with a .git folder, or a .git file in a worktree."""
    d = os.path.dirname(path)
    while True:
        if os.path.exists(os.path.join(d, '.git')):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def credentials_file_problem(path, posix=(os.name == 'posix')):
    """Why the credentials file must not be used, or None. Checks the file a link points to."""
    real = os.path.realpath(os.path.expanduser(path))
    if not os.path.isfile(real):
        return f'the credentials file {path} does not exist'
    if posix:
        mode = os.stat(real).st_mode & 0o777
        if mode & 0o077:
            return (f'the credentials file {real} can be read or written by other users (mode {mode:o}): '
                    f'chmod 600 it, and keep it outside any repository. On WSL, keep it in the Linux file system: '
                    f'a Windows drive such as /mnt/c shows modes from Windows permissions unless mounted with metadata')
    root = git_root(real)
    if root is None:
        return None
    rel = os.path.relpath(real, root)
    # Both commands read their argument as a pathspec, where app[1].json would match a tracked app1.json.
    # ls-files takes --literal-pathspecs. check-ignore refuses it, and looks at the index only to skip
    # tracked files: with --no-index it matches the path itself against the ignore patterns (tracking is
    # ls-files' answer). Both answer 0 or 1; anything else means git couldn't read the repository.
    try:
        tracked = subprocess.run([GIT, '--literal-pathspecs', '-C', root, 'ls-files', '--error-unmatch', '--', rel],
                                 capture_output=True, text=True)
        ignored = subprocess.run([GIT, '-C', root, 'check-ignore', '-q', '--no-index', '--', rel],
                                 capture_output=True, text=True)
    except OSError:
        return (f"the credentials file {real} is inside the git work tree {root}, and git isn't available to "
                f'confirm it is ignored: move it outside the repository')
    for answer in (tracked, ignored):
        if answer.returncode not in (0, 1):
            reason = next((line for line in answer.stderr.splitlines() if line.strip()), f'exit {answer.returncode}')
            return (f"the credentials file {real} is inside the git work tree {root}, and git couldn't answer for "
                    f'{root}: {reason.strip()}. Move the file outside the repository, or fix what git reports')
    if tracked.returncode == 0:
        return (f'the credentials file {real} is tracked by git in {root}: move it outside the repository, '
                f'`git rm --cached` it, and replace the secret it holds, which the history keeps')
    if ignored.returncode != 0:
        return (f"the credentials file {real} is inside the git work tree {root} and isn't ignored: "
                f'move it outside the repository')
    return None


def az_token(resource):
    """Delegated token for the az CLI user; never printed."""
    out = subprocess.run(['az', 'account', 'get-access-token', '--resource', resource, '--query', 'accessToken', '-o', 'tsv'],
                         capture_output=True, text=True)
    if out.returncode != 0 or not out.stdout.strip():
        raise CallFailed('az account get-access-token failed: run az login as an F&O system administrator')
    return out.stdout.strip()


def app_token(creds, resource):
    """Client-credentials token for the app; the secret is read from its file and never printed."""
    for k in ('tenantId', 'clientId', 'clientSecret'):
        if not creds.get(k):
            raise CallFailed(f'the credentials file has no {k}, which --check needs')
    data = urllib.parse.urlencode({'grant_type': 'client_credentials', 'client_id': creds['clientId'],
                                   'client_secret': creds['clientSecret'], 'scope': resource + '/.default'}).encode()
    url = f"{LOGIN_BASE}/{urllib.parse.quote(creds['tenantId'])}/oauth2/v2.0/token"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, method='POST'), timeout=60) as r:
            return json.load(r)['access_token']
    except urllib.error.HTTPError as e:
        try:
            code = json.loads(e.read()).get('error', '')
        except ValueError:
            code = ''
        raise CallFailed(f'the app token request was refused: HTTP {e.code} {code}'.rstrip())


def token_upn(token):
    """The signed-in user's UPN, lower case, from the token's payload. Not verified here: F&O verifies the token."""
    try:
        part = token.split('.')[1]
        claims = json.loads(base64.urlsafe_b64decode(part + '=' * (-len(part) % 4)))
    except (IndexError, ValueError):
        return None
    upn = claims.get('upn') or claims.get('unique_name')
    return upn.lower() if isinstance(upn, str) else None


def quote_path(path):
    return urllib.parse.quote(path, safe="/?&=$(),'*:@-_.~!+;")


class Fno:
    def __init__(self, url, token):
        self.url, self.token = url.rstrip('/'), token

    def call(self, method, path, body=None, ok=(200, 201, 204)):
        req = urllib.request.Request(self.url + quote_path(path), method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={'Authorization': 'Bearer ' + self.token, 'Accept': 'application/json',
                                              'Content-Type': 'application/json', 'OData-Version': '4.0'})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                raw = r.read()
                return r.status, (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as e:
            if e.code in ok:
                return e.code, None
            raise CallFailed(f'{method} {path.split("?")[0]}: HTTP {e.code} {error_message(e.read())}')

    def rows(self, path):
        return self.call('GET', path)[1].get('value', [])


def error_message(raw):
    try:
        err = json.loads(raw).get('error', {})
        inner = err.get('innererror') or {}
        return (inner.get('message') or err.get('message') or '')[:400]
    except (ValueError, AttributeError):
        return raw[:200].decode(errors='replace') if isinstance(raw, bytes) else ''


def lit(value):
    return "'" + value.replace("'", "''") + "'"


def ensure_account(fno, args, client_id, app_name, caller_upn=None):
    roles = list(dict.fromkeys([r.upper() for r in args.role] + [SYSTEM_USER]))
    if SYSADMIN in roles:
        raise SystemExit('a service account never holds System administrator: name the integration role instead')
    found = {}
    for role in roles:
        hit = fno.rows(f"/data/SecurityRoles?$filter=SecurityRoleIdentifier eq {lit(role)}&$select=SecurityRoleIdentifier,SecurityRoleName")
        if not hit:
            raise SystemExit(f'role {role} does not exist in this environment (deploy its model first)')
        found[role] = hit[0]['SecurityRoleName']

    mapped = fno.rows(f"/data/SysAADClients?$filter=AADClientId eq {lit(client_id)}&$select=Name,UserId")
    if mapped and mapped[0]['UserId'].lower() != args.user.lower():
        raise SystemExit(f"the app is already mapped to the F&O user {mapped[0]['UserId']}, not {args.user}: change that by hand")

    assoc = '/data/SecurityUserRoleAssociations'
    user = fno.rows(f"/data/SystemUsers?$filter=UserID eq {lit(args.user)}&$select=UserID,UserName,Alias,Enabled,Company")
    if user:
        held = {r['SecurityRoleIdentifier'].upper() for r in fno.rows(f"{assoc}?$filter=UserId eq {lit(args.user)}&$select=SecurityRoleIdentifier")}
        if SYSADMIN in held:
            raise SystemExit(f'{args.user} holds System administrator, which a service account never does: pick another --user')
        if caller_upn and (user[0].get('Alias') or '').lower() == caller_upn:
            raise SystemExit(f'{args.user} is your own F&O user (the az CLI sign-in): pick another --user')
        if not mapped and not args.replace_roles:
            raise SystemExit(f"{args.user} already exists (holding {', '.join(sorted(held)) or 'no role'}) and isn't mapped to this app: "
                             f"pass --replace-roles to take it over, its roles becoming exactly {', '.join(sorted(roles))}")
        print(f"user {args.user}: exists ({user[0]['UserName']}, company {user[0]['Company']}, enabled {user[0]['Enabled']})")
    else:
        if caller_upn and (args.alias or args.user).lower() == caller_upn:
            raise SystemExit(f'the alias {args.alias or args.user} is your own sign-in (the az CLI user): pick another --alias')
        fno.call('POST', '/data/SystemUsers', {
            'UserID': args.user, 'UserName': args.user_name or args.user, 'Alias': args.alias or args.user,
            'NetworkDomain': NETWORK_DOMAIN, 'AccountType': 'ClaimsUser', 'Company': args.company, 'Enabled': True,
            # F&O refuses a new user without both ("Field 'UserInfo_language' must be filled in"), measured on a UDE
            'UserInfo_language': args.language, 'Helplanguage': args.language})
        print(f'user {args.user}: created in company {args.company}')

    have = {r['SecurityRoleIdentifier'].upper() for r in fno.rows(f"{assoc}?$filter=UserId eq {lit(args.user)}&$select=SecurityRoleIdentifier")}
    for role in roles:
        if role not in have:
            fno.call('POST', assoc, {'UserId': args.user, 'SecurityRoleIdentifier': role, 'SecurityRoleName': found[role]})
    for role in sorted(have - set(roles)):
        fno.call('DELETE', f"{assoc}(UserId={lit(args.user)},SecurityRoleIdentifier={lit(role)})")
    final = sorted(r['SecurityRoleIdentifier'].upper() for r in fno.rows(f"{assoc}?$filter=UserId eq {lit(args.user)}&$select=SecurityRoleIdentifier"))
    if final != sorted(roles):
        raise CallFailed(f"{args.user} holds {', '.join(final) or 'no role'}, expected {', '.join(sorted(roles))}")
    removed = sorted(have - set(roles))
    print(f"roles: {', '.join(final)}" + (f" (removed {', '.join(removed)})" if removed else ''))

    if not mapped:
        fno.call('POST', '/data/SysAADClients', {'AADClientId': client_id, 'Name': app_name, 'UserId': args.user})
        print(f'Entra application "{app_name}": mapped to {args.user}')
    else:
        print(f'Entra application "{mapped[0]["Name"]}": already mapped to {args.user}')


def check(url, creds, path):
    token = app_token(creds, url)
    fno = Fno(url, token)
    t0 = time.monotonic()
    try:
        status, body = fno.call('GET', path)
    except CallFailed as e:
        print(f'check as the app: {e}')
        return False
    count = len(body.get('value', [])) if isinstance(body, dict) and 'value' in body else None
    print(f"check as the app: GET {path.split('?')[0]} HTTP {status} in {time.monotonic() - t0:.2f} s" +
          (f', {count} rows' if count is not None else ''))
    return 200 <= status < 300


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--url', default=os.environ.get('FNO_URL'), help='the F&O URL (or FNO_URL)')
    p.add_argument('--credentials', required=True, help="the app's JSON file: clientId; tenantId and clientSecret for --check")
    p.add_argument('--user', required=True, help='F&O user ID of the service account')
    p.add_argument('--user-name', help='its name (new user only)')
    p.add_argument('--alias', help='its alias (new user only; default: the user ID)')
    p.add_argument('--company', default='dat', help='its default company (new user only)')
    p.add_argument('--language', default='en-us', help='its language and help language (new user only)')
    p.add_argument('--role', action='append', required=True, help='a role identifier it holds (repeat); every other role goes, except System user, which it always keeps')
    p.add_argument('--app-name', help='name on the Entra application record (default: displayName from the file)')
    p.add_argument('--check', help='an F&O path to GET as the app afterwards, e.g. /data/<set>?$top=1')
    p.add_argument('--replace-roles', action='store_true',
                   help="take over an existing --user that isn't mapped to this app: its roles become exactly --role and System user")
    args = p.parse_args(argv)
    parsed = urllib.parse.urlsplit(args.url or '')
    if not (parsed.scheme == 'https' and parsed.hostname) and not (parsed.scheme == 'http' and parsed.hostname == '127.0.0.1'):
        p.error('--url (or FNO_URL) must be the https F&O URL')
    url = args.url.rstrip('/')
    problem = credentials_file_problem(args.credentials)
    if problem:
        print(f'STOPPED: {problem}')
        return 2
    with open(os.path.expanduser(args.credentials)) as f:
        creds = json.load(f)
    client_id = creds.get('clientId') or creds.get('appId')
    if not client_id:
        p.error('the credentials file has no clientId')
    app_name = args.app_name or creds.get('displayName') or args.user
    try:
        admin_token = az_token(url)
        ensure_account(Fno(url, admin_token), args, client_id, app_name, token_upn(admin_token))
        if args.check and not check(url, creds, args.check):
            return 1
    except CallFailed as e:
        print(f'FAILED: {e}')
        return 1
    except SystemExit as e:
        if isinstance(e.code, str):
            print(f'STOPPED: {e.code}')
            return 2
        raise
    return 0


if __name__ == '__main__':
    sys.exit(main())
