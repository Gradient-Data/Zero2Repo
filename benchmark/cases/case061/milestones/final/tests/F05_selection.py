# feature: F05
"""Account selection through report and equity export entries."""

import json
from pathlib import Path

from F01_helpers import exported_quantities, journal_run, journal_txn
from _helpers import read_json, read_text, run_command, write_text


def test_account_selection(tmp_path):
    journal = journal_txn(' Assets  2 EUR\n Assets:Cash  3 EUR\n Assets:Cashbox  5 EUR\n Income:Sales  -10 EUR\n')
    all_accounts = {'Assets', 'Assets:Cash', 'Assets:Cashbox', 'Income:Sales'}

    def run(name, global_accounts=None, overrides=None, cli=None):
        directory = tmp_path / name
        initial, _ = journal_run(directory, journal)
        assert initial.returncode == 0, (initial.stdout, initial.stderr)
        config = read_text(directory / 'config.toml')
        if global_accounts is None:
            config = config.replace('accounts = []\ntargets', 'targets')
        else:
            config = config.replace('accounts = []\ntargets', 'accounts = ' + json.dumps(global_accounts) + '\ntargets')
        config = config.replace('targets = ["register", "balance"]', 'targets = ["register", "balance", "balance-group"]')
        config = config.replace('targets = ["identity"]', 'targets = ["equity"]')
        config = config.replace('balance-group = { title = "Groups",', 'balance-group = { type = "flat", title = "Groups",')
        config = config.replace('equity-account = "Equity:Opening"', 'equity-account = "Equity:Closing"')
        for target, expressions in (overrides or {}).items():
            prefix = target + ' = { '
            config = config.replace(prefix, prefix + 'accounts = ' + json.dumps(expressions) + ', ')
        write_text(directory / 'config.toml', config)
        command = [str(Path.cwd() / 'target/release/zelquora'), '--config', str(directory / 'config.toml'),
                   '--input.file', str(directory / 'journal.txn'), '--output.dir', str(directory), '--output.prefix', 'chosen']
        if cli is not None:
            command += ['--accounts', *cli]
        return run_command(command, cwd=Path.cwd()), directory

    def accounts(directory):
        register = read_json(directory / 'chosen.reg.json')
        balance = read_json(directory / 'chosen.bal.json')
        groups = read_json(directory / 'chosen.balgrp.json')
        equity = exported_quantities(read_text(directory / 'chosen.equity.txn'))
        return {
            'register': {p['account'] for t in register['transactions'] for p in t['postings']},
            'balance': {b['account'] for b in balance['balances']},
            'balance-group': {b['account'] for g in groups['groups'] for b in g['balances']},
            'equity': {row[0] for row in equity if row[0] != 'Equity:Closing'},
        }

    def check(name, expected, **kwargs):
        result, directory = run(name, **kwargs)
        assert result.returncode == 0, (result.returncode, result.stdout, result.stderr)
        assert accounts(directory) == expected

    def everywhere(values):
        return {target: values for target in ('register', 'balance', 'balance-group', 'equity')}

    check('absent', everywhere(all_accounts))
    check('empty', everywhere(all_accounts), global_accounts=[])
    # FP-05.01: full-name regular expression matches, with any-expression semantics.
    check('any', everywhere({'Assets', 'Income:Sales'}), global_accounts=['Assets', 'Income:.*'])
    check('full-name', everywhere({'Assets:Cash'}), global_accounts=['Assets:Cash'])
    overrides = {'register': ['Assets:Cash'], 'balance': ['Assets:Cashbox'],
                 'balance-group': ['Income:Sales'], 'equity': ['Assets']}
    check('overrides', {'register': {'Assets:Cash'}, 'balance': {'Assets:Cashbox'},
                        'balance-group': {'Income:Sales'}, 'equity': {'Assets'}},
          global_accounts=['Income:Sales'], overrides=overrides)
    check('empty-overrides', everywhere(all_accounts), global_accounts=['Assets'],
          overrides={target: [] for target in overrides})
    check('cli', everywhere({'Assets:Cashbox', 'Income:Sales'}), global_accounts=['Assets'],
          overrides=overrides, cli=['Assets:Cashbox', 'Income:Sales'])
    check('cli-empty', everywhere(all_accounts), global_accounts=['Assets'], overrides=overrides, cli=[''])
    for name, kwargs in [('global', {'global_accounts': ['[']}),
                         *((target, {'overrides': {target: ['[']}}) for target in overrides),
                         ('cli', {'cli': ['[']})]:
        result, _ = run('invalid-' + name, **kwargs)
        assert result.returncode == 1, (result.returncode, result.stdout, result.stderr)
        assert result.stderr.strip()
