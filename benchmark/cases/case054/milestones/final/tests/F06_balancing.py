# feature: F06
from collections import Counter
from fractions import Fraction as Q
from _helpers import isolated_workspace
from F06_helpers import (f06_xml, f06_amount, f06_postings, f06_expect,
                         f06_reject)


def test_f06_t01():
    with isolated_workspace() as w:
        journal = ('2020-01-01 Several commodities\n'
                   '    Assets:One  7.25 USD\n    Assets:Two  3.5 EUR\n'
                   '    Assets:Three  -1.25 USD\n    Equity:Rest\n')
        f06_expect(w, journal, [('Assets:One','USD',Q('7.25'),False),
            ('Assets:Two','EUR',Q('3.5'),False), ('Assets:Three','USD',Q('-1.25'),False),
            ('Equity:Rest','USD',-6,False), ('Equity:Rest','EUR',Q('-3.5'),False)])
        # Fixed commodity precision makes a sub-half-cent residual zero.
        prefix = 'commodity USD\n    format 1.00 USD\n'
        rounded = '2020-01-01 Precision\n    Assets  1.004 USD\n    Equity  -1.00 USD\n'
        f06_expect(w, prefix+rounded, [('Assets','USD',Q('1.004'),False),
                                     ('Equity','USD',-1,False)])
        f06_reject(w, prefix+rounded.replace('1.004','1.016'))
        f06_reject(w, '2020-01-01 Deficit\n    Assets  7 USD\n    Equity  -6 USD\n')
        f06_reject(w, '2020-01-01 Omissions\n    Assets  7 USD\n    Equity\n    Other\n')


def test_f06_t02():
    with isolated_workspace() as w:
        journal = ('2020-01-01 Groups\n    Assets  7 USD\n    Equity\n'
                   '    [Memo:Budget]  3 EUR\n    [Memo:Rest]\n'
                   '    (Memo:Free)  19 GBP\n')
        f06_expect(w, journal, [('Assets','USD',7,False),('Equity','USD',-7,False),
            ('Memo:Budget','EUR',3,True),('Memo:Rest','EUR',-3,True),
            ('Memo:Free','GBP',19,True)])
        # Globally zero, but each required group has a nonzero remainder.
        f06_reject(w, '2020-01-01 Cross cancellation\n    Assets  7 USD\n'
            '    Equity  -6 USD\n    [Memo:A]  2 USD\n    [Memo:B]  -3 USD\n')
        f06_reject(w, journal.replace('[Memo:Rest]', '[Memo:Rest]  -2 EUR'))
        f06_reject(w, journal.replace('    Equity\n', '    Equity  -6 USD\n'))
        f06_reject(w, journal.replace('    [Memo:Rest]\n',
                                     '    [Memo:Rest]\n    [Memo:Extra]\n'))


def test_f06_t03():
    with isolated_workspace() as w:
        for account, amount in [('Equity:Reserve', 13), ('Liabilities:Bridge', -29)]:
            journal = (f'account {account}\n    default\n\n'
                       f'2020-01-01 Single\n    Assets:Only  {amount} USD\n')
            f06_expect(w, journal, [('Assets:Only','USD',amount,False),
                                   (account,'USD',-amount,False)])


def test_f06_t04():
    with isolated_workspace() as w:
        opening = ('2020-01-01 Opening\n    Assets:Bank  10 USD\n    Equity\n\n'
                   '2020-01-02 Other commodity\n    Assets:Bank  4 EUR\n    Equity\n\n'
                   '2020-01-03 Descendant\n    Assets:Bank:Child  90 USD\n    Equity\n\n')
        check = '2020-01-04 Check\n    Assets:Bank  -3 USD = 7 USD\n    Expenses  3 USD\n'
        root = f06_xml(w, opening+check)
        assert Counter(f06_postings(root, 'Check')) == Counter([('Assets:Bank','USD',-3,False),('Expenses','USD',3,False)])
        wrong = opening+check.replace('= 7 USD', '= 8 USD')
        f06_reject(w, wrong)
        assert Counter(f06_postings(f06_xml(w, wrong, ['--permissive']))) == Counter(f06_postings(root))
        # A commodity-qualified zero allows the remaining EUR; bare zero does not.
        drain = '2020-01-04 Drain\n    Assets:Bank  -10 USD = 0 USD\n    Expenses  10 USD\n'
        root = f06_xml(w, opening+drain)
        assert ('Assets:Bank','USD',-10,False) in f06_postings(root, 'Drain')
        f06_reject(w, opening+drain.replace('= 0 USD', '= 0'))
        empty = opening+drain+'\n2020-01-05 Empty\n    Assets:Bank  -4 EUR = 0\n    Expenses  4 EUR\n'
        assert ('Assets:Bank','EUR',-4,False) in f06_postings(f06_xml(w, empty), 'Empty')


