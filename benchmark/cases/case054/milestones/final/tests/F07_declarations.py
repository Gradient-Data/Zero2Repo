# feature: F07
from _helpers import isolated_workspace, independent_quantity, quantity_records
from F01_helpers import f01_run, f01_success, f01_fields
from F03_helpers import f03_journal
from F07_helpers import (f07_run, f07_rows, f07_clean, f07_warning,
                         f07_refusal)


def test_f07_t01():
    header = '''account Assets
    account Wallet
        alias purse
commodity TOKEN
    alias TOK
payee Purchase
tag Purpose
alias short=Assets
alias short:Exact=Expenses:Special
alias repeat=short
'''
    names = ['purse', 'short:Leaf', 'short:Exact', 'Other:short', 'repeat']
    journal = header + ''.join(f03_journal(i, account=a, unit='TOK')
                                for i, a in enumerate(names, 1))
    with isolated_workspace() as ws:
        rows = f07_rows(ws, journal)
        assert [r[0] for r in rows[::2]] == ['Assets:Wallet', 'Assets:Leaf',
            'Expenses:Special', 'Other:short', 'short']
        assert {r[2] for r in rows} == {'TOKEN'}
        assert [independent_quantity(r[3]) for r in rows[::2]] == list(range(1, 6))
        disabled = f07_rows(ws, journal, ['--no-aliases'])
        assert [r[0] for r in disabled[::2]] == names
        declared = '''account Assets
    account Wallet
account Equity:Funding
commodity TOKEN
payee Journal purchase
tag Purpose
'''+f03_journal(account='Assets:Wallet') .replace('    Assets:', '    ; Purpose: saved\n    Assets:')
        f07_clean(f07_run(ws, declared, ['--pedantic', '--check-payees']))


def test_f07_t02():
    header = 'alias A=B:A\nalias B=C:B\nalias C=D:C\n'
    journal = header + f03_journal(account='A') + f03_journal(account='Root:A')
    with isolated_workspace() as ws:
        rows = f07_rows(ws, journal, ['--recursive-aliases'])
        assert [r[0] for r in rows[::2]] == ['D:C:B:A', 'Root:D:C:B:A']
        protected = 'alias Cash=Assets:Cash\n' + f03_journal(account='Assets:Cash:Reserve')
        assert f07_rows(ws, protected, ['--recursive-aliases'])[0][0] == 'Assets:Cash:Reserve'
        cycle = 'alias first=second\nalias second=first\n' + f03_journal(account='first')
        f07_refusal(f07_run(ws, cycle, ['--recursive-aliases']))


def test_f07_t03():
    journal = ('apply account Household\n' + f03_journal(account='Expenses:Food') +
               'end apply account\n' + f03_journal(account='Expenses:Food'))
    with isolated_workspace() as ws:
        rows = f07_rows(ws, journal)
        assert [r[0] for r in rows] == ['Household:Expenses:Food',
            'Household:Equity:Funding', 'Expenses:Food', 'Equity:Funding']


def test_f07_t04():
    journal = '''payee Canonical Shop
    alias Shop Pattern
payee Identified Shop
    uuid shop-id
account Expenses:Groceries
    payee Canonical Shop
    payee Identified Shop
'''
    journal += f03_journal(payee='Shop Pattern', account='Expenses:Unknown')
    journal += f03_journal(payee='Shop Pattern', account='Expenses:Explicit')
    journal += f03_journal(payee='Opaque\n    ; UUID: shop-id', account='Expenses:Unknown')
    with isolated_workspace() as ws:
        rows = f07_rows(ws, journal)
        assert [(r[0], r[1]) for r in rows[::2]] == [
            ('Expenses:Groceries', 'Canonical Shop'),
            ('Expenses:Explicit', 'Canonical Shop'),
            ('Expenses:Groceries', 'Identified Shop')]


def test_f07_t05():
    declarations = 'account Assets:Chosen:Leaf\naccount Equity:Funding\ncommodity TOKEN\ntag Purpose\n'
    activity = f03_journal().replace('    Assets:', '    ; Purpose: saved\n    Assets:')
    with isolated_workspace() as ws:
        expected = f07_clean(f07_run(ws, declarations + activity, ['--pedantic']))
        # FP-07.04: warnings preserve reportable accounting data. Establish its
        # content independently before using this result for mode comparisons.
        assert expected == [
            ['Assets:Chosen:Leaf', 'Journal purchase', 'TOKEN', 7],
            ['Equity:Funding', 'Journal purchase', 'TOKEN', -7]]
        for missing in ['account Assets:Chosen:Leaf\n', 'commodity TOKEN\n', 'tag Purpose\n']:
            journal = declarations.replace(missing, '') + activity
            assert f07_warning(f07_run(ws, journal, ['--strict'])) == expected
            f07_refusal(f07_run(ws, journal, ['--pedantic']))
        # An undeclared payee alone does not trigger ordinary checking.
        assert f07_clean(f07_run(ws, declarations + activity, ['--strict'])) == expected
        assert f07_warning(f07_run(ws, declarations + activity,
                                 ['--strict', '--check-payees'])) == expected
        f07_refusal(f07_run(ws, declarations + activity, ['--pedantic', '--check-payees']))
        f07_clean(f07_run(ws, 'payee Journal purchase\n' + declarations + activity,
                          ['--pedantic', '--check-payees']))
        for flag in ['--strict-commodity', '--pedantic-commodity']:
            assert f07_clean(f07_run(ws, 'commodity TOKEN\n' + activity, [flag])) == expected
        assert f07_warning(f07_run(ws, activity, ['--strict-commodity'])) == expected
        f07_refusal(f07_run(ws, activity, ['--pedantic-commodity']))


