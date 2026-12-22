# feature: F17
"""Periodic accounting observations through caller-framed report fields."""
from datetime import date
from _helpers import independent_quantity
from F01_helpers import f01_success, f01_fields
from F02_helpers import f02_run


def f17_register(ws, journal, selection='Assets', options=()):
    result = f02_run(ws, ['register', selection, *options, '--format',
        r'%(format_date(date,"%Y-%m-%d"))|%(account)|%(quantity(amount))|%(quantity(total))\n'],
        journal, now='2020-06-15')
    return [(date.fromisoformat(d), a, independent_quantity(q), independent_quantity(t))
            for d, a, q, t in f01_fields(f01_success(result), 4)]


def f17_balance(ws, journal, selection, options=()):
    result = f02_run(ws, ['balance', selection, *options, '--flat', '--format',
        r'%(account)|%(quantity(total))\n%/%/'], journal, now='2020-06-15')
    rows = f01_fields(f01_success(result), 2)
    assert len({a for a, q in rows}) == len(rows), rows
    return {a: independent_quantity(q) for a, q in rows}


def f17_budget(ws, journal, end):
    # display_total is the budget command's (actual, negative-budget) pair.
    template = (r'%(account)|%(to_amount(get_at(display_total,0)))|%(-to_amount(get_at(display_total,1)))|'
                r'%(to_amount(get_at(display_total,0))+to_amount(get_at(display_total,1)))|'
                r'%(100*to_amount(get_at(display_total,0))/(-to_amount(get_at(display_total,1))))\n%/%/')
    result = f02_run(ws, ['budget', 'Expenses', '--flat', '-b', '2020-06-01',
        '-e', end, '--budget-format', template], journal, now='2020-06-15')
    rows = f01_fields(f01_success(result), 5)
    assert len({r[0] for r in rows}) == len(rows), rows
    return {r[0]: tuple(independent_quantity(x) for x in r[1:]) for r in rows}
