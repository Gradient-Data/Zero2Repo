# feature: F02
"""Date observations through scalar evaluation and framed register output."""
from datetime import date
from _helpers import run_cli, independent_quantity
from F01_helpers import f01_success, f01_fields


def f02_run(ws, args, journal=None, now='2024-05-15'):
    options = ['--args-only']
    if now is not None:
        options += ['--now', now]
    if journal is not None:
        options += ['-f', '-']
    return run_cli('build/virela', [*options, *args], stdin=journal,
                   env=ws.env, product_dir=ws.product_dir)


def f02_eval(ws, expr, now='2024-05-15', options=()):
    return f01_success(f02_run(ws, [*options, 'eval', expr], now=now))


def f02_refusal(result):
    assert result.returncode == 1, (result.stdout, result.stderr)
    assert any(line.startswith('Error:') for line in result.stderr.splitlines()), result.stderr


def f02_journal(entries):
    return ''.join(f'{day} Calendar\n    Assets:Calendar  {amount}\n    Equity:Opening\n\n'
                   for day, amount in entries)


def f02_rows(ws, journal, period=None, options=()):
    args = ['register', 'Assets:Calendar', '--date-format', '%Y-%m-%d',
            '--format', r'%(date)|%(quantity(amount))\n', *options]
    if period is not None:
        args += ['--period', period]
    output = f01_success(f02_run(ws, args, journal))
    return [(date.fromisoformat(day), independent_quantity(amount))
            for day, amount in f01_fields(output, 2)]
