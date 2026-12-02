# feature: F15
from collections import Counter
import re
from pathlib import Path
from _helpers import (isolated_workspace, write_input, read_xml,
                      resolve_xml_references, independent_quantity, read_csv, quantity_records)
from F01_helpers import f01_run, f01_success, f01_fields, f01_unit_number
from F02_helpers import f02_refusal
from F15_helpers import (F15_HEADER, F15_JOURNAL, f15_csv, f15_native, f15_lisp,
                         f15_blocks, f15_report_records, f15_wait_report, f15_wait_file)


def test_f15_t01():
    with isolated_workspace() as ws:
        journal = F15_HEADER + '2024-01-02 Shop\n    Expenses:Food  12 USD\n    Assets:Cash\n'
        template = r'ROW|%(date)|%(account)|%(quantity(amount)*3)|%8(payee)|%-8(payee)|%(truncated("abcdefghijk", 6))\n'
        out = f01_success(f01_run(ws, ['register', 'Expenses', '--date-format', '%d.%m.%Y',
            '--register-format', template], journal))
        assert quantity_records([row[:6] for row in f01_fields(out, 7)], (3,)) == [['ROW', '02.01.2024', 'Expenses:Food', 36, '    Shop', 'Shop    ']]
        shortened = f01_fields(out, 7)[0][-1]
        assert 0 < len(shortened) <= 6 and shortened != 'abcdefghijk'
        balance = f01_success(f01_run(ws, ['balance', 'Expenses', '--flat', '--balance-format', r'B|%(account)|%(quantity(total))\n%/%/'], journal))
        assert quantity_records(f01_fields(balance, 3), (2,)) == [['B', 'Expenses:Food', 12]]
        style = r'%(ansify_if(payee, bold if color and amount > 0))\n'
        plain = f01_success(f01_run(ws, ['register', 'Expenses', '--format', style, '--no-color'], journal))
        styled = f01_success(f01_run(ws, ['register', 'Expenses', '--format', style, '--force-color'], journal))
        assert plain == 'Shop\n'
        # Read ANSI SGR state: the requested bold must be active over the
        # text. Any palette and combined/redundant SGR spelling are accepted.
        styled_match = re.fullmatch(r'((?:\x1b\[[0-9;]*m)+)Shop(?:\x1b\[[0-9;]*m)+\n', styled)
        assert styled_match, repr(styled)
        bold = False
        for parameters in re.findall(r'\x1b\[([0-9;]*)m', styled_match[1]):
            for parameter in parameters.split(';'):
                code = int(parameter or '0')
                if code in (0, 22):
                    bold = False
                elif code == 1:
                    bold = True
        assert bold, repr(styled)
        assert f01_success(f01_run(ws, ['register', 'Assets', '--format', style, '--force-color'], journal)) == 'Shop\n'
        f02_refusal(f01_run(ws, ['register', '--format', '%('], journal))


def test_f15_t02():
    with isolated_workspace() as ws:
        native = f01_success(f01_run(ws, ['print', 'Expenses:Tax', '--generated'], F15_JOURNAL))
        transactions = f15_native(native)
        assert [(d, p) for d, p, _ in transactions] == [('2024/01/02', 'Market')]
        assert Counter(transactions[0][2]) == Counter([
            ('Expenses:Food', 'USD', 12), ('Expenses:Tax', 'USD', 3), ('Assets:Cash', 'USD', -15)])
        rows = f15_csv(ws, native)
        assert Counter((r['account'], r['commodity'], r['quantity']) for r in rows) == Counter([
            ('Expenses:Food', 'USD', 12), ('Expenses:Tax', 'USD', 3), ('Assets:Cash', 'USD', -15)])


