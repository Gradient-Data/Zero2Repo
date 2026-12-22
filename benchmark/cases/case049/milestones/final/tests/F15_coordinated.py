# feature: F15
import json
from _helpers import (fixture_commit, fixture_tag, snapshot, refs, head, blob,
                      git, write_file, commit_object)
from F01_helpers import policy_success, policy_refusal
from F13_helpers import hook_observer, hook_lists
from F15_helpers import (coordinated_repo, coordinated_changes, coordinated_targets,
                         added_release_refs, package_notes, phase_recorder,
                         phase_config, F15_PRIOR, package_updates)


def test_independent_package_history_and_shared_release(tmp_path):
    packages = {name: '' for name in ('alpha', 'beta', 'idle', 'docs', 'invalid')}
    repo, env, cli = coordinated_repo(tmp_path, packages=packages)
    fixture_commit(repo, 'feat: already released alpha feature', files={'alpha/content': 'old'}, env=env)
    fixture_tag(repo, 'alpha-1.6.0', env=env)
    fixture_commit(repo, 'fix: fresh alpha correction', files={'alpha/content': 'fixed'}, env=env)
    fixture_commit(repo, 'feat: fresh beta capability', files={'beta/content': 'feature'}, env=env)
    fixture_commit(repo, 'docs: package guidance', files={'docs/content': 'documentation'}, env=env)
    fixture_commit(repo, 'ordinary nonconventional text', files={'invalid/content': 'invalid'}, env=env)
    expected = {'alpha-1.6.1', 'beta-2.2.0', '4.3.0'}
    coordinated_targets(cli, expected, '--auto')
    before, previous = refs(repo, env=env), head(repo, env=env)
    policy_success(cli('bump', '--auto'))
    added_release_refs(repo, env, before, expected, previous=previous)
    package_notes(repo, 'alpha', '1.6.1', 'fresh alpha correction')
    package_notes(repo, 'beta', '2.2.0', 'fresh beta capability')
    assert 'already released alpha feature' not in (repo / 'alpha/CHANGELOG.md').read_text()
    for name in ('idle', 'docs', 'invalid'):
        assert (repo / name / 'CHANGELOG.md').read_text() == F15_PRIOR
    global_notes = (repo / 'CHANGELOG.md').read_text()
    package_updates(global_notes, {'alpha': '1.6.1', 'beta': '2.2.0'})
    for path in ('CHANGELOG.md', 'alpha/CHANGELOG.md', 'beta/CHANGELOG.md'):
        assert blob(repo, 'HEAD:' + path, env=env) == (repo / path).read_bytes()


def test_no_releasable_packages_is_complete_noop(tmp_path):
    command, read = hook_observer(tmp_path / 'observer')
    config = hook_lists(**{key: [command(key)] for key in (
        'pre_bump_hooks', 'post_bump_hooks', 'pre_package_bump_hooks', 'post_package_bump_hooks')})
    repo, env, cli = coordinated_repo(tmp_path / 'fixture', config)
    fixture_commit(repo, 'feat!: global breaking change', files={'payload': 'global'}, env=env)
    fixture_commit(repo, 'docs: alpha guidance', files={'alpha/content': 'docs'}, env=env)
    before = snapshot(repo, env=env)
    result = policy_success(cli('bump', '--auto'))
    assert result.stdout.startswith('No conventional commits found for your packages'), result.diagnostics()
    assert snapshot(repo, env=env) == before
    assert read() == []


def test_global_significance_public_private_and_global_history(tmp_path):
    for label, private, global_message, global_target in (
        ('default-public', False, 'fix: global correction', '5.0.0'),
        ('private', True, 'fix: global correction', '4.2.4'),
        ('global-strongest', False, 'feat!: global interface replacement', '5.0.0')):
        repo, env, cli = coordinated_repo(tmp_path / label, packages={
            'alpha': 'public_api = false\n' if private else '', 'beta': ''})
        fixture_commit(repo, 'feat!: alpha interface replacement' if label != 'global-strongest' else 'fix: alpha correction',
                       files={'alpha/content': 'changed'}, env=env)
        fixture_commit(repo, 'fix: beta correction', files={'beta/content': 'changed'}, env=env)
        fixture_commit(repo, global_message, files={'payload': global_message}, env=env)
        alpha_target = 'alpha-1.4.3' if label == 'global-strongest' else 'alpha-2.0.0'
        expected = {alpha_target, 'beta-2.1.6', global_target}
        coordinated_targets(cli, expected, '--auto')
        before = refs(repo, env=env)
        policy_success(cli('bump', '--auto'))
        added_release_refs(repo, env, before, expected)


