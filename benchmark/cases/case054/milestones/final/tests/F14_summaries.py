# feature: F14
from fractions import Fraction
import re
from _helpers import isolated_workspace, independent_quantity
from F11_helpers import f11_accounts
from F14_helpers import F14_ACTIVITY, F14_TEAMS, f14_register, f14_groups


def test_f14_t01():
    with isolated_workspace() as ws:
        monthly = f14_register(ws, F14_ACTIVITY, ['--monthly'], 'date')
        assert monthly == [('2020-01-01', 40, 40), ('2020-02-01', 120, 160)]
        payees = f14_register(ws, F14_ACTIVITY, ['--by-payee'])
        assert len(payees) == 2
        assert {key: amount for key, amount, _ in payees} == {'Alpha': 60, 'Beta': 100}
        weekdays = f14_register(ws, F14_ACTIVITY, ['--dow'], 'format_date(date, "%u")')
        assert len(weekdays) == 2
        assert {key: amount for key, amount, _ in weekdays} == {'1': 60, '2': 100}
        assert f14_groups(ws) == {'2020-01': [(40, 40)], '2020-02': [(120, 120)]}
        assert f14_groups(ws, cumulative=True) == {
            '2020-01': [(40, 40)], '2020-02': [(120, 160)]}
        assert f14_register(ws, F14_ACTIVITY, ['--subtotal'], 'account') == [
            ('Expenses:Food', 160, 160)]


def test_f14_t02():
    with isolated_workspace() as ws:
        # Unequal steps make first/current midpoint and extrapolated trends
        # disagree with a running mean. Include a decrease to require a
        # negative deviation, while keeping means exactly representable.
        values = [10, 34, 7, 65]
        payees = ['Alpha', 'Beta', 'Alpha', 'Beta']
        activity = F14_ACTIVITY.replace('  30\n', '  34\n').replace(
            '  50\n', '  7\n').replace('  70\n', '  65\n')
        means = [Fraction(sum(values[:i]), i) for i in range(1, len(values)+1)]
        assert f14_register(ws, activity, ['--average']) == list(zip(payees, values, means))
        # Deviation is composed with the average option to select its running basis.
        assert f14_register(ws, activity, ['--average', '--deviation']) == [
            (p, value, value-mean) for p, value, mean in zip(payees, values, means)]
        rows = f11_accounts(ws, F14_TEAMS, ['--percent','--no-total'], selection='Expenses')
        assert set(rows) == {'Expenses', 'Expenses:Food', 'Expenses:Travel',
                             'Expenses:Travel:Air', 'Expenses:Travel:Rail'}
        expected = {'Expenses': Fraction(100), 'Expenses:Food': Fraction(9000, 220),
                    'Expenses:Travel': Fraction(13000, 220),
                    'Expenses:Travel:Air': Fraction(12000, 130),
                    'Expenses:Travel:Rail': Fraction(1000, 130)}
        for name, value in expected.items():
            match = re.fullmatch(r'([0-9]+\.[0-9]{2})%', rows[name][0])
            assert match is not None, rows
            # Percent rendering has two decimal places; accept the rounding cell.
            assert abs(independent_quantity(match[1]) - value) <= Fraction(1, 200)


def test_f14_t03():
    with isolated_workspace() as ws:
        retained = f11_accounts(ws, F14_TEAMS, ['--pivot', 'Team', '--flat'],
                                selection='Expenses')
        assert {k: independent_quantity(v[0]) for k, v in retained.items()} == {
            'Team:Blue:Expenses:Food': 60,
            'Team:Blue:Expenses:Travel:Air': 100,
            'Team:Red:Expenses:Food': 30,
            'Team:Red:Expenses:Travel:Air': 20,
            'Team:Red:Expenses:Travel:Rail': 10, 'GRAND': 220}
        replaced = f11_accounts(ws, F14_TEAMS, ['--pivot-only', 'Team', '--flat'],
                                selection='Expenses')
        assert {k: independent_quantity(v[0]) for k, v in replaced.items()} == {'Team:Blue': 160, 'Team:Red': 60, 'GRAND': 220}


def test_f14_t04():
    with isolated_workspace() as ws:
        baseline = f14_register(ws, F14_TEAMS)
        assert baseline == [('One', 30, 30), ('One', 10, 40),
                            ('Two', 60, 100), ('Two', 100, 200), ('Three', 20, 220)]
        assert f14_register(ws, F14_TEAMS, ['--collapse']) == [
            ('One', 40, 40), ('Two', 160, 200), ('Three', 20, 220)]
        assert f14_register(ws, F14_TEAMS, ['--head', '1']) == baseline[:2]
        assert f14_register(ws, F14_TEAMS, ['--tail', '2']) == baseline[2:]
