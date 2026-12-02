# feature: F09
"""Acceptance evidence for query, metadata, cost and search public APIs."""
import time
import pytest
from _helpers import HTTPPeer, PeerResponse, wait_for
from F01_helpers import ConfigServer, config_file, scrape_job, duration_seconds
from F03_helpers import StorageServer, send_storage, storage_series, exemplars_for
from F07_helpers import (expression_reply, expression_data, range_data, histogram_series,
                         histogram_value, assert_histogram, assert_annotation)
from F00_helpers import post_read, read_query, ordinary_rows
from F09_helpers import duration_failure, api_reply, search_reply, seed_query_data, rule_state, DelayedReadPeer, delayed_read_config, QueryAgentServer


@pytest.fixture
def access(tmp_path):
    with StorageServer(tmp_path, flags=('--enable-feature=query-cost,search-api,exemplar-storage',)) as server:
        end = int(time.time()) - 5
        labels = seed_query_data(server, end)
        yield server, end, labels


def test_f09_t01(access):
    s, end, labels = access
    assert expression_data(s, '7', at=end) == {'resultType': 'scalar', 'result': [end, 7.0]}
    assert expression_data(s, '"query text"', at=end) == {'resultType': 'string', 'result': [end, 'query text']}
    vector = expression_data(s, 'api_load', at=end)
    assert vector['resultType'] == 'vector'
    assert {tuple(sorted(r['metric'].items())): r['value'] for r in vector['result']} == {
        tuple(sorted(l.items())): [end, float(n + 60)] for n, l in enumerate(labels)}
    matrix = expression_data(s, 'api_load{zone="zeta"}[21s]', at=end)
    assert matrix == {'resultType': 'matrix', 'result': [{'metric': labels[0],
        'values': [[end - 20, 58.0], [end - 10, 59.0], [end, 60.0]]}]}
    for stop in [end + 20, end + 25]:
        rows = range_data(s, 'time()', start=end, end=stop, step=10)
        assert rows == [{'metric': {}, 'values': [[end, float(end)], [end+10, float(end+10)], [end+20, float(end+20)]]}]
    before = time.time()
    current = s.data('query', query='time()')
    after = time.time()
    assert current['resultType'] == 'scalar'
    assert before - 1 <= current['result'][0] <= after + 1
    assert abs(float(current['result'][1]) - current['result'][0]) < .001
    assert send_storage(s, histogram_series({'__name__': 'api_hist', 'zone': 'east'}, end*1000)).status == 204
    assert_histogram(histogram_value(s, 'api_hist', at=end), 6, 17, [(0,.5,1,2),(0,1,2,4)])
    hrows = s.data('query_range', query='api_hist', start=end, end=end+10, step=10)['result']
    assert hrows[0]['metric'] == {'__name__': 'api_hist', 'zone': 'east'}
    assert [p[0] for p in hrows[0]['histograms']] == [end, end+10]
    for _, h in hrows[0]['histograms']:
        assert float(h['count']) == 6 and float(h['sum']) == 17
        assert sorted(float(b[3]) for b in h['buckets']) == [2,4]


def test_f09_t02(access):
    s, end, _ = access
    base = dict(query='vector(1)', start=end, end=end+10, step=1)
    for change in [dict(start=end+11), dict(step=0), dict(step=-1), dict(query='"text"'),
                   dict(query='api_load[1m]'), dict(end=end+11001), dict(start='bad')]:
        api_reply(s, 'query_range', dict(base, **change), status=400, error='bad_data')
    rows = range_data(s, 'vector(1)', start=end, end=end+11000, step=1)
    assert len(rows[0]['values']) == 11001
    assert range_data(s, '1', start=end, end=end, step=1) == [{'metric': {}, 'values': [[end,1.0]]}]
    # Both operands have four same-scope series; a one-to-one match is impossible.
    api_reply(s, 'query', dict(query='api_load + on(scope) api_load', time=end), status=422, error='execution')


