# feature: F18
"""CSV conversion and independent native-journal observations."""
import re
from _helpers import write_input, independent_quantity
from F03_helpers import f03_run
from F01_helpers import f01_success
from F06_helpers import f06_xml, f06_postings


def f18_convert(ws, csv, options=(), journal=''):
    source = write_input(ws.root / 'records.csv', csv)
    history = write_input(ws.root / 'history.virela', journal)
    return f03_run(ws, ['-f', history, *options, 'convert', source])


def f18_native(text):
    """Parse the reached native header, tag, and posting grammar directly."""
    records = []
    for line in text.splitlines():
        if not line.strip():
            continue
        if not line[0].isspace():
            m = re.fullmatch(r'(\d{4}/\d{2}/\d{2})(?:=(\d{4}/\d{2}/\d{2}))?\s+([*!])?\s*(?:\(([^)]*)\)\s*)?([^;]*?)(?:\s*;(.*))?', line)
            assert m, line
            day, posted, state, code, payee, note = m.groups()
            records.append(dict(date=day, posted=posted, state=state, code=code,
                                payee=payee.strip(), note=(note or '').strip(), tags={}, posts=[]))
        elif line.lstrip().startswith(';'):
            m = re.fullmatch(r'\s*;\s*([^:]+):\s?(.*)', line)
            assert m, line
            records[-1]['tags'][m[1]] = m[2]
        else:
            parts = re.split(r'\s{2,}', line.strip(), maxsplit=1)
            records[-1]['posts'].append((parts[0], parts[1] if len(parts) == 2 else ''))
    return records


def f18_amount(text):
    m = re.fullmatch(r'([+-]?[0-9]+(?:\.[0-9]+)?)\s+([A-Za-z]+)', text)
    assert m, text
    return m[2], independent_quantity(m[1])


def f18_records(ws, csv, options=(), journal=''):
    result = f18_convert(ws, csv, options, journal)
    output = f01_success(result)
    records = f18_native(output)
    for record in records:
        f18_resolve_amount(record)
    return records, output


def f18_resolve_amount(record):
    """Resolve the one optional native amount from independent balance rules.

    Read actual exported quantities/costs, never product reread totals. Preserve
    raw output for the separate syntax, metadata and accounting reread controls.
    """
    blanks = [i for i, (_, value) in enumerate(record['posts']) if not value or value.startswith('= ')]
    assert len(blanks) <= 1, record
    if not blanks:
        return
    from collections import defaultdict
    totals = defaultdict(int)
    for _, value in record['posts']:
        if not value or value.startswith('= '):
            continue
        amount_cost = value.split(' = ', 1)[0].split(' @@ ')
        unit, quantity = f18_amount(amount_cost[0])
        if len(amount_cost) == 2:
            unit, cost = f18_amount(amount_cost[1])
            quantity = abs(cost) * (-1 if quantity < 0 else 1)
        else:
            assert len(amount_cost) == 1, value
        totals[unit] += quantity
    nonzero = [(unit, -quantity) for unit, quantity in totals.items() if quantity]
    assert len(nonzero) <= 1 and totals, record
    unit, quantity = nonzero[0] if nonzero else (next(iter(totals)), 0)
    from decimal import Decimal
    decimal = Decimal(quantity.numerator) / Decimal(quantity.denominator) if hasattr(quantity, 'numerator') else Decimal(quantity)
    # These finite-decimal fixtures have exactly representable inferred amounts.
    assert independent_quantity(decimal) == quantity
    index = blanks[0]
    account, original = record['posts'][index]
    suffix = ' ' + original if original.startswith('= ') else ''
    record['posts'][index] = (account, f'{decimal:f} {unit}' + suffix)


def f18_balanced(ws, output, expected):
    # Independent native assertions belong to callers; re-reading additionally
    # checks the generated transactions really are usable accounting input.
    from collections import Counter
    root = f06_xml(ws, output)
    assert Counter(f06_postings(root)) == Counter(expected)
    posts = root.findall('transactions/transaction/postings/posting')
    assert posts and all(p.get('state') == 'cleared' for p in posts)