def test_f15_t03():
    with isolated_workspace() as ws:
        source = '2024/01/02    Odd spacing\n    Expenses:Food    12 USD\n    Assets:Cash\n'
        path = write_input(ws.root / 'source.virela', source)
        raw = f01_success(f01_run(ws, ['-f', path, 'print', '--raw']))
        assert raw.rstrip('\n') == source.rstrip('\n')
        automated = '= /Expenses:Food/\n    (Memo:Bonus)  (amount * 2)\n\n' + source
        plain = f01_success(f01_run(ws, ['print'], automated))
        assert 'Memo:Bonus' not in plain
        # FP-15.02: ordinary print retains complete ordinary accounting activity.
        assert [(r['date'], r['payee'], r['account'], r['commodity'], r['quantity'])
                for r in f15_csv(ws, plain)] == [
            ('2024-01-02', 'Odd spacing', 'Expenses:Food', 'USD', 12),
            ('2024-01-02', 'Odd spacing', 'Assets:Cash', 'USD', -12)]
        generated = f01_success(f01_run(ws, ['print', '--generated'], automated))
        transactions = f15_native(generated)
        assert [(d, p) for d, p, _ in transactions] == [('2024/01/02', 'Odd spacing')]
        assert Counter(transactions[0][2]) == Counter([
            ('Expenses:Food', 'USD', 12), ('Assets:Cash', 'USD', -12), ('(Memo:Bonus)', 'USD', 24)])
        rows = f15_csv(ws, generated)
        assert Counter((r['account'], r['quantity']) for r in rows) == Counter([('Expenses:Food', 12), ('Assets:Cash', -12), ('(Memo:Bonus)', 24)])


def test_f15_t04():
    with isolated_workspace() as ws:
        exported = f01_success(f01_run(ws, ['equity', 'Expenses', '--generated'], F15_JOURNAL))
        posts = [p for _, _, ps in f15_native(exported) for p in ps]
        assert Counter(posts) == Counter([('Expenses:Food', 'USD', 16), ('Expenses:Tax', 'USD', 3),
            ('Expenses:Fare', 'EUR', 7), ('Equity:Opening Balances', 'USD', -19), ('Equity:Opening Balances', 'EUR', -7)])
        rows = f15_csv(ws, exported)
        assert Counter((r['account'], r['commodity'], r['quantity']) for r in rows) == Counter(posts)


def test_f15_t05():
    with isolated_workspace() as ws:
        journal = F15_JOURNAL.replace('2024-01-06', '2024-01-01').replace('Market', 'Market, East')
        rows = f15_csv(ws, journal, selection='Expenses')
        expected = [
            ('2024-01-02', 'A1', 'Market, East', 'Expenses:Food', 'USD', 12),
            ('2024-01-02', 'A1', 'Market, East', 'Expenses:Tax', 'USD', 3),
            ('2024-01-04', 'B2', 'Travel', 'Expenses:Fare', 'EUR', 7),
            ('2024-01-01', 'C3', 'Market, East', 'Expenses:Food', 'USD', 4)]
        assert [(r['date'], r['code'], r['payee'], r['account'], r['commodity'], r['quantity']) for r in rows] == expected
        assert [r['state'] for r in rows] == ['*', '*', '!', '']

        quoted_journal = journal.replace('Market, East', 'Market, "East"')
        csv_template = ','.join('%(quoted_rfc(' + field + '))' for field in
            ['date', 'code', 'payee', 'display_account', 'commodity(scrub(display_amount))',
             'quantity(scrub(display_amount))', 'cleared ? "*" : (pending ? "!" : "")', 'join(note | xact.note)']) + r'\n'
        quoted_rows = f15_csv(ws, quoted_journal, ['--csv-format', csv_template], selection='Expenses')
        assert [(r['date'], r['code'], r['payee'], r['account'], r['commodity'], r['quantity'], r['state'])
                for r in quoted_rows] == [
            (day, code, payee.replace('Market, East', 'Market, "East"'), account, unit, quantity, state)
            for (day, code, payee, account, unit, quantity), state in zip(expected, ['*', '*', '!', ''])]


