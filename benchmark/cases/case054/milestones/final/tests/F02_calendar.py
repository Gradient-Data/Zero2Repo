# feature: F02
from datetime import date, datetime, timedelta, timezone
from _helpers import isolated_workspace, local_date_bracket
from F02_helpers import (f02_run, f02_eval, f02_refusal, f02_journal, f02_rows)


def test_f02_t01():
    with isolated_workspace() as ws:
        assert f02_eval(ws, '[2024-02-29]') == '2024/02/29\n'
        for stamp in ['2024-02-29 00:00:00', '2024-02-29 13:24:56', '2024-12-31 23:59:59']:
            assert f02_eval(ws, f"to_datetime('{stamp}')") == stamp.replace('-', '/') + '\n'
        assert f02_rows(ws, f02_journal([('2024-02-29', 17)])) == [(date(2024, 2, 29), 17)]
        assert f02_rows(ws, f02_journal([('03/04/2024', 19)]),
                        options=['--input-date-format', '%d/%m/%Y']) == [(date(2024, 4, 3), 19)]
        assert f02_eval(ws, "to_date('03/04/2024')", options=[
            '--input-date-format', '%d/%m/%Y']) == '2024/04/03\n'
        for expr in ['[2023-02-29]', '[2024-04-31]', '[not-a-date]']:
            f02_refusal(f02_run(ws, ['eval', expr]))
        f02_refusal(f02_run(ws, ['register'], f02_journal([('2023-02-29', 1)])))


def test_f02_t02():
    # Mid-month dates avoid imposing a month-end rollover policy.
    with isolated_workspace() as ws:
        for now, cases in [
            ('2024-05-15', [('today', '2024/05/15'), ('yesterday', '2024/05/14'),
                ('tomorrow', '2024/05/16'), ('3 days ago', '2024/05/12'),
                ('3 days hence', '2024/05/18'), ('2 weeks ago', '2024/05/01'),
                ('2 weeks hence', '2024/05/29'), ('3 months ago', '2024/02/15'),
                ('3 months hence', '2024/08/15'), ('2 quarters ago', '2023/11/15'),
                ('2 quarters hence', '2024/11/15'), ('2 years ago', '2022/05/15'),
                ('2 years hence', '2026/05/15')]),
            ('2025-01-10', [('today', '2025/01/10'), ('yesterday', '2025/01/09'),
                ('tomorrow', '2025/01/11'), ('2 months ago', '2024/11/10')])]:
            for expr, expected in cases:
                assert f02_eval(ws, '[' + expr + ']', now=now) == expected + '\n', expr
            assert f02_eval(ws, 'today', now=now) == now.replace('-', '/') + '\n'
            assert f02_eval(ws, 'now', now=now) == now.replace('-', '/') + ' 00:00:00\n'
        # FP-02.01/.02: a supplied timestamp retains its time of day.
        assert f02_eval(ws, 'now', now='2024-05-15 13:24:56') == '2024/05/15 13:24:56\n'


def test_f02_t03():
    for tz, hours in [('XXX12', -12), ('XXX-14', 14)]:
        with isolated_workspace(timezone=tz) as ws:
            for expr in ['today', 'now']:
                result = f02_run(ws, ['eval', expr], now=None)
                assert result.returncode == 0, result.stderr
                fmt = '%Y/%m/%d' if expr == 'today' else '%Y/%m/%d %H:%M:%S'
                observed = datetime.strptime(result.stdout, fmt + '\n').date()
                before, after = local_date_bracket(result, timezone(timedelta(hours=hours)))
                assert before <= observed <= after, (tz, result.stdout, before, after)


