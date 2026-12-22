# feature: F08
"""Grouped balance reports through the command-line interface."""

import json
from decimal import Decimal
from pathlib import Path

from F01_helpers import journal_run
from _helpers import read_json, read_text, run_command, write_text


def group_run(directory, journal, *, group='month', view=None, timezone='UTC',
              accounts=None, invert=False, prices=None, mode='txn-time', before=None):
    initial, _ = journal_run(directory, journal)
    assert initial.returncode == 0, (initial.stdout, initial.stderr)
    config = read_text(directory / 'config.toml')
    config = config.replace('targets = ["register", "balance"]', 'targets = ["balance-group"]')
    config = config.replace('report-timezone = "UTC"', 'report-timezone = ' + json.dumps(timezone))
    setting = 'title = "Groups", group-by = ' + json.dumps(group)
    if view is not None:
        setting += ', type = ' + json.dumps(view)
    if accounts is not None:
        setting += ', accounts = ' + json.dumps(accounts)
    config = config.replace('title = "Groups", group-by = "month"', setting)
    if prices is not None:
        write_text(directory / 'prices.db', prices)
        config = config.replace('[report]\n', '[report]\ncommodity = "USD"\n')
        config += '\n[price]\ndb-path = ' + json.dumps(str(directory / 'prices.db')) + '\nlookup-type = ' + json.dumps(mode) + '\n'
    write_text(directory / 'config.toml', config)
    command = [str(Path.cwd() / 'target/release/zelquora'), '--config', str(directory / 'config.toml'),
               '--input.file', str(directory / 'journal.txn'), '--output.dir', str(directory),
               '--output.prefix', 'groups']
    if invert:
        command.append('--invert')
    if before is not None:
        command += ['--price.before', before]
    return run_command(command, cwd=Path.cwd())


def group_data(directory, *, tree=True):
    data = read_json(directory / 'groups.balgrp.json')
    result = {}
    for group in data['groups']:
        rows = {(row['account'], row.get('commodity')):
                (Decimal(row['accountSum']), Decimal(row['accountTreeSum']) if tree else None)
                for row in group['balances']}
        totals = {row.get('commodity'): Decimal(row['delta']) for row in group['deltas']}
        assert len(rows) == len(group['balances'])
        assert len(totals) == len(group['deltas'])
        assert group['title'] not in result
        result[group['title']] = (rows, totals)
    return result


def test_group_periods_timezone_and_invalid_modes(tmp_path):
    journal = ('2020-12-31T23:30:00Z\n Assets:Cash  2 EUR\n Equity:Open  -2 EUR\n\n'
               '2021-01-03T23:30:00Z\n Assets:Cash  3 EUR\n Equity:Open  -3 EUR\n\n')
    cases = [('year', {'2021': 5}), ('month', {'2021-01': 5}),
             ('date', {'2021-01-01': 2, '2021-01-04': 3}),
             ('iso-week', {'2020-W53': 2, '2021-W01': 3}),
             ('iso-week-date', {'2020-W53-5': 2, '2021-W01-1': 3})]
    for mode, expected in cases:
        directory = tmp_path / mode
        result = group_run(directory, journal, group=mode, timezone='Europe/Paris')
        assert result.returncode == 0, (result.stdout, result.stderr)
        groups = group_data(directory)
        assert set(groups) == set(expected)
        for title, amount in expected.items():
            rows, totals = groups[title]
            assert rows == {('Assets', 'EUR'): (0, amount), ('Assets:Cash', 'EUR'): (amount, amount),
                            ('Equity', 'EUR'): (0, -amount), ('Equity:Open', 'EUR'): (-amount, -amount)}
            assert totals == {'EUR': 0}
    for name, options in [('view', {'view': 'invalid'}), ('group', {'group': 'invalid'})]:
        result = group_run(tmp_path / name, journal, **options)
        assert result.returncode == 1, (result.stdout, result.stderr)
        assert result.stderr.strip()


def test_group_balances_selection_inversion_and_valuation(tmp_path):
    journal = ('2024-01-10\n Assets  2 AAA\n Assets:Stock  3 AAA\n Equity:Open  -5 AAA\n\n'
               '2024-01-11\n Assets:Zero  4 USD\n Equity:Other  -4 USD\n\n'
               '2024-01-12\n Assets:Zero  -4 USD\n Equity:Other  4 USD\n\n'
               '2024-02-10\n Assets  1 AAA\n Assets:Stock  2 AAA\n Equity:Open  -3 AAA\n\n'
               '2024-03-10\n Other  1 USD\n Equity:Open  -1 USD\n\n')
    accounts = ['^Assets$', '^Assets:Stock$', '^Assets:Zero$']
    directory = tmp_path / 'selected'
    result = group_run(directory, journal, view='tree', accounts=accounts, invert=True)
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert group_data(directory) == {
        '2024-01': ({('Assets', 'AAA'): (-2, -5), ('Assets:Stock', 'AAA'): (-3, -3),
                     ('Assets', 'USD'): (0, 0), ('Assets:Zero', 'USD'): (0, 0)}, {'AAA': -5, 'USD': 0}),
        '2024-02': ({('Assets', 'AAA'): (-1, -3), ('Assets:Stock', 'AAA'): (-2, -2)}, {'AAA': -3})}
    directory = tmp_path / 'parent-only'
    result = group_run(directory, journal, accounts=['^Assets$'])
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert group_data(directory) == {
        '2024-01': ({('Assets', 'AAA'): (2, 5), ('Assets', 'USD'): (0, 0)}, {'AAA': 2, 'USD': 0}),
        '2024-02': ({('Assets', 'AAA'): (1, 3)}, {'AAA': 1})}
    directory = tmp_path / 'descendant-only'
    result = group_run(directory, journal, accounts=['^Assets:Stock$'])
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert group_data(directory) == {
        '2024-01': ({('Assets:Stock', 'AAA'): (3, 3)}, {'AAA': 3}),
        '2024-02': ({('Assets:Stock', 'AAA'): (2, 2)}, {'AAA': 2})}
    prices = 'P 2024-01-01 AAA 2 USD\nP 2024-02-01 AAA 4 USD\n'
    for mode, before, expected in [('txn-time', None, ((4, 6), (4, 8))),
                                   ('given-time', '2024-02-15', ((8, 12), (4, 8)))]:
        directory = tmp_path / mode
        result = group_run(directory, journal, view='flat', accounts=accounts, prices=prices,
                           mode=mode, before=before)
        assert result.returncode == 0, (result.stdout, result.stderr)
        groups = group_data(directory, tree=False)
        assert set(groups) == {'2024-01', '2024-02'}
        for title, (own, stock) in zip(('2024-01', '2024-02'), expected):
            rows, totals = groups[title]
            assert totals == {'USD': own + stock}
            # FP-08.02 applies account selection and commodity rules within each group.
            expected_rows = {('Assets', 'USD'): (own, None), ('Assets:Stock', 'USD'): (stock, None)}
            if title == '2024-01':
                expected_rows[('Assets:Zero', 'USD')] = (0, None)
            assert rows == expected_rows
