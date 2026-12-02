# feature: F05
from collections import Counter
import datetime as dt
import math

from _helpers import unordered_equal, TemporalValue
from F01_helpers import sql_ok, sql_rows
from F02_helpers import scalar_error
from F05_helpers import relational_connection


def test_projection_filter_and_column_sets(relational_connection):
    c = relational_connection
    sql_ok(c, 'CREATE TABLE plants(id INTEGER, leaf INTEGER, label VARCHAR)')
    sql_ok(c, "INSERT INTO plants VALUES (1,4,'oak'),(2,7,'elm'),(2,7,'elm'),(3,NULL,'ash')")
    r = sql_ok(c, 'SELECT * FROM plants')
    assert [(x.name,x.logical_type.name) for x in r.columns] == [('id','INTEGER'),('leaf','INTEGER'),('label','VARCHAR')]
    assert unordered_equal(r.rows, [(1,4,'oak'),(2,7,'elm'),(2,7,'elm'),(3,None,'ash')])
    assert unordered_equal(sql_rows(c, 'SELECT DISTINCT p.id+10 AS shifted, p.label FROM (SELECT * FROM plants WHERE leaf > 4) p'), [(12,'elm')])
    r = sql_ok(c, 'SELECT * EXCLUDE(label) REPLACE(leaf+2 AS leaf) RENAME(id AS plant_id) FROM plants WHERE id=1')
    assert [x.name for x in r.columns] == ['plant_id','leaf']
    assert r.rows == ((1,6),)
    r = sql_ok(c, "SELECT COLUMNS('^l') FROM plants WHERE id=3")
    assert [x.name for x in r.columns] == ['leaf','label']
    assert r.rows == ((None,'ash'),)
    assert sql_rows(c, 'SELECT v*3 AS tripled FROM (VALUES (5),(9)) x(v) WHERE v<8') == ((15,),)
    error = scalar_error(c, 'SELECT missing FROM plants', 'Binder')
    assert error['name'] == 'missing'
    assert error['error_subtype'] == 'COLUMN_NOT_FOUND'
    for query in ('SELECT * EXCLUDE(missing) FROM plants',
                  'SELECT * REPLACE(1 AS missing) FROM plants'):
        scalar_error(c, query, 'Binder')


def test_order_limit_and_offset(relational_connection):
    c = relational_connection
    source = '(VALUES (2,3),(1,2),(1,5),(NULL,8),(2,NULL)) t(a,b)'
    assert sql_rows(c, f'SELECT * FROM {source} ORDER BY a ASC NULLS FIRST, b DESC NULLS LAST') == ((None,8),(1,5),(1,2),(2,3),(2,None))
    ordered = f'SELECT * FROM {source} ORDER BY a DESC NULLS LAST, b ASC NULLS FIRST'
    expected = ((2,None),(2,3),(1,2),(1,5),(None,8))
    assert sql_rows(c, ordered) == expected
    for limit, offset in [(2,1),(0,0),(8,3),(2,9)]:
        assert sql_rows(c, ordered+f' LIMIT {limit} OFFSET {offset}') == expected[offset:offset+limit]
    assert sql_rows(c, ordered+' OFFSET 2') == expected[2:]
    for tail in ('LIMIT -1','OFFSET -1'):
        scalar_error(c, ordered+' '+tail, 'Binder')


