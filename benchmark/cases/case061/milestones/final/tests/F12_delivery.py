# feature: F12
"""Acceptance checks for report delivery and numeric display precision."""

from collections import Counter
from decimal import Decimal, localcontext
from functools import partial

from F01_helpers import exported_quantities
from F12_helpers import (REPORT_TITLES, assert_display_number, assert_json_balances,
                         assert_text_balances, assert_text_groups, assert_text_register,
                         delivery_run, text_account_rows, text_month_group_rows)
from _helpers import read_json, read_text, read_toml


def test_report_delivery_targets_formats_and_failures(tmp_path):
    journal = ('2024-01-01\n Assets:Cash  7 EUR\n Equity:Open  -7 EUR\n\n'
               '2024-02-01\n Assets:Cash  3 EUR\n Equity:Open  -3 EUR\n\n')
    report_suffixes = ('bal', 'balgrp', 'reg')
    export_suffixes = ('identity.txn', 'equity.txn', 'accounts.toml')
    output_names = {'report.' + r + '.' + f for r in report_suffixes for f in ('txt', 'json')}
    output_names.update('report.' + e for e in export_suffixes)
    # Each format delivers every report; the mixed run proves simultaneous delivery.
    scenarios = [('text', ('txt',), (), report_suffixes, export_suffixes),
                 ('json', ('json',), (), report_suffixes, export_suffixes),
                 ('both', ('txt', 'json'), (), report_suffixes, export_suffixes),
                 ('default', None, (), report_suffixes, export_suffixes),
                 ('no-reports', ('txt', 'json'), ('--reports', ''), (), export_suffixes),
                 ('no-exports', ('txt', 'json'), ('--exports', ''), report_suffixes, ()),
                 ('multi-select', ('txt',), ('--reports', 'balance', 'register',
                                               '--formats', 'txt', 'json',
                                               '--exports', 'identity', 'accounts'),
                  ('bal', 'reg'), ('identity.txn', 'accounts.toml')),
                 ('register-only', ('txt',), ('--formats', 'json', '--reports', 'register',
                                                  '--exports', 'accounts', 'equity'), ('reg',),
                  ('accounts.toml', 'equity.txn'))]
    for name, formats, options, reports, exports in scenarios:
        result, output = delivery_run(tmp_path / name, journal, formats=formats, options=options,
                                      balance_view='tree' if name == 'both' else 'flat')
        assert result.returncode == 0, (result.returncode, result.stdout, result.stderr)
        selected_formats = ('txt',) if formats is None else formats
        if '--formats' in options:
            start = options.index('--formats') + 1
            end = next((i for i in range(start, len(options)) if options[i].startswith('--')), len(options))
            selected_formats = options[start:end]
        expected_files = {'report.' + r + '.' + f for r in reports for f in selected_formats}
        expected_files.update('report.' + e for e in exports)
        assert {p.name for p in output.iterdir()} & output_names == expected_files
        for suffix in reports:
            if 'txt' in selected_formats:
                text = read_text(output / ('report.' + suffix + '.txt'))
                title = REPORT_TITLES[suffix]
                assert title in [line.strip() for line in text.splitlines()]
                # FP-07/08/09 and reports.md: deliver actual own/tree/posting
                # amounts in every requested text carrier, not merely a title.
                if suffix == 'reg':
                    assert_text_register(text)
                elif suffix == 'balgrp':
                    assert_text_groups(text)
                else:
                    assert_text_balances(text, 10, tree=name == 'both')
            if 'json' in selected_formats:
                data = read_json(output / ('report.' + suffix + '.json'))
                if suffix == 'bal':
                    assert_json_balances(data, 10, tree=name == 'both')
                elif suffix == 'balgrp':
                    groups = {g['title']: g for g in data['groups']}
                    assert len(groups) == len(data['groups'])
                    assert set(groups) == {'2024-01', '2024-02'}
                    for title, amount in [('2024-01', 7), ('2024-02', 3)]:
                        assert_json_balances(groups[title], amount, tree=True)
                else:
                    assert [Counter((p['account'], Decimal(p['amount']), Decimal(p['runningTotal']), p.get('commodity'))
                                    for p in t['postings']) for t in data['transactions']] == [
                        Counter([('Assets:Cash', 7, 7, 'EUR'), ('Equity:Open', -7, -7, 'EUR')]),
                        Counter([('Assets:Cash', 3, 10, 'EUR'), ('Equity:Open', -3, -10, 'EUR')])]
        if 'identity.txn' in exports:
            assert exported_quantities(read_text(output / 'report.identity.txn')) == Counter(
                (a, Decimal(n), 'EUR', Decimal(n), 'EUR') for a, n in [
                    ('Assets:Cash', '7'), ('Equity:Open', '-7'),
                    ('Assets:Cash', '3'), ('Equity:Open', '-3')])
        if 'equity.txn' in exports:
            assert exported_quantities(read_text(output / 'report.equity.txn')) == Counter(
                (a, Decimal(n), 'EUR', Decimal(n), 'EUR') for a, n in [
                    ('Assets:Cash', '10'), ('Equity:Open', '-10')])
        if 'accounts.toml' in exports:
            assert set(read_toml(output / 'report.accounts.toml')['accounts']) == {'Assets:Cash', 'Equity:Open'}

    result, output = delivery_run(tmp_path / 'console', journal, destination=False, exports=(), balance_view='tree')
    assert result.returncode == 0, (result.returncode, result.stdout, result.stderr)
    # Read sections by configured titles, without depending on padding or decorations.
    lines = [line.strip() for line in result.stdout.splitlines()]
    positions = [lines.index(REPORT_TITLES[suffix]) for suffix in report_suffixes]
    for index, suffix in enumerate(report_suffixes):
        end = min((p for p in positions if p > positions[index]), default=len(lines))
        section = '\n'.join(lines[positions[index]:end])
        if suffix == 'reg':
            assert_text_register(section)
        elif suffix == 'balgrp':
            assert_text_groups(section)
        else:
            assert_text_balances(section, 10, tree=True)

    for name, options in [('report', ('--reports', 'unsupported')),
                          ('export', ('--exports', 'unsupported')),
                          ('format', ('--formats', 'unsupported'))]:
        result, _ = delivery_run(tmp_path / ('invalid-' + name), journal, options=options)
        assert result.returncode == 2, (result.returncode, result.stdout, result.stderr)
        assert result.stderr.strip(), 'Rejected selections must produce a stderr diagnostic'
    for name in ('reports', 'exports', 'formats'):
        result, _ = delivery_run(tmp_path / ('invalid-config-' + name), journal, invalid=name)
        assert result.returncode == 1, (result.returncode, result.stdout, result.stderr)
        assert result.stderr.strip(), 'Rejected configuration must produce a stderr diagnostic'
    result, _ = delivery_run(tmp_path / 'write-failure', journal, block_output=True)
    assert result.returncode == 1, (result.returncode, result.stdout, result.stderr)
    assert result.stderr.strip(), 'Output write failures must produce a stderr diagnostic'


