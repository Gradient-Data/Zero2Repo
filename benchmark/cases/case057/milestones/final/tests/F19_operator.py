# feature: F19
import copy
import re
import json
import math
import pathlib
import tarfile
import time
import xml.etree.ElementTree as ET
from _helpers import HTTPPeer, PeerResponse, write_file, run_command
from F01_helpers import config_file, exposition_samples, protobuf_fields, duration_seconds
from F04_helpers import certificate_authority, signed_certificate, peer_context, basic_header, free_address
from F19_helpers import (operator, operator_failure, metric_text, lint_result, rule_case,
                         run_rule_cases, api_response, request_params, analyze_rows, histogram_history, profile_measurements, analyze_sections, range_selector)


def test_validation_definitions_and_required_inputs(tmp_path):
    for entry, valid, invalid in [('config', {}, {'global':{'scrape_interval':'nonsense'}}),
                                  ('rules', {'groups':[{'name':'g','rules':[{'record':'r','expr':'vector(2)'}]}]},
                                   {'groups':[{'name':'g','rules':[{'record':'r','expr':'('}]}]}),
                                  ('web-config', {'http_server_config':{'http2':True}}, {'unknown_field':1})]:
        path = config_file(tmp_path / (entry+'.yml'), valid)
        operator('check', entry, path)
        config_file(path, invalid)
        error = operator_failure('check', entry, path)
        assert str(path) in error
        path.unlink()
        assert str(path) in operator_failure('check', entry, path)


def test_syntax_only_and_referenced_files(tmp_path):
    missing = tmp_path/'missing.rules'
    config = config_file(tmp_path/'config.yml', {'rule_files':[str(missing)]})
    operator('check','config','--syntax-only',config)
    assert str(missing) in operator_failure('check','config',config)
    write_file(missing, 'groups: [invalid')
    operator('check','config','--syntax-only',config)
    operator_failure('check','config',config)
    discovery = tmp_path/'missing.json'
    config_file(config, {'scrape_configs':[{'job_name':'files','file_sd_configs':[{'files':[str(discovery)]}]}]})
    result = operator('check','config',config)
    assert 'WARNING:' in result.stdout_text() and str(discovery) in result.stdout_text()
    ca = tmp_path/'missing.pem'
    config_file(config, {'scrape_configs':[{'job_name':'tls','static_configs':[{'targets':['localhost:1']}], 'tls_config':{'cert_file':str(ca),'key_file':str(tmp_path/'missing.key')}}]})
    operator('check','config','--syntax-only',config)
    assert str(ca) in operator_failure('check','config',config)
    write_file(ca, 'certificate placeholder')
    assert str(tmp_path/'missing.key') in operator_failure('check','config',config)
    authority=certificate_authority(tmp_path,'authority')
    cert,key=signed_certificate(tmp_path,'client',authority)
    write_file(ca,cert.read_bytes())
    write_file(tmp_path/'missing.key',key.read_bytes())
    operator('check','config',config)
    for unpaired in [{'cert_file': str(ca)}, {'key_file': str(tmp_path/'missing.key')}]:
        config_file(config, {'scrape_configs': [{'job_name': 'tls',
                    'tls_config': unpaired}]})
        for flags in [(), ('--syntax-only',)]:
            operator_failure('check', 'config', *flags, config)


def test_metric_check_and_cardinality():
    valid = metric_text('load', labels='{zone="a"}') + 'load{zone="b"} 2\n' + metric_text('capacity')
    operator('check','metrics',input=valid)
    bad = metric_text('load', help=False)
    assert 'load' in lint_result(bad)
    assert 'error while linting:' in operator_failure('check','metrics',input='load{broken 3\n')
    result = operator('check','metrics','--extended',input=valid)
    rows = {line.split()[0]:line.split()[1:] for line in result.stdout_text().splitlines() if line.strip()}
    assert rows['Metric'] == ['Cardinality','Percentage']
    assert rows['load'] == ['2','66.67%'] and rows['capacity'] == ['1','33.33%']
    assert rows['Total'] == ['3','100%']
    operator('check','metrics','--extended','--lint=none',input=bad)
    operator_failure('check','metrics','--lint=none',input=valid)


