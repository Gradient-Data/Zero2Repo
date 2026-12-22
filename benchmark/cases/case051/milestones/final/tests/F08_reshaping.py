# feature: F08
"""Relational reshaping through public SQL and C API results."""
from _helpers import unordered_equal
from F01_helpers import sql_ok, sql_rows, sql_failure
from F05_helpers import relational_connection


def test_pivot_categories_dimensions_and_aggregates(relational_connection):
    c = relational_connection
    sql_ok(c, 'CREATE TABLE p(g VARCHAR, k VARCHAR, d VARCHAR, v INTEGER)')
    sql_ok(c, "INSERT INTO p VALUES ('north','red','day',4),('north','red','day',7),"
           "('north','blue','night',3),('south','blue','day',9),('south','red','night',NULL)")
    explicit = sql_ok(c, "PIVOT p ON k IN ('red','blue','green') USING sum(v) GROUP BY g")
    names = tuple(col.name for col in explicit.columns)
    assert set(names) == {'g','red','blue','green'} and len(names) == 4
    assert unordered_equal([tuple(row[names.index(n)] for n in ('g','red','blue','green'))
                            for row in explicit.rows],
                           [('north',11,3,None),('south',None,9,None)])
    discovered = sql_ok(c, 'PIVOT p ON k USING sum(v) GROUP BY g')
    names = tuple(col.name for col in discovered.columns)
    assert set(names) == {'g','red','blue'} and len(names) == 3
    assert unordered_equal([tuple(row[names.index(n)] for n in ('g','red','blue'))
                            for row in discovered.rows], [('north',11,3),('south',None,9)])
    multi = sql_ok(c, "PIVOT p ON k IN ('red','blue'), d IN ('day','night') "
                   'USING sum(v) AS total, count(*) AS n GROUP BY g')
    names = tuple(col.name for col in multi.columns)
    wanted = ('g','red_day_total','red_day_n','red_night_total','red_night_n',
              'blue_day_total','blue_day_n','blue_night_total','blue_night_n')
    assert set(names) == set(wanted) and len(names) == len(wanted)
    assert unordered_equal([tuple(row[names.index(n)] for n in wanted) for row in multi.rows],
                           [('north',11,2,None,0,None,0,3,1),
                            ('south',None,0,None,1,9,1,None,0)])
    for expression, categories in [('sum(v)', "'red','red'"), ('cos(v)', "'red'"),
                                   ('sum(v + (SELECT 1))', "'red'"),
                                   ('sum(v + row_number() OVER ())', "'red'")]:
        sql_failure(c, f'SELECT * FROM p PIVOT({expression} FOR k IN ({categories}))')
    # Repeat exactly the discovered query after changing both values and categories.
    sql_ok(c, "INSERT INTO p VALUES ('north','violet','day',17),('north','red','day',5)")
    refreshed = sql_ok(c, 'PIVOT p ON k USING sum(v) GROUP BY g')
    names = tuple(col.name for col in refreshed.columns)
    assert set(names) == {'g','red','blue','violet'} and len(names) == 4
    assert unordered_equal([tuple(row[names.index(n)] for n in ('g','red','blue','violet'))
                            for row in refreshed.rows],
                           [('north',16,3,17),('south',None,9,None)])



def test_unpivot_aligned_groups_and_nulls(relational_connection):
    c = relational_connection
    sql_ok(c, 'CREATE TABLE u(id INTEGER, label VARCHAR,a INTEGER,b INTEGER,c INTEGER,d INTEGER)')
    sql_ok(c, "INSERT INTO u VALUES (1,'first',2,20,3,30),(2,'second',NULL,40,5,NULL),"
           "(3,'third',6,60,NULL,NULL)")
    single = 'SELECT id,label,c,d,source,value FROM u UNPIVOT {include} (value FOR source IN (a,b))'
    assert unordered_equal(sql_rows(c, single.format(include='')),
                           [(1,'first',3,30,'a',2),(1,'first',3,30,'b',20),
                            (2,'second',5,None,'b',40),(3,'third',None,None,'a',6),
                            (3,'third',None,None,'b',60)])
    assert unordered_equal(sql_rows(c, single.format(include='INCLUDE NULLS')),
                           [(1,'first',3,30,'a',2),(1,'first',3,30,'b',20),
                            (2,'second',5,None,'a',None),(2,'second',5,None,'b',40),
                            (3,'third',None,None,'a',6),(3,'third',None,None,'b',60)])
    grouped = ('SELECT id,label,source,x,y FROM u UNPIVOT {include} '
               '((x,y) FOR source IN ((a,b) AS early,(c,d) AS late))')
    assert unordered_equal(sql_rows(c, grouped.format(include='')),
                           [(1,'first','early',2,20),(1,'first','late',3,30),(3,'third','early',6,60)])
    assert unordered_equal(sql_rows(c, grouped.format(include='INCLUDE NULLS')),
                           [(1,'first','early',2,20),(1,'first','late',3,30),
                            (2,'second','early',None,40),(2,'second','late',5,None),
                            (3,'third','early',6,60),(3,'third','late',None,None)])
    sql_failure(c, 'SELECT * FROM u UNPIVOT ((x,y) FOR source IN ((a,b),c))')
    sql_failure(c, 'SELECT * FROM u UNPIVOT (value FOR source IN (a,label))')


