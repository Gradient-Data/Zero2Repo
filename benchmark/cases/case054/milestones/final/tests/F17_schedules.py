# feature: F17
from datetime import date, timedelta
from _helpers import isolated_workspace
from F02_helpers import f02_run, f02_refusal
from F17_helpers import f17_register, f17_balance, f17_budget


def test_f17_t01():
    journal = '''~ monthly
    Assets:Scheduled  13
    Equity

2020-06-05 Actual
    Assets:Actual  7
    Equity
'''
    with isolated_workspace() as ws:
        assert f17_register(ws, journal) == [(date(2020, 6, 5), 'Assets:Actual', 7, 7)]
        assert f17_register(ws, journal, options=['--forecast', 'date < [2020-08-01]']) == [
            (date(2020, 6, 5), 'Assets:Actual', 7, 7),
            (date(2020, 6, 1), 'Assets:Scheduled', 13, 20),
            (date(2020, 7, 1), 'Assets:Scheduled', 13, 33)]


def test_f17_t02():
    journal = '''~ monthly
    Expenses:Food  100
    Assets:Cash

2020-06-03 Lunch
    Expenses:Food:Cafe  30
    Expenses:Other  7
    Assets:Cash

2020-07-03 Dinner
    Expenses:Food:Cafe  20
    Expenses:Other  9
    Assets:Cash
'''
    with isolated_workspace() as ws:
        assert f17_budget(ws, journal, '2020-07-01') == {'Expenses:Food': (30, 100, -70, 30)}
        assert f17_budget(ws, journal, '2020-08-01') == {'Expenses:Food': (50, 200, -150, 25)}
        period = ['-b', '2020-06-01', '-e', '2020-08-01']
        for mode, expected in [('--budget', {'Expenses:Food': -150}),
                               ('--add-budget', {'Expenses:Food': -150, 'Expenses:Other': 16}),
                               ('--unbudgeted', {'Expenses:Other': 16})]:
            assert f17_balance(ws, journal, 'Expenses', [*period, mode]) == expected


def test_f17_t03():
    journal = '''~ monthly from 2020-01-01
    Assets:Monthly  10
    Equity

~ every 2 weeks from 2020-06-10 to 2020-07-10
    Assets:Fortnightly  3
    Equity

2020-06-05 Actual
    Assets:Monthly  4
    Equity
'''
    with isolated_workspace() as ws:
        options = ['--forecast', 'date < [2020-08-01]']
        expected = [
            (date(2020, 6, 5), 'Assets:Monthly', 4, 4),
            (date(2020, 6, 1), 'Assets:Monthly', 10, 14),
            (date(2020, 6, 10), 'Assets:Fortnightly', 3, 17),
            (date(2020, 6, 24), 'Assets:Fortnightly', 3, 20),
            (date(2020, 7, 1), 'Assets:Monthly', 10, 30),
            (date(2020, 7, 8), 'Assets:Fortnightly', 3, 33)]
        assert f17_register(ws, journal, options=options) == expected
        # Display filtering requests scheduled-only rows; running totals still
        # include the actual activity, as for other register display filters.
        assert f17_register(ws, journal, options=[*options, '--display', 'not actual']) == expected[1:]
        assert f17_balance(ws, journal, 'Assets', options) == {
            'Assets:Monthly': 24, 'Assets:Fortnightly': 9}
        assert f17_balance(ws, journal, 'Assets', ['--forecast', 'date < [2020-07-01]']) == {
            'Assets:Monthly': 14, 'Assets:Fortnightly': 6}


def test_f17_t04():
    journal = '''~ monthly
    Assets:Cash:Debit  -12
    Assets:Cash:Credit  9
    Equity

2020-06-10 Opening
    Assets:Cash:Opening  10
    Equity
'''
    with isolated_workspace() as ws:
        # Each debit temporarily fails; the same-date credit restores the
        # predicate for three dates. The fourth date's combined total fails.
        assert f17_register(ws, journal, 'Assets:Cash', ['--forecast', 'total >= 0']) == [
            (date(2020, 6, 10), 'Assets:Cash:Opening', 10, 10),
            (date(2020, 6, 1), 'Assets:Cash:Credit', 9, 7),
            (date(2020, 7, 1), 'Assets:Cash:Credit', 9, 4),
            (date(2020, 8, 1), 'Assets:Cash:Credit', 9, 1)]


        # FP-17.03 and FP-17.04: occurrences from all definitions contribute
        # to same-date continuation. Cross-definition tie order is unspecified.
        split = journal.replace('    Assets:Cash:Credit  9\n    Equity\n',
            '    Equity\n\n~ monthly\n    Assets:Cash:Credit  9\n    Equity\n')
        actual = f17_register(ws, split, 'Assets:Cash', ['--forecast', 'total >= 0'])
        # Enumerate both allowed tie orders independently for each occurrence.
        # A passing individual posting in the terminal date may still appear;
        # the failing combined date prevents all subsequent occurrences.
        possibilities = [[(date(2020, 6, 10), 'Assets:Cash:Opening', 10, 10)]]
        total = 10
        for day in [date(2020, m, 1) for m in (6, 7, 8, 9)]:
            alternatives = []
            for order in [('Debit', 'Credit'), ('Credit', 'Debit')]:
                running = total
                rows = []
                for name in order:
                    amount = -12 if name == 'Debit' else 9
                    running += amount
                    if running >= 0:
                        rows.append((day, 'Assets:Cash:' + name, amount, running))
                alternatives.append(rows)
            possibilities = [prefix + suffix for prefix in possibilities for suffix in alternatives]
            total -= 3
        assert actual in possibilities, actual


def test_f17_t05():
    journal = '''~ daily from 2020-06-15
    Assets:Daily  1
    Equity
'''
    with isolated_workspace() as ws:
        for options, days in [([], 1825), (['--forecast-years', '1'], 365),
                              (['--forecast-years', '2'], 730)]:
            rows = f17_register(ws, journal, options=['--forecast', 'true', *options])
            assert rows == [(date(2020, 6, 15) + timedelta(days=i), 'Assets:Daily', 1, i + 1)
                            for i in range(days + 1)]
        bad = f02_run(ws, ['register'], '~ wobble\n    Assets:Daily  1\n    Equity\n')
        f02_refusal(bad)