def test_rule_and_interval_lint_policy(tmp_path):
    rules = config_file(tmp_path/'rules.yml', {'groups':[{'name':'g','rules':[
        {'record':'velmora_dup_identity_probe','expr':'vector(1)','labels':{'region':'west'}},
        {'record':'velmora_dup_identity_probe','expr':'vector(2)','labels':{'region':'west'}}]}]})
    config = config_file(tmp_path/'config.yml', {'rule_files':[str(rules)]})
    for entry, path in [('rules',rules),('config',config)]:
        result = operator('check',entry,path)
        assert 'velmora_dup_identity_probe' in result.stderr_text()
        operator_failure('check',entry,'--lint-fatal',path,status=3)
        operator('check',entry,'--lint=none','--lint-fatal',path)
    data = {'groups':[{'name':'g','rules':[{'record':'velmora_dup_identity_probe','expr':'vector(1)','labels':{'region':'west'}},
                                        {'record':'velmora_dup_identity_probe','expr':'vector(1)','labels':{'region':'east'}}]}]}
    config_file(rules,data)
    operator('check','rules','--lint-fatal',rules)
    # Group labels and per-rule overrides are compared by their effective identities.
    config_file(rules, {'groups':[
        {'name':'one','labels':{'region':'west'},'rules':[{'alert':'SameAlert','expr':'vector(1)'}]},
        {'name':'two','labels':{'region':'east'},'rules':[{'alert':'SameAlert','expr':'vector(2)','labels':{'region':'west'}}]}]})
    assert 'SameAlert' in operator_failure('check','rules','--lint-fatal',rules,status=3)
    for interval, status in [('59s',0),('60s',3),('61s',3)]:
        config_file(config, {'scrape_configs':[{'job_name':'slow','scrape_interval':interval}]})
        operator('check','--query.lookback-delta=1m','config','--lint=too-long-scrape-interval','--lint-fatal',config,status=status)


def test_service_discovery_selected_job(tmp_path):
    discovery = config_file(tmp_path/'targets.json', [{'targets':['localhost:1234','localhost:5678'],'labels':{'region':'east'}}])
    config = config_file(tmp_path/'config.yml', {'scrape_configs':[
        {'job_name':'other','static_configs':[{'targets':['localhost:9999']}]},
        {'job_name':'chosen','file_sd_configs':[{'files':[str(discovery)]}], 'relabel_configs':[
            {'source_labels':['__address__'],'regex':'localhost:5678','action':'drop'},
            {'target_label':'team','replacement':'ops'}]}]})
    result = operator('check','service-discovery','--timeout=200ms',config,'chosen')
    rows = json.loads(result.stdout)
    assert len(rows)==2
    by_address = {r['discoveredLabels']['__address__']:r for r in rows}
    kept = by_address['localhost:1234']
    assert kept['discoveredLabels']['region']=='east'
    assert kept['labels']['job']=='chosen' and kept['labels']['team']=='ops'
    assert not by_address['localhost:5678']['labels']
    assert 'absent' in operator_failure('check','service-discovery','--timeout=200ms',config,'absent')

    started=[None]
    def delayed(request):
        now=time.monotonic()
        if started[0] is None:started[0]=now
        groups=[] if now-started[0]<.9 else [{'targets':['localhost:9001'],'labels':{'region':'late'}}]
        return PeerResponse(200,(('Content-Type','application/json'),),json.dumps(groups).encode())
    with HTTPPeer(delayed) as peer:
        cfg=json.loads(config.read_text());cfg['scrape_configs'][1]['http_sd_configs']=[{'url':peer.url,'refresh_interval':'200ms'}]
        config_file(config,cfg)
        for duration,should in [('200ms',False),('3s',True)]:
            started[0]=None
            rows=json.loads(operator('check','service-discovery','--timeout='+duration,config,'chosen').stdout)
            assert started[0] is not None
            addresses={r['discoveredLabels']['__address__'] for r in rows}
            assert {'localhost:1234','localhost:5678'}<=addresses
            assert ('localhost:9001' in addresses) is should
            for row in rows:
                address=row['discoveredLabels']['__address__']
                if address=='localhost:5678':assert not row['labels']
                else:
                    assert row['labels']['job']=='chosen' and row['labels']['team']=='ops'
                    assert row['labels']['region']==('late' if address=='localhost:9001' else 'east')


