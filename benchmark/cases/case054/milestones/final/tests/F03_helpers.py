# feature: F03
"""Journal/session observations through CLI CSV and caller-framed commands."""
from collections import Counter
from _helpers import run_cli, read_csv, independent_quantity
from F01_helpers import f01_success
from F02_helpers import f02_refusal


def f03_run(ws, args, stdin=None, isolated=True):
    return run_cli('build/virela', [*(['--args-only'] if isolated else []),
                   *args], stdin=stdin, env=ws.env, product_dir=ws.product_dir)


def f03_journal(amount=7, day='2021-03-04', payee='Journal purchase',
                account='Assets:Chosen:Leaf', unit='TOKEN'):
    return (f'{day} {payee}\n    {account}  {amount} {unit}\n'
            f'    Equity:Funding\n\n')


def f03_csv(text):
    rows = read_csv(text)
    assert all(len(row) == 8 for row in rows), rows
    return [(r[0], r[2], r[3], r[4], independent_quantity(r[5])) for r in rows]


def f03_report(ws, options, *, stdin=None, isolated=True, account='Assets'):
    return f03_csv(f01_success(f03_run(ws, [*options, 'csv', account],
                                      stdin, isolated)))


def f03_expected(amount=7, day='2021/03/04', payee='Journal purchase',
                 account='Assets:Chosen:Leaf', unit='TOKEN'):
    return (day, payee, account, unit, independent_quantity(amount))


def f03_same(actual, expected):
    assert Counter(actual) == Counter(expected), (actual, expected)


def f03_frames(text, markers):
    # eval emits a scalar line. Only those exact caller-chosen marker lines
    # delimit reports; banner/prompt prose is never interpreted as a result.
    lines = text.splitlines()
    positions = []
    for marker in markers:
        candidates = []
        for i, line in enumerate(lines):
            # Only a complete scalar line is a possible eval sentinel.
            try:
                value = independent_quantity(line)
            except ValueError:
                continue
            if value == marker:
                candidates.append(i)
        assert len(candidates) == 1, (marker, text)
        positions.append(candidates[0])
    assert positions == sorted(set(positions)), text
    return ['\n'.join(lines[a+1:b]) + ('\n' if b > a+1 else '')
            for a, b in zip(positions, positions[1:])]
