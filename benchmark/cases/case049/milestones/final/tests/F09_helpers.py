# feature: F09
"""Log fixtures and direct readers of stdout record forms."""
import re
from _helpers import fixture_commit, git, parse_records
from F01_helpers import policy_repo, policy_success


def search_history(path):
    repo, env, cli = policy_repo(path)
    # type, scope, author, breaking, short description
    rows = [('feat', 'api', 'Alice', True, 'replace endpoint'),
            ('fix', 'cli', 'Bob', True, 'replace argument'),
            ('feat', 'cli', 'Cara', False, 'add command'),
            ('docs', 'api', 'Bob', False, 'explain endpoint'),
            ('fix', 'db', 'Alice', False, 'repair storage'),
            ('feat', 'api', 'Bob', False, 'add endpoint'),
            ('docs', 'db', 'Cara', True, 'replace storage guide')]
    expected = {git(repo, 'rev-parse', 'HEAD', env=env).stdout.strip():
                ('chore', 'none', 'Fixture Author', False, 'foundation')}
    for typ, scope, author, breaking, description in rows:
        message = f'{typ}({scope})' + ('!' if breaking else '') + ': ' + description
        oid = fixture_commit(repo, message, allow_empty=True,
                             env=dict(env, GIT_AUTHOR_NAME=author))
        expected[oid] = (typ, scope, author, breaking, description)
    invalid = {}
    for author, message in [('Alice', 'legacy alpha entry'), ('Bob', 'legacy beta entry')]:
        oid = fixture_commit(repo, message, allow_empty=True,
                             env=dict(env, GIT_AUTHOR_NAME=author))
        invalid[oid] = (author, message)
    return repo, env, cli, expected, invalid


def log_records(result, repo, env):
    policy_success(result)
    valid = parse_records(result, channel='stdout', pattern=(
        r'(?m)^(?P<breaking>BREAKING CHANGE - )?(?P<description>[^\n]+) '
        r'\((?P<oid>[0-9a-f]+)\) - [^\n]+\n'
        r'\tAuthor: (?P<author>[^\n]+)\n'
        r'\tType: (?P<type>[^\n]+)\n'
        r'\tScope: (?P<scope>[^\n]+)(?:\n|$)'))
    invalid = parse_records(result, channel='stdout', pattern=(
        r"(?m)^Errored commit: (?P<oid>[0-9a-f]+) <(?P<author>[^\n]*)>\n"
        r"\tCommit message: *(?P<summary>'[^\n]*')\n"
        r"\tError: *(?P<reason>[^\n]+)"))
    def identity(record):
        return git(repo, 'rev-parse', '--verify', record['oid'] + '^{commit}', env=env).stdout.strip()
    good, bad = {}, {}
    for record in valid:
        oid = identity(record)
        assert oid not in good, result.diagnostics()
        good[oid] = (record['type'], record['scope'], record['author'],
                     bool(record['breaking']), record['description'])
    for record in invalid:
        oid = identity(record)
        assert oid not in bad, result.diagnostics()
        assert record['reason'].strip(), result.diagnostics()
        bad[oid] = (record['author'], record['summary'][1:-1])
    # vel log requires Author/Type/Scope after every conventional summary.
    starts = re.findall(r'(?m)^(?:BREAKING CHANGE - )?[^\n]+ '
                        r'\([0-9a-f]+\) - [^\n]+$', result.stdout)
    assert len(starts) == len(good), result.diagnostics()
    # Every rejected-record start is also accounted for.
    assert len(re.findall(r'(?m)^Errored commit:', result.stdout)) == len(bad)
    return good, bad