def test_query_clients_authenticated_tls(tmp_path):
    ca = certificate_authority(tmp_path,'ca')
    identity = signed_certificate(tmp_path,'server',ca,server=True)
    auth = basic_header('operator','secret')
    def reply(req):
        assert {k.lower(): v for k, v in req.headers}['authorization']==auth
        route=req.target.split('?')[0]
        if route.endswith('/query_range'):
            return api_response([{'metric':{'zone':'east'},'values':[[100,'4'],[160,'9']]}],'matrix')
        if route.endswith('/query'):
            return api_response([{'metric':{'zone':'east'},'value':[160,'9']}],'vector')
        if route.endswith('/series'):
            return api_response([{'__name__':'temperature','zone':'east'}])
        return api_response(['east','west'])
    client=config_file(tmp_path/'client.yml',{'basic_auth':{'username':'operator','password':'secret'},'tls_config':{'ca_file':str(ca[0])}})
    with HTTPPeer(reply,ssl_context=peer_context(identity)) as peer:
        base=['query','--format=json','--http.config.file='+str(client)]
        result=operator(*base,'instant','--time=160',peer.url,'temperature + 2')
        rows = json.loads(result.stdout)
        assert len(rows) == 1 and rows[0]['metric'] == {'zone': 'east'}
        assert len(rows[0]['value']) == 2 and isinstance(rows[0]['value'][1], str)
        assert [rows[0]['value'][0], float(rows[0]['value'][1])] == [160, 9]
        assert request_params(peer.requests[-1])['query']==['temperature + 2']
        assert float(request_params(peer.requests[-1])['time'][0])==160
        result=operator(*base,'range','--start=100','--end=160','--step=30s',peer.url,'temperature')
        rows = json.loads(result.stdout)
        assert len(rows) == 1 and rows[0]['metric'] == {'zone': 'east'}
        assert [[t, float(v)] for t, v in rows[0]['values']] == [[100, 4], [160, 9]]
        params=request_params(peer.requests[-1]); assert params['query']==['temperature']
        assert len(params['step'])==1
        try:step=float(params['step'][0])
        except ValueError:step=duration_seconds(params['step'][0])
        assert step==30
        assert all(isinstance(v,str) for _,v in rows[0]['values'])
        assert float(params['start'][0])==100 and float(params['end'][0])==160
        for entry, tail, expected in [('series',[],[{'__name__':'temperature','zone':'east'}]),('labels',['zone'],['east','west'])]:
            result=operator(*base,entry,'--start=100','--end=160','--match=temperature{zone="east"}',peer.url,*tail)
            assert json.loads(result.stdout)==expected
            params=request_params(peer.requests[-1]); assert params['match[]']==['temperature{zone="east"}']
            assert float(params['start'][0])==100 and float(params['end'][0])==160


def test_query_and_operational_failures():
    state={'fail':False}
    def reply(req):
        if req.target.startswith('/-/'):
            return PeerResponse(503 if state['fail'] else 200,(),b'operational state')
        if state['fail']:
            return PeerResponse(422,(('Content-Type','application/json'),),b'{"status":"error","errorType":"execution","error":"peer failure"}')
        kind = 'matrix' if req.target.startswith('/api/v1/query_range') else 'vector' if req.target.startswith('/api/v1/query') else None
        return api_response([], kind)
    def queries(url):
        return [('instant', url, 'absent'),
                ('range', '--start=100', '--end=160', '--step=30s', url, 'absent'),
                ('series', '--match=absent', url),
                ('labels', '--match=absent', url, 'zone')]
    with HTTPPeer(reply) as peer:
        for args in queries(peer.url):
            assert json.loads(operator('query', '--format=json', *args).stdout) == []
        for entry in ['healthy','ready']:
            operator('check',entry,'--url='+peer.url)
        state['fail']=True
        for args in queries(peer.url):
            operator_failure('query', '--format=json', *args)
        for entry in ['healthy','ready']:
            operator_failure('check',entry,'--url='+peer.url)
    unreachable='http://'+free_address()
    for args in queries(unreachable):
        operator_failure('query', *args)
    for entry in ['healthy','ready']:
        operator_failure('check',entry,'--url='+unreachable)


