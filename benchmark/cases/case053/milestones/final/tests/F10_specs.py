# feature: F10
import json
import re
import subprocess
from fractions import Fraction

from _helpers import run_command, write_json


def spec_file(directory, source, spec):
    directory.mkdir(parents=True, exist_ok=True)
    program = directory / 'main.num'
    program.write_text(source)
    path = write_json(str(program) + '.specs.json', spec)
    return program, path


def test_discovery_and_selection(tmp_path):
    source = 'send [USD 3] (source = @alice destination = @bob)'
    balance = {'account': 'alice', 'asset': 'USD', 'amount': 3}
    posting = {'source': 'alice', 'destination': 'bob', 'asset': 'USD', 'amount': 3}
    program, path = spec_file(tmp_path / 'nested', source, {'balances': [balance], 'testCases': [
        {'it': 'first', 'expect.postings': [posting]},
        {'it': 'second', 'expect.postings': [posting]},
    ]})
    for selection in (path, tmp_path):
        result = run_command(['velqora', 'test', str(selection)])
        assert result.returncode == 0, result.stderr
    default = subprocess.run(['velqora', 'test'], cwd=tmp_path, capture_output=True, text=True, timeout=30)
    assert default.returncode == 0, default.stderr
    _, second_path = spec_file(tmp_path / 'zz_later' / 'another', source,
                               {'balances': [balance], 'testCases': [{'it': 'hidden-mismatch', 'expect.postings': []}]})
    result = run_command(['velqora', 'test', str(tmp_path)])
    assert result.returncode != 0 and 'hidden-mismatch' in result.stderr, result
    default = subprocess.run(['velqora', 'test'], cwd=tmp_path, capture_output=True, text=True, timeout=30)
    assert default.returncode != 0 and 'hidden-mismatch' in default.stderr, default
    second_path.unlink()
    program.write_text('vars { account $src number $n = meta(@config, "amount") } send [USD $n] (source = $src destination = @bob)')
    merged = {'variables': {'src': 'alice'}, 'balances': [{'account': 'alice', 'asset': 'USD', 'amount': 2}],
              'metadata': [{'account': 'config', 'key': 'amount', 'value': '2'}], 'testCases': [
        {'it': 'shared', 'expect.postings': [{'source': 'alice', 'destination': 'bob', 'asset': 'USD', 'amount': 2}]},
        {'it': 'balance-override', 'balances': [{'account': 'alice', 'asset': 'USD', 'amount': 5}],
         'metadata': [{'account': 'config', 'key': 'amount', 'value': '5'}],
         'expect.postings': [{'source': 'alice', 'destination': 'bob', 'asset': 'USD', 'amount': 5}]},
        {'it': 'overrides', 'variables': {'src': 'carol'}, 'balances': [{'account': 'carol', 'asset': 'USD', 'amount': 5}],
         'metadata': [{'account': 'config', 'key': 'amount', 'value': '5'}],
         'expect.postings': [{'source': 'carol', 'destination': 'bob', 'asset': 'USD', 'amount': 5}]},
    ]}
    write_json(path, merged)
    assert run_command(['velqora', 'test', str(path)]).returncode == 0
    for field in ('balances', 'metadata'):
        duplicate = dict(merged, **{field: merged[field] * 2})
        write_json(path, duplicate)
        assert run_command(['velqora', 'test', str(path)]).returncode != 0
    path.write_text('{')
    assert run_command(['velqora', 'test', str(path)]).returncode != 0
    program.write_text('vars { number $n } send [USD $n] (source = @alice destination = @bob)')
    write_json(path, {'balances': [balance], 'testCases': [
        {'it': 'selected', 'focus': True, 'variables': {'n': '3'}, 'expect.postings': [posting]},
        {'it': 'ignored', 'variables': {'n': 'invalid'}, 'expect.postings': []},
        {'it': 'skipped', 'focus': True, 'skip': True, 'variables': {'n': 'invalid'}, 'expect.postings': []},
    ]})
    result = run_command(['velqora', 'test', str(path)])
    assert result.returncode != 0
    summary = re.sub(r'\x1b\[[0-9;]*m', '', result.stdout)
    lines = [line.strip() for line in summary.splitlines() if re.match(r'^\s*Tests\b', line)]
    assert len(lines) == 1, result.stdout
    counts = re.findall(r'(?<![A-Za-z0-9_.])([+-]?[0-9]+) skipped\b', lines[0])
    assert len(counts) == 1 and int(counts[0]) == 2, result.stdout
    write_json(path, {'testCases': []})
    assert run_command(['velqora', 'test', str(path)]).returncode != 0
    program.write_text(source)
    write_json(path, {'balances': [balance], 'testCases': [{'it': 'companion-control', 'expect.postings': [posting]}]})
    assert run_command(['velqora', 'test', str(path)]).returncode == 0
    program.unlink()
    assert run_command(['velqora', 'test', str(path)]).returncode != 0
    empty_directory = tmp_path / 'empty'
    empty_directory.mkdir()
    assert run_command(['velqora', 'test', str(empty_directory)]).returncode != 0
    assert run_command(['velqora', 'test', str(tmp_path / 'absent')]).returncode != 0