def test_inner_outer_cross_and_shared_columns(relational_connection):
    c = relational_connection
    sql_ok(c, 'CREATE TABLE lhs(k INTEGER, a INTEGER)')
    sql_ok(c, 'CREATE TABLE rhs(k INTEGER, b INTEGER)')
    sql_ok(c, 'INSERT INTO lhs VALUES (1,10),(2,20),(2,21),(NULL,40)')
    sql_ok(c, 'INSERT INTO rhs VALUES (2,200),(2,201),(3,300),(NULL,400)')
    matches = [(2,a,2,b) for a in (20,21) for b in (200,201)]
    left = [(1,10,None,None),(None,40,None,None)]
    right = [(None,None,3,300),(None,None,None,400)]
    for join, extra in [('INNER',[]),('LEFT',left),('RIGHT',right),('FULL',left+right)]:
        assert unordered_equal(sql_rows(c, f'SELECT lhs.k,a,rhs.k,b FROM lhs {join} JOIN rhs ON lhs.k=rhs.k'), matches+extra)
    assert unordered_equal(sql_rows(c, 'SELECT a,b FROM lhs CROSS JOIN rhs'), [(a,b) for a in (10,20,21,40) for b in (200,201,300,400)])
    assert unordered_equal(sql_rows(c, 'SELECT a,b FROM lhs JOIN rhs ON lhs.k < rhs.k AND a=20'), [(20,300)])
    for clause in ('JOIN rhs USING(k)','NATURAL JOIN rhs'):
        r = sql_ok(c, 'SELECT * FROM lhs '+clause)
        names = [x.name for x in r.columns]
        assert Counter(names) == Counter(['k','a','b'])
        positions = [names.index(name) for name in ('k','a','b')]
        assert unordered_equal([tuple(row[i] for i in positions) for row in r.rows],
                               [(2,a,b) for a in (20,21) for b in (200,201)])
    # Every relation contributes to a composed join, beyond a single binary join.
    assert unordered_equal(sql_rows(c, '''SELECT l.a,r.b,s.b,t.b FROM lhs l
        JOIN rhs r ON l.k=r.k
        JOIN rhs s ON s.k=r.k AND s.b>r.b
        JOIN rhs t ON t.k=l.k+1 AND t.b>s.b'''),
        [(20,200,201,300),(21,200,201,300)])
    query = 'SELECT k FROM lhs JOIN rhs ON lhs.k=rhs.k'
    error = scalar_error(c, query, 'Binder')
    assert int(error['position']) == query.index('k')


def test_semi_anti_preserve_left_occurrences(relational_connection):
    c = relational_connection
    source = '(VALUES (1),(2),(2),(3),(NULL)) l(k)'
    right = '(VALUES (2),(2),(4),(NULL)) r(k)'
    for join, expected in [('SEMI',[(2,),(2,)]),('ANTI',[(1,),(3,),(None,)])]:
        r = sql_ok(c, f'SELECT l.* FROM {source} {join} JOIN {right} ON l.k=r.k')
        assert [x.name for x in r.columns] == ['k']
        assert unordered_equal(r.rows, expected)


def test_asof_directions_and_outer_rows(relational_connection):
    c = relational_connection
    left = "(VALUES ('a',4),('a',5),('a',0),('a',10),('b',4),('c',4)) l(g,t)"
    right = "(VALUES ('a',2,12),('a',5,15),('a',8,18),('b',3,23),('b',6,26)) r(g,t,v)"
    expected = {
        '>=':[('a',4,12),('a',5,15),('a',0,None),('a',10,18),('b',4,23),('c',4,None)],
        '>':[('a',4,12),('a',5,12),('a',0,None),('a',10,18),('b',4,23),('c',4,None)],
        '<=':[('a',4,15),('a',5,15),('a',0,12),('a',10,None),('b',4,26),('c',4,None)],
        '<':[('a',4,15),('a',5,18),('a',0,12),('a',10,None),('b',4,26),('c',4,None)],
    }
    for op, rows in expected.items():
        for kind in ('ASOF JOIN','ASOF LEFT JOIN'):
            actual = sql_rows(c, f'SELECT l.g,l.t,r.v FROM {left} {kind} {right} ON l.g=r.g AND l.t {op} r.t')
            assert unordered_equal(actual, rows if kind == 'ASOF LEFT JOIN' else [r for r in rows if r[2] is not None])


def test_positional_alignment_and_excess(relational_connection):
    c = relational_connection
    for left, right, expected in [
        ('(VALUES (30),(10),(20))','(VALUES (8),(4))',[(10,8),(20,4),(30,None)]),
        ('(VALUES (30),(10))','(VALUES (8),(4),(6))',[(10,8),(30,6),(None,4)]),
    ]:
        query = f'SELECT l.x,r.y FROM (SELECT x FROM {left} t(x) ORDER BY x) l POSITIONAL JOIN (SELECT y FROM {right} t(y) ORDER BY y DESC) r'
        assert unordered_equal(sql_rows(c, query), expected)