def test_diagnostic_archives(tmp_path):
    # Debug commands write their fixed output path in cwd; use a child cwd only here.
    executable=str(pathlib.Path('./velmoratool').resolve())
    def debug(entry,url,status=0):
        import subprocess
        result=subprocess.run([executable,'debug',entry,url],cwd=tmp_path,capture_output=True,timeout=40)
        assert result.returncode==status,(result.stdout,result.stderr)
        if status: assert result.stderr
        return result
    # An independent pprof profile with a known measurement: string table ['', 'samples', 'count']; sample type indexes 1,2.
    profile=b'\x0a\x04\x08\x01\x10\x02\x12\x03\x12\x01\x25\x32\x00\x32\x07samples\x32\x05count'
    endpoints=dict(zip(['profile','block','goroutine','heap','mutex','threadcreate'],range(37,43)))
    def profiles(request):
        route=request.target.split('?')[0]
        if route=='/metrics':return PeerResponse(200,(),metric_text('diagnostic_marker',value='37').encode())
        name=route.removeprefix('/debug/pprof/')
        if name=='trace':return PeerResponse(200,(),b'trace-payload')
        if name in endpoints:return PeerResponse(200,(),profile.replace(b'\x25',bytes([endpoints[name]]),1))
        return PeerResponse(404)
    with HTTPPeer(profiles) as peer:
        debug('all',peer.url)
        with tarfile.open(tmp_path/'debug.tar.gz','r:gz') as archive:
            listed=[pathlib.PurePosixPath(n).name for n in archive.getnames()]
            assert all(listed.count(name)==1 for name in ['metrics.txt','cpu.pb','block.pb','goroutine.pb','heap.pb','mutex.pb','threadcreate.pb','trace.pb'])
            names={pathlib.PurePosixPath(n).name:n for n in archive.getnames()}
            assert {'metrics.txt','cpu.pb','block.pb','goroutine.pb','heap.pb','mutex.pb','threadcreate.pb','trace.pb'} <= names.keys()
            assert any(s[0]['__name__']=='diagnostic_marker' and s[1]==37 for s in exposition_samples(archive.extractfile(names['metrics.txt']).read().decode()))
            for name in ['cpu.pb','block.pb','goroutine.pb','heap.pb','mutex.pb','threadcreate.pb']:
                assert profile_measurements(archive.extractfile(names[name]).read())==([('samples','count')],[(endpoints['profile' if name=='cpu.pb' else name[:-3]],)])
            assert archive.extractfile(names['trace.pb']).read()==b'trace-payload'
    debug('metrics','http://'+free_address(),1)
    # A successful connection can still yield an incomplete body or a profile
    # that cannot be parsed. Both failures must reach the operator as failures.
    with HTTPPeer(lambda r: PeerResponse(200, (('Content-Length', '100'),), b'partial')) as truncated:
        debug('metrics', truncated.url, 1)
        assert truncated.requests
    with HTTPPeer(lambda r: PeerResponse(200, (),
            b'not-a-pprof-profile' if r.target != '/metrics' else metric_text('diagnostic_marker').encode())) as malformed:
        debug('all', malformed.url, 1)
        assert any(r.target.startswith('/debug/pprof/') for r in malformed.requests)