def test_case_local_duplicate_inputs(tmp_path):
    source = ('vars { account $src string $label number $amount = meta(@config, "amount") '
              'number $sibling = meta(scoped(@config, "reserve"), "amount") } '
              'send [USD $amount] (source = $src destination = @bob) '
              'send [USD 7] (source = scoped(@alice, "reserve") destination = @bob) '
              'send [EUR 9] (source = @alice destination = @bob) '
              'send [USD 11] (source = @alice \\ "RED" destination = @bob) '
              'set_tx_meta("label", $label) set_tx_meta("sibling", $sibling)')
    posting = {'source': 'alice', 'destination': 'bob', 'asset': 'USD', 'amount': 5}
    shared = {'variables': {'src': 'elsewhere', 'label': 'retained'},
              'featureFlags': ['experimental-scoped-function', 'experimental-asset-colors', 'experimental-mid-script-function-call'],
              'balances': [{'account': 'alice', 'asset': 'USD', 'amount': 2},
                           {'account': 'alice', 'scope': 'reserve', 'asset': 'USD', 'amount': 7},
                           {'account': 'alice', 'asset': 'EUR', 'amount': 9},
                           {'account': 'alice', 'asset': 'USD', 'color': 'RED', 'amount': 11}],
              'metadata': [{'account': 'config', 'key': 'amount', 'value': '2'},
                           {'account': 'config', 'scope': 'reserve', 'key': 'amount', 'value': '17'}]}
    case = {'it': 'local-inputs', 'variables': {'src': 'alice'},
            'balances': [{'account': 'alice', 'asset': 'USD', 'amount': 5}],
            'metadata': [{'account': 'config', 'key': 'amount', 'value': '5'}],
            'expect.postings': [posting,
                {'source': 'alice', 'sourceScope': 'reserve', 'destination': 'bob', 'asset': 'USD', 'amount': 7},
                {'source': 'alice', 'destination': 'bob', 'asset': 'EUR', 'amount': 9},
                {'source': 'alice', 'destination': 'bob', 'asset': 'USD', 'color': 'RED', 'amount': 11}],
            'expect.txMetadata': [{'key': 'label', 'value': 'retained'}, {'key': 'sibling', 'value': '17'}]}
    _, path = spec_file(tmp_path, source, {**shared, 'testCases': [case]})
    # Replacing a shared identity is valid; duplicates within the case are not.
    assert run_command(['velqora', 'test', str(path)]).returncode == 0
    for field in ('balances', 'metadata'):
        duplicate = dict(case[field][0])
        # A merged duplicate would still satisfy the result expectation, so a
        # mismatch cannot masquerade as input validation.
        duplicate['amount' if field == 'balances' else 'value'] = 9 if field == 'balances' else '5'
        write_json(path, {**shared, 'testCases': [{**case, field: [*case[field], duplicate]}]})
        assert run_command(['velqora', 'test', str(path)]).returncode != 0, field


