# feature: F09
"""Conventional history display and category search through vel log."""
from _helpers import CLI, fixture_commit, git, head, refs
from F01_helpers import policy_refusal
from F09_helpers import search_history, log_records


def test_log_metadata_diagnostics_and_read_only_history(tmp_path):
    repo, env, cli, valid, invalid = search_history(tmp_path)
    git(repo, 'checkout', '-b', 'topic', env=env)
    side = fixture_commit(repo, 'fix: side change', files={'side': 'topic'}, env=env)
    valid[side] = ('fix', 'none', 'Fixture Author', False, 'side change')
    git(repo, 'checkout', 'main', env=env)
    trunk = fixture_commit(repo, 'docs: trunk change', files={'trunk': 'main'}, env=env)
    valid[trunk] = ('docs', 'none', 'Fixture Author', False, 'trunk change')
    git(repo, 'merge', '--no-ff', '-m', "Merge branch 'topic'", 'topic', env=env)
    before = (head(repo, env=env), refs(repo, env=env))
    assert log_records(cli('log'), repo, env) == (valid, invalid)
    assert (head(repo, env=env), refs(repo, env=env)) == before


def test_valid_entry_category_alternatives_and_conjunction(tmp_path):
    repo, env, cli, valid, invalid = search_history(tmp_path)
    assert log_records(cli('log'), repo, env) == (valid, invalid)
    selections = [(['--type', 'feat', '--type', 'fix'], {'types': {'feat', 'fix'}}),
                  (['--author', 'Alice', '--author', 'Bob'], {'authors': {'Alice', 'Bob'}}),
                  (['--scope', 'api', '--scope', 'cli'], {'scopes': {'api', 'cli'}}),
                  (['--breaking-change'], {'breaking': True}),
                  (['--type', 'feat', '--type', 'fix', '--author', 'Alice', '--author', 'Cara',
                    '--scope', 'api', '--scope', 'cli', '--breaking-change'],
                   {'types': {'feat', 'fix'}, 'authors': {'Alice', 'Cara'},
                    'scopes': {'api', 'cli'}, 'breaking': True})]
    for flags, selection in selections:
        expected = {oid: row for oid, row in valid.items()
                    if ('types' not in selection or row[0] in selection['types'])
                    and ('scopes' not in selection or row[1] in selection['scopes'])
                    and ('authors' not in selection or row[2] in selection['authors'])
                    and (not selection.get('breaking') or row[3])}
        good, bad = log_records(cli('log', *flags), repo, env)
        assert good == expected, flags
        expected_bad = {oid: row for oid, row in invalid.items()
                        if 'authors' not in selection or row[0] in selection['authors']}
        assert bad == expected_bad, flags


def test_invalid_entries_author_and_explicit_omission(tmp_path):
    repo, env, cli, valid, invalid = search_history(tmp_path)
    assert log_records(cli('log'), repo, env) == (valid, invalid)
    for flags in (['--type', 'feat'], ['--scope', 'api'], ['--breaking-change']):
        good, bad = log_records(cli('log', *flags), repo, env)
        assert good  # The valid path remains live alongside diagnostic entries.
        assert bad == invalid
    good, bad = log_records(cli('log', '--author', 'Alice'), repo, env)
    assert good == {oid: row for oid, row in valid.items() if row[2] == 'Alice'}
    assert bad == {oid: row for oid, row in invalid.items() if row[0] == 'Alice'}
    assert log_records(cli('log', '--no-error'), repo, env) == (valid, {})


def test_log_missing_repository_failure(tmp_path):
    repo, env, cli, valid, invalid = search_history(tmp_path)
    assert log_records(cli('log'), repo, env) == (valid, invalid)
    outside = tmp_path / 'outside'
    outside.mkdir()
    result = CLI(cli.launcher, cwd=outside, env=env)('log')
    policy_refusal(result)
