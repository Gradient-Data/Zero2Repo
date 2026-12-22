# feature: F04
"""Transaction filters exercised through the command-line register report."""

import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

from F01_helpers import exported_quantities, journal_run, journal_txn, register_quantities
from _helpers import read_json, run_command


def filtered(directory, journal, condition):
    baseline, prefix = journal_run(directory, journal)
    assert baseline.returncode == 0, (baseline.stdout, baseline.stderr)
    command = [str(Path.cwd() / 'target/release/zelquora'), '--config', str(directory / 'config.toml'),
               '--input.file', str(directory / 'journal.txn'), '--output.dir', str(directory),
               '--output.prefix', 'filtered', '--api-filter-def', json.dumps({'txnFilter': condition})]
    result = run_command(command, cwd=Path.cwd())
    return result, directory / 'filtered.reg.json'


def selected(directory, journal, condition):
    """Return selected register entries; the balance of the same run must agree.

    Excluded transactions contribute nothing to any report, so the flat balance
    equals the per-account, per-commodity sum of the selected register postings.
    """
    result, path = filtered(directory, journal, condition)
    assert result.returncode == 0, (result.stdout, result.stderr)
    transactions = read_json(path)['transactions']
    # FP-04.01 selects whole transactions; FP-01.03 retains original quantities.
    # Parse only our generated input fixtures here, never product display text.
    originals = {}
    source_counts = Counter()
    for block in journal.strip().split("\n\n"):
        name = block.splitlines()[0].split(" '", 1)[1]
        source_counts[name] += 1
        originals[name] = Counter()
        for (account, amount, commodity, _, _), count in exported_quantities(block).items():
            originals[name][(account, amount, commodity)] += count
    observed_counts = Counter(t['txn']['description'] for t in transactions)
    assert observed_counts <= source_counts
    for item in transactions:
        assert register_quantities({'transactions': [item]}) == originals[item['txn']['description']]
    sums = {}
    for item in transactions:
        for posting in item['postings']:
            key = (posting['account'], posting.get('commodity'))
            sums[key] = sums.get(key, Decimal(0)) + Decimal(posting['amount'])
    balance = read_json(directory / 'filtered.bal.json')['balances']
    assert {(row['account'], row.get('commodity')): Decimal(row['accountSum']) for row in balance} == sums
    return transactions


def rejected(directory, journal, condition):
    result, _ = filtered(directory, journal, condition)
    assert result.returncode == 1, (result.returncode, result.stdout, result.stderr)
    assert result.stderr.strip()


def condition(name, **fields):
    return {name: fields}


def descriptions(transactions):
    return {item['txn']['description'] for item in transactions}


def test_attribute_filters_and_complete_transactions(tmp_path):
    uid = '83096c18-5cb8-42b1-93da-cb4c8da64512'
    # Look-alike values on 'alphabet' and 'other' separate full-field matching from substring search.
    journal = (journal_txn(' Assets:Cash  3.25 EUR ; purchase\n Equity:Opening  -3.25 EUR\n',
                           header="2024-02-12 (CODE) 'alpha", metadata=f' # uuid: {uid}\n # ext-id: invoice\n # tags: travel, project:alpha\n ; first\n ; receipt\n')
               + journal_txn(' Assets:Cash  7 EUROS ; purchased\n Equity:Opening  -7 EUROS\n', header="2024-02-13 (XCODEX) 'alphabet",
                             metadata=' # uuid: 13096c18-5cb8-42b1-93da-cb4c8da64512\n # ext-id: invoice 2\n # tags: project:alpha:sub\n ; receipts\n')
               + journal_txn(' Assets:Cashbox  9 GBP\n Equity:Opening  -9 GBP\n', header="2024-02-14 'other"))
    cases = [('TxnFilterTxnCode', {'regex': 'C.DE'}), ('TxnFilterTxnDescription', {'regex': 'alpha'}),
             ('TxnFilterTxnUUID', {'uuid': uid}), ('TxnFilterTxnExtId', {'regex': 'invo.ce'}),
             ('TxnFilterTxnTags', {'regex': 'project:alph[ab]'}), ('TxnFilterTxnComments', {'regex': 'rece.pt'}),
             ('TxnFilterPostingAccount', {'regex': 'Assets:C.sh'}), ('TxnFilterPostingComment', {'regex': 'purcha.e'}),
             ('TxnFilterPostingCommodity', {'regex': 'E.R'}),
             ('TxnFilterPostingAmountEqual', {'regex': 'Assets:C.sh', 'amount': 3.25}),
             ('TxnFilterPostingAmountLess', {'regex': 'Assets:C.sh', 'amount': 3.5}),
             ('TxnFilterPostingAmountGreater', {'regex': 'Assets:C.sh', 'amount': 3.5})]
    for i, (name, fields) in enumerate(cases):
        result = selected(tmp_path / str(i), journal, condition(name, **fields))
        expected = ({'alpha', 'alphabet'} if name == 'TxnFilterPostingAccount' else
                    {'alphabet'} if name == 'TxnFilterPostingAmountGreater' else {'alpha'})
        assert descriptions(result) == expected
        for txn in result:
            assert Counter(p['account'] for p in txn['postings']) == Counter(['Assets:Cash', 'Equity:Opening'])
    for i, name in enumerate(('TxnFilterPostingAmountEqual', 'TxnFilterPostingAmountLess', 'TxnFilterPostingAmountGreater')):
        # The amount on a different account must not satisfy the account constraint.
        expr = condition(name, regex='Assets:Cash' if i == 1 else 'Equity:Opening', amount=3.25 if i == 0 else 0)
        rejected(tmp_path / f'amount-mismatch-{i}', journal, expr)
    # Less and greater are strict: the boundary amounts 3.25 and 7 on Assets:Cash do not qualify.
    rejected(tmp_path / 'amount-less-strict', journal, condition('TxnFilterPostingAmountLess', regex='Assets:Cash', amount=3.25))
    rejected(tmp_path / 'amount-greater-strict', journal, condition('TxnFilterPostingAmountGreater', regex='Assets:Cash', amount=7))
    # A missing optional field does not match even an expression that matches the empty string.
    for i, name in enumerate(('TxnFilterTxnCode', 'TxnFilterTxnExtId', 'TxnFilterTxnTags',
                              'TxnFilterTxnComments', 'TxnFilterPostingComment')):
        assert descriptions(selected(tmp_path / f'missing-{i}', journal, condition(name, regex='.*'))) == {'alpha', 'alphabet'}


