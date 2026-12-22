# feature: F04
from F04_helpers import execute_metadata


def test_metadata_assignments_and_ledger_reads(tmp_path):
    source = '''vars { string $old = meta(@alice, "existing") }
set_tx_meta("text", "hello") set_tx_meta("account", @alice)
set_tx_meta("asset", USD) set_tx_meta("number", 42)
set_tx_meta("portion", 1/2) set_tx_meta("monetary", [USD 7])
set_tx_meta("replace", "first") set_tx_meta("replace", "second")
set_account_meta(@alice, "existing", "new")
set_account_meta(@alice, "existing", "final")
set_account_meta(scoped(@alice, "sub"), "existing", "scoped")
set_tx_meta("read", $old)
set_account_meta(@bob, "text", "hello") set_account_meta(@bob, "account", @alice)
set_account_meta(@bob, "asset", EUR) set_account_meta(@bob, "number", -37)
set_account_meta(@bob, "portion", 2/6) set_account_meta(@bob, "monetary", [EUR 19])'''
    meta = [{'Account': 'alice', 'Key': 'existing', 'Value': 'original'},
            {'Account': 'alice', 'Key': 'untouched', 'Value': 'keep'}]
    row = execute_metadata(tmp_path, [{'Source': source, 'Meta': meta,
                                      'Flags': ['experimental-scoped-function', 'experimental-mid-script-function-call']}])[0]
    assert 'error' not in row, row
    assert row['result']['txMeta'] == {'text': 'hello', 'account': 'alice', 'asset': 'USD',
        'number': '42', 'portion': '1/2', 'monetary': 'USD 7', 'replace': 'second', 'read': 'original'}
    alice_rows = [r for r in row['result']['accountsMeta'] if r['account'] == 'alice']
    assert sorted(alice_rows, key=lambda x: x.get('scope', '')) == [
        {'account': 'alice', 'key': 'existing', 'value': 'final'},
        {'account': 'alice', 'scope': 'sub', 'key': 'existing', 'value': 'scoped'},
    ]
    bob_rows = [r for r in row['result']['accountsMeta'] if r['account'] == 'bob']
    assert len(row['result']['accountsMeta']) == 8
    assert {r['key']: r['value'] for r in bob_rows} == {
        'text': 'hello', 'account': 'alice', 'asset': 'EUR', 'number': '-37',
        'portion': '1/3', 'monetary': 'EUR 19'}
    assert row['before'] == row['after']


def test_scoped_account_subject_and_value(tmp_path):
    prefix = 'vars { account $s = scoped(@alice, "sub") } '
    cases = [{'Source': prefix + statement, 'Flags': ['experimental-scoped-function']} for statement in (
        'set_account_meta($s, "key", "value")',
        'set_tx_meta("key", $s)',
        'set_account_meta(@alice, "key", $s)',
    )]
    good, *bad = execute_metadata(tmp_path, cases)
    assert 'error' not in good, good
    assert good['result']['accountsMeta'] == [{'account': 'alice', 'scope': 'sub', 'key': 'key', 'value': 'value'}]
    for row in bad:
        assert row.get('error') == 'CannotStoreScopedAccountInMeta', row
