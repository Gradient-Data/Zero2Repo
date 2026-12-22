# feature: F13
"""Acceptance of investment lot identity, matching and valuation."""
from collections import Counter
from _helpers import isolated_workspace
from F01_helpers import f01_success, f01_fields
from F02_helpers import f02_run, f02_refusal
from F06_helpers import f06_xml, f06_postings
from F12_helpers import f12_header, f12_balance, f12_amounts
from F13_helpers import f13_buy, f13_sell, f13_lots, f13_holdings, f13_activity


def test_f13_t01():
    j = f12_header('AAA', 'USD') + ''.join([
        f13_buy('2024-01-10', 2, 10, lot_day='2023-12-01', note='red'),
        f13_buy('2024-02-10', 3, 20, lot_day='2024-02-01', note='blue'),
        f13_buy('2024-03-10', 4, 10, lot_day='2024-03-01', note='green')])
    with isolated_workspace() as ws:
        assert f13_holdings(ws, j) == [('AAA', 9, None, None, None, False)]
        for flags, expected in [
            (['--lot-prices'], [('AAA', 6, 10, None, None, False), ('AAA', 3, 20, None, None, False)]),
            (['--lot-dates'], [('AAA', 2, None, '2023/12/01', None, False), ('AAA', 3, None, '2024/02/01', None, False), ('AAA', 4, None, '2024/03/01', None, False)]),
            (['--lot-notes'], [('AAA', 2, None, None, 'red', False), ('AAA', 3, None, None, 'blue', False), ('AAA', 4, None, None, 'green', False)]),
            (['--lots'], [('AAA', 2, 10, '2023/12/01', 'red', False), ('AAA', 3, 20, '2024/02/01', 'blue', False), ('AAA', 4, 10, '2024/03/01', 'green', False)])]:
            assert Counter(f13_holdings(ws, j, flags)) == Counter(expected)


def test_f13_t02():
    base = f12_header('AAA', 'BBB', 'USD') + f13_buy('2024-01-10', 10, 12, lot_day='2024-01-10')
    with isolated_workspace() as ws:
        for sale_price, gain in [(18, -24), (8, 16)]:
            sale = f13_sell('2024-02-10', 4, 4*sale_price, annotation='{12 USD} [2024-01-10]')
            j = base + sale
            posts = f06_postings(f06_xml(ws, j), 'Sell')
            assert ('Income:Result', 'USD', gain, False) in posts
            row = f13_activity(ws, j)[-1]
            assert row[3] == [('USD', -48, None, None, None, False)]
            assert row[4] == [('USD', -gain, None, None, None, False)]
            # Remove the caller's balancing gain account, retaining cash and sale.
            f02_refusal(f02_run(ws, ['balance'], base + sale.replace('    Income:Result\n', '')))
        swap = '''2024-03-10 Swap
    Assets:Stock  -5 AAA {12 USD} @ 2 BBB {5 USD}
    Assets:Other  10 BBB {5 USD}
    Expenses:SwapLoss  10 USD
'''
        posts = f06_postings(f06_xml(ws, base + swap), 'Swap')
        assert Counter(posts) == Counter([('Assets:Stock', 'AAA', -5, False), ('Assets:Other', 'BBB', 10, False), ('Expenses:SwapLoss', 'USD', 10, False)])
        f02_refusal(f02_run(ws, ['balance'], base + swap.replace('    Expenses:SwapLoss  10 USD\n', '')))


def test_f13_t03():
    # Explicit lot chronology deliberately disagrees with transaction chronology.
    j = f12_header('AAA', 'USD') + f13_buy('2024-01-10', 3, 10, lot_day='2024-03-01') + f13_buy('2024-02-10', 2, 20, lot_day='2023-12-01') + f13_sell('2024-04-10', 1, 30)
    with isolated_workspace() as ws:
        assert Counter((x[1], x[2]) for x in f13_holdings(ws, j, ['--lots'])) == Counter([(3, 10), (2, 20), (-1, 30)])
        for policy, expected, gain in [('fifo', [(3, 10), (1, 20)], -10), ('lifo', [(2, 10), (2, 20)], -20)]:
            opts = ['--lot-matching', policy]
            assert Counter((x[1], x[2]) for x in f13_holdings(ws, j, [*opts, '--lots'])) == Counter(expected)
            assert f12_balance(ws, j, opts, 'Income:Result') == {'USD': gain}
        # Undated explicit-price lots use earliest acquisition transaction date.
        fallback = f12_header('AAA', 'USD') + f13_buy('2024-01-10', 2, 10) + f13_buy('2024-02-10', 2, 20) + f13_buy('2024-03-10', 1, 10) + f13_sell('2024-04-10', 1, 30)
        for policy, expected in [('fifo', [(2, 10), (2, 20)]), ('lifo', [(3, 10), (1, 20)])]:
            assert Counter((x[1], x[2]) for x in f13_holdings(ws, fallback, ['--lot-matching', policy, '--lots'])) == Counter(expected)
        other = f12_header('AAA', 'USD') + f13_buy('2024-01-10', 2, 5, account='Assets:Other') + f13_buy('2024-02-10', 2, 20) + f13_sell('2024-04-10', 1, 30)
        assert f12_balance(ws, other, ['--lot-matching', 'fifo'], 'Income:Result') == {'USD': -10}


