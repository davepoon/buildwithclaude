#!/usr/bin/env python3
"""
Finds the logins that sample data creates, and moves them into .env-seed, so a password never passes through the chat.

    python3 creds.py find <path>...            file:line: username=<name> password=****, per login found in the files
    python3 creds.py seed <role> <file> <line> write <ROLE>_USERNAME and <ROLE>_PASSWORD from that line into .env-seed
    python3 creds.py check <role>...           per role: are both keys set in `.env-seed` and in `.env`
    python3 creds.py --self-test

`find` prints the extracted username and the marker `****`, never the matched line, so a format it does not recognize
prints nothing. `seed` and `check` act on `.env-seed` and `.env` in the current folder; ROLE is the role name in capitals
with spaces as underscores. No command prints a password: failures name the file and the line, an unexpected error prints
its class only. Exit codes: 0 ok, 1 failed, 2 usage error.

Credential handling, by design: the test project's own sample-data logins are the only credentials this script touches. It reads
them to copy them from the sample-data file into the project's git-ignored credentials template, so the agent never has to read
or retype a password. A value travels from that file to the template and nowhere else: it is not printed, logged or sent over a
network (this script opens no connection and starts no process).
"""
import contextlib
import io
import os
import re
import stat
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ENV_FILE = '.env'
SEED_FILE = '.env-seed'

_USER = r'(?:user(?:name)?|login|email)'
_PASS = r'(?:pass(?:word)?|pwd)'
_PAIR = r'(?<![A-Za-z0-9])({key})[\'"]?\s*(?:=>|[:=])\s*(?:"([^"]*)"|\'([^\']*)\'|([^\'",\s;#]+))'
USER_RE = re.compile(_PAIR.format(key=_USER), re.I)
PASS_RE = re.compile(_PAIR.format(key=_PASS), re.I)
DOC_RE = re.compile(r'(?:user|login|credential|demo|account)[^/\n]*?[:\s`]([\w.@+-]+)`?\s+/\s+`?([^\s`,;]+)`?', re.I)
INSERT_RE = re.compile(r'INSERT\s+(?:IGNORE\s+)?INTO\s+\S+\s*\(([^)]*)\)\s*VALUES\s*\((.*)\)', re.I)
VALUE_RE = re.compile(r"'((?:[^']|'')*)'|\"([^\"]*)\"|([^,\s][^,]*)")
HASH_RE = re.compile(r'\$[0-9a-z]+\$|[0-9a-f]{32,64}', re.I)
SKIP_DIRS = {'node_modules', 'vendor'}
WINDOW = 5
MAX_BYTES = 2_000_000


def _is_hash(value):
    return HASH_RE.fullmatch(value) is not None or value.startswith('$2') or value.startswith('$argon2')


def _unquote(m):
    return next(g for g in m.groups() if g is not None).strip()


def _pairs(regex, line):
    return [next(g for g in m.groups()[1:] if g is not None) for m in regex.finditer(line)]


def _sql_login(line):
    m = INSERT_RE.search(line)
    if not m:
        return None
    cols = [c.strip(' `"[]').lower() for c in m.group(1).split(',')]
    vals = [_unquote(v) for v in VALUE_RE.finditer(m.group(2))]
    u = [i for i, c in enumerate(cols) if re.fullmatch(_USER, c)]
    p = [i for i, c in enumerate(cols) if re.fullmatch(_PASS + '(?:_hash)?', c)]
    if len(u) != 1 or len(p) != 1 or max(u[0], p[0]) >= len(vals):
        return None
    return vals[u[0]], vals[p[0]]