def test_f02_t04():
    ranges = [
        ('2024', '2024-01-01', '2025-01-01'),
        ('2024/02', '2024-02-01', '2024-03-01'),
        ('2024/02/29', '2024-02-29', '2024-03-01'),
        ('last day', '2024-05-14', '2024-05-15'),
        ('this day', '2024-05-15', '2024-05-16'),
        ('next day', '2024-05-16', '2024-05-17'),
        ('last week', '2024-05-05', '2024-05-12'),
        ('this week', '2024-05-12', '2024-05-19'),
        ('next week', '2024-05-19', '2024-05-26'),
        ('last month', '2024-04-01', '2024-05-01'),
        ('this month', '2024-05-01', '2024-06-01'),
        ('next month', '2024-06-01', '2024-07-01'),
        ('last quarter', '2024-01-01', '2024-04-01'),
        ('this quarter', '2024-04-01', '2024-07-01'),
        ('next quarter', '2024-07-01', '2024-10-01'),
        ('last year', '2023-01-01', '2024-01-01'),
        ('this year', '2024-01-01', '2025-01-01'),
        ('next year', '2025-01-01', '2026-01-01')]
    with isolated_workspace() as ws:
        for period, begin, end in ranges:
            begin, end = date.fromisoformat(begin), date.fromisoformat(end)
            entries = [(begin - timedelta(days=1), 1), (begin, 2),
                       (end - timedelta(days=1), 4), (end, 8)]
            assert sorted(f02_rows(ws, f02_journal(entries), period)) == sorted([
                (begin, 2), (end - timedelta(days=1), 4)]), period


def test_f02_t05():
    # Known calendar boundaries, independently specified, with explicit origin.
    intervals = [
        ('daily', '2024-01-08', '2024-01-09'),
        ('weekly', '2024-01-14', '2024-01-21'),
        ('biweekly', '2024-01-21', '2024-02-04'),
        ('monthly', '2024-02-07', '2024-03-07'),
        ('bimonthly', '2024-03-07', '2024-05-07'),
        ('quarterly', '2024-04-07', '2024-07-07'),
        ('yearly', '2025-01-07', '2026-01-07'),
        ('every 3 days', '2024-01-10', '2024-01-13'),
        ('every 3 weeks', '2024-01-28', '2024-02-18'),
        ('every 3 months', '2024-04-07', '2024-07-07'),
        ('every 3 quarters', '2024-10-07', '2025-07-07'),
        ('every 3 years', '2027-01-07', '2030-01-07')]
    with isolated_workspace() as ws:
        begin = date(2024, 1, 7)
        for interval, middle, end in intervals:
            middle, end = date.fromisoformat(middle), date.fromisoformat(end)
            entries = [(begin - timedelta(days=1), 16), (begin, 1),
                       (middle - timedelta(days=1), 2), (middle, 4),
                       (end - timedelta(days=1), 8), (end, 32)]
            period = f'{interval} from {begin} to {end}'
            assert f02_rows(ws, f02_journal(entries), period,
                            ['--align-intervals']) == [(begin, 3), (middle, 12)], interval
        f02_refusal(f02_run(ws, ['register', '--period', 'every wobble'],
                               f02_journal([(begin, 1)])))


def test_f02_t06():
    with isolated_workspace() as ws:
        # Each weekday must be a distinct selectable beginning. Wednesday's
        # posting sits in the chosen week; the next boundary starts a new bin.
        for weekday, begin in [(None, 12), ('Sunday', 12), ('Monday', 13),
                ('Tuesday', 14), ('Wednesday', 15), ('Thursday', 9),
                ('Friday', 10), ('Saturday', 11)]:
            start = date(2024, 5, begin)
            end = start + timedelta(days=7)
            journal = f02_journal([(date(2024, 5, 15), 3),
                                  (end - timedelta(days=1), 5), (end, 11)])
            options = [] if weekday is None else ['--start-of-week', weekday]
            assert f02_rows(ws, journal, 'weekly', options) == [(start, 8), (end, 11)]
        for interval, start, middle in [
                ('monthly', '2024-05-01', '2024-06-01'),
                ('quarterly', '2024-04-01', '2024-07-01'),
                ('yearly', '2024-01-01', '2025-01-01')]:
            start, middle = date.fromisoformat(start), date.fromisoformat(middle)
            journal = f02_journal([(date(2024, 5, 15), 3),
                                  (middle - timedelta(days=1), 5), (middle, 11)])
            assert f02_rows(ws, journal, interval) == [(start, 8), (middle, 11)]
        for interval, middle in [('weekly', '2024-05-22'),
                ('monthly', '2024-06-15'), ('quarterly', '2024-08-15'),
                ('yearly', '2025-05-15')]:
            start, middle = date(2024, 5, 15), date.fromisoformat(middle)
            journal = f02_journal([(start - timedelta(days=1), 19), (start, 3),
                                  (middle - timedelta(days=1), 5), (middle, 11)])
            for options in ([], ['--align-intervals']):
                assert f02_rows(ws, journal, f'{interval} from {start}',
                                options) == [(start, 8), (middle, 11)]