def test_f09_t03(access, tmp_path):
    s, end, _ = access
    flags = s.data('status/flags')
    assert duration_seconds(flags['query.timeout']) == 120
    for timeout in ['0s', '-1s', 'nonsense']:
        api_reply(s, 'query', dict(query='api_load', time=end, timeout=timeout), status=400, error='bad_data')
    assert len(expression_data(s, 'api_load', at=end, timeout='1s')['result']) == 4
    with DelayedReadPeer() as peer:
        with StorageServer(tmp_path/'deadlines', delayed_read_config(peer), flags=('--query.timeout=50ms',)) as timed:
            seed_query_data(timed,end)
            # Default ceiling and an oversized request both stop the same delayed
            # input; a lower request also expires. A sufficient ceiling works.
            for timeout in [None, '.01', '5s']:
                params = dict(query='sum(api_load)',time=end)
                if timeout is not None:
                    params['timeout'] = timeout
                duration_failure(timed,params)
        with StorageServer(tmp_path/'live', delayed_read_config(peer), flags=('--query.timeout=2s',)) as live:
            seed_query_data(live,end)
            assert float(live.data('query',query='sum(api_load)',time=end)['result'][0]['value'][1]) == 246
        assert peer.requests
    api_reply(s, 'query', dict(query='api_load + on(scope) api_load', time=end), status=422, error='execution')


def test_f09_t04(access, tmp_path):
    s, end, _ = access
    assert int(s.data('status/flags')['query.max-samples']) == 50000000
    for budget, fails in [(20, True), (1000, False)]:
        with StorageServer(tmp_path / str(budget), flags=(f'--query.max-samples={budget}',)) as limited:
            seed_query_data(limited, end)
            assert len(expression_data(limited, 'api_load', at=end)['result']) == 4
            # A materialized range result itself contains 240 float samples,
            # regardless of whether reductions are streamed or evaluated eagerly.
            params = dict(query='api_load[10m]', time=end)
            if fails:
                api_reply(limited, 'query', params, status=422, error='execution')
            else:
                rows = expression_data(limited, params['query'], at=end)['result']
                assert len(rows) == 4 and all(len(row['values']) == 60 for row in rows)
                assert sum(value for row in rows for _,value in row['values']) == 7680
                assert expression_data(limited,'sum(sum_over_time(api_load[10m]))',at=end)['result'][0]['value'][1] == 7680
                repeated = ' + '.join(['sum(api_load)'] * 10)
                assert expression_data(limited,repeated,at=end)['result'][0]['value'][1] == 2460


def test_f09_t05(access):
    s, end, labels = access
    for route, params in [('query', dict(time=end)), ('query_range', dict(start=end, end=end+10, step=10))]:
        for cap in [0, 2]:
            reply = api_reply(s, route, dict(params, query='api_load', limit=cap))
            rows = reply['data']['result']
            assert len(rows) == (4 if cap == 0 else 2)
            identities = [tuple(sorted(row['metric'].items())) for row in rows]
            assert len(set(identities)) == len(rows)
            for row in rows:
                assert row['metric'] in labels
                value = 60 + labels.index(row['metric'])
                if route == 'query':
                    assert len(row['value']) == 2 and isinstance(row['value'][1], str)
                    assert [row['value'][0], float(row['value'][1])] == [end, value]
                else:
                    assert [[t, float(v)] for t, v in row['values']] == [[end, value], [end+10, value]]
            if cap:
                assert_annotation(reply, 'warnings')
    for expr, kind, value in [('8','scalar','8'), ('"hello"','string','hello')]:
        reply = expression_reply(s, expr, at=end, limit=1)
        data = reply['data']
        assert data['resultType'] == kind and len(data['result']) == 2
        assert data['result'][0] == end and isinstance(data['result'][1], str)
        assert (float(data['result'][1]) == float(value) if kind == 'scalar' else data['result'][1] == value)
    assert send_storage(s, histogram_series({'__name__':'api_load','zone':'hist','scope':'query'}, end*1000)).status == 204
    for expr, annotation, expected in [('sum(api_load) or vector(9)', 'warnings', 9),
                                        ('min(api_load)', 'infos', 60)]:
        reply = expression_reply(s, expr, at=end)
        assert_annotation(reply, annotation)
        assert float(reply['data']['result'][0]['value'][1]) == expected


def test_f09_t06(access):
    s, end, labels = access
    params = [('match[]','api_load{zone="zeta"}'),('match[]','api_load{zone="Alpha"}'),
              ('start',end-30),('end',end)]
    rows = api_reply(s, 'series', params)['data']
    assert {tuple(sorted(r.items())) for r in rows} == {tuple(sorted(l.items())) for l in labels[:2]}
    assert api_reply(s, 'labels', params)['data'] == ['__name__','scope','zone']
    assert api_reply(s, 'label/zone/values', params)['data'] == ['Alpha','zeta']
    for route, expected in [('labels',['__name__']),('label/zone/values',['Alpha'])]:
        assert api_reply(s, route, params+[('limit',1)])['data'] == expected
    assert api_reply(s, 'series', [('match[]','api_load'),('start',end-100000),('end',end-90000)])['data'] == []


