# feature: F11
"""Caller-framed financial report observations."""
from _helpers import read_csv, independent_quantity
from F01_helpers import f01_run, f01_success, f01_unit_number

F11_FORMATS = 'commodity USD\n    format 1.00 USD\ncommodity EUR\n    format 1.00 EUR\n'


def f11_accounts(ws, journal, options=(), selection='Assets', cleared=False):
    fields = ('%(account)|"%(get_at(display_total, 0))"|"%(get_at(display_total, 1))"|'
              '%(latest_cleared ? format_date(latest_cleared, "%Y-%m-%d") : "")'
              if cleared else '%(account)|"%(display_total)"')
    template = fields + r'\n%/GRAND|"%(display_total)"\n%/'
    result = f01_run(ws, ['cleared' if cleared else 'balance', selection,
                         '--format', template, *options], F11_FORMATS + journal)
    rows = read_csv(f01_success(result), delimiter='|')
    width = 4 if cleared else 2
    assert all(len(row) == (2 if row[0] == 'GRAND' else width) for row in rows), rows
    assert len({r[0] for r in rows}) == len(rows), rows
    return {r[0]: r[1:] for r in rows}


def f11_units(text):
    if text == '0':
        return {}
    result = {}
    for line in text.splitlines():
        # The journal declares suffix USD/EUR rendering; no free-text scraping.
        unit = line.rsplit(' ', 1)[-1]
        assert unit in ('USD', 'EUR') and unit not in result, text
        result[unit] = f01_unit_number(line, unit)
    return result


def f11_balances(rows):
    return {name: f11_units(fields[0]) for name, fields in rows.items()}