def starter_inputs(spec):
    """Observe generated cases with the same public input overlay rules."""
    assert spec.get('testCases'), spec
    for case in spec['testCases']:
        inputs = {
            'variables': {**spec.get('variables', {}), **case.get('variables', {})},
            'featureFlags': spec.get('featureFlags', []),
        }
        for field, keys in (('balances', ('account', 'scope', 'asset', 'color')),
                            ('metadata', ('account', 'scope', 'key'))):
            rows = {}
            for row in [*spec.get(field, []), *case.get(field, [])]:
                rows[tuple(row.get(key, '') for key in keys)] = row
            inputs[field] = list(rows.values())
        yield case, inputs


def test_create_starter(tmp_path):
    program = tmp_path / 'payment.num'
    program.write_text('send [USD 13] (source = @alice destination = @bob)')
    result = run_command(['velqora', 'test-init', str(program)])
    assert result.returncode == 0, result.stderr
    path = tmp_path / 'payment.num.specs.json'
    data = json.loads(path.read_text())
    for case, inputs in starter_inputs(data):
        assert any(row['account'] == 'alice' and row['asset'] == 'USD' and
                   not row.get('scope') and not row.get('color') and row['amount'] >= 13
                   for row in inputs['balances'])
        assert case['expect.postings'] == [{'source': 'alice', 'destination': 'bob', 'asset': 'USD', 'amount': 13}]
    result = run_command(['velqora', 'test', str(path)])
    assert result.returncode == 0, result.stderr
    program.write_text('vars { account $a asset $s string $t number $n portion $p monetary $m } '
                       'set_tx_meta("a", $a) set_tx_meta("s", $s) set_tx_meta("t", $t) '
                       'set_tx_meta("n", $n) set_tx_meta("p", $p) set_tx_meta("m", $m)')
    result = run_command(['velqora', 'test-init', str(program)])
    assert result.returncode == 0, result.stderr
    generated = json.loads(path.read_text())
    for case, inputs in starter_inputs(generated):
        bindings = inputs['variables']
        required = {'a', 's', 't', 'n', 'p', 'm'}
        assert required <= set(bindings)
        merged_path = write_json(tmp_path / 'generated-inputs.json', inputs)
        result = run_command(['velqora', 'run', str(program), '--inputs', str(merged_path), '-o', 'json'])
        assert result.returncode == 0, result.stderr
        ratio = Fraction(bindings['p'][:-1]) / 100 if bindings['p'].endswith('%') else Fraction(bindings['p'])
        asset, amount = bindings['m'].split()
        expected_values = {**{key: bindings[key] for key in required}, 'n': str(int(bindings['n'])),
                           'p': f'{ratio.numerator}/{ratio.denominator}', 'm': f'{asset} {int(amount)}'}
        assert json.loads(result.stdout)['txMeta'] == expected_values
    assert run_command(['velqora', 'test', str(path)]).returncode == 0
    for source, posting in (
        ('send [USD 3] (source = scoped(@alice, "sub") destination = scoped(@bob, "out"))',
         {'source': 'alice', 'sourceScope': 'sub', 'destination': 'bob', 'destinationScope': 'out', 'asset': 'USD', 'amount': 3}),
        ('send [USD 3] (source = oneof { @alice @carol } destination = @bob)',
         {'source': 'alice', 'destination': 'bob', 'asset': 'USD', 'amount': 3}),
    ):
        program.write_text(source)
        result = run_command(['velqora', 'test-init', str(program)])
        assert result.returncode == 0, result.stderr
        generated = json.loads(path.read_text())
        assert generated['featureFlags']
        assert run_command(['velqora', 'test', str(path)]).returncode == 0
        for case, _ in starter_inputs(generated):
            generated_posts = case['expect.postings']
            if 'oneof' in source:
                assert len(generated_posts) == 1
                actual = generated_posts[0]
                assert actual['source'] in ('alice', 'carol')
                assert actual == {**posting, 'source': actual['source']}
            else:
                assert generated_posts == [posting]
    program.write_text('vars { number $n = meta(@alice, "missing") } set_tx_meta("n", $n)')
    assert run_command(['velqora', 'test-init', str(program)]).returncode != 0
    program.write_text('send [USD -1] (source = @alice destination = @bob)')
    assert run_command(['velqora', 'test-init', str(program)]).returncode != 0
    program.write_text('send [')
    assert run_command(['velqora', 'test-init', str(program)]).returncode != 0


