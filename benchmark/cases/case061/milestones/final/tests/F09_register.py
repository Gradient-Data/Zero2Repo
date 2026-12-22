# feature: F09
"""Register report behaviour through the command-line interface."""

import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from F01_helpers import journal_run, point_coordinates, timestamp_instant
from _helpers import read_json, read_text, run_command, write_text


def register_run(directory, journal, *, accounts, style=None, timezone="UTC", prices=None, invert=False):
    result, _ = journal_run(directory, journal)
    assert result.returncode == 0, (result.stdout, result.stderr)
    config_path = directory / "config.toml"
    config = read_text(config_path).replace('accounts = []\ntargets', 'accounts = ' + json.dumps(accounts) + '\ntargets')
    config = config.replace('report-timezone = "UTC"', 'report-timezone = ' + json.dumps(timezone))
    if style is not None:
        config = config.replace('register = { title = "Register" }', 'register = { title = "Register", timestamp-style = ' + json.dumps(style) + ' }')
    if prices is not None:
        write_text(directory / "prices.db", prices)
        config = config.replace('[report]\n', '[report]\ncommodity = "USD"\n')
        config += '\n[price]\ndb-path = ' + json.dumps(str(directory / "prices.db")) + '\nlookup-type = "txn-time"\n'
    write_text(config_path, config)
    command = [str(Path.cwd() / "target/release/zelquora"), "--config", str(config_path),
               "--input.file", str(directory / "journal.txn"), "--output.dir", str(directory),
               "--output.prefix", "register"]
    if invert:
        command.append("--invert")
    result = run_command(command, cwd=Path.cwd())
    assert result.returncode == 0, (result.stdout, result.stderr)
    return read_json(directory / "register.reg.json")["transactions"]


def test_register_entries_selection_and_running_balances(tmp_path):
    meta = (' # uuid: 83096c18-5cb8-42b1-93da-cb4c8da64512\n # ext-id: invoice 274\n'
            ' # tags: project:alpha, travel\n # location: geo:60.25,24.75,15\n ; receipt retained\n')
    journal = ('2024-01-03\n Assets:Cash  2 EUR ; later\n Equity:Open  -2 EUR\n\n'
               '2024-01-01 (INV-274) \'Trip\n' + meta +
               ' Assets:Cash  1 EUR ; purchase\n Assets:Cash  2 EUR\n Assets:Cash  4 USD @ 1 EUR\n Equity:Open  -7 EUR\n\n'
               '2024-01-02\n Other:Cash  9 EUR\n Equity:Open  -9 EUR\n\n'
               '2024-01-03\n Assets:Cash  2 EUR ; later\n Equity:Open  -2 EUR\n\n')
    entries = register_run(tmp_path, journal, accounts=['^Assets:Cash$'])
    assert len(entries) == 3
    assert [entry['displayTime'] for entry in entries] == ['2024-01-01', '2024-01-03', '2024-01-03']
    header = entries[0]['txn']
    assert (header['code'], header['description'], header['extId']) == ('INV-274', 'Trip', 'invoice 274')
    assert UUID(header['uuid']) == UUID('83096c18-5cb8-42b1-93da-cb4c8da64512')
    assert Counter(header['tags']) == Counter(['project:alpha', 'travel'])
    assert header['comments'] == ['receipt retained']
    assert point_coordinates(header['location']) == {'lat': Decimal('60.25'), 'lon': Decimal('24.75'), 'alt': Decimal('15')}
    first = entries[0]['postings']
    assert Counter((p['account'], Decimal(p['amount']), p['commodity'], p.get('comment') or None)
                   for p in first) == Counter([('Assets:Cash', 1, 'EUR', 'purchase'),
                                               ('Assets:Cash', 2, 'EUR', None),
                                               ('Assets:Cash', 4, 'USD', None)])
    # FP-09.02: each posting includes earlier postings in the delivered register.
    # Posting order within a transaction is not fixed; follow the returned order.
    running = {}
    for entry in entries:
        for posting in entry['postings']:
            key = posting['account'], posting.get('commodity')
            running[key] = running.get(key, Decimal(0)) + Decimal(posting['amount'])
            assert Decimal(posting['runningTotal']) == running[key]
    assert [Decimal(e['postings'][0]['runningTotal']) for e in entries[1:]] == [5, 7]
    # FP-09.01: each selected posting retains its account and original quantity.
    assert all(len(e['postings']) == 1 and e['postings'][0]['account'] == 'Assets:Cash' and Decimal(e['postings'][0]['amount']) == 2 and e['postings'][0]['commodity'] == 'EUR' and e['postings'][0]['comment'] == 'later' for e in entries[1:])


def test_register_valuation_inversion_and_time_display(tmp_path):
    journal = ('2024-02-01T23:30:01.123456789Z\n Assets:Stock  2 AAA @ 7 USD\n Equity:Open\n\n'
               '2024-02-02T00:30:02.987654321Z\n Assets:Stock  3 BBB @ 4 USD\n Equity:Open\n\n')
    prices = 'P 2024-01-01 AAA 2 USD\nP 2024-01-01 BBB 5 USD\n'
    for style, displayed in [(None, ['2024-02-02', '2024-02-02']), ('date', ['2024-02-02', '2024-02-02']), ('seconds', ['2024-02-02 01:30:01', '2024-02-02 02:30:02']), ('full', ['2024-02-02 01:30:01.123456789', '2024-02-02 02:30:02.987654321'])]:
        for invert in (False, True):
            entries = register_run(tmp_path / (str(style) + str(invert)), journal, accounts=['^Assets:Stock$'], style=style, timezone='Europe/Helsinki', prices=prices, invert=invert)
            assert [e['displayTime'] for e in entries] == displayed
            assert [timestamp_instant(e['txn']['timestamp']) for e in entries] == [timestamp_instant('2024-02-01T23:30:01.123456789Z'), timestamp_instant('2024-02-02T00:30:02.987654321Z')]
            # FP-09.01: selected postings occur once; extra unselected/duplicate rows are not a register.
            assert all(len(e['postings']) == 1 for e in entries)
            postings = [e['postings'][0] for e in entries]
            sign = -1 if invert else 1
            assert [(p['account'], Decimal(p['amount']), p['baseCommodity'], p['commodity'], Decimal(p['rate']), Decimal(p['runningTotal'])) for p in postings] == [('Assets:Stock', sign * 2, 'AAA', 'USD', 2, sign * 4), ('Assets:Stock', sign * 3, 'BBB', 'USD', 5, sign * 19)]
