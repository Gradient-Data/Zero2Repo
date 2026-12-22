# feature: F12
"""Acceptance of release version planning through vel bump."""
from _helpers import fixture_commit, fixture_tag, git, snapshot, write_file
from F01_helpers import policy_success, policy_refusal
from F12_helpers import (planning_repo, planning_change, planned_target,
                         no_release, unchanged_plan)


def test_explicit_selectors_and_metadata_resets(tmp_path):
    repo, env, cli = planning_repo(tmp_path, base='2.4.7+old.9')
    for args, expected in [
        (('--major',), '3.0.0'), (('--minor',), '2.5.0'),
        (('--patch',), '2.4.8'), (('--version', '5.6.9'), '5.6.9'),
        (('--minor', '--pre', 'rc.2', '--build', 'linux.004'),
         '2.5.0-rc.2+linux.004'),
    ]:
        planned_target(cli, expected, *args)
    # A prerelease is not a stable base, but its core may be retained.
    fixture_tag(repo, '3.0.0-rc.4+old.8', env=env)
    planned_target(cli, '3.0.0', '--major')


def test_semver_input_validation_on_changing_plans(tmp_path):
    repo, env, cli = planning_repo(tmp_path)
    for version in ('3.1.2-rc.1+build.001', '8.0.0-x-y.z+sha-9'):
        planned_target(cli, version, '--version', version)
    for version in ('3.1', '03.1.2', '3.1.2-01', '3.1.2+a_b'):
        policy_refusal(cli('bump', '--version', version, '--dry-run'))
    for option, value in (('--pre', '01'), ('--pre', 'rc..1'),
                          ('--build', 'bad_build'), ('--build', 'a..b')):
        policy_refusal(cli('bump', '--minor', option, value, '--dry-run'))
    planned_target(cli, '2.5.0-rc.1+build.001', '--minor', '--pre', 'rc.1',
                   '--build', 'build.001')


def test_automatic_bases_history_and_package_domains(tmp_path):
    for package in (False, True):
        repo, env, cli = planning_repo(tmp_path / str(package), base=None,
                                      package=package,
                                      config='scopes = ["ok"]\n')
        planning_change(repo, env, 'fix(ok): initial correction', package=package)
        planned_target(cli, ('engine-' if package else '') + '0.0.1',
                       '--auto', package=package)
        prefix = 'engine-' if package else ''
        fixture_tag(repo, prefix + '1.10.0', env=env)
        planning_change(repo, env, 'feat!: already released', package=package)
        fixture_tag(repo, prefix + '2.4.7', env=env)
        planning_change(repo, env, 'chore: later low tag', package=package)
        fixture_tag(repo, prefix + '1.99.0', env=env)
        if package:
            fixture_tag(repo, '90.0.0', env=env)
        planning_change(repo, env, 'fix(ok): relevant correction', package=package)
        planning_change(repo, env, 'not conventional', package=package)
        planning_change(repo, env, 'feat(forbidden)!: rejected policy', package=package)
        planned_target(cli, prefix + '2.4.8', '--auto', package=package)


def test_automatic_significance_and_custom_types(tmp_path):
    config = ('[commit_types]\nupgrade = { changelog_title = "Upgrades", bump_minor = true }\n'
              'repair = { changelog_title = "Repairs", bump_patch = true }\n'
              'perf = { changelog_title = "Performance", bump_minor = true }\n')
    repo, env, cli = planning_repo(tmp_path, config=config)
    for message, target in [
        ('repair: correct a value', '2.4.8'),
        ('docs: explain', '2.4.8'), ('upgrade: add capability', '2.5.0'),
        ('fix: another correction', '2.5.0'), ('chore!: incompatible change', '3.0.0'),
        ('feat: later smaller significance', '3.0.0'),
    ]:
        planning_change(repo, env, message)
        planned_target(cli, target, '--auto')
    # Default feat/fix and a configured built-in type, in independent histories.
    for index, (message, target) in enumerate([
        ('fix: repair', '2.4.8'), ('feat: feature', '2.5.0'),
        ('perf: improve', '2.5.0')]):
        r, e, c = planning_repo(tmp_path / str(index), config=config)
        planning_change(r, e, message)
        planned_target(c, target, '--auto')