def test_f06_t05():
    with isolated_workspace() as w:
        opening = '2020-02-02 Later date first\n    Assets:Bank  10 USD\n    Equity\n\n'
        assertion = '2020-02-01 Earlier date\n    Assets:Bank  -7 USD = -7 USD\n    Expenses  7 USD\n'
        assert ('Assets:Bank','USD',-7,False) in f06_postings(f06_xml(w, opening+assertion), 'Earlier date')
        f06_reject(w, opening+assertion, ['--check-in-file-order'])
        assertion_file = assertion.replace('= -7 USD', '= 3 USD')
        f06_reject(w, opening+assertion_file)
        assert ('Assets:Bank','USD',-7,False) in f06_postings(f06_xml(w, opening+assertion_file, ['--check-in-file-order']), 'Earlier date')
        assignment = '2020-02-01 Assign\n    Assets:Bank  = 4 USD\n    Equity\n'
        for options, adjustment in [((),4), (['--check-in-file-order'],-6)]:
            assert Counter(f06_postings(f06_xml(w, opening+assignment, options), 'Assign')) == Counter([
                ('Assets:Bank','USD',adjustment,False), ('Equity','USD',-adjustment,False)])
        # Earlier postings in this transaction count; later journal entries do not.
        same = ('2020-03-02 Same transaction\n    Assets:Bank  2 USD\n'
                '    Assets:Bank  = 9 USD\n    Equity\n\n'
                '2020-03-01 Later entry\n    Assets:Bank  100 USD\n    Equity\n')
        rows = f06_postings(f06_xml(w, same), 'Same transaction')
        assert Counter(rows) == Counter([('Assets:Bank','USD',2,False),
            ('Assets:Bank','USD',7,False), ('Equity','USD',-9,False)])
        same_assert = same.replace('Assets:Bank  = 9 USD', 'Assets:Bank  7 USD = 9 USD')
        assert Counter(f06_postings(f06_xml(w, same_assert), 'Same transaction')) == Counter(rows)


def test_f06_t06():
    with isolated_workspace() as w:
        opening = '2020-01-01 Opening\n    Assets:Bank  20 USD\n    Equity\n\n'
        for target, adjustment in [(32,12),(5,-15)]:
            assign = f'2020-01-02 Reconcile\n    Assets:Bank  = {target} USD\n    Equity\n'
            assert Counter(f06_postings(f06_xml(w, opening+assign), 'Reconcile')) == Counter([
                ('Assets:Bank','USD',adjustment,False), ('Equity','USD',-adjustment,False)])
            f06_reject(w, opening+assign.replace('    Equity\n', f'    Equity  {-adjustment+1} USD\n'))


def test_f06_t07():
    with isolated_workspace() as w:
        for annotation, total in [('@ 4 USD',12), ('@@ 17 USD',17)]:
            journal = f'2020-01-01 Cost\n    Assets:Stock  3 ITEM {annotation}\n    Assets:Cash\n'
            root = f06_expect(w, journal, [('Assets:Stock','ITEM',3,False),
                                         ('Assets:Cash','USD',-total,False)])
            post, = [p for p in root.findall('transactions/transaction/postings/posting')
                     if p.findtext('account/name') == 'Assets:Stock']
            assert f06_amount(post.find('cost')) == ('USD',total)
            f06_reject(w, journal.replace('    Assets:Cash\n', f'    Assets:Cash  {-total+1} USD\n'))
        for a, b in [(3,-21),(-5,35)]:
            exchange = f'2020-01-01 Exchange\n    Assets:Stock  {a} ITEM\n    Assets:Cash  {b} USD\n'
            root = f06_expect(w, exchange, [('Assets:Stock','ITEM',a,False),('Assets:Cash','USD',b,False)])
            stock, = [p for p in root.findall('transactions/transaction/postings/posting')
                      if p.findtext('account/name') == 'Assets:Stock']
            assert f06_amount(stock.find('cost')) == ('USD',-b)
            f06_reject(w, exchange.replace(f'{b} USD', f'{-b} USD'))
        for annotation in ['@ 4 ITEM', '@@ 12 ITEM']:
            f06_reject(w, f'2020-01-01 Invalid cost\n    Assets:Stock  3 ITEM {annotation}\n    Equity\n')


def test_f06_t08():
    with isolated_workspace() as w:
        journal = ('2020-01-01 Fractional costs\n    Expenses:A  0.50 bread @ 3.99 USD\n'
                   '    Expenses:B  1.50 bread @ 4.99 USD\n    Assets:Cash  -9.49 USD\n')
        expected = [('Expenses:A','bread',Q('.50'),False),
                    ('Expenses:B','bread',Q('1.50'),False),('Assets:Cash','USD',Q('-9.49'),False)]
        f06_expect(w, journal, expected)
        # Exact cost balancing is also supported, independently of this allowance.
        exact = journal.replace('-9.49', '-9.480')
        f06_expect(w, exact, [*expected[:2],('Assets:Cash','USD',Q('-9.480'),False)])
        f06_reject(w, journal.replace('-9.49','-9.51'))
        # Different supplied price precisions must be respected per posting.
        mixed = journal.replace('3.99 USD', '3.999 USD').replace('-9.49 USD', '-9.490 USD')
        f06_expect(w, mixed, expected)
        f06_reject(w, mixed.replace('-9.490', '-9.500'))
