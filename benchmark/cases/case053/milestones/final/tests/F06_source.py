# feature: F06
import json
import re

from _helpers import JsonProcess, run_command, write_json


def check(tmp_path, source):
    path = tmp_path / 'source.num'
    path.write_text(source, encoding='utf-8')
    return run_command(['velqora', 'check', str(path)])


def request(server, number, method, params):
    server.send({'jsonrpc': '2.0', 'id': number, 'method': method, 'params': params})
    response = server.receive_matching(lambda message: message.get('id') == number)
    assert response.get('jsonrpc') == '2.0' and response.get('id') == number, response
    assert 'error' not in response and 'result' in response, response
    return response['result']


def document(server, uri, source, change=False):
    versions = getattr(server, '_document_versions', {})
    server._document_versions = versions
    versions[uri] = versions.get(uri, 0) + 1 if change else 1
    if change:
        params = {'textDocument': {'uri': uri, 'version': versions[uri]}, 'contentChanges': [{'text': source}]}
        method = 'textDocument/didChange'
    else:
        params = {'textDocument': {'uri': uri, 'languageId': 'velqora', 'version': 1, 'text': source}}
        method = 'textDocument/didOpen'
    server.send({'jsonrpc': '2.0', 'method': method, 'params': params})
    return server.receive_matching(lambda m: m.get('method') == 'textDocument/publishDiagnostics')['params']['diagnostics']


def position(uri, line, character):
    return {'textDocument': {'uri': uri}, 'position': {'line': line, 'character': character}}


def overlaps(diagnostic, severity, line, start, end):
    start_pos, end_pos = diagnostic['range']['start'], diagnostic['range']['end']
    first = (start_pos['line'], start_pos['character'])
    last = (end_pos['line'], end_pos['character'])
    # A located diagnostic may mark a point or a range in the affected source.
    return (diagnostic['severity'] == severity and first <= last and
            ((first == last and (line, start) <= first < (line, end)) or
             (first < (line, end) and last > (line, start))))


def test_check_errors_and_bounded_source(tmp_path):
    invalid = [
        'vars { number $n = }',
        'vars { account $x account $x }\nsend [USD 1] (source = $x destination = @b)',
        'send [USD 1] (source = $missing destination = @b)',
        'vars { invalid $x }\nsend [USD 1] (source = $x destination = @b)',
        'vars { monetary $x = balance(@a) }\nset_tx_meta("k", $x)',
        'set_tx_meta("k", 1 + 1/2)',
        'send [USD 1] (source = max [EUR 1] from @a destination = @b)',
        '#![feature("unknown-feature")]\nsend [USD 1] (source = @world destination = @b)',
        'send [USD *] (source = @a allowing unbounded overdraft destination = @b)',
        'send [USD 10] (source = @a destination = { remaining to @b 1/2 to @c })',
        'send [USD 10] (source = @a destination = { 3/4 to @b 3/4 to @c })',
        'send [USD 10] (source = @a destination = { 1/4 to @b 1/4 to @c })',
        'vars { number $n = unknown_operation(1) }',
        'send [USD 10] (source = @a destination = { 1/0 to @b remaining to @c })',
    ]
    for source in invalid:
        result = check(tmp_path, source)
        assert result.returncode != 0, source
        assert str(tmp_path / 'source.num') + ':' in result.stdout
    cases = (
        ('vars { number $n = unknown_operation(1) } set_tx_meta("n", $n)', 'unknown_operation'),
        ('send [USD 10] (source = @a destination = { 1/0 to @b remaining to @c })', '1/0'),
        ('send [USD 10] (source = @a destination = { remaining to @b 1/2 to @c })', '{ remaining to @b 1/2 to @c }'),
        ('send [USD 10] (source = @a destination = { 3/4 to @b 3/4 to @c })', '{ 3/4 to @b 3/4 to @c }'),
        ('send [USD 10] (source = @a destination = { 1/4 to @b 1/4 to @c })', '{ 1/4 to @b 1/4 to @c }'),
    )
    with JsonProcess(['velqora', 'lsp'], framing='content-length') as server:
        uri = 'file:///errors.num'
        for index, (source, token) in enumerate(cases):
            diagnostics = document(server, uri, source, change=index != 0)
            start = source.index(token)
            assert any(overlaps(d, 1, 0, start, start + len(token)) for d in diagnostics), diagnostics
        valid = 'send [USD 10] (source = @a destination = { 1/2 to @b 1/2 to @c })'
        assert not any(d['severity'] == 1 for d in document(server, uri, valid, change=True))
    good = check(tmp_path, 'send [USD *] (source = max [USD 2] from @world destination = @b)')
    assert good.returncode == 0, good.stdout + good.stderr


