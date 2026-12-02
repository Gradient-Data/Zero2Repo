# feature: F07
"""Balance reports through the command-line interface."""

import json
from decimal import Decimal
from pathlib import Path

from F01_helpers import journal_run
from _helpers import read_json, read_text, run_command, write_text


def balance_run(directory, journal, *, view=None, accounts=None, invert=False, prices=None):
    initial, _ = journal_run(directory, journal)
    assert initial.returncode == 0, (initial.stdout, initial.stderr)
    config = read_text(directory / 'config.toml')
    config = config.replace(', type = "flat"', '' if view is None else ', type = ' + json.dumps(view))
    if accounts is not None:
        config = config.replace('accounts = []\ntargets', 'accounts = ' + json.dumps(accounts) + '\ntargets')
    if prices is not None:
        write_text(directory / 'prices.db', prices)
        config = config.replace('[report]\n', '[report]\ncommodity = "USD"\n')
        config += '\n[price]\ndb-path = "' + str(directory / 'prices.db') + '"\nlookup-type = "last-price"\n'
    write_text(directory / 'config.toml', config)
    command = [str(Path.cwd() / 'target/release/zelquora'), '--config', str(directory / 'config.toml'),
               '--input.file', str(directory / 'journal.txn'), '--output.dir', str(directory),
               '--output.prefix', 'balance']
    if invert:
        command.append('--invert')
    return run_command(command, cwd=Path.cwd())


def balance_data(directory, *, tree=True):
    data = read_json(directory / 'balance.bal.json')
    rows = {(row['account'], row.get('commodity')):
            (Decimal(row['accountSum']), Decimal(row['accountTreeSum']) if tree else None)
            for row in data['balances']}
    totals = {row.get('commodity'): Decimal(row['delta']) for row in data['deltas']}
    assert len(rows) == len(data['balances'])
    assert len(totals) == len(data['deltas'])
    return rows, totals


def test_balance_views_selection_and_totals(tmp_path):
    journal = ('2024-01-01\n Assets  2 EUR\n Assets:Cash  3 EUR\n Assets:Cash:Box  5 EUR\n Equity:Open  -10 EUR\n\n'
               '2024-01-02\n Assets:Zero  4 USD\n Equity:Other  -4 USD\n\n'
               '2024-01-03\n Assets:Zero  -4 USD\n Equity:Other  4 USD\n\n')
    expected_flat = {('Assets', 'EUR'): (2, None), ('Assets:Cash', 'EUR'): (3, None),
                     ('Assets:Cash:Box', 'EUR'): (5, None), ('Equity:Open', 'EUR'): (-10, None),
                     ('Assets:Zero', 'USD'): (0, None), ('Equity:Other', 'USD'): (0, None)}
    expected_tree = {key: (own, own) for key, (own, _) in expected_flat.items()}
    expected_tree.update({('Assets', 'EUR'): (2, 10),
                     ('Assets:Cash', 'EUR'): (3, 8), ('Equity', 'EUR'): (0, -10),
                     ('Assets', 'USD'): (0, 0), ('Equity', 'USD'): (0, 0)})
    for name, view, expected in [('flat', 'flat', expected_flat), ('default', None, expected_tree)]:
        directory = tmp_path / name
        result = balance_run(directory, journal, view=view)
        assert result.returncode == 0, (result.stdout, result.stderr)
        rows, totals = balance_data(directory, tree=view != 'flat')
        assert rows == expected
        assert totals == {'EUR': 0, 'USD': 0}
    directory = tmp_path / 'selected'
    result = balance_run(directory, journal, view='tree', accounts=['^Assets$', '^Assets:Cash$'])
    assert result.returncode == 0, (result.stdout, result.stderr)
    rows, totals = balance_data(directory)
    assert rows == {('Assets', 'EUR'): (2, 10), ('Assets:Cash', 'EUR'): (3, 8),
                    ('Assets', 'USD'): (0, 0)}
    assert totals == {'EUR': 5, 'USD': 0}
    # Selecting a descendant must not display its unselected ancestors or
    # include their own postings in the report total.
    directory = tmp_path / 'descendant-only'
    result = balance_run(directory, journal, accounts=['^Assets:Cash$'])
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert balance_data(directory) == ({('Assets:Cash', 'EUR'): (3, 8)}, {'EUR': 3})
    directory = tmp_path / 'empty'
    result = balance_run(directory, journal, accounts=['^Missing$'])
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert balance_data(directory) == ({}, {})
    result = balance_run(tmp_path / 'invalid', journal, view='unsupported')
    assert result.returncode == 1, (result.stdout, result.stderr)
    assert result.stderr.strip()


def test_balance_valuation_and_inversion(tmp_path):
    journal = '2024-02-01\n Assets:Stock  3 AAA @ 7 USD\n Equity:Open\n\n'
    prices = 'P 2024-01-01 AAA 2 USD\n'
    for name, price_data, inverted, expected in [
        ('original', None, False, {('Assets:Stock', 'AAA'): (3, None), ('Equity:Open', 'USD'): (-21, None)}),
        ('valued', prices, False, {('Assets:Stock', 'USD'): (6, None), ('Equity:Open', 'USD'): (-21, None)}),
        ('inverted', prices, True, {('Assets:Stock', 'USD'): (-6, None), ('Equity:Open', 'USD'): (21, None)}),
    ]:
        directory = tmp_path / name
        result = balance_run(directory, journal, view='flat', invert=inverted, prices=price_data)
        assert result.returncode == 0, (result.stdout, result.stderr)
        rows, totals = balance_data(directory, tree=False)
        assert rows == expected
        assert totals == ({'AAA': 3, 'USD': -21} if price_data is None else {'USD': 15 if inverted else -15})
