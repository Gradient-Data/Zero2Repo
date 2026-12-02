# feature: F01
from _helpers import (write_config, write_file, fixture_commit, fixture_tag, git,
                      commit_object)
from F01_helpers import (policy_repo, policy_success, policy_refusal,
                         policy_summary, policy_history, policy_changelog)


def test_configuration_selection_and_defaults(tmp_path):
    repo, env, cli = policy_repo(tmp_path)
    policy_summary(cli('verify', 'feat(fresh): absent configuration'), 'feat', 'fresh')
    policy_success(cli('check'))
    fixture_tag(repo, '1.2.3', env=env)
    assert policy_success(cli('get-version')).stdout.strip() == '1.2.3'
    git(repo, 'tag', '-d', '1.2.3', env=env)
    fixture_tag(repo, 'v2.4.6', env=env)
    write_config(repo / 'vel.toml', 'scopes = ["local"]\ntag_prefix = "v"\n')
    alternate = write_config(tmp_path / 'selected.toml', 'scopes = ["remote"]\n')
    policy_summary(cli('verify', 'fix(local): repository policy'), 'fix', 'local')
    policy_refusal(cli('verify', 'fix(remote): repository policy'))
    policy_summary(cli('verify', 'fix(remote): selected policy', config=alternate), 'fix', 'remote')
    policy_refusal(cli('verify', 'fix(local): selected policy', config=alternate))
    assert policy_success(cli('get-version')).stdout.strip() == '2.4.6'
    assert policy_success(cli('get-version', '--fallback', '5.4.3', config=alternate)).stdout.strip() == '5.4.3'
    git(repo, 'tag', '-d', 'v2.4.6', env=env)
    fixture_tag(repo, '1.2.3', env=env)
    assert policy_success(cli('get-version', config=alternate)).stdout.strip() == '1.2.3'
    fixture_commit(repo, 'fix(remote): selected history', files={'payload': 'next'}, env=env)
    policy_refusal(cli('check'))
    policy_success(cli('check', config=alternate))


def test_invalid_configuration_blocks_repository_operations(tmp_path):
    valid = '[git_hooks.pre-commit]\nscript = "#!/bin/sh\\nexit 0\\n"\n'
    operations = [('log',), ('commit', 'fix', 'configuration baseline'),
                  ('install-hook', '--all'), ('get-version',),
                  ('bump', '--patch', '--dry-run')]
    for index, operation in enumerate(operations):
        repo, env, cli = policy_repo(tmp_path / str(index), valid)
        fixture_tag(repo, '1.2.3', env=env)
        write_file(repo / 'payload', 'staged')
        git(repo, 'add', 'payload', env=env)
        # The same entry works before either malformed or unknown-key input.
        if operation[0] == 'bump':
            git(repo, 'commit', '-m', 'fix: staged baseline', env=env)
        policy_success(cli(*operation))
        for invalid in ('scopes = [\n', 'unrecognized_setting = true\n'):
            # Keep the operation independently viable: the commit baseline
            # consumed its index, and a changed config would make bump dirty.
            write_file(repo / 'vel.toml', valid)
            write_file(repo / 'payload', 'candidate ' + invalid)
            git(repo, 'add', 'payload', env=env)
            if operation[0] == 'bump':
                git(repo, 'commit', '-m', 'fix: next release candidate', env=env)
            write_file(repo / 'vel.toml', invalid)
            if operation[0] == 'bump':
                git(repo, 'add', 'vel.toml', env=env)
                git(repo, 'commit', '-m', 'chore: configure candidate', env=env)
            policy_refusal(cli(*operation))



