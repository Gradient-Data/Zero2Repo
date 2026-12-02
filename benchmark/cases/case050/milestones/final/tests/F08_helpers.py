# feature: F08
"""Builtin-expression observations using the existing public API transports."""
import base64
import json
import re
from fractions import Fraction

from F02_helpers import (
    assert_constraint_value, inspect_constraints,
)
from F04_helpers import inspect_reference


def builtin_source(imports, expression):
    return '\n'.join('import ' + json.dumps(name) for name in imports) + '\nresult: ' + expression


def builtin_value(driver, imports, expression, expected):
    observed = inspect_constraints(driver, builtin_source(imports, expression), path="result")
    assert_constraint_value(observed, expected)


def builtin_failure(driver, imports, expression):
    observed = inspect_constraints(driver, builtin_source(imports, expression), path="result")
    for carrier in ("concrete", "marshal_error"):
        assert observed[carrier] is not None, observed
        assert ["result"] in observed[carrier]["paths"], observed


def builtin_bytes(driver, imports, expression, expected):
    observed = inspect_reference(driver, builtin_source(imports, expression), path="result", kind="bytes")
    assert observed["failed"] is False, observed
    assert observed["read_failed"] is False, observed
    assert base64.b64decode(observed["value"], validate=True) == expected, observed


def velnora_bytes(data):
    return "'" + ''.join('\\x%02x' % byte for byte in data) + "'"


def duration_nanoseconds(text):
    """Read duration meaning independently, allowing equivalent unit spellings."""
    assert isinstance(text, str), text
    sign = -1 if text.startswith('-') else 1
    unsigned = text[1:] if text.startswith(('-', '+')) else text
    if unsigned == '0':
        return 0
    units = {'h': 3600 * 10**9, 'm': 60 * 10**9, 's': 10**9,
             'ms': 10**6, 'us': 1000, 'µs': 1000, 'μs': 1000, 'ns': 1}
    token = re.compile(r'([0-9]+(?:\.[0-9]*)?|\.[0-9]+)(ns|us|µs|μs|ms|s|m|h)')
    position = 0
    total = Fraction(0)
    while position < len(unsigned):
        match = token.match(unsigned, position)
        assert match is not None, text
        total += Fraction(match[1]) * units[match[2]]
        position = match.end()
    assert position > 0, text
    return sign * total