def test_set_multiplicities_nulls_and_name_alignment(relational_connection):
    c = relational_connection
    left, right = 'VALUES (1),(1),(1),(2),(NULL),(NULL)', 'VALUES (1),(1),(3),(NULL)'
    cases = [('UNION',[(1,),(2,),(3,),(None,)]),
             ('UNION ALL',[(1,)]*5+[(2,),(3,)]+[(None,)]*3),
             ('INTERSECT',[(1,),(None,)]),('INTERSECT ALL',[(1,),(1,),(None,)]),
             ('EXCEPT',[(2,)]),('EXCEPT ALL',[(1,),(2,),(None,)])]
    for op, expected in cases:
        assert unordered_equal(sql_rows(c, f'{left} {op} {right}'), expected)
    r = sql_ok(c, "SELECT 1 AS a, 'x' AS b UNION ALL BY NAME SELECT 'y' AS b, 2 AS c")
    names = [x.name for x in r.columns]
    assert Counter(names) == Counter(['a','b','c'])
    positions = [names.index(name) for name in ('a','b','c')]
    assert unordered_equal([tuple(row[i] for i in positions) for row in r.rows],
                           [(1,'x',None),(None,'y',2)])
    assert unordered_equal(sql_rows(c, 'SELECT 1 AS a UNION BY NAME SELECT 1 AS a'), [(1,)])
    scalar_error(c, 'SELECT 1 UNION SELECT 1,2', 'Binder')
    scalar_error(c, "SELECT 1 UNION SELECT {'x': 2}", 'Conversion')


def test_subqueries_nulls_cardinality_and_correlation(relational_connection):
    c = relational_connection
    assert sql_rows(c, 'SELECT (SELECT 17), (SELECT 1 WHERE false)') == ((17,None),)
    scalar_error(c, 'SELECT (SELECT x FROM (VALUES (1),(2)) t(x))', 'Invalid Input')
    assert sql_rows(c, '''SELECT x, EXISTS(SELECT 1 FROM (VALUES (2),(NULL)) r(y) WHERE y=x),
        NOT EXISTS(SELECT 1 FROM (VALUES (2),(NULL)) r(y) WHERE y=x),
        x IN (SELECT y FROM (VALUES (2),(NULL)) r(y)),
        x NOT IN (SELECT y FROM (VALUES (2),(NULL)) r(y))
        FROM (VALUES (1),(2),(NULL)) l(x) ORDER BY x NULLS LAST''') == ((1,False,True,None,None),(2,True,False,True,False),(None,False,True,None,None))
    assert sql_rows(c, '''SELECT x, (SELECT (SELECT x+y FROM (VALUES (3)) inner_scope(y)))
        FROM (VALUES (2),(7)) outer_scope(x) ORDER BY x''') == ((2,5),(7,10))
    assert unordered_equal(sql_rows(c, '''SELECT x,y FROM (VALUES (2),(4)) l(x),
        LATERAL (SELECT x+v AS y FROM (VALUES (1),(3)) r(v) WHERE v<x) q'''), [(2,3),(4,5),(4,7)])
    assert sql_rows(c, 'SELECT x, (SELECT y FROM (VALUES (2,20),(4,40)) r(k,y) WHERE k=x) FROM (VALUES (2),(4),(6)) l(x) ORDER BY x') == ((2,20),(4,40),(6,None))


