# feature: F09
from copy import deepcopy
import json

from _helpers import read_json, run_command, write_json
from F03_helpers import balance_row, posting_row
from F06_source import check
from F09_helpers import (
    local_diagnostic_headers, local_encoded_files, local_json_result,
    local_refusal, local_sections, local_table,
)


SOURCE = '''vars {
    account $src
    monetary $amount
    string $note = meta($src, "memo")
}
send $amount (source = $src destination = @sink)
set_tx_meta("note", $note)
set_account_meta($src, "status", "sent")
'''


def test_local_source_run(tmp_path):
    source = tmp_path / 'main.num'
    source.write_text(SOURCE, encoding='utf-8')
    # Each row differs from another in one component of its identity. These are
    # valid inputs; de-duplicating by account alone would incorrectly reject them.
    inputs = {
        'variables': {'src': 'alice', 'amount': 'USD 7'},
        'balances': [balance_row('alice', 20), balance_row('bob', 30),
                     balance_row('alice', 40, 'EUR'),
                     balance_row('alice', 50, color='VIP'),
                     balance_row('alice', 60, scope='reserve')],
        'metadata': [{'account': 'alice', 'key': 'memo', 'value': 'companion'},
                     {'account': 'bob', 'key': 'memo', 'value': 'explicit'},
                     {'account': 'alice', 'key': 'other', 'value': 'unused'},
                     {'account': 'alice', 'scope': 'reserve', 'key': 'memo', 'value': 'scoped'}],
    }
    companion = write_json(str(source) + '.inputs.json', inputs)
    explicit_inputs = dict(inputs, variables={'src': 'bob', 'amount': 'USD 9'})
    explicit = write_json(tmp_path / 'chosen.json', explicit_inputs)

    pretty = run_command(['velqora', 'run', str(source)])
    assert pretty.returncode == 0, pretty.stdout + pretty.stderr
    sections = local_sections(pretty.stdout)
    assert local_table(sections['Postings:'], ('Source', 'Destination', 'Asset', 'Amount')) == [
        {'Source': 'alice', 'Destination': 'sink', 'Asset': 'USD', 'Amount': '7'}]
    assert local_table(sections['Meta:'], ('Name', 'Value')) == [
        {'Name': 'note', 'Value': 'companion'}]

    default = run_command(['velqora', 'run', str(source), '-o', 'json'])
    local_json_result(default, [posting_row('alice', 'sink', 7)], {'note': 'companion'},
                      [{'account': 'alice', 'key': 'status', 'value': 'sent'}])
    selected = ['velqora', 'run', str(source), '--inputs', str(explicit)]
    result = run_command(selected + ['-o', 'json'])
    local_json_result(result, [posting_row('bob', 'sink', 9)], {'note': 'explicit'},
                      [{'account': 'bob', 'key': 'status', 'value': 'sent'}])

    # Selections and metadata must reach the source-execution entry together.
    derived = tmp_path / 'derived.num'
    derived.write_text('vars { number $n = meta(@config, "quantity") '
                       'number $m = get_amount([USD 23]) } '
                       'set_tx_meta("n", $n) set_tx_meta("m", $m)', encoding='utf-8')
    derived_inputs = {'metadata': [{'account': 'config', 'key': 'quantity', 'value': '41'}],
                      'featureFlags': ['experimental-get-amount-function']}
    write_json(explicit, derived_inputs)
    derived_command = ['velqora', 'run', str(derived), '--inputs', str(explicit), '-o', 'json']
    observed = run_command(derived_command)
    assert observed.returncode == 0, observed.stdout + observed.stderr
    assert json.loads(observed.stdout)['txMeta'] == {'n': '41', 'm': '23'}
    for field in ('metadata', 'featureFlags'):
        write_json(explicit, {key: value for key, value in derived_inputs.items() if key != field})
        local_refusal(run_command(derived_command), detail=True)

    identities = tmp_path / 'identities.num'
    identities.write_text(r'''vars { account $account = scoped(@alice, "reserve") string $note = meta($account, "memo") }
send [USD *] (source = $account \ "VIP" destination = @out)
set_tx_meta("note", $note) set_account_meta($account, "status", "selected")''', encoding='utf-8')
    identity_inputs = dict(inputs, featureFlags=['experimental-scoped-function', 'experimental-asset-colors'],
                          balances=inputs['balances'] + [balance_row('alice', 17, scope='reserve', color='VIP')])
    write_json(explicit, identity_inputs)
    local_json_result(run_command(['velqora', 'run', str(identities), '--inputs', str(explicit), '-o', 'json']),
                      [posting_row('alice', 'out', 17, sourceScope='reserve', color='VIP')], {'note': 'scoped'},
                      [{'account': 'alice', 'scope': 'reserve', 'key': 'status', 'value': 'selected'}])

    # Different payloads with the same identity remain ambiguous, including
    # nonempty color/scope identities. They need not be byte-for-byte equal.
    for field, index in (('balances', 0), ('balances', 3), ('balances', 4),
                         ('metadata', 0), ('metadata', 3)):
        bad = deepcopy(inputs)
        duplicate = dict(bad[field][index])
        duplicate['amount' if field == 'balances' else 'value'] = 99 if field == 'balances' else 'changed'
        bad[field].append(duplicate)
        write_json(explicit, bad)
        local_refusal(run_command(selected))

    write_json(explicit, explicit_inputs)
    local_refusal(run_command(selected + ['-o', 'invalid']))
    explicit.chmod(0)
    try:
        local_refusal(run_command(selected))
    finally:
        explicit.chmod(0o600)
    explicit.write_text('{', encoding='utf-8')
    local_refusal(run_command(selected))
    explicit.unlink()
    local_refusal(run_command(selected))
    local_refusal(run_command(['velqora', 'run', str(tmp_path / 'missing.num')]))
    unreadable = tmp_path / 'unreadable.num'
    unreadable.write_text(SOURCE, encoding='utf-8')
    unreadable.chmod(0)
    try:
        local_refusal(run_command(['velqora', 'run', str(unreadable), '--inputs', str(companion)]))
    finally:
        unreadable.chmod(0o600)
    write_json(explicit, dict(inputs, balances=[]))
    local_refusal(run_command(selected), detail=True)
    malformed = tmp_path / 'malformed.num'
    malformed.write_text('send [', encoding='utf-8')
    local_refusal(run_command(['velqora', 'run', str(malformed), '--inputs', str(companion)]), detail=True)
    companion.unlink()
    local_refusal(run_command(['velqora', 'run', str(source)]))