def test_f13_t04():
    base = f12_header('AAA', 'USD') + f13_buy('2024-01-10', 2, 10, lot_day='2024-01-10') + f13_buy('2024-02-10', 3, 20, lot_day='2024-02-10')
    same = '''2024-03-10 Pair
    Assets:Stock  -2 AAA @@ 60 USD
    Assets:Stock  -1 AAA @@ 30 USD
    Assets:Cash  90 USD
    Income:Result
'''
    with isolated_workspace() as ws:
        for tail in [same, f13_sell('2024-03-10', 2, 60) + f13_sell('2024-03-11', 1, 30)]:
            j = base + tail
            assert [(x[1], x[2]) for x in f13_holdings(ws, j, ['--lot-matching', 'fifo', '--lots'])] == [(2, 20)]
            assert f12_balance(ws, j, ['--lot-matching', 'fifo'], 'Income:Result') == {'USD': -50}
        explicit = base + f13_sell('2024-03-10', 1, 30, annotation='{20 USD} [2024-02-10]')
        assert Counter((x[1], x[2]) for x in f13_holdings(ws, explicit, ['--lot-matching', 'fifo', '--lots'])) == Counter([(2, 10), (2, 20)])
        # A later journal entry with an earlier date must not supply a prior sale.
        future = f12_header('AAA', 'USD') + f13_buy('2024-01-10', 1, 10) + f13_sell('2024-03-10', 2, 60) + f13_buy('2024-01-01', 4, 5)
        assert Counter((x[1], x[2]) for x in f13_holdings(ws, future, ['--lot-matching', 'fifo', '--lots'])) == Counter([(-1, 30), (4, 5)])


def test_f13_t05():
    base = f12_header('AAA', 'USD') + f13_buy('2024-01-10', 3, 10) + f13_buy('2024-02-10', 2, 20) + f13_buy('2024-02-20', 4, 40)
    # Both existing arms now cross three lots: partial final-lot use and
    # oversell remain distinct. Proceeds are 30 USD per disposed unit; each
    # matched gain is consumed quantity times (30 minus acquisition price).
    with isolated_workspace() as ws:
        for quantity, proceeds, expected, remaining, gain in [
            (6, 180, [(-3, 10, -30, 60), (-2, 20, -40, 20), (-1, 40, -40, -10)], [(3, 40)], -70),
            (11, 330, [(-3, 10, -30, 60), (-2, 20, -40, 20), (-4, 40, -160, -40), (-2, 30, -60, 0)], [(-2, 30)], -40)]:
            j = base + f13_sell('2024-03-10', quantity, proceeds)
            rows = [r for r in f13_activity(ws, j, ['--lot-matching', 'fifo']) if r[1] == 'Sell']
            # FP-13.02–04: compare every balance member and its financial
            # units, retaining full cardinality instead of projecting member 0.
            def members(values):
                return tuple(sorted((v[0], v[1], v[2]) for v in values if v[1] != 0))
            actual = [(members(r[2]), members(r[3]), members(r[4])) for r in rows]
            want = [((('AAA', q, price),), (('USD', cost, None),),
                     (('USD', profit, None),) if profit else ())
                    for q, price, cost, profit in expected]
            assert Counter(actual) == Counter(want)
            assert Counter((x[0], x[1], x[2]) for x in f13_holdings(ws, j, ['--lot-matching', 'fifo', '--lots'])) == Counter(('AAA', q, price) for q, price in remaining)
            assert f12_balance(ws, j, ['--lot-matching', 'fifo'], 'Income:Result') == {'USD': gain}
        f02_refusal(f02_run(ws, ['--lot-matching', 'sideways', 'balance'], base))