def test_migration(tmp_path):
    source = 'send [USD 3] (source = @alice destination = @bob)'
    posting = {'source': 'alice', 'destination': 'bob', 'asset': 'USD', 'amount': 3}
    program, path = spec_file(tmp_path, source, {'testCases': [{'it': 'legacy',
        'balances': {'alice': {'USD': 3}}, 'metadata': {'alice': {'key': 'value'}},
        'expect.postings': [posting]}]})
    result = run_command(['velqora', 'test', '--migrate', str(path)])
    assert result.returncode == 0, result.stderr
    case = json.loads(path.read_text())['testCases'][0]
    assert case['balances'] == [{'account': 'alice', 'asset': 'USD', 'amount': 3}]
    assert case['metadata'] == [{'account': 'alice', 'key': 'key', 'value': 'value'}]
    assert case['expect.postings'] == [posting]
    before = path.read_bytes()
    assert run_command(['velqora', 'test', '--migrate', str(path)]).returncode == 0
    assert path.read_bytes() == before
    current = json.loads(before)
    current.pop('$schema', None)
    schema_less = ('\n' + json.dumps(current, indent='\t') + '\n\n').encode('utf-8')
    path.write_bytes(schema_less)
    result = run_command(['velqora', 'test', '--migrate', str(path)])
    assert result.returncode == 0, result.stderr
    assert path.read_bytes() == schema_less
    legacy = {'featureFlags': ['experimental-asset-colors'],
              'balances': [{'account': 'alice', 'asset': 'USD_RED', 'amount': 3},
                           {'account': 'carol', 'asset': 'USD_BLUE', 'color': 'GREEN', 'amount': 9}],
              'metadata': [{'account': 'alice', 'key': 'shared', 'value': 'yes'}],
              'variables': {'who': 'alice'}, 'testCases': [{'it': 'colors', 'skip': True, 'focus': True,
                  'balances': [{'account': 'bob', 'asset': 'USD_RED', 'amount': 2}],
                  'metadata': [{'account': 'bob', 'key': 'local', 'value': 'yes'}],
                  'variables': {'who': 'bob'}, 'expect.postings': [
                      {'source': 'alice', 'destination': 'bob', 'asset': 'USD_RED', 'amount': 3}],
                  'expect.movements': [{'source': 'alice', 'destination': 'bob', 'asset': 'USD_RED', 'amount': 3}],
                  'expect.endBalances': [{'account': 'bob', 'asset': 'USD_RED', 'amount': 3}],
                  'expect.endBalances.include': [{'account': 'bob', 'asset': 'USD_RED', 'amount': 3}],
                  'expect.metadata': [{'account': 'bob', 'key': 'status', 'value': 'done'}],
                  'expect.error.missingFunds': True, 'expect.error.negativeAmount': True,
                  'expect.txMetadata': [{'key': 'note', 'value': 'kept'}]}]}
    write_json(path, legacy)
    result = run_command(['velqora', 'test', '--migrate', str(path)])
    assert result.returncode != 0
    migrated = json.loads(path.read_text())
    row_key = lambda row: json.dumps(row, sort_keys=True)
    assert sorted(migrated['balances'], key=row_key) == sorted([
        {'account': 'alice', 'asset': 'USD', 'color': 'RED', 'amount': 3}, legacy['balances'][1]], key=row_key)
    assert migrated['featureFlags'] == legacy['featureFlags']
    assert migrated['variables'] == legacy['variables']
    assert migrated['metadata'] == legacy['metadata']
    case = migrated['testCases'][0]
    assert case['it'] == 'colors' and case['skip'] is True and case['focus'] is True
    assert case['variables'] == legacy['testCases'][0]['variables']
    assert case['metadata'] == legacy['testCases'][0]['metadata']
    assert case['expect.metadata'] == legacy['testCases'][0]['expect.metadata']
    assert case['expect.error.missingFunds'] is True and case['expect.error.negativeAmount'] is True
    assert case['expect.txMetadata'] == legacy['testCases'][0]['expect.txMetadata']
    assert case['expect.postings'] == [{'source': 'alice', 'destination': 'bob', 'asset': 'USD', 'color': 'RED', 'amount': 3}]
    assert case['expect.movements'] == case['expect.postings']
    assert case['balances'] == [{'account': 'bob', 'asset': 'USD', 'color': 'RED', 'amount': 2}]
    for field in ('expect.endBalances', 'expect.endBalances.include'):
        assert case[field] == [{'account': 'bob', 'asset': 'USD', 'color': 'RED', 'amount': 3}]
    unwritable = {'testCases': [{'it': 'legacy', 'balances': {'alice': {'USD': 3}},
                                 'metadata': {'alice': {'key': 'value'}}, 'expect.postings': [posting]}]}
    write_json(path, unwritable)
    path.chmod(0o444)
    path.parent.chmod(0o555)
    try:
        assert run_command(['velqora', 'test', '--migrate', str(path)]).returncode != 0
        assert json.loads(path.read_text()) == unwritable
    finally:
        path.parent.chmod(0o700)
        path.chmod(0o644)
    path.write_text('{')
    assert run_command(['velqora', 'test', '--migrate', str(path)]).returncode != 0


