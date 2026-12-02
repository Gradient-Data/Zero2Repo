# feature: F08
"""Acceptance checks for selected history compliance, not traversal order."""
from _helpers import (CLI, init_repo, fixture_commit, fixture_tag, write_config,
                      git, head)
from F01_helpers import policy_repo, policy_success, policy_refusal
from F08_helpers import history_report


def test_compliance_and_violation_records(tmp_path):
    repo, env, cli = policy_repo(tmp_path, 'scopes = ["api"]\n[commit_types]\nfeat = {}\n')
    fixture_commit(repo, 'fix(api)!: replace format\n\nBREAKING CHANGE: remove legacy format',
                   allow_empty=True, env=env)
    fixture_commit(repo, 'docs: clarify usage\n\nRefs: #17', allow_empty=True, env=env)
    policy_success(cli('check'))
    expected = {}
    for number, message in enumerate(('ordinary legacy subject', 'feat(api): disabled addition',
                                      'mystery: unknown category', 'fix(other): disallowed scope')):
        author_env = dict(env, GIT_AUTHOR_NAME=f'History Author {number}')
        oid = fixture_commit(repo, message, allow_empty=True, env=author_env)
        expected[oid] = message
    history_report(cli('check'), repo, env, expected)


def test_history_boundaries_and_latest_stable_selection(tmp_path):
    repo, env = init_repo(tmp_path / 'repo', home=tmp_path / 'home')
    cli = CLI('/app/target/release/vel', cwd=repo, env=env)
    root_message = 'legacy foundation'
    root = fixture_commit(repo, root_message, allow_empty=True, env=env)
    low_message = 'legacy lower boundary'
    low = fixture_commit(repo, low_message, allow_empty=True, env=env)
    fixture_tag(repo, '2.0.0', env=env)
    clean = fixture_commit(repo, 'fix: selected compliant change', allow_empty=True, env=env)
    middle_message = 'legacy between stable tags'
    middle = fixture_commit(repo, middle_message, allow_empty=True, env=env)
    fixture_tag(repo, '1.9.0', env=env)
    upper_message = 'legacy upper boundary'
    upper = fixture_commit(repo, upper_message, allow_empty=True, env=env)
    fixture_tag(repo, '3.0.0-rc.1', env=env)
    tip_message = 'legacy tip'
    tip = fixture_commit(repo, tip_message, allow_empty=True, env=env)
    history_report(cli('check'), repo, env,
                   {root: root_message, low: low_message, middle: middle_message, upper: upper_message, tip: tip_message})
    history_report(cli('check', f'{low}..{upper}'), repo, env, {middle: middle_message, upper: upper_message})
    history_report(cli('check', f'..{middle}'), repo, env,
                   {root: root_message, low: low_message, middle: middle_message})
    history_report(cli('check', f'{upper}..'), repo, env, {tip: tip_message})
    history_report(cli('check', f'{low}..{clean}'), repo, env, {})
    latest = {middle: middle_message, upper: upper_message, tip: tip_message}
    history_report(cli('check', '--from-latest-tag'), repo, env, latest)
    write_config(repo / 'vel.toml', 'from_latest_tag = true\n')
    history_report(cli('check'), repo, env, latest)
    history_report(cli('check', f'..{middle}'), repo, env,
                   {root: root_message, low: low_message, middle: middle_message})


def test_merge_and_fixup_exclusions_are_independent(tmp_path):
    repo, env, cli = policy_repo(tmp_path)
    policy_success(cli('check'))
    base = head(repo, env=env)
    git(repo, 'checkout', '-b', 'topic', env=env)
    fixture_commit(repo, 'fix: topic work', files={'topic': 'side'}, env=env)
    git(repo, 'checkout', 'main', env=env)
    fixture_commit(repo, 'docs: main work', files={'main': 'trunk'}, env=env)
    # An actual merge whose summary does not look like a generated merge message.
    git(repo, 'merge', '--no-ff', '-m', 'integration of topic', 'topic', env=env)
    merge = head(repo, env=env)
    assert len(git(repo, 'show', '-s', '--format=%P', merge, env=env).stdout.split()) == 2
    expected = {merge: 'integration of topic'}
    fixups = {}
    for prefix in ('fixup!', 'squash!', 'amend!'):
        message = prefix + ' legacy adjustment'
        fixups[fixture_commit(repo, message, allow_empty=True, env=env)] = message
    lookalikes = {}
    for message in ('Merge topic without parents', 'embedded fixup! adjustment', 'squash adjustment'):
        lookalikes[fixture_commit(repo, message, allow_empty=True, env=env)] = message
    expected.update(fixups)
    expected.update(lookalikes)
    history_report(cli('check'), repo, env, expected)
    for mode in ('invocation', 'configuration'):
        for merges, fixes in ((True, False), (False, True), (True, True)):
            config = (f'ignore_merge_commits = {str(merges).lower()}\n'
                      f'ignore_fixup_commits = {str(fixes).lower()}\n') if mode == 'configuration' else ''
            write_config(repo / 'vel.toml', config)
            flags = []
            if mode == 'invocation':
                flags += ['--ignore-merge-commits'] if merges else []
                flags += ['--ignore-fixup-commits'] if fixes else []
            wanted = dict(lookalikes)
            if not merges:
                wanted[merge] = expected[merge]
            if not fixes:
                wanted.update(fixups)
            history_report(cli('check', *flags), repo, env, wanted)
    # Positive success arms: each exclusion actually permits an otherwise invalid history.
    write_config(repo / 'vel.toml', '')
    policy_success(cli('check', '--ignore-merge-commits', f'{base}..{merge}'))
    last_fixup = next(reversed(fixups))
    policy_success(cli('check', '--ignore-fixup-commits', f'{merge}..{last_fixup}'))


def test_invalid_history_selections_are_refused(tmp_path):
    repo, env, cli = policy_repo(tmp_path)
    fixture_commit(repo, 'fix: valid tip', allow_empty=True, env=env)
    policy_success(cli('check'))
    for args in (('missing-revision..HEAD',), ('HEAD..missing-revision',),
                 ('not-a-range',), ('--from-latest-tag',),
                 ('--from-latest-tag', '..HEAD')):
        policy_refusal(cli('check', *args))
    fixture_tag(repo, '1.0.0', env=env)
    fixture_commit(repo, 'docs: after release', allow_empty=True, env=env)
    policy_success(cli('check', '--from-latest-tag'))
    policy_refusal(cli('check', '--from-latest-tag', '..HEAD'))
