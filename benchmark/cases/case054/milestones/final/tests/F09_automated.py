# feature: F09
from collections import Counter
from fractions import Fraction
from _helpers import isolated_workspace, read_xml, quantity_records
from F01_helpers import f01_run, f01_success
from F02_helpers import f02_refusal
from F04_helpers import f04_rows
from F06_helpers import f06_xml, f06_postings, f06_reject


def test_f09_t01():
    before = '''2020-01-01 Before
    Expenses:Food  5 USD
    Assets:Cash  -5 USD
'''
    rule = '''= /^Expenses:Food$/
    Assets:Reward  0.2
    Income:Reward  -0.2
    [Budget:Used]  0.5
    [Budget:Available]  -0.5
'''
    after = '''2020-01-02 After
    Expenses:Food  10 USD
    Expenses:Food  15 USD
    Expenses:Other  7 USD
    Assets:Cash  -32 USD
2020-01-03 Unmatched
    Expenses:Other  9 USD
    Assets:Cash  -9 USD
'''
    with isolated_workspace() as ws:
        root = f06_xml(ws, before + rule + after)
        assert Counter(f06_postings(root, 'Before')) == Counter([
            ('Expenses:Food','USD',5,False), ('Assets:Cash','USD',-5,False)])
        expected = [('Expenses:Food','USD',10,False), ('Expenses:Food','USD',15,False),
                    ('Expenses:Other','USD',7,False), ('Assets:Cash','USD',-32,False)]
        for amount in (10, 15):
            expected += [('Assets:Reward','USD',amount / 5,False),
                         ('Income:Reward','USD',-amount / 5,False),
                         ('Budget:Used','USD',amount / 2,True),
                         ('Budget:Available','USD',-amount / 2,True)]
        assert Counter(f06_postings(root, 'After')) == Counter(expected)
        assert Counter(f06_postings(root, 'Unmatched')) == Counter([
            ('Expenses:Other','USD',7+2,False), ('Assets:Cash','USD',-9,False)])
        # Both groups balance in the live control. Each must also be checked
        # independently: an opposite residual in the other group cannot help.
        for bad_rule in (
            '= /^Expenses:Food$/\n    Assets:Reward  0.2\n',
            '= /^Expenses:Food$/\n    [Budget:Used]  0.5\n',
            '= /^Expenses:Food$/\n    Assets:Reward  0.2\n    [Budget:Used]  -0.2\n',
            '= /^Expenses:Food$/\n    Assets:Reward  0.2\n\n'
            '= /^Expenses:Food$/\n    Income:Reward  -0.2\n',
        ):
            f06_reject(ws, before + bad_rule + after)


def test_f09_t02():
    journal = '''2020-01-01 Opening
    Assets:Reserve  13 USD
    Equity:Opening  -13 USD
= /^Expenses:Stock$/
    (CostShare)  0.25
    (Units:$account)  (amount * 2)
    (Category:%(tag("Project")))  (amount * 3)
    (Prior)  (to_amount(account("Assets:Reserve").total))
2020-01-02 Purchase
    Expenses:Stock  4 STK @ 6 USD
      ; Project: Research
    Assets:Cash  -24 USD
2020-01-03 Refill
    Assets:Reserve  7 USD
    Equity:Opening  -7 USD
2020-01-04 PurchaseAgain
    Expenses:Stock  2 STK @ 10 USD
      ; Project: Tools
    Assets:Cash  -20 USD
'''
    with isolated_workspace() as ws:
        root = f06_xml(ws, journal)
        for payee, count, cost, category, reserve in (
            ('Purchase',4,24,'Research',13), ('PurchaseAgain',2,20,'Tools',20)):
            assert Counter(f06_postings(root, payee)) == Counter([
                ('Expenses:Stock','STK',count,False), ('Assets:Cash','USD',-cost,False),
                ('CostShare','STK',Fraction(count, 4),True),
                ('Units:Expenses:Stock','STK',count * 2,True),
                ('Category:' + category,'STK',count * 3,True),
                ('Prior','USD',reserve,True)])
        assert Counter(tuple(row) for row in quantity_records((map(tuple, f04_rows(ws, journal,
            ['payee', 'quantity(cost)', 'commodity(cost)'], options=['--empty'], selection='^CostShare$'))), (1,))) == Counter(tuple(row) for row in quantity_records(([
                ('Purchase','6','USD'), ('PurchaseAgain','5','USD')]), (1,)))
        f06_reject(ws, journal.split('2020-01-03 Refill')[0].replace('(CostShare)  0.25', '(CostShare)'))


