# feature: F08
"""History-report observations through the existing labeled stderr records."""
import re
from _helpers import parse_records, git
from F01_helpers import policy_success, policy_refusal


def history_report(result, repo, env, expected):
    """expected maps independently created identities to their message summaries."""
    if not expected:
        policy_success(result)
        return
    policy_refusal(result)
    records = parse_records(result, channel='stderr', pattern=(
        r"(?m)^Errored commit: (?P<oid>[0-9a-f]+) <(?P<author>[^\n]*)>\n"
        r"\tCommit message: *(?P<summary>'[^\n]*')\n"
        r"\tError: *(?P<reason>[^\n]+)"))
    observed = {}
    for record in records:
        oid = git(repo, 'rev-parse', '--verify', record['oid'] + '^{commit}', env=env).stdout.strip()
        assert oid not in observed, result.diagnostics()
        author = git(repo, 'show', '-s', '--format=%an', oid, env=env).stdout.rstrip('\n')
        assert record['author'] == author, result.diagnostics()
        observed[oid] = record['summary'][1:-1]
        assert record['reason'].strip(), result.diagnostics()
    assert observed == expected, result.diagnostics()
