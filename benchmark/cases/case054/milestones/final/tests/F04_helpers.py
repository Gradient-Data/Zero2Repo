# feature: F04
"""Expression observations, reusing the earlier CLI and record readers."""
import re
from F01_helpers import f01_run, f01_success, f01_fields
from F02_helpers import f02_refusal


def f04_rows(ws, journal, fields, options=(), selection='Assets'):
    template = '|'.join('%(' + field + ')' for field in fields) + r'\n'
    return f01_fields(f01_success(f01_run(ws, ['register', *([selection] if selection else []),
        '--format', template, *options], journal)), len(fields))


def f04_failure(result, expression, *, posting_context=False):
    f02_refusal(result)
    # A register command can fail while reading its journal, before it handles
    # any posting. Callers select posting context only for evaluation failures.
    if posting_context:
        assert any(line.startswith('While handling posting from ') and line.endswith(':')
                   for line in result.stderr.splitlines()), result.stderr
    # The diagnostic must identify the input calculation. Check its meaningful
    # names and literal contents without pinning whitespace, quoting style or
    # serializer-added grouping. Refusal itself is read from status and Error:.
    fragments = re.findall(r'[A-Za-z_0-9]+', expression)
    assert fragments, expression
    for fragment in fragments:
        assert re.search(r'(?<![A-Za-z_0-9])' + re.escape(fragment) +
                         r'(?![A-Za-z_0-9])', result.stderr), (expression, result.stderr)


def f04_equal(actual, expected, quantity_columns):
    """Compare selected decimal fields exactly by value; preserve all text fields.

    The caller supplies numeric columns from the template's expressions, never
    from guessing what the returned text looks like. Decimal padding is not a
    fixed quantity property in the eval and --format shell.
    """
    from _helpers import quantity_records
    return quantity_records(actual, quantity_columns) == quantity_records(expected, quantity_columns)
