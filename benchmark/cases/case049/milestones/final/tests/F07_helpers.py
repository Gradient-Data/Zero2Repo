# feature: F07
"""Direct observations of version discovery's stdout carrier."""
from F01_helpers import policy_success


def discovered_version(result, expected):
    policy_success(result)
    assert result.stdout.splitlines() == [expected], result.diagnostics()

