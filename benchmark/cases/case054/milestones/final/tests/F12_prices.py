# feature: F12
"""Acceptance observations of historical prices and commodity valuation."""
from datetime import datetime
from collections import Counter
from fractions import Fraction
from _helpers import isolated_workspace, write_input
from F01_helpers import f01_success
from F02_helpers import f02_run, f02_refusal
from F12_helpers import (f12_header, f12_holding, f12_balance, f12_register,
    f12_prices, f12_history, f12_graph, f12_provider, f12_refresh,
    f12_refresh_value, f12_requests)

H = f12_header('AAA', 'BBB', 'CCC', 'USD', 'EUR')


def test_f12_t01():
    with isolated_workspace() as ws:
        history = write_input(ws.root / 'history', 'P 2024-01-01 AAA 3.00 USD\n')
        journal = H + '''P 2024-02-01 12:00:00 AAA 5.00 USD
P BBB 7.00 USD
2024-03-01 Exchange
    Assets:Stock  2 CCC @ 11.00 USD
    Equity
2024-03-02 Nonmarket exchange
    Assets:Other  3 EUR (@) 13.00 USD
    Equity
''' + f12_holding()
        options = ['--price-db', str(history)]
        records = f12_history(ws, journal, options)
        assert set(records) == {
            (datetime(2024,1,1), 'AAA', 3, 'USD'),
            (datetime(2024,2,1,12), 'AAA', 5, 'USD'),
            (datetime(2024,5,15), 'BBB', 7, 'USD'),
            (datetime(2024,3,1), 'CCC', 11, 'USD')}
        assert f12_balance(ws, journal, [*options, '-X', 'USD']) == {'USD':32}
        assert f12_balance(ws, journal, ['-B'], selection='Assets:Other') == {'USD':39}


def test_f12_t02():
    with isolated_workspace() as ws:
        journal = H + '''P 2024-01-01 AAA 3.00 USD
P 2024-02-01 AAA 5.00 USD
P 2024-06-01 AAA 17.00 USD
''' + f12_holding()
        assert f12_balance(ws, journal, ['-X','USD'], now='2024-01-20') == {'USD':6}
        assert f12_balance(ws, journal, ['-X','USD']) == {'USD':10}
        inverse = H + 'P 2024-01-01 USD 4.00 AAA\n' + f12_holding(quantity=8)
        assert f12_balance(ws, inverse, ['-X','USD']) == {'USD':2}
        chain = H + 'P 2024-01-01 AAA 3.00 BBB\nP 2024-02-01 USD 2.00 BBB\n' + f12_holding(quantity=4)
        assert f12_balance(ws, chain, ['-X','USD']) == {'USD':6}


def test_f12_t03():
    with isolated_workspace() as ws:
        base = H + '''P 2024-01-01 AAA 2.00 USD
P 2024-02-01 AAA 3.00 BBB
P 2024-03-01 BBB 5.00 USD
''' + f12_holding()
        assert f12_balance(ws, base, ['-X','USD']) == {'USD':30}
        direct = base + 'P 2024-04-01 AAA 7.00 USD\n'
        assert f12_balance(ws, direct, ['-X','USD']) == {'USD':14}
        assert f12_balance(ws, base, ['-X','EUR']) == {'AAA':2}
        # A recent final edge alone must not outweigh an older bottleneck.
        old = base.replace('2024-02-01 AAA', '2023-12-01 AAA')
        assert f12_balance(ws, old, ['-X','USD']) == {'USD':4}


def test_f12_t04():
    with isolated_workspace() as ws:
        journal = H + '''P 2024-01-01 AAA 3.00 USD
P 2024-01-20 AAA 6.00 USD
P 2024-02-01 AAA 5.00 USD
P 2024-03-01 AAA 7.00 USD
''' + f12_holding() + f12_holding(quantity=1, day='2024-02-10')
        assert f12_balance(ws, journal) == {'AAA':3}
        assert f12_balance(ws, journal, ['-V'], now='2024-03-15') == {'USD':21}
        assert f12_balance(ws, journal, ['-V','-H']) == {'USD':11}
        raw = f12_register(ws, journal, now='2024-03-15')
        assert [(r[0],r[2],r[3]) for r in raw] == [
            ('2024-01-10',{'AAA':2},{'AAA':2}),('2024-02-10',{'AAA':1},{'AAA':3})]
        market = f12_register(ws, journal, ['-V'], now='2024-03-15')
        assert [(r[2],r[3]) for r in market] == [
            ({'USD':6},{'USD':6}),({'USD':6},{'USD':12}),({'USD':-2},{'USD':10}),
            ({'USD':5},{'USD':15}),({'USD':6},{'USD':21})]
        assert [r[0] for r in market[:4]] == ['2024-01-10','2024-01-20','2024-02-01','2024-02-10']
        historical = f12_register(ws, journal, ['-V','-H'], now='2024-03-15')
        assert [(r[2],r[3]) for r in historical] == [({'USD':6},{'USD':6}),({'USD':5},{'USD':11})]
        suppressed = f12_register(ws, journal, ['-V','--no-revalued'], now='2024-03-15')
        assert [(r[2],r[3]) for r in suppressed] == [({'USD':6},{'USD':6}),({'USD':5},{'USD':15})]
        only = f12_register(ws, journal, ['-V','--revalued-only'], now='2024-03-15')
        assert [(r[2],r[3]) for r in only] == [({'USD':6},{'USD':12}),({'USD':-2},{'USD':10}),({'USD':6},{'USD':21})]


