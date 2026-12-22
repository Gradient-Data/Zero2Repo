# feature: F13
from _helpers import git, refs, stashes, blob
from F01_helpers import policy_success, policy_refusal
from F13_helpers import (hook_observer, hook_lists, hook_release,
                         package_hook_release)


def test_ordered_hooks_and_profiles(tmp_path):
    for mode, expected in [('ordinary', ['pre-a', 'pre-b', 'post-a', 'post-b']),
                           ('selected', ['profile-pre', 'profile-post']),
                           ('empty', []), ('missing', [])]:
        command, read = hook_observer(tmp_path / mode / 'observer')
        config = hook_lists(pre_bump_hooks=[command('pre-a'), command('pre-b')],
                            post_bump_hooks=[command('post-a'), command('post-b')])
        config += '\n[bump_profiles.selected]\n' + hook_lists(
            pre_bump_hooks=[command('profile-pre')], post_bump_hooks=[command('profile-post')])
        config += '\n[bump_profiles.empty]\npre_bump_hooks=[]\npost_bump_hooks=[]\n'
        repo, env, cli = hook_release(tmp_path / mode, config)
        args = () if mode == 'ordinary' else ('--hook-profile', mode)
        result = cli('bump', '--minor', *args)
        if mode == 'missing':
            policy_refusal(result)
        else:
            policy_success(result)
            assert 'refs/tags/2.5.0' in refs(repo, env=env)
        assert [r['argv'][0] for r in read()] == expected


def test_bound_versions_tags_package_and_fallbacks(tmp_path):
    command, read = hook_observer(tmp_path / 'available/observer')
    expressions = ['{{latest}}', '{{version}}', '{{latest_tag}}', '{{version_tag}}',
                   '{{latest|9.9.9}}', '{{version|8.8.8}}']
    _, _, cli = hook_release(tmp_path / 'available', hook_lists(
        pre_bump_hooks=[command(*expressions)], post_bump_hooks=[command(*expressions)]), prefix='v')
    policy_success(cli('bump', '--minor'))
    assert [r['argv'] for r in read()] == [['2.4.7', '2.5.0', 'v2.4.7', 'v2.5.0', '2.4.7', '2.5.0']] * 2
    command, read = hook_observer(tmp_path / 'missing/observer')
    _, _, cli = hook_release(tmp_path / 'missing', hook_lists(
        pre_bump_hooks=[command('{{latest|3.2.1}}', '{{latest_tag|3.2.1}}')]), base=None, prefix='v')
    policy_success(cli('bump', '--minor'))
    assert read()[0]['argv'] == ['3.2.1', 'v3.2.1']
    command, read = hook_observer(tmp_path / 'package/observer')
    _, _, cli = package_hook_release(tmp_path / 'package', hook_lists(
        pre_package_bump_hooks=[command('{{package}}', '{{latest}}', '{{version}}', '{{latest_tag}}', '{{version_tag}}')]), prefix='v')
    policy_success(cli('bump', '--package', 'engine', '--minor'))
    assert read()[0]['argv'] == ['engine', '2.4.7', '2.5.0', 'engine-v2.4.7', 'engine-v2.5.0']
    for name, expr, base in [('previous', '{{latest}}', None), ('package', '{{package}}', '2.4.7')]:
        command, read = hook_observer(tmp_path / name / 'observer')
        _, _, cli = hook_release(tmp_path / name, hook_lists(pre_bump_hooks=[command(expr)]), base=base)
        policy_refusal(cli('bump', '--minor'))
        assert read() == []
    # Disabling global tags removes the global hook version context.
    command, read = hook_observer(tmp_path / 'global/observer')
    _, _, cli = package_hook_release(tmp_path / 'global', 'generate_mono_repository_global_tag = false\n' + hook_lists(
        pre_bump_hooks=[command('{{version|6.2.3}}', '{{latest|5.1.2}}')]))
    policy_success(cli('bump', '--auto'))
    assert read()[0]['argv'] == ['6.2.3', '5.1.2']
    command, read = hook_observer(tmp_path / 'target/observer')
    _, _, cli = package_hook_release(tmp_path / 'target', 'generate_mono_repository_global_tag = false\n' + hook_lists(post_bump_hooks=[command('{{version}}')]))
    policy_refusal(cli('bump', '--auto'))
    assert read() == []


def test_expression_increments_order_amounts_and_components(tmp_path):
    command, read = hook_observer(tmp_path / 'observer')
    vectors = [
        ('{{latest+major}}', '3.0.0'), ('{{latest+minor}}', '2.5.0'),
        ('{{latest+patch}}', '2.4.8'), ('{{latest+0major}}', '2.0.0'),
        ('{{latest+0minor}}', '2.4.0'), ('{{latest+0patch}}', '2.4.7'),
        ('{{latest+2major+3minor+4patch}}', '4.3.4'),
        ('{{latest+4patch+3minor+2major}}', '4.0.0'),
        ('{{latest+2patch+patch}}', '2.4.10'),
        ('{{latest+2major+3minor+4patch.major}}', '4'),
        ('{{latest+2major+3minor+4patch.minor}}', '3'),
        ('{{latest+2major+3minor+4patch.patch}}', '4')]
    _, _, cli = hook_release(tmp_path, hook_lists(pre_bump_hooks=[command(*(v[0] for v in vectors))]))
    policy_success(cli('bump', '--minor'))
    assert read()[0]['argv'] == [v[1] for v in vectors]