def test_check_warning_does_not_fail(tmp_path):
    source = 'vars { monetary $unused }'
    result = check(tmp_path, source)
    assert result.returncode == 0, result.stdout + result.stderr
    assert str(tmp_path / 'source.num') + ':' in result.stdout
    allotment = check(tmp_path, 'send [USD *] (source = { 1/2 from @a remaining from @b } destination = @c)')
    assert allotment.returncode == 0
    assert str(tmp_path / 'source.num') + ':' in allotment.stdout
    with JsonProcess(['velqora', 'lsp'], framing='content-length') as server:
        diagnostics = document(server, 'file:///warning.num', source)
        assert any(d['severity'] == 2 and d['range']['start']['line'] == 0 for d in diagnostics)
        diagnostics = document(server, 'file:///warning.num', 'send [USD *] (source = { 1/2 from @a remaining from @b } destination = @c)', change=True)
        assert any(d['severity'] == 2 and d['range']['start']['line'] == 0 for d in diagnostics)
        for source, token, line in (
            ('send [USD 10] (source = @a destination = { 1/2 to @b 1/2 to @c remaining to @d })', '{ 1/2 to @b 1/2 to @c remaining to @d }', 0),
            ('vars { portion $p }\nsend [USD 10] (source = @a destination = { 1/4 to @b $p to @c })', '$p', 1),
            ('vars { portion $p }\nsend [USD 10] (source = @a destination = { 1/1 to @b $p to @c })', '$p', 1),
            ('vars { asset $a }\nsend [USD 10] (source = max [$a 2] from @world destination = @d)', 'asset $a', 0),
            ('vars { monetary $m }\nsend $m (source = max [USD 2] from @world destination = @d)', 'monetary $m', 0),
        ):
            result = check(tmp_path, source)
            assert result.returncode == 0, result.stdout + result.stderr
            diagnostics = document(server, 'file:///warning.num', source, change=True)
            column = source.splitlines()[line].index(token)
            regions = [(line, column, column + len(token))]
            # A constraint can be located at the declaration or the use that
            # imposes it. Neither anchor is prescribed by the public behavior.
            if token.startswith(('asset ', 'monetary ')):
                name = token.split()[1]
                column = source.splitlines()[1].index(name)
                regions.append((1, column, column + len(name)))
            elif token == '$p':
                column = source.splitlines()[0].index('portion $p')
                regions.append((0, column, column + len('portion $p')))
            assert any(overlaps(d, 2, *region) for d in diagnostics for region in regions), diagnostics


def test_asset_constraint_warning_identifies_required_asset(tmp_path):
    with JsonProcess(['velqora', 'lsp'], framing='content-length') as server:
        uri = 'file:///constraints.num'
        for index, (typ, asset) in enumerate((('asset', 'GBP/2'), ('asset', 'CAD/3'),
                                               ('monetary', 'GBP/2'), ('monetary', 'CAD/3'))):
            source = (f'vars {{ {typ} $value }}\n' +
                      (f'send [{asset} 10] (source = max [$value 2] from @world destination = @out)'
                       if typ == 'asset' else
                       f'send $value (source = max [{asset} 2] from @world destination = @out)'))
            result = check(tmp_path, source)
            assert result.returncode == 0, result.stdout + result.stderr
            diagnostics = document(server, uri, source, change=index != 0)
            column = source.splitlines()[0].index(f'{typ} $value')
            use = source.splitlines()[1].index('$value')
            regions = [(0, column, column + len(f'{typ} $value')), (1, use, use + len('$value'))]
            warnings = [d for d in diagnostics if any(overlaps(d, 2, *region) for region in regions)]
            # Read the required asset from the documented diagnostic text carrier,
            # accepting any prose around the complete asset identifier.
            identifier = r'(?<![A-Za-z0-9_/])' + re.escape(asset) + r'(?![A-Za-z0-9_/])'
            assert any(re.search(identifier, d['message']) for d in warnings), diagnostics
            assert not any(d['severity'] == 1 for d in diagnostics), diagnostics


