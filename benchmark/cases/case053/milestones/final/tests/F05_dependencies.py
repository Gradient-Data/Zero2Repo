# feature: F05
from F03_helpers import balance_row
from F05_helpers import dependency_set, resolve_cases


def test_dependency_collections_and_branches(tmp_path):
    source = r'''
vars { account $target = meta(scoped(@config, "settings"), "recipient") }
send [USD 10] (
 source = oneof {
   @alice \ "RED"
   { @bob @world }
   { 50% from scoped(@alice, "reserve") remaining from @credit allowing unbounded overdraft }
 }
 destination = oneof { max [USD 3] to $target remaining to @out }
)
send [USD 2] ( source = @alice \ "RED" destination = { max [USD 1] to @out remaining kept } )
save [EUR 2] from @alice
set_account_meta(scoped(@alice, "reserve"), "note", "x")
set_account_meta(scoped(@alice, "reserve"), "note", "y")
set_tx_meta("tag", "x")
set_tx_meta("tag", "y")
set_tx_meta("second", "q")
set_account_meta(scoped(@alice, "reserve"), "other", "q")
'''
    row, = resolve_cases(tmp_path, [dict(Source=source, Meta=[dict(account='config', scope='settings', key='recipient', value='target')])])
    assert 'error' not in row, row
    keys = ('Account', 'Scope', 'Asset', 'Color')
    assert dependency_set(row, 'reads', keys) == {
        ('alice', '', 'USD', 'RED'), ('bob', '', 'USD', ''),
        ('alice', 'reserve', 'USD', ''), ('alice', '', 'EUR', '')}
    assert dependency_set(row, 'writes', keys) == {
        ('alice', '', 'USD', 'RED'), ('bob', '', 'USD', ''),
        ('world', '', 'USD', ''), ('alice', 'reserve', 'USD', ''),
        ('credit', '', 'USD', ''), ('target', '', 'USD', ''),
        ('target', '', 'USD', 'RED'), ('out', '', 'USD', ''),
        ('out', '', 'USD', 'RED')}
    meta_keys = ('Account', 'Scope', 'Key')
    assert dependency_set(row, 'meta_reads', meta_keys) == {('config', 'settings', 'recipient')}
    assert dependency_set(row, 'meta_writes', meta_keys) == {('alice', 'reserve', 'note'), ('alice', 'reserve', 'other')}
    assert len(row['tx_writes']) == 2 and set(row['tx_writes']) == {'tag', 'second'}
    ordered, allotted = resolve_cases(tmp_path, [
        dict(Source='send [USD 10] (source = @world destination = { max [USD 3] to @first remaining to @second })'),
        dict(Source='send [USD 10] (source = @world destination = { 1/4 to @quarter remaining to @rest })'),
    ])
    for result, destinations in ((ordered, {'first', 'second'}), (allotted, {'quarter', 'rest'})):
        assert 'error' not in result, result
        assert dependency_set(result, 'writes', keys) == {(name, '', 'USD', '') for name in destinations | {'world'}}


def test_dynamic_dependencies_and_failures(tmp_path):
    source = '''
vars {
 asset $asset
 string $color
 string $key
 string $written
 monetary $amount = balance(@reserve, $asset)
 number $id = get_amount($amount)
 account $dest = meta(@config, $key)
}
send [USD 20] ( source = @reserve destination = @other )
save [USD 1] from @reserve
send [$asset 10] ( source = @users:$id \\ $color destination = $dest )
set_tx_meta($written, balance(@fee, EUR))
set_account_meta($dest, $written, $id)
'''
    valid = dict(Source=source, Vars=dict(asset='USD', color='RED', key='recipient', written='assignment'),
                 Balances=[balance_row('reserve', 7)],
                 Meta=[dict(account='config', key='recipient', value='receiver')])
    failures = [
        dict(Source='send [USD'),
        dict(Source=source, Vars=dict(color='RED', key='recipient')),
        dict(Source=source, Vars=dict(asset='bad', color='RED', key='recipient')),
        dict(**{**valid, 'Meta': []}),
        dict(**{**valid, 'Meta': [dict(account='config', key='recipient', value='!')]}),
        dict(**{**valid, 'Fail': 'balance'}),
        dict(**{**valid, 'Fail': 'meta'}),
        dict(Source='send [USD 1] (source = @a with scaling through @pool destination = @b)'),
    ]
    rows = resolve_cases(tmp_path, [valid, *failures])
    row = rows[0]
    assert 'error' not in row, row
    keys = ('Account', 'Scope', 'Asset', 'Color')
    assert dependency_set(row, 'reads', keys) == {('reserve', '', 'USD', ''), ('users:7', '', 'USD', 'RED'), ('fee', '', 'EUR', '')}
    assert dependency_set(row, 'writes', keys) == {('reserve', '', 'USD', ''), ('other', '', 'USD', ''), ('users:7', '', 'USD', 'RED'), ('receiver', '', 'USD', 'RED')}
    assert dependency_set(row, 'meta_reads', ('Account', 'Scope', 'Key')) == {('config', '', 'recipient')}
    assert dependency_set(row, 'meta_writes', ('Account', 'Scope', 'Key')) == {('receiver', '', 'assignment')}
    assert row['tx_writes'] == ['assignment']
    assert all(r == {'error': True} for r in rows[1:]), rows
    overdraft = '''vars { monetary $debt = overdraft(@credit, USD) number $id = get_amount($debt) }
send [USD 1] (source = @world destination = @users:$id)'''
    debt, = resolve_cases(tmp_path, [dict(Source=overdraft, Balances=[balance_row('credit', -8)])])
    assert 'error' not in debt, debt
    assert dependency_set(debt, 'reads', keys) == {('credit', '', 'USD', '')}
    assert dependency_set(debt, 'writes', keys) == {('world', '', 'USD', ''), ('users:8', '', 'USD', '')}
