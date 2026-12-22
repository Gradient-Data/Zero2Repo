# feature: F10
from collections import Counter
from _helpers import isolated_workspace, independent_quantity
from F01_helpers import f01_run
from F02_helpers import f02_refusal
from F08_helpers import f08_rows
from F10_helpers import f10_records


QUERY_JOURNAL = '''2020-01-01 (R17) Orchard
    Assets:Checking  11 USD
      ; violet receipt
      ; Project: North
    Equity:Opening  -11 USD
2020-01-02 (R28) Harbor
    Expenses:Food  23 USD
      ; amber receipt
      ; Project: South
    Assets:Checking  -23 USD
2020-01-03 (R39) Orchard
    Expenses:Travel  7 EUR
      ; violet invoice
      ; Other: North
    Assets:Wallet  -7 EUR
'''
ALL_QUERY = [('Orchard','Assets:Checking',11), ('Orchard','Equity:Opening',-11),
             ('Harbor','Expenses:Food',23), ('Harbor','Assets:Checking',-23),
             ('Orchard','Expenses:Travel',7), ('Orchard','Assets:Wallet',-7)]


def test_f10_t01():
    with isolated_workspace() as ws:
        assert f10_records(ws, QUERY_JOURNAL) == Counter(ALL_QUERY)
        cases = [
            (['account','^Assets:Checking$'], [0,3]),
            (['payee','^Orchard$'], [0,1,4,5]),
            (['code','^R28$'], [2,3]),
            (['note','violet'], [0,4]),
            (['expr','commodity == "EUR"'], [4,5]),
            (['meta','Project'], [0,2]),
            (['meta','Project=North'], [0]),
            (['expr','quantity(amount) > 10'], [0,2]),
        ]
        for query, indices in cases:
            assert f10_records(ws, QUERY_JOURNAL, query) == Counter(ALL_QUERY[i] for i in indices), query


def test_f10_t02():
    with isolated_workspace() as ws:
        cases = [
            (['^Expenses:Food$', 'or', '^Expenses:Travel$', 'and', 'not', 'payee', '^Orchard$'], [2]),
            (['^Expenses:Food$', 'or', '^Expenses:Travel$', 'and', 'payee', '^Orchard$'], [2,4]),
            (['(', '^Expenses:Food$', 'or', '^Expenses:Travel$', ')', 'and', 'payee', '^Orchard$'], [4]),
            (['not', '^Expenses:', 'and', 'payee', '^Orchard$'], [0,1,5]),
            (['^MissingAccount$'], []),
        ]
        for query, indices in cases:
            assert f10_records(ws, QUERY_JOURNAL, query) == Counter(ALL_QUERY[i] for i in indices), query
        # Refusal is observed directly, never interpreted as an empty selection.
        f02_refusal(f01_run(ws, ['register','expr','amount > )'], QUERY_JOURNAL))


def test_f10_t03():
    journal = ''.join(f'''2020-06-{day:02d} Day{day}
    Assets:Calendar  {day} USD
    Equity:Opening  -{day} USD
''' for day in (13,14,15,16,17))
    with isolated_workspace() as ws:
        def expected(days):
            return Counter((f'Day{d}','Assets:Calendar',d,f'2020-06-{d:02d}') for d in days)
        fields_calendar = ('payee','account','quantity(amount)', 'format_date(date, "%Y-%m-%d")')
        assert f10_records(ws, journal, ['^Assets:Calendar$'], fields_calendar) == expected((13,14,15,16,17))
        for options, days in [(['--begin','2020-06-14','--end','2020-06-16'], (14,15)),
                              (['--period','from 2020-06-14 to 2020-06-16'], (14,15)),
                              (['--current'], (13,14,15)),
                              (['--now','2020-06-14','--current'], (13,14))]:
            assert f10_records(ws, journal, ['^Assets:Calendar$', *options], fields_calendar) == expected(days)
        timelog = ''.join(f'i 2024/01/02 {hour}:00:00 Projects:H{hour}\n'
                          f'o 2024/01/02 {hour}:02:00 Projects:H{hour}\n'
                          for hour in ('08','09','10','11'))
        fields = ['format_datetime(datetime, "%Y-%m-%d %H:%M:%S")', 'account', 'quantity(amount)']
        def sessions(options):
            return Counter((stamp, account, independent_quantity(q))
                           for stamp, account, q in f08_rows(ws, timelog, fields, options))
        assert sessions([]) == Counter((f'2024-01-02 {h}:00:00', f'Projects:H{h}',120) for h in ('08','09','10','11'))
        assert sessions(['--begin','2024/01/02 09:00:00','--end','2024/01/02 11:00:00']) == Counter([
            ('2024-01-02 09:00:00','Projects:H09',120), ('2024-01-02 10:00:00','Projects:H10',120)])


