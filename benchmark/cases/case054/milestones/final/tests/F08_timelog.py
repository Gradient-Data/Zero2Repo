# feature: F08
from collections import Counter
from _helpers import isolated_workspace, independent_quantity
from F02_helpers import f02_run, f02_refusal
from F08_helpers import f08_rows, f08_seconds


def test_f08_t01():
    journal = (
        'i 2024/01/01 23:50:03 Projects:Alpha  Design  ; alpha note\n'
        'i 2024/01/01 23:55:11 Projects:Beta  Review  ; beta note\n'
        'o 2024/01/02 00:10:08 Projects:Alpha\n'
        'o 2024/01/02 00:20:13 Projects:Beta\n'
        'i 2024/01/02 10:00:00 Projects:Gamma\n'
        'o 2024/01/02 10:02:17 Projects:Gamma  Support  ; gamma note\n')
    with isolated_workspace() as ws:
        rows = f08_rows(ws, journal,
            ['account', 'quantity(display_amount)', 'payee', 'note'])
        actual = [(a, independent_quantity(q), p, n) for a, q, p, n in rows]
        assert Counter(actual) == Counter([
            ('Projects:Alpha', 1205, 'Design', 'alpha note'),
            ('Projects:Beta', 1502, 'Review', 'beta note'),
            ('Projects:Gamma', 137, 'Support', 'gamma note')])


def test_f08_t02():
    first = 'i 2024/01/01 09:00:00 Projects:Alpha\n'
    second = 'i 2024/01/01 09:05:00 Projects:Beta\n'
    with isolated_workspace() as ws:
        # Valid neighbors exercise single and identified concurrent exits.
        assert f08_seconds(ws, first + 'o 2024/01/01 09:10:00 Projects:Alpha\n') == [
            ('2024-01-01', 'Projects:Alpha', 600)]
        assert Counter(f08_seconds(ws, first + second +
            'o 2024/01/01 09:10:00 Projects:Beta\n'
            'o 2024/01/01 09:12:00 Projects:Alpha\n')) == Counter([
                ('2024-01-01', 'Projects:Beta', 300),
                ('2024-01-01', 'Projects:Alpha', 720)])
        invalid = [
            'o 2024/01/01 09:10:00 Projects:Alpha\n',
            first + second + 'o 2024/01/01 09:10:00 Projects:Other\n',
            first + 'o 2024/01/01 08:59:59 Projects:Alpha\n',
            first + 'i 2024/01/01 09:01:00 Projects:Alpha\n',
        ]
        for journal in invalid:
            f02_refusal(f02_run(ws, ['register'], journal, now='2024-01-03'))


def test_f08_t03():
    journal = (
        'i 2024/01/01 23:55:03 Projects:Night\n'
        'o 2024/01/02 00:04:08\n'
        'i 2024/01/02 09:00:00 Projects:Exact\n'
        'o 2024/01/02 09:15:00\n'
        'i 2024/01/02 10:00:00 Projects:Over\n'
        'o 2024/01/02 10:15:01\n')
    with isolated_workspace() as ws:
        assert Counter(f08_seconds(ws, journal)) == Counter([
            ('2024-01-01', 'Projects:Night', 545),
            ('2024-01-02', 'Projects:Exact', 900),
            ('2024-01-02', 'Projects:Over', 901)])
        assert Counter(f08_seconds(ws, journal, ['--day-break'])) == Counter([
            ('2024-01-01', 'Projects:Night', 297),
            ('2024-01-02', 'Projects:Night', 248),
            ('2024-01-02', 'Projects:Exact', 900),
            ('2024-01-02', 'Projects:Over', 901)])
        for minutes, night, exact, over in [(15, 900, 900, 1800),
                                           (7, 840, 1260, 1260)]:
            options = ['--time-round', str(minutes)]
            assert Counter(f08_seconds(ws, journal, options)) == Counter([
                ('2024-01-01', 'Projects:Night', night),
                ('2024-01-02', 'Projects:Exact', exact),
                ('2024-01-02', 'Projects:Over', over)])
            segment = 900 if minutes == 15 else 420
            assert Counter(f08_seconds(ws, journal, [*options, '--day-break'])) == Counter([
                ('2024-01-01', 'Projects:Night', segment),
                ('2024-01-02', 'Projects:Night', segment),
                ('2024-01-02', 'Projects:Exact', exact),
                ('2024-01-02', 'Projects:Over', over)])


def test_f08_t04():
    with isolated_workspace() as ws:
        for checkout, state in [('o', '0'), ('O', '1')]:
            journal = ('i 2024/01/01 22:13:07 Projects:Work\n'
                       f'{checkout} 2024/01/02 03:39:19\n')
            rows = f08_rows(ws, journal,
                ['account', 'quantity(display_amount)', 'state', 'checkin', 'checkout'])
            actual = [(a, independent_quantity(q), s, start, end)
                      for a, q, s, start, end in rows]
            assert actual == [('Projects:Work', 19572, state,
                              '2024/01/01 22:13:07', '2024/01/02 03:39:19')]


def test_f08_t05():
    journal = ('i 2024/01/01 23:45:15 Projects:Open\n'
               'i 2024/01/02 00:01:07 Projects:Future\n')
    with isolated_workspace() as ws:
        assert f08_seconds(ws, journal, now='2024-01-02') == [
            ('2024-01-01', 'Projects:Open', 885)]
        # The same future record becomes elapsed activity at a later cutoff;
        # this also tests auto-closing more than one active account.
        assert Counter(f08_seconds(ws, journal, now='2024-01-03')) == Counter([
            ('2024-01-01', 'Projects:Open', 87285),
            ('2024-01-02', 'Projects:Future', 86333)])
