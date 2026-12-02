# feature: F14
"""Framed grouped-report observations through the CLI."""
from _helpers import independent_quantity
from F01_helpers import f01_run, f01_success, f01_fields

F14_ACTIVITY = ''.join(
    f'{day} {payee}\n    Expenses:Food  {amount}\n    Equity:Source\n\n'
    for day, payee, amount in [('2020-01-06', 'Alpha', 10),
                               ('2020-01-07', 'Beta', 30),
                               ('2020-02-03', 'Alpha', 50),
                               ('2020-02-04', 'Beta', 70)])

F14_TEAMS = '''2020-01-01 One
    ; Team: Red
    Expenses:Food  30
    Expenses:Travel:Rail  10
    Equity:Source

2020-01-02 Two
    ; Team: Blue
    Expenses:Food  60
    Expenses:Travel:Air  100
    Equity:Source

2020-01-03 Three
    ; Team: Red
    Expenses:Travel:Air  20
    Equity:Source
'''


def f14_register(ws, journal, options=(), key='payee'):
    template = '%(' + key + r')|%(quantity(display_amount))|%(quantity(display_total))\n'
    output = f01_success(f01_run(ws, ['register', 'Expenses', '--date-format',
        '%Y-%m-%d', '--format', template, *options], journal))
    return [(key, independent_quantity(amount), independent_quantity(total))
            for key, amount, total in f01_fields(output, 3)]


def f14_groups(ws, cumulative=False):
    options = ['--group-by', 'format_date(date, "%Y-%m")', '--subtotal',
               '--group-title-format', r'GROUP|%(value)\n']
    if cumulative:
        options += ['--group-by-cumulative']
    output = f01_success(f01_run(ws, ['register', 'Expenses', *options,
        '--format', r'ROW|%(quantity(display_amount))|%(quantity(display_total))\n'],
        F14_ACTIVITY))
    groups = {}
    key = None
    for line in output.splitlines():
        if line == '':  # blank separator between explicitly headed groups
            continue
        fields = line.split('|')
        if fields[0] == 'GROUP':
            assert len(fields) == 2 and fields[1] not in groups, output
            key = fields[1]
            groups[key] = []
        else:
            assert fields[0] == 'ROW' and len(fields) == 3 and key is not None, output
            groups[key].append(tuple(independent_quantity(v) for v in fields[1:]))
    return groups