def test_common_tables_scope_and_recursive_multiplicity(relational_connection):
    c = relational_connection
    r = sql_ok(c, '''WITH q(alias) AS (VALUES (3),(5))
        SELECT a.alias AS first, b.alias AS second FROM q a, q b''')
    assert [x.name for x in r.columns] == ['first','second']
    assert unordered_equal(r.rows, [(3,3),(3,5),(5,3),(5,5)])
    assert sql_rows(c, '''WITH q(x) AS (VALUES (7)) SELECT x,
        (WITH q(x) AS (VALUES (11)) SELECT x FROM q) FROM q''') == ((7,11),)
    for union, expected in [('UNION ALL',[(1,),(1,),(2,),(2,),(3,),(3,)]),('UNION',[(1,),(2,),(3,)])]:
        assert unordered_equal(sql_rows(c, f'''WITH RECURSIVE q(n) AS
            (VALUES (1),(1) {union} SELECT n+1 FROM q WHERE n<3) SELECT n FROM q'''), expected)
    assert sql_rows(c, '''WITH RECURSIVE q(n) AS (VALUES (1) UNION SELECT n FROM q) SELECT n FROM q''') == ((1,),)
    scalar_error(c, 'WITH RECURSIVE q(n) AS (VALUES (1) UNION ALL SELECT n FROM absent_cte) SELECT * FROM q', 'Catalog')
    scalar_error(c, "WITH RECURSIVE q(n) AS (VALUES (1) UNION ALL SELECT {'x': n} FROM q WHERE n<2) SELECT * FROM q", 'Conversion')


def test_keyed_recursion_replacement_and_accumulation(relational_connection):
    c = relational_connection
    for union in ('UNION ALL','UNION'):
        assert unordered_equal(sql_rows(c, f'''WITH RECURSIVE q(k,v) USING KEY(k) AS
            (VALUES (1,0),(2,1) {union} SELECT k,v+2 FROM q WHERE v<5)
            SELECT * FROM q'''), [(1,6),(2,5)])
    assert sql_rows(c, '''WITH RECURSIVE q(k,v) USING KEY(k) AS
        (VALUES (1,0) UNION ALL SELECT d.k+1, d.v+a.v+1
         FROM q d JOIN recurring.q a ON a.k=1 WHERE d.k<4)
        SELECT * FROM q ORDER BY k''') == ((1,0),(2,1),(3,2),(4,3))
    assert unordered_equal(sql_rows(c, '''WITH RECURSIVE q(k,v) USING KEY(k) AS
        (VALUES (1,0),(2,3) UNION SELECT k,CASE WHEN v<2 THEN v+1 ELSE v END FROM q)
        SELECT * FROM q'''), [(1,2),(2,3)])


