# feature: F08
"""Numeric comparisons for the public query API."""
import math
from F07_helpers import expression_values, expected_values


def analysis_values(server, expression, at, *rows):
    """Check complete membership, labels and numeric values, including NaN."""
    got = expression_values(server, expression, at=at)
    want = expected_values(*rows)
    assert got.keys() == want.keys(), (expression, got, want)
    for labels, value in want.items():
        actual = got[labels]
        assert (math.isnan(actual) if math.isnan(value) else
                actual == value if math.isinf(value) else
                math.isclose(actual, value, rel_tol=1e-9, abs_tol=1e-9)), (expression, labels, actual, value)