def test_f15_t06():
    journal = F15_HEADER + '''2024-01-02 * Shop & Sons
    ; Project: Alpha
    Expenses:Food  12 USD
    Assets:Cash
    (Memo:Track)  3 USD

2024-01-04 ! Stock
    Assets:Stock  2 AAA {5 USD} [2024-01-01] (lotnote)
    Assets:Cash  -2 AAA {5 USD} [2024-01-01] (lotnote)

2024-01-03 Unmarked
    Expenses:Food  4 USD
    Assets:Cash
'''
    with isolated_workspace() as ws:
        root = read_xml(f01_success(f01_run(ws, ['xml', '--lots'], journal)))
        assert root.tag == 'virela'
        pairs = resolve_xml_references(root, target_path='./accounts//account', id_attribute='id',
            reference_path='./transactions/transaction/postings/posting/account', reference_attribute='ref')
        assert len(pairs) == 7
        for reference, account in pairs:
            assert reference.findtext('name') == account.findtext('fullname')
        txns = root.findall('./transactions/transaction')
        assert [(t.findtext('date'), t.findtext('payee'), t.get('state')) for t in txns] == [
            ('2024/01/02', 'Shop & Sons', 'cleared'), ('2024/01/04', 'Stock', 'pending'), ('2024/01/03', 'Unmarked', None)]
        expected = [[('Expenses:Food', 'USD', 12), ('Assets:Cash', 'USD', -12), ('Memo:Track', 'USD', 3)],
                    [('Assets:Stock', 'AAA', 2), ('Assets:Cash', 'AAA', -2)],
                    [('Expenses:Food', 'USD', 4), ('Assets:Cash', 'USD', -4)]]
        for transaction, want in zip(txns, expected):
            posts = transaction.findall('./postings/posting')
            assert [(p.findtext('./account/name'), p.findtext('./post-amount/amount/commodity/symbol'),
                independent_quantity(p.findtext('./post-amount/amount/quantity'))) for p in posts] == want
            assert all(p.get('state') == transaction.get('state') for p in posts)
        assert txns[0].findtext('./metadata/value[@key="Project"]/string') == 'Alpha'
        assert {p.findtext('./account/name'): p.get('virtual') for p in txns[0].findall('./postings/posting')} == {'Expenses:Food': None, 'Assets:Cash': None, 'Memo:Track': 'true'}
        lot = root.find('./commodities/commodity[symbol="AAA"]/annotation')
        assert lot is not None
        assert lot.findtext('./price/commodity/symbol') == 'USD'
        assert independent_quantity(lot.findtext('./price/quantity')) == 5
        assert lot.findtext('date') == '2024/01/01'
        assert lot.findtext('tag') == 'lotnote'


def test_f15_t07():
    journal = F15_JOURNAL.replace('2024-01-06', '2024-01-01')
    with isolated_workspace() as ws:
        # lisp.md exposes source locations as well as typed positional fields.
        path = write_input(ws.root / 'activity.virela', journal)
        data = f15_lisp(f01_success(f01_run(ws, ['-f', path, 'lisp', 'Expenses:Food',
            '--lisp-date-format', '%Y-%m-%d'])))
        headers = [i for i, line in enumerate(journal.splitlines(), 1) if re.match(r'^2024-', line)]
        food_lines = [i for i, line in enumerate(journal.splitlines(), 1) if line.startswith('    Expenses:Food ')]
        assert len(data) == 2
        for transaction, header, posting_line in zip(data, [headers[0], headers[2]], food_lines):
            assert transaction[0][0] in ('string', 'symbol')
            assert Path(transaction[0][1]).resolve() == path.resolve()
            assert type(transaction[1]) is int and transaction[1] == header
            assert len(transaction[5:]) == 1
            post = transaction[5]
            assert type(post[0]) is int and post[0] == posting_line
        def string(value):
            assert isinstance(value, tuple) and value[0] == 'string', value
            return value[1]
        assert [(string(t[2]), string(t[3]), string(t[4]),
                 [(string(p[1]), f01_unit_number(string(p[2]), 'USD'), p[3]) for p in t[5:]]) for t in data] == [
            ('2024-01-02', 'A1', 'Market', [('Expenses:Food', 12, ('symbol', 't'))]),
            ('2024-01-01', 'C3', 'Market', [('Expenses:Food', 4, ('symbol', 'nil'))])]
        for option, values in [('--amount-data', [12, 4]), ('--total-data', [12, 16])]:
            out = f01_success(f01_run(ws, ['register', 'Expenses:Food', option], journal))
            records = [line.split(' ') for line in out.splitlines()]
            assert all(len(r) == 2 for r in records), out
            assert [(r[0], independent_quantity(r[1])) for r in records] == list(zip(['2024-01-02', '2024-01-01'], values))
            assert len(records) == 2


