# feature: F05
"""Commit-path fixtures and independent Git/cryptographic observations."""
import json
from pathlib import Path
from _helpers import (CLI, init_repo, fixture_commit, git, write_file, run,
                      commit_object, executable_program, parse_records)
from F01_helpers import policy_success, policy_summary


def commit_repo(path, *, unborn=False):
    repo, env = init_repo(path / 'repo', home=path / 'home')
    if not unborn:
        fixture_commit(repo, 'chore: foundation', files={'tracked': 'original'}, env=env)
    return repo, env, CLI('/app/target/release/vel', cwd=repo, env=env)


def stage_payload(repo, env, content='staged'):
    write_file(repo / 'tracked', content)
    git(repo, 'add', 'tracked', env=env)


def created_summary(result, repo, env, typ, scope, description, breaking=False):
    policy_summary(result, typ, scope)
    records = parse_records(result, channel='stderr', pattern=
        r'(?m)^(?P<breaking>BREAKING CHANGE - )?(?P<description>[^\n]+) \((?P<oid>[0-9a-f]+)\) - (?P<elapsed>[^\n]+)$')
    assert len(records) == 1, result.diagnostics()
    record = records[0]
    assert record['description'] == description
    assert bool(record['breaking']) == breaking
    assert git(repo, 'rev-parse', '--verify', record['oid'] + '^{commit}', env=env).stdout.strip() == commit_object(repo, env=env)['oid']


COMMIT_EVENTS = ('pre-commit', 'prepare-commit-msg', 'commit-msg', 'post-commit')


def observing_hook(path, record, event, *, fail=False):
    # Git is the independent observer inside each event, with explicit formats.
    body = '''import json, pathlib, subprocess, sys

def query(*args):
    p = subprocess.run(['git', *args], capture_output=True, check=True)
    return p.stdout.decode()

value = {'event': EVENT, 'tree': query('write-tree'),
         'refs': query('show-ref', '--head')}
if EVENT in ('prepare-commit-msg', 'commit-msg'):
    value['message'] = pathlib.Path(sys.argv[1]).read_text()
pathlib.Path(RECORD).write_text(json.dumps(value))
sys.exit(EXIT)
'''.replace('EVENT', repr(event)).replace('RECORD', repr(str(record))).replace('EXIT', '23' if fail else '0')
    return executable_program(path, body)


def signing_fixture(path, fmt):
    repo, env, _ = commit_repo(path)
    credentials = path / 'credentials'
    credentials.mkdir()
    credentials.chmod(0o700)
    env['GNUPGHOME'] = str(credentials)
    cli = CLI('/app/target/release/vel', cwd=repo, env=env)

    def tool(*args, input=None):
        return policy_success(run(args, cwd=path, env=env, input=input, timeout=60))

    git(repo, 'config', 'gpg.format', fmt, env=env)
    selected = 'selected@example.invalid'
    other = 'other@example.invalid'
    git(repo, 'config', 'user.email', selected, env=env)
    if fmt == 'openpgp':
        for email in (other, selected):
            tool('gpg', '--batch', '--pinentry-mode', 'loopback', '--passphrase', '',
                 '--quick-generate-key', email, 'ed25519', 'sign', '0')
        git(repo, 'config', 'user.signingkey', selected, env=env)
        keys = tool('gpg', '--with-colons', '--list-keys', selected).stdout.splitlines()
        identity = next(line.split(':')[9] for line in keys if line.startswith('fpr:'))
    elif fmt == 'ssh':
        for name in ('other', 'selected'):
            tool('ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(credentials / name))
        git(repo, 'config', 'user.signingkey', str(credentials / 'selected'), env=env)
        allowed = write_file(credentials / 'allowed', selected + ' ' + (credentials / 'selected.pub').read_text())
        git(repo, 'config', 'gpg.ssh.allowedSignersFile', str(allowed), env=env)
        identity = selected
    else:
        # Import another certificate first so the selected identity is observable.
        for name, email in (('other', other), ('selected', selected)):
            key, cert, bundle = (credentials / (name + suffix) for suffix in ('.key', '.crt', '.p12'))
            tool('openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', str(key),
                 '-out', str(cert), '-days', '2', '-subj', '/CN=' + name,
                 '-addext', 'subjectAltName=email:' + email)
            tool('openssl', 'pkcs12', '-export', '-legacy', '-inkey', str(key), '-in', str(cert),
                 '-out', str(bundle), '-passout', 'pass:')
            tool('gpgsm', '--batch', '--pinentry-mode', 'loopback', '--passphrase', '', '--import', str(bundle))
        # Trust is local fixture data, never a product assertion.
        keys = tool('gpgsm', '--with-colons', '--list-keys').stdout.splitlines()
        fingerprints = [line.split(':')[9] for line in keys if line.startswith('fpr:')]
        write_file(credentials / 'trustlist.txt', ''.join(f + ' S\n' for f in fingerprints))
        tool('gpgconf', '--reload', 'gpg-agent')
        git(repo, 'config', 'gpg.x509.program', 'gpgsm', env=env)
        identity = tool('openssl', 'x509', '-in', str(credentials / 'selected.crt'), '-noout', '-fingerprint', '-sha1').stdout.strip().split('=')[1].replace(':', '')
        git(repo, 'config', 'user.signingkey', identity, env=env)
    return repo, env, cli, identity


def verify_signature(repo, env, fmt, identity):
    obj = commit_object(repo, env=env)
    signatures = [value for key, value in obj['headers'] if key == b'gpgsig']
    assert len(signatures) == 1
    # Verify the exact object payload, excluding only Git's signature header.
    payload = b'\n'.join(key + b' ' + value for key, value in obj['headers'] if key != b'gpgsig') + b'\n\n' + obj['message']
    signature = signatures[0].replace(b'\n ', b'\n')
    folder = Path(env['GNUPGHOME'])
    sigpath = write_file(folder / 'signature', signature)
    payloadpath = write_file(folder / 'payload', payload)
    if fmt == 'ssh':
        args = ('ssh-keygen', '-Y', 'verify', '-f', str(folder / 'allowed'), '-I', identity,
                '-n', 'git', '-s', str(sigpath))
        valid = run(args, cwd=repo, env=env, input=payload)
        policy_success(valid)
        invalid = run(args, cwd=repo, env=env, input=payload + b'altered')
    else:
        program = 'gpg' if fmt == 'openpgp' else 'gpgsm'
        args = (program, '--batch', '--status-fd', '1', '--verify', str(sigpath), str(payloadpath))
        valid = run(args, cwd=repo, env=env)
        policy_success(valid)
        records = [line.split() for line in valid.stdout.splitlines() if line.startswith('[GNUPG:] VALIDSIG ')]
        assert len(records) == 1, valid.diagnostics()
        assert identity in records[0][2:], valid.diagnostics()
        write_file(payloadpath, payload + b'altered')
        invalid = run(args, cwd=repo, env=env)
    assert invalid.returncode != 0, invalid.diagnostics()


def message_semantics(message, typ, description, scope=None, breaking=False):
    """Read Conventional Commits header and both standard breaking notations."""
    text = message.decode().strip()
    header = text.split('\n', 1)[0]
    prefix = typ + ('(' + scope + ')' if scope is not None else '')
    assert header in (prefix + ': ' + description, prefix + '!: ' + description)
    declared = header == prefix + '!: ' + description or any(
        line.startswith(('BREAKING CHANGE: ', 'BREAKING-CHANGE: '))
        for line in text.splitlines()[1:])
    assert declared == breaking
    return text
