# feature: F13
"""Lot observations through caller-framed balance and register fields."""
import re
from _helpers import independent_quantity
from F01_helpers import f01_success, f01_fields
from F02_helpers import f02_run
from F11_helpers import f11_accounts
from F12_helpers import f12_header


def f13_buy(day, quantity, price, *, lot_day=None, note=None, account='Assets:Stock', payee='Buy', unit='AAA'):
    annotation = f'{{{price} USD}}' + (f' [{lot_day}]' if lot_day else '') + (f' ({note})' if note else '')
    return f'{day} {payee}\n    {account}  {quantity} {unit} {annotation}\n    Assets:Cash\n\n'


def f13_sell(day, quantity, proceeds, *, annotation='', account='Assets:Stock', payee='Sell'):
    return (f'{day} {payee}\n    {account}  -{quantity} AAA {annotation} @@ {proceeds} USD\n'
            f'    Assets:Cash  {proceeds} USD\n    Income:Result\n\n')


def f13_lots(text):
    if text == '0':
        return []
    result = []
    for line in text.splitlines():
        m = re.fullmatch(r'([+-]?[0-9]+(?:\.[0-9]+)?) ([A-Z]+)(?: \{(=?)([+-]?[0-9]+(?:\.[0-9]+)?) USD\})?(?: \[([0-9]{4}/[0-9]{2}/[0-9]{2})\])?(?: \(([^()]*)\))?', line)
        assert m, line
        q, unit, fixed, price, day, note = m.groups()
        result.append((unit, independent_quantity(q), independent_quantity(price) if price else None, day, note, bool(fixed)))
    return result


def f13_holdings(ws, journal, options=(), selection='Assets:Stock'):
    rows = f11_accounts(ws, journal, [*options, '--now', '2024-06-01', '--format', r'%(account)|"%(scrub(display_total))"\n%/GRAND|"%(scrub(display_total))"\n%/'], selection)
    assert selection in rows, rows
    return f13_lots(rows[selection][0])


def f13_activity(ws, journal, options=(), selection='Assets:Stock'):
    result = f02_run(ws, ['register', selection, '--lots', '--date-format', '%Y/%m/%d',
        '--format', r'%(date)|%(payee)|%(amount)|%(cost)|%(capital_gain)\n', *options], journal)
    return [(day, payee, f13_lots(amount), f13_lots(cost), f13_lots(gain))
            for day, payee, amount, cost, gain in f01_fields(f01_success(result), 5)]
