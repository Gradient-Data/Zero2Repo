# feature: F11
from _helpers import isolated_workspace, independent_quantity
from F04_helpers import f04_rows
from F11_helpers import f11_accounts, f11_balances, f11_units, F11_FORMATS

TREE = '''2020-01-01 Root activity
    Assets  3 USD
    Assets:Bank  7 USD
    Assets:Bank:Deep  5 USD
    Equity
2020-01-02 Zero in
    Assets:Zero  2 USD
    Equity
2020-01-03 Zero out
    Assets:Zero  -2 USD
    Equity
'''
POSTINGS = '''2020-01-03 Zebra
    Assets:B  4 USD
    Assets:A  2 USD
    Equity  -6 USD
2020-01-01 Alpha
    Assets:C  1 USD
    Assets:D  5 USD
    Equity  -6 USD
2020-01-02 Alpha
    Assets:F  3 USD
    Assets:E  6 USD
    Equity  -9 USD
'''


def test_f11_t01():
    journal = TREE + '''2020-01-04 Other commodity
    Assets:Bank  9 EUR
    Equity
'''
    with isolated_workspace() as ws:
        expected = {'Assets': {'USD':15,'EUR':9},
                    'Assets:Bank': {'USD':12,'EUR':9},
                    'Assets:Bank:Deep': {'USD':5}, 'GRAND': {'USD':15,'EUR':9}}
        assert f11_balances(f11_accounts(ws, journal)) == expected
        assert f11_balances(f11_accounts(ws, journal, ['--no-total'])) == {
            k:v for k,v in expected.items() if k != 'GRAND'}
        assert f11_balances(f11_accounts(ws, journal, ['--empty'])) == {
            **expected, 'Assets:Zero': {}}


def test_f11_t02():
    with isolated_workspace() as ws:
        cases = [([], {'Assets':15,'Assets:Bank':12,'Assets:Bank:Deep':5,'GRAND':15}),
                 (['--flat'], {'Assets':3,'Assets:Bank':7,'Assets:Bank:Deep':5,'GRAND':15}),
                 (['--depth','1'], {'Assets':15}),
                 (['--flat','--depth','2'], {'Assets':3,'Assets:Bank':12,'GRAND':15}),
                 (['--collapse'], {'Assets':15}),
                 (['--collapse-if','account == "Assets:Bank"'],
                  {'Assets':15,'Assets:Bank':12,'GRAND':15})]
        for opts, expected in cases:
            assert f11_balances(f11_accounts(ws, TREE, [*opts,'--no-total'])) == {
                k:{'USD':v} for k,v in expected.items() if k != 'GRAND'}, opts


def test_f11_t03():
    with isolated_workspace() as ws:
        rows = f04_rows(ws, POSTINGS, ('format_date(date, "%Y-%m-%d")','payee',
            'account','quantity(display_amount)','quantity(display_total)'))
        rows = [r[:3] + [independent_quantity(v) for v in r[3:]] for r in rows]
        assert rows == [
            ['2020-01-03','Zebra','Assets:B',4,4],
            ['2020-01-03','Zebra','Assets:A',2,6],
            ['2020-01-01','Alpha','Assets:C',1,7],
            ['2020-01-01','Alpha','Assets:D',5,12],
            ['2020-01-02','Alpha','Assets:F',3,15],
            ['2020-01-02','Alpha','Assets:E',6,21]]