def test_local_check(tmp_path):
    path = tmp_path / 'source.num'
    error_source = 'vars { monetary $unused }\n\nsend [USD 1] (source = $missing destination = @b)'
    error = check(tmp_path, error_source)
    assert error.returncode == 1, error.stdout + error.stderr
    column = error_source.splitlines()[2].index('$missing')
    assert any(line == 2 and column <= character < column + len('$missing') and severity == 'Error'
               for line, character, severity in local_diagnostic_headers(error, path)), error.stdout

    warning_source = '\n\nvars { monetary $unused }'
    warning = check(tmp_path, warning_source)
    assert warning.returncode == 0, warning.stdout + warning.stderr
    column = warning_source.splitlines()[2].index('monetary')
    declaration_end = warning_source.splitlines()[2].index('$unused') + len('$unused')
    assert any(line == 2 and column <= character < declaration_end and severity == 'Warning'
               for line, character, severity in local_diagnostic_headers(warning, path)), warning.stdout
    good = check(tmp_path, 'send [USD 1] (source = @world destination = @b)')
    assert good.returncode == 0, good.stdout + good.stderr
    local_refusal(run_command(['velqora', 'check', str(tmp_path / 'missing.num')]), check_file=True)
    path.chmod(0)
    try:
        local_refusal(run_command(['velqora', 'check', str(path)]), check_file=True)
    finally:
        path.chmod(0o600)


