# feature: F19
"""Operator entry drivers and strict readers for its public output."""
import json
import re
import urllib.parse
from _helpers import run_command, PeerResponse
from F01_helpers import config_file


def operator(*args, input=None, status=0, timeout=40):
    result = run_command(['./velmoratool', *map(str, args)], input=input, timeout=timeout)
    assert result.returncode == status, (result.args, result.returncode, result.stdout_text(), result.stderr_text(), input)
    return result


def operator_failure(*args, input=None, status=1):
    result = operator(*args, input=input, status=status)
    assert result.stderr.strip(), result
    return result.stderr_text()


def metric_text(name, kind='gauge', labels='', value='1', help=True):
    return (f'# HELP {name} Measurement.\n' if help else '') + f'# TYPE {name} {kind}\n{name}{labels} {value}\n'


def lint_result(text, status=3):
    return operator('check', 'metrics', input=text, status=status).stderr_text()


def rule_case(expr='vector(7)', value=7, *, name='operator_case', labels='{}', at='0m'):
    return dict(name=name, promql_expr_test=[dict(expr=expr, eval_time=at,
                exp_samples=[dict(labels=labels, value=value)])])


def run_rule_cases(root, cases, *, status=0, flags=(), **settings):
    path = config_file(root / 'expectations.yml', dict(tests=cases, **settings))
    return operator('test', 'rules', *flags, path, status=status)


def api_response(result, kind=None, status=200):
    data = dict(resultType=kind, result=result) if kind else result
    return PeerResponse(status, (('Content-Type', 'application/json'),),
                        json.dumps(dict(status='success', data=data)).encode())


def request_params(request):
    query = urllib.parse.urlsplit(request.target).query
    if request.method == 'POST':
        query += '&' + request.body.decode()
    return urllib.parse.parse_qs(query)


def analyze_rows(output, classic_names):
    from F01_helpers import exposition_samples
    rows={}
    for line in output.splitlines():
        if not re.search(r'\((?:classic|native)\)',line):continue
        match=re.fullmatch(r'- (.+) \((classic|native)\): (\d+)/(\d+\.\d{3})/(\d+)(?:/(\d+))?',line)
        assert match,line
        series,kind,low,mean,high,total=match.groups()
        [(labels,_)] = exposition_samples(series+' 0')
        name=labels.pop('__name__')
        if kind=='classic':
            allowed={key:value for source,family in classic_names.items() for key,value in [(source,family),(family,family)]}
            assert name in allowed,name
            name=allowed[name]
        identity=(name,tuple(sorted(labels.items())),kind)
        assert identity not in rows,identity
        rows[identity]=(int(low),float(mean),int(high),int(total or high))
    return rows


def analyze_sections(output):
    sections={};current=None
    for line in output.splitlines():
        heading=re.fullmatch(r'(Classic|Native) histogram series \((\d+) in total\):',line)
        if heading:
            kind,count=heading.groups();assert kind not in sections,kind
            current={'count':int(count),'fields':{}};sections[kind]=current
        elif re.match(r'- (?:min populated|max populated|total):',line):
            assert current is not None,line
            match=re.fullmatch(r'- (min populated|max populated|total): (\d+)/(\d+\.\d{3})/(\d+)',line)
            assert match,line
            key,lo,mean,hi=match.groups();assert key not in current['fields'],line
            current['fields'][key]=(int(lo),float(mean),int(hi))
    assert all(set(v['fields'])=={'min populated','max populated','total'} for v in sections.values()),sections
    return sections


def range_selector(query):
    # Independently read the selector/duration shell, accepting equivalent
    # matcher order, whitespace and parentheses around the range expression.
    from F01_helpers import duration_seconds
    query=query.strip()
    while query.startswith('(') and query.endswith(')'):query=query[1:-1].strip()
    match=re.fullmatch(r'(.*?)\[\s*([^]]+?)\s*\]',query);assert match,query
    selector,duration=match.groups();selector=selector.strip()
    assert selector.startswith('{') and selector.endswith('}'),selector
    inside=selector[1:-1];pos=0;conditions=[]
    pattern=re.compile(r'\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*(=~|!~|!=|=)\s*("(?:[^"\\]|\\.)*")\s*(?:,|$)')
    for item in pattern.finditer(inside):
        assert item.start()==pos,selector
        conditions.append((item[1],item[2],json.loads(item[3])));pos=item.end()
    assert not inside[pos:].strip(),selector
    return sorted(conditions),duration_seconds(duration)


def histogram_history():
    # Two classic series: populated counts [1,2] and [2,3], distinct totals 3 and 4.
    rows = []
    for job, counts in [('a', [(0,0),(2,2),(2,3)]), ('b', [(1,1),(1,2),(2,3),(2,3)])]:
        for i, values in enumerate(counts):
            rows.append(dict(metric={'__name__':'latency_bucket', 'job':job, 'le':str(i+1)},
                             values=[[100,str(values[0])],[160,str(values[1])]]))
    for job, buckets in [('a', [[[0,'1','2','1']], [[0,'2','4','1'],[0,'4','8','2']]]),
                         ('b', [[[0,'1','2','1'],[0,'2','4','2']], [[0,'1','2','1'],[0,'2','4','1'],[0,'4','8','1']]])]:
        rows.append(dict(metric={'__name__':'native_latency','job':job}, histograms=[
            [t,dict(count=str(sum(int(bucket[3]) for bucket in b)),sum=str(total),buckets=b)]
            for t,b,total in zip((100,160),buckets, (1.5,15) if job=='a' else (7.5,10.5))]))
    return rows


def profile_measurements(payload):
    """Read pprof's sample types and values, accepting packed or unpacked integers."""
    from F00_helpers import fields, one, uints
    outer = fields(payload)
    strings = [s.decode() for s in outer[6]]
    types = [(strings[one(t, 1)], strings[one(t, 2)]) for t in outer.get(1, [])]
    samples = [tuple(v for item in fields(sample).get(2, [])
                     for v in (uints(item) if isinstance(item, bytes) else [item]))
               for sample in outer.get(2, [])]
    return types, samples