def login_at(lines, i):
    """(username, password) for the login anchored at lines[i], or None. A password hash or an ambiguous line gives None."""
    line = lines[i]
    pair = _sql_login(line)
    if pair is None:
        users, pws = _pairs(USER_RE, line), _pairs(PASS_RE, line)
        if len(users) == 1 and len(pws) == 1:
            pair = (users[0], pws[0])
        elif len(users) == 1 and not pws:
            for j in [*range(i + 1, min(i + WINDOW + 1, len(lines))), *range(i - 1, max(i - WINDOW - 1, -1), -1)]:
                if USER_RE.search(lines[j]):
                    if j > i:
                        break
                    continue
                found = _pairs(PASS_RE, lines[j])
                if found:
                    pair = (users[0], found[0]) if len(found) == 1 else None
                    break
        elif not users and not pws and (m := DOC_RE.search(line)):
            pair = (m.group(1), m.group(2))
    if pair is None or not pair[0] or not pair[1] or _is_hash(pair[1]):
        return None
    return pair


def _read_lines(path):
    if path.stat().st_size > MAX_BYTES:
        return None
    data = path.read_bytes()
    return None if b'\0' in data[:4096] else data.decode('utf-8', 'replace').splitlines()


def _files(paths):
    for p in map(Path, paths):
        if p.is_dir():
            for root, dirs, names in os.walk(p):
                dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d not in SKIP_DIRS)
                yield from (Path(root, n) for n in sorted(names) if not n.startswith(ENV_FILE))
        else:
            yield p


def find(paths, out):
    for f in _files(paths):
        lines = _read_lines(f)
        for i in range(len(lines or [])):
            pair = login_at(lines, i)
            if pair:
                print(f'{f}:{i + 1}: username={pair[0]} password=****', file=out)
    return 0


def _key(role):
    key = re.sub(r'\s+', '_', role.strip()).upper()
    return key if re.fullmatch(r'[A-Z0-9_]+', key) else None


def _env_lines(path):
    return path.read_text(encoding='utf-8').splitlines() if path.exists() else None


def _env_key(line):
    m = re.match(r'\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=', line)
    return m.group(1) if m else None


def _env_value(line):
    value = line.split('=', 1)[1].strip()
    if value[:1] and value[:1] in '\'"':
        return value[1:].split(value[0], 1)[0].strip()
    return value.split(' #', 1)[0].strip() if not value.startswith('#') else ''


def _quote(value):
    if re.fullmatch(r'[\w.@+/:,!%^*=?~-]+', value):
        return value
    return f"'{value}'" if "'" not in value and '\n' not in value else None