def test_encoded_program_run(tmp_path):
    files = local_encoded_files(tmp_path / 'bound', SOURCE, {'src': 'alice', 'amount': 'USD 7'})
    ledger = {'balances': [balance_row('alice', 20)],
              'metadata': [{'account': 'alice', 'key': 'memo', 'value': 'encoded'}]}
    inputs = write_json(tmp_path / 'inputs.json', ledger)
    base = ['velqora', 'bytecode-run', str(files['program']), '--inputs', str(inputs)]
    encoded = base + ['--vars', str(files['vars'])]
    postings = [posting_row('alice', 'sink', 7)]
    tx_meta = {'note': 'encoded'}
    account_meta = [{'account': 'alice', 'key': 'status', 'value': 'sent'}]
    local_json_result(run_command(encoded + ['-o', 'json']), postings, tx_meta, account_meta)

    pretty = run_command(encoded)
    assert pretty.returncode == 0, pretty.stdout + pretty.stderr
    sections = local_sections(pretty.stdout)
    assert local_table(sections['Postings:'], ('Source', 'Destination', 'Asset', 'Amount')) == [
        {'Source': 'alice', 'Destination': 'sink', 'Asset': 'USD', 'Amount': '7'}]
    # Encoded execution prints transaction metadata as key/value lines.
    meta = []
    for line in sections['Meta:']:
        key, separator, value = line.strip().partition(': ')
        assert separator, line
        meta.append((key, value))
    assert meta == [('note', 'encoded')]
    assert local_table(sections['Accounts meta:'], ('Account', 'Key', 'Value')) == [
        {'Account': 'alice', 'Key': 'status', 'Value': 'sent'}]

    pool = read_json(files['pool'])
    write_json(inputs, dict(ledger, varsPool=pool))
    local_json_result(run_command(base + ['-o', 'json']), postings, tx_meta, account_meta)
    # Both representations are independently valid above; their combination is refused.
    local_refusal(run_command(encoded))
    for collection in ('strings', 'ints'):
        incomplete = dict(pool, **{collection: []})
        write_json(inputs, dict(ledger, varsPool=incomplete))
        process = run_command(base + ['-o', 'json'])
        # Pool placement belongs to the encoding. A removed collection may
        # contain no required entries; any accepted execution must still keep
        # every independently known effect of this program and its bindings.
        if process.returncode == 0:
            local_json_result(process, postings, tx_meta, account_meta)
        else:
            local_refusal(process)
    write_json(inputs, dict(ledger, varsPool={'strings': [], 'ints': []}))
    local_refusal(run_command(base))
    write_json(inputs, ledger)
    local_refusal(run_command(base))
    local_refusal(run_command(base + ['--vars', str(files['foreign_vars'])]))
    local_refusal(run_command(['velqora', 'bytecode-run', str(files['foreign_program']),
                               '--inputs', str(inputs), '--vars', str(files['vars'])]))
    damaged = tmp_path / 'damaged.nvar'
    damaged.write_bytes(b'invalid')
    local_refusal(run_command(base + ['--vars', str(damaged)]))
    damaged_program = tmp_path / 'damaged.numb'
    damaged_program.write_bytes(b'invalid')
    local_refusal(run_command(['velqora', 'bytecode-run', str(damaged_program), '--inputs', str(inputs)]))

    # A separate program proves that absence of variables is legal when unused.
    empty = local_encoded_files(tmp_path / 'unbound',
                                'send [USD 2] (source = @world destination = @sink) '
                                'set_tx_meta("mode", "fixed") set_account_meta(@sink, "state", "ready")', {})
    write_json(inputs, {})
    no_vars = run_command(['velqora', 'bytecode-run', str(empty['program']), '--inputs', str(inputs), '-o', 'json'])
    local_json_result(no_vars, [posting_row('world', 'sink', 2)], {'mode': 'fixed'},
                      [{'account': 'sink', 'key': 'state', 'value': 'ready'}])