def test_list_expansion_alignment_and_empty_inputs(relational_connection):
    c = relational_connection
    assert unordered_equal(sql_rows(c, '''SELECT id,unnest(xs) AS x FROM
        (VALUES (1,[4,4,NULL,8]),(2,[]::INTEGER[]),(3,NULL::INTEGER[]),
                (4,[9])) t(id,xs)'''), [(1,4),(1,4),(1,None),(1,8),(4,9)])
    for expression in ('[]::INTEGER[]', 'NULL::INTEGER[]'):
        assert sql_rows(c, f'SELECT 77,unnest({expression})') == ()
    assert unordered_equal(sql_rows(c, '''SELECT id,unnest(a),unnest(b) FROM
        (VALUES (1,[2,3,4],[20]),(2,[5],[50,60]),
                (3,[]::INTEGER[],[70,80]),(4,[9],NULL::INTEGER[]),
                (5,[]::INTEGER[],NULL::INTEGER[])) t(id,a,b)'''),
        [(1,2,20),(1,3,None),(1,4,None),(2,5,50),(2,None,60),
         (3,None,70),(3,None,80),(4,9,None)])


def test_struct_and_recursive_expansion_depth(relational_connection):
    c = relational_connection
    expanded = sql_ok(c, "SELECT id,unnest(s) FROM (VALUES (1,{'code':7,'note':'oak'}),"
                      "(2,{'code':NULL,'note':'elm'})) t(id,s)")
    assert tuple(col.name for col in expanded.columns) == ('id','code','note')
    assert unordered_equal(expanded.rows, [(1,7,'oak'),(2,None,'elm')])
    nested = '[[[2,3],[]],[[5],[7,7]]]'
    for depth, expected in [(1,[(((2,3),()),),(((5,),(7,7)),)]),
                            (2,[((2,3),),((),),((5,),),((7,7),)]),
                            (3,[(2,),(3,),(5,),(7,),(7,)])]:
        result = sql_ok(c, f'SELECT unnest({nested},max_depth := {depth}) AS x')
        assert unordered_equal(result.rows, expected)
        logical = result.columns[0].logical_type
        for _ in range(3-depth):
            assert logical.name == 'LIST'
            logical = logical.children[0][1]
        assert logical.name == 'INTEGER'
    assert unordered_equal(sql_rows(c, f'SELECT unnest({nested},recursive := true)'),
                           [(2,),(3,),(5,),(7,),(7,)])
    mixed = "[{'outer_id':4,'detail':{'score':8,'tag':'a'}},{'outer_id':9,'detail':{'score':NULL,'tag':'b'}}]"
    full = sql_ok(c, f'SELECT unnest({mixed},recursive := true)')
    assert tuple(col.name for col in full.columns) == ('outer_id','score','tag')
    assert unordered_equal(full.rows, [(4,8,'a'),(9,None,'b')])
    limited = sql_ok(c, f'SELECT unnest({mixed},max_depth := 2)')
    assert tuple(col.name for col in limited.columns) == ('outer_id','detail')
    assert limited.columns[1].logical_type.name == 'STRUCT'
    # Read the depth-limited nested fields through SQL rather than stringifying them.
    assert unordered_equal(sql_rows(c, f'''SELECT outer_id,detail.score,detail.tag
        FROM (SELECT unnest({mixed},max_depth := 2))'''), [(4,8,'a'),(9,None,'b')])