def test_major_zero_breaking_changes_use_type_significance(tmp_path):
    for index, (message, target) in enumerate([
        ('feat!: redesign', '0.5.0'), ('fix!: alter repair', '0.4.8'),
        ('docs!: remove obsolete contract', None),
    ]):
        repo, env, cli = planning_repo(tmp_path / str(index), base='0.4.7')
        planning_change(repo, env, message)
        if target is None:
            no_release(cli('bump', '--auto', '--dry-run'))
        else:
            planned_target(cli, target, '--auto')


def test_nonincrementing_history_and_absent_accepted_history(tmp_path):
    for package in (False, True):
        path = tmp_path / str(package)
        repo, env, cli = planning_repo(path, package=package, hooks=True)
        select = ('--package', 'engine') if package else ()
        # A real changing baseline shows this entry is operational.
        planned_target(cli, ('engine-' if package else '') + '2.4.8',
                       '--patch', package=package)
        # At the stable tag itself the tagged chore is included in planning.
        no_release(cli('bump', *select, '--auto', '--dry-run'), package=package)
        planning_change(repo, env, 'invalid history', package=package)
        policy_refusal(cli('bump', *select, '--auto', '--dry-run'))
        for typ in ('docs', 'chore', 'perf', 'refactor', 'style', 'test', 'build', 'ci', 'revert'):
            planning_change(repo, env, typ + ': maintenance', package=package)
        before = snapshot(repo, env=env)
        no_release(cli('bump', *select, '--auto'), package=package)
        assert snapshot(repo, env=env) == before
        assert not (path / 'hooks-ran').exists()


def test_exact_default_and_configured_prereleases(tmp_path):
    repo, env, cli = planning_repo(tmp_path / 'default')
    planned_target(cli, '2.5.0-beta.7', '--minor', '--pre', 'beta.7')
    planned_target(cli, '2.5.0-alpha.1', '--minor', '--pre')
    repo, env, cli = planning_repo(tmp_path / 'configured', config='pre = "preview.*.end"\n')
    planned_target(cli, '2.5.0-preview.1.end', '--minor', '--pre')
    planned_target(cli, '2.5.0-rc.1', '--minor', '--pre', 'rc.*')
    planned_target(cli, '2.5.0-final-check', '--minor', '--pre', 'final-check')


def test_prerelease_sequence_matching_and_greatest_reachable(tmp_path):
    scenarios = [
        ([], 'alpha.*', '--minor', '2.5.0-alpha.1'),
        (['2.5.0-alpha.11', '2.5.0-alpha.2'], 'alpha.*', '--minor', '2.5.0-alpha.12'),
        (['2.5.0-0.end'], '*.end', '--minor', '2.5.0-1.end'),
        (['2.5.0-r18446744073709551614z'], 'r*z', '--minor', '2.5.0-r18446744073709551615z'),
        (['2.5.0-alpha.7.wrong'], 'alpha.*.end', '--minor', '2.5.0-alpha.1.end'),
        (['2.5.0-wrong.7.end'], 'alpha.*.end', '--minor', '2.5.0-alpha.1.end'),
        (['2.5.0-alpha.preview.end'], 'alpha.*.end', '--minor', '2.5.0-alpha.1.end'),
        (['2.5.0-alpha.7'], 'beta.*', '--minor', '2.5.0-beta.1'),
        (['2.5.0-alpha.7'], 'alpha.*', '--major', '3.0.0-alpha.1'),
    ]
    for index, (tags, pattern, selector, target) in enumerate(scenarios):
        repo, env, cli = planning_repo(tmp_path / str(index))
        for tag in tags:
            planning_change(repo, env, 'chore: preview snapshot ' + tag)
            fixture_tag(repo, tag, env=env)
        # A greater but unreachable preview must not drive the sequence.
        git(repo, 'checkout', '-b', 'unmerged', env=env)
        planning_change(repo, env, 'chore: unrelated preview')
        fixture_tag(repo, '99.0.0-alpha.99', env=env)
        git(repo, 'checkout', 'main', env=env)
        planned_target(cli, target, selector, '--pre', pattern)