def test_rule_test_timelines(tmp_path):
    rules=config_file(tmp_path/'rules.yml',{'groups':[
        {'name':'source','rules':[{'record':'first','expr':'input * 2'}]},
        {'name':'dependent','rules':[{'record':'second','expr':'first + 1'}]}]})
    for start,epoch in [(None,0),('2024-01-01T00:00:00Z',1704067200)]:
        case=rule_case('second',7,labels='second',at='2m')
        if start: case['start_timestamp']=start
        case['interval']='1m'
        case['input_series']=[{'series':'input','values':'1 2 3'}, {'series':'gone','values':'4 stale'},
                              {'series':'missing','values':'8 _ _'},
                              {'series':'hist','values':'{{count:2 sum:6 buckets:[2]}}x2'}]
        case['promql_expr_test'] += [
            dict(expr='timestamp(input)',eval_time='2m',exp_samples=[dict(labels='{}',value=epoch+120)]),
            dict(expr='timestamp(second)',eval_time='1m30s',exp_samples=[dict(labels='{}',value=epoch+60)]),
            dict(expr='gone',eval_time='1m',exp_samples=[]),
            dict(expr='timestamp(missing)',eval_time='2m',exp_samples=[dict(labels='{}',value=epoch)]),
            dict(expr='histogram_sum(hist)',eval_time='2m',exp_samples=[dict(labels='{}',value=6)]),
            dict(expr='histogram_count(hist)',eval_time='2m',exp_samples=[dict(labels='{}',value=2)]),
            dict(expr='hist',eval_time='0m',exp_samples=[dict(labels='hist',histogram='{{count:2 sum:6 buckets:[2]}}')])]
        result = run_rule_cases(tmp_path,[case],rule_files=[str(rules)],group_eval_order=['source','dependent'])
        assert result.returncode == 0, (result.stdout_text(), result.stderr_text())
    # Explicit evaluation interval and ordered groups affect values at the intermediate evaluation.
    case=rule_case('second',7,labels='second',at='30s')
    case['interval']='15s'; case['input_series']=[dict(series='input',values='1 2 3')]
    result = run_rule_cases(tmp_path,[case],rule_files=[str(rules)],evaluation_interval='15s',group_eval_order=['source','dependent'])
    assert result.returncode == 0, (result.stdout_text(), result.stderr_text())


def test_rule_test_expectations_and_failures(tmp_path):
    rules=config_file(tmp_path/'alerts.yml',{'groups':[{'name':'g','rules':[{'alert':'High','expr':'value > 5','labels':{'severity':'page'},'annotations':{'summary':'threshold exceeded'}}]}]})
    case=rule_case('value',9,labels='value{site="east"}',at='1m')
    case['input_series']=[dict(series='value{site="east"}',values='9 9')]
    case['alert_rule_test']=[dict(eval_time='1m',alertname='High',exp_alerts=[dict(exp_labels={'site':'east','severity':'page'},exp_annotations={'summary':'threshold exceeded'})])]
    run_rule_cases(tmp_path,[case],rule_files=[str(rules)])
    bad=copy.deepcopy(case); bad['promql_expr_test'][0]['exp_samples'][0]['value']=10
    result=run_rule_cases(tmp_path,[bad],status=1,rule_files=[str(rules)])
    assert 'expr: "value"' in result.stderr_text()
    bad=copy.deepcopy(case); bad['alert_rule_test'][0]['exp_alerts']=[]
    assert 'operator_case' in run_rule_cases(tmp_path,[bad],status=1,rule_files=[str(rules)]).stderr_text()
    empty=dict(name='empty',promql_expr_test=[dict(expr='absent_series',eval_time='0m',exp_samples=[])])
    run_rule_cases(tmp_path,[empty])
    empty['promql_expr_test'][0]['expr']='vector(1)'
    assert 'expr: "vector(1)"' in run_rule_cases(tmp_path,[empty],status=1).stderr_text()
    invalid=rule_case('(',name='invalid_expression')
    assert 'expr: "("' in run_rule_cases(tmp_path,[invalid],status=1).stderr_text()


def test_rule_comparison_modes_and_alert_union(tmp_path):
    for expected in [math.nextafter(1,-math.inf), math.nextafter(1,math.inf)]:
        case=rule_case('vector(1)',expected)
        run_rule_cases(tmp_path,[case],status=1)
        run_rule_cases(tmp_path,[case],fuzzy_compare=True)
    case=rule_case('vector(1)',math.nextafter(math.nextafter(1,math.inf),math.inf))
    run_rule_cases(tmp_path,[case],fuzzy_compare=True,status=1)
    rules=config_file(tmp_path/'alerts.yml',{'groups':[{'name':'g','rules':[
        {'alert':'Shared','expr':'vector(1)','labels':{'source':'one'}},
        {'alert':'Shared','expr':'vector(2)','labels':{'source':'two'}}]}]})
    case=dict(name='union',alert_rule_test=[dict(eval_time='0m',alertname='Shared',exp_alerts=[dict(exp_labels={'source':s}) for s in ['one','two']])])
    run_rule_cases(tmp_path,[case],rule_files=[str(rules)])
    case['alert_rule_test'][0]['exp_alerts'].pop()
    assert 'union' in run_rule_cases(tmp_path,[case],status=1,rule_files=[str(rules)]).stderr_text()