def test_logic_time_and_rejections(tmp_path):
    journal = ''.join(journal_txn(' Assets:Cash  3 EUR\n Equity:Opening  -3 EUR\n', header=f"2024-02-12T00:00:00.00000000{tick}Z '{label}") for tick, label in [(1, 'one'), (2, 'two'), (3, 'three')])
    desc = lambda value: condition('TxnFilterTxnDescription', regex=value)
    account = condition('TxnFilterPostingAccount', regex='Assets:Cash')
    other_account = condition('TxnFilterPostingAccount', regex='Equity:Opening')
    both = condition('TxnFilterAND', txnFilters=[account, other_account])
    assert descriptions(selected(tmp_path / 'different-postings', journal, both)) == {'one', 'two', 'three'}
    combos = [(condition('TxnFilterAND', txnFilters=[desc('one'), account]), {'one'}),
              (condition('TxnFilterOR', txnFilters=[desc('one'), desc('three')]), {'one', 'three'}),
              (condition('TxnFilterNOT', txnFilter=desc('two')), {'one', 'three'}),
              (condition('TxnFilterAND', txnFilters=[condition('TxnFilterTxnTSBegin', begin='2024-02-12T01:00:00.000000002+01:00'), condition('TxnFilterTxnTSEnd', end='2024-02-12T00:00:00.000000003Z')]), {'two'}),
              # Every child of a combination counts, not only the first two.
              (condition('TxnFilterOR', txnFilters=[desc('one'), desc('two'), desc('three')]), {'one', 'two', 'three'}),
              (condition('TxnFilterAND', txnFilters=[account, desc('one|two'), condition('TxnFilterNOT', txnFilter=desc('one'))]), {'two'})]
    for i, (expr, expected) in enumerate(combos):
        assert descriptions(selected(tmp_path / f'logic-{i}', journal, expr)) == expected
    invalid = [condition('TxnFilterTxnDescription', regex='['), {'Unknown': {}}, desc('missing')]
    invalid += [condition(name, txnFilters=children) for name in ('TxnFilterAND', 'TxnFilterOR') for children in ([], [desc('one')])]
    for i, expr in enumerate(invalid):
        rejected(tmp_path / f'invalid-{i}', journal, expr)


def test_geographic_filters(tmp_path):
    points = [('west', '0,170'), ('east', '0,-170,5'), ('upper', '10,180,10'), ('outside', '0,0,5'), ('noalt', '5,175'), ('high', '5,175,11'), ('missing', None), ('north', '11,175,7'), ('south', '-1,175,7'), ('deep', '5,175,4')]
    journal = ''.join(journal_txn(header=f"2024-02-{12+i} '{name}", metadata='' if point is None else f' # location: geo:{point}\n') for i, (name, point) in enumerate(points))
    box = dict(south='0', west='170', north='10', east='-170')
    assert descriptions(selected(tmp_path / '2d', journal, condition('TxnFilterBBoxLatLon', **box))) == {'west', 'east', 'upper', 'noalt', 'high', 'deep'}
    assert descriptions(selected(tmp_path / 'ordinary', journal, condition('TxnFilterBBoxLatLon', south='-1', west='-1', north='1', east='1'))) == {'outside'}
    box3 = dict(box, depth='5', height='10')
    assert descriptions(selected(tmp_path / '3d', journal, condition('TxnFilterBBoxLatLonAlt', **box3))) == {'east', 'upper'}
    invalid = [dict(box, south='-91'), dict(box, north='91'), dict(box, west='-181'), dict(box, east='181'), dict(box, south='11')]
    for i, bad in enumerate(invalid):
        rejected(tmp_path / f'bad-2d-{i}', journal, condition('TxnFilterBBoxLatLon', **bad))
    for i, bad in enumerate([dict(box3, depth='-6378138'), dict(box3, depth='11')]):
        rejected(tmp_path / f'bad-3d-{i}', journal, condition('TxnFilterBBoxLatLonAlt', **bad))
