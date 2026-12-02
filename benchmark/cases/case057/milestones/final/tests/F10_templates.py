# feature: F10
import datetime
from decimal import Decimal
import re
import time
from urllib.parse import parse_qs, urlsplit

from F01_helpers import duration_seconds
from F03_helpers import send_storage, storage_series
from F10_helpers import console_server, console_reply, console_tree, template_alert


def test_f10_t01(tmp_path):
    page = '''<result><arg>{{.Params.input}}</arg><site>{{$externalLabels.site}}</site>
    <yes>{{if eq .Params.input "ready"}}accepted{{else}}other{{end}}</yes>
    <no>{{if query "absent_console_series"}}present{{else}}empty{{end}}</no>
    {{$q := query "sort_desc(console_reading)"}}
    <first>{{value (first $q)}}</first><label>{{label "id" (first $q)}}</label>
    <rows>{{range sortByLabel "group" $q}}<row><id>{{label "id" .}}</id><v>{{value .}}</v></row>{{end}}</rows></result>'''
    rule = {'alert': 'TemplateData', 'expr': 'label_replace(vector(13), "owner", "ops", "", "")',
            'annotations': {'result': '{{$value}}|{{$labels.owner}}|{{$externalLabels.site}}|{{if gt $value 10.0}}high{{else}}low{{end}}|{{query "vector(6)" | first | value}}'}}
    with console_server(tmp_path, {'values.html': page}, rules=[rule]) as server:
        ts = int(time.time() * 1000)
        response = send_storage(server, *[storage_series(
            {'__name__': 'console_reading', 'id': ident, 'group': group}, [(ts, v)])
            for ident, group, v in [('nine', 'z', 9), ('seven', 'a', 7), ('four', 'a', 4)]])
        assert response.status == 204, response.text()
        root = console_tree(server, 'values.html', {'input': 'ready'})
        assert [root.findtext(k) for k in ['arg', 'site', 'yes', 'no', 'label']] == [
            'ready', 'west', 'accepted', 'empty', 'nine']
        assert float(root.findtext('first')) == 9
        assert [(r.findtext('id'), float(r.findtext('v'))) for r in root.findall('rows/row')] == [
            ('seven', 7), ('four', 4), ('nine', 9)]
        assert console_tree(server, 'values.html', {'input': 'wait'}).findtext('yes') == 'other'
        alert = template_alert(server, 'TemplateData')
        fields = alert['annotations']['result'].split('|')
        assert len(fields) == 5 and fields[1:4] == ['ops', 'west', 'high']
        assert float(fields[0]) == 13 and float(fields[4]) == 6
        assert alert['labels']['owner'] == 'ops'
        assert float(alert['value']) == 13


def test_f10_t02(tmp_path):
    broken = {'syntax': '{{if}}', 'query': '{{query "sum("}}',
              'range': '{{query "console_reading[5m]"}}'}
    from _helpers import wait_for
    from F07_helpers import expression_data
    rules = [{'alert': 'Broken_' + name, 'expr': 'vector(17)',
              'annotations': {'broken': text, 'good': 'value={{$value}}'}}
             for name, text in broken.items() if name != "syntax"]
    with console_server(tmp_path, dict(broken, good='<result>{{query "vector(17)" | first | value}}</result>'), rules=rules) as server:
        ingested_at = time.time()
        stamp = int(ingested_at * 1000) - 1000
        assert send_storage(server, storage_series({'__name__': 'console_reading'},
                                                   [(stamp, 31)])).status == 204
        # Establish real matrix content through the ordinary query entry before
        # asking either template consumer to reject that same expression.
        data = expression_data(server, 'console_reading[5m]', at=stamp/1000)
        assert data == {'resultType': 'matrix', 'result': [
            {'metric': {'__name__': 'console_reading'}, 'values': [[stamp/1000, 31]]}]}
        assert float(console_tree(server, 'good').text) == 17
        for name in broken:
            response = console_reply(server, name, status=500)
            assert response.body, name
            if name == 'syntax':
                continue  # Invalid alert syntax is refused at rule-file load, before evaluation.
            # The rule may have evaluated before ingestion. Wait for a fresh
            # evaluation so an earlier empty result cannot establish refusal.
            def rendered():
                rows = [r for g in server.data('rules')['groups'] for r in g['rules']
                        if r['name'] == 'Broken_' + name]
                assert len(rows) == 1
                return rows[0]
            wait_for(rendered, lambda r: datetime.datetime.fromisoformat(
                r['lastEvaluation'].replace('Z', '+00:00')).timestamp() > ingested_at,
                timeout=15)
            alert = template_alert(server, 'Broken_' + name)
            # Fixed field-level error marker; the diagnostic following it is free prose.
            error = alert['annotations']['broken']
            prefix = '<error expanding template: '
            assert error.startswith(prefix) and error.endswith('>'), alert
            assert error[len(prefix):-1].strip(), alert
            prefix, separator, value = alert['annotations']['good'].partition('=')
            assert prefix == 'value' and separator == '=' and float(value) == 17
            assert float(alert['value']) == 17
    # Syntax rejection happens while loading definitions, before alert rendering.
    invalid = console_server(tmp_path / 'invalid-alert', {}, rules=[{
        'alert': 'InvalidSyntax', 'expr': 'vector(17)',
        'annotations': {'broken': broken['syntax']}}])
    try:
        result = invalid.process.wait(timeout=10)
        assert result.returncode in (1, 2), result
        assert result.stderr.strip(), result
    finally:
        invalid.process.close()