def test_report_precision_rounding_and_validation(tmp_path):
    journal = ('2024-01-01\n Assets:Tie  2.345 EUR\n Equity:Tie  -2.345 EUR\n\n'
               '2024-01-02\n Assets:Accum  1.244 EUR\n Equity:Accum  -1.244 EUR\n\n'
               '2024-01-03\n Assets:Accum  0.004 EUR\n Equity:Accum  -0.004 EUR\n\n'
               '2024-01-04\n Assets:Integer  8 EUR\n Equity:Integer  -8 EUR\n\n'
               '2024-01-05\n Assets:Small  0.123456789012345678901234567 EUR\n'
               ' Equity:Small  -0.123456789012345678901234567 EUR\n\n')
    amounts = [('Assets:Tie', '2.345'), ('Equity:Tie', '-2.345'),
               ('Assets:Accum', '1.244'), ('Equity:Accum', '-1.244'),
               ('Assets:Accum', '0.004'), ('Equity:Accum', '-0.004'),
               ('Assets:Integer', '8'), ('Equity:Integer', '-8'),
               ('Assets:Small', '0.123456789012345678901234567'),
               ('Equity:Small', '-0.123456789012345678901234567')]
    exact = {a: Decimal(n) for a, n in amounts}
    exact.update({'Assets:Accum': Decimal('1.248'), 'Equity:Accum': Decimal('-1.248')})
    # Fixed precision makes tie rounding independently computable with Decimal.
    # The mixed interval accepts every precision within its public bounds.
    for minimum, maximum in [(0, 0), (2, 2), (28, 28), (1, 4)]:
        result, output = delivery_run(tmp_path / f'scale-{minimum}-{maximum}', journal, scale=(minimum, maximum))
        assert result.returncode == 0, (result.returncode, result.stdout, result.stderr)
        with localcontext() as context:
            context.prec = 80
            check_number = partial(assert_display_number, minimum=minimum, maximum=maximum)

            balance_report = read_json(output / 'report.bal.json')
            group_report = read_json(output / 'report.balgrp.json')
            balance = balance_report['balances']
            groups = group_report['groups']
            assert len(groups) == 1
            # FP-12.03 applies to every displayed report number, including deltas.
            for report in (balance_report, groups[0]):
                assert len(report['deltas']) == 1
                assert report['deltas'][0].get('commodity') == 'EUR'
                check_number(report['deltas'][0]['delta'], Decimal(0))
            for rows in [balance, groups[0]['balances']]:
                selected = {r['account']: r for r in rows if r['account'] in exact}
                assert set(selected) == set(exact)
                for account, row in selected.items():
                    check_number(row['accountSum'], exact[account])
                    if 'accountTreeSum' in row:
                        check_number(row['accountTreeSum'], exact[account])
            for suffix in ('bal', 'balgrp'):
                text = read_text(output / ('report.' + suffix + '.txt'))
                for account, value in exact.items():
                    rows = text_account_rows(text, account)
                    assert len(rows) == 1
                    check_number(rows[0][0], value)
                    assert len(rows[0]) in (3, 4), rows
                    if len(rows[0]) == 4:
                        check_number(rows[0][1], value)
            entries = read_json(output / 'report.reg.json')['transactions']
            expected_entries = [dict(amounts[i:i + 2]) for i in range(0, len(amounts), 2)]
            assert len(entries) == len(expected_entries)
            running = {}
            for entry, expected in zip(entries, expected_entries, strict=True):
                assert Counter(p['account'] for p in entry['postings']) == Counter(expected.keys())
                for posting in entry['postings']:
                    account = posting['account']
                    amount = Decimal(expected[account])
                    running[account] = running.get(account, Decimal(0)) + amount
                    check_number(posting['amount'], amount)
                    check_number(posting['runningTotal'], running[account])
            text = read_text(output / 'report.reg.txt')
            for account in exact:
                rows = text_account_rows(text, account, register=True)
                expected = [(a, n) for a, n in amounts if a == account]
                assert len(rows) == len(expected)
                total = Decimal(0)
                for row, (_, amount) in zip(rows, expected):
                    total += Decimal(amount)
                    check_number(row[1], Decimal(amount))
                    check_number(row[2], total)
        assert exported_quantities(read_text(output / 'report.identity.txn')) == Counter(
            (a, Decimal(n), 'EUR', Decimal(n), 'EUR') for a, n in amounts)
        assert exported_quantities(read_text(output / 'report.equity.txn')) == Counter(
            (a, n, 'EUR', n, 'EUR') for a, n in exact.items())

    # Exercise the formatting boundary independently, so intermediate commodity
    # sums with high-precision fractions stay in the supported arithmetic domain.
    boundary = '2024-01-01\n Assets:Width  123 EUR\n Equity:Width  -123 EUR\n\n'
    result, output = delivery_run(tmp_path / 'format-width', boundary, scale=(28, 28))
    assert result.returncode == 0, (result.returncode, result.stdout, result.stderr)
    for account, amount in [('Assets:Width', Decimal(123)), ('Equity:Width', Decimal(-123))]:
        for suffix in ('bal', 'balgrp', 'reg'):
            rows = text_account_rows(read_text(output / ('report.' + suffix + '.txt')),
                                     account, register=suffix == 'reg')
            assert len(rows) == 1
            assert_display_number(rows[0][1 if suffix == 'reg' else 0], amount, minimum=28, maximum=28)

    for minimum, maximum in [(-1, 2), (0, -1), (29, 29), (0, 29), (3, 2)]:
        result, _ = delivery_run(tmp_path / f'invalid-{minimum}-{maximum}', journal, scale=(minimum, maximum))
        assert result.returncode == 1, (result.returncode, result.stdout, result.stderr)
        assert result.stderr.strip(), 'Invalid precision must produce a stderr diagnostic'
