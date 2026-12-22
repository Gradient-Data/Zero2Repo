# feature: F10
"""Selection observations using the existing framed register reader."""
from collections import Counter
from _helpers import independent_quantity
from F04_helpers import f04_rows


def f10_records(ws, journal, options=(), fields=('payee', 'account', 'quantity(amount)'), numeric=(2,)):
    rows = f04_rows(ws, journal, fields, options=options, selection='')
    return Counter(tuple(independent_quantity(value) if i in numeric else value
                         for i, value in enumerate(row)) for row in rows)
