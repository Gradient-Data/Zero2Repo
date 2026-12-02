# feature: F20
"""Acceptance of accounting access and Python calculation extensions.

Binding probes return every checked outcome; the parent requires the complete
sequence so a successful process exit before the probes run cannot pass.
"""
from _helpers import isolated_workspace, write_input, quantity_records
from F01_helpers import f01_run, f01_success, f01_fields
from F02_helpers import f02_refusal
from F20_helpers import f20_python


def test_f20_t01():
    with isolated_workspace() as ws:
        journal = '''2020-01-06 * Orchard
    ; harvest note
    ; Batch: winter
    Expenses:Fruit  12.50 USD
        ; Basket: green
    Assets:Cash

2020-01-07 ! Market
    Expenses:Grain  3 USD
    Assets:Cash
'''
        path = write_input(ws.root / 'access.virela', journal)
        assert f20_python(ws, f'''
for reader, source in [(virela.read_journal, {str(path)!r}),
                       (virela.read_journal_from_string, {journal!r})]:
    j = reader(source)
    xs = list(j.xacts)
    checks.append(bool([x.payee for x in j] == ['Orchard', 'Market']))
    checks.append(bool(len(xs) == 2))
    checks.append(bool(xs[0].date == date(2020, 1, 6)))
    checks.append(bool(xs[1].date == date(2020, 1, 7)))
    checks.append(bool(xs[0].state == virela.State.Cleared))
    checks.append(bool(xs[1].state == virela.State.Pending))
    checks.append(bool('harvest note' in xs[0].note))
    checks.append(bool(xs[0].has_tag('Batch')))
    checks.append(bool(str(xs[0].get_tag('Batch')) == 'winter'))
    ps = list(xs[0].posts)
    checks.append(bool([(str(p.account), quantity(p.amount), p.amount.commodity.symbol) for p in ps] == [
        ('Expenses:Fruit', Decimal('12.50'), 'USD'),
        ('Assets:Cash', Decimal('-12.50'), 'USD')]))
    checks.append(bool(ps[0].date == date(2020, 1, 6)))
    checks.append(bool(ps[0].state == virela.State.Cleared))
    checks.append(bool(str(ps[0].get_tag('Basket')) == 'green'))
    del ps, xs, j
    virela.close_journal_files()
try:
    virela.read_journal_from_string('2020-01-01 Broken\\n    Assets:Cash  nonsense\\n    Equity:Source\\n')
except RuntimeError:
    checks.append(True)
else:
    checks.append(False)
''') == [True] * 27


def test_f20_t02():
    with isolated_workspace() as ws:
        assert f20_python(ws, '''
for index, (payee, account, unit, number) in enumerate([
        ('First', 'Assets:Old', 'USD', 11),
        ('Second', 'Assets:New', 'EUR', 23),
        ('Reopened', 'Assets:Fresh', 'CAD', 37)]):
    if index == 2:
        virela.close_journal_files()
    j = virela.read_journal_from_string(
        f'2020-02-01 {payee}\\n    {account}  {number} {unit}\\n    Equity:Source\\n')
    checks.append(bool([x.payee for x in j] == [payee]))
    result = j.query('Assets --amount "amount * 2"')
    posts = list(result)
    checks.append(bool(len(posts) == 1))
    checks.append(bool(str(posts[0].account) == account))
    checks.append(bool(posts[0].amount.commodity.symbol == unit))
    checks.append(bool(quantity(posts[0].amount) == number))
    checks.append(bool(quantity(result.display_amounts[0].to_amount()) == number * 2))
    del posts, result, j
''') == [True] * 18


def test_f20_t03():
    with isolated_workspace() as ws:
        assert f20_python(ws, '''
j = virela.read_journal_from_string("""
P 2020-01-01 EUR 2 USD

2020-01-06 Orchard
    Assets:Cash  24 USD
    Equity:Source

2020-02-06 Bakery
    Expenses:Food  6 USD
    Assets:Cash
""")
for options, expected in [
        ('Assets:Cash --end 2020-02-01', [('Orchard', 24, 'USD', 24)]),
        ('Assets:Cash -X EUR --now 2020-03-01 --no-revalued --no-rounding',
         [('Orchard', 24, 'EUR', 12), ('Bakery', -6, 'EUR', -3)]),
        ('Assets:Cash --amount "amount * 3"',
         [('Orchard', 24, 'USD', 72), ('Bakery', -6, 'USD', -18)])]:
    result = j.query(options)
    posts = list(result)
    display = list(result.display_amounts)
    checks.append(bool(len(posts) == len(display) == len(expected)))
    actual = [(p.xact.payee, quantity(p.amount), d.to_amount().commodity.symbol,
               quantity(d.to_amount())) for p, d in zip(posts, display)]
    checks.append(bool(actual == expected))
    checks.append(bool(all(p.amount.commodity.symbol == 'USD' for p in posts)))
    checks.append(bool(all(len(list(p.xact.posts)) == 2 for p in posts)))
    del posts, display, result
''') == [True] * 12


