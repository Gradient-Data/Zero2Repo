# feature: F12
"""Price-history, relationship, and local quote-provider observations."""
import re
from datetime import datetime
from _helpers import independent_quantity, write_input
from F01_helpers import f01_success, f01_fields, f01_unit_number
from F02_helpers import f02_run
from F11_helpers import f11_accounts


def f12_header(*units):
    return ''.join(f'commodity {u}\n  format 1.00 {u}\n' for u in units)


def f12_holding(unit='AAA', quantity=2, account='Assets:Stock', day='2024-01-10'):
    return f'{day} Holding\n    {account}  {quantity} {unit}\n    Equity\n\n'


def f12_amounts(text):
    if text == '0':
        return {}
    result = {}
    for line in text.splitlines():
        match = re.fullmatch(r'([+-]?[0-9]+(?:\.[0-9]+)?) ([A-Z]+)', line)
        assert match and match[2] not in result, text
        result[match[2]] = f01_unit_number(line, match[2])
    return result


def f12_balance(ws, journal, options=(), selection='Assets:Stock', now='2024-05-15'):
    # f11_accounts supplies explicit account/total framing. Its ordinary clock
    # is overridden explicitly here for historical observations.
    rows = f11_accounts(ws, journal, [*options, '--now', now], selection)
    assert selection in rows, rows
    return f12_amounts(rows[selection][0])


def f12_register(ws, journal, options=(), now='2024-03-01'):
    result = f02_run(ws, ['register', 'Assets:Stock', '--date-format', '%Y-%m-%d',
        '--format', r'%(date)|%(account)|%(display_amount)|%(display_total)\n',
        *options], journal, now=now)
    return [(day, account, f12_amounts(amount), f12_amounts(total))
            for day, account, amount, total in f01_fields(f01_success(result), 4)]


def f12_prices(text, native=True):
    """Parse the native P-record grammar, or the ordinary prices record form."""
    records = []
    pattern = (r'P ([0-9]{4}/[0-9]{2}/[0-9]{2}) ([0-9]{2}:[0-9]{2}:[0-9]{2}) ([A-Z]+) ([+-]?[0-9]+(?:\.[0-9]+)?) ([A-Z]+)'
               if native else
               r'([0-9]{4}/[0-9]{2}/[0-9]{2}) ([A-Z]+) +([+-]?[0-9]+(?:\.[0-9]+)?) ([A-Z]+)')
    assert not text or text.endswith('\n'), text
    for line in text.splitlines():
        m = re.fullmatch(pattern, line)
        assert m, line
        if native:
            day, time, source, quantity, target = m.groups()
        else:
            day, source, quantity, target = m.groups()
            time = '00:00:00'
        records.append((datetime.strptime(day+' '+time, '%Y/%m/%d %H:%M:%S'),
                        source, independent_quantity(quantity), target))
    return records


def f12_history(ws, journal, options=(), command='pricedb', now='2024-05-15'):
    return f12_prices(f01_success(f02_run(ws, [command, *options], journal, now=now)),
                      native=command == 'pricedb')


def f12_graph(text):
    """Read Graphviz's undirected graph subset; resolve arbitrary node IDs."""
    lines = text.splitlines()
    assert lines[0] == 'graph G {' and lines[-1] == '}', text
    nodes, edges = {}, []
    body = '\n'.join(lines[1:-1])
    statement = re.compile(
        r'\s*(?:(\w+)\s*\[\s*label\s*=\s*"([^"\\]*)"\s*\]\s*;|'
        r'(\w+)\s*--\s*(\w+)\s*;)')
    position = 0
    while position < len(body) and not body[position:].isspace():
        match = statement.match(body, position)
        assert match, body[position:]
        if match[1] is not None:
            assert match[1] not in nodes, text
            nodes[match[1]] = match[2]
        else:
            edges.append((match[3], match[4]))
        position = match.end()
    return set(nodes.values()), {frozenset((nodes[a], nodes[b])) for a, b in edges}


def f12_provider(ws, body=None, status=0):
    import json
    log = ws.root / 'getquote.requests'
    content = ('#!/usr/bin/python3\nimport json, sys\n'
               'from pathlib import Path\n'
               f'with Path({str(log)!r}).open("a") as stream: stream.write(json.dumps(sys.argv[1:])+"\\n")\n'
               'if sys.argv[1:2] == ["--batch"]: raise SystemExit(1)\n'
               'if "AAA" not in sys.argv[1:]: raise SystemExit(2)\n' +
               (f'print({body!r})\n' if body is not None else '') +
               f'raise SystemExit({status})\n')
    return write_input(ws.root / 'getquote', content, mode=0o755)


def f12_requests(provider):
    import json
    from pathlib import Path
    log = Path(str(provider) + '.requests')
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def f12_refresh(ws, journal, history, provider, extra=(), now='2024-05-15'):
    from pathlib import Path
    Path(str(provider) + '.requests').unlink(missing_ok=True)
    return f02_run(ws, ['balance', 'Assets:Stock', '--flat', '--no-total', '-X', 'USD', '--download',
        '--getquote', str(provider), '--price-db', str(history),
        '--format', r'%(account)|%(display_total)\n', *extra], journal, now=now)


def f12_refresh_value(result):
    rows = f01_fields(f01_success(result), 2)
    assert len(rows) == 1 and rows[0][0] == 'Assets:Stock', rows
    return f12_amounts(rows[0][1])
