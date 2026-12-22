# feature: F16
from datetime import date
from _helpers import isolated_workspace
from F01_helpers import f01_run, f01_success
from F16_helpers import f16_inventory, f16_stats


JOURNAL = '''account Assets:Idle
account Assets:Deep:Idle
account Expenses:Unused

2020-06-08 * Market
    ; Group: shared
    Assets:Cash  5 USD
        ; Desk: blue
    Equity:Seed  -5 USD

2020-06-09 Market
    Assets:Cash  3 USD
        ; Desk: red
    Expenses:Food  -3 USD

2020-05-16 Older
    Assets:Stock  2 LOT {4 USD} @ 4 USD
    Equity:Seed  -8 USD
'''


def test_f16_t01():
    with isolated_workspace() as ws:
        def inventory(command, *options):
            return set(f16_inventory(ws, JOURNAL, command, *options))
        declared = {'Assets:Idle', 'Assets:Deep:Idle', 'Expenses:Unused'}
        used = {'Assets:Cash', 'Assets:Stock', 'Equity:Seed', 'Expenses:Food'}
        assert inventory('accounts') == used | declared
        assert inventory('accounts', 'Assets') == {
            'Assets:Cash', 'Assets:Stock', 'Assets:Idle', 'Assets:Deep:Idle'}
        assert inventory('accounts', '--limit', 'depth <= 2') == (
            used | declared) - {'Assets:Deep:Idle'}
        # Posting predicates cannot discard declared accounts. Each query has
        # no matching activity, and therefore no used-but-undeclared accounts.
        for options in [('@Nobody',), ('--limit', 'commodity == "ABSENT"'),
                        ('--begin', '2021-01-01')]:
            assert inventory('accounts', *options) == declared
        assert inventory('accounts', '--limit', 'account =~ /^Assets:/ and payee =~ /Nobody/ and depth <= 2') == {'Assets:Idle'}
        assert inventory('payees') == {'Market', 'Older'}
        assert inventory('commodities') == {'USD', 'LOT'}
        assert inventory('tags') == {'Group', 'Desk'}
        for command, expected in [('payees', {'Older'}),
                                  ('commodities', {'LOT', 'USD'}), ('tags', set())]:
            assert inventory(command, 'Assets:Stock') == expected
        for command in ('payees', 'commodities', 'tags'):
            assert inventory(command, '@Nobody') == set()


def test_f16_t02():
    with isolated_workspace() as ws:
        def counts(command, *options):
            return f16_inventory(ws, JOURNAL, command, *options, counts=True)
        assert counts('accounts') == {
            'Assets:Cash': 2, 'Assets:Stock': 1, 'Equity:Seed': 2,
            'Expenses:Food': 1, 'Assets:Idle': 0, 'Assets:Deep:Idle': 0,
            'Expenses:Unused': 0}
        assert counts('payees') == {'Market': 4, 'Older': 2}
        # The cost's USD and the amount's lot-price USD are the same posting
        # occurrence in the ordinary (annotation-stripped) inventory.
        assert counts('commodities') == {'USD': 6, 'LOT': 1}
        assert counts('tags') == {'Group': 2, 'Desk': 2}
        assert counts('tags', '--values') == {
            'Group: shared': 2, 'Desk: blue': 1, 'Desk: red': 1}
        assert set(f16_inventory(ws, JOURNAL, 'tags', '--values')) == {
            'Group: shared', 'Desk: blue', 'Desk: red'}
        assert counts('accounts', 'Assets:Cash', '--begin', '2020-06-09') == {'Assets:Cash': 1}
        assert counts('payees', 'Assets') == {'Market': 2, 'Older': 1}
        assert counts('commodities', 'Assets') == {'USD': 3, 'LOT': 1}
        assert counts('tags', 'Assets', '--values') == {
            'Group: shared': 1, 'Desk: blue': 1, 'Desk: red': 1}
        assert counts('accounts', '@Nobody') == {
            'Assets:Idle': 0, 'Assets:Deep:Idle': 0, 'Expenses:Unused': 0}


def test_f16_t03():
    # Include both sides of recency boundaries and a future posting. The
    # expected fields below use independent calendar arithmetic, not a product
    # round-trip or the reference's summary as an oracle.
    dates = ['2020-05-15', '2020-05-16', '2020-05-31', '2020-06-01',
             '2020-06-07', '2020-06-08', '2020-06-14', '2020-06-15', '2020-06-16']
    activity = [(date.fromisoformat(day), 'Assets:One' if i % 2 else 'Assets:Two',
                 'Shop' if i % 3 else 'Rent', i % 3 == 0)
                for i, day in enumerate(dates)]
    journal = ''.join(
        f'{day} {"* " if cleared else ""}{payee}\n'
        f'    {account}  1 USD\n    Equity:Seed  -1 USD\n\n'
        for day, account, payee, cleared in activity)
    with isolated_workspace() as ws:
        for reporting, selection in [('2020-06-15', 'Assets'),
                                     ('2020-06-01', 'Assets'),
                                     ('2020-06-15', 'Assets:One')]:
            chosen = [row for row in activity if row[1].startswith(selection)]
            today = date.fromisoformat(reporting)
            past = [row[0] for row in chosen if row[0] <= today]
            first, last = min(row[0] for row in chosen), max(row[0] for row in chosen)
            actual = f16_stats(f01_success(f01_run(ws, [
                '--now', reporting, '--date-format', '%Y-%m-%d',
                'stats', selection], journal)))
            assert actual == {
                'range': (first.isoformat(), last.isoformat()),
                'days': (last-first).days + 1,
                'accounts': len({row[1] for row in chosen}),
                'postings': len(chosen),
                'uncleared': sum(not row[3] for row in chosen),
                'since': (today-max(past)).days,
                'seven': sum(0 <= (today-row[0]).days <= 7 for row in chosen),
                'thirty': sum(0 <= (today-row[0]).days <= 30 for row in chosen),
                'month': sum(row[0] <= today and row[0].year == today.year and
                             row[0].month == today.month for row in chosen),
            }
        empty = f01_run(ws, ['stats', '@Nobody'], journal)
        assert f01_success(empty) == ''