def test_f09_t03():
    journal = '''= /^Expenses:Food$/
    ; matched note
    ; RuleTag: matched
    * (Budget:Cleared)  0.1
      ; cleared note
      ; GeneratedTag: first
    ! (Budget:Pending)  0.2
      ; pending note
      ; GeneratedTag: second
2020-01-01 Meal
    Expenses:Food  30 USD
    Expenses:Food  20 USD
    Assets:Cash  -50 USD
'''
    fields = ['account', 'quantity(amount)', 'tag("RuleTag")', 'tag("GeneratedTag")',
              'note =~ /matched note/ ? 1 : 0', 'note =~ /cleared note/ ? 1 : 0',
              'note =~ /pending note/ ? 1 : 0']
    with isolated_workspace() as ws:
        rows = f04_rows(ws, journal, fields, selection='')
        # The PRD specifies the matched recipient and the generated posting's
        # own note/tag. It does not forbid additional inherited rule metadata.
        ordinary = [tuple(row) for row in rows if not row[0].startswith('Budget:')]
        assert Counter(tuple(row) for row in quantity_records((ordinary), (1, 4, 5, 6))) == Counter(tuple(row) for row in quantity_records(([
            ('Assets:Cash','-50','','','0','0','0'),
            ('Expenses:Food','30','matched','','1','0','0'),
            ('Expenses:Food','20','matched','','1','0','0')]), (1, 4, 5, 6)))
        generated = [tuple(row[:2] + row[3:4] + row[5:])
                     for row in rows if row[0].startswith('Budget:')]
        assert Counter(tuple(row) for row in quantity_records((generated), (1, 3, 4))) == Counter(tuple(row) for row in quantity_records(([
            ('Budget:Cleared','3','first','1','0'),
            ('Budget:Cleared','2','first','1','0'),
            ('Budget:Pending','6','second','0','1'),
            ('Budget:Pending','4','second','0','1')]), (1, 3, 4)))
        root = f06_xml(ws, journal)
        states = Counter((p.findtext('account/name'), p.get('state', ''))
                         for p in root.findall('transactions/transaction/postings/posting'))
        assert states == Counter({('Expenses:Food',''):2, ('Assets:Cash',''):1,
                                  ('Budget:Cleared','cleared'):2, ('Budget:Pending','pending'):2})
        # A non-uncleared containing transaction supplies both template states.
        for marker, inherited in [('*', 'cleared'), ('!', 'pending')]:
            root = f06_xml(ws, journal.replace('2020-01-01 Meal',
                                               f'2020-01-01 {marker} Meal'))
            states = Counter((p.findtext('account/name'), p.get('state', ''))
                             for p in root.findall('transactions/transaction/postings/posting'))
            assert states == Counter({('Expenses:Food', inherited): 2,
                                      ('Assets:Cash', inherited): 1,
                                      ('Budget:Cleared', inherited): 2,
                                      ('Budget:Pending', inherited): 2})


def test_f09_t04():
    rules = '''= "group:one" :: /^Income:Salary$/
    (Generated:One)  -0.1
= "group:two" :: /^Income:Salary$/
    (Generated:Two)  -0.2
= independent :: /^Income:Salary$/
    (Generated:Other)  -0.3
'''
    controls = ['', '= "^group:" disable\n', '= "^group:" enable\n',
                '= "^group:" delete\n', '= "^group:" enable\n']
    journal = rules
    for index, control in enumerate(controls, 1):
        journal += control + f'''2020-02-0{index} Stage{index}
    Assets:Bank  100 USD
    Income:Salary  -100 USD
'''
    with isolated_workspace() as ws:
        result = f01_run(ws, ['xml'], journal)
        f01_success(result)
        assert any(line.startswith('Warning:') for line in result.stderr.splitlines()), result.stderr
        root = read_xml(result.stdout)
        assert len(root.findall('transactions/transaction')) == 5
        for index in range(1,6):
            expected = [('Assets:Bank','USD',100,False), ('Income:Salary','USD',-100,False),
                        ('Generated:Other','USD',30,True)]
            if index in (1,3):
                expected += [('Generated:One','USD',10,True), ('Generated:Two','USD',20,True)]
            assert Counter(f06_postings(root, f'Stage{index}')) == Counter(expected)


def test_f09_t05():
    rule = '= allocation :: /^Expenses:Food$/\n    (Budget:Food)  0.1\n'
    transaction = '''2020-01-01 Meal
    Expenses:Food  40 USD
    Assets:Cash  -40 USD
'''
    expected = [('Expenses:Food','USD',40,False), ('Assets:Cash','USD',-40,False),
                ('Budget:Food','USD',4,True)]
    with isolated_workspace() as ws:
        assert Counter(f06_postings(f06_xml(ws, rule + transaction))) == Counter(expected)
        for control in ('', '= allocation disable\n'):
            f02_refusal(f01_run(ws, ['xml'], rule + control + rule + transaction))
        for command in ('enable','disable','delete'):
            result = f01_run(ws, ['xml'], rule + f'= absent {command}\n' + transaction)
            f01_success(result)
            assert any(line.startswith('Warning:') for line in result.stderr.splitlines()), result.stderr
            assert Counter(f06_postings(read_xml(result.stdout))) == Counter(expected)