def test_selected_package_and_unknown_selection(tmp_path):
    repo, env, cli = coordinated_repo(tmp_path)
    coordinated_changes(repo, env)
    before, previous = refs(repo, env=env), head(repo, env=env)
    policy_success(cli('bump', '--package', 'alpha', '--auto'))
    added_release_refs(repo, env, before, {'alpha-1.5.0'}, previous=previous)
    package_notes(repo, 'alpha', '1.5.0', 'alpha capability')
    assert (repo / 'CHANGELOG.md').read_text() == F15_PRIOR
    assert (repo / 'beta/CHANGELOG.md').read_text() == F15_PRIOR
    before = snapshot(repo, env=env)
    policy_refusal(cli('bump', '--package', 'unknown', '--auto'))
    assert snapshot(repo, env=env) == before


def test_manual_global_selection_and_explicit_package_inclusion(tmp_path):
    choices = [('--major', '5.0.0', '2.0.0', '3.0.0'),
               ('--minor', '4.3.0', '1.5.0', '2.2.0'),
               ('--patch', '4.2.4', '1.4.3', '2.1.6'),
               ('6.7.8', '6.7.8', '6.7.8', '6.7.8')]
    for i, (choice, global_version, alpha, beta) in enumerate(choices):
        for include in (False, True):
            repo, env, cli = coordinated_repo(tmp_path / f'{i}-{include}')
            coordinated_changes(repo, env)
            before = refs(repo, env=env)
            flags = ('--include-packages',) if include else ()
            choice_args = ('--version', choice) if choice == '6.7.8' else (choice,)
            policy_success(cli('bump', *choice_args, *flags))
            expected = {global_version}
            if include:
                expected |= {'alpha-' + alpha, 'beta-' + beta}
                package_notes(repo, 'alpha', alpha, 'alpha capability')
            else:
                assert (repo / 'alpha/CHANGELOG.md').read_text() == F15_PRIOR
                assert (repo / 'beta/CHANGELOG.md').read_text() == F15_PRIOR
            added_release_refs(repo, env, before, expected)
    # Exact choices only release packages whose core version advances.
    repo, env, cli = coordinated_repo(tmp_path / 'core', packages={'alpha': ''})
    fixture_commit(repo, 'fix: alpha correction', files={'alpha/content': 'fixed'}, env=env)
    before = snapshot(repo, env=env)
    result = policy_success(cli('bump', '--version', '1.4.2+new', '--include-packages'))
    # The selected package core does not increase, so selection is a no-op.
    assert result.stdout.startswith('No conventional commits found for your packages'), result.diagnostics()
    assert snapshot(repo, env=env) == before
    policy_refusal(cli('bump', '--auto', '--include-packages'))


def test_explicit_package_inclusion_requires_nonempty_attributed_history(tmp_path):
    for history in ('accepted', 'policy-invalid', 'empty'):
        repo, env, cli = coordinated_repo(tmp_path / history,
            'scopes = ["release"]\n', packages={'alpha': ''})
        # The package tag is on a non-root boundary. A later global change
        # keeps the empty package range distinct from the tag-at-tip case.
        fixture_commit(repo, 'fix: global release input',
                       files={'payload': 'later global work'}, env=env)
        if history != 'empty':
            message = ('fix(release): package release input' if history == 'accepted'
                       else 'fix(other): rejected package input')
            fixture_commit(repo, message, files={'alpha/content': history}, env=env)
        before, previous = refs(repo, env=env), head(repo, env=env)
        result = cli('bump', '--patch', '--include-packages')
        if history == 'empty':
            policy_refusal(result)
        else:
            policy_success(result)
            added_release_refs(repo, env, before, {'alpha-1.4.3', '4.2.4'},
                               previous=previous)
            if history == 'accepted':
                package_notes(repo, 'alpha', '1.4.3', 'package release input')
            else:
                assert 'rejected package input' not in (repo / 'alpha/CHANGELOG.md').read_text()


