# feature: F07
"""Version discovery through the public CLI, with independently authored tags."""
from _helpers import fixture_commit, fixture_tag, git
from F01_helpers import policy_repo, policy_refusal
from F06_helpers import attribution_repo
from F07_helpers import discovered_version


def test_semver_precedence_reachability_and_prereleases(tmp_path):
    repo, env, cli = policy_repo(tmp_path)
    # SemVer 2.0.0 numeric components: minor ten exceeds nine; the
    # more recent patch release below must not defeat that older version.
    for tag in ('1.9.0', '1.10.0', '1.2.99', 'not-a-release'):
        fixture_commit(repo, 'chore: tagged snapshot', allow_empty=True, env=env)
        # FP-07.01 selects reachable version tags, including annotated tags.
        fixture_tag(repo, tag, message='Release annotation' if tag == '1.10.0' else None,
                    env=env)
    git(repo, 'checkout', '-b', 'unmerged', env=env)
    fixture_commit(repo, 'feat: unreachable release', allow_empty=True, env=env)
    fixture_tag(repo, '99.0.0', env=env)
    git(repo, 'checkout', 'main', env=env)
    discovered_version(cli('get-version'), '1.10.0')
    # These are ordered examples from SemVer's published prerelease ordering.
    # Insert the lower numeric prerelease last to defeat chronological choice.
    for tag in ('2.0.0-beta.11', '2.0.0-beta.2'):
        fixture_commit(repo, 'chore: preview', allow_empty=True, env=env)
        fixture_tag(repo, tag, env=env)
    discovered_version(cli('get-version'), '1.10.0')
    discovered_version(cli('get-version', '--include-prereleases'), '2.0.0-beta.11')
    fixture_tag(repo, '2.0.0', env=env)
    discovered_version(cli('get-version', '--include-prereleases'), '2.0.0')
    discovered_version(cli('get-version'), '2.0.0')


def test_plain_versions_and_full_prefixed_tags(tmp_path):
    for prefix in ('', 'release-'):
        repo, env, cli = policy_repo(tmp_path / ('prefixed' if prefix else 'plain'),
                                     f'tag_prefix = "{prefix}"\n' if prefix else None)
        fixture_tag(repo, prefix + '3.4.5+build.7', env=env)
        discovered_version(cli('get-version'), '3.4.5+build.7')
        discovered_version(cli('get-version', '--tag'), prefix + '3.4.5+build.7')
        fixture_commit(repo, 'feat: preview', allow_empty=True, env=env)
        fixture_tag(repo, prefix + '4.0.0-rc.1', env=env)
        discovered_version(cli('get-version', '--include-prereleases'), '4.0.0-rc.1')
        discovered_version(cli('get-version', '--include-prereleases', '--tag'),
                           prefix + '4.0.0-rc.1')


def test_package_version_domains_are_independent(tmp_path):
    repo, env, cli, _ = attribution_repo(tmp_path, {
        'engine': {'path': 'engine'}, 'client': {'path': 'client'},
        'unreleased': {'path': 'unreleased'}})
    fixture_tag(repo, 'engine-7.2.0', env=env)
    discovered_version(cli('get-version', '--package', 'engine'), '7.2.0')
    policy_refusal(cli('get-version'))
    fixture_tag(repo, '2.3.0', env=env)
    fixture_tag(repo, 'client-9.0.0', env=env)
    discovered_version(cli('get-version'), '2.3.0')
    discovered_version(cli('get-version', '--package', 'engine'), '7.2.0')
    discovered_version(cli('get-version', '--package', 'client'), '9.0.0')
    discovered_version(cli('get-version', '--package', 'engine', '--tag'), 'engine-7.2.0')
    policy_refusal(cli('get-version', '--package', 'unreleased'))


def test_fallback_validation_and_invalid_package_selection(tmp_path):
    repo, env, cli, _ = attribution_repo(tmp_path, {'engine': {'path': 'engine'}})
    policy_refusal(cli('get-version'))
    discovered_version(cli('get-version', '--fallback', '5.6.7-rc.2+local'),
                       '5.6.7-rc.2+local')
    fixture_tag(repo, '8.0.0-alpha.1', env=env)
    discovered_version(cli('get-version', '--fallback', '5.6.7'), '5.6.7')
    discovered_version(cli('get-version', '--fallback', '5.6.7',
                           '--include-prereleases'), '8.0.0-alpha.1')
    for versioned in (False, True):
        if versioned:
            fixture_tag(repo, '1.2.3', env=env)
            discovered_version(cli('get-version', '--fallback', '5.6.7'), '1.2.3')
        for invalid in ('not-semver', '01.2.3'):
            result = cli('get-version', '--fallback', invalid)
            policy_refusal(result)
            # A diagnostic label, not a prescribed explanatory sentence.
            assert any(line.startswith('Invalid fallback: ' + invalid) for line in result.stderr.splitlines()), result.diagnostics()
    discovered_version(cli('get-version', '--package', 'engine', '--fallback', '4.5.6'), '4.5.6')
    fixture_tag(repo, 'engine-2.1.0', env=env)
    discovered_version(cli('get-version', '--package', 'engine', '--fallback', '4.5.6'), '2.1.0')
    unknown = cli('get-version', '--package', 'unknown', '--fallback', '4.5.6')
    policy_refusal(unknown)
    assert unknown.returncode == 2, unknown.diagnostics()
