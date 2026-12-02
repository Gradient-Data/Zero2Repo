# feature: F19
from collections import Counter
from _helpers import isolated_workspace, snapshot_bytes, write_input
from F01_helpers import f01_success
from F02_helpers import f02_refusal
from F03_helpers import f03_run
from F18_helpers import f18_native
from F19_helpers import f19_draft, f19_accounting


HISTORY = '''2023-09-01 Market
    Expenses:Early  8 USD
    Assets:Wallet

2022-01-01 Market
    Expenses:Food  12 USD
    Expenses:Tax  3 USD
    Assets:Checking
'''
LAST = [('Expenses:Food', 'USD', 12), ('Expenses:Tax', 'USD', 3),
        ('Assets:Checking', 'USD', -15)]


def test_f19_t01():
    with isolated_workspace() as ws:
        # The last entry has the older date, separating file order from date order.
        output = f01_success(f19_draft(ws, HISTORY, ['2024-02-07', 'Market']))
        tx, = f18_native(output)
        assert (tx['date'], tx['payee']) == ('2024/02/07', 'Market')
        assert Counter(p[0] for p in tx['posts']) == Counter(p[0] for p in LAST)
        f19_accounting(ws, output, LAST)
        sole = '2021-02-03 Corner Market\n    Expenses:Food  9 USD\n    Assets:Cash\n'
        output = f01_success(f19_draft(ws, sole, ['Corner']))
        tx, = f18_native(output)
        assert tx['payee'] == 'Corner Market'
        f19_accounting(ws, output, [('Expenses:Food', 'USD', 9), ('Assets:Cash', 'USD', -9)])
        output = f01_success(f19_draft(ws, HISTORY, ['Market', 'Food', '21', 'Checking']))
        tx, = f18_native(output)
        f19_accounting(ws, output, [('Expenses:Food', 'USD', 21), ('Assets:Checking', 'USD', -21)])


def test_f19_t02():
    with isolated_workspace() as ws:
        for arguments, expected in [
            (['Market', 'to', 'Food', '23', 'from', 'Checking'],
             [('Expenses:Food', 'USD', 23), ('Assets:Checking', 'USD', -23)]),
            (['Market', 'to', 'Expenses:Books', '19 USD', 'from', 'Assets:Savings'],
             [('Expenses:Books', 'USD', 19), ('Assets:Savings', 'USD', -19)])]:
            output = f01_success(f19_draft(ws, HISTORY, arguments))
            tx, = f18_native(output)
            assert Counter(p[0] for p in tx['posts']) == Counter(p[0] for p in expected)
            f19_accounting(ws, output, expected)
        output = f01_success(f19_draft(ws, 'D 1.00 EUR\n',
            ['New purchase', 'to', 'Expenses:Books', '17', 'from', 'Assets:Cash']))
        tx, = f18_native(output)
        assert tx['payee'] == 'New purchase'
        f19_accounting(ws, output, [('Expenses:Books', 'EUR', 17), ('Assets:Cash', 'EUR', -17)])


def test_f19_t03():
    with isolated_workspace() as ws:
        source = write_input(ws.root / 'readonly-history.virela', HISTORY)
        before = snapshot_bytes([source])
        for command in ['xact', 'entry', 'draft']:
            result = f03_run(ws, ['--now', '2024-05-15', '-f', source, command, 'Market'])
            f19_accounting(ws, f01_success(result), LAST)
            assert snapshot_bytes([source]) == before
        for arguments in [['2024-02-07'], ['Unmatched payee']]:
            result = f03_run(ws, ['--now', '2024-05-15', '-f', source, 'xact', *arguments])
            f02_refusal(result)
            assert snapshot_bytes([source]) == before


def test_f19_t04():
    history = '''2023-06-01 * (OLD) Corner Market
    ; receipt
    ; Project: Orchard
    ; UUID: imported-abc
    Expenses:Food  12 USD
    Expenses:Tax  3 USD
    Assets:Checking
'''
    with isolated_workspace() as ws:
        output = f01_success(f19_draft(ws, history, ['Corner Market']))
        tx = f19_accounting(ws, output, LAST)
        assert (tx.findtext('date'), tx.findtext('payee'), tx.findtext('code')) == (
            '2024/05/15', 'Corner Market', 'OLD')
        assert 'receipt' in [line.strip() for line in tx.findtext('note').splitlines()]
        assert {v.get('key'): v.findtext('string') for v in tx.findall('metadata/value')} == {
            'Project': 'Orchard'}
        assert tx.get('state') is None
        assert all(p.get('state') is None for p in tx.findall('postings/posting'))
        # Replacing code alone keeps the ordinary note and metadata.
        code_output = f01_success(f19_draft(ws, history, ['Corner Market', 'code', 'NEW']))
        changed = f19_accounting(ws, code_output, LAST)
        assert changed.findtext('code') == 'NEW'
        assert changed.findtext('note') == tx.findtext('note')
        assert changed.findtext("metadata/value[@key='Project']/string") == 'Orchard'
        output = f01_success(f19_draft(ws, history,
            ['Corner Market', 'code', 'OTHER', 'note', 'replacement']))
        replaced = f19_accounting(ws, output, LAST)
        assert replaced.findtext('code') == 'OTHER'
        note_lines = [line.strip() for line in replaced.findtext('note').splitlines()]
        assert 'replacement' in note_lines
        assert 'receipt' not in note_lines
        assert replaced.find("metadata/value[@key='UUID']") is None
        assert all(p.get('state') is None for p in replaced.findall('postings/posting'))