def test_f12_t05():
    with isolated_workspace() as ws:
        prices = H + '''P 2024-01-01 AAA 3.00 USD
P 2024-01-01 BBB 5.00 USD
P 2024-01-01 USD 2.00 EUR
'''
        journal = prices + f12_holding() + f12_holding('USD',4) + f12_holding('EUR',6)
        assert f12_balance(ws, journal, ['-X','USD,EUR']) == {'USD':10,'EUR':6}
        assert f12_balance(ws, prices+f12_holding(), ['-X','EUR,USD']) == {'EUR':12}
        assert f12_balance(ws, prices+f12_holding(), ['-X','CCC,USD']) == {'USD':6}
        assert f12_balance(ws, prices+f12_holding()+f12_holding('BBB',3), ['-X','AAA:USD']) == {'USD':6,'BBB':3}
        purchase = prices + '''2024-01-10 Purchase
    Assets:Stock  2 AAA @ 3.00 USD
    Equity
'''
        # USD was a purchase currency: an untargeted market report retains it.
        purchase += f12_holding('USD',4)
        assert f12_balance(ws, purchase, ['-V']) == {'USD':10}
        assert f12_balance(ws, purchase, ['-X','EUR']) == {'EUR':20}


def test_f12_t06():
    with isolated_workspace() as ws:
        holding = f12_holding()
        opts = ['-X','USD','--value-expr','7.00 EUR']
        assert f12_balance(ws, H+holding, opts) == {'EUR':14}
        assert f12_balance(ws, H+holding, [*opts,'--commodity-value-expr','11.00 EUR']) == {'EUR':22}
        commodity = H + 'commodity AAA\n  value 13.00 EUR\n'
        assert f12_balance(ws, commodity+holding, [*opts,'--commodity-value-expr','11.00 EUR']) == {'EUR':26}
        account_default = [*opts,'--commodity-value-expr','11.00 EUR','--account-value-expr','17.00 EUR']
        assert f12_balance(ws, commodity+holding, account_default) == {'EUR':34}
        account = commodity + 'account Assets:Stock\n  value 19.00 EUR\n'
        assert f12_balance(ws, account+holding, account_default) == {'EUR':38}
        posted = holding.replace('    Equity', '    ; VALUE: 23.00 EUR\n    Equity')
        assert f12_balance(ws, account+posted, account_default) == {'EUR':46}
        expr = """(s, d, t -> s == "AAA" and format_datetime(d, '%Y-%m-%d') == "2024-05-15" and t == "USD" ? 23.00 EUR : 1.00 EUR)"""
        assert f12_balance(ws, H+holding, ['-X','USD','--value-expr',expr]) == {'EUR':46}
        assert f12_balance(ws, H+f12_holding('BBB'), ['-X','USD','--value-expr',expr]) == {'EUR':2}
        assert f12_balance(ws, H+holding, ['-X','EUR','--value-expr',expr]) == {'EUR':2}
        assert f12_balance(ws, H+holding, ['-X','USD','--value-expr',expr], now='2024-05-14') == {'EUR':2}
        absent = """(s, d, t -> s == "AAA" and format_datetime(d, '%Y-%m-%d') == "2024-05-15" and not t ? 29.00 EUR : 1.00 EUR)"""
        assert f12_balance(ws, H+holding, ['-V','--value-expr',absent]) == {'EUR':58}


