# feature: F05
"""Acceptance of conventional commit creation through the CLI and real Git."""
import json
from _helpers import (CLI, git, write_file, head, commit_object, blob, tree_entries,
                      editor_program, temporary_directory)
from F01_helpers import policy_success, policy_refusal
from F05_helpers import (commit_repo, stage_payload, created_summary, observing_hook,
                         COMMIT_EVENTS, signing_fixture, verify_signature, message_semantics)


def test_first_and_subsequent_commits():
    with temporary_directory() as path:
        repo, env, cli = commit_repo(path, unborn=True)
        assert head(repo, env=env) is None
        stage_payload(repo, env, 'first bytes')
        first = cli('commit', 'feat', 'establish protocol', 'transport')
        policy_success(first)
        initial = commit_object(repo, env=env)
        assert initial['parents'] == ()
        message_semantics(initial['message'], 'feat', 'establish protocol', 'transport')
        assert set(tree_entries(repo, env=env)) == {'tracked'}
        assert blob(repo, 'HEAD:tracked', env=env) == b'first bytes'
        created_summary(first, repo, env, 'feat', 'transport', 'establish protocol')
        assert git(repo, 'show', '-s', '--format=%an%n%ae', env=env).stdout.splitlines() == ['Fixture Author', 'fixture@example.invalid']
        git(repo, 'config', 'user.name', 'Second Author', env=env)
        git(repo, 'config', 'user.email', 'second@example.invalid', env=env)
        stage_payload(repo, env, 'replacement bytes')
        second = cli('commit', 'fix', 'replace protocol', '--breaking-change')
        policy_success(second)
        assert commit_object(repo, env=env)['parents'] == (initial['oid'],)
        message_semantics(commit_object(repo, env=env)['message'], 'fix', 'replace protocol', breaking=True)
        assert git(repo, 'show', '-s', '--format=%an%n%ae', env=env).stdout.splitlines() == ['Second Author', 'second@example.invalid']
        assert blob(repo, 'HEAD:tracked', env=env) == b'replacement bytes'
        created_summary(second, repo, env, 'fix', 'none', 'replace protocol', True)


def test_staging_choices():
    with temporary_directory() as path:
        for flag in (None, '--add', '--update'):
            repo, env, cli = commit_repo(path / (flag or 'index'))
            stage_payload(repo, env, 'saved index bytes')
            write_file(repo / 'tracked', 'later working bytes')
            write_file(repo / 'new', 'new file bytes')
            policy_success(cli('commit', 'fix', 'capture selected content', *([flag] if flag else [])))
            assert blob(repo, 'HEAD:tracked', env=env) == (b'saved index bytes' if flag is None else b'later working bytes')
            assert set(tree_entries(repo, env=env)) == ({'tracked', 'new'} if flag == '--add' else {'tracked'})
            if flag == '--add':
                assert blob(repo, 'HEAD:new', env=env) == b'new file bytes'
            else:
                assert (repo / 'new').read_bytes() == b'new file bytes'


def test_edited_body_footers_and_breaking():
    with temporary_directory() as path:
        # Each arm isolates a different source of breaking designation.
        for name, header, footer, invocation_breaking in (
            ('ordinary', 'docs(other): edited header', 'Refs: ticket-28', False),
            ('invocation', 'docs(other): edited header', 'Refs: ticket-29', True),
            ('header', 'docs(other)!: edited header', 'Refs: ticket-30', False),
            ('footer', 'docs(other): edited header', 'BREAKING CHANGE: retire old packets', False),
        ):
            folder = path / name
            repo, env, _ = commit_repo(folder)
            stage_payload(repo, env)
            completed = folder / 'completed.json'
            editor = editor_program(folder / 'editor', replacement=header + '\n\nDetailed rationale.\n\n' + footer + '\n', completed=completed)
            chosen = 'VISUAL' if name == 'header' else 'EDITOR'
            env.pop('EDITOR' if chosen == 'VISUAL' else 'VISUAL', None)
            env[chosen] = str(editor)
            cli = CLI('/app/target/release/vel', cwd=repo, env=env)
            breaking = name != 'ordinary'
            result = cli('commit', 'feat', 'keep invocation description', 'wire', '--edit', *(['--breaking-change'] if invocation_breaking else []))
            policy_success(result)
            assert json.loads(completed.read_text())['completed'] is True
            message = message_semantics(commit_object(repo, env=env)['message'], 'feat',
                                        'keep invocation description', 'wire', breaking)
            assert '\n\nDetailed rationale.\n\n' + footer in message
            created_summary(result, repo, env, 'feat', 'wire', 'keep invocation description', breaking)