def test_f10_t04():
    journal = ''.join(f'''2020-01-0{i} Entry{i}
    Assets:Flow  {q} USD
    Equity:Opening  -{q} USD
''' for i,q in ((1,5),(2,7),(3,11)))
    fields = ('payee','quantity(amount)','quantity(total)')
    with isolated_workspace() as ws:
        def report(options):
            return f10_records(ws, journal, ['^Assets:Flow$', *options], fields, (1,2))
        assert report([]) == Counter([('Entry1',5,5), ('Entry2',7,12), ('Entry3',11,23)])
        predicate = 'payee != "Entry2"'
        assert report(['--limit',predicate]) == Counter([('Entry1',5,5), ('Entry3',11,16)])
        assert report(['--display',predicate]) == Counter([('Entry1',5,5), ('Entry3',11,23)])


def test_f10_t05():
    journal = '''= /^Assets:Source$/
    Generated:Real  0.1
    Generated:Offset  -0.1
    (Generated:Virtual)  0.2
2020-01-01 * Cleared
    Assets:Source  10 USD
    Equity:Opening  -10 USD
2020-01-02 ! Pending
    Assets:Pending  20 USD
    Equity:Opening  -20 USD
2020-01-03 Unmarked
    Assets:Unmarked  30 USD
    Equity:Opening  -30 USD
    (Memo:Virtual)  9 USD
    [Memo:Balanced]  4 USD
    [Memo:Offset]  -4 USD
'''
    base = [('Cleared','Assets:Source',10,1,0), ('Cleared','Equity:Opening',-10,1,0),
            ('Cleared','Generated:Real',1,1,0), ('Cleared','Generated:Offset',-1,1,0),
            ('Cleared','Generated:Virtual',2,1,0),
            ('Pending','Assets:Pending',20,0,1), ('Pending','Equity:Opening',-20,0,1),
            ('Unmarked','Assets:Unmarked',30,0,0), ('Unmarked','Equity:Opening',-30,0,0),
            ('Unmarked','Memo:Virtual',9,0,0), ('Unmarked','Memo:Balanced',4,0,0),
            ('Unmarked','Memo:Offset',-4,0,0)]
    fields = ('payee','account','quantity(amount)','cleared ? 1 : 0','pending ? 1 : 0')
    with isolated_workspace() as ws:
        for options, selected in [([],base), (['--cleared'],base[:5]),
                                  (['--pending'],base[5:7]), (['--uncleared'],base[5:]),
                                  (['--real'], [r for r in base if r[1] not in ('Generated:Virtual','Memo:Virtual','Memo:Balanced','Memo:Offset')]),
                                  (['--actual'], [r for r in base if not r[1].startswith('Generated:')])]:
            assert f10_records(ws, journal, options, fields, (2,3,4)) == Counter(selected), options


def test_f10_t06():
    journal = '''2020-01-01 Split
    Expenses:Food  20 USD
    Expenses:Tips  3 USD
    Assets:Cash  -18 USD
    Liabilities:Card  -5 USD
2020-01-02 Other
    Expenses:Travel  8 USD
    Assets:Cash  -8 USD
2020-01-03 Again
    Expenses:Food  7 USD
    Assets:Bank  -7 USD
'''
    matches = [('Split','Expenses:Food',20), ('Again','Expenses:Food',7)]
    counterparts = [('Split','Expenses:Tips',3), ('Split','Assets:Cash',-18),
                    ('Split','Liabilities:Card',-5), ('Again','Assets:Bank',-7)]
    with isolated_workspace() as ws:
        assert f10_records(ws, journal, ['^Expenses:Food$']) == Counter(matches)
        assert f10_records(ws, journal, ['^Expenses:Food$','--related']) == Counter(counterparts)
        assert f10_records(ws, journal, ['^Expenses:Food$','--related','--related-all']) == Counter(matches + counterparts)