def test_f12_t07():
    with isolated_workspace() as ws:
        journal = H + '''P 2024-01-01 AAA 2.00 USD
P 2024-02-01 AAA 4.00 USD
P 2024-01-01 BBB 5.00 EUR
''' + f12_holding()
        expected = {(datetime(2024,1,1),'AAA',2,'USD'),
                    (datetime(2024,2,1),'AAA',4,'USD'),
                    (datetime(2024,1,1),'BBB',5,'EUR')}
        assert set(f12_history(ws,journal)) == expected
        assert set(f12_history(ws,journal,command='prices')) == expected
        assert set(f12_history(ws,journal,['--latest'])) == {r for r in expected if not (r[1]=='AAA' and r[2]==2)}
        both = set(f12_history(ws,journal,['--both-directions']))
        assert both == expected | {(d,t,1/Fraction(q),s) for d,s,q,t in expected}
        exported = f01_success(f02_run(ws,['pricedb'],journal))
        reread = write_input(ws.root/'exported',exported)
        assert f12_balance(ws,H+f12_holding(),['--price-db',str(reread),'-X','USD']) == {'USD':8}
        nodes, edges = f12_graph(f01_success(f02_run(ws,['pricemap'],journal)))
        assert {'AAA','BBB','USD','EUR'} <= nodes
        assert edges == {frozenset(('AAA','USD')),frozenset(('BBB','EUR'))}
        for bad in ['P 2024-01-01 AAA nonsense\n','P 2024-01-01 AAA 3.00 AAA\n']:
            f02_refusal(f02_run(ws,['pricedb'],H+bad+f12_holding()))


def test_f12_t08():
    with isolated_workspace() as ws:
        journal = H+f12_holding()
        # Keep both missing/stale scenarios, with different provider values so
        # neither a canned rate nor stale cached content can satisfy both.
        for initial, quote in [('', 13), ('P 2024/01/01 00:00:00 AAA 3.00 USD\n', 29)]:
            provider = f12_provider(ws, f'2024/05/15 AAA {quote}.00 USD')
            history = write_input(ws.root/'quotes', initial)
            assert f12_refresh_value(f12_refresh(ws,journal,history,provider)) == {'USD':2*quote}
            assert any('AAA' in args and args[:1] != ['--batch'] for args in f12_requests(provider))
            records = f12_prices(history.read_text())
            assert Counter(records) == Counter(f12_prices(initial) + [(datetime(2024,5,15),'AAA',quote,'USD')])
            assert f12_balance(ws,journal,['--price-db',str(history),'-X','USD']) == {'USD':2*quote}


def test_f12_t09():
    with isolated_workspace() as ws:
        provider = f12_provider(ws,'2024/05/15 AAA 13.00 USD')
        # Every arm starts with the same holding and fresh file; only quote age,
        # freshness selection, or quotation exclusion differs.
        scenarios = [
            ('2024/05/14 00:00:01', (), False),
            ('2024/05/14 00:00:00', (), True),
            ('2024/05/13 23:59:59', (), True),
            ('2024/05/14 22:00:01', ('--price-exp','2h'), False),
            ('2024/05/14 22:00:00', ('--price-exp','2h'), True),
            ('2024/05/14 21:59:59', ('--price-exp','2h'), True),
            ('2024/05/13 23:59:59', ('exclude',), False)]
        for timestamp, options, refreshed in scenarios:
            initial = f'P {timestamp} AAA 3.00 USD\n'
            excluded = options == ('exclude',)
            history = write_input(ws.root/'quotes',initial)
            journal = H+('N AAA\n' if excluded else '')+f12_holding()
            result = f12_refresh(ws,journal,history,provider,() if excluded else options)
            assert f12_refresh_value(result) == {'USD':26 if refreshed else 6}
            requests = f12_requests(provider)
            if refreshed:
                assert any('AAA' in args and args[:1] != ['--batch'] for args in requests)
            else:
                assert all(args[:1] == ['--batch'] or 'AAA' not in args for args in requests), requests
            expected = f12_prices(initial)
            if refreshed:
                expected += [(datetime(2024,5,15),'AAA',13,'USD')]
            assert Counter(f12_prices(history.read_text())) == Counter(expected)


def test_f12_t10():
    with isolated_workspace() as ws:
        for status in (1,0):
            history = write_input(ws.root/'quotes','P 2024/01/01 00:00:00 AAA 3.00 USD\n')
            provider = f12_provider(ws, '2024/05/15 AAA 31.00 USD' if status else None, status=status)
            result = f12_refresh(ws,H+f12_holding(),history,provider)
            assert f12_refresh_value(result) == {'USD':6}
            assert any(line.startswith('Warning:') for line in result.stderr.splitlines()), result.stderr
            assert f12_prices(history.read_text()) == [(datetime(2024,1,1),'AAA',3,'USD')]
