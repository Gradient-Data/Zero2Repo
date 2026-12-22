# feature: F18
from datetime import datetime, timezone
from _helpers import isolated_workspace, local_date_bracket
from F01_helpers import f01_success
from F02_helpers import f02_refusal
from F18_helpers import (f18_convert, f18_native, f18_amount, f18_records,
                         f18_balanced)


def test_f18_t01():
    with isolated_workspace() as ws:
        records, output = f18_records(ws,
            'Date;Posted Date;Description;Code;Amount;Cost;Total;Note\n'
            '14/03/2022;15/03/2022;Securities;ZX;3 ITEM;12 USD;;receipt\n',
            ['--input-date-format', '%d/%m/%Y', '--csv-separator', ';'])
        assert len(records) == 1
        tx = records[0]
        assert (tx['date'], tx['posted'], tx['payee'], tx['code'], tx['note'], tx['state']) == (
            '2022/03/14', '2022/03/15', 'Securities', 'ZX', 'receipt', '*')
        amount, cost = dict(tx['posts'])['Expenses:Unknown'].split(' @@ ')
        assert f18_amount(amount) == ('ITEM', 3)
        assert f18_amount(cost) == ('USD', 12)
        f18_balanced(ws, output, [('Expenses:Unknown', 'ITEM', 3, False),
                                  ('Equity:Unknown', 'USD', -12, False)])
        # Each sign-bearing column has its own observable financial meaning.
        for column, value, expected in [('Amount', '-7', -7), ('Credit', '8', 8),
                ('Credit', '-9', -9), ('Debit', '11', -11), ('Debit', '-13', -13)]:
            records, output = f18_records(ws,
                f'Date,Payee,{column}\n2022-03-14,Signs,{value}\n',
                journal='D 1.00 USD\n')
            assert len(records) == 1
            assert f18_amount(dict(records[0]['posts'])['Expenses:Unknown']) == ('USD', expected)
            f18_balanced(ws, output, [('Expenses:Unknown', 'USD', expected, False),
                                      ('Equity:Unknown', 'USD', -expected, False)])
        records, output = f18_records(ws,
            'Date,Payee,Amount,Cost,Total\n2022-03-14,Target,10 USD,10 USD,-10 USD\n')
        posts = dict(records[0]['posts'])
        assert f18_amount(posts['Expenses:Unknown']) == ('USD', 10)  # redundant cost is absent
        amount, target = posts['Equity:Unknown'].split(' = ')
        assert f18_amount(amount) == ('USD', -10)
        assert f18_amount(target) == ('USD', -10)
        f18_balanced(ws, output, [('Expenses:Unknown', 'USD', 10, False),
                                  ('Equity:Unknown', 'USD', -10, False)])


def test_f18_t02():
    with isolated_workspace() as ws:
        good = 'Date,Payee,Amount,Credit,Debit\n2022-03-14,Valid,5 USD,,\n'
        assert len(f18_native(f01_success(f18_convert(ws, good)))) == 1
        for row in ['2022-03-14,Conflict,5 USD,6 USD,',
                    '2022-03-14,Conflict,5 USD,,7 USD',
                    '2022-03-14,Conflict,,6 USD,7 USD',
                    'nonsense,Bad date,5 USD,,',
                    '2022-03-14,Bad amount,nonsense,,']:
            result = f18_convert(ws, good.splitlines()[0] + '\n' + row + '\n')
            f02_refusal(result)
            assert str(ws.root / 'records.csv') in result.stderr
            assert row in result.stderr


def test_f18_t03():
    with isolated_workspace() as ws:
        csv = 'Date,Payee,Amount,Branch,Reference\n2022-03-14,Unclassified,17 USD,"North, ""Annex""",R-52\n'
        for options, account, value in [([], 'Equity:Unknown', 17),
                (['--account', 'Assets:Checking'], 'Assets:Checking', 17),
                (['--account', 'Assets:Checking', '--invert'], 'Assets:Checking', -17)]:
            records, output = f18_records(ws, csv, options)
            assert len(records) == 1
            tx = records[0]
            assert tx['tags']['Branch'] == 'North, "Annex"'
            assert tx['tags']['Reference'] == 'R-52'
            assert sorted(p[0] for p in tx['posts']) == sorted(['Expenses:Unknown', account])
            assert f18_amount(dict(tx['posts'])['Expenses:Unknown']) == ('USD', value)
            f18_balanced(ws, output, [('Expenses:Unknown', 'USD', value, False),
                                      (account, 'USD', -value, False)])


def test_f18_t04():
    with isolated_workspace() as ws:
        journal = ('account Expenses:Groceries\n    payee Market\n\n'
                   'payee Market\n    alias RAW STORE\n\n'
                   '2021-01-01 Historical Cafe\n    Expenses:Meals  4 USD\n    Assets:Bank\n')
        csv = ('Date,Payee,Amount\n2022-03-14,RAW STORE 123,6 USD\n'
               '2022-03-15,Historical Cafe,9 USD\n')
        for options, historical in [([], 'Expenses:Unknown'),
                                    (['--auto-match'], 'Expenses:Meals')]:
            records, _ = f18_records(ws, csv, ['--account', 'Assets:Bank', *options], journal)
            assert [(t['payee'], next(a for a, _ in t['posts'] if a != 'Assets:Bank')) for t in records] == [
                ('Market', 'Expenses:Groceries'), ('Historical Cafe', historical)]


def test_f18_t05():
    with isolated_workspace(timezone='UTC') as ws:
        # FP-18.04 identifies original record text, not only parsed field values.
        rows = ['2022-03-14,First,6 USD', '2022-03-14,"First",6 USD']
        result = f18_convert(ws, 'Date,Payee,Amount\n' + '\n'.join(rows) + '\n', ['--rich-data'])
        records = f18_native(f01_success(result))
        assert len(records) == 2
        before, after = local_date_bracket(result, timezone.utc)
        identities = []
        for tx, row in zip(records, rows):
            assert tx['tags']['CSV'] == row
            imported = datetime.strptime(tx['tags']['Imported'], '%Y/%m/%d').date()
            assert before <= imported <= after
            identity = tx['tags']['UUID']
            assert identity and '\n' not in identity
            identities.append(identity)
        assert len(set(identities)) == len(rows)


def test_f18_t06():
    with isolated_workspace() as ws:
        header = 'Date,Payee,Amount\n'
        known = '2022-03-14,Known,6 USD\n'
        fresh = '2022-03-15,Fresh,9 USD\n'
        records, history = f18_records(ws, header + known, ['--rich-data'])
        assert len(records) == 1
        identity = records[0]['tags']['UUID']
        baseline, _ = f18_records(ws, header + known + fresh, ['--rich-data'])
        assert [t['payee'] for t in baseline] == ['Known', 'Fresh']
        # FP-18.04 uses the published record identifier, independently of
        # optional provenance text retained alongside it. Keep both repetitions.
        identity_only = '\n'.join(line for line in history.splitlines()
            if not line.lstrip().startswith('; CSV:')) + '\n'
        for existing in (history, identity_only):
            remaining, output = f18_records(ws, header + known + fresh, ['--rich-data'], existing)
            assert len(remaining) == 1
            assert remaining[0]['payee'] == 'Fresh'
            assert remaining[0]['tags']['UUID'] != identity
            assert f18_amount(dict(remaining[0]['posts'])['Expenses:Unknown']) == ('USD', 9)
            f18_balanced(ws, output, [('Expenses:Unknown', 'USD', 9, False),
                                      ('Equity:Unknown', 'USD', -9, False)])
