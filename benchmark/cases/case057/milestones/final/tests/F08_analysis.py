# feature: F08
import calendar
import datetime
import math
import random
import time

import pytest
from F03_helpers import StorageServer
from F00_helpers import post_write, V2
from F07_helpers import (expression_reply, expression_data, histogram_row,
                         histogram_value, assert_histogram, assert_annotation)
from F08_helpers import analysis_values


@pytest.fixture(scope='module')
def analysis(tmp_path_factory):
    b = int(time.time() // 60) * 60 - 1200
    with StorageServer(tmp_path_factory.mktemp('analysis'),
                       flags=('--enable-feature=promql-experimental-functions',
                              '--web.remote-write-receiver.accepted-protobuf-messages=' + V2,)) as s:
        rows = []
        def floats(name, values, times=(10,20,40,60), **labels):
            rows.append((dict(__name__=name, **labels),
                [((b+t)*1000,v) for t,v in zip(times,values)], (), ()))
        def hist(name, t=60, **settings):
            rows.append(histogram_row({'__name__':name}, (b+t)*1000, **settings))
        floats('counter', (100,120,5,45))
        floats('constant', (120,140,220), (10,20,60))
        floats('sparse', (30,50), (30,40))
        floats('linear', (23,43,83,123))
        floats('uneven', (2,8,4,14))
        floats('only', (9,), (60,))
        floats('steps', (2,2,5,1))
        floats('undefined', (math.nan,math.nan,3,math.nan))
        floats('numbers', (math.nan,2,8,math.nan))
        for ident, vals in [('a',(1,3,5,7)), ('b',(4,8,12,16))]:
            floats('many', vals, id=ident)
        for ident, value in [('a',9),('b',2),('c',5),('n',math.nan)]:
            floats('ranked', (value,), (60,), id=ident, region='east')
        floats('labels', (7,), (60,), src='abc-42', zone='west', dst='old')
        floats('labels', (11,), (60,), src='xabc-42x', zone='east', dst='keep')
        for name, settings in [
            ('h', {}), ('custom', dict(schema=-53,positive=(0,4,6),bounds=(0,2,4),total=22)),
            ('negative',dict(positive=(),negative=(2,4),total=-17)),
            ('positivezero',dict(positive=(8,),zero=4,width=.5,total=5)),
            ('negativezero',dict(positive=(),negative=(8,),zero=4,width=.5,total=-5)),
            ('zero',dict(positive=(),zero=4,width=.5,total=0)),
            ('emptyh',dict(positive=(),total=0)),
            ('custompositive',dict(schema=-53,positive=(4,0),bounds=(2,),total=4)),
            ('customfirst',dict(schema=-53,positive=(4,0),bounds=(-2,),total=-12)),
            ('customlast',dict(schema=-53,positive=(0,4),bounds=(2,),total=12)),
        ]:
            hist(name, **settings)
        for t, factor in [(20,1),(40,2),(60,3)]:
            hist('histcounter',t,positive=(2*factor,4*factor),total=17*factor)
        for name, seq in {
            'mixedearly': [('f',20),('h',40),('h',60)],
            'mixedpair': [('h',20),('f',40),('h',60)],
            'floatpair': [('h',20),('f',40),('f',60)],
        }.items():
            for kind,t in seq:
                if kind == 'h': hist(name,t,positive=(t/10,t/5),total=t)
                else: floats(name,(t,), (t,))
        reset_cases = {
            'popdrop': [dict(positive=(4,4),total=12),dict(positive=(3,6),total=13)],
            'countdrop': [dict(positive=(4,4),total=12),dict(positive=(4,3),total=11)],
            'bucketloss': [dict(positive=(4,4),total=12),dict(positive=(9,),total=13)],
            'finer': [dict(positive=(4,4),total=12),dict(schema=1,positive=(4,4,4),total=14)],
            'coarser': [dict(schema=1,positive=(2,2,4),total=12),dict(positive=(2,6),total=12)],
            'flavor': [dict(positive=(4,4),total=12),dict(positive=(4,4),total=12,gauge=True)],
        }
        for name, settings in reset_cases.items():
            for t, setting in zip((40,60), settings): hist(name,t,**setting)
        # Two classic identities prevent accidental cross-histogram grouping.
        for ident, factor in [('a',1),('b',2)]:
            for le,count in [('2',4),('4',10),('+Inf',12)]:
                floats('classic_bucket',(count*factor,), (60,), id=ident,le=le)
        for name, buckets in {'badclassic':[('2',4)], 'nofinal':[('2',4),('4',8)],
                              'nonpositive':[('-2',4),('+Inf',4)],
                              'emptyclassic':[('2',0),('+Inf',0)]}.items():
            for le,count in buckets: floats(name,(count,), (60,), le=le)
        reply = post_write(s,rows,V2)
        assert reply.status == 204, reply.text()
        yield s,b


def test_f08_t01(analysis):
    s,b = analysis
    cases = [('abs',-3,3),('sgn',-3,-1),('sgn',0,0),('sgn',3,1),
             ('sqrt',9,3),('exp',2,math.exp(2)),('ln',3,math.log(3)),
             ('log2',8,3),('log10',100,2),('floor',-1.2,-2),('ceil',-1.2,-1)]
    for fn in ('sin','cos','tan','asin','acos','atan','sinh','cosh','tanh','asinh','acosh','atanh'):
        x = 2 if fn == 'acosh' else .4
        cases.append((fn,x,getattr(math,fn)(x)))
    cases += [('deg',math.pi,180),('rad',180,math.pi)]
    # A constant answer per function passes a single mathematical input.
    # Choose a second, disjoint domain and compute its oracle independently;
    # assertion diagnostics retain the actual expression for reproduction.
    rng = random.SystemRandom()
    domains = {'sqrt': (.2, 2.5), 'exp': (-1.5, -.5),
               'ln': (.15, .5), 'log2': (1.2, 3.5), 'log10': (.15, .5),
               'floor': (2.2, 2.8), 'ceil': (2.2, 2.8)}
    for fn, (lo, hi) in domains.items():
        x = rng.uniform(lo, hi)
        cases.append((fn, x, (math.log if fn == 'ln' else getattr(math, fn))(x)))
    for fn in ('sin','cos','tan','asin','acos','atan','sinh','cosh','tanh','asinh','acosh','atanh'):
        x = rng.uniform(1.2, 1.7) if fn == 'acosh' else rng.uniform(-.85, -.65)
        cases.append((fn, x, getattr(math, fn)(x)))
    for fn, oracle in [('deg', math.degrees), ('rad', math.radians)]:
        x = rng.uniform(-2.2, -1.2)
        cases.append((fn, x, oracle(x)))
    for fn,x,want in cases:
        analysis_values(s,f'{fn}(vector({x}))',b+60,({},want))
        analysis_values(s,f'{fn}(h)',b+60)
    assert math.isclose(expression_data(s,'pi()',at=b+60)['result'][1], math.pi, rel_tol=1e-9, abs_tol=1e-9)
    for expr,want in [('round(vector(2.5))',3),('round(vector(-2.5))',-2),
                      ('round(vector(3),2)',4),('clamp(vector(7),2,5)',5),
                      ('clamp_min(vector(-2),1)',1),('clamp_max(vector(7),5)',5),
                      ('clamp(vector(3),2,5)',3),('clamp(vector(3),NaN,5)',math.nan)]:
        analysis_values(s,expr,b+60,({},want))
    analysis_values(s,'clamp(vector(3),5,2)',b+60)
    for expr in ['round(h)','clamp(h,0,5)','clamp_min(h,0)','clamp_max(h,5)']:
        analysis_values(s,expr,b+60)
    analysis_values(s,'abs(labels)',b+60,
        ({'src':'abc-42','zone':'west','dst':'old'},7),
        ({'src':'xabc-42x','zone':'east','dst':'keep'},11))


def test_f08_t02(analysis):
    s,b = analysis
    # Observed reset-adjusted increase: 20 + 5 + 40 = 65.
    for name, observed, span in [('counter',65,50),('sparse',20,10)]:
        rate = list(expression_data(s,f'rate({name}[60s])',at=b+60)['result'])
        assert len(rate) == 1 and rate[0]['metric'] == {}, rate
        r = rate[0]['value'][1]
        inc = expression_data(s,f'increase({name}[60s])',at=b+60)['result'][0]['value'][1]
        upper = observed*60/span
        margin = max(1, abs(observed), abs(upper)) * 1e-9
        assert observed - margin <= inc <= upper + margin, inc
        # Each reported result may independently use its numerical error budget.
        assert inc == pytest.approx(r*60, rel=2e-9, abs=61e-9)
    analysis_values(s,'irate(counter[60s])',b+60,({},2))
    analysis_values(s,'irate(counter[60s])',b+40,({},.25))
    analysis_values(s,'rate(constant[60s])',b+60,({},2))
    analysis_values(s,'increase(constant[60s])',b+60,({},120))
    for fn in ['rate','irate','increase']:
        analysis_values(s,f'{fn}(only[60s])',b+60)


def test_f08_t03(analysis):
    s,b = analysis
    analysis_values(s,'delta(linear[60s])',b+60,({},120))
    analysis_values(s,'idelta(linear[60s])',b+60,({},40))
    analysis_values(s,'deriv(linear[60s])',b+60,({},2))
    analysis_values(s,'predict_linear(linear[60s],30)',b+60,({},183))
    # Independent least-squares oracle over timestamps, rather than sample indices.
    xs,ys = [10,20,40,60],[2,8,4,14]
    xm,ym = sum(xs)/4,sum(ys)/4
    slope = sum((x-xm)*(y-ym) for x,y in zip(xs,ys))/sum((x-xm)**2 for x in xs)
    analysis_values(s,'deriv(uneven[60s])',b+60,({},slope))
    analysis_values(s,'predict_linear(uneven[60s],30)',b+60,({},ym+slope*(90-xm)))
    delta = expression_data(s,'delta(uneven[60s])',at=b+60)['result'][0]['value'][1]
    margin = (12*60/50) * 1e-9
    assert 12 - margin <= delta <= 12*60/50 + margin
    analysis_values(s,'idelta(counter[60s])',b+40,({},-115))
    for fn in ['delta','idelta','deriv']:
        analysis_values(s,f'{fn}(only[60s])',b+60)
    analysis_values(s,'predict_linear(only[60s],30)',b+60)


def test_f08_t04(analysis):
    s,b = analysis
    for expr,want in [('changes(steps[60s])',2),('resets(steps[60s])',1),
                      ('changes(histcounter[60s])',2),('changes(undefined[60s])',2),('changes(mixedpair[60s])',2),
                      ('resets(mixedpair[60s])',2),('changes(flavor[60s])',0),
                      ('resets(coarser[60s])',0)]:
        analysis_values(s,expr,b+60,({},want))
    for name in ['popdrop','countdrop','bucketloss','finer']:
        analysis_values(s,f'resets({name}[60s])',b+60,({},1))


def test_f08_t05(analysis):
    s,b = analysis
    for fn,factor in [('increase',1.5),('rate',1/40),('delta',1.5),('irate',1/40),('idelta',.5)]:
        actual = histogram_value(s,f'{fn}(histcounter[60s])',at=b+60)
        assert actual[0] == {}
        assert_histogram(actual,12*factor,34*factor,[(0,.5,1,4*factor),(0,1,2,8*factor)])
    for fn in ['rate','increase','delta']:
        reply = expression_reply(s,f'{fn}(mixedearly[60s])',at=b+60)
        assert reply['data']['result'] == [], reply
        assert_annotation(reply,'warnings')
    for fn,factor in [('irate',1/20),('idelta',1)]:
        assert_histogram(histogram_value(s,f'{fn}(mixedearly[60s])',at=b+60),
                         6*factor,20*factor,[(0,.5,1,2*factor),(0,1,2,4*factor)])
        analysis_values(s,f'{fn}(floatpair[60s])',b+60,({},20*factor))
        reply = expression_reply(s,f'{fn}(mixedpair[60s])',at=b+60)
        assert reply['data']['result'] == [], reply
        assert_annotation(reply,'warnings')


def test_f08_t06(analysis):
    s,b = analysis
    # Irregular spacing is deliberate: these statistics weight samples equally.
    values = [2,8,4,14]
    variance = sum((v-7)**2 for v in values)/4
    for fn,want in [('sum',28),('avg',7),('min',2),('max',14),('count',4),
                    ('stddev',math.sqrt(variance)),('stdvar',variance),
                    ('first',2),('last',14),('present',1)]:
        labels = {'__name__':'uneven'} if fn in ['first','last'] else {}
        analysis_values(s,f'{fn}_over_time(uneven[60s])',b+60,(labels,want))
    analysis_values(s,'quantile_over_time(.5,uneven[60s])',b+60,({},6))
    for fn,want in [('count',3),('present',1)]:
        analysis_values(s,f'{fn}_over_time(histcounter[60s])',b+60,({},want))
        analysis_values(s,f'{fn}_over_time(mixedearly[60s])',b+60,({},want))
    for fn,factor in [('sum',6),('avg',2),('first',1),('last',3)]:
        actual = histogram_value(s,f'{fn}_over_time(histcounter[60s])',at=b+60)
        assert actual[0] == ({'__name__':'histcounter'} if fn in ['first','last'] else {})
        assert_histogram(actual,6*factor,17*factor,[(0,.5,1,2*factor),(0,1,2,4*factor)])
    analysis_values(s,'first_over_time(mixedearly[60s])',b+60,({'__name__':'mixedearly'},20))
    last = histogram_value(s,'last_over_time(mixedearly[60s])',at=b+60)
    assert last[0] == {'__name__':'mixedearly'}
    assert_histogram(last,18,60,[(0,.5,1,6),(0,1,2,12)])
    for fn in ['sum','avg']:
        reply = expression_reply(s,f'{fn}_over_time(mixedearly[60s])',at=b+60)
        assert reply['data']['result'] == [], reply
        assert_annotation(reply,'warnings')
    for fn,want in [('min',20),('max',20),('stddev',0),('stdvar',0),('quantile',20)]:
        prefix = '.5,' if fn == 'quantile' else ''
        analysis_values(s,f'{fn}_over_time({prefix}histcounter[60s])',b+60)
        expr = f'{fn}_over_time({prefix}mixedearly[60s])'
        analysis_values(s,expr,b+60,({},want))
        assert_annotation(expression_reply(s,expr,at=b+60),'infos')


def test_f08_t07(analysis):
    s,b = analysis
    for expr in ['absent(only)','absent_over_time(only[60s])']:
        analysis_values(s,expr,b+60)
    for expr in ['absent(missing{job="batch",region="east",empty="",other=~"x.+"})',
                 'absent_over_time(missing{job="batch",region="east",empty="",other=~"x.+"}[60s])']:
        analysis_values(s,expr,b+60,({'job':'batch','region':'east'},1))
    analysis_values(s,'absent_over_time(only[10s])',b+80,({},1))


def test_f08_t08(analysis):
    s,b = analysis
    for name,count,total in [('h',6,17),('custom',10,22),('negative',6,-17)]:
        for fn,want in [('count',count),('sum',total),('avg',total/count)]:
            analysis_values(s,f'histogram_{fn}({name})',b+60,({},want))
    for fn in ['count','sum','avg']:
        analysis_values(s,f'histogram_{fn}(only)',b+60)
    # Retain association by caller-provided labels, rather than metric names.
    analysis_values(s,'histogram_sum(label_replace(h,"kind","a","__name__",".*") or label_replace(custom,"kind","b","__name__",".*"))',b+60,
                    ({'kind':'a'},17),({'kind':'b'},22))


def test_f08_t09(analysis):
    s,b = analysis
    for expr,want in [('histogram_quantile(.5,classic_bucket)',None),
                      ('histogram_quantile(.5,custom)',7/3),
                      ('histogram_quantile(.5,h)',2**.25),
                      ('histogram_quantile(.5,negative)',-2**.25),
                      ('histogram_quantile(.5,zero)',0),
                      ('histogram_quantile(1/6,positivezero)',.25),
                      ('histogram_quantile(5/6,negativezero)',-.25),
                      ('histogram_fraction(0,2,custom)',.4),
                      ('histogram_fraction(0,1,h)',1/3),
                      ('histogram_fraction(.5,2^.5,h)',2/3),
                      ('histogram_fraction(0,.25,positivezero)',1/6),
                      ('histogram_fraction(-.25,0,negativezero)',1/6)]:
        if want is None:
            analysis_values(s,expr,b+60,({'id':'a'},8/3),({'id':'b'},8/3))
        else: analysis_values(s,expr,b+60,({},want))
    analysis_values(s,'histogram_fraction(2,4,classic_bucket)',b+60,({'id':'a'},.5),({'id':'b'},.5))


def test_f08_t10(analysis):
    s,b = analysis
    for name in ['h','custom','classic_bucket']:
        labels = [{'id':'a'},{'id':'b'}] if name == 'classic_bucket' else [{}]
        for rank,want in [('-1',-math.inf),('2',math.inf),('NaN',math.nan)]:
            analysis_values(s,f'histogram_quantile({rank},{name})',b+60,*[(label,want) for label in labels])
    for name in ['emptyh','emptyclassic','badclassic','nofinal']:
        analysis_values(s,f'histogram_quantile(.5,{name})',b+60,({},math.nan))
    for name,want in [('custompositive',1),('customfirst',-2),('customlast',2),('nonpositive',-2)]:
        analysis_values(s,f'histogram_quantile(.5,{name})',b+60,({},want))
    analysis_values(s,'histogram_quantile(.99,classic_bucket)',b+60,({'id':'a'},4),({'id':'b'},4))
    analysis_values(s,'histogram_quantile(.1,classic_bucket)',b+60,({'id':'a'},.6),({'id':'b'},.6))


def test_f08_t11(analysis):
    s,b = analysis
    original = [({'__name__':'labels','src':'abc-42','zone':'west','dst':'old'},7),
                ({'__name__':'labels','src':'xabc-42x','zone':'east','dst':'keep'},11)]
    analysis_values(s,'label_join(labels,"joined","/","zone","src","missing")',b+60,
                    *[(dict(labels,joined=labels['zone']+'/'+labels['src']+'/'),v) for labels,v in original])
    analysis_values(s,'label_replace(labels,"dst","$2:$1","src","([a-z]+)-([0-9]+)")',b+60,
                    (dict(original[0][0],dst='42:abc'),7),original[1])
    for fn,order in [('sort',[2,5,9]),('sort_desc',[9,5,2])]:
        result = expression_data(s,f'{fn}(ranked{{id!="n"}})',at=b+60)['result']
        assert [r['value'][1] for r in result] == order
        assert {tuple(sorted(r['metric'].items())) for r in result} == {
            tuple(sorted(dict(__name__='ranked',id=i,region='east').items())) for i in ['a','b','c']}
    for expr,want in [('scalar(only)',9),('scalar(ranked)',math.nan),('scalar(missing)',math.nan),('scalar(h)',math.nan)]:
        data = expression_data(s,expr,at=b+60)
        assert data['resultType'] == 'scalar'
        value = data['result'][1]
        assert math.isnan(value) if math.isnan(want) else value == want
    analysis_values(s,'vector(-3.25)',b+60,({},-3.25))


def test_f08_t12(analysis):
    s,b = analysis
    assert expression_data(s,'time()',at=b+65)['result'] == [b+65,b+65]
    analysis_values(s,'timestamp(only)',b+65,({},b+60))
    for instant in [datetime.datetime(2024,2,29,23,47,tzinfo=datetime.timezone.utc),
                    datetime.datetime(2023,1,1,0,3,tzinfo=datetime.timezone.utc)]:
        stamp = instant.timestamp()
        fields = dict(year=instant.year,month=instant.month,day_of_month=instant.day,
                      day_of_year=instant.timetuple().tm_yday,day_of_week=(instant.weekday()+1)%7,
                      days_in_month=calendar.monthrange(instant.year,instant.month)[1],
                      hour=instant.hour,minute=instant.minute)
        for fn,want in fields.items():
            analysis_values(s,f'{fn}(vector({stamp}))',b+60,({},want))
            analysis_values(s,f'{fn}()',stamp,({},want))


def test_f08_t13(analysis):
    s,b = analysis
    # Ordered finite observations are 2,5,9 across series; 2,4,8,14 in the window.
    for rank,cross,window in [('0',2,2),('.25',3.5,3.5),('1',9,14),
                              ('-1',-math.inf,-math.inf),('2',math.inf,math.inf),('NaN',math.nan,math.nan)]:
        analysis_values(s,f'quantile({rank},ranked{{id!="n"}})',b+60,({},cross))
        analysis_values(s,f'quantile_over_time({rank},uneven[60s])',b+60,({},window))
    analysis_values(s,'quantile(0,ranked)',b+60,({},math.nan))
    analysis_values(s,'quantile(.5,ranked)',b+60,({},3.5))
    analysis_values(s,'quantile_over_time(0,numbers[60s])',b+60,({},math.nan))
    analysis_values(s,'quantile_over_time(.75,numbers[60s])',b+60,({},3.5))
    analysis_values(s,'quantile(.5,missing)',b+60)
    analysis_values(s,'quantile_over_time(.5,missing[60s])',b+60)


def test_f08_t14(analysis):
    s,b = analysis
    # Independent bucket representative/population ledger, with supplied means.
    for name,mean,points in [('h',17/6,[(math.sqrt(.5),2),(math.sqrt(2),4)]),
                             ('negative',-17/6,[(-math.sqrt(.5),2),(-math.sqrt(2),4)]),
                             ('custom',2.2,[(1,4),(3,6)]),('zero',0,[(0,4)])]:
        variance = sum(n*(v-mean)**2 for v,n in points)/sum(n for _,n in points)
        for fn,want in [('stdvar',variance),('stddev',math.sqrt(variance))]:
            analysis_values(s,f'histogram_{fn}({name})',b+60,({},want))
    for fn in ['stdvar','stddev']:
        analysis_values(s,f'histogram_{fn}(only)',b+60)


def test_f08_t15(analysis):
    s,b = analysis
    for fn,vals in [('sum',(16,40)),('avg',(4,10)),('min',(1,4)),('max',(7,16)),
                    ('count',(4,4)),('first',(1,4)),('last',(7,16)),('present',(1,1))]:
        analysis_values(s,f'{fn}_over_time(many[60s])',b+60,
            *[(dict(id=i,**({'__name__':'many'} if fn in ['first','last'] else {})),v)
              for i,v in zip(['a','b'],vals)])
    for fn,want in [('min',2),('max',8)]:
        analysis_values(s,f'{fn}_over_time(numbers[60s])',b+60,({},want))
    for fn,want in [('min',2),('max',9)]:
        analysis_values(s,f'{fn}(ranked)',b+60,({},want))
    for fn,ids in [('topk',['a','c']),('bottomk',['b','c'])]:
        analysis_values(s,f'{fn}(2,ranked)',b+60,
            *[({'__name__':'ranked','id':i,'region':'east'},dict(a=9,b=2,c=5)[i]) for i in ids])
