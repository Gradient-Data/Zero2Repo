# feature: F02
from _helpers import (CLI, isolated_env, snapshot, write_file,
                      staged_and_working)
from F01_helpers import policy_repo, policy_success, policy_refusal
from F02_helpers import verification_summary


def test_message_sources_and_repository_contexts(tmp_path):
    repo, env, cli = policy_repo(tmp_path / 'inside')
    staged_and_working(repo, 'payload', 'staged bytes', 'working bytes', env=env)
    outside = tmp_path / 'outside'
    outside.mkdir()
    external = CLI(cli.launcher, cwd=outside, env=isolated_env(tmp_path / 'external-home'))
    messages = [('feat(api): supplied route', 'feat', 'api', 'supplied route'),
                ('fix: file repair', 'fix', 'none', 'file repair'),
                ('docs(guide): streamed instructions', 'docs', 'guide', 'streamed instructions')]
    for driver in (cli, external):
        message_file = write_file(driver.cwd / 'message.txt', messages[1][0])
        before = snapshot(repo, env=env)
        results = [driver('verify', messages[0][0]),
                   driver('verify', '--file', str(message_file)),
                   driver('verify', '--file', '-', input=messages[2][0])]
        for result, (_, typ, scope, description) in zip(results, messages):
            verification_summary(result, typ, scope, description)
        assert snapshot(repo, env=env) == before
    assert not (outside / '.git').exists()


def test_bodies_footers_breaking_and_comments(tmp_path):
    _, _, cli = policy_repo(tmp_path)
    # Independent Conventional Commits 1.0.0 examples, with fixture-owned descriptions.
    cases = [
        ('fix(parser): retain body\n\nA detailed explanation.\nAnother body line.',
         'fix', 'parser', 'retain body', False),
        ('docs: retain footer\n\nDocument the usage.\n\nReviewed-by: Ada\nRefs: #42',
         'docs', 'none', 'retain footer', False),
        ('feat(api)!: remove old endpoint', 'feat', 'api', 'remove old endpoint', True),
        ('fix!: replace legacy format', 'fix', 'none', 'replace legacy format', True),
        ('feat: new transport\n\nUse the replacement transport.\n\nBREAKING CHANGE: old transport removed',
         'feat', 'none', 'new transport', True),
        ('\n  \n# editor instruction\nfix(cache): trim editor text\n  # another instruction\n\n',
         'fix', 'cache', 'trim editor text', False),
    ]
    for message, typ, scope, description, breaking in cases:
        verification_summary(cli('verify', message), typ, scope, description, breaking)


def test_structure_policy_and_input_refusals(tmp_path):
    repo, _, cli = policy_repo(tmp_path, 'scopes = ["api"]\n[commit_types]\nfeat = {}\n')
    verification_summary(cli('verify', 'fix(api): working baseline'), 'fix', 'api', 'working baseline')
    for message in ('not a conventional message', 'fix missing separator',
                    'fix:', 'feat(api): disabled type', 'unlisted: unknown type',
                    'fix(other): forbidden scope'):
        policy_refusal(cli('verify', message))
    bad = write_file(repo / 'invalid-message', 'not a conventional message')
    policy_refusal(cli('verify', '--file', str(bad)))
    policy_refusal(cli('verify', '--file', '-', input='not a conventional message'))
    policy_refusal(cli('verify', '--file', str(repo / 'missing-message')))
    unreadable = write_file(repo / 'unreadable-message', 'fix(api): inaccessible')
    unreadable.chmod(0)
    try:
        policy_refusal(cli('verify', '--file', str(unreadable)))
    finally:
        unreadable.chmod(0o600)


def test_merge_ignore_choices_and_boundaries(tmp_path):
    for mode in ('default', 'configuration', 'invocation'):
        config = 'ignore_merge_commits = true\n' if mode == 'configuration' else None
        _, _, cli = policy_repo(tmp_path / mode, config)
        flags = ['--ignore-merge-commits'] if mode == 'invocation' else []
        verification_summary(cli('verify', *flags, 'fix: working merge baseline'),
                             'fix', 'none', 'working merge baseline')
        for message in ('Merge topic into main', 'Pull request #73'):
            result = cli('verify', *flags, message)
            (policy_refusal if mode == 'default' else policy_success)(result)
        for message in ('embedded Merge topic', 'Mergeish topic', 'Pull proposal #73',
                        'fixup! independent category'):
            policy_refusal(cli('verify', *flags, message))


def test_fixup_ignore_choices_and_boundaries(tmp_path):
    for mode in ('default', 'configuration', 'invocation'):
        config = 'ignore_fixup_commits = true\n' if mode == 'configuration' else None
        _, _, cli = policy_repo(tmp_path / mode, config)
        flags = ['--ignore-fixup-commits'] if mode == 'invocation' else []
        verification_summary(cli('verify', *flags, 'fix: working fixup baseline'),
                             'fix', 'none', 'working fixup baseline')
        for prefix in ('fixup!', 'squash!', 'amend!'):
            result = cli('verify', *flags, prefix + ' legacy nonconventional subject')
            (policy_refusal if mode == 'default' else policy_success)(result)
        for message in ('embedded fixup! subject', 'embedded squash! subject',
                        'embedded amend! subject', 'fixup subject', 'squash subject',
                        'amend subject', 'Merge topic into main', 'Pull request #19'):
            policy_refusal(cli('verify', *flags, message))