def test_f09_t07(access):
    s, end, _ = access
    for route, params in [('series', {}),('series', {'match[]':'{broken'}),
                          ('labels', {'match[]':'{broken'}),('label/zone/values',{'match[]':'{broken'}),
                          ('series',{'match[]':'api_load','start':'bad'}),
                          ('labels',{'end':'bad'}),('label/zone/values',{'start':'bad'})]:
        api_reply(s, route, params, status=400, error='bad_data')
    for route in ['series','labels','label/zone/values']:
        assert api_reply(s, route, {'match[]':'absent_metric'})['data'] == []


def test_f09_t08(access, tmp_path):
    s, end, _ = access
    series_labels = {'__name__':'trace_metric','route':'checkout'}
    assert send_storage(s, storage_series(series_labels, [(end*1000,3)],
                        exemplars=[(end*1000-1000, 2.5, {'trace_id':'trace-123','span':'span-7'})])).status == 204
    assert exemplars_for(s, 'trace_metric', end*1000-2000, end*1000) == {
        tuple(sorted(series_labels.items())): [(end*1000-1000,2.5,{'trace_id':'trace-123','span':'span-7'})]}
    assert exemplars_for(s, 'trace_metric{route="other"}', end*1000-2000, end*1000) == {}
    assert exemplars_for(s, 'trace_metric', end*1000+1, end*1000+1000) == {}
    body = '# HELP duration_seconds Request duration\n# TYPE duration_seconds gauge\n# UNIT duration_seconds seconds\nduration_seconds 7\n# EOF\n'
    with HTTPPeer(lambda r: PeerResponse(200,(('Content-Type','application/openmetrics-text; version=1.0.0; charset=utf-8'),),body.encode())) as peer:
        config = {'global': {'scrape_interval':'100ms'}, 'scrape_configs':[scrape_job('metadata',peer),scrape_job('other',peer)]}
        with ConfigServer(tmp_path / 'metadata', config) as meta:
            meta.expect_value('duration_seconds{job="metadata"}',7)
            meta.expect_value('duration_seconds{job="other"}',7)
            want = {'type':'gauge','help':'Request duration','unit':'seconds'}
            data = wait_for(lambda: meta.data('metadata',metric='duration_seconds'), bool)
            assert data == {'duration_seconds':[want]}
            all_rows = meta.data('targets/metadata',metric='duration_seconds')
            assert {r['target']['job'] for r in all_rows} == {'metadata','other'}
            rows = meta.data('targets/metadata',match_target='{job="metadata"}',metric='duration_seconds')
            assert len(rows) == 1 and rows[0]['target']['job'] == 'metadata'
            assert {k:rows[0][k] for k in want} == want
            assert meta.data('targets/metadata',match_target='{job="absent"}',metric='duration_seconds') == []
            assert meta.data('metadata',metric='unknown_metric') == {}


def test_f09_t09(tmp_path):
    end = int(time.time()) - 5
    # The result is one series, while its independent input ledger has four
    # series and 240 selected float samples. Each ceiling is isolated.
    for enabled, limits, fails in [(True, {'query_max_series':3}, True),
                                   (True, {'query_max_samples_read':239}, True),
                                   (True, {'query_max_series':4,'query_max_samples_read':240}, False),
                                   (True, {'query_max_series':0,'query_max_samples_read':0}, False),
                                   (False, {'query_max_series':1,'query_max_samples_read':1}, False)]:
        root = tmp_path / str(len(list(tmp_path.iterdir())))
        expr = f'sum(sum_over_time(api_load[10m] @ {end}))'
        rule = config_file(root / 'rules.json', {'groups':[{'name':'cost','interval':'100ms',
                    'rules':[{'record':'cost_record','expr':expr}]}]})
        config = {'global':limits, 'scrape_configs':[], 'rule_files':[str(rule)]}
        flags = ('--enable-feature=query-cost',) if enabled else ()
        with StorageServer(root, config, flags=flags) as s:
            seed_query_data(s,end)
            if fails:
                api_reply(s,'query',{'query':expr,'time':end},status=422,error='cost_limit')
                rule_state(s,'cost_record','err')
                assert s.vector('cost_record') == []
            else:
                assert float(s.data('query',query=expr,time=end)['result'][0]['value'][1]) == 7680
                rule_state(s,'cost_record','ok')
                s.expect_value('cost_record',7680)
            if enabled and not fails:
                for key, low, high in [('max_series',3,5),('max_samples_read',239,241)]:
                    api_reply(s,'query',dict(query=expr,time=end,**{key:low}),status=422,error='cost_limit')
                    if limits.get('query_max_series'):
                        api_reply(s,'query',dict(query=expr,time=end,**{key:high}),status=400,error='bad_data')
            if not enabled:
                assert float(s.data('query',query=expr,time=end,max_series=1,max_samples_read=1)['result'][0]['value'][1]) == 7680