def test_expectations(tmp_path):
    source = 'send [USD 3] (source = @alice destination = @bob)'
    posting = {'source': 'alice', 'destination': 'bob', 'asset': 'USD', 'amount': 3}
    balances = [{'account': 'alice', 'asset': 'USD', 'amount': 3},
                {'account': 'idle', 'scope': 'reserve', 'asset': 'EUR', 'color': 'BLUE', 'amount': 11}]
    _, path = spec_file(tmp_path, source, {'balances': balances, 'testCases': [
        {'it': 'omitted'},
        {'it': 'exact', 'expect.postings': [posting], 'expect.endBalances.include': [], 'expect.endBalances': [
            {'account': 'bob', 'asset': 'USD', 'amount': 3},
            {'account': 'alice', 'asset': 'USD', 'amount': 0}, balances[1]]},
        {'it': 'subset', 'expect.endBalances.include': [{'account': 'bob', 'asset': 'USD', 'amount': 3}]},
    ]})
    result = run_command(['velqora', 'test', str(path)])
    assert result.returncode == 0, result.stderr
    write_json(path, {'balances': balances, 'testCases': [{'it': 'empty', 'expect.postings': []}]})
    result = run_command(['velqora', 'test', str(path)])
    assert result.returncode != 0
    assert 'empty' in result.stderr
    program = tmp_path / 'main.num'
    program.write_text('send [USD 2] (source = @alice destination = @bob) send [USD 1] (source = @alice destination = @bob) set_tx_meta("a", "1") set_tx_meta("b", "2") set_account_meta(@bob, "x", "3") set_account_meta(@alice, "y", "4")')
    posts = [{'source': 'alice', 'destination': 'bob', 'asset': 'USD', 'amount': 2},
             {'source': 'alice', 'destination': 'bob', 'asset': 'USD', 'amount': 1}]
    expected = {'it': 'complete', 'expect.postings': posts,
                'expect.movements': [{'source': 'alice', 'destination': 'bob', 'asset': 'USD', 'amount': 3}],
                'expect.txMetadata': [{'key': 'b', 'value': '2'}, {'key': 'a', 'value': '1'}],
                'expect.metadata': [{'account': 'bob', 'key': 'x', 'value': '3'}, {'account': 'alice', 'key': 'y', 'value': '4'}]}
    write_json(path, {'balances': balances, 'testCases': [expected]})
    result = run_command(['velqora', 'test', str(path)])
    assert result.returncode == 0, result.stderr
    expected['expect.metadata'].reverse()
    write_json(path, {'balances': balances, 'testCases': [expected]})
    result = run_command(['velqora', 'test', str(path)])
    assert result.returncode == 0, result.stderr
    expected['expect.endBalances'] = [
        {'account': 'alice', 'asset': 'USD', 'amount': 0},
        {'account': 'bob', 'asset': 'USD', 'amount': 3}, balances[1]]
    expected['expect.endBalances.include'] = [{'account': 'bob', 'asset': 'USD', 'amount': 3}]
    write_json(path, {'balances': balances, 'testCases': [expected]})
    result = run_command(['velqora', 'test', str(path)])
    assert result.returncode == 0, result.stderr
    expected['expect.endBalances'].reverse()
    write_json(path, {'balances': balances, 'testCases': [expected]})
    result = run_command(['velqora', 'test', str(path)])
    assert result.returncode == 0, result.stderr
    balance_wrong = [('expect.endBalances', [{**expected['expect.endBalances'][0], field: wrong}, *expected['expect.endBalances'][1:]])
                     for field, wrong in [('account', 'different'), ('scope', 'different'), ('asset', 'GBP'), ('color', 'RED'), ('amount', 12)]]
    metadata_wrong = []
    for field, identities in [('expect.txMetadata', [('key', 'wrong'), ('value', 'wrong')]),
                              ('expect.metadata', [('account', 'wrong'), ('key', 'wrong'), ('value', 'wrong'), ('scope', 'wrong')])]:
        for identity, value in identities:
            metadata_wrong.append((field, [{**expected[field][0], identity: value}, *expected[field][1:]]))
    for field, wrong in [*metadata_wrong, *balance_wrong, ('expect.endBalances', expected['expect.endBalances'][:1]),
                         ('expect.endBalances', expected['expect.endBalances'] * 2),
                         ('expect.endBalances.include', [{'account': 'bob', 'asset': 'USD', 'amount': 4}]),
                         ('expect.postings', posts[::-1]),
                         ('expect.movements', [{'source': 'alice', 'destination': 'bob', 'asset': 'USD', 'amount': 2}]),
                         ('expect.txMetadata', expected['expect.txMetadata'] + [expected['expect.txMetadata'][0]]),
                         ('expect.metadata', expected['expect.metadata'] * 2)]:
        write_json(path, {'balances': balances, 'testCases': [{**expected, field: wrong}]})
        result = run_command(['velqora', 'test', str(path)])
        assert result.returncode != 0 and 'complete' in result.stderr, (field, result)
    for field in ('expect.postings', 'expect.movements', 'expect.txMetadata', 'expect.metadata', 'expect.endBalances'):
        write_json(path, {'balances': balances, 'testCases': [{**expected, field: []}]})
        result = run_command(['velqora', 'test', str(path)])
        assert result.returncode != 0 and 'complete' in result.stderr, (field, result)
    program.write_text('send [USD 2] (source = scoped(@alice, "sub") \\ "RED" destination = scoped(@bob, "out")) '
                       'send [USD 1] (source = scoped(@alice, "sub") \\ "RED" destination = scoped(@bob, "out")) '
                       'send [USD 2] (source = scoped(@alice, "sub") \\ "BLUE" destination = scoped(@bob, "out")) '
                       'send [USD 4] (source = scoped(@alice, "other") \\ "RED" destination = scoped(@bob, "out")) '
                       'send [USD 1] (source = scoped(@alice, "sub") \\ "RED" destination = scoped(@bob, "other"))')
    with program.open('a') as stream:
        stream.write(' send [EUR 6] (source = scoped(@alice, "sub") \\ "RED" destination = scoped(@bob, "out")) '
                     'send [USD 5] (source = scoped(@carol, "sub") \\ "RED" destination = scoped(@bob, "out")) '
                     'send [USD 6] (source = scoped(@alice, "sub") \\ "RED" destination = scoped(@dan, "out"))')
    scoped_balances = [{'account': 'alice', 'scope': 'sub', 'asset': 'USD', 'color': 'RED', 'amount': 10},
                       {'account': 'alice', 'scope': 'other', 'asset': 'USD', 'color': 'RED', 'amount': 4},
                       {'account': 'alice', 'scope': 'sub', 'asset': 'USD', 'color': 'BLUE', 'amount': 7}]
    scoped_balances.extend([
        {'account': 'alice', 'scope': 'sub', 'asset': 'EUR', 'color': 'RED', 'amount': 6},
        {'account': 'carol', 'scope': 'sub', 'asset': 'USD', 'color': 'RED', 'amount': 5}])
    destination = {'account': 'bob', 'scope': 'out', 'asset': 'USD', 'color': 'RED', 'amount': 12}
    # Reversed movement order is valid; the two RED postings aggregate together
    # while BLUE remains a distinct identity with a different amount.
    movements = [{'source': 'alice', 'sourceScope': 'sub', 'destination': 'bob', 'destinationScope': 'other',
                  'asset': 'USD', 'color': 'RED', 'amount': 1},
                 {'source': 'alice', 'sourceScope': 'other', 'destination': 'bob', 'destinationScope': 'out',
                  'asset': 'USD', 'color': 'RED', 'amount': 4},
                 {'source': 'alice', 'sourceScope': 'sub', 'destination': 'bob', 'destinationScope': 'out',
                  'asset': 'USD', 'color': 'BLUE', 'amount': 2},
                 {'source': 'alice', 'sourceScope': 'sub', 'destination': 'bob', 'destinationScope': 'out',
                  'asset': 'USD', 'color': 'RED', 'amount': 3}]
    movements.extend([
        {'source': 'alice', 'sourceScope': 'sub', 'destination': 'bob', 'destinationScope': 'out', 'asset': 'EUR', 'color': 'RED', 'amount': 6},
        {'source': 'carol', 'sourceScope': 'sub', 'destination': 'bob', 'destinationScope': 'out', 'asset': 'USD', 'color': 'RED', 'amount': 5},
        {'source': 'alice', 'sourceScope': 'sub', 'destination': 'dan', 'destinationScope': 'out', 'asset': 'USD', 'color': 'RED', 'amount': 6}])
    spec = {'featureFlags': ['experimental-scoped-function', 'experimental-asset-colors', 'experimental-mid-script-function-call'], 'balances': scoped_balances,
            'testCases': [{'it': 'scoped', 'expect.endBalances.include': [destination], 'expect.movements': movements}]}
    write_json(path, spec)
    result = run_command(['velqora', 'test', str(path)])
    assert result.returncode == 0, result.stderr
    for field, wrong in [('scope', 'other'), ('color', 'BLUE')]:
        spec['testCases'][0]['expect.endBalances.include'] = [{**destination, field: wrong}]
        write_json(path, spec)
        assert run_command(['velqora', 'test', str(path)]).returncode != 0
    spec['testCases'][0]['expect.endBalances.include'] = [destination]
    for field, wrong in [('source', 'absent'), ('destination', 'absent'), ('asset', 'GBP'), ('sourceScope', 'absent'), ('destinationScope', 'absent'), ('color', 'GREEN')]:
        spec['testCases'][0]['expect.movements'] = [{**movements[0], field: wrong}, *movements[1:]]
        write_json(path, spec)
        assert run_command(['velqora', 'test', str(path)]).returncode != 0, field