def test_global_tag_suppression_and_hook_context(tmp_path):
    for mode in ('enabled', 'fallback', 'unavailable'):
        path = tmp_path / mode
        command, read = hook_observer(path / 'observer')
        exprs = ('{{latest}}', '{{version}}') if mode != 'fallback' else ('{{latest|8.1.2}}', '{{version|9.2.3}}')
        config = '' if mode == 'enabled' else 'generate_mono_repository_global_tag = false\n'
        config += hook_lists(pre_bump_hooks=['printf context-probe > payload', command('pre', *exprs)],
                             post_bump_hooks=[command('post', *exprs)])
        repo, env, cli = coordinated_repo(path / 'fixture', config)
        coordinated_changes(repo, env)
        before = refs(repo, env=env)
        result = cli('bump', '--auto')
        if mode == 'unavailable':
            policy_refusal(result)
            assert read() == []
        else:
            policy_success(result)
            expected = {'alpha-1.5.0', 'beta-2.1.6'} | ({'4.3.0'} if mode == 'enabled' else set())
            added_release_refs(repo, env, before, expected)
            package_notes(repo, 'alpha', '1.5.0', 'alpha capability')
            contexts = ['4.2.3', '4.3.0'] if mode == 'enabled' else ['8.1.2', '9.2.3']
            assert [r['argv'] for r in read()] == [['pre', *contexts], ['post', *contexts]]
            if mode == 'enabled':
                assert (repo / 'CHANGELOG.md').read_text() != F15_PRIOR
            else:
                assert (repo / 'CHANGELOG.md').read_text() == F15_PRIOR


def test_package_tag_suppression_removes_global_contribution(tmp_path):
    # Distinguish an independent package increment spanning an older release
    # boundary from package commits still in the global history range.
    for older_package_change in (False, True):
        for enabled in (True, False):
            repo, env, cli = coordinated_repo(tmp_path / f'{older_package_change}-{enabled}',
                '' if enabled else 'generate_mono_repository_package_tags = false\n')
            fixture_commit(repo, 'feat!: alpha incompatible capability', files={'alpha/content': 'breaking'}, env=env)
            if older_package_change:
                fixture_tag(repo, '4.2.4', env=env)
                fixture_commit(repo, 'fix: alpha followup', files={'alpha/content': 'fixed'}, env=env)
            fixture_commit(repo, 'fix: global correction', files={'payload': 'fixed'}, env=env)
            before = refs(repo, env=env)
            global_version = '4.2.5' if older_package_change and not enabled else '5.0.0'
            expected = {global_version} | ({'alpha-2.0.0'} if enabled else set())
            policy_success(cli('bump', '--auto'))
            added_release_refs(repo, env, before, expected)


def test_changelog_suppression_with_live_release_baseline(tmp_path):
    for disabled in (False, True):
        repo, env, cli = coordinated_repo(tmp_path / str(disabled),
            'disable_changelog = true\n' if disabled else '')
        coordinated_changes(repo, env)
        before = refs(repo, env=env)
        policy_success(cli('bump', '--auto'))
        added_release_refs(repo, env, before, {'alpha-1.5.0', 'beta-2.1.6', '4.3.0'})
        for name in ('CHANGELOG.md', 'alpha/CHANGELOG.md', 'beta/CHANGELOG.md'):
            if disabled:
                assert (repo / name).read_text() == F15_PRIOR
            else:
                assert (repo / name).read_text() != F15_PRIOR