def test_f11_t04():
    with isolated_workspace() as ws:
        cases = [(['--sort-all','payee, -amount'], 'EDFCBA'),
                 (['--sort-all','-date, -amount'], 'BAEFDC'),
                 (['--sort-xacts','-amount'], 'BADCEF'),
                 (['--sort','date','--sort-xacts','-amount'], 'DCEFBA'),
                 (['--sort-all','date, -amount'], 'DCEFBA')]
        for options, order in cases:
            rows = f04_rows(ws, POSTINGS, ('account','format_date(date, "%Y-%m-%d")'), options)
            assert [r[0] for r in rows] == ['Assets:'+c for c in order], options
            dates = dict(B='2020-01-03', A='2020-01-03', C='2020-01-01',
                         D='2020-01-01', F='2020-01-02', E='2020-01-02')
            assert [r[1] for r in rows] == [dates[c] for c in order]

        # FP-11.03: a date key orders complete transaction blocks. No
        # secondary posting key or equal-key transaction order is assumed.
        rows = f04_rows(ws, POSTINGS, ('account','format_date(date, "%Y-%m-%d")'),
                        ['--sort', '-date'])
        assert [r[1] for r in rows] == ['2020-01-03']*2 + ['2020-01-02']*2 + ['2020-01-01']*2
        assert [set(r[0] for r in rows[i:i+2]) for i in (0,2,4)] == [
            {'Assets:B','Assets:A'}, {'Assets:F','Assets:E'}, {'Assets:C','Assets:D'}]
        from F15_helpers import f15_native
        from F01_helpers import f01_run, f01_success
        output = f01_success(f01_run(ws, ['print', 'Assets', '--sort', 'date', '--generated'], POSTINGS))
        transactions = f15_native(output)
        assert [t[0] for t in transactions] == ['2020/01/01','2020/01/02','2020/01/03']
        assert [set(p[0] for p in t[2]) for t in transactions] == [
            {'Assets:C','Assets:D','Equity'}, {'Assets:F','Assets:E','Equity'},
            {'Assets:B','Assets:A','Equity'}]


def test_f11_t05():
    journal = '''2020-01-02 * Cleared first
    Assets:A  10 USD
    Equity
2020-01-05 * Cleared latest
    Assets:A  -3 USD
    Equity
2020-01-09 Uncleared latest
    Assets:A  8 USD
    Assets:B  6 USD
    Equity
2020-01-04 ! Pending
    Assets:B  2 USD
    Equity
'''
    with isolated_workspace() as ws:
        rows = f11_accounts(ws, journal, ['--flat','--no-total'], cleared=True)
        assert set(rows) == {'Assets:A','Assets:B'}
        assert [(f11_units(rows[k][0]), f11_units(rows[k][1]), rows[k][2])
                for k in ('Assets:A','Assets:B')] == [
                    ({'USD':15},{'USD':7},'2020-01-05'), ({'USD':8},{},'')]


def test_f11_t06():
    journal = F11_FORMATS + '''2020-01-01 First
    Assets:Cash  8 USD
    Equity
2020-01-02 Second
    Assets:Cash  -3 USD
    Equity
'''
    with isolated_workspace() as ws:
        fields = ('quantity(display_amount)','quantity(display_total)')
        for options, expected in [([], [(8,8),(-3,5)]),
                (['--amount','amount * 2','--total','total + 10 USD'], [(16,26),(-6,20)]),
                (['--invert'], [(-8,-8),(3,-5)])]:
            rows = f04_rows(ws, journal, fields, options)
            assert [tuple(map(independent_quantity, r)) for r in rows] == expected
        rows = f04_rows(ws, journal, ('get_at(display_amount,0)','get_at(display_amount,1)',
            'get_at(display_total,0)','get_at(display_total,1)'), ['--dc'])
        assert [[f11_units(v) for v in r] for r in rows] == [
            [{'USD':8},{},{'USD':8},{}], [{},{'USD':-3},{'USD':8},{'USD':-3}]]


def test_f11_t07():
    journal = 'commodity USD\n    format 1.00 USD\n' + ''.join(
        f'2020-01-0{i} Third\n    Assets  1.00 USD\n    Equity\n' for i in (1,2,3))
    with isolated_workspace() as ws:
        for opts, totals in [([], ['0.33','0.67','1.00']),
                             (['--round'], ['0.33','0.66','0.99'])]:
            rows = f04_rows(ws, journal, ('display_amount','display_total'),
                            ['--amount','amount / 3',*opts])
            assert [[f11_units(v) for v in r] for r in rows] == [
                [{'USD':independent_quantity('0.33')}, {'USD':independent_quantity(t)}]
                for t in totals]