def seed(role, file, line, err):
    key = _key(role)
    if key is None:
        print(f'Error: role name "{role}" does not make a valid key prefix', file=err)
        return 2
    try:
        n = int(line)
        lines = _read_lines(Path(file))
        pair = login_at(lines, n - 1) if lines and 1 <= n <= len(lines) else None
    except (OSError, ValueError):
        pair = None
    quoted = [_quote(v) for v in pair] if pair else [None]
    if None in quoted:
        print(f'Error: cannot read exactly one username and one password at {file}:{line}; nothing written', file=err)
        return 1
    new = {f'{key}_USERNAME': quoted[0], f'{key}_PASSWORD': quoted[1]}
    seed_path, env_path = Path(SEED_FILE), Path(ENV_FILE)
    current = _env_lines(seed_path)
    if current is None:
        current = [l for l in (_env_lines(env_path) or [])
                   if not re.match(r'\s*(?:export\s+)?(?:BASE_URL|[A-Za-z0-9_]*PORT)\s*=', l, re.I)]
    out, done = [], set()
    for l in current:
        k = _env_key(l)
        if k in new:
            if k not in done:
                out.append(f'{k}={new[k]}')
            done.add(k)
        else:
            out.append(l)
    out += [f'{k}={v}' for k, v in new.items() if k not in done]
    text = '\n'.join(out) + '\n'
    if seed_path.exists():
        seed_path.write_text(text, encoding='utf-8')
    else:
        fd = os.open(seed_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            fh.write(text)
    print(f'wrote {key}_USERNAME and {key}_PASSWORD to .env-seed')
    return 0


def check(roles, out):
    for role in roles:
        key = _key(role)
        if key is None:
            print(f'{role}: invalid role name', file=out)
            continue
        cells = []
        for name in (SEED_FILE, ENV_FILE):
            have = {_env_key(l): _env_value(l) for l in _env_lines(Path(name)) or [] if _env_key(l)}
            ok = all(have.get(f'{key}_{s}') for s in ('USERNAME', 'PASSWORD'))
            cells.append(f'{name} {"set" if ok else "missing"}')
        print(f'{role}: ' + ', '.join(cells), file=out)
    return 0


def _self_test():
    PW = 's3cret-pw'
    FIXTURES = {
        'kv.env': f'APP_NAME=x\nusername=kvuser\npassword={PW}\n',
        'data.json': f'{{"users": [{{"username": "jsonuser", "password": "{PW}"}}]}}\n',
        'users.yaml': f'users:\n  - login: yamluser\n    password: "{PW}"\n',
        'seed.php': f"<?php return ['username' => 'phpuser', 'password' => '{PW}'];\n",
        'seed.sql': f"INSERT INTO users (id, username, password) VALUES (1, 'sqluser', '{PW}');\n",
        'README.md': f'Demo users: docuser / {PW}\n',
    }

    class CredsTest(unittest.TestCase):
        def setUp(self):
            self.tmp = tempfile.TemporaryDirectory()
            self.addCleanup(self.tmp.cleanup)
            self.cwd = os.getcwd()
            os.chdir(self.tmp.name)
            self.addCleanup(os.chdir, self.cwd)

        def run_cli(self, *argv):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(list(argv))
            self.assertNotIn(PW, out.getvalue() + err.getvalue())
            self.assertNotIn('Traceback', err.getvalue())
            return code, out.getvalue(), err.getvalue()

        def write(self, name, text):
            Path(name).write_text(text, encoding='utf-8')

        def test_find_reports_every_format_without_the_password(self):
            for name, text in FIXTURES.items():
                self.write(name, text)
            code, out, _ = self.run_cli('find', '.')
            self.assertEqual(code, 0)
            for name, user in [('kv.env', 'kvuser'), ('data.json', 'jsonuser'), ('users.yaml', 'yamluser'),
                               ('seed.php', 'phpuser'), ('seed.sql', 'sqluser'), ('README.md', 'docuser')]:
                self.assertRegex(out, rf'{re.escape(name)}:\d+: username={user} password=\*\*\*\*')

        def test_find_skips_hashes_and_prints_nothing_for_unknown_formats(self):
            self.write('hash.yaml', 'username: bob\npassword: $2y$10$abcdefghijklmnopqrstuv\n')
            self.write('md5.yaml', 'username: bob\npassword: 5f4dcc3b5aa765d61d8327deb882cf99\n')
            self.write('odd.txt', f'Zugang admin :: {PW}\n')
            code, out, err = self.run_cli('find', 'hash.yaml', 'md5.yaml', 'odd.txt')
            self.assertEqual((code, out, err), (0, '', ''))

        def test_seed_creates_file_from_role_keys_with_mode_0600(self):
            self.write('kv.env', FIXTURES['kv.env'])
            code, out, _ = self.run_cli('seed', 'Team lead', 'kv.env', '2')
            self.assertEqual(code, 0)
            self.assertEqual(Path('.env-seed').read_text(), f'TEAM_LEAD_USERNAME=kvuser\nTEAM_LEAD_PASSWORD={PW}\n')
            self.assertEqual(stat.S_IMODE(os.stat('.env-seed').st_mode), 0o600)

        def test_seed_creates_file_from_env_without_base_url_and_port(self):
            self.write('kv.env', FIXTURES['kv.env'])
            self.write(ENV_FILE, 'BASE_URL=http://x\nDB_PORT=3306\nPORT=80\nKEEP=1\n')
            self.run_cli('seed', 'admin', 'kv.env', '2')
            self.assertEqual(Path('.env-seed').read_text(), f'KEEP=1\nADMIN_USERNAME=kvuser\nADMIN_PASSWORD={PW}\n')

        def test_seed_replaces_in_place_keeps_other_lines_and_mode(self):
            self.write('kv.env', FIXTURES['kv.env'])
            self.write('.env-seed', '# mine\nADMIN_PASSWORD=old\nMINE=1\nADMIN_USERNAME=old\nADMIN_PASSWORD=dup\n')
            os.chmod('.env-seed', 0o640)
            self.run_cli('seed', 'admin', 'kv.env', '2')
            self.assertEqual(Path('.env-seed').read_text(),
                             f'# mine\nADMIN_PASSWORD={PW}\nMINE=1\nADMIN_USERNAME=kvuser\n')
            self.assertEqual(stat.S_IMODE(os.stat('.env-seed').st_mode), 0o640)

        def test_seed_quotes_values_that_need_it(self):
            self.write('q.yaml', 'username: bob\npassword: "s3cret pw#1"\n')
            self.run_cli('seed', 'admin', 'q.yaml', '1')
            self.assertEqual(Path('.env-seed').read_text(), "ADMIN_USERNAME=bob\nADMIN_PASSWORD='s3cret pw#1'\n")

        def test_seed_failure_writes_nothing_and_prints_no_secret(self):
            self.write('odd.txt', f'Zugang admin :: {PW}\n')
            self.write('two.yaml', f'username: a\nusername: b\npassword: {PW}\n')
            for argv in (('odd.txt', '1'), ('missing.txt', '1'), ('odd.txt', 'x'), ('odd.txt', '9')):
                code, _, _ = self.run_cli('seed', 'admin', *argv)
                self.assertEqual(code, 1)
            self.assertFalse(Path('.env-seed').exists())

        def test_check_prints_status_never_values(self):
            self.write('.env-seed', f'ADMIN_USERNAME=a\nADMIN_PASSWORD={PW}\nEDITOR_USERNAME=e\nEDITOR_PASSWORD=\n')
            self.write(ENV_FILE, f'export ADMIN_USERNAME="a"\nADMIN_PASSWORD="{PW}"\n')
            code, out, _ = self.run_cli('check', 'admin', 'editor', 'ghost')
            self.assertEqual(code, 0)
            self.assertEqual(out.splitlines(), [f'admin: {SEED_FILE} set, {ENV_FILE} set',
                                                f'editor: {SEED_FILE} missing, {ENV_FILE} missing',
                                                f'ghost: {SEED_FILE} missing, {ENV_FILE} missing'])

        def test_help_prints_usage_and_exits_0(self):
            code, out, _ = self.run_cli('--help')
            self.assertEqual(code, 0)
            self.assertIn('Exit codes', out)

        def test_unexpected_error_prints_class_only(self):
            err = io.StringIO()
            with contextlib.redirect_stderr(err), mock.patch.object(sys.modules[__name__], '_files', side_effect=ZeroDivisionError('s3cret-pw')):
                self.assertEqual(main(['find', '.']), 1)
            self.assertEqual(err.getvalue().strip(), 'Error: ZeroDivisionError')

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(CredsTest)
    return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1


def main(argv):
    if argv == ['--self-test']:
        return _self_test()
    if argv in (['--help'], ['-h']):
        print(__doc__.strip())
        return 0
    cmd, args = (argv[0], argv[1:]) if argv else (None, [])
    try:
        if cmd == 'find' and args:
            return find(args, sys.stdout)
        if cmd == 'seed' and len(args) == 3:
            return seed(*args, sys.stderr)
        if cmd == 'check' and args:
            return check(args, sys.stdout)
    except Exception as e:  # the message can hold a password
        print(f'Error: {type(e).__name__}', file=sys.stderr)
        return 1
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