def test_compatibility_version_and_feature(tmp_path):
    body = 'send [USD 1] (source = oneof { @a @b } destination = @c)'
    old = check(tmp_path, '// @version interpreter 0.0.14\n' + body)
    missing = check(tmp_path, '// @version interpreter 0.0.15\n' + body)
    enabled = check(tmp_path, '// @version interpreter 0.0.15\n// @feature_flag experimental-oneof\n' + body)
    untargeted = check(tmp_path, body)
    assert old.returncode != 0 and missing.returncode != 0
    assert enabled.returncode == 0 and untargeted.returncode == 0
    cases = (
        (15, 'experimental-oneof', body),
        (15, None, 'vars { number $n } send [USD 4] (source = { 1/$n from @a remaining from @b } destination = @c)'),
        (15, 'experimental-oneof', 'send [USD 1] (source = @a destination = oneof { max [USD 1] to @b remaining to @c })'),
        (15, 'experimental-account-interpolation', 'vars { number $n } send [USD 1] (source = @a:$n destination = @b)'),
        (15, 'experimental-overdraft-function', 'vars { monetary $m = overdraft(@a, USD) } send $m (source = @world destination = @b)'),
        (16, 'experimental-get-asset-function', 'vars { asset $a = get_asset([USD 2]) } send [$a 1] (source = @world destination = @b)'),
        (16, 'experimental-get-amount-function', 'vars { number $n = get_amount([USD 2]) } send [USD $n] (source = @world destination = @b)'),
        (25, 'experimental-scoped-function', 'vars { account $a = scoped(@b, "s") } send [USD 1] (source = @world destination = $a)'),
    )
    for minimum, flag, source in cases:
        selection = f'// @feature_flag {flag}\n' if flag else ''
        def target(patch):
            return f'// @version interpreter 0.0.{patch}\n'
        assert check(tmp_path, target(minimum - 1) + selection + source).returncode != 0, source
        assert check(tmp_path, target(minimum) + selection + source).returncode == 0, source
        assert check(tmp_path, source).returncode == 0, source
        assert check(tmp_path, target(minimum - 1) + source).returncode != 0, source
        if flag:
            assert check(tmp_path, target(minimum) + source).returncode != 0, source


def has_signature(value, pattern, *, operation=False):
    # Signature semantics are independent of surrounding Markdown display.
    if operation:
        return any(re.fullmatch(pattern, text.strip())
                   for text in re.findall(r'(?<!`)`([^`]+)`(?!`)', value))
    for line in value.splitlines():
        line = line.strip()
        wrapper = re.fullmatch(r'(`+)(.*?)\1', line)
        if wrapper:
            line = wrapper[2].strip()
        if re.fullmatch(pattern, line):
            return True
    return False


def test_language_server_updates_and_navigation():
    uri = 'file:///navigation.num'
    with JsonProcess(['velqora', 'lsp'], framing='content-length') as server:
        initial = 'send [USD 1] (source = $payer destination = @b)'
        diagnostics = document(server, uri, initial)
        assert any(d['severity'] == 1 and d['range']['start']['line'] == 0 for d in diagnostics)
        source = 'vars { account $payer }\nsend [USD 1] (source = $payer destination = @b)'
        assert document(server, uri, source, change=True) == []
        hover = request(server, 1, 'textDocument/hover', position(uri, 1, 24))
        assert has_signature(hover['contents']['value'], r'\$payer\s*:\s*account'), hover
        definition = request(server, 2, 'textDocument/definition', position(uri, 1, 24))
        assert definition['uri'] == uri and definition['range']['start']['line'] == 0
        symbols = request(server, 3, 'textDocument/documentSymbol', {'textDocument': {'uri': uri}})
        assert any(s['name'] == 'payer' and s['detail'] == 'account' and s['range']['start']['line'] == 0 for s in symbols)
        assert request(server, 4, 'textDocument/hover', position('file:///unknown.num', 0, 0)) is None
        source = 'vars { monetary $funds = balance(@alice, USD) }\nset_tx_meta("key", $funds)'
        assert document(server, uri, source, change=True) == []
        hover = request(server, 5, 'textDocument/hover', position(uri, 0, 27))
        assert has_signature(hover['contents']['value'], r'balance\s*\(\s*account\s*,\s*asset\s*\)\s*->\s*monetary', operation=True), hover
        hover = request(server, 6, 'textDocument/hover', position(uri, 1, 2))
        assert has_signature(hover['contents']['value'], r'set_tx_meta\s*\(\s*string\s*,\s*any\s*\)', operation=True), hover
        assert request(server, 7, 'textDocument/hover', position(uri, 0, 0)) is None
        source = 'send [USD 1] (source = $missing destination = @b)'
        document(server, uri, source, change=True)
        assert request(server, 8, 'textDocument/hover', position(uri, 0, 25)) is None
        assert request(server, 9, 'textDocument/definition', position(uri, 0, 25)) is None

        source = 'vars {\n account $first\n number $quantity\n account $last\n}\nsend [USD $quantity] (source = $last destination = $first)'
        assert not any(d['severity'] == 1 for d in document(server, uri, source, change=True))
        for number, variable, declaration_line in ((10, '$last', 3), (11, '$first', 1), (12, '$quantity', 2)):
            column = source.splitlines()[5].index(variable) + 1
            definition = request(server, number, 'textDocument/definition', position(uri, 5, column))
            assert definition['uri'] == uri and definition['range']['start']['line'] == declaration_line, definition
            hover = request(server, number + 100, 'textDocument/hover', position(uri, 5, column))
            typ = 'number' if variable == '$quantity' else 'account'
            assert has_signature(hover['contents']['value'], re.escape(variable) + r'\s*:\s*' + typ), hover
        symbols = request(server, 13, 'textDocument/documentSymbol', {'textDocument': {'uri': uri}})
        assert {(s['name'], s['detail'], s['range']['start']['line']) for s in symbols} == {
            ('first', 'account', 1), ('quantity', 'number', 2), ('last', 'account', 3)}
        assert len(symbols) == 3
        shifted = '\n\n' + source
        document(server, uri, shifted, change=True)
        definition = request(server, 14, 'textDocument/definition', position(uri, 7, shifted.splitlines()[7].index('$last') + 1))
        assert definition['range']['start']['line'] == 5, definition