def test_f15_t08():
    with isolated_workspace() as ws:
        capture = ws.root / 'pager-capture'
        pager = write_input(ws.root / 'pager', '#!/bin/sh\ncat > "' + str(capture) + '.pending"\nmv "' + str(capture) + '.pending" "' + str(capture) + '"\n', mode=0o755)
        args = ['register', 'Expenses:Food', '--format', r'%(account)|%(quantity(amount))\n']
        expected = [('Expenses:Food', 12), ('Expenses:Food', 4)]
        assert f01_success(f01_run(ws, [*args, '--pager', pager, '--force-pager'], F15_JOURNAL)) == ''
        f15_wait_report(capture, expected)
        capture.unlink()
        assert f15_report_records(f01_success(f01_run(ws, [*args, '--pager', pager, '--force-pager', '--no-pager'], F15_JOURNAL))) == expected
        assert not capture.exists()
        for pager_options in [[], ['--pager', pager, '--force-pager']]:
            destination = ws.root / ('combined' if pager_options else 'output')
            assert f01_success(f01_run(ws, [*args, *pager_options, '--output', destination], F15_JOURNAL)) == ''
            f15_wait_file(destination, expected)
            assert not capture.exists()


def test_f15_t09():
    with isolated_workspace() as ws:
        journal = F15_JOURNAL.replace('2024-01-06', '2024-01-01')
        rows = f15_csv(ws, journal)
        assert len(rows) == 7
        assert Counter((r['account'], r['commodity'], r['quantity']) for r in rows) == Counter([
            ('Expenses:Food', 'USD', 12), ('Expenses:Tax', 'USD', 3), ('Assets:Cash', 'USD', -15),
            ('Expenses:Fare', 'EUR', 7), ('Assets:Cash', 'EUR', -7), ('Expenses:Food', 'USD', 4), ('Assets:Cash', 'USD', -4)])
        assert [r['date'] for r in rows] == ['2024-01-02']*3 + ['2024-01-04']*2 + ['2024-01-01']*2
        for command in ['csv', 'print']:
            exported = f01_success(f01_run(ws, [command, '--anon', '--generated', '--date-format', '%Y-%m-%d'], journal))
            anonymous = (f15_csv(ws, exported) if command == 'print' else
                read_csv(exported, columns=['date', 'code', 'payee', 'account', 'commodity', 'quantity', 'state', 'note'],
                         converters={'quantity': independent_quantity}))
            assert len(anonymous) == len(rows)
            # Row identities must be a bijection; individually valid duplicates
            # cannot replace omitted activity while preserving only the count.
            assert [(r['date'], r['quantity']) for r in anonymous] == [
                (r['date'], r['quantity']) for r in rows]
            account_map, payee_map, unit_map, payee_sources = {}, {}, {}, {}
            # Each row's date and signed quantity identify its meaning independently.
            original = {(r['date'], r['quantity']): r for r in rows}
            for row in anonymous:
                key = (row['date'], row['quantity'])
                before = original[key]
                for field, mapping in [('account', account_map)]:
                    assert row[field] != before[field]
                    assert mapping.setdefault(before[field], row[field]) == row[field]
                assert row['payee'] != before['payee']
                assert payee_map.setdefault(before['date'], row['payee']) == row['payee']
                # One source payee may receive a new alias in each transaction;
                # aliases must still distinguish different source payees.
                assert payee_sources.setdefault(row['payee'], before['payee']) == before['payee']
                assert unit_map.setdefault(before['commodity'], row['commodity']) == row['commodity']
                assert row['state'] == before['state']
            assert len(set(account_map.values())) == len(account_map)
            assert len(set(unit_map.values())) == len(unit_map)
            assert all(name not in exported for name in [*account_map, *(r['payee'] for r in rows)])