def test_f13_t06():
    base = f12_header('AAA', 'USD') + f13_buy('2024-01-10', 3, 10, lot_day='2024-01-10') + f13_buy('2024-02-10', 1, 18, lot_day='2024-02-10')
    with isolated_workspace() as ws:
        j = base + f13_sell('2024-03-10', 1, 30)
        for display, order in [('fifo', [(2, 10), (1, 18)]), ('lifo', [(1, 18), (2, 10)])]:
            assert [(x[1], x[2]) for x in f13_holdings(ws, j, ['--lot-matching', 'fifo', '--lots-'+display])] == order
            assert f12_balance(ws, j, ['--lot-matching', 'fifo', '--lots-'+display], 'Income:Result') == {'USD': -20}
        assert [(x[0], x[1], x[2]) for x in f13_holdings(ws, base, ['--average-lot-prices'])] == [('AAA', 4, 12)]
        fixed = f12_header('AAA', 'USD') + f13_buy('2024-01-10', 3, '=10') + f13_buy('2024-02-10', 2, 20) + 'P 2024-05-01 AAA 40 USD\n'
        assert f12_balance(ws, fixed, ['--market']) == {'USD': 110}


def test_f13_t07():
    j = f12_header('AAA', 'USD') + 'P 2024-02-01 AAA 15 USD\nP 2024-05-01 AAA 40 USD\n' + f13_buy('2024-01-10', 3, 10) + f13_buy('2024-03-10', 2, 25)
    with isolated_workspace() as ws:
        for opts, expected in [(['--basis'], 80), (['--market'], 200), (['--gain'], 120), (['--gain', '--gain-since', '2024-02-01'], 105)]:
            assert f12_balance(ws, j, opts, now='2024-06-01') == {'USD': expected}


def test_f13_t08():
    j = f12_header('AAA', 'USD') + 'P 2024-02-01 AAA 15 USD\nP 2024-05-01 AAA 40 USD\n' + f13_buy('2024-01-10', 3, 10, payee='First') + f13_buy('2024-03-10', 2, 25, payee='Second')
    with isolated_workspace() as ws:
        for now, amounts, totals in [('2024-04-01', [15, -20], [15, -5]), ('2024-06-01', [90, 30], [90, 120])]:
            args = ['register', 'Assets:Stock', '--plopen', '--date-format', '%Y-%m-%d', '--format', r'%(date)|%(payee)|%(display_amount)|%(display_total)\n']
            rows = f01_fields(f01_success(f02_run(ws, args, j, now=now)), 4)
            assert [(r[0], r[1]) for r in rows] == [('2024-01-10', 'First'), ('2024-03-10', 'Second')]
            assert [f12_amounts(r[2]) for r in rows] == [{'USD': v} if v else {} for v in amounts]
            assert [f12_amounts(r[3]) for r in rows] == [{'USD': v} for v in totals]
        # Live contrast: market register has revaluation rows and market values.
        market = f01_fields(f01_success(f02_run(ws, ['register', 'Assets:Stock', '--market', '--format', r'%(date)|%(display_amount)\n'], j, now='2024-06-01')), 2)
        assert len(market) > 2
        assert f12_balance(ws, j, ['--plopen'], now='2024-06-01') == {'USD': 120}


def test_f13_t09():
    j = f12_header('AAA', 'BBB', 'USD') + '''P 2024-05-01 AAA 40 USD
P 2024-05-01 BBB 50 USD
apply fixed AAA 10 USD
2024-01-10 Outer
    Assets:Outer  2 AAA
    Equity
apply fixed BBB 7 USD
2024-02-10 Inner
    Assets:Inner  3 BBB
    Assets:Both  1 AAA
    Equity
end apply fixed
2024-03-10 Restored
    Assets:Restored  4 AAA
    Assets:OrdinaryBBB  2 BBB
    Equity
end apply fixed
2024-04-10 Outside
    Assets:Outside  5 AAA
    Equity
'''
    with isolated_workspace() as ws:
        for account, expected in [('Assets:Outer', 20), ('Assets:Inner', 21), ('Assets:Both', 10), ('Assets:Restored', 40), ('Assets:OrdinaryBBB', 100), ('Assets:Outside', 200)]:
            assert f12_balance(ws, j, ['--market'], account, now='2024-06-01') == {'USD': expected}