def test_f09_t10(tmp_path):
    end = int(time.time()) - 5
    for index, duration, succeeds, enabled in [(0,'0s',False,True),(1,'2s',True,True),
                                                (2,'50ms',False,True),(3,'50ms',True,False)]:
        root = tmp_path / str(index)
        expr = f'sum(api_load @ {end})'
        rule = config_file(root/'rules.json', {'groups':[{'name':'duration','interval':'1s',
                    'rules':[{'record':'duration_record','expr':expr}]}]})
        with DelayedReadPeer() as peer:
            config = delayed_read_config(peer,query_max_duration=duration)
            config['rule_files'] = [str(rule)]
            flags = ('--enable-feature=query-cost','--query.timeout=50ms') if enabled else ('--query.timeout=2s',)
            with StorageServer(root, config, flags=flags) as s:
                seed_query_data(s,end)
                if succeeds:
                    assert float(s.data('query',query=expr)['result'][0]['value'][1]) == 246
                    rule_state(s,'duration_record','ok')
                    s.expect_value('duration_record',246)
                    if enabled:
                        api_reply(s,'query',dict(query=expr,max_query_duration='3s'),status=400,error='bad_data')
                        duration_failure(s,dict(query=expr,max_query_duration='20ms'))
                    else:
                        assert float(s.data('query',query=expr,max_query_duration='20ms')['result'][0]['value'][1]) == 246
                    assert float(s.data('query',query=expr,timeout='5s')['result'][0]['value'][1]) == 246
                else:
                    duration_failure(s,dict(query=expr,timeout='5s'))
                    rule_state(s,'duration_record','err')
                    # A local-only selector can observe the lack of publication
                    # without revisiting the deliberately delayed remote source.
                    config['remote_read'][0]['required_matchers'] = {'__name__':'api_load'}
                    config_file(s.config_path,config)
                    s.reload()
                    # Read stored samples directly, outside the PromQL duration
                    # ceiling whose expiry was just measured. This also observes
                    # historical samples rather than only the current value.
                    request = read_query(0, int(time.time() * 1000), [(0, '__name__', 'duration_record')])
                    assert ordinary_rows(post_read(s, [request])) == [[]]
            assert peer.requests


def test_f09_t11(access):
    s,end,_ = access
    estimate = s.data('query_cost',query='api_load',time=end)['estimate']
    assert estimate['seriesTouched'] == 4
    small = s.data('query_cost',query='api_load[2m]',time=end)['estimate']
    large = s.data('query_cost',query='api_load[5m]',time=end)['estimate']
    for est, selected in [(small,48),(large,120)]:
        assert est['seriesTouched'] == 4
        assert abs(est['samplesRead']-selected) <= 8
    assert large['samplesRead'] > small['samplesRead']
    ranged = s.data('query_range_cost',query='api_load',start=end-20,end=end,step=10)['estimate']
    assert ranged['seriesTouched'] == 4
    for route, params in [('query',{'time':end}),('query_range',{'start':end-20,'end':end,'step':10})]:
        data = api_reply(s,route,dict(query='api_load',cost='true',**params))['data']
        assert len(data['result']) == 4
        cost = data['cost']
        assert cost['estimated']['seriesTouched'] == 4
        assert cost['actual']['seriesTouched'] == 4
        assert cost['actual']['samplesRead'] == (4 if route == 'query' else 12)
        assert cost['actual']['peakSamples'] > 0