def test_f15_t10():
    with isolated_workspace() as ws:
        journal = F15_JOURNAL.replace('7 EUR', '7 USD')
        args = ['print', '--hashes', 'sha512']
        signed = f01_success(f01_run(ws, args, journal))
        blocks = f15_blocks(signed)
        assert len(blocks) == 3
        for block in blocks:
            hashes = re.findall(r'^    ; Hash: (.*)$', block, re.M)
            assert len(hashes) == 1
            assert re.fullmatch(r'[0-9a-f]+', hashes[0])
        # Independently verify accounting content, then verify each intact chain.
        expected = f15_csv(ws, journal)
        assert [(r['account'], r['quantity']) for r in expected] == [
            ('Expenses:Food', 12), ('Expenses:Tax', 3), ('Assets:Cash', -15),
            ('Expenses:Fare', 7), ('Assets:Cash', -7), ('Expenses:Food', 4), ('Assets:Cash', -4)]
        assert [{k: v for k, v in r.items() if k != 'note'} for r in f15_csv(ws, signed, ['--hashes', 'sha512'])] == [{k: v for k, v in r.items() if k != 'note'} for r in expected]
        alternate = f01_success(f01_run(ws, args, journal.replace('12 USD', '13 USD')))
        assert len(f15_blocks(alternate)) == 3
        assert [{k: v for k, v in r.items() if k != 'note'} for r in f15_csv(ws, alternate, ['--hashes', 'sha512'])] == [{k: v for k, v in r.items() if k != 'note'} for r in f15_csv(ws, journal.replace('12 USD', '13 USD'))]
        # FP-15.07: keep the alternate's balanced accounting edit but retain
        # the original first fingerprint, without requiring explicit amounts.
        hash_line = re.search(r'^    ; Hash: [0-9a-f]+$', blocks[0], re.M)[0]
        changed = re.sub(r'^    ; Hash: [0-9a-f]+$', lambda _: hash_line,
                         alternate, count=1, flags=re.M)
        unsigned = re.sub(r'^    ; Hash: [0-9a-f]+\n', '', changed, flags=re.M)
        assert [(r['account'], r['commodity'], r['quantity']) for r in f15_csv(ws, unsigned)] == [
            ('Expenses:Food', 'USD', 13), ('Expenses:Tax', 'USD', 3), ('Assets:Cash', 'USD', -16),
            ('Expenses:Fare', 'USD', 7), ('Assets:Cash', 'USD', -7),
            ('Expenses:Food', 'USD', 4), ('Assets:Cash', 'USD', -4)]
        # Signing and requested amount materialization must compose.
        materialized = f01_success(f01_run(ws, [*args, '--generated'], journal))
        assert len(f15_blocks(materialized)) == 3
        assert all(len(re.findall(r'^    ; Hash: [0-9a-f]+$', b, re.M)) == 1
                   for b in f15_blocks(materialized))
        assert [{k: v for k, v in r.items() if k != 'note'}
                for r in f15_csv(ws, materialized, ['--hashes', 'sha512'])] == [
            {k: v for k, v in r.items() if k != 'note'} for r in expected]
        splice = f15_blocks(alternate)[0] + '\n\n' + '\n\n'.join(blocks[1:]) + '\n'
        deep_splice = '\n\n'.join(f15_blocks(alternate)[:2] + blocks[2:]) + '\n'
        for broken in [changed, '\n\n'.join([blocks[1], blocks[0], blocks[2]]) + '\n', splice, deep_splice]:
            refused = f01_run(ws, args, broken)
            assert refused.returncode > 0, (refused.stdout, refused.stderr)
            assert any(line.startswith('Error:') for line in refused.stderr.splitlines()), refused.stderr


def test_f15_t11():
    with isolated_workspace() as ws:
        options = ['--columns', '40', '--account-width', '20', '--amount-width', '10', '--no-color']
        out = f01_success(f01_run(ws, ['select', 'amount * 2, account from posts where account =~ /Expenses:Food/', *options], F15_JOURNAL))
        # Explicit selected widths give fixed column carriers; padding itself is not judged.
        lines = out.splitlines()
        assert all(len(line) == 31 and line[10] == ' ' for line in lines), lines
        assert [(f01_unit_number(line[:10].strip(), 'USD'), line[11:31].strip()) for line in lines] == [(24, 'Expenses:Food'), (8, 'Expenses:Food')]
        out = f01_success(f01_run(ws, ['select', 'account, amount * 3 from posts where account =~ /Expenses:Food/', *options], F15_JOURNAL))
        lines = out.splitlines()
        assert all(len(line) == 31 and line[20] == ' ' for line in lines), lines
        assert [(line[:20].strip(), f01_unit_number(line[21:31].strip(), 'USD')) for line in lines] == [('Expenses:Food', 36), ('Expenses:Food', 12)]
        out = f01_success(f01_run(ws, ['select', 'amount * 2 from posts', '--amount-width', '12', '--no-color'], F15_JOURNAL))
        assert len(out.splitlines()) == 7
        assert all(len(line) == 12 for line in out.splitlines()), out
        assert [(line.strip().rsplit(' ', 1)[1], independent_quantity(line.strip().rsplit(' ', 1)[0])) for line in out.splitlines()] == [('USD',24),('USD',6),('USD',-30),('EUR',14),('EUR',-14),('USD',8),('USD',-8)]
