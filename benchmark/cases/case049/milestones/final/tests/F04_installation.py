# feature: F04
from _helpers import fixture_commit, write_file
from F01_helpers import policy_repo, policy_success, policy_refusal
from F04_helpers import (HOOK_EVENTS, hook_configuration, installed_hook,
                         replacement_prompt)


def test_selected_embedded_and_file_hooks_execute(tmp_path):
    for source in ('script', 'path'):
        repo, env, cli = policy_repo(tmp_path / source)
        definitions = {}
        scripts = {}
        for event in ('pre-commit', 'post-commit'):
            script = f'#!/bin/sh\nprintf "%s\\n" "{source}:{event}" >> hook-effects\n'
            scripts[event] = script
            if source == 'path':
                path = write_file(repo / 'shared scripts' / event, script)
                definitions[event] = ('path', str(path.relative_to(repo)))
            else:
                definitions[event] = ('script', script)
        definitions['pre-push'] = ('script', '#!/bin/sh\nexit 47\n')
        config = None
        if source == 'path':
            hook_configuration(repo / 'vel.toml', {
                event: ('script', '#!/bin/sh\nexit 48\n') for event in definitions})
            config = hook_configuration(repo / 'selected.toml', definitions)
        else:
            hook_configuration(repo / 'vel.toml', definitions)
        policy_success(cli('install-hook', 'pre-commit', 'post-commit', config=config))
        for event, script in scripts.items():
            installed_hook(repo, event, script)
        assert not (repo / '.git/hooks/pre-push').exists()
        fixture_commit(repo, 'fix: exercise installed hooks',
                       files={'payload': 'changed'}, env=env)
        assert (repo / 'hook-effects').read_text().splitlines() == [
            f'{source}:pre-commit', f'{source}:post-commit']


def test_all_installs_every_supported_event(tmp_path):
    repo, env, cli = policy_repo(tmp_path)
    scripts = {event: f'#!/bin/sh\n# shared {event}\nexit 0\n' for event in HOOK_EVENTS}
    hook_configuration(repo / 'vel.toml', {
        event: ('script', script) for event, script in scripts.items()})
    policy_success(cli('install-hook', '--all'))
    for event, script in scripts.items():
        installed_hook(repo, event, script)


def test_existing_hook_replacement_decisions(tmp_path):
    old = '#!/bin/sh\n# caller owned\nexit 0\n'
    new = '#!/bin/sh\n# replacement content\nexit 0\n'
    # Each decision sees the same starting state, including invocation count.
    for decision in ('decline', 'affirm', 'overwrite'):
        repo, env, cli = policy_repo(tmp_path / decision)
        hook_configuration(repo / 'vel.toml', {'pre-commit': ('script', old)})
        policy_success(cli('install-hook', 'pre-commit'))
        installed_hook(repo, 'pre-commit', old)
        hook_configuration(repo / 'vel.toml', {'pre-commit': ('script', new)})
        args = ('install-hook', 'pre-commit')
        if decision == 'overwrite':
            result = policy_success(cli(*args, '--overwrite', input='n\n'))
            assert '(Overwrite Y/n)' not in result.stdout
        else:
            result = policy_success(cli(*args, input='n\n' if decision == 'decline' else 'y\n'))
            replacement_prompt(result, repo / '.git/hooks/pre-commit')
        installed_hook(repo, 'pre-commit', old if decision == 'decline' else new)


def test_missing_definition_and_filesystem_failures(tmp_path):
    repo, env, cli = policy_repo(tmp_path)
    script = '#!/bin/sh\n# permission baseline\nexit 0\n'
    source = write_file(repo / 'hook-source', script)
    hook_configuration(repo / 'vel.toml', {'pre-commit': ('path', 'hook-source')})
    policy_success(cli('install-hook', 'pre-commit'))
    installed_hook(repo, 'pre-commit', script)

    missing = cli('install-hook', 'pre-push')
    policy_refusal(missing)
    assert missing.returncode == 2, missing.diagnostics()
    assert any(line.startswith('error: invalid value') and 'pre-push' in line
               and '[HOOK_TYPE]...' in line for line in missing.stderr.splitlines()), missing.diagnostics()

    source.chmod(0)
    try:
        unreadable = cli('install-hook', 'pre-commit', '--overwrite')
        policy_refusal(unreadable)
    finally:
        source.chmod(0o644)
    # Restore a successful copy before isolating destination permissions.
    policy_success(cli('install-hook', 'pre-commit', '--overwrite'))
    installed_hook(repo, 'pre-commit', script)
    destination = repo / '.git/hooks/pre-commit'
    destination.unlink()
    hooks = destination.parent
    hooks.chmod(0o555)
    try:
        unwritable = cli('install-hook', 'pre-commit')
        policy_refusal(unwritable)
    finally:
        hooks.chmod(0o755)
