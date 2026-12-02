# feature: F10
"""Accounting exports through the command-line interface."""

import json
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from F01_helpers import exported_quantities, journal_ok, journal_run, point_coordinates, register_quantities, timestamp_instant
from _helpers import read_text, read_toml, run_command, write_text


def export_run(directory, journal, *, accounts=None, equity_accounts=None, invert=False, prices=None):
    initial, _ = journal_run(directory, journal)
    assert initial.returncode == 0, (initial.stdout, initial.stderr)
    config = read_text(directory / 'config.toml')
    config = config.replace('targets = ["identity"]', 'targets = ["identity", "equity", "accounts"]')
    if accounts is not None:
        config = config.replace('accounts = []\ntargets', 'accounts = ' + json.dumps(accounts) + '\ntargets')
    if equity_accounts is not None:
        config = config.replace('equity-account = "Equity:Opening"',
                                'equity-account = "Equity:Opening", accounts = ' + json.dumps(equity_accounts))
    if prices is not None:
        write_text(directory / 'prices.db', prices)
        config = config.replace('[report]\n', '[report]\ncommodity = "USD"\n')
        config += '\n[price]\ndb-path = "' + str(directory / 'prices.db') + '"\nlookup-type = "last-price"\n'
    config = config.replace('scale = { min = 28, max = 28 }', 'scale = { min = 0, max = 2 }')
    write_text(directory / 'config.toml', config)
    command = [str(Path.cwd() / 'target/release/zelquora'), '--config', str(directory / 'config.toml'),
               '--input.file', str(directory / 'journal.txn'), '--output.dir', str(directory),
               '--output.prefix', 'export', '--api-filter-def', json.dumps({'txnFilter': {
                   'TxnFilterTxnDescription': {'regex': 'keep.*'}}})]
    if invert:
        command.append('--invert')
    result = run_command(command, cwd=Path.cwd())
    assert result.returncode == 0, (result.stdout, result.stderr)


JOURNAL = ("2024-01-01T10:00:00Z (A1) 'keep first\n"
           " # uuid: 83096c18-5cb8-42b1-93da-cb4c8da64512\n # ext-id: receipt 1\n"
           " # tags: travel\n # location: geo:60,24\n ; transaction note\n"
           " Assets:Stock  2 AAA @ 3 USD ; posting note\n Equity:Source  -6 USD\n\n"
           "2024-01-02T11:00:00Z 'keep second\n Assets:Cash  1.234567 USD\n"
           " Assets:Cash:Box  2 USD\n Equity:Source  -3.234567 USD\n\n"
           "2024-01-03 'omit\n Assets:Excluded  50 USD\n Equity:Source  -50 USD\n\n")


def identity_transactions(text):
    """Read the public journal grammar independently of the exporting product.

    Compare timestamps by instant, decimals by value, metadata collections as
    multisets, and pricing by balancing value. Neither spacing, block order,
    metadata order nor equivalent unit/total-price serialization is prescribed.
    """
    result = []
    current = None
    for line in text.splitlines():
        if not line.strip() or (not line[0].isspace() and line.startswith(';')):
            continue
        if not line[0].isspace() and not line.lstrip().startswith(';'):
            match = re.fullmatch(r"(\S+)(?:\s+\(([^)]*)\))?(?:\s+'(.*))?\s*", line)
            assert match, line
            stamp, code, description = match.groups()
            if len(stamp) == 10:
                stamp += 'T00:00:00Z'
            elif not re.search(r'(?:Z|[+-]\d\d:\d\d)(?:\[[^]]+\])?$', stamp):
                stamp += 'Z'
            current = dict(timestamp=timestamp_instant(stamp), code=code or None,
                           description=description or None, uuid=None, extId=None,
                           location=None, tags=Counter(), comments=Counter(),
                           postingComments=Counter(), lines=[line])
            result.append(current)
            continue
        assert current is not None, line
        current['lines'].append(line)
        stripped = line.strip()
        if stripped.startswith('#'):
            match = re.fullmatch(r'#\s*(uuid|ext-id|tags|location)\s*:\s*(.*)', stripped)
            assert match, line
            field, value = match.groups()
            if field == 'uuid':
                current['uuid'] = UUID(value)
            elif field == 'ext-id':
                current['extId'] = value
            elif field == 'tags':
                current['tags'].update(tag.strip() for tag in value.split(','))
            else:
                assert value.startswith('geo:'), value
                current['location'] = tuple(Decimal(v) for v in value[4:].split(','))
        elif stripped.startswith(';'):
            current['comments'].update([stripped[1:].strip()])
        else:
            posting, separator, comment = stripped.partition(';')
            if separator and comment.strip():
                current['postingComments'].update([(posting.split()[0], comment.strip())])
    for txn in result:
        txn['quantities'] = exported_quantities('\n'.join(txn.pop('lines')))
    return result


