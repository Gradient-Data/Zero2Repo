# feature: F12
"""Report delivery through the CLI, using the existing journal setup."""

import json
import re
from decimal import Decimal, ROUND_HALF_UP, localcontext
from pathlib import Path

from F01_helpers import journal_run
from _helpers import read_text, run_command, write_text


def delivery_run(directory, journal, *, formats=('txt', 'json'), scale=(0, 28),
                 destination=True, options=(), block_output=False, exports=None, balance_view="flat", invalid=None):
    """Run in a fresh output directory; retain status and both output channels."""
    initial, _ = journal_run(directory / 'setup', journal)
    assert initial.returncode == 0, (initial.returncode, initial.stdout, initial.stderr)
    config = read_text(directory / 'setup/config.toml')
    config = config.replace('type = "flat"', 'type = ' + json.dumps(balance_view))
    for suffix, old in [('bal', 'Balance'), ('balgrp', 'Groups'), ('reg', 'Register')]:
        config = config.replace('title = ' + json.dumps(old), 'title = ' + json.dumps(REPORT_TITLES[suffix]))
    config = config.replace('targets = ["register", "balance"]',
                            'targets = ["balance", "balance-group", "register"]')
    config = config.replace('targets = ["identity"]',
                            'targets = ' + json.dumps(['identity', 'equity', 'accounts'] if exports is None else exports))
    config = config.replace('formats = ["json"]\n', '' if formats is None else
                            'formats = ' + json.dumps(formats) + '\n')
    config = config.replace('scale = { min = 28, max = 28 }',
                            'scale = { min = ' + str(scale[0]) + ', max = ' + str(scale[1]) + ' }')
    if invalid is not None:
        # FP-12.02 rejects unsupported configured selections as well as CLI syntax.
        field = {'reports': 'targets', 'exports': 'targets', 'formats': 'formats'}[invalid]
        first = {'reports': 'balance', 'exports': 'identity', 'formats': 'txt'}[invalid]
        config = re.sub(r'(' + field + r' = \["' + first + r'"[^\]]*)(\])',
                        r'\1, "unsupported"\2', config)
    config_path = write_text(directory / 'config.toml', config)
    output = directory / 'delivered'
    output.mkdir()
    if block_output:
        (output / 'report.bal.json').mkdir()
    command = [str(Path.cwd() / 'target/release/zelquora'), '--config', str(config_path),
               '--input.file', str(directory / 'setup/journal.txn')]
    if destination:
        command += ['--output.dir', str(output), '--output.prefix', 'report']
    command += list(options)
    return run_command(command, cwd=Path.cwd()), output


def text_account_rows(text, account, *, register=False):
    """Read whitespace-delimited flat balance or register rows by account field.

    Balance rows end with the account; register posting rows start with it.
    Return the complete fields so callers can assert amounts and commodities.
    """
    rows = []
    for line in text.splitlines():
        fields = line.split()
        if fields and fields[0 if register else -1] == account:
            rows.append(fields)
    return rows


def assert_display_number(text, value, *, minimum, maximum):
    """Judge rounding at the actual displayed precision within the allowed range."""
    number = Decimal(text)
    places = -number.as_tuple().exponent
    assert minimum <= places <= maximum, text
    with localcontext() as context:
        context.prec = 80
        assert number == value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def text_month_group_rows(text, account):
    """Read monthly text sections through their declared period-title lines."""
    groups = {}
    title = None
    for line in text.splitlines():
        line = line.strip()
        if re.fullmatch(r'\d{4}-\d{2}', line):
            assert line not in groups, line
            title = line
            groups[title] = []
        else:
            rows = text_account_rows(line, account)
            if rows:
                assert title is not None, line
                groups[title].extend(rows)
    return groups

REPORT_TITLES = {'bal': 'Position overview', 'balgrp': 'Period overview', 'reg': 'Activity overview'}


def expected_balance_rows(amount, tree):
    rows = {('Assets:Cash', 'EUR'): (amount, amount),
            ('Equity:Open', 'EUR'): (-amount, -amount)}
    if tree:
        rows.update({('Assets', 'EUR'): (0, amount), ('Equity', 'EUR'): (0, -amount)})
    return rows


def assert_text_balances(text, amount, *, tree):
    """Read declared row fields, accepting optional tree columns in flat view."""
    observed = {}
    for line in text.splitlines():
        fields = line.split()
        # The account is the declared carrier. Numeric prose elsewhere in a
        # human-readable report is not a balance row for these fixture accounts.
        if not fields or fields[-1] not in {'Assets', 'Assets:Cash', 'Equity', 'Equity:Open'}:
            continue
        assert len(fields) in (3, 4), fields
        try:
            own = Decimal(fields[0])
        except ArithmeticError:
            continue
        key = fields[-1], fields[-2]
        assert key not in observed, fields
        assert len(fields) == 4 or not tree, fields
        observed[key] = (own, Decimal(fields[1]) if len(fields) == 4 else None)
    expected = expected_balance_rows(amount, tree)
    assert set(observed) == set(expected), observed
    for key, (own, branch) in observed.items():
        assert own == expected[key][0], (key, observed)
        if branch is not None:
            assert branch == expected[key][1], (key, observed)


def assert_text_groups(text):
    sections = {}
    title = None
    for line in text.splitlines():
        stripped = line.strip()
        if re.fullmatch(r'\d{4}-\d{2}', stripped):
            assert stripped not in sections, stripped
            title = stripped
            sections[title] = []
        elif title is not None:
            sections[title].append(line)
    assert set(sections) == {'2024-01', '2024-02'}, sections
    for title, amount in [('2024-01', 7), ('2024-02', 3)]:
        assert_text_balances('\n'.join(sections[title]), amount, tree=True)


def assert_json_balances(data, amount, *, tree):
    expected = expected_balance_rows(amount, tree)
    observed = {(r['account'], r.get('commodity')): r for r in data['balances']}
    assert len(observed) == len(data['balances'])
    assert set(observed) == set(expected)
    for key, row in observed.items():
        assert Decimal(row['accountSum']) == expected[key][0]
        if tree or 'accountTreeSum' in row:
            assert Decimal(row['accountTreeSum']) == expected[key][1]
    assert len(data['deltas']) == 1
    assert data['deltas'][0].get('commodity') == 'EUR'
    assert Decimal(data['deltas'][0]['delta']) == 0


def assert_text_register(text):
    for account, sign in [('Assets:Cash', 1), ('Equity:Open', -1)]:
        rows = text_account_rows(text, account, register=True)
        assert all(len(row) == 4 for row in rows), rows
        assert [(r[0], Decimal(r[1]), Decimal(r[2]), r[3]) for r in rows] == [
            (account, sign * 7, sign * 7, 'EUR'), (account, sign * 3, sign * 10, 'EUR')]