def test_integer_and_temporal_ranges(relational_connection):
    c = relational_connection
    for function, args, values in [
        ('range','5',[0,1,2,3,4]),('generate_series','5',[0,1,2,3,4,5]),
        ('range','2,8,2',[2,4,6]),('generate_series','2,8,2',[2,4,6,8]),
        ('range','8,2,-2',[8,6,4]),('generate_series','8,2,-2',[8,6,4,2]),
        ('range','2,8,-1',[]),('generate_series','8,2,1',[]),
        ('range','4,4',[]),('generate_series','4,4',[4]),
        # Nonempty two-argument forms distinguish a default step of one from
        # other positive steps; equal endpoints cannot establish that default.
        ('range','2,6',[2,3,4,5]),('generate_series','2,6',[2,3,4,5,6]),
    ]:
        assert sql_rows(c, f'SELECT * FROM {function}({args})') == tuple((v,) for v in values)
    for function in ('range','generate_series'):
        scalar_error(c, f'SELECT * FROM {function}(1,5,0)', 'Binder')
    for function, expected in [('range',['2024-02-27','2024-02-29']),('generate_series',['2024-02-27','2024-02-29','2024-03-02'])]:
        assert sql_rows(c, f"SELECT CAST(x AS DATE) FROM {function}(DATE '2024-02-27',DATE '2024-03-02',INTERVAL '2 days') t(x)") == tuple(
            (TemporalValue((dt.date.fromisoformat(v)-dt.date(1970,1,1)).days, 'days'),) for v in expected)
    assert sql_rows(c, "SELECT x FROM generate_series(TIMESTAMP '2024-01-02 03:00:00',TIMESTAMP '2024-01-02 01:00:00',INTERVAL '-1 hour') t(x)") == tuple(
        (TemporalValue((dt.datetime(2024,1,2,h)-dt.datetime(1970,1,1)) // dt.timedelta(microseconds=1), 'microseconds'),)
        for h in (3,2,1))


def test_fixed_size_sampling_occurrences_and_uniformity(relational_connection):
    c = relational_connection
    # The original fast path rounds replacement counts, so equal inclusion
    # probabilities are not promised. Size and occurrence guarantees still hold.
    for n, size in ((10,3),(23,7),(23,16)):
        rows = sql_rows(c, f'SELECT * FROM range({n}) t(id) USING SAMPLE reservoir({size} ROWS)')
        ids = [r[0] for r in rows]
        assert len(ids) == size and len(set(ids)) == size
        assert set(ids) <= set(range(n))
    # Bound concentration independently of any equal-inclusion assumption.
    # Under maximum subset probability <= 1/2, conditioning on one occurrence
    # and union-bounding over 512 candidates gives false rejection probability
    # <= 512*exp(-2*511*(384/511-0.5)**2) < 5e-26 (Hoeffding).
    subsets = Counter()
    for _ in range(512):
        ids = [row[0] for row in sql_rows(c,
            'SELECT * FROM range(10) USING SAMPLE reservoir(3 ROWS)')]
        assert len(ids) == 3 and len(set(ids)) == 3
        assert set(ids) <= set(range(10))
        subsets[tuple(sorted(ids))] += 1
    assert max(subsets.values()) <= 384, subsets
    n = 10
    for requested, expected in [(0,[]),(20,[(i,) for i in range(n)])]:
        assert unordered_equal(sql_rows(c, f'SELECT * FROM range({n}) USING SAMPLE reservoir({requested} ROWS)'), expected)
    # Identical values remain distinct input occurrences, rather than a set.
    assert sql_rows(c, 'SELECT * FROM (VALUES (7),(7),(7),(7)) t(x) USING SAMPLE reservoir(3 ROWS)') == ((7,),(7,),(7,))
    scalar_error(c, 'SELECT * FROM range(10) USING SAMPLE reservoir(-1 ROWS)', 'Parser')

def test_percentage_sampling_probability_and_independence(relational_connection):
    c = relational_connection
    # For each p: 1600 samples, 8 marginal + 28 pair + 9 size frequencies. Hoeffding
    # gives a simultaneous false-rejection bound <= 180 exp(-32) < 3e-12.
    trials, n = 1600, 8
    for percentage in (25,70):
        counts, pairs, sizes = Counter(), Counter(), Counter()
        for _ in range(trials):
            ids = [row[0] for row in sql_rows(c, f'SELECT * FROM range({n}) t(id) USING SAMPLE bernoulli({percentage} PERCENT)')]
            assert len(ids) == len(set(ids)) and set(ids) <= set(range(n))
            chosen = set(ids)
            counts.update(chosen)
            sizes[len(chosen)] += 1
            pairs.update((i,j) for i in chosen for j in chosen if i<j)
        p = percentage/100
        assert all(abs(counts[i]/trials-p) <= .10 for i in range(n)), counts
        assert all(abs(pairs[i,j]/trials-p*p) <= .10 for i in range(n) for j in range(i+1,n)), pairs
        assert all(abs(sizes[k]/trials - math.comb(n,k)*p**k*(1-p)**(n-k)) <= .10
                   for k in range(n+1)), sizes
    assert sql_rows(c, 'SELECT * FROM range(8) USING SAMPLE bernoulli(0 PERCENT)') == ()
    assert unordered_equal(sql_rows(c, 'SELECT * FROM range(8) USING SAMPLE bernoulli(100 PERCENT)'), [(i,) for i in range(8)])
    for percentage in (-1,101):
        scalar_error(c, f'SELECT * FROM range(8) USING SAMPLE bernoulli({percentage} PERCENT)', 'Parser')


def test_ordinality_before_filter_and_per_enclosing_row(relational_connection):
    c = relational_connection
    r = sql_ok(c, 'SELECT * FROM range(10,10010,2) WITH ORDINALITY t(value,pos) WHERE value>=10004 ORDER BY value')
    assert [x.name for x in r.columns] == ['value','pos']
    assert r.rows == ((10004,4998),(10006,4999),(10008,5000))
    assert sql_rows(c, '''SELECT id,value,pos FROM (VALUES (1,[5,8,9]),(2,[4,7])) t(id,items),
        LATERAL unnest(items) WITH ORDINALITY u(value,pos) WHERE value>=7 ORDER BY id,pos''') == ((1,8,2),(1,9,3),(2,7,2))