def test_editor_cancellation():
    with temporary_directory() as path:
        repo, env, _ = commit_repo(path)
        completed = path / 'completed.json'
        editor = editor_program(path / 'editor', replacement='fix: edited\n\nUseful detail.\n', completed=completed)
        env.update(EDITOR=str(editor), VISUAL=str(editor))
        cli = CLI('/app/target/release/vel', cwd=repo, env=env)
        stage_payload(repo, env, 'baseline')
        policy_success(cli('commit', 'fix', 'editor baseline', '--edit'))
        assert b'Useful detail.' in commit_object(repo, env=env)['message']
        before = head(repo, env=env)
        completed.unlink()
        editor_program(editor, replacement='# cancelled\n\n  # no content\n', completed=completed)
        stage_payload(repo, env, 'cancelled bytes')
        result = cli('commit', 'fix', 'cancel this', '--edit')
        assert json.loads(completed.read_text())['completed'] is True
        assert head(repo, env=env) == before
        if result.returncode != 0:
            assert result.stderr.strip(), result.diagnostics()


def test_commit_prerequisites_and_policy_failures():
    with temporary_directory() as path:
        repo, env, cli = commit_repo(path / 'baseline')
        stage_payload(repo, env)
        policy_success(cli('commit', 'fix', 'working baseline'))
        outside = path / 'outside'
        outside.mkdir()
        policy_refusal(CLI('/app/target/release/vel', cwd=outside, env=env)('commit', 'fix', 'missing repository'))
        for name in ('identity', 'unchanged', 'unstaged', 'empty-first', 'malformed', 'disabled', 'scope'):
            repo, env, cli = commit_repo(path / name, unborn=name == 'empty-first')
            if name not in ('unchanged', 'empty-first'):
                stage_payload(repo, env)
            args = ['commit', 'fix', 'reject invalid request']
            if name == 'identity':
                git(repo, 'config', '--unset', 'user.name', env=env)
                git(repo, 'config', '--unset', 'user.email', env=env)
                git(repo, 'config', 'user.useConfigOnly', 'true', env=env)
            elif name == 'unstaged':
                git(repo, 'reset', 'HEAD', env=env)
            elif name == 'malformed':
                args[2] = ''
            elif name == 'disabled':
                write_file(repo / 'vel.toml', '[commit_types]\nfix = {}\n')
            elif name == 'scope':
                write_file(repo / 'vel.toml', 'scopes = ["allowed"]\n')
                args.append('forbidden')
            policy_refusal(cli(*args))


def test_all_commit_hooks_and_custom_directory():
    with temporary_directory() as path:
        for custom in (False, True):
            folder = path / str(custom)
            repo, env, cli = commit_repo(folder)
            directory = repo / ('local-hooks' if custom else '.git/hooks')
            if custom:
                git(repo, 'config', 'core.hooksPath', 'local-hooks', env=env)
            before = head(repo, env=env)
            stage_payload(repo, env)
            expected_tree = git(repo, 'write-tree', env=env).stdout.strip()
            for event in COMMIT_EVENTS:
                observing_hook(directory / event, folder / (event + '.json'), event)
            policy_success(cli('commit', 'feat', 'hook observation', 'events'))
            after = head(repo, env=env)
            assert after != before
            for event in COMMIT_EVENTS:
                record = json.loads((folder / (event + '.json')).read_text())
                assert record['event'] == event
                assert record['tree'].strip() == expected_tree
                assert (after if event == 'post-commit' else before) + ' HEAD\n' in record['refs']
                if event == 'commit-msg':
                    assert record['message'].strip() == 'feat(events): hook observation'
                elif event == 'prepare-commit-msg':
                    assert 'feat(events): hook observation' in record['message'].splitlines()


def test_hook_failures_are_reported():
    with temporary_directory() as path:
        for event in COMMIT_EVENTS:
            folder = path / event
            repo, env, cli = commit_repo(folder)
            record = folder / 'event.json'
            hook = repo / '.git/hooks' / event
            observing_hook(hook, record, event)
            stage_payload(repo, env, 'live baseline')
            policy_success(cli('commit', 'fix', 'hook baseline'))
            assert json.loads(record.read_text())['event'] == event
            record.unlink()
            observing_hook(hook, record, event, fail=True)
            stage_payload(repo, env, 'failing hook bytes')
            policy_refusal(cli('commit', 'fix', 'hook refusal'))
            assert json.loads(record.read_text())['event'] == event