def test_rule_selection_and_junit(tmp_path):
    cases=[rule_case(name='selected_pass'),rule_case(value=8,name='excluded_failure')]
    report=tmp_path/'report.xml'
    run_rule_cases(tmp_path,cases,flags=['--run=^selected_pass$','--junit='+str(report)])
    root=ET.parse(report).getroot(); entries=root.findall('.//testcase')
    assert {e.attrib['name'] for e in entries}=={'selected_pass'}
    assert all(e.find('failure') is None for e in entries)
    run_rule_cases(tmp_path,cases,status=1,flags=['--junit='+str(report)])
    entries=ET.parse(report).getroot().findall('.//testcase')
    assert {e.attrib['name'] for e in entries}=={'selected_pass','excluded_failure'}
    failed={e.attrib['name'] for e in entries if e.find('failure') is not None}
    assert failed=={'excluded_failure'}


def test_promql_format_and_recursive_matchers(tmp_path):
    inputs=[dict(series='load{site="east",keep="yes"}',values='2'),dict(series='load{site="west",keep="yes"}',values='7'),dict(series='load{site="east",keep="no"}',values='100')]
    expr='sum( load{keep="yes",site="east"} ) + sum(load{site="east",keep="yes"} * 2)'
    formatted=operator('--experimental','promql','format',expr).stdout_text().strip()
    case=rule_case(formatted,6); case['input_series']=inputs
    run_rule_cases(tmp_path,[case])
    for relation,value,expected in [('=','west',21),('!=','east',21),('=~','e.*',6),('!~','e.*',21)]:
        edited=operator('--experimental','promql','label-matchers','set','--type='+relation,expr,'site',value).stdout_text().strip()
        case=rule_case(edited,expected); case['input_series']=inputs
        run_rule_cases(tmp_path,[case])
    deleted=operator('--experimental','promql','label-matchers','delete',expr,'site').stdout_text().strip()
    case=rule_case(deleted,27); case['input_series']=inputs
    run_rule_cases(tmp_path,[case])
    for args in [('format','('),('label-matchers','set','(','site','east'),('label-matchers','delete','(','site')]:
        operator_failure('--experimental','promql',*args)


def test_metric_naming_and_declaration_lint():
    # Every failing specimen isolates a declaration/naming category; diagnostics name its metric.
    failures=[metric_text('no_help',help=False),metric_text('duplicate',labels='{site="east",rack="one"}')+'duplicate{site="east",rack="one"} 2\n',
              metric_text('mixedCase'),metric_text('labels',labels='{mixedCase="x"}'),metric_text('colon:name'),
              metric_text('requests','counter'),metric_text('temperature_total'),metric_text('ordinary_bucket'),
              metric_text('ordinary',labels='{le="1"}'),metric_text('ordinary_sum'),metric_text('ordinary_count'),
              metric_text('ordinary',labels='{quantile="0.5"}'),metric_text('ordinary_gauge'),metric_text('ordinary_counter_total','counter'),
              '# HELP ordinary_histogram H.\n# TYPE ordinary_histogram histogram\nordinary_histogram_bucket{le="+Inf"} 1\nordinary_histogram_sum 1\nordinary_histogram_count 1\n',
              '# HELP ordinary_summary H.\n# TYPE ordinary_summary summary\nordinary_summary{quantile="0.5"} 1\nordinary_summary_sum 1\nordinary_summary_count 1\n']
    for text in failures:
        name=next(l.split()[2] for l in text.splitlines() if l.startswith('# TYPE'))
        error=lint_result(text)
        assert any(line.startswith(name+' ') for line in error.splitlines())
    for text in [metric_text('requests_total','counter'),metric_text('raw_total','untyped'),
                 metric_text('raw_bucket','untyped'),metric_text('raw_sum','untyped'),metric_text('raw_count','untyped'),
                 metric_text('raw','untyped',labels='{le="1",quantile="0.5"}'),metric_text('gauge_first'),
                 metric_text('http_requests'),metric_text('ordinary_untyped','untyped'),
                 metric_text('counter_requests_total','counter'),metric_text('distinct',labels='{site="east"}')+'distinct{site="west"} 2\n',
                 metric_text('uppercase',labels='{UPPER="x"}')]:
        lint_result(text,status=0)
    histogram='# HELP duration_seconds Duration.\n# TYPE duration_seconds histogram\nduration_seconds_bucket{le="1"} 2\nduration_seconds_bucket{le="+Inf"} 3\nduration_seconds_sum 4\nduration_seconds_count 3\n'
    summary='# HELP size_bytes Size.\n# TYPE size_bytes summary\nsize_bytes{quantile="0.5"} 2\nsize_bytes_sum 4\nsize_bytes_count 3\n'
    lint_result(histogram,status=0); lint_result(summary,status=0)
    lint_result(histogram.replace('duration_seconds','histogram_seconds'),status=0)
    lint_result(summary.replace('size_bytes','summary_bytes'),status=0)