def test_f20_t04():
    with isolated_workspace() as ws:
        assert f20_python(ws, '''
import gc
j = virela.read_journal_from_string("""
2020-01-06 A
    Expenses:Food  7 USD
    Assets:Cash
2020-01-20 B
    Expenses:Food  13 USD
    Assets:Cash
2020-02-03 C
    Expenses:Food  31 USD
    Assets:Cash
""")
result = j.query('Expenses --monthly --begin 2020-01-01 --end 2020-03-01')
expected = [(date(2020, 1, 1), 20), (date(2020, 2, 1), 31)]
for repeat in range(4):
    gc.collect()
    scratch = [bytearray(4096) for _ in range(256)]
    other = j.query('Expenses --monthly --begin 2020-02-01 --end 2020-03-01')
    checks.append(bool([(p.date, quantity(p.amount)) for p in other] == [(date(2020, 2, 1), 31)]))
    checks.append(bool([(p.date, quantity(p.amount)) for p in result] == expected))
    checks.append(bool([quantity(v.to_amount()) for v in result.display_amounts] == [20, 31]))
    del scratch
''') == [True] * 12


def test_f20_t05():
    with isolated_workspace() as ws:
        assert f20_python(ws, '''
A = virela.Amount
usd = virela.commodities.find_or_create('USD')
eur = virela.commodities.find_or_create('EUR')
virela.commodities.alias('Dollars', usd)
checks.append(bool(virela.commodities.find('Dollars').symbol == 'USD'))
checks.append(bool(A('4 Dollars').commodity == usd))
checks.append(bool(quantity(A('4 Dollars')) == 4))
checks.append(bool(virela.commodities['EUR'].symbol == 'EUR'))
for value, number, unit in [
        (A('12 USD') + A('5 USD'), 17, 'USD'),
        (A('12 USD') - A('5 USD'), 7, 'USD'),
        (A('12 USD') + A('5'), 17, 'USD'),
        (A('12 USD') * A('3 EUR'), 36, 'USD'),
        (A('12 USD') / A('3'), 4, 'USD')]:
    checks.append(bool(quantity(value) == number and value.commodity.symbol == unit))
for operation in [lambda: A('2 USD') + A('3 EUR'),
                  lambda: A('2 USD') - A('3 EUR')]:
    try:
        operation()
    except ArithmeticError:
        checks.append(True)
    else:
        checks.append(False)
b = virela.Balance()
b += A('12 USD')
b += A('7 EUR')
b -= A('2 USD')
b = b * 3
checks.append(bool({a.commodity.symbol: quantity(a) for a in b} == {'USD': 30, 'EUR': 21}))
usd.add_price(datetime(2020, 1, 1), A('2 EUR'))
usd.add_price(datetime(2020, 2, 1), A('3 EUR'))
for moment, number in [(datetime(2020, 1, 15), 10), (datetime(2020, 2, 15), 15)]:
    value = A('5 USD').value(eur, moment)
    checks.append(bool(value.commodity.symbol == 'EUR'))
    checks.append(bool(quantity(value) == number))
''') == [True] * 16


def test_f20_t06():
    with isolated_workspace() as ws:
        module = write_input(ws.root / 'calculations.py',
            'def harvest(x):\n    return x * 4 + 3\n')
        body = '''2020-01-06 Crop
    Assets:Cash  (harvest(5))
    Equity:Source
'''
        for header, options in [(
                'python\n    def harvest(x):\n        return x * 4 + 3\n\n', []),
                ('', ['--import', str(module)])]:
            output = f01_success(f01_run(ws, [*options, 'register', 'Assets',
                '--format', r'%(payee)|%(quantity(amount))|%(quantity(harvest(amount)))\n'],
                header + body))
            assert quantity_records(f01_fields(output, 3), [1, 2]) == quantity_records([['Crop', '23', '95']], [1, 2])


def test_f20_t07():
    with isolated_workspace() as ws:
        module = write_input(ws.root / 'failure.py',
            'def working(x):\n    return x + 9\n\ndef broken(x):\n    raise ValueError("calculation failed")\n')
        journal = '''2020-01-06 Control
    Assets:Cash  5
    Equity:Source
'''
        args = ['--import', str(module), 'register', 'Assets', '--format']
        output = f01_success(f01_run(ws, [*args, r'%(quantity(working(amount)))\n'], journal))
        assert quantity_records(f01_fields(output, 1), [0]) == quantity_records([['14']], [0])
        f02_refusal(f01_run(ws, [*args, r'%(broken(amount))\n'], journal))
        f02_refusal(f01_run(ws, ['--import', str(ws.root / 'missing.py'),
                                 'register'], journal))
        embedded = 'python\n    def broken(x):\n        raise ValueError("failed")\n\n'
        f02_refusal(f01_run(ws, ['register'], embedded +
            '2020-01-06 Failure\n    Assets:Cash  (broken(5))\n    Equity:Source\n'))
