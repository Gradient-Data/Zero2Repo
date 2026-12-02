# feature: F07
"""Declaration observations, using the earlier CLI and framed-field helpers."""
from _helpers import quantity_records
from F01_helpers import f01_run, f01_success, f01_fields
from F03_helpers import f03_journal


def f07_run(ws, journal, options=(), command=('register',)):
    return f01_run(ws, [*options, *command, '--format',
                        r'%(account)|%(payee)|%(commodity(amount))|%(quantity(amount))\n'], journal)


def f07_rows(ws, journal, options=()):
    result = f07_run(ws, journal, options)
    text = f01_success(result)
    return quantity_records(f01_fields(text, 4), (3,))


def f07_clean(result):
    text = f01_success(result)
    assert not result.stderr, result.stderr
    return quantity_records(f01_fields(text, 4), (3,))


def f07_warning(result):
    rows = quantity_records(f01_fields(f01_success(result), 4), (3,))
    assert any(line.startswith('Warning:') for line in result.stderr.splitlines()), result.stderr
    assert not any(line.startswith('Error:') for line in result.stderr.splitlines()), result.stderr
    return rows


def f07_refusal(result):
    # Virela's batch status counts failed transactions; our refusal fixtures
    # contain one failing transaction/directive.
    assert result.returncode == 1, (result.returncode, result.stdout, result.stderr)
    assert any(line.startswith('Error:') for line in result.stderr.splitlines()), result.stderr