def test_f10_t03(tmp_path):
    transforms = {
        'decimal': 'humanize 12000', 'small': 'humanize 0.002',
        'binary': 'humanize1024 2097152', 'elapsed': 'humanizeDuration 93784',
        'parsed': 'parseDuration "2h3m4s"', 'duration': 'toDuration 65',
        'percent': 'humanizePercentage 0.375', 'stamp': 'humanizeTimestamp 1700000000',
        'time': '(toTime 1700000000).Unix', 'upper': 'toUpper "MiXeD"',
        'lower': 'toLower "MiXeD"', 'title': 'title "green field"',
        'host': 'stripPort "node.example.net:9090"',
        'domain': 'stripDomain "node.example.net:9090"',
        'bare': 'stripDomain "node.example.net"', 'match': 'match "b[0-9]+" "a-b42-c"',
        'replace': 'reReplaceAll "b([0-9]+)" "n${1}" "a-b42-c-b7"',
        'escape': r'urlQueryEscape "sum(up{job=\"a b\"})+1&x=y"'}
    # FP-10.02 accepts caller-supplied arguments; a constant per helper must
    # not satisfy a transformation. Reuse this render with independent inputs.
    transforms.update({
        'decimal2': 'humanize 45000', 'small2': 'humanize 0.0007',
        'binary2': 'humanize1024 1536', 'percent2': 'humanizePercentage 0.125',
        'elapsed2': 'humanizeDuration 183845', 'parsed2': 'parseDuration "3m20s"',
        'duration2': 'toDuration 125', 'stamp2': 'humanizeTimestamp 1800000000',
        'time2': '(toTime 1800000000).Unix',
        'upper2': 'toUpper "Amber FoX"', 'lower2': 'toLower "Amber FoX"',
        'title2': 'title "silver moon"', 'host2': 'stripPort "other.net:7070"',
        'domain2': 'stripDomain "other.net:7070"', 'bare2': 'stripDomain "other.net"',
        'match2': 'match "b[0-9]+" "a-b-c"',
        'replace2': 'reReplaceAll "b([0-9]+)" "n${1}" "a-b3-d-b8"',
        'escape2': 'urlQueryEscape "a=b + c/d?x=1&y=two"'})
    page = '<result>' + ''.join('<'+k+'>{{'+v+'}}</'+k+'>' for k, v in transforms.items()) + '</result>'
    with console_server(tmp_path, {'format.html': page}) as server:
        root = console_tree(server, 'format.html')
        got = {k: root.findtext(k) for k in transforms}
        # The shell specifies a numeric coefficient and a unit prefix, not
        # the coefficient spelling or selected scale. Compare represented
        # quantities; these inputs must actually be scaled, not echoed.
        numeric = r'([+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)'
        si = {prefix: Decimal(1000)**power for prefix,power in
              [('y',-8),('z',-7),('a',-6),('f',-5),('p',-4),('n',-3),
               ('u',-2),('µ',-2),('μ',-2),('m',-1),('k',1),('M',2),('G',3),
               ('T',4),('P',5),('E',6),('Z',7),('Y',8)]}
        binary = {prefix: Decimal(1024)**power for power,prefix in
                  enumerate(['Ki','Mi','Gi','Ti','Pi','Ei','Zi','Yi'],1)}
        binary['ki'] = Decimal(1024)
        for key, units, expected in [('decimal',si,12000), ('small',si,.002),
                                     ('binary',binary,2097152), ('percent',{'%':Decimal('.01')},.375),
                                     ('decimal2',si,45000), ('small2',si,.0007),
                                     ('binary2',binary,1536), ('percent2',{'%':Decimal('.01')},.125)]:
            match = re.fullmatch(numeric + r'\s*([^\s]+)', got[key])
            assert match and match[2] in units, (key, got[key])
            assert Decimal(match[1]) * units[match[2]] == Decimal(str(expected))
        duration = re.fullmatch(r'(\d+)d\s+(\d+)h\s+(\d+)m\s+(\d+)s', got['elapsed'])
        assert duration, got
        assert tuple(map(int, duration.groups())) == (1, 2, 3, 4)
        assert duration_seconds(got['duration']) == 65
        assert float(got['parsed']) == 7384
        stamp = datetime.datetime.strptime(got['stamp'], '%Y-%m-%d %H:%M:%S %z UTC')
        assert stamp.timestamp() == 1700000000
        assert int(got['time']) == 1700000000
        for key, expected in {'upper': 'MIXED', 'lower': 'mixed', 'title': 'Green Field',
                              'host': 'node.example.net', 'domain': 'node:9090', 'bare': 'node',
                              'match': 'true', 'replace': 'a-n42-c-n7'}.items():
            assert got[key] == expected, (key, got)
        assert parse_qs('q=' + got['escape']) == {'q': ['sum(up{job="a b"})+1&x=y']}
        duration = re.fullmatch(r'(\d+)d\s+(\d+)h\s+(\d+)m\s+(\d+)s', got['elapsed2'])
        assert duration and tuple(map(int,duration.groups())) == (2,3,4,5)
        assert duration_seconds(got['duration2']) == 125 and float(got['parsed2']) == 200
        assert datetime.datetime.strptime(got['stamp2'], '%Y-%m-%d %H:%M:%S %z UTC').timestamp() == 1800000000
        assert int(got['time2']) == 1800000000
        for key,expected in {'upper2':'AMBER FOX','lower2':'amber fox','title2':'Silver Moon',
                             'host2':'other.net','domain2':'other:7070','bare2':'other',
                             'match2':'false','replace2':'a-n3-d-n8'}.items():
            assert got[key] == expected, (key,got)
        assert parse_qs('q=' + got['escape2']) == {'q':['a=b + c/d?x=1&y=two']}