def test_verifiable_signing_formats_and_identity():
    with temporary_directory() as path:
        for fmt in ('openpgp', 'ssh', 'x509'):
            folder = path / fmt
            folder.mkdir()
            repo, env, cli, identity = signing_fixture(folder, fmt)
            for configured in (False, True):
                if fmt == 'x509' and configured:
                    git(repo, 'config', 'user.email', 'other@example.invalid', env=env)
                git(repo, 'config', 'commit.gpgsign', str(configured).lower(), env=env)
                stage_payload(repo, env, 'signed content ' + str(configured))
                policy_success(cli('commit', 'feat', 'authenticate content', *([] if configured else ['--sign'])))
                assert blob(repo, 'HEAD:tracked', env=env) == ('signed content ' + str(configured)).encode()
                verify_signature(repo, env, fmt, identity)
                expected_email = ('other@example.invalid' if fmt == 'x509' and configured
                                  else 'selected@example.invalid')
                assert git(repo, 'show', '-s', '--format=%ae', env=env).stdout.strip() == expected_email


def test_signing_failure_has_no_unsigned_fallback():
    with temporary_directory() as path:
        for fmt in ('openpgp', 'ssh', 'x509'):
            folder = path / fmt
            folder.mkdir()
            repo, env, cli, identity = signing_fixture(folder, fmt)
            stage_payload(repo, env, 'signed baseline')
            policy_success(cli('commit', 'fix', 'signing baseline', '--sign'))
            verify_signature(repo, env, fmt, identity)
            if fmt == 'ssh':
                git(repo, 'config', 'user.signingkey', str(folder / 'missing-key'), env=env)
            elif fmt == 'openpgp':
                empty = folder / 'empty-keyring'
                empty.mkdir(mode=0o700)
                env['GNUPGHOME'] = str(empty)
                cli = CLI('/app/target/release/vel', cwd=repo, env=env)
            else:
                git(repo, 'config', 'user.signingkey', '0' * 40, env=env)
            stage_payload(repo, env, 'unavailable credential')
            before = head(repo, env=env)
            policy_refusal(cli('commit', 'fix', 'credential failure', '--sign'))
            assert head(repo, env=env) == before
            # Restore and prove credentials work before isolating signer failure.
            if fmt == 'ssh':
                git(repo, 'config', 'user.signingkey', str(folder / 'credentials/selected'), env=env)
            elif fmt == 'openpgp':
                env['GNUPGHOME'] = str(folder / 'credentials')
                cli = CLI('/app/target/release/vel', cwd=repo, env=env)
            else:
                git(repo, 'config', 'user.signingkey', identity, env=env)
            # Exercise a usable configured program before its failing form.
            from _helpers import executable_program, resolve_launcher
            program_key = {'openpgp': 'gpg.program', 'ssh': 'gpg.ssh.program', 'x509': 'gpg.x509.program'}[fmt]
            real_program = resolve_launcher({'openpgp': 'gpg', 'ssh': 'ssh-keygen', 'x509': 'gpgsm'}[fmt])[0]
            signer = executable_program(folder / 'local-signer',
                'import os, sys\nos.execv(' + repr(real_program) + ', [' + repr(real_program) + ', *sys.argv[1:]])\n')
            git(repo, 'config', program_key, str(signer), env=env)
            policy_success(cli('commit', 'fix', 'restored signing baseline', '--sign'))
            verify_signature(repo, env, fmt, identity)
            stage_payload(repo, env, 'failing signer input')
            # A local signer that exits unsuccessfully must also be refused.
            executable_program(signer, 'import sys\nsys.exit(19)\n')
            before = head(repo, env=env)
            policy_refusal(cli('commit', 'fix', 'signer failure', '--sign'))
            assert head(repo, env=env) == before


def test_linked_worktree_commit():
    with temporary_directory() as path:
        repo, env, _ = commit_repo(path)
        before = head(repo, env=env)
        worktree = path / 'linked'
        git(repo, 'worktree', 'add', '-b', 'linked-branch', str(worktree), env=env)
        stage_payload(worktree, env, 'worktree content')
        cli = CLI('/app/target/release/vel', cwd=worktree, env=env)
        policy_success(cli('commit', 'feat', 'linked workspace', 'worktree'))
        obj = commit_object(worktree, env=env)
        assert obj['parents'] == (before,)
        assert obj['message'].strip() == b'feat(worktree): linked workspace'
        assert blob(worktree, 'HEAD:tracked', env=env) == b'worktree content'
        assert git(repo, 'rev-parse', 'refs/heads/linked-branch', env=env).stdout.strip() == obj['oid']
        assert head(repo, env=env) == before
        assert blob(repo, 'HEAD:tracked', env=env) == b'original'