def test_expression_metadata_and_full_tag_identity(tmp_path):
    for package in (False, True):
        path = tmp_path / ('package' if package else 'global')
        command, read = hook_observer(path / 'observer')
        exprs = ['{{version+patch}}', '{{version_tag+minor}}',
                 '{{version+major-beta.2}}', '{{version_tag+patch+new.7}}',
                 '{{version-rc.4+fresh.8}}']
        config = hook_lists(**{('pre_package_bump_hooks' if package else 'pre_bump_hooks'): [command(*exprs)]})
        factory = package_hook_release if package else hook_release
        _, _, cli = factory(path, config, prefix='v')
        selection = ('--package', 'engine') if package else ()
        policy_success(cli('bump', *selection, '--minor', '--pre', 'alpha.3', '--build', 'old.5'))
        identity = 'engine-v' if package else 'v'
        assert read()[0]['argv'] == ['2.5.1-alpha.3+old.5', identity + '2.6.0-alpha.3+old.5',
            '3.0.0-beta.2+old.5', identity + '2.5.1-alpha.3+new.7', '2.5.0-rc.4+fresh.8']


def test_malformed_release_expressions_are_refused(tmp_path):
    malformed = ['{{version*2patch}}', '{{version+1_patch}}', '{{version|1.2}}',
                 '{{version|01.2.3}}', '{{version-01}}', '{{version+bad_thing}}',
                 '{{version|}}', '{{package|1.2.3}}', '{{version']
    for index, expr in enumerate(malformed):
        path = tmp_path / str(index)
        command, read = hook_observer(path / 'observer')
        repo, env, cli = hook_release(path, hook_lists(pre_bump_hooks=[command(expr)]))
        policy_refusal(cli('bump', '--minor'))
        assert read() == []


def test_hook_working_directories_and_zero_previous_context(tmp_path):
    command, read = hook_observer(tmp_path / 'dirs/observer')
    repo, _, cli = package_hook_release(tmp_path / 'dirs', hook_lists(
        pre_bump_hooks=[command('global-pre')], post_bump_hooks=[command('global-post')],
        pre_package_bump_hooks=[command('package-pre', '{{latest}}', '{{version}}')],
        post_package_bump_hooks=[command('package-post', '{{latest}}', '{{version}}')]))
    policy_success(cli('bump', '--auto'))
    records = {r['argv'][0]: r for r in read()}
    assert set(records) == {'global-pre', 'global-post', 'package-pre', 'package-post'}
    for phase in ('global-pre', 'global-post'):
        assert records[phase]['cwd'] == str(repo)
    for phase in ('package-pre', 'package-post'):
        assert records[phase]['cwd'] == str(repo / 'engine')
        assert records[phase]['argv'][1:] == ['2.4.7', '2.5.0']
    for fallback in (True, False):
        path = tmp_path / str(fallback)
        command, read = hook_observer(path / 'observer')
        expr = '{{latest|7.8.9}}' if fallback else '{{latest}}'
        _, _, cli = package_hook_release(path, hook_lists(
            pre_package_bump_hooks=[command('pre', '{{latest}}')],
            post_package_bump_hooks=[command('post', expr)]), base='0.0.0')
        result = cli('bump', '--auto')
        if fallback:
            policy_success(result)
            assert [r['argv'] for r in read()] == [['pre', '0.0.0'], ['post', '7.8.9']]
        else:
            policy_refusal(result)
            assert [r['argv'] for r in read()] == [['pre', '0.0.0']]


def test_package_hook_inheritance_overrides_and_profiles(tmp_path):
    for profile in (False, True):
        path = tmp_path / str(profile)
        command, read = hook_observer(path / 'observer')
        config = hook_lists(pre_package_bump_hooks=[command('{{package}}', 'shared-pre')],
                            post_package_bump_hooks=[command('{{package}}', 'shared-post')])
        config += '\n[bump_profiles.selected]\npre_bump_hooks=[]\npost_bump_hooks=[]\n'
        packages = {}
        for name in ('inherited', 'specific', 'empty'):
            ordinary = '' if name == 'inherited' else hook_lists(
                pre_bump_hooks=[] if name == 'empty' else [command('{{package}}', 'specific-pre')],
                post_bump_hooks=[] if name == 'empty' else [command('{{package}}', 'specific-post')])
            ordinary += f'\n[monorepo.packages.{name}.bump_profiles.selected]\n' + hook_lists(
                pre_bump_hooks=[command('{{package}}', 'profile-pre')],
                post_bump_hooks=[command('{{package}}', 'profile-post')])
            packages[name] = ordinary
        repo, env, cli = package_hook_release(path, config, packages=packages)
        policy_success(cli('bump', '--auto', *(('--hook-profile', 'selected') if profile else ())))
        observed = {name: [r['argv'][1] for r in read() if r['argv'][0] == name] for name in packages}
        assert observed == ({name: ['profile-pre', 'profile-post'] for name in packages} if profile else
                            {'inherited': ['shared-pre', 'shared-post'], 'specific': ['specific-pre', 'specific-post'], 'empty': []})
        for name in packages:
            assert 'refs/tags/' + name + '-2.5.0' in refs(repo, env=env)


def test_command_failure_stops_list_and_preserves_effects(tmp_path):
    for phase in ('pre', 'post'):
        path = tmp_path / phase
        command, read = hook_observer(path / 'observer')
        first = command('first') + '; printf changed > payload; printf hook-output; printf hook-error >&2'
        config = hook_lists(**{phase + '_bump_hooks': [first, command('failed') + '; exit 23', command('unreachable')]})
        repo, env, cli = hook_release(path, config)
        result = cli('bump', '--minor')
        policy_refusal(result)
        assert 'hook-output' in result.stdout
        assert 'hook-error' in result.stderr
        assert [r['argv'] for r in read()] == [['first'], ['failed']]
        if phase == 'pre':
            assert stashes(repo, env=env)
            assert blob(repo, 'stash@{0}:payload', env=env) == b'changed'
        else:
            assert (repo / 'payload').read_bytes() == b'changed'