def test_metric_unit_lint():
    bases=['amperes','bytes','celsius','grams','joules','kelvin','meters','metres','seconds','volts']
    for unit in bases:
        lint_result(metric_text('measured_'+unit),status=0)
    replacements={'minutes':'seconds','hours':'seconds','days':'seconds','weeks':'seconds','kelvins':'kelvin',
                  'fahrenheit':'celsius','rankine':'celsius','inches':'meters','yards':'meters','miles':'meters',
                  'bits':'bytes','calories':'joules','pounds':'grams','ounces':'grams'}
    for unit,base in replacements.items():
        name='measured_'+unit
        error=lint_result(metric_text(name))
        lines = [line for line in error.splitlines() if line.split(maxsplit=1)[0] == name]
        assert lines and base in lines[0].split(maxsplit=1)[1]
    for prefix in ['pico','nano','micro','milli','centi','deci','deca','hecto','kilo','kibi','mega','mebi','giga','gibi','tera','tebi','peta','pebi']:
        name='measured_'+prefix+'bytes'
        error=lint_result(metric_text(name)); assert name in error and 'bytes' in error
    for unit in ['s','ms','us','ns','sec','b','kb','mb','gb','tb','pb','m','h','d']:
        for spelling in [unit,unit.upper()]:
            name='measured_'+spelling
            assert name in lint_result(metric_text(name))
        lint_result(metric_text(unit+'_measure'),status=0)
    lint_result(metric_text('measured_seconds_minutes'),status=0)
    assert 'measured_minutes_seconds' in lint_result(metric_text('measured_minutes_seconds'))
    lint_result(metric_text('measured_secondsish'),status=0)


def test_histogram_per_series_analysis():
    history=histogram_history()
    selector='{__name__=~"latency_bucket|native_latency|lonely_bucket|lonely"}'
    history.append(dict(metric={'__name__':'lonely_bucket','le':'1'},values=[[100,'1']]))
    # One-sample series must be omitted, with other series proving the live analysis path.
    history.append(dict(metric={'__name__':'lonely','job':'single'},histograms=[[100,dict(count='1',sum='1.5',buckets=[[0,'1','2','1']])]]))
    with HTTPPeer(lambda r: api_response(history,'matrix')) as peer:
        for duration,seconds in [(None,3600),('2m',120)]:
            flags=[] if duration is None else ['--duration='+duration]
            result=operator('query','analyze','--server='+peer.url,'--type=histogram','--time=160','--match='+selector,*flags)
            params=request_params(peer.requests[-1])
            [query]=params['query']
            assert range_selector(query)==([('__name__','=~',selector.split('\"')[1])],seconds)
            assert float(params['time'][0])==160
            rows=analyze_rows(result.stdout_text(),{'latency_bucket':'latency'} if duration is None else {'service_bucket':'service'})
            expected={('latency',(('job','a'),),'classic'):(1,1.5,2,3),
                          ('latency',(('job','b'),),'classic'):(2,2.5,3,4),
                          ('native_latency',(('job','a'),),'native'):(1,1.5,2,3),
                          ('native_latency',(('job','b'),),'native'):(2,2.5,3,3)}
            if duration is not None:
                expected={('service',(('job','blue'),),'classic'):(1,2,3,4),
                          ('service',(('job','green'),),'classic'):(3,3.5,4,5),
                          ('native_service',(('job','blue'),),'native'):(1,2,3,4),
                          ('native_service',(('job','green'),),'native'):(3,3,3,4)}
            assert rows==expected
            if duration is None:
                for row in history:
                    labels=row['metric']
                    if labels['__name__']=='latency_bucket':labels['__name__']='service_bucket'
                    if labels['__name__']=='native_latency':
                        labels['__name__']='native_service'
                        h=row['histograms'][1 if labels['job']=='a' else 0][1]
                        h['buckets'].append([0,'8','16','1' if labels['job']=='a' else '2'])
                        h['count']=str(int(h['count'])+(1 if labels['job']=='a' else 2))
                    if labels.get('job') in ('a','b'):labels['job']={'a':'blue','b':'green'}[labels['job']]
                for job,values,bound in [('blue',(2,4),'4'),('green',(3,5),'5')]:
                    history.append(dict(metric={'__name__':'service_bucket','job':job,'le':bound},values=[[100,str(values[0])],[160,str(values[1])]]))
                selector='{__name__=~"service_bucket|native_service|lonely_bucket|lonely"}'

        history[1]['values'][1][0]=161
        operator_failure('query','analyze','--server='+peer.url,'--type=histogram','--time=200','--match='+selector)