def test_commit_type_configuration_and_consumers(tmp_path):
    defaults = ('feat', 'fix', 'build', 'ci', 'chore', 'docs', 'perf',
                'refactor', 'revert', 'style', 'test')
    repo, env, cli = policy_repo(tmp_path / 'defaults')
    for typ in defaults:
        policy_summary(cli('verify', f'{typ}: default {typ}'), typ, 'none')
        fixture_commit(repo, f'{typ}: default {typ}', allow_empty=True, env=env)
    policy_success(cli('check'))
    policy_refusal(cli('verify', 'unlisted: not enabled'))
    fixture_commit(repo, 'unlisted: not enabled', allow_empty=True, env=env)
    policy_refusal(cli('check'))

    # Each property must retain the other defaults of an enabled built-in.
    scenarios = [
        ('feat', 'changelog_title = "Product work"', '1.3.0', 'Product work', True),
        ('feat', 'omit_from_changelog = true', '1.3.0', None, False),
        ('feat', 'bump_minor = false\nbump_patch = true', '1.2.4', 'Features', True),
        ('fix', 'changelog_title = "Corrections"', '1.2.4', 'Corrections', True),
        ('fix', 'bump_minor = true', '1.3.0', 'Bug Fixes', True),
        ('delivery', 'changelog_title = "Deliveries"\nbump_patch = true', '1.2.4', 'Deliveries', True),
        ('delivery', 'changelog_title = "Deliveries"\nbump_minor = true', '1.3.0', 'Deliveries', True),
    ]
    for i, (typ, properties, target, heading, included) in enumerate(scenarios):
        config = f'[commit_types.{typ}]\n{properties}\n'
        repo, env, cli = policy_repo(tmp_path / f'properties-{i}', config)
        policy_summary(cli('verify', f'{typ}: property signal'), typ, 'none')
        policy_success(policy_history(repo, env, cli, f'{typ}: property signal'))
        assert policy_success(cli('bump', '--auto', '--dry-run')).stdout.strip() == target
        if not included:
            baseline = write_config(tmp_path / 'include.toml', '[commit_types.feat]\nomit_from_changelog = false\n')
            visible = policy_success(cli('changelog', config=baseline))
            from _helpers import markdown_blocks
            assert any(b['kind'] == 'entry' and 'property signal' in b['text']
                       for b in markdown_blocks(visible.stdout))
        blocks = policy_changelog(cli)
        entries = [b for b in blocks if b['kind'] == 'entry' and 'property signal' in b['text']]
        assert bool(entries) == included
        if included:
            assert any(heading in [h[1] for h in b['headings']] for b in entries)
    # Empty built-in and custom definitions must not enable those types.
    repo, env, cli = policy_repo(tmp_path / 'disabled', '[commit_types]\nfeat = {}\ndelivery = {}\n')
    policy_summary(cli('verify', 'fix: enabled neighbor'), 'fix', 'none')
    for typ in ('feat', 'delivery'):
        policy_refusal(cli('verify', f'{typ}: disabled'))
    fixture_commit(repo, 'feat: disabled history', allow_empty=True, env=env)
    policy_refusal(cli('check'))


def test_scope_policies(tmp_path):
    policies = [(None, {'api': True, 'unlisted': True}),
                ('scopes = ["api", "cli"]\n', {'api': True, 'cli': True, 'unlisted': False}),
                ('scopes = []\n', {'api': False})]
    for i, (config, choices) in enumerate(policies):
        for scope, accepted in {**choices, None: True}.items():
            repo, env, cli = policy_repo(tmp_path / f'{i}-{scope}', config)
            message = f'fix({scope}): scope signal' if scope else 'fix: scope signal'
            verification = cli('verify', message)
            history = policy_history(repo, env, cli, message)
            if accepted:
                policy_summary(verification, 'fix', scope or 'none')
                policy_success(history)
            else:
                policy_refusal(verification)
                policy_refusal(history)


def test_ci_marker_precedence_in_commits_and_releases(tmp_path):
    for operation in ('commit', 'bump'):
        for arm, flags, suffix in [
            ('inactive', [], ''),
            ('default', ['--skip-ci'], ' [skip ci]'),
            ('configured', ['--skip-ci'], ' [selected pause]'),
            ('override', ['--skip-ci-override', '[invocation pause]'], ' [invocation pause]'),
            ('both', ['--skip-ci', '--skip-ci-override', '[invocation pause]'], ' [invocation pause]'),
        ]:
            repo, env, cli = policy_repo(tmp_path / f'{operation}-{arm}', 'skip_ci = "[local pause]"\n')
            selected = write_config(tmp_path / f'{operation}-{arm}.toml',
                                    '' if arm == 'default' else 'skip_ci = "[selected pause]"\n')
            fixture_tag(repo, '1.2.3', env=env)
            if operation == 'commit':
                write_file(repo / 'payload', 'staged change')
                git(repo, 'add', 'payload', env=env)
                args = ('commit', 'fix', 'marker signal', *flags)
                expected = 'fix: marker signal' + suffix
            else:
                fixture_commit(repo, 'fix: release input', files={'payload': 'release'}, env=env)
                args = ('bump', '--patch', *flags)
                expected = 'chore(version): 1.2.4' + suffix
            policy_success(cli(*args, config=selected))
            assert commit_object(repo, env=env)['message'].decode().strip() == expected
