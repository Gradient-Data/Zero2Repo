# feature: F01
from fractions import Fraction
import re
from _helpers import isolated_workspace, independent_quantity, read_csv, run_cli
from F01_helpers import (f01_run, f01_success, f01_eval, f01_numeric,
    f01_fields, f01_unit_number, f01_journal, f01_report)


def test_f01_t01():
    with isolated_workspace() as ws:
        for options, amounts in [([], ['-12.34 USD', '3.5 STOCK', '-2.25', '1.5 h']),
                (['--decimal-comma'], ['-12,34 USD', '3,5 STOCK', '-2,25', '1,5 h'])]:
            journal = f01_journal(amounts)
            rows = read_csv(f01_success(f01_run(ws, [*options, 'csv', 'Assets:Sample'], journal)),
                columns=['date', 'code', 'payee', 'account', 'commodity', 'quantity', 'state', 'note'])
            # CSV numerical fields use the caller's decimal convention.
            actual = {(r['commodity'], independent_quantity(r['quantity'].replace(',', '.')
                       if options else r['quantity'])) for r in rows}
            assert len(rows) == len(amounts)
            assert actual == {('USD', Fraction('-12.34')), ('STOCK', Fraction('3.5')),
                              ('', Fraction('-2.25')), ('s', Fraction(5400))}
            expr = '{-12,34 USD}' if options else '{-12.34 USD}'
            assert f01_numeric(ws, f'quantity({expr})', options) == Fraction('-12.34')
        # Explicit format declarations select suffix output; set comparison
        # permits any order for members of the multi-commodity balance.
        header = 'commodity USD\n    format 1.00 USD\ncommodity STOCK\n    format 1.0 STOCK\n'
        output = f01_success(f01_run(ws, ['balance', 'Assets:Sample', '--flat', '--no-total',
            '--format', r'%(total)\n'], f01_journal(['12.34 USD', '3.5 STOCK', '2 USD'], header)))
        members = output.splitlines()
        assert len(members) == 2
        parsed = [re.fullmatch(r'([+-]?[0-9]+(?:\.[0-9]+)?) (USD|STOCK)', line)
                  for line in members]
        assert all(parsed), members
        assert {m[2]: independent_quantity(m[1]) for m in parsed} == {
            'USD': Fraction('14.34'), 'STOCK': Fraction('3.5')}


def test_f01_t02():
    with isolated_workspace() as ws:
        cases = [('0.1 + 0.2 - 0.3', 0),
                 ('9007199254740993 + 7 - 9007199254740992', 8),
                 ('quantity(1.2345 USD * 10000)', 12345),
                 ('quantity((1 USD / 3) * 3 - 1 USD)', 0),
                 ('quantity(7.5 USD / 2.5)', 3),
                 ('quantity(1.25 USD - 0.75 USD)', Fraction('0.5'))]
        for expression, expected in cases:
            assert f01_numeric(ws, expression) == expected, expression
        result = f01_run(ws, ['eval', '7 USD / 0'])
        assert result.returncode == 1
        assert any(line.startswith('Error:') for line in result.stderr.splitlines())


def test_f01_t03():
    with isolated_workspace() as ws:
        for expr, value, unit in [
            ('12 USD + 3 USD', 15, 'USD'), ('12 USD - 3 USD', 9, 'USD'),
            ('12 USD * 3 EUR', 36, 'USD'), ('12 USD / 3 EUR', 4, 'USD'),
            ('12 * 3 EUR', 36, 'EUR'), ('12 / 3 EUR', 4, 'EUR'),
            ('12 USD * 3', 36, 'USD'), ('12 USD / 3', 4, 'USD')]:
            assert f01_numeric(ws, f'quantity({expr})') == value, expr
            assert f01_eval(ws, f'commodity({expr})') == unit + '\n', expr
        script = '''import sys
sys.path.insert(0, 'build')
import virela
for op in ('add', 'sub'):
    a, b = virela.Amount('12 USD'), virela.Amount('3 EUR')
    try:
        result = a + b if op == 'add' else a - b
    except ArithmeticError:
        print(op + '|ArithmeticError')
    else:
        print(op + '|accepted')
for left, right in [('12 USD', '3 USD'), ('12 USD', '3')]:
    for op in ('add', 'sub'):
        a, b = virela.Amount(left), virela.Amount(right)
        value = a + b if op == 'add' else a - b
        print(str(value.number()) + '|' + str(value.commodity))
for op in ('add', 'sub'):
    a, b = virela.Amount('12'), virela.Amount('3 USD')
    value = a + b if op == 'add' else a - b
    print(str(value.number()) + '|' + str(value.commodity))
'''
        result = run_cli('/usr/bin/python3', ['-c', script], env=ws.env, product_dir=ws.product_dir)
        rows = f01_fields(f01_success(result), 2)
        assert rows[:2] == [['add', 'ArithmeticError'], ['sub', 'ArithmeticError']]
        assert [independent_quantity(row[0]) for row in rows[2:]] == [15, 9, 15, 9, 15, 9]
        assert [row[1] for row in rows[2:6]] == ['USD'] * 4
        assert [row[1] for row in rows[6:]] == ['', '']


def test_f01_t04():
    with isolated_workspace() as ws:
        for expr, value, unit in [('80 USD * 25%', 20, 'USD'),
                ('80 USD / 25%', 320, 'USD'), ('80 * 25%', 20, '%'),
                ('80 / 25%', 320, ''), ('-12 USD * 50%', -6, 'USD')]:
            assert f01_numeric(ws, f'quantity({expr})') == value
            assert f01_eval(ws, f'commodity({expr})') == unit + '\n'