def test_expected_failures(tmp_path):
    source = 'vars { number $amount } send [USD $amount] (source = @alice destination = @bob)'
    _, path = spec_file(tmp_path, source, {'testCases': [
        {'it': 'funds', 'variables': {'amount': '3'}, 'expect.error.missingFunds': True,
         'expect.postings': [{'source': 'alice', 'destination': 'bob', 'asset': 'USD', 'amount': 97}],
         'expect.txMetadata': [{'key': 'unassigned', 'value': 'absent'}]},
        {'it': 'negative', 'variables': {'amount': '-1'}, 'expect.error.negativeAmount': True,
         'expect.endBalances': [{'account': 'bob', 'asset': 'USD', 'amount': 97}],
         'expect.metadata': [{'account': 'bob', 'key': 'unassigned', 'value': 'absent'}]},
        {'it': 'success', 'variables': {'amount': '0'}},
    ]})
    result = run_command(['velqora', 'test', str(path)])
    assert result.returncode == 0, result.stderr
    write_json(path, {'testCases': [{'it': 'wrong', 'variables': {'amount': '3'}, 'expect.error.negativeAmount': True}]})
    result = run_command(['velqora', 'test', str(path)])
    assert result.returncode != 0 and 'wrong' in result.stderr
    for name, case in (
        ('unexpected-success', {'variables': {'amount': '0'}, 'expect.error.missingFunds': True}),
        ('unexpected-failure', {'variables': {'amount': '3'}}),
        ('invalid-input', {'variables': {'amount': 'invalid'}}),
    ):
        write_json(path, {'testCases': [{'it': name, **case}]})
        result = run_command(['velqora', 'test', str(path)])
        assert result.returncode != 0
