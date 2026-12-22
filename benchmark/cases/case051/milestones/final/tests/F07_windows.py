# feature: F07
"""Analytic windows observed through fully consumed public C API SQL results."""
import pytest

from F01_helpers import sql_ok, sql_rows
from F02_helpers import scalar_error
from F05_helpers import relational_connection


def test_partition_aggregates_and_default_frames(relational_connection):
    c = relational_connection
    sql_ok(c, 'CREATE TABLE w(g INTEGER,id INTEGER,k INTEGER,v INTEGER)')
    sql_ok(c, 'INSERT INTO w VALUES (1,3,4,7),(2,5,1,NULL),(1,1,1,2),(1,2,1,5),(2,4,1,11)')
    assert sql_rows(c, '''SELECT id,v,sum(v) OVER (PARTITION BY g),
        sum(v) OVER (PARTITION BY g ORDER BY k),
        count(*) OVER (PARTITION BY g ORDER BY k),
        count(v) OVER (PARTITION BY g ORDER BY k)
        FROM w ORDER BY id''') == (
        (1,2,14,7,2,2),(2,5,14,7,2,2),(3,7,14,14,3,3),
        (4,11,11,11,2,1),(5,None,11,11,2,1))
    assert sql_rows(c, 'SELECT sum(v) OVER () FROM w WHERE false') == ()


def test_ranking_peers_and_singleton(relational_connection):
    rows = sql_rows(relational_connection, '''SELECT g,k,
        row_number() OVER w,rank() OVER w,dense_rank() OVER w,
        cume_dist() OVER w,percent_rank() OVER w
        FROM (VALUES (1,10),(1,10),(1,30),(1,50),(1,50),(2,8)) t(g,k)
        WINDOW w AS (PARTITION BY g ORDER BY k) ORDER BY g,k''')
    assert len(rows) == 6
    assert sorted(r[2] for r in rows[:2]) == [1,2]
    assert rows[2][2] == 3
    assert sorted(r[2] for r in rows[3:5]) == [4,5]
    expected = [(1,10,1,1,.4,0.),(1,10,1,1,.4,0.),
                (1,30,3,2,.6,.5),(1,50,4,3,1.,.75),
                (1,50,4,3,1.,.75),(2,8,1,1,1.,0.)]
    for row, want in zip(rows, expected):
        assert (row[0],row[1],row[3],row[4]) == want[:4]
        assert row[5:] == pytest.approx(want[4:], rel=0, abs=1e-12)
    assert rows[-1][2] == 1


def test_navigation_offsets_frames_and_ignore_nulls(relational_connection):
    c = relational_connection
    source = '(VALUES (1,NULL::INTEGER),(2,10),(3,NULL),(4,30),(5,50)) t(i,v)'
    assert sql_rows(c, f'''SELECT i,lag(v) OVER w,lead(v) OVER w,
        lag(v,2,-7) OVER w,lead(v,2,-9) OVER w,
        lag(v IGNORE NULLS) OVER w,lead(v IGNORE NULLS) OVER w
        FROM {source} WINDOW w AS (ORDER BY i) ORDER BY i''') == (
        (1,None,10,-7,None,None,10),(2,None,None,-7,30,None,30),
        (3,10,30,None,50,10,30),(4,None,50,10,-9,10,50),
        (5,30,None,None,-9,30,None))
    assert sql_rows(c, f'''SELECT i,first_value(v) OVER w,last_value(v) OVER w,
        nth_value(v,2) OVER w,first_value(v IGNORE NULLS) OVER w,
        last_value(v IGNORE NULLS) OVER w,nth_value(v,2 IGNORE NULLS) OVER w
        FROM {source} WINDOW w AS (ORDER BY i ROWS BETWEEN 1 PRECEDING AND 1 FOLLOWING)
        ORDER BY i''') == (
        (1,None,10,10,10,10,None),(2,None,None,10,10,10,None),
        (3,10,30,None,10,30,30),(4,None,50,30,30,50,50),
        (5,30,50,50,30,50,50))
    assert sql_rows(c, '''SELECT g,i,lag(v) OVER w,lead(v) OVER w
        FROM (VALUES (1,1,8),(1,2,9),(2,1,40)) t(g,i,v)
        WINDOW w AS (PARTITION BY g ORDER BY i) ORDER BY g,i''') == (
        (1,1,None,9),(1,2,8,None),(2,1,None,None))


