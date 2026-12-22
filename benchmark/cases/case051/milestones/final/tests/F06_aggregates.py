# feature: F06
import math
import statistics

import pytest
from _helpers import unordered_equal
from F01_helpers import sql_ok, sql_rows, sql_declared_type
from F02_helpers import scalar_error
from F05_helpers import relational_connection
from F06_helpers import paired_moments


def test_group_keys_having_and_invalid_projection(relational_connection):
    c = relational_connection
    sql_ok(c, "CREATE TABLE sales(a VARCHAR,b INTEGER,v INTEGER)")
    sql_ok(c, "INSERT INTO sales VALUES ('x',1,2),('x',1,5),('x',2,9),(NULL,1,4),(NULL,1,6),(NULL,2,3)")
    query = 'SELECT a,b,count(*),sum(v) FROM sales GROUP BY a,b'
    assert unordered_equal(sql_rows(c, query), [('x',1,2,7),('x',2,1,9),(None,1,2,10),(None,2,1,3)])
    assert unordered_equal(sql_rows(c, query+' HAVING sum(v)>=8'), [('x',2,1,9),(None,1,2,10)])
    assert sql_rows(c, 'SELECT count(*),sum(v) FROM sales WHERE false') == ((0,None),)
    assert sql_rows(c, query.replace('GROUP BY', 'WHERE false GROUP BY')) == ()
    scalar_error(c, 'SELECT a,b,sum(v) FROM sales GROUP BY a', 'Binder')


def test_counts_and_basic_aggregate_populations(relational_connection):
    c = relational_connection
    source = '(VALUES (2),(NULL),(3),(2),(-1)) t(v)'
    aggregates = 'count(*),count(v),sum(v),min(v),max(v),avg(v),product(v)'
    assert sql_rows(c, f'SELECT {aggregates} FROM {source}') == ((5,4,6,-1,3,1.5,-12.0),)
    assert sql_rows(c, f'SELECT {aggregates} FROM {source} WHERE false') == ((0,0,None,None,None,None,None),)
    assert sql_rows(c, f'SELECT {aggregates} FROM {source} WHERE v IS NULL') == ((1,0,None,None,None,None,None),)


def test_distinct_filter_and_order_are_aggregate_local(relational_connection):
    c = relational_connection
    row = sql_rows(c, '''SELECT count(v),count(DISTINCT v),sum(v),sum(DISTINCT v),
        sum(v) FILTER (WHERE flag),sum(v) FILTER (WHERE NOT flag),
        list(v ORDER BY rank DESC) FILTER (WHERE flag),
        list(DISTINCT v ORDER BY v DESC NULLS LAST)
        FROM (VALUES (3,1,true),(1,2,false),(3,3,true),(2,4,false),(NULL,5,true)) t(v,rank,flag)''')
    assert row == ((4,3,9,6,6,3,(None,3,3),(3,2,1,None)),)


def test_ordered_collections_text_and_endpoints(relational_connection):
    c = relational_connection
    source = "(VALUES (4,NULL),(2,'birch'),(1,NULL),(3,'ash')) t(rank,v)"
    expressions = "list(v ORDER BY rank),string_agg(v,' / ' ORDER BY rank),first(v ORDER BY rank),last(v ORDER BY rank),any_value(v ORDER BY rank)"
    assert sql_rows(c, f'SELECT {expressions} FROM {source}') == (((None,'birch','ash',None),'birch / ash',None,None,'birch'),)
    reverse = "list(v ORDER BY rank DESC),string_agg(v,'|' ORDER BY rank DESC),first(v ORDER BY rank DESC),last(v ORDER BY rank DESC),any_value(v ORDER BY rank DESC)"
    assert sql_rows(c, f'SELECT {reverse} FROM {source} WHERE v IS NOT NULL') == ((('ash','birch'),'ash|birch','ash','birch','ash'),)
    assert sql_rows(c, f'SELECT {expressions} FROM {source} WHERE false') == ((None,None,None,None,None),)
    assert sql_rows(c, f'SELECT {expressions} FROM {source} WHERE v IS NULL') == (((None,None),None,None,None,None),)


def test_variance_covariance_and_correlation(relational_connection):
    c = relational_connection
    pairs = [(1,2),(2,5),(5,4),(8,11),(None,90),(30,None)]
    source = '(VALUES (1.,2.),(2.,5.),(5.,4.),(8.,11.),(NULL,90.),(30.,NULL)) t(x,y)'
    expressions = 'var_pop(x),var_samp(x),stddev_pop(x),stddev_samp(x),covar_pop(x,y),covar_samp(x,y),corr(x,y)'
    xs = [x for x,y in pairs if x is not None]
    expected = (statistics.pvariance(xs),statistics.variance(xs),statistics.pstdev(xs),statistics.stdev(xs),*paired_moments(pairs))
    # Floating aggregates are compared numerically, without fixing evaluation order.
    assert sql_rows(c, f'SELECT {expressions} FROM {source}')[0] == pytest.approx(expected, rel=1e-10, abs=1e-10)
    assert sql_rows(c, f'SELECT {expressions} FROM {source} WHERE false') == ((None,)*7,)
    assert sql_rows(c, f'SELECT {expressions} FROM {source} WHERE x IS NULL')[0][:4] == (None,)*4
    singleton = sql_rows(c, f'SELECT {expressions} FROM {source} WHERE x=1')[0]
    assert singleton[:6] == (0.0,None,0.0,None,0.0,None)
    assert math.isnan(singleton[6])
    assert sql_rows(c, f'SELECT covar_pop(x,y),covar_samp(x,y),corr(x,y) FROM {source} WHERE x IS NULL OR y IS NULL') == ((None,None,None),)
    for source in ('(VALUES (1,2),(1,4)) t(x,y)', '(VALUES (1,2),(3,2)) t(x,y)'):
        assert math.isnan(sql_rows(c, f'SELECT corr(x,y) FROM {source}')[0][0])


