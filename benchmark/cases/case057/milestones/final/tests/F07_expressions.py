# feature: F07
import math
import struct
import time

import pytest

from F03_helpers import StorageServer, send_storage, storage_series
from F07_helpers import (expression_reply, expression_data, expression_values,
                         expected_values, query_failure, range_data,
                         histogram_row, histogram_value, assert_histogram,
                         assert_annotation)

from F00_helpers import post_write, V2


@pytest.fixture(scope='module')
def expressions(tmp_path_factory):
    base = int(time.time() // 60) * 60 - 1200
    with StorageServer(tmp_path_factory.mktemp('expressions'),
                       config={'global': {'evaluation_interval': '17s'}, 'scrape_configs': []},
                       flags=('--web.remote-write-receiver.accepted-protobuf-messages=' + V2,)) as server:
        rows = []
        def series(name, value, **labels):
            rows.append((dict(__name__=name, **labels), [((base + 600)*1000, value)], (), ()))
        for ident, zone, value in [('a', 'east', 2), ('b', 'east', 6), ('c', 'west', 10), ('d', 'west', 14)]:
            series('q', value, id=ident, zone=zone)
        series('q', 20, id='e')
        for name, entries in {
            'left': [('a', 8), ('b', 3), ('missing', 99)],
            'right': [('a', 2), ('b', 5), ('extra', 7)],
        }.items():
            for ident, value in entries:
                series(name, value, id=ident)
        for ident, value in [('a', 2), ('b', 4)]:
            series('many', value, key='k', id=ident)
        series('single', 10, key='k', region='r')
        series('other', 5, key='k', region='s')
        rows.append(({'__name__': 'clock'}, [((base+i)*1000, i) for i in range(0, 901, 10)], (), ()))
        rows.append(({'__name__': 'aged'}, [(base*1000, 11)], (), ()))
        stale = struct.unpack('<d', struct.pack('<Q', 0x7ff0000000000002))[0]
        rows.append(({'__name__': 'ended'}, [(base*1000, 7), ((base+60)*1000, stale)], (), ()))
        htime = (base+600)*1000
        for name, labels, settings in [
            ('h', {'key':'k'}, {}),
            ('h2', {'key':'k'}, {'positive':(4, 6), 'total':29}),
            ('fine', {'key':'k'}, {'schema':1, 'positive':(1, 2, 3), 'total':11}),
            ('custom', {'key':'k'}, {'schema':-53, 'positive':(0, 4, 6), 'bounds':(0, 2, 4), 'total':22}),
            ('custom2', {'key':'k'}, {'schema':-53, 'positive':(0, 2, 2, 4), 'bounds':(0, 1, 2, 4), 'total':18}),
            ('hp', {}, {'positive':(10,), 'zero':2, 'width':.5, 'total':8.1}),
            ('hn', {}, {'positive':(), 'negative':(10,), 'zero':2, 'width':.5, 'total':-8.1}),
            ('hz', {}, {'positive':(), 'zero':4, 'width':.5, 'total':.125}),
            ('mixed', {'kind':'hist'}, {}),
        ]:
            rows.append(histogram_row(dict(__name__=name, **labels), htime, **settings))
        series('mixed', 5, kind='float')
        series('threshold', 1.5, key='k')
        # A decreasing counter history makes downstream reset handling visible.
        for second, populations, total in [(590, (4,8), 30), (600, (2,4), 17)]:
            rows.append(histogram_row({'__name__':'counterh'}, (base+second)*1000,
                                         positive=populations, total=total))
        response = post_write(server, rows, V2)
        assert response.status == 204, response.text()
        yield server, base


def test_f07_t01(expressions):
    s, b = expressions
    for expression, kind, value in [('12.5', 'scalar', 12.5), ('"greetings"', 'string', 'greetings')]:
        d = expression_data(s, expression, at=b+600)
        assert d['resultType'] == kind and d['result'] == [b+600, value], d
    ev = lambda expr: expression_values(s, expr, at=b+600)
    assert ev('q{zone="east",id!="b"}') == expected_values(({'__name__':'q','id':'a','zone':'east'}, 2))
    assert ev('q{zone=~"east|west",id!~"a|c"}') == expected_values(
        ({'__name__':'q','id':'b','zone':'east'},6), ({'__name__':'q','id':'d','zone':'west'},14))
    assert ev('q{zone=~"ast"}') == {}
    for selector in ['q{zone=""}', 'q{zone=~""}', 'q{zone!~".+"}']:
        assert ev(selector) == expected_values(({'__name__':'q','id':'e'},20))
    assert ev('q{zone!=""}') == ev('q{zone=~"east|west"}')
    assert ev('{__name__="left",id="a"}') == expected_values(({'__name__':'left','id':'a'},8))
    d = expression_data(s, 'clock[21s]', at=b+600)
    assert d == {'resultType':'matrix', 'result':[{'metric':{'__name__':'clock'},
        'values':[[b+580,580],[b+590,590],[b+600,600]]}]}


def test_f07_t02(expressions, tmp_path):
    s, b = expressions
    assert expression_data(s, 'vector(3)', at=b+600)['result'][0]['value'][1] == 3
    for expr in ['{zone=~".*"}', '{zone=""}', 'q +', 'imaginary(q)',
                 'q{zone=~"["}', '"text" + 1', 'q + clock[1m]', 'sum("text")']:
        query_failure(s, expr, at=b+600)
    # The same populated selector must be refused by default and meaningfully
    # sampled after enablement. No particular subset or sampling order is fixed.
    query_failure(s, 'limitk(2,q)', at=b+600)
    points = [(dict(__name__='experimental_input', id=str(i)), i * 3 + .5)
              for i in range(7)]
    with StorageServer(tmp_path, flags=('--enable-feature=promql-experimental-functions',)) as enabled:
        assert send_storage(enabled, *(storage_series(labels, [((b+600)*1000, value)])
                                      for labels, value in points)).status == 204
        expected = expected_values(*points)
        assert expression_values(enabled, 'experimental_input', at=b+600) == expected
        for count in (2, 5, 9):
            selected = expression_values(enabled, f'limitk({count},experimental_input)', at=b+600)
            assert len(selected) == min(count, len(points)), selected
            assert all(key in expected and value == expected[key]
                       for key, value in selected.items()), selected


def test_f07_t03(expressions):
    s, b = expressions
    assert expression_values(s, 'clock', at=b+605) == expected_values(({'__name__':'clock'},600))
    assert expression_values(s, 'aged', at=b+299) == expected_values(({'__name__':'aged'},11))
    assert expression_values(s, 'aged', at=b+301) == {}
    assert expression_values(s, 'aged', at=b+301, lookback_delta='400s') == expected_values(({'__name__':'aged'},11))
    assert expression_values(s, 'aged', at=b+30, lookback_delta='20s') == {}
    assert expression_values(s, 'ended', at=b+59) == expected_values(({'__name__':'ended'},7))
    assert expression_values(s, 'ended', at=b+60) == {}
    d = expression_data(s, 'ended[2m]', at=b+90)
    assert d['result'] == [{'metric':{'__name__':'ended'}, 'values':[[b,7]]}]
    d = expression_data(s, 'clock[20s]', at=b+600)
    assert d['result'][0]['values'] == [[b+590,590],[b+600,600]]
    rows = range_data(s, 'clock', start=b+601, end=b+621, step=10)
    assert rows == [{'metric':{'__name__':'clock'}, 'values':[[b+601,600],[b+611,610],[b+621,620]]}]


def test_f07_t04(expressions):
    s, b = expressions
    for expr, want in [('clock offset 20s',580), ('clock offset -20s',620),
                       (f'clock @ {b+500}',500), (f'clock @ {b+500} offset 20s',480),
                       (f'clock offset -20s @ {b+500}',520)]:
        assert expression_values(s, expr, at=b+600) == expected_values(({'__name__':'clock'},want))
    for suffix, want in [('@ start()',600), ('@ end()',640), ('@ end() offset 20s',620)]:
        rows = range_data(s, 'clock '+suffix, start=b+600, end=b+640, step=20)
        assert rows == [{'metric':{'__name__':'clock'}, 'values':[[b+t,want] for t in (600,620,640)]}]


def test_f07_t05(expressions):
    s, b = expressions
    for resolution, explicit in [(13, '13s'), (17, '')]:
        end = b+607
        while any((end-51) % r == 0 for r in (13,17)):
            end += 1
        d = expression_data(s, f'vector(time())[51s:{explicit}]', at=end)
        instants = list(range(((end-51)//resolution+1)*resolution, end+1, resolution))
        assert d['resultType'] == 'matrix'
        assert d['result'] == [{'metric':{}, 'values':[[t,t] for t in instants]}]
        rows = range_data(s, f'max_over_time(vector(time())[51s:{explicit}])', start=end, end=end+40, step=20)
        assert rows == [{'metric':{}, 'values':[[t,t//resolution*resolution] for t in range(end,end+41,20)]}]


def test_f07_t06(expressions, tmp_path):
    s, b = expressions
    for duration in ['10s+10s', '30s-10s', '5s*4', '40s/2', '50s%30s', '2s^2*5']:
        d = expression_data(s, f'clock[{duration}]', at=b+600)
        assert d['result'][0]['values'] == [[b+590,590],[b+600,600]], (duration,d)
    for duration, window in [('min_of(20s,30s)',20), ('max_of(10s,30s)',30), ('step()',20), ('range()',40)]:
        rows = range_data(s, f'count_over_time(clock[{duration}])', start=b+600,end=b+640,step=20)
        assert rows == [{'metric':{},'values':[[b+t,window//10] for t in (600,620,640)]}], (duration,rows)
    with StorageServer(tmp_path, flags=('--enable-feature=promql-experimental-functions',)) as enabled:
        r = send_storage(enabled, storage_series({'__name__':'clock'}, [((b+i)*1000,i) for i in range(540,641,10)]))
        assert r.status == 204, r.text()
        for duration, window in [('min_of(20s,30s)',20), ('max_of(10s,30s)',30), ('step()',20), ('range()',40)]:
            rows = range_data(enabled, f'count_over_time(clock[{duration}])', start=b+600,end=b+640,step=20)
            assert rows == [{'metric':{},'values':[[b+t,window//10] for t in (600,620,640)]}], (duration,rows)


def test_f07_t07(expressions):
    s, b = expressions
    # Python floats implement binary64; exact representable results are exact
    # checks. atan2 alone permits a small libm rounding difference.
    cases = {'-7':-7, '8+3':11, '8-3':5, '8*3':24, '8/3':8/3, '8%3':2,
             '2^3^2':512, '2+3*4^2':50, '(2+3)*4^2':80, '20/2*5':50,
             '20-3-2':15, '0.1+0.2':0.1+0.2, '9007199254740992+1':float(2**53),
             '1/0':math.inf, '-1/0':-math.inf, '0/0':math.nan,
             'Inf + -Inf':math.nan, 'NaN * 4':math.nan, 'Inf * -2':-math.inf, '1 atan2 -1':math.atan2(1,-1)}
    for expr, want in cases.items():
        d = expression_data(s, expr, at=b+600)
        assert d['resultType'] == 'scalar'
        got = float(d['result'][1])
        assert (math.isnan(got) if math.isnan(want) else
                math.isclose(got,want,rel_tol=1e-14) if 'atan2' in expr else got == want), (expr,got,want)
    for expr, want in [('left{id="a"}+2',10), ('2+left{id="a"}',10),
                       ('left{id="a"}*2',16), ('2*left{id="a"}',16),
                       ('left{ id="a"} - 2',6), ('2-left{id="a"}',-6),
                       ('left{id="a"}/2',4), ('2/left{id="a"}',.25),
                       ('left{id="a"}^2',64), ('2^left{id="a"}',256),
                       ('left{id="a"}%3',2), ('3%left{id="a"}',3),
                       ('left{id="a"} atan2 2',math.atan2(8,2)),
                       ('2 atan2 left{id="a"}',math.atan2(2,8)),
                       ('-left{id="a"}',-8)]:
        values = expression_values(s, expr, at=b+600)
        labels = {'id':'a'}
        expected = expected_values((labels,want))
        assert values == (pytest.approx(expected, rel=1e-14, abs=0) if 'atan2' in expr else expected), (expr,values)
    assert expression_values(s, 'left / right', at=b+600) == expected_values(({'id':'a'},4),({'id':'b'},.6))


def test_f07_t08(expressions):
    s, b = expressions
    ev = lambda e: expression_values(s,e,at=b+600)
    assert ev('left + right') == expected_values(({'id':'a'},10),({'id':'b'},8))
    assert ev('many + single') == {}
    assert ev('many + ignoring(id,region) group_left(region) single') == expected_values(
        ({'key':'k','id':'a','region':'r'},12), ({'key':'k','id':'b','region':'r'},14))
    assert ev('many + on(key) group_left(region) single') == expected_values(
        ({'key':'k','id':'a','region':'r'},12), ({'key':'k','id':'b','region':'r'},14))
    assert ev('single - on(key) group_right(region) many') == expected_values(
        ({'key':'k','id':'a','region':'r'},8), ({'key':'k','id':'b','region':'r'},6))
    assert ev('single + on(key) other') == expected_values(({'key':'k'},15))
    assert ev('single + ignoring(region) other') == expected_values(({'key':'k'},15))


def test_f07_t09(expressions):
    s, b = expressions
    assert expression_values(s,'many * on(key) group_left many{id="a"}',at=b+600) == expected_values(
        ({'key':'k','id':'a'},4), ({'key':'k','id':'b'},8))
    for expr in ['many + on(key) many', 'single + on(key) group_left many',
                 'many + on(key) group_right single',
                 'many + on(key) group_left(id) single']:
        query_failure(s,expr,at=b+600,execution=True)


def test_f07_t10(expressions):
    s, b = expressions
    ev = lambda e: expression_values(s,e,at=b+600)
    # Each relation has both truth outcomes, including equality boundaries.
    for op, ids in [('==',{'a'}), ('!=',{'b','missing'}), ('<',{'b'}), ('>',{'missing'}),
                    ('<=',{'a','b'}), ('>=',{'a','missing'})]:
        assert ev(f'left {op} 8') == expected_values(*[({'__name__':'left','id':i},v)
            for i,v in [('a',8),('b',3),('missing',99)] if i in ids])
        assert ev(f'left {op} bool 8') == expected_values(*[({'id':i},int(i in ids))
            for i in ['a','b','missing']])
        query_failure(s,f'1 {op} 2',at=b+600)
    assert expression_data(s,'1 < bool 2',at=b+600)['result'] == [b+600,1]
    assert ev('left > right') == expected_values(({'__name__':'left','id':'a'},8))
    assert ev('left > on(id) right') == expected_values(({'id':'a'},8))
    assert ev('single > on(key) group_right many') == expected_values(
        ({'__name__':'many','key':'k','id':'a'},10), ({'__name__':'many','key':'k','id':'b'},10))


def test_f07_t11(expressions):
    s,b = expressions
    ev = lambda e: expression_values(s,e,at=b+600)
    assert ev('left and right') == expected_values(({'__name__':'left','id':'a'},8),({'__name__':'left','id':'b'},3))
    assert ev('left unless right') == expected_values(({'__name__':'left','id':'missing'},99))
    union = expected_values(({'__name__':'left','id':'a'},8),({'__name__':'left','id':'b'},3),
        ({'__name__':'left','id':'missing'},99),({'__name__':'right','id':'extra'},7))
    assert ev('left or right') == union
    assert ev('left or right and right{id="extra"}') == union
    assert ev('left or right unless left') == union
    assert ev('(left or right) and right{id="extra"}') == expected_values(({'__name__':'right','id':'extra'},7))
    assert ev('left > 4 and right') == expected_values(({'__name__':'left','id':'a'},8))
    baseline = histogram_value(s,'h',at=b+600)
    for expr in ['h and on(key) threshold','h unless on(key) threshold{key="absent"}',
                 'h or on(key) threshold']:
        assert histogram_value(s,expr,at=b+600) == baseline
    rows = expression_data(s,'threshold or on(key) h',at=b+600)['result']
    assert rows == [{'metric':{'__name__':'threshold','key':'k'},'value':[b+600,1.5]}]


def test_f07_t12(expressions):
    s,b = expressions
    ev = lambda e: expression_values(s,e,at=b+600)
    q = 'q{zone="east"}'
    for expr, value in [('sum',8),('avg',4),('min',2),('max',6),('stddev',2),('stdvar',4),('count',2),('group',1)]:
        assert ev(f'{expr}({q})') == expected_values(({},value))
    assert ev(f'quantile(0.25,{q})') == expected_values(({},3))
    assert ev('sum by(zone)(q{zone!=""})') == expected_values(({'zone':'east'},8),({'zone':'west'},24))
    assert ev('avg without(id)(q{zone!=""})') == expected_values(({'zone':'east'},4),({'zone':'west'},12))
    for op,value in [('count',2),('group',1)]:
        assert ev(f'{op}(mixed)') == expected_values(({},value))
    for expr, value in [('min(mixed)',5),('max(mixed)',5),('stdvar(mixed)',0),
                        ('stddev(mixed)',0),('quantile(.5,mixed)',5),
                        ('topk(1,mixed)',5),('bottomk(1,mixed)',5)]:
        reply = expression_reply(s,expr,at=b+600)
        assert [float(row['value'][1]) for row in reply['data']['result']] == [value], reply
        assert_annotation(reply,'infos')
    # Read the value label numerically, allowing equivalent decimal spellings.
    # Repeated equal values must actually share a count, not merely get labels.
    for expr, expected in [('count_values("amount", q{zone="east"} or q{id="c"})', {2:1,6:1,10:1}),
                           ('count_values("amount", floor(q{zone="east"}/10))', {0:2})]:
        counts = ev(expr)
        assert len(counts) == len(expected), counts
        assert all(set(dict(labels)) == {'amount'} for labels in counts), counts
        assert {float(dict(labels)['amount']): count for labels,count in counts.items()} == expected


def test_f07_t13(expressions):
    s,b = expressions
    for op, expected in [('topk', [('b',6),('a',2),('d',14),('c',10)]),
                         ('bottomk',[('a',2),('b',6),('c',10),('d',14)])]:
        d = expression_data(s,f'{op} by(zone)(2,q{{zone!=""}})',at=b+600)
        assert d['resultType'] == 'vector'
        groups = {}
        for row in d['result']:
            labels = row['metric']
            assert labels == {'__name__':'q','id':labels['id'],'zone':labels['zone']}
            groups.setdefault(labels['zone'], []).append((labels['id'],float(row['value'][1])))
        assert groups == {'east':expected[:2], 'west':expected[2:]}
        chosen = expression_values(s,f'{op} by(zone)(1,q{{zone!=""}})',at=b+600)
        assert chosen == expected_values(*[({'__name__':'q','id':i,'zone':z},v)
            for (i,v),z in zip([expected[0],expected[2]],['east','west'])])


def test_f07_t14(expressions):
    s,b = expressions
    for expr, factor in [('-h',-1),('h*3',3),('3*h',3),('h/2',.5),
                         ('h * on(key) threshold',1.5), ('threshold * on(key) h',1.5),
                         ('h / on(key) threshold',2/3),('h*-2',-2),('h/-2',-.5)]:
        labels, result = histogram_value(s,expr,at=b+600)
        assert_histogram((labels,result),6*factor,17*factor,
                         [(0,.5,1,2*factor),(0,1,2,4*factor)])
        assert labels == {'key':'k'}
    for expr,count,total,pops in [('h+h2',16,46,(6,10)),('h-h2',-4,-12,(-2,-2)),
                                 ('sum({__name__=~"h|h2"})',16,46,(6,10)),('avg({__name__=~"h|h2"})',8,23,(3,5))]:
        actual = histogram_value(s,expr,at=b+600)
        assert_histogram(actual,count,total,[(0,.5,1,pops[0]),(0,1,2,pops[1])])
    # Numeric window results verify composition. Flavor itself is observable
    # through the downstream counter-analysis annotation below; reset detection
    # deliberately treats gauge histograms as counters too (with a warning).
    for expr,total,pops in [('increase(counterh[20s])',34,(4,8)),
                            ('delta((-counterh)[20s:10s])',26,(4,8)),
                            ('delta((counterh*-1)[20s:10s])',26,(4,8)),
                            ('increase((counterh+counterh)[20s:10s])',68,(8,16)),
                            ('delta((counterh-counterh*2)[20s:10s])',26,(4,8))]:
        # Subqueries include the lower endpoint's previous sample only when
        # present; fixture explicitly starts at the penultimate evaluation.
        actual = histogram_value(s,expr,at=b+600)
        assert_histogram(actual,sum(pops),total,[(0,.5,1,pops[0]),(0,1,2,pops[1])])

    counter = expression_reply(s,'increase((counterh+counterh)[20s:10s])',at=b+600)
    assert counter['data']['result'], counter
    assert not counter.get('warnings'), counter
    for operation in ['-counterh','counterh*-1','counterh/-1','counterh-counterh*2']:
        reply = expression_reply(s,f'increase(({operation})[20s:10s])',at=b+600)
        assert reply['data']['result'], reply
        assert_annotation(reply,'warnings')


def test_f07_t15(expressions):
    s,b = expressions
    assert_histogram(histogram_value(s,'h+fine',at=b+600),12,28,[(0,.5,1,3),(0,1,2,9)])
    reply = expression_reply(s,'custom+custom2',at=b+600)
    assert_annotation(reply,'infos')
    assert_histogram(histogram_value(s,'custom+custom2',at=b+600),18,40,
                     [(0,0,2,8),(0,2,4,10)])
    for expr in ['h+custom', 'sum(mixed)', 'avg(mixed)',
                 'sum({__name__=~"h|custom"})', 'avg({__name__=~"h|custom"})']:
        reply = expression_reply(s,expr,at=b+600)
        assert reply['data']['result'] == [], reply
        assert_annotation(reply,'warnings')
    for expr in ['h+2','2/h','h*h2','h%2','h^2','h atan2 2',
                 'h>h2','h<h2','h>=h2','h<=h2','h==2','2!=h']:
        reply = expression_reply(s,expr,at=b+600)
        assert reply['data']['result'] == [], reply
        assert_annotation(reply,'infos')
    assert histogram_value(s,'h == h',at=b+600) == histogram_value(s,'h',at=b+600)
    assert histogram_value(s,'h != h2',at=b+600) == histogram_value(s,'h',at=b+600)
    assert expression_values(s,'h == bool h',at=b+600) == expected_values(({'key':'k'},1))
    assert expression_values(s,'h != bool h',at=b+600) == expected_values(({'key':'k'},0))
    assert expression_values(s,'h == bool h2',at=b+600) == expected_values(({'key':'k'},0))
    assert expression_values(s,'h != bool h2',at=b+600) == expected_values(({'key':'k'},1))


def test_f07_t16(expressions):
    s,b = expressions
    # Expected populations and sums follow the specified within-bucket
    # distributions and midpoint estimates, independently of query output.
    for expr,count,total,buckets in [
        ('custom </ 3',7,11.5,[(0,0,2,4),(0,2,4,3)]),
        ('custom >/ 3',3,10.5,[(0,2,4,3)]),
        ('h </ 1.4142135623730951',4,2*math.sqrt(.5)+2*math.sqrt(math.sqrt(2)),[(0,.5,1,2),(0,1,2,2)]),
        ('h >/ 1.4142135623730951',2,2*math.sqrt(2*math.sqrt(2)),[(0,1,2,2)]),
        ('hp </ 0.1',.4,.02,[(3,-.5,.5,.4)]),
        ('hn >/ -0.1',.4,-.02,[(3,-.5,.5,.4)]),
        ('hz </ 0',2,-.5,[(3,-.5,.5,2)]),
        ('hz >/ 0',2,.5,[(3,-.5,.5,2)]),
    ]:
        assert_histogram(histogram_value(s,expr,at=b+600),count,total,buckets)
    for name, suffix in [('h','</ 100'), ('h','>/ -100'), ('hp','>/ 0'), ('hn','</ 0')]:
        actual = histogram_value(s,f'{name} {suffix}',at=b+600)
        expected = {
            'h': ({'__name__':'h','key':'k'}, 6, 17, [(0,.5,1,2),(0,1,2,4)]),
            'hp': ({'__name__':'hp'}, 12, 8.1, [(3,-.5,.5,2),(0,.5,1,10)]),
            'hn': ({'__name__':'hn'}, 12, -8.1, [(1,-1,-.5,10),(3,-.5,.5,2)]),
        }[name]
        assert actual[0] == expected[0]
        assert_histogram(actual, *expected[1:])
    assert_histogram(histogram_value(s,'hp >/ .1',at=b+600),11.6,10*math.sqrt(.5)+.48,
                     [(3,-.5,.5,1.6),(0,.5,1,10)])
    assert_histogram(histogram_value(s,'hn </ -.1',at=b+600),11.6,-10*math.sqrt(.5)-.48,
                     [(1,-1,-.5,10),(3,-.5,.5,1.6)])


def test_f07_t17(expressions):
    s,b = expressions
    assert_histogram(histogram_value(s,'h </ on(key) threshold',at=b+600),
                     2+4*math.log2(1.5),2*math.sqrt(.5)+4*math.log2(1.5)*math.sqrt(1.5),
                     [(0,.5,1,2),(0,1,2,4*math.log2(1.5))])
    unchanged = histogram_value(s,'h </ 1 + 1',at=b+600)
    assert unchanged[0] == {'__name__':'h','key':'k'}
    assert_histogram(unchanged,6,17,[(0,.5,1,2),(0,1,2,4)])
    labels, h = histogram_value(s,'h </ on(key) group_left(region) single',at=b+600)
    assert labels == {'__name__':'h','key':'k','region':'r'}
    assert_histogram((labels,h),6,17,[(0,.5,1,2),(0,1,2,4)])
    assert_histogram(histogram_value(s,'h >/ on(key) threshold',at=b+600),
                     4*(1-math.log2(1.5)),4*(1-math.log2(1.5))*math.sqrt(3),
                     [(0,1,2,4*(1-math.log2(1.5)))])
    # Matching must suppress the unmatched histogram without an invented error.
    assert expression_data(s,'h </ on(key) threshold{key="absent"}',at=b+600)['result'] == []
    for expr in ['threshold </ 2','h </ h2','threshold >/ h','threshold >/ 2']:
        reply = expression_reply(s,expr,at=b+600)
        assert reply['data']['result'] == [], reply
        assert_annotation(reply,'infos')