def test_frame_units_exclusions_and_invalid_specifications(relational_connection):
    c = relational_connection
    source = '(VALUES (1,1,2),(2,1,3),(3,4,7),(4,8,11),(5,8,13)) t(i,k,v)'
    assert sql_rows(c, f'''SELECT i,
        sum(v) OVER (ORDER BY i ROWS BETWEEN 1 PRECEDING AND 1 FOLLOWING),
        sum(v) OVER (ORDER BY k RANGE BETWEEN 3 PRECEDING AND CURRENT ROW),
        sum(v) OVER (ORDER BY k GROUPS BETWEEN 1 PRECEDING AND CURRENT ROW)
        FROM {source} ORDER BY i''') == ((1,5,5,5),(2,12,5,5),(3,21,12,12),(4,31,24,31),(5,24,24,31))
    assert sql_rows(c, f'''SELECT i,
        sum(v) OVER (ORDER BY k ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING EXCLUDE CURRENT ROW),sum(v) OVER (ORDER BY k ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING EXCLUDE GROUP),
        sum(v) OVER (ORDER BY k ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING EXCLUDE TIES)
        FROM {source}
        ORDER BY i''') == ((1,34,31,33),(2,33,31,34),(3,29,29,36),(4,25,12,23),(5,23,12,25))
    assert sql_rows(c, f'''SELECT i,sum(v) OVER (ORDER BY i ROWS BETWEEN CURRENT ROW AND 1 FOLLOWING),
        sum(v) OVER (ORDER BY i ROWS BETWEEN 1 FOLLOWING AND UNBOUNDED FOLLOWING)
        FROM {source} ORDER BY i''') == ((1,5,34),(2,10,31),(3,18,24),(4,24,13),(5,13,None))
    for bounds in ('UNBOUNDED FOLLOWING AND UNBOUNDED FOLLOWING',
                   'UNBOUNDED PRECEDING AND UNBOUNDED PRECEDING',
                   '1 FOLLOWING AND 1 PRECEDING','1 FOLLOWING AND CURRENT ROW',
                   'CURRENT ROW AND 1 PRECEDING'):
        scalar_error(c, f'SELECT sum(v) OVER (ORDER BY i ROWS BETWEEN {bounds}) FROM {source}', 'Parser')
    for ordering in ('k,i', 'CAST(k AS VARCHAR)'):
        scalar_error(c, f'''SELECT sum(v) OVER (ORDER BY {ordering}
            RANGE BETWEEN 1 PRECEDING AND CURRENT ROW) FROM {source}''', 'Binder')


def test_balanced_tiles_and_invalid_count(relational_connection):
    c = relational_connection
    assert sql_rows(c, '''SELECT g,i,ntile(3) OVER (PARTITION BY g ORDER BY i),
        ntile(12) OVER (PARTITION BY g ORDER BY i)
        FROM (SELECT 1 AS g,range AS i FROM range(8)
              UNION ALL SELECT 2,range FROM range(2)) t ORDER BY g,i''') == (
        (1,0,1,1),(1,1,1,2),(1,2,1,3),(1,3,2,4),(1,4,2,5),
        (1,5,2,6),(1,6,3,7),(1,7,3,8),(2,0,1,1),(2,1,2,2))
    for n in (0,-3):
        scalar_error(c, f'SELECT ntile({n}) OVER (ORDER BY i) FROM range(4) t(i)', 'Invalid Input')


def test_named_windows_qualify_and_invalid_placement(relational_connection):
    c = relational_connection
    source = '(VALUES (1,1,9),(1,2,3),(1,3,7),(2,4,5),(2,5,8)) t(g,id,v)'
    assert sql_rows(c, f'''SELECT g,id,row_number() OVER w AS rn,sum(v) OVER w AS running
        FROM {source} WINDOW w AS (PARTITION BY g ORDER BY v)
        QUALIFY rn<=2 AND running<12 ORDER BY g,rn''') == ((1,2,1,3),(1,3,2,10),(2,4,1,5))
    for query, category in (
        (f'SELECT sum(v) OVER absent FROM {source}', 'Parser'),
        (f'SELECT sum(row_number() OVER ()) OVER () FROM {source}', 'Binder'),
        (f'SELECT * FROM {source} WHERE row_number() OVER ()=1', 'Binder')):
        scalar_error(c, query, category)


def test_fill_positions_extrapolation_and_invalid_arguments(relational_connection):
    c = relational_connection
    # Unequal spacing and two slopes distinguish position interpolation from row interpolation.
    sql_ok(c, 'CREATE TABLE f(g INTEGER,x DOUBLE,y DOUBLE)')
    sql_ok(c, '''INSERT INTO f VALUES
        (1,-2,NULL),(1,0,4),(1,1,NULL),(1,4,12),(1,7,NULL),(1,10,7),(1,13,NULL),
        (2,1,NULL),(2,8,17),(2,20,NULL),(3,0,NULL),(3,9,NULL)''')
    expected = ((1,-2.,0.),(1,0.,4.),(1,1.,6.),(1,4.,12.),
                (1,7.,9.5),(1,10.,7.),(1,13.,4.5),(2,1.,17.),(2,8.,17.),
                (2,20.,17.),(3,0.,None),(3,9.,None))
    for direction in ('ASC','DESC'):
        rows = sql_rows(c, f'''SELECT g,x,fill(y ORDER BY x {direction}) OVER (PARTITION BY g)
            FROM f ORDER BY g,x''')
        assert len(rows) == len(expected)
        for row, want in zip(rows, expected):
            assert row[:2] == want[:2]
            if want[2] is None:
                assert row[2] is None
            else:
                assert row[2] == pytest.approx(want[2], rel=0, abs=1e-10)
    for expression in ('fill(y ORDER BY x,g)', 'fill(CAST(y AS VARCHAR) ORDER BY x)',
                       'fill(y ORDER BY CAST(x AS VARCHAR))'):
        scalar_error(c, f'SELECT {expression} OVER (PARTITION BY g) FROM f', 'Binder')