def test_dependency_resolvers_order_real_package_hooks(tmp_path):
    from F15_helpers import resolver_manifests
    for ecosystem in ('Cargo', 'Maven', 'Npm'):
        path = tmp_path / ecosystem
        command, read = hook_observer(path / 'observer')
        names = ('alpha', 'beta', 'gamma', 'independent')
        repo, env, cli = coordinated_repo(path / 'fixture',
            hook_lists(pre_package_bump_hooks=[command('{{package}}')]),
            packages={name: '' for name in names}, resolver=ecosystem)
        fixture_commit(repo, 'chore: workspace manifests', files=resolver_manifests(ecosystem), env=env)
        for name in names:
            fixture_commit(repo, 'fix: ' + name + ' correction', files={name + '/content': 'corrected'}, env=env)
        before = refs(repo, env=env)
        policy_success(cli('bump', '--auto'))
        order = [r['argv'][0] for r in read()]
        assert len(order) == len(names) and set(order) == set(names), order
        assert order.index('gamma') < order.index('beta') < order.index('alpha'), order
        added_release_refs(repo, env, before, {'alpha-1.4.3', 'beta-2.1.6', 'gamma-2.1.6', 'independent-2.1.6', '4.2.4'})
        # Change the graph in the same workspace: a fixed name ordering must
        # not stand in for reading current normal/development dependencies.
        offset = len(read())
        fixture_commit(repo, 'chore: change workspace dependencies',
                       files=resolver_manifests(ecosystem, reversed_chain=True), env=env)
        for name in names:
            fixture_commit(repo, 'fix: next ' + name + ' correction',
                           files={name + '/content': 'next correction'}, env=env)
        before = refs(repo, env=env)
        policy_success(cli('bump', '--auto'))
        order = [r['argv'][0] for r in read()[offset:]]
        assert len(order) == len(names) and set(order) == set(names), order
        assert order.index('alpha') < order.index('beta') < order.index('gamma'), order
        added_release_refs(repo, env, before,
                           {'alpha-1.4.4', 'beta-2.1.7', 'gamma-2.1.7',
                            'independent-2.1.7', '4.2.5'})


def test_coordinated_and_selected_hook_phases_and_tag_visibility(tmp_path):
    for selected in (False, True):
        path = tmp_path / str(selected)
        command, read = phase_recorder(path / 'observer')
        repo, env, cli = coordinated_repo(path / 'fixture', phase_config(command))
        coordinated_changes(repo, env)
        old_tags = {name for name in refs(repo, env=env) if name.startswith('refs/tags/')}
        selection = ('--package', 'alpha') if selected else ()
        policy_success(cli('bump', '--auto', *selection))
        events = read()
        if selected:
            assert [e['argv'] for e in events] == [
                ['package-pre', 'alpha', '1.4.2', '1.5.0'],
                ['package-post', 'alpha', '1.4.2', '1.5.0']]
            assert set(events[0]['tags']) == old_tags
            assert set(events[1]['tags']) == old_tags | {'refs/tags/alpha-1.5.0'}
        else:
            assert len(events) == 6
            assert events[0]['argv'] == ['global-pre', '4.2.3', '4.3.0']
            assert events[-1]['argv'] == ['global-post', '4.2.3', '4.3.0']
            expected_context = {'alpha': ['1.4.2', '1.5.0'], 'beta': ['2.1.5', '2.1.6']}
            for phase, group in (('package-pre', events[1:3]), ('package-post', events[3:5])):
                assert {e['argv'][1] for e in group} == {'alpha', 'beta'}
                for e in group:
                    assert e['argv'] == [phase, e['argv'][1], *expected_context[e['argv'][1]]]
            new_tags = old_tags | {'refs/tags/' + tag for tag in ('alpha-1.5.0', 'beta-2.1.6', '4.3.0')}
            for event in events[:3]:
                assert set(event['tags']) == old_tags
            for event in events[3:]:
                assert set(event['tags']) == new_tags


def test_dry_runs_report_all_targets_without_release_effects(tmp_path):
    for selected in (False, True):
        path = tmp_path / str(selected)
        command, read = hook_observer(path / 'observer')
        repo, env, cli = coordinated_repo(path / 'fixture',
            hook_lists(pre_bump_hooks=[command('global')], pre_package_bump_hooks=[command('{{package}}')]))
        coordinated_changes(repo, env)
        selection = ('--package', 'alpha') if selected else ()
        expected = {'alpha-1.5.0'} if selected else {'alpha-1.5.0', 'beta-2.1.6', '4.3.0'}
        before = snapshot(repo, env=env)
        coordinated_targets(cli, expected, '--auto', *selection)
        assert snapshot(repo, env=env) == before
        assert read() == []
        old_refs = refs(repo, env=env)
        policy_success(cli('bump', '--auto', *selection))
        added_release_refs(repo, env, old_refs, expected)
        if selected:
            assert [r['argv'] for r in read()] == [['alpha']]
        else:
            assert {tuple(r['argv']) for r in read()} == {('global',), ('alpha',), ('beta',)}