def test_f09_t12(access, tmp_path):
    s,end,_ = access
    for route, params in [('query_cost',{'time':end}),('query_range_cost',{'start':end-10,'end':end,'step':10})]:
        data = api_reply(s,route,dict(query='api_load',max_series=1,max_samples_read=1,**params))['data']
        assert set(data) == {'estimate'} and data['estimate']['seriesTouched'] == 4
        api_reply(s,route,dict(query='broken(',**params),status=400,error='bad_data')

    for params in [dict(query='api_load',start=end,end=end-1,step=1),
                   dict(query='api_load',start=end,end=end,step=0)]:
        api_reply(s,'query_range_cost',params,status=400,error='bad_data')
    api_reply(s,'query_cost',dict(query='api_load',time='invalid'),status=400,error='bad_data')
    with DelayedReadPeer() as peer:
        with StorageServer(tmp_path/'estimate-deadline',delayed_read_config(peer,query_max_series=1,query_max_samples_read=1),flags=('--enable-feature=query-cost',)) as delayed:
            seed_query_data(delayed,end)
            estimate = delayed.data('query_cost',query='api_load',time=end,timeout='2s')['estimate']
            assert estimate['seriesTouched'] == 4
            api_reply(delayed,'query',dict(query='api_load',time=end),status=422,error='cost_limit')
            for route, params, selector in [
                    ('query_cost', {'time':end}, 'api_load{scope="query"}'),
                    ('query_range_cost', {'start':end-10,'end':end,'step':10}, 'api_load{zone=~".+"}')]:
                request = dict(query=selector, **params)
                # FP-09.07: expiration must refuse the estimate, regardless of
                # whether estimation uses local indexes or remote I/O. One
                # nanosecond is an expiration fixture, not a speed requirement.
                assert api_reply(delayed,route,dict(request,timeout='2s'))['data']['estimate']['seriesTouched'] == 4
                api_reply(delayed,route,dict(request,timeout='0.000000001'),status=503,error='timeout')
                assert api_reply(delayed,route,dict(request,timeout='2s'))['data']['estimate']['seriesTouched'] == 4
            # The ordinary data query above contacts the remote source; cost
            # estimates need not follow that execution path.
            assert peer.requests
    with ConfigServer(tmp_path/'disabled',{'scrape_configs':[]}) as disabled:
        from _helpers import http_request
        assert http_request(disabled.url+'/api/v1/query_cost',params={'query':'vector(1)'}).status == 404
    with QueryAgentServer(tmp_path/'agent') as agent:
        api_reply(agent,'query_cost',dict(query='vector(1)'),status=422,error='execution')


def test_f09_t13(access):
    s,end,_ = access
    scope = [('match[]','api_load'),('sort_by','alpha')]
    def values(extra=()):
        rows, more, warnings = search_reply(s,'label_values',scope+[('label','zone')]+list(extra))
        assert not more and not warnings
        return [r['value'] for r in rows]
    assert values() == ['Alpha','a_b_c','abacus','zeta']
    assert values([('search[]','abc')]) == ['a_b_c','abacus']
    assert values([('search[]','ab'),('fuzz_alg','jarowinkler'),('fuzz_threshold',0)]) == ['abacus']
    assert values([('search[]','alp')]) == []
    assert values([('search[]','alp'),('case_sensitive','false')]) == ['Alpha']
    assert values([('search[]','zet'),('search[]','abc'),('search[]','abc')]) == ['a_b_c','abacus','zeta']
    assert values([('search[]','')]) == values()
    assert values([('sort_dir','dsc')]) == ['zeta','abacus','a_b_c','Alpha']
    assert values([('start',end),('end',end)]) == values()
    assert values([('start',end-100000),('end',end-90000)]) == []
    rows,more,warnings = search_reply(s,'metric_names',scope)
    assert [r['name'] for r in rows] == ['api_load'] and not more and not warnings
    rows,more,warnings = search_reply(s,'label_names',scope)
    assert [r['name'] for r in rows] == ['__name__','scope','zone'] and not more and not warnings
    assert send_storage(s,storage_series({'__name__':'api_extra','zone':'omega','extra_tag':'extra'},[(end*1000,1)])).status == 204
    union = [('match[]','api_load'),('match[]','api_extra'),('sort_by','alpha')]
    for route, extra, field, expected in [
        ('metric_names', [], 'name', ['api_extra','api_load']),
        ('label_names', [], 'name', ['__name__','extra_tag','scope','zone']),
        ('label_values', [('label','zone')], 'value', ['Alpha','a_b_c','abacus','omega','zeta'])]:
        rows,more,warnings = search_reply(s,route,union+extra)
        assert [r[field] for r in rows] == expected and not more and not warnings
    rows,_,_ = search_reply(s,'metric_names',[('match[]','missing_metric')])
    assert rows == []
    # Bound defaults are observed through the public validation boundary, not
    # assumptions about TSDB block overlap or private request timestamps.
    now = float(s.data('query',query='time()')['result'][1])
    for params in [[('end',now-3690)],[('start',now+90)]]:
        api_reply(s,'search/metric_names',scope+params,status=400,error='bad_data')
    for params in [[('end',now-3510)],[('start',now+90),('end',now+180)],
                   [('start',now-7200),('end',now-3690)]]:
        _,more,warnings = search_reply(s,'metric_names',scope+params)
        assert not more and not warnings


