# feature: F02
"""Verification-specific summary observations; policy machinery is reused."""
from _helpers import parse_records
from F01_helpers import policy_summary


def verification_summary(result, typ, scope, description, breaking=False):
    policy_summary(result, typ, scope)
    records = parse_records(
        result, channel='stderr',
        pattern=r'(?m)^(?P<breaking>BREAKING CHANGE - )?(?P<description>[^\n]+) \(not committed\) - (?P<elapsed>[^\n]+)$')
    assert len(records) == 1, result.diagnostics()
    assert records[0]['description'] == description, result.diagnostics()
    assert bool(records[0]['breaking']) == breaking, result.diagnostics()