def test_f10_t04(tmp_path):
    page = '''<result><path>{{.Path}}</path><single>{{.Params.single}}</single>
    <many>{{range .RawParams.item}}<v>{{.}}</v>{{end}}</many>
    <site>{{.ExternalLabels.site}}</site><url>{{externalURL}}</url><prefix>{{pathPrefix}}</prefix>
    <shared>{{template "badge" .Params.single}}</shared>
    <escaped>{{.Params.markup}}</escaped><trusted>{{safeHtml .Params.markup}}</trusted>
    <graph>{{graphLink .Params.expr}}</graph><table>{{tableLink .Params.expr}}</table></result>'''
    with console_server(tmp_path, {'nested/context.html': page},
                        libraries='{{define "badge"}}badge:{{.}}{{end}}') as server:
        expr = 'sum(up{job="a b"}) + 2'
        root = console_tree(server, 'nested/context.html', [
            ('single', 'solo'), ('item', 'alpha'), ('item', 'beta'), ('markup', '<b>A&amp;B</b>'), ('expr', expr)])
        assert root.findtext('path') == 'nested/context.html'
        assert root.findtext('single') == 'solo'
        assert [r.text for r in root.findall('many/v')] == ['alpha', 'beta']
        assert root.findtext('site') == 'west'
        assert root.findtext('url') == 'https://monitor.example.net/public'
        assert root.findtext('prefix') == '/public'
        assert root.findtext('shared') == 'badge:solo'
        assert root.findtext('escaped') == '<b>A&amp;B</b>'
        assert len(root.find('escaped')) == 0
        assert root.findtext('trusted/b') == 'A&B'
        for key, tab in [('graph', '0'), ('table', '1')]:
            link = urlsplit(root.findtext(key))
            assert link.path == '/graph'
            assert parse_qs(link.query) == {'g0.expr': [expr], 'g0.tab': [tab]}
        assert console_reply(server, 'missing.html', status=404).body