def test_declaration_edit_resolves_reference(tmp_path):
    for index, source in enumerate(('send [USD 1] (source = $payer destination = @b)',
                                    'vars { account $payer = @alice }\nsend [USD $quantity] (source = $payer destination = @b)')):
      name, typ = ('payer', 'account') if index == 0 else ('quantity', 'number')
      uri = f'file:///edit{index}.num'
      with JsonProcess(['velqora', 'lsp'], framing='content-length') as server:
        diagnostics = document(server, uri, source)
        actions = request(server, 1, 'textDocument/codeAction', {'textDocument': {'uri': uri}, 'range': diagnostics[0]['range'], 'context': {'diagnostics': diagnostics}})
        def offset(pos):
            lines = source.splitlines(keepends=True)
            prefix = ''.join(lines[:pos['line']])
            line = lines[pos['line']] if pos['line'] < len(lines) else ''
            units = line.encode('utf-16-le')[:pos['character'] * 2]
            return len(prefix) + len(units.decode('utf-16-le'))
        path = tmp_path / f'edited{index}.num'
        inputs = write_json(tmp_path / 'inputs.json', {'variables': {name: 'carol' if typ == 'account' else '2'}, 'balances': [{'account': 'carol' if typ == 'account' else 'alice', 'asset': 'USD', 'amount': 3}]})
        found = False
        for number, action in enumerate(actions, 2):
            edits = action.get('edit', {}).get('changes', {}).get(uri, [])
            if not edits:
                continue
            replacements = [(offset(edit['range']['start']), offset(edit['range']['end']), edit['newText']) for edit in edits]
            updated = source
            for start, end, text in sorted(replacements, reverse=True):
                updated = updated[:start] + text + updated[end:]
            path.write_text(updated)
            result = run_command(['velqora', 'run', str(path), '--inputs', str(inputs), '-o', 'json'])
            if result.returncode != 0:
                continue
            if json.loads(result.stdout)['postings'] != [{'source': 'carol' if typ == 'account' else 'alice', 'destination': 'b', 'asset': 'USD', 'amount': 1 if typ == 'account' else 2}]:
                continue
            write_json(inputs, {'variables': {}, 'balances': [{'account': 'alice', 'asset': 'USD', 'amount': 3}, {'account': 'carol', 'asset': 'USD', 'amount': 3}]})
            missing = run_command(['velqora', 'run', str(path), '--inputs', str(inputs), '-o', 'json'])
            write_json(inputs, {'variables': {name: 'carol' if typ == 'account' else '2'}, 'balances': [{'account': 'carol' if typ == 'account' else 'alice', 'asset': 'USD', 'amount': 3}]})
            if missing.returncode == 0:
                continue
            # Inspect the public declaration map rather than matching edit text.
            probe = tmp_path / 'needed.go'
            probe.write_text('package main\nimport ("os"; "encoding/json"; "github.com/velqora/velqora")\nfunc main(){ b,e:=os.ReadFile(os.Args[1]);if e!=nil{panic(e)};json.NewEncoder(os.Stdout).Encode(velqora.Parse(string(b)).GetNeededVariables()) }')
            needed = run_command(['go', 'run', str(probe), str(path)], timeout=120)
            assert needed.returncode == 0, needed.stderr
            if json.loads(needed.stdout).get(name) != typ:
                continue
            diagnostics = document(server, uri, updated, change=True)
            if any(d['severity'] == 1 for d in diagnostics):
                continue
            symbols = request(server, number, 'textDocument/documentSymbol', {'textDocument': {'uri': uri}})
            if any(s['name'] == name and s['detail'] == typ for s in symbols):
                found = True
                break
        assert found, actions