def test_f07_t06():
    with isolated_workspace() as ws:
        activity = f03_journal(amount=7)
        # Standalone conditions see exactly the prefix already read.
        passing = activity + 'assert account("Assets:Chosen:Leaf").total == 7 TOKEN\n' + activity
        assert len(f07_rows(ws, passing)) == 4
        for kind in ['check', 'assert']:
            scenarios = [
                activity + kind + ' account("Assets:Chosen:Leaf").total == 8 TOKEN\n',
                'account Assets:Chosen:Leaf\n    '+kind+' amount < 5 TOKEN\n' + activity,
                'tag Rating\n    '+kind+" value == 'good'\n" + activity.replace(
                    '    Assets:', '    ; Rating: bad\n    Assets:')]
            for journal in scenarios:
                result = f07_run(ws, journal)
                if kind == 'check':
                    assert f07_warning(result)[0][3] == 7
                else:
                    f07_refusal(result)
            valid = ('tag Rating\n    '+kind+" value == 'good'\n" + activity.replace(
                '    Assets:', '    ; :Rating:\n    Assets:'))
            assert f07_clean(f07_run(ws, valid))[0][3] == 7
            good = ('account Assets:Chosen:Leaf\n    '+kind+' amount == 7 TOKEN\n'
                    'tag Rating\n    '+kind+" value == 'good'\n" + activity.replace(
                        '    Assets:', '    ; Rating: good\n    Assets:'))
            assert f07_clean(f07_run(ws, good))[0][3] == 7


def test_f07_t07():
    journal = '''account Assets
    note Reserve account
    ; Region: north
account Assets:Override
    ; Region: south
'''+f03_journal(account='Assets:Inherited')+f03_journal(account='Assets:Override')
    with isolated_workspace() as ws:
        result = f01_run(ws, ['balance', 'Assets', '--flat', '--no-total', '--format',
            r'%(account)|%(tag("Region"))|%(note)\n'], journal)
        rows = f01_fields(f01_success(result), 3)
        assert {r[0]: r[1] for r in rows} == {'Assets:Inherited': 'north', 'Assets:Override': 'south'}
        note = f01_run(ws, ['register', 'Assets:Inherited', '--format',
            r'%(account("Assets").note)\n'], journal)
        assert f01_success(note) == 'Reserve account\n'


def test_f07_t08():
    header = 'account Assets:Chosen:Leaf\naccount Equity:Funding\ncommodity TOKEN\n'
    journal = header + '''= /Assets:Chosen:Leaf/
    (Generated:%(account))  2 TOKEN

'''+f03_journal().replace('    Assets:',
        '    ; UUID: identity-73\n    Assets:').replace(
        '  7 TOKEN', '  7 TOKEN ; Payee: Posting Shop\n    ; Value:: 21 TOKEN')
    with isolated_workspace() as ws:
        rows = f07_clean(f07_run(ws, journal, ['--pedantic']))
        assert ['Generated:Assets:Chosen:Leaf', 'Journal purchase', 'TOKEN', 2] in rows
        assert ['Assets:Chosen:Leaf', 'Posting Shop', 'TOKEN', 7] in rows
        result = f01_run(ws, ['--pedantic', 'register', '^Assets:Chosen:Leaf$', '--market',
            '--format', r'%(quantity(display_amount))|%(tag("UUID"))\n'], journal)
        assert quantity_records(f01_fields(f01_success(result), 2), (0,)) == [[21, 'identity-73']]
        f07_refusal(f07_run(ws, journal.replace('(Generated:%(account))',
                                                '(Generated:Literal)'), ['--pedantic']))
        # FP-07.07: valid fingerprints are exempt from tag declaration.
        # Obtain a valid fingerprint through the public signing shell so eager
        # and verification-on-request readers both receive valid input.
        import re
        signed = f01_success(f01_run(ws, ['print', '--hashes', 'sha512'], f03_journal()))
        hashes = re.findall(r'^    ; Hash: ([0-9a-f]+)$', signed, re.M)
        assert len(hashes) == 1
        result = f01_run(ws, ['--pedantic', 'register', '--format',
            r'%(account)|%(quantity(amount))|%(tag("Hash"))\n'], header + signed)
        assert not result.stderr, result.stderr
        assert quantity_records(f01_fields(f01_success(result), 3), (1,)) == [
            ['Assets:Chosen:Leaf', 7, hashes[0]], ['Equity:Funding', -7, hashes[0]]]
        # Ordinary metadata remains subject to checking, despite exemptions.
        f07_refusal(f07_run(ws, journal.replace('; UUID:', '; Ordinary:'), ['--pedantic']))


def test_f07_t09():
    header = ('account Assets:Chosen:Leaf\naccount Equity:Funding\n'
              'commodity TOKEN\n    format 1.00 TOKEN\n')
    with isolated_workspace() as ws:
        assert f07_clean(f07_run(ws, header+f03_journal(amount='1.25'),
                                ['--pedantic']))[0][3] == independent_quantity('1.25')
        journal = header+f03_journal(amount='1.257')
        assert independent_quantity(f07_warning(f07_run(ws, journal, ['--strict']))[0][3]) == independent_quantity('1.257')
        f07_refusal(f07_run(ws, journal, ['--pedantic']))