def test_invalid_prerelease_patterns_and_generated_labels(tmp_path):
    for index, pattern in enumerate(('alpha', 'alpha.**', 'alpha.*.*', 'bad_*.1', '*.')):
        repo, env, cli = planning_repo(tmp_path / str(index),
                                      config='pre = "' + pattern + '"\n')
        # Exact invocation labels do not use the configured sequence grammar.
        planned_target(cli, '2.5.0-exact', '--minor', '--pre', 'exact')
        policy_refusal(cli('bump', '--minor', '--pre', '--dry-run'))
    repo, env, cli = planning_repo(tmp_path / 'invocation')
    planned_target(cli, '2.5.0-alpha', '--minor', '--pre', 'alpha')
    for pattern in ('alpha.**', 'alpha.*.*', 'bad_*.1', '*.'): 
        policy_refusal(cli('bump', '--minor', '--pre', pattern, '--dry-run'))


def test_later_prerelease_core_retention_and_finalization(tmp_path):
    repo, env, cli = planning_repo(tmp_path)
    planning_change(repo, env, 'docs: pending documentation')
    fixture_tag(repo, '4.2.0-rc.8', env=env)
    for selector in (('--auto',), ('--patch',), ('--version', '1.0.0')):
        planned_target(cli, '4.2.0', *selector)
        planned_target(cli, '4.2.0-rc.9', *selector, '--pre', 'rc.*')
    planned_target(cli, '4.2.0-beta.1', '--auto', '--pre', 'beta.*')


def test_stable_version_regression_refused(tmp_path):
    repo, env, cli = planning_repo(tmp_path)
    planned_target(cli, '2.4.8', '--patch')
    before = snapshot(repo, env=env)
    result = cli('bump', '--version', '2.3.99', '--dry-run')
    policy_refusal(result)
    # This stable diagnostic label classifies regression, without its prose.
    assert any(line == 'Error: SemVer Error:' for line in result.stderr.splitlines()), result.diagnostics()
    assert snapshot(repo, env=env) == before


def test_dry_run_preserves_state_and_enforces_safety(tmp_path):
    for mode in ('preview', 'execute'):
        path = tmp_path / mode
        repo, env, cli = planning_repo(path, hooks=True)
        planning_change(repo, env, 'feat: useful addition')
        before = snapshot(repo, env=env)
        if mode == 'preview':
            unchanged_plan(repo, env, cli, '2.5.0', '--auto')
            assert not (path / 'hooks-ran').exists()
        else:
            policy_success(cli('bump', '--auto'))
            after = snapshot(repo, env=env)
            assert after['head'] != before['head']
            assert 'refs/tags/2.5.0' in after['refs']
            assert (repo / 'CHANGELOG.md').is_file()
            assert (path / 'hooks-ran').read_text() == 'hookhook'
    repo, env, cli = planning_repo(tmp_path / 'safety')
    planned_target(cli, '2.4.8', '--patch')
    write_file(repo / 'payload', 'dirty tracked content')
    policy_refusal(cli('bump', '--patch', '--dry-run'))
    git(repo, 'checkout', '--', 'payload', env=env)
    planned_target(cli, '2.4.8', '--patch')
    repo, env, cli = planning_repo(tmp_path / 'branch', config='branch_whitelist = ["release*"]\n')
    policy_refusal(cli('bump', '--patch', '--dry-run'))
    git(repo, 'checkout', '-b', 'release-next', env=env)
    planned_target(cli, '2.4.8', '--patch')


def test_equal_stable_target_skips_all_release_actions(tmp_path):
    for package in (False, True):
        for changing in (False, True):
            path = tmp_path / f'{package}-{changing}'
            repo, env, cli = planning_repo(path, package=package, hooks=True)
            planning_change(repo, env, 'fix: pending correction', package=package)
            select = ('--package', 'engine') if package else ()
            before = snapshot(repo, env=env)
            result = cli('bump', *select, '--version', '2.4.8' if changing else '2.4.7')
            if changing:
                policy_success(result)
                after = snapshot(repo, env=env)
                assert after['head'] != before['head']
                assert 'refs/tags/' + ('engine-' if package else '') + '2.4.8' in after['refs']
                assert (path / 'hooks-ran').read_text() == 'hookhook'
                assert (repo / ('ENGINE_CHANGELOG.md' if package else 'CHANGELOG.md')).is_file()
            else:
                no_release(result, package=package)
                assert snapshot(repo, env=env) == before
                assert not (path / 'hooks-ran').exists()
