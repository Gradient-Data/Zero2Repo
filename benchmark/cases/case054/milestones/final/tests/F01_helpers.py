# feature: F01
"""Commodity arithmetic observations through the published CLI shell."""
import re
from _helpers import (isolated_workspace, run_cli, read_eval,
                      independent_quantity, read_template_records)


def f01_run(ws, args, journal=None):
    options = ['--args-only', '--now', '2020-06-15']
    if journal is not None:
        options += ['-f', '-']
    return run_cli('build/virela', [*options, *args], stdin=journal,
                   env=ws.env, product_dir=ws.product_dir)


def f01_success(result):
    assert result.returncode == 0, (result.argv, result.stdout, result.stderr)
    return result.stdout


def f01_number(text):
    if not text.endswith('\n') or text.count('\n') != 1:
        raise ValueError('Expected one decimal scalar line')
    return independent_quantity(text[:-1])


def f01_eval(ws, expression, options=()):
    return f01_success(f01_run(ws, [*options, 'eval', '(' + expression + ')']))


def f01_numeric(ws, expression, options=()):
    text = f01_eval(ws, expression, options)
    if '--decimal-comma' in options:
        text = text.replace(',', '.')
    return read_eval(text, f01_number)


def f01_fields(text, width):
    def parse(value):
        if value and not value.endswith('\n'):
            raise ValueError('Unterminated record')
        for line in value.splitlines():
            fields = line.split('|')
            if len(fields) != width:
                raise ValueError('Wrong record width')
            yield fields
    return read_template_records(text, parse)


def f01_unit_number(text, unit):
    # A caller-supplied `format 1.00 UNIT` declares suffix placement. Permit
    # decimal padding to vary; never infer a number by dropping arbitrary text.
    match = re.fullmatch(r'([+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)) ' + re.escape(unit), text)
    if match is None:
        raise ValueError(f'Invalid suffix amount: {text!r}')
    return independent_quantity(match[1])


def f01_journal(amounts, header=''):
    return header + ''.join(
        f'2020-01-{i:02d} Sample\n    Assets:Sample  {amount}\n    Equity:Opening\n\n'
        for i, amount in enumerate(amounts, 1))


def f01_report(ws, journal, expression, options=()):
    return f01_success(f01_run(ws, ['register', 'Assets:Sample', '--empty',
        *options, '--format', expression + r'\n'], journal))
