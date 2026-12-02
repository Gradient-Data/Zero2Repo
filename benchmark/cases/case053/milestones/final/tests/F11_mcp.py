# feature: F11
from _helpers import JsonProcess


def call(server, number, name, arguments):
    server.send({'jsonrpc': '2.0', 'id': number, 'method': 'tools/call',
                 'params': {'name': name, 'arguments': arguments}})
    response = server.receive_matching(lambda message: message.get('id') == number)
    assert response.get('jsonrpc') == '2.0' and response.get('id') == number, response
    assert 'result' in response and 'error' not in response, response
    result = response['result']
    assert isinstance(result, dict), result
    assert 'isError' not in result or type(result['isError']) is bool, result
    return result


def test_mcp_evaluate():
    source = '''vars { account $src }
send [USD *] (source = $src destination = @sink)
set_tx_meta("note", "paid")
set_account_meta($src, "status", "sent")'''
    amount = '123456789012345678901234567891'
    row = {'account': 'alice', 'asset': 'USD', 'amount': amount}
    args = {'script': source, 'vars': {'src': 'alice'}, 'balances': [row]}
    with JsonProcess(['velqora', 'mcp'], framing='line') as server:
        result = call(server, 1, 'evaluate', args)
        assert result.get('isError', False) is False, result
        data = result['structuredContent']
        assert data['postings'] == [{'source': 'alice', 'destination': 'sink',
                                     'asset': 'USD', 'amount': int(amount)}]
        assert data['txMeta']['note'] == 'paid'
        assert any(r['account'] == 'alice' and r['key'] == 'status' and r['value'] == 'sent'
                   for r in data['accountsMeta'])
        negative = dict(args, script='send [USD 1] (source = @world destination = @sink)',
                        balances=[dict(row, amount='-123456789012345678901')])
        assert call(server, 2, 'evaluate', negative).get('isError', False) is False
        for i, bad in enumerate([dict(row, amount='1.5'), dict(row, amount=5),
                                 {k: v for k, v in row.items() if k != 'amount'}], 3):
            assert call(server, i, 'evaluate', dict(args, balances=[bad]))['isError'] is True
        assert call(server, 6, 'evaluate', dict(args, balances=[row, dict(row)]))['isError'] is True
        distinct = dict(args, balances=[row, dict(row, scope='other')])
        result = call(server, 7, 'evaluate', distinct)
        assert result.get('isError', False) is False
        assert result['structuredContent']['postings'] == data['postings']
        changed = dict(args, vars={'src': 'carol'}, balances=[
            {'account': 'carol', 'asset': 'USD', 'amount': '37'},
            {'account': 'carol', 'asset': 'EUR', 'amount': '91'},
            {'account': 'carol', 'asset': 'USD', 'scope': 'other', 'amount': '83'},
            {'account': 'carol', 'asset': 'USD', 'color': 'RED', 'amount': '79'}])
        result = call(server, 10, 'evaluate', changed)
        assert result.get('isError', False) is False, result
        actual = result['structuredContent']
        assert actual['postings'] == [{'source': 'carol', 'destination': 'sink', 'asset': 'USD', 'amount': 37}]
        assert actual['txMeta'] == {'note': 'paid'}
        assert actual['accountsMeta'] == [{'account': 'carol', 'key': 'status', 'value': 'sent'}]
        scoped = '#![feature("experimental-scoped-function", "experimental-asset-colors")]\n' + r'''vars { account $src account $scoped = scoped($src, "other") }
send [USD *] (source = $scoped \ "RED" destination = @sink)'''
        selected = dict(changed, script=scoped, balances=changed['balances'] + [
            {'account': 'carol', 'asset': 'USD', 'color': 'RED', 'scope': 'other', 'amount': '17'}])
        result = call(server, 14, 'evaluate', selected)
        assert result.get('isError', False) is False, result
        assert result['structuredContent']['postings'] == [{'source': 'carol', 'sourceScope': 'other',
            'destination': 'sink', 'asset': 'USD', 'color': 'RED', 'amount': 17}]
        debt_source = '#![feature("experimental-overdraft-function")]\nvars { monetary $debt = overdraft(@alice, USD) } set_tx_meta("debt", $debt)'
        debt = call(server, 11, 'evaluate', dict(args, script=debt_source,
                    balances=[dict(row, amount='-123456789012345678901')]))
        assert debt.get('isError', False) is False, debt
        assert debt['structuredContent']['txMeta'] == {'debt': 'USD 123456789012345678901'}
        for number, identity in ((12, {'scope': 'reserve'}), (13, {'color': 'RED'})):
            entry = dict(row, **identity)
            assert call(server, number, 'evaluate', dict(args, balances=[entry, dict(entry, amount='19')]))['isError'] is True
        feature = '#![feature("experimental-get-amount-function")]\nvars { number $n = get_amount([USD 23]) } set_tx_meta("n", $n)'
        enabled = call(server, 8, 'evaluate', {'script': feature, 'vars': {}, 'balances': []})
        assert enabled.get('isError', False) is False, enabled
        assert enabled['structuredContent']['txMeta']['n'] == '23'
        assert call(server, 9, 'evaluate', dict(args, script='send [USD 1] (source = @alice destination = @sink)', balances=[]))['isError'] is True


def test_mcp_check():
    with JsonProcess(['velqora', 'mcp'], framing='line') as server:
        good = call(server, 1, 'check', {'script': 'send [USD 1] (source = @world destination = @b)'})
        assert good.get('isError', False) is False
        assert good['structuredContent']['errors'] is None or good['structuredContent']['errors'] == []
        for number, script, severity, token in [
            (2, 'send [USD 1] (source = @world destination = @ok)\n\n\nsend [USD 1] (source = $missing destination = @b)', 'Error', '$missing'),
            (3, 'vars { monetary $unused }', 'Warning', 'monetary $unused'),
        ]:
            result = call(server, number, 'check', {'script': script})
            assert result.get('isError', False) is False, result
            diagnostics = result['structuredContent']['errors']
            matches = [d for d in diagnostics if d['severity'] == severity]
            assert matches
            line = script[:script.index(token)].count('\n')
            start = script.splitlines()[line].index(token)
            def located(diagnostic):
                first, last = diagnostic['span']['Start'], diagnostic['span']['End']
                lines = script.splitlines()
                def point(position):
                    row, column = position['Line'], position['Character']
                    if type(row) is not int or type(column) is not int:
                        return None
                    if not 0 <= row < len(lines) or not 0 <= column <= len(lines[row]):
                        return None
                    return row, column
                a, b = point(first), point(last)
                return (a is not None and b is not None and a <= b and
                        ((a == b and (line, start) <= a < (line, start + len(token))) or
                         (a < (line, start + len(token)) and b > (line, start))))
            assert any(located(d) for d in matches), diagnostics
        assert call(server, 4, 'check', {})['isError'] is True
        assert call(server, 5, 'evaluate', {'script': 'send [USD 1] (source = @a destination = @b)',
                                            'vars': {}, 'balances': []})['isError'] is True