def test_histogram_cross_series_statistics():
    with HTTPPeer(lambda r: api_response(histogram_history(),'matrix')) as peer:
        output=operator('query','analyze','--server='+peer.url,'--type=histogram','--time=160',
                        '--match={__name__=~"latency_bucket|native_latency"}').stdout_text()
    assert analyze_sections(output)=={
        'Classic':{'count':2,'fields':{'min populated':(1,1.5,2),'max populated':(2,2.5,3),'total':(3,3.5,4)}},
        'Native':{'count':2,'fields':{'min populated':(1,1.5,2),'max populated':(2,2.5,3),'total':(3,3,3)}}}


def test_metric_exposition_push(tmp_path):
    from F00_remote_helpers import acknowledge
    from F00_helpers import decoded_write
    a=write_file(tmp_path/'first.txt','push_work{job="origin",zone="east"} 12.5 1600000000123\npush_fresh{part="zero"} -3 0\n')
    b=write_file(tmp_path/'second.txt','push_work{zone="west"} 29 1600000000456\npush_fresh{part="omitted"} 7\n')
    def ledger(requests):
        result={}
        for req in requests:
            for row in decoded_write(req)[1]:
                labels=dict(row['labels'])
                assert isinstance(labels.get('job'),str) and labels['job']
                labels.pop('job')
                result.setdefault(tuple(sorted(labels.items())),set()).update(row['samples'])
        return {key:sorted(points) for key,points in result.items()}
    state=[204]
    def response(req):
        if req.target!='/api/v1/write':return PeerResponse(404)
        return acknowledge(req) if state[0]==204 else PeerResponse(state[0])
    with HTTPPeer(response) as peer:
        before=int(time.time()*1000)
        operator('push','metrics',peer.url,a,b)
        after=int(time.time()*1000)
        got=ledger(peer.requests)
        expected={tuple(sorted(labels.items())):points for labels,points in [
            ({'__name__':'push_work','exported_job':'origin','zone':'east'},[(1600000000123,12.5)]),
            ({'__name__':'push_work','zone':'west'},[(1600000000456,29)])]}
        assert {k:v for k,v in got.items() if dict(k)['__name__']=='push_work'}==expected
        for part,value in [('zero',-3),('omitted',7)]:
            points=got[(('__name__','push_fresh'),('part',part))]
            assert len(points)==1 and points[0][1]==value and before<=points[0][0]<=after
        assert len(got)==4
        previous=len(peer.requests);before=int(time.time()*1000)
        operator('push','metrics',peer.url,input='push_stdin{side="left"} 43\n')
        after=int(time.time()*1000)
        assert set(ledger(peer.requests[previous:]))=={(('__name__','push_stdin'),('side','left'))}
        [(stamp,value)]=ledger(peer.requests[previous:])[(('__name__','push_stdin'),('side','left'))]
        assert value==43 and before<=stamp<=after
        operator_failure('push','metrics',peer.url,input='broken{invalid 3\n')
        state[0]=400;previous=len(peer.requests)
        operator_failure('push','metrics',peer.url,input='refused_push 53\n')
        assert len(peer.requests)>previous
        assert any(row['labels'].get('__name__')=='refused_push' for req in peer.requests[previous:] for row in decoded_write(req)[1])
