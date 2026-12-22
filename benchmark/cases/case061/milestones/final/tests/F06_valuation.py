# feature: F06
"""Market valuation through configured price data and balance reports."""

from decimal import Decimal
from pathlib import Path

from F01_helpers import journal_run
from _helpers import read_json, read_text, run_command, write_text


def valuation_run(directory, journal, prices, *, mode='txn-time', target='USD', before=None,
                  timestamp='default-time = 12:00:00, timezone = { offset = "+02:00" }'):
    initial, _ = journal_run(directory, journal, timestamp=timestamp)
    assert initial.returncode == 0, (initial.stdout, initial.stderr)
    config = read_text(directory / 'config.toml')
    price_path = directory / 'prices.db'
    if prices is not None:
        write_text(price_path, prices)
    config += '\n[price]\ndb-path = "' + str(price_path) + '"\nlookup-type = "' + mode + '"\n'
    if target is not None:
        config = config.replace('[report]\n', '[report]\ncommodity = "' + target + '"\n')
    write_text(directory / 'config.toml', config)
    command = [str(Path.cwd() / 'target/release/zelquora'), '--config', str(directory / 'config.toml'),
               '--input.file', str(directory / 'journal.txn'), '--output.dir', str(directory),
               '--output.prefix', 'valued']
    if before is not None:
        command += ['--price.before', before]
    return run_command(command, cwd=Path.cwd())


def valuation_balances(directory):
    data = read_json(directory / 'valued.bal.json')
    balances = {(item['account'], item.get('commodity')): Decimal(item['accountSum'])
                for item in data['balances']}
    assert len(balances) == len(data['balances']), data['balances']
    return balances


def test_price_modes_and_timestamps(tmp_path):
    # FP-06.01/.02: txn-time cannot use a future price; no applicable rate retains quantity.
    journal = ('2024-01-31T10:00:00Z\n Assets:Stock  1 AAA @ 7 USD\n Equity:Open\n\n'
               '2024-02-01T10:00:00Z\n Assets:Stock  3 AAA @ 7 USD\n Equity:Open\n\n'
               '2024-02-02T10:00:00.000000001Z\n Assets:Stock  2 AAA @ 7 USD\n Equity:Open\n\n')
    prices = ('P 2024-02-02T11:00:00.000000001+01:00 AAA 5 USD\n'
              'P 2024-02-01 AAA 2 USD\n'
              'P 2024-02-02T12:00:00 AAA 3 USD\n')
    cases = [('txn', 'txn-time', None, {'USD': Decimal('16'), 'AAA': Decimal('1')}),
             ('latest', 'last-price', None, {'USD': Decimal('30')}),
             ('before', 'given-time', '2024-02-02T10:00:00.000000001Z', {'USD': Decimal('18')})]
    for name, mode, before, expected in cases:
        directory = tmp_path / name
        result = valuation_run(directory, journal, prices, mode=mode, before=before)
        assert result.returncode == 0, (result.stdout, result.stderr)
        assert {commodity: value for (account, commodity), value in valuation_balances(directory).items()
                if account == 'Assets:Stock'} == expected


def test_missing_rates_and_invalid_configuration(tmp_path):
    journal = ''.join('2024-02-03\n Assets:' + name + '  ' + quantity + '\n Equity:Open\n\n'
                      for name, quantity in [('Direct', '2 AAA'), ('Reverse', '3 BBB'),
                                             ('Chain', '4 CCC'), ('None', '5 DDD'), ('Unnamed', '6')])
    prices = ('P 2024-02-01 AAA 2 USD\nP 2024-02-01 USD 3 BBB\n'
              'P 2024-02-01 CCC 4 EEE\nP 2024-02-01 EEE 5 USD\n')
    original = {('Assets:Direct', 'AAA'): Decimal(2), ('Assets:Reverse', 'BBB'): Decimal(3),
                ('Assets:Chain', 'CCC'): Decimal(4), ('Assets:None', 'DDD'): Decimal(5),
                ('Assets:Unnamed', None): Decimal(6)}
    for name, mode, target in [('active', 'txn-time', 'USD'), ('disabled', 'none', 'USD')]:
        directory = tmp_path / name
        result = valuation_run(directory, journal, prices, mode=mode, target=target)
        assert result.returncode == 0, (result.stdout, result.stderr)
        balances = valuation_balances(directory)
        expected = dict(original)
        if name == 'active':
            del expected[('Assets:Direct', 'AAA')]
            expected[('Assets:Direct', 'USD')] = Decimal(4)
        # FP-06.02: fallback is the original quantity, without extra conversions.
        expected.update({('Equity:Open', commodity): -amount
                         for (_, commodity), amount in list(expected.items())})
        assert balances == expected
    for name, mode, before, data in [('missing-time', 'given-time', None, prices),
                                     ('extra-time', 'txn-time', '2024-02-03', prices),
                                     ('extra-time-latest', 'last-price', '2024-02-03', prices),
                                     ('extra-time-disabled', 'none', '2024-02-03', prices),
                                     ('malformed', 'txn-time', None, 'invalid price data\n'),
                                     ('inaccessible', 'txn-time', None, None)]:
        result = valuation_run(tmp_path / name, journal, data, mode=mode, before=before)
        assert result.returncode == 1, (result.stdout, result.stderr)
        assert result.stderr.strip()
    result = valuation_run(tmp_path / 'no-target', journal, prices, target=None)
    assert result.returncode == 1, (result.stdout, result.stderr)
    assert result.stderr.strip()
