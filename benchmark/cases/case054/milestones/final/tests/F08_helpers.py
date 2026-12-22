# feature: F08
"""Time activity read through caller-framed register fields in base seconds."""
from _helpers import independent_quantity
from F01_helpers import f01_success, f01_fields
from F02_helpers import f02_run


def f08_rows(ws, journal, fields, options=(), now='2024-01-03'):
    result = f02_run(ws, [*options, 'register', '--base',
        '--date-format', '%Y-%m-%d', '--format',
        '|'.join('%(' + field + ')' for field in fields) + r'\n'],
        journal, now=now)
    return f01_fields(f01_success(result), len(fields))


def f08_seconds(ws, journal, options=(), now='2024-01-03'):
    return [(day, account, independent_quantity(seconds))
            for day, account, seconds in f08_rows(ws, journal,
                ['date', 'account', 'quantity(display_amount)'], options, now)]