def test_f09_t14(access, tmp_path):
    s,end,_ = access
    scope = [('match[]','api_load'),('sort_by','alpha'),('label','zone')]
    for extra in [[('limit',0)],[('limit',-1)],[('limit',10001)],[('sort_by','invalid')],
                  [('sort_dir','invalid')],[('match[]','{bad')],[('start','bad')],
                  [('end','bad')],[('start',end+1),('end',end)]]:
        api_reply(s,'search/label_values',[(k,v) for k,v in scope if k not in dict(extra)]+extra,status=400,error='bad_data')
    api_reply(s,'search/label_values',{},status=400,error='bad_data')
    for term in ['', 'abc']:
        rows,more,_ = search_reply(s,'label_values',scope+[('search[]',term)]*32)
        assert len(rows) == (4 if not term else 2) and not more
        api_reply(s,'search/label_values',scope+[('search[]',term)]*33,status=400,error='bad_data')
    # More than both defaults: distinguish request default, operator default,
    # reduced default, and explicitly disabled operator ceiling.
    with StorageServer(tmp_path/'many',flags=('--enable-feature=search-api',)) as many:
        payload = [storage_series({'__name__':'many_values','key':f'v{i:05d}'},[(end*1000,i)]) for i in range(10001)]
        assert send_storage(many,*payload).status == 204
        params = [('label','key'),('match[]','many_values'),('sort_by','alpha')]
        rows,more,_ = search_reply(many,'label_values',params)
        assert [r['value'] for r in rows] == [f'v{i:05d}' for i in range(100)] and more
        rows,more,_ = search_reply(many,'label_values',params+[('limit',10000)])
        assert [r['value'] for r in rows] == [f'v{i:05d}' for i in range(10000)] and more
    for ceiling, expected, more in [(2,2,True),(0,4,False)]:
        with StorageServer(tmp_path/f'ceiling{ceiling}',flags=('--enable-feature=search-api',f'--web.search.max-limit={ceiling}')) as limited:
            seed_query_data(limited,end)
            params = [('label','zone'),('match[]','api_load'),('sort_by','alpha')]
            rows,has_more,_ = search_reply(limited,'label_values',params)
            assert [r['value'] for r in rows] == ['Alpha','a_b_c','abacus','zeta'][:expected] and has_more is more
            if ceiling:
                api_reply(limited,'search/label_values',params+[('limit',3)],status=400,error='bad_data')
            else:
                rows,has_more,_ = search_reply(limited,'label_values',params+[('limit',10001)])
                assert len(rows) == 4 and not has_more


def test_f09_t15(access, tmp_path):
    s,end,_ = access
    scope = [('match[]','api_load'),('sort_by','alpha')]
    for cap, expected, more in [(1,['api_load'],False)]:
        rows,has_more,warnings = search_reply(s,'metric_names',scope+[('limit',cap)])
        assert [r['name'] for r in rows] == expected and has_more is more and not warnings
    rows,more,warnings = search_reply(s,'label_values',scope+[('label','zone'),('limit',1)])
    assert [r['value'] for r in rows] == ['Alpha'] and more and not warnings
    with ConfigServer(tmp_path/'disabled',{'scrape_configs':[]}) as disabled:
        for route in ['metric_names','label_names','label_values']:
            api_reply(disabled,'search/'+route,{'label':'zone'},status=500,error='unavailable')
    # Remote Read participates but has no metadata-search capability. Local
    # results still arrive, accompanied by an explicit source warning.
    with HTTPPeer(lambda r: PeerResponse(500,(),b'unavailable')) as peer:
        config = {'scrape_configs':[], 'remote_read':[{'url':peer.url+'/read','read_recent':True}]}
        with StorageServer(tmp_path/'source',config,flags=('--enable-feature=search-api',)) as partial:
            seed_query_data(partial,end)
            rows,more,warnings = search_reply(partial,'label_values',scope+[('label','zone')])
            assert [r['value'] for r in rows] == ['Alpha','a_b_c','abacus','zeta']
            assert not more
            assert all(isinstance(w,str) and w for w in warnings)