def test_journal_export_preserves_selected_transactions(tmp_path):
    expected = Counter({('Assets:Stock', Decimal(2), 'AAA', Decimal(6), 'USD'): 1,
                        ('Equity:Source', Decimal(-6), 'USD', Decimal(-6), 'USD'): 1,
                        ('Assets:Cash', Decimal('1.234567'), 'USD', Decimal('1.234567'), 'USD'): 1,
                        ('Assets:Cash:Box', Decimal(2), 'USD', Decimal(2), 'USD'): 1,
                        ('Equity:Source', Decimal('-3.234567'), 'USD', Decimal('-3.234567'), 'USD'): 1})
    for name, opts in [('plain', {}), ('settings', {'accounts': ['^Assets:Cash$'], 'invert': True,
                           'prices': 'P 2023-12-31 AAA 4 USD\n'})]:
        directory = tmp_path / name
        export_run(directory, JOURNAL, **opts)
        exported = read_text(directory / 'export.identity.txn')
        assert exported_quantities(exported) == expected
        # FP-10.01: recorded information belongs to its own transaction; read the
        # exported journal carrier directly, independently of its writer/parser.
        wanted = {t['description']: t for t in identity_transactions(JOURNAL)
                  if t['description'].startswith('keep')}
        delivered = identity_transactions(exported)
        assert len(delivered) == 2
        assert {t['description']: t for t in delivered} == wanted
        register, _, _ = journal_ok(directory / 'reread', exported)
        assert len(register['transactions']) == 2
        txns = {item['txn']['description']: item for item in register['transactions']}
        assert set(txns) == {'keep first', 'keep second'}
        for description, item in txns.items():
            assert register_quantities({'transactions': [item]}) == Counter(
                (account, amount, unit) for account, amount, unit, _, _ in
                wanted[description]['quantities'].elements())
        second = txns['keep second']['txn']
        assert all(not second.get(field) for field in
                   ('code', 'uuid', 'extId', 'location', 'tags', 'comments'))
        assert all(not p.get('comment') for p in txns['keep second']['postings'])
        first = txns['keep first']['txn']
        assert timestamp_instant(first['timestamp']) == timestamp_instant('2024-01-01T10:00:00Z')
        assert (first['code'], first['extId']) == ('A1', 'receipt 1')
        assert UUID(first['uuid']) == UUID('83096c18-5cb8-42b1-93da-cb4c8da64512')
        assert first['tags'] == ['travel'] and first['comments'] == ['transaction note']
        assert point_coordinates(first['location']) == {'lat': 60, 'lon': 24}
        notes = [p.get('comment') for p in txns['keep first']['postings'] if p['account'] == 'Assets:Stock']
        assert notes == ['posting note']
        assert timestamp_instant(txns['keep second']['txn']['timestamp']) == timestamp_instant('2024-01-02T11:00:00Z')


def test_equity_export_balances_and_precision(tmp_path):
    for name, opts, expected in [
        ('original', {}, [('Assets:Stock', '2', 'AAA'), ('Assets:Cash', '1.234567', 'USD'),
                          ('Assets:Cash:Box', '2', 'USD'), ('Equity:Opening', '-2', 'AAA'),
                          ('Equity:Opening', '-3.234567', 'USD')]),
        ('valued-inverted', {'invert': True, 'prices': 'P 2023-12-31 AAA 4 USD\n'},
         [('Assets:Stock', '-8', 'USD'), ('Assets:Cash', '-1.234567', 'USD'),
          ('Assets:Cash:Box', '-2', 'USD'), ('Equity:Opening', '11.234567', 'USD')])]:
        directory = tmp_path / name
        # FP-10.04: latest selected transaction, even without selected accounts.
        equity_journal = JOURNAL + ("2024-01-02T17:07:09Z 'keep late\n"
                                    " Other:Cash  4 USD\n Equity:Source  -4 USD\n\n")
        export_run(directory, equity_journal, equity_accounts=['^Assets(:.*)?$'], **opts)
        content = read_text(directory / 'export.equity.txn')
        quantities = exported_quantities(content)
        assert quantities == Counter((a, Decimal(n), c, Decimal(n), c) for a, n, c in expected)
        reg, balance, _ = journal_ok(directory / 'reread', content)
        assert all(timestamp_instant(t['txn']['timestamp']) == timestamp_instant('2024-01-02T17:07:09Z') for t in reg['transactions'])
        assert len(reg['transactions']) == len({c for _, _, c in expected})
        observed = {(b['account'], b.get('commodity')): Decimal(b['accountSum']) for b in balance['balances']}
        assert observed == {(a, c): Decimal(n) for a, n, c in expected}
    zero_sum = "2024-01-01 'keep\n Assets:A  2 USD\n Assets:B  -2 USD\n\n"
    export_run(tmp_path / 'zero-sum', zero_sum, equity_accounts=['^Assets:.*$'])
    q = exported_quantities(read_text(tmp_path / 'zero-sum/export.equity.txn'))
    assert q == Counter({('Assets:A', Decimal(2), 'USD', Decimal(2), 'USD'): 1,
                         ('Assets:B', Decimal(-2), 'USD', Decimal(-2), 'USD'): 1})
    zero = zero_sum + "2024-01-02 'keep\n Assets:A  -2 USD\n Assets:B  2 USD\n\n"
    export_run(tmp_path / 'zero', zero, equity_accounts=['^Assets:.*$'])
    content = read_text(tmp_path / 'zero/export.equity.txn')
    assert all(not line.strip() or line.lstrip().startswith(';') for line in content.splitlines())


def test_account_chart_uses_selected_postings(tmp_path):
    for name, accounts in [('all', None), ('selected', ['^Assets:Cash$'])]:
        directory = tmp_path / name
        export_run(directory, JOURNAL, accounts=accounts)
        chart = read_toml(directory / 'export.accounts.toml')['accounts']
        assert len(chart) == len(set(chart))
        assert set(chart) == {'Assets:Stock', 'Assets:Cash', 'Assets:Cash:Box', 'Equity:Source'}