def test_f01_t05():
    with isolated_workspace() as ws:
        journal = f01_journal(['2 crate', '1.5 h', '2 m'], 'C 1 crate = 12 piece\n')
        rows = f01_fields(f01_report(ws, journal,
            '%(quantity(display_amount))|%(commodity(display_amount))', ['--base']), 2)
        assert [(independent_quantity(q), unit) for q, unit in rows] == [
            (24, 'piece'), (5400, 's'), (120, 's')]
        # Explicit target conversion, including conversion back out of base units.
        converted = f01_fields(f01_report(ws, f01_journal(['24 piece'],
            'C 1 crate = 12 piece\n'), '%(quantity(display_amount))|%(commodity(display_amount))',
            ['--exchange', 'crate']), 2)
        assert [(independent_quantity(q), unit) for q, unit in converted] == [(2, 'crate')]

        # Several caller declarations compose, including negative/fractional
        # quantities. Observe stored base quantities directly, independently of
        # any conversion back to a display unit.
        chain = 'C 1 pallet = 2 crate\nC 1 crate = 3 box\nC 1 box = 5 piece\n'
        rows = read_csv(f01_success(f01_run(ws, ['--base', 'csv', 'Assets:Sample'],
            f01_journal(['2 pallet', '-0.5 pallet'], chain))),
            columns=['date', 'code', 'payee', 'account', 'commodity', 'quantity', 'state', 'note'])
        assert [(r['commodity'], independent_quantity(r['quantity'])) for r in rows] == [
            ('piece', 60), ('piece', -15)]


def test_f01_t06():
    with isolated_workspace() as ws:
        for expr, expected in [('abs(-2.75)', '2.75'), ('abs(2.75)', '2.75'),
                ('-(-2.75)', '2.75'), ('-(2.75)', '-2.75'),
                ('min(3.25, -2.75)', '-2.75'), ('max(-3.25, 2.75)', '2.75'),
                ('floor(2.75)', '2'), ('floor(-2.75)', '-3'),
                ('ceiling(2.25)', '3'), ('ceiling(-2.25)', '-2'),
                ('roundto(2.5, 0)', '3'), ('roundto(-2.5, 0)', '-3'),
                ('roundto(1.245, 2)', '1.25'), ('roundto(-1.245, 2)', '-1.25'),
                ('roundto(1.244, 2)', '1.24'), ('roundto(125, -1)', '130'),
                ('roundto(-125, -1)', '-130'), ('roundto(1250, -2)', '1300'),
                ('roundto(-1249, -2)', '-1200')]:
            assert f01_numeric(ws, expr) == Fraction(expected), expr
        for precision, expected in [('1 Z', [2, -2]),
                                    ('1.00 Z', [Fraction('2.75'), Fraction('-2.75')])]:
            journal = f01_journal(['2.759 Z', '-2.759 Z'],
                                  f'commodity Z\n    format {precision}\n')
            rows = f01_fields(f01_report(ws, journal, '%(quantity(truncate(amount)))'), 1)
            assert [independent_quantity(r[0]) for r in rows] == expected


def test_f01_t07():
    with isolated_workspace() as ws:
        for fixed, amounts, expected, truth in [
                (True, ['1.23 USD', '1.2345 USD'], ['0', '0'], ['0', '0']),
                (False, ['1.23 USD'], ['0'], ['0']),
                (False, ['1.23 USD', '1.2345 USD'], ['0.0012', '0.0012'], ['1', '1'])]:
            header = 'commodity USD\n    format 1.00 USD\n' if fixed else ''
            rows = f01_fields(f01_report(ws, f01_journal(amounts, header),
                '%(round(amount / 1000))|%((amount / 1000) ? 1 : 0)'), 2)
            assert [f01_unit_number(r[0], 'USD') for r in rows] == list(map(Fraction, expected))
            assert [independent_quantity(r[1]) for r in rows] == list(map(Fraction, truth))


def test_f01_t08():
    with isolated_workspace() as ws:
        journal = f01_journal(['1.2345 USD', '-2.3456 USD'])
        for options, values in [([], ['1.2345', '-2.3456']),
                                (['--decimal-places', '2'], ['1.23', '-2.35'])]:
            rows = f01_fields(f01_report(ws, journal,
                '%(round(amount))|%(quantity(amount * 10000))', ['--no-rounding', *options]), 2)
            assert [f01_unit_number(r[0], 'USD') for r in rows] == list(map(Fraction, values))
            assert [independent_quantity(r[1]) for r in rows] == [12345, -23456]


def test_f01_t09():
    with isolated_workspace() as ws:
        for amount, expected in [('12.75 USD', '12.75'), ('-3.25 STOCK', '-3.25'), ('8', '8')]:
            assert f01_numeric(ws, f'quantity({amount})') == Fraction(expected)
            assert f01_eval(ws, f'commodity(quantity({amount}))') == '\n'
        for a, b, expected in [(3, 8, '37.5'), (-7, 20, '-35'), (9, 4, '225')]:
            assert f01_numeric(ws, f'quantity(percent({a}, {b}))') == Fraction(expected)
            assert f01_eval(ws, f'commodity(percent({a}, {b}))') == '%\n'