def test_monorepo_cleanliness_branch_checks_and_dirty_permission(tmp_path):
    for selected in (False, True):
        for mode in ('clean', 'dirty', 'permitted', 'branch-refused', 'branch-allowed'):
            config = 'branch_whitelist = ["release-*"]\n' if mode.startswith('branch-') else ''
            repo, env, cli = coordinated_repo(tmp_path / f'{selected}-{mode}', config)
            coordinated_changes(repo, env)
            selection = ('--package', 'alpha') if selected else ()
            flags = ('--skip-untracked',) if mode == 'permitted' else ()
            if mode in ('dirty', 'permitted'):
                write_file(repo / 'untracked', 'pending')
            if mode.startswith('branch-'):
                git(repo, 'checkout', '-B', 'release-next' if mode == 'branch-allowed' else 'topic', env=env)
            before = snapshot(repo, env=env)
            old_refs = refs(repo, env=env)
            result = cli('bump', '--auto', *selection, *flags)
            if mode in ('dirty', 'branch-refused'):
                policy_refusal(result)
                assert snapshot(repo, env=env) == before
            else:
                policy_success(result)
                expected = {'alpha-1.5.0'} if selected else {'alpha-1.5.0', 'beta-2.1.6', '4.3.0'}
                added_release_refs(repo, env, old_refs, expected)
                if mode == 'permitted':
                    assert 'Untracked files :' in result.stderr.splitlines(), result.diagnostics()


def test_prerelease_build_and_ci_marker_precedence(tmp_path):
    for selected in (False, True):
        for mode, flags, marker in (
            ('inactive', (), ''),
            ('default', ('--skip-ci',), ' [skip ci]'),
            ('configured', ('--skip-ci',), ' [configured pause]'),
            ('override', ('--skip-ci-override', '[invocation pause]'), ' [invocation pause]'),
            ('both', ('--skip-ci', '--skip-ci-override', '[invocation pause]'), ' [invocation pause]')):
            repo, env, cli = coordinated_repo(tmp_path / f'{selected}-{mode}',
                '' if mode == 'default' else 'skip_ci = "[configured pause]"\n')
            coordinated_changes(repo, env)
            selection = ('--package', 'alpha') if selected else ()
            old_refs = refs(repo, env=env)
            policy_success(cli('bump', '--auto', *selection, '--pre', 'rc.2', '--build', 'release.7', *flags))
            suffix = '-rc.2+release.7'
            expected = {'alpha-1.5.0' + suffix} if selected else {tag + suffix for tag in ('alpha-1.5.0', 'beta-2.1.6', '4.3.0')}
            added_release_refs(repo, env, old_refs, expected)
            tag = ('alpha-1.5.0' if selected else '4.3.0') + suffix
            assert commit_object(repo, env=env)['message'].decode().splitlines()[0] == 'chore(version): ' + tag + marker


def test_disabling_release_commit_preserves_head_but_releases(tmp_path):
    for selected in (False, True):
        for configured in (False, True):
            repo, env, cli = coordinated_repo(tmp_path / f'{selected}-{configured}',
                'disable_bump_commit = true\n' if configured else '')
            coordinated_changes(repo, env)
            previous, old_refs = head(repo, env=env), refs(repo, env=env)
            selection = ('--package', 'alpha') if selected else ()
            flags = () if configured else ('--disable-bump-commit',)
            policy_success(cli('bump', '--auto', *selection, *flags))
            expected = {'alpha-1.5.0'} if selected else {'alpha-1.5.0', 'beta-2.1.6', '4.3.0'}
            added_release_refs(repo, env, old_refs, expected, previous=previous, committed=False)
            paths = ['alpha/CHANGELOG.md'] if selected else ['alpha/CHANGELOG.md', 'beta/CHANGELOG.md', 'CHANGELOG.md']
            for path in paths:
                assert (repo / path).read_text() != F15_PRIOR
                assert blob(repo, 'HEAD:' + path, env=env) == F15_PRIOR.encode()
            assert git(repo, 'status', '--porcelain', env=env).stdout.strip()