def test_continuous_and_discrete_quantiles(relational_connection):
    c = relational_connection
    source = '(VALUES (10::DOUBLE),(2),(18),(6),(NULL)) t(v)'
    query = f'''SELECT quantile_cont(v,[0.,.25,.5,1.]),quantile_disc(v,[0.,.25,.5,1.]),
        quantile_cont(v,[-1.,-.25,-.5]),quantile_disc(v,[-1.,-.25,-.5]) FROM {source}'''
    assert sql_rows(c, query) == (((2.,5.,8.,18.),(2.,2.,6.,18.),(2.,12.,8.),(2.,18.,10.)),)
    assert sql_rows(c, f'SELECT quantile_cont(v,.5),quantile_disc(v,.5) FROM {source} WHERE v IS NULL') == ((None,None),)
    for aggregate in ('quantile_cont','quantile_disc'):
        for fraction in ('1.1','-1.1','NULL'):
            scalar_error(c, f'SELECT {aggregate}(v,{fraction}) FROM {source}', 'Binder')


def test_grouping_sets_rollup_cube_and_automatic_grouping(relational_connection):
    c = relational_connection
    sql_ok(c, 'CREATE TABLE dims(a VARCHAR,b VARCHAR,v INTEGER)')
    sql_ok(c, "INSERT INTO dims VALUES ('east','red',2),('east','blue',3),('west','red',7),(NULL,'red',11),(NULL,'red',1)")
    details = [('east','red',2,0,0,0),('east','blue',3,0,0,0),('west','red',7,0,0,0),(None,'red',12,0,0,0)]
    by_a = [('east',None,5,0,1,1),('west',None,7,0,1,1),(None,None,12,0,1,1)]
    by_b = [(None,'red',21,1,0,2),(None,'blue',3,1,0,2)]
    total = [(None,None,24,1,1,3)]
    prefix = 'SELECT a,b,sum(v),grouping(a),grouping(b),grouping(a,b) FROM dims GROUP BY '
    for clause,expected in [('GROUPING SETS ((a,b),(b),())',details+by_b+total),
                            ('ROLLUP(a,b)',details+by_a+total),
                            ('CUBE(a,b)',details+by_a+by_b+total)]:
        assert unordered_equal(sql_rows(c, prefix+clause), expected)
    assert unordered_equal(sql_rows(c, 'SELECT a,b,sum(v) FROM dims GROUP BY ALL'), [r[:3] for r in details])


def test_keyed_recursive_aggregate_values_types_and_termination(relational_connection):
    c = relational_connection
    query = '''WITH RECURSIVE t(k,total,n,lo,hi) USING KEY
        (k,sum(total),count(n) AS n,min(lo),max(hi)) AS (
        VALUES (1,2::INTEGER,1,9,9),(1,3::INTEGER,1,8,10),(2,4::INTEGER,1,5,5)
        UNION
        SELECT k,x,1,x,x FROM t,(VALUES (6),(12)) candidates(x) WHERE n=2
    ) SELECT * FROM t'''
    result = sql_ok(c, query)
    assert sorted(result.rows, key=lambda row: row[0]) == [(1,23,4,6,12),(2,4,1,5,5)]
    ordinary = sql_ok(c, 'SELECT sum(v),count(v),min(v),max(v) FROM (VALUES (1::INTEGER)) t(v)')
    assert [col.logical_type for col in result.columns[1:]] == [col.logical_type for col in ordinary.columns]
    # Observe the type inside the recursive term as well as the final result.
    typed = sql_ok(c, '''WITH RECURSIVE t(k,total,seen) USING KEY (k,sum(total)) AS (
        VALUES (1,1::INTEGER,'anchor') UNION
        SELECT k,1,typeof(total) FROM t WHERE total<3
    ) SELECT total,seen FROM t''')
    assert len(typed.rows) == 1 and typed.rows[0][0] == 3
    assert sql_declared_type(c, typed.rows[0][1]) == ordinary.columns[0].logical_type
    assert typed.columns[0].logical_type == ordinary.columns[0].logical_type
    # This has no round limit: unchanged finalized values must end the distinct recursion.
    unchanged = sql_rows(c, '''WITH RECURSIVE t(k,v) USING KEY (k,min(v)) AS (
        VALUES (1,5),(2,8) UNION
        SELECT k,v+delta FROM t,(VALUES (0),(0),(2)) offsets(delta)
    ) SELECT * FROM t''')
    assert sorted(unchanged, key=lambda row: row[0]) == [(1,5),(2,8)]


def test_numeric_and_text_medians(relational_connection):
    c = relational_connection
    source = "(VALUES (1,9,'z'),(1,1,'a'),(1,4,'m'),(1,NULL,NULL),(2,2,'d'),(2,12,'b'),(2,20,'x'),(2,4,'f'),(3,NULL,NULL)) t(g,v,s)"
    assert unordered_equal(sql_rows(c, f'SELECT g,median(v),median(s) FROM {source} GROUP BY g'), [(1,4.,'m'),(2,8.,'d'),(3,None,None)])
    assert sql_rows(c, f'SELECT median(v),median(s) FROM {source} WHERE false') == ((None,None),)
