# feature: F03
import ast

import pytest

from _helpers import UnionValue
from F01_helpers import session_database, sql_ok, sql_rows, sql_failure
from F02_helpers import scalar_row, scalar_error
from F03_helpers import (geometry_wkt, geometry_wkb, point_binary,
                         collection_binary, binary_geometry_sql)


@pytest.fixture
def c():
    with session_database() as database:
        connection = database.connect()
        sql_ok(connection, 'SET errors_as_json=true')
        yield connection


def test_nested_categories_and_validity(c):
    result = sql_ok(c, """SELECT [3,NULL,1]::INTEGER[], [7,2]::INTEGER[2],
        {'items':[{'n':4},{'n':NULL}], 'missing':NULL::VARCHAR},
        map(['r'], [[8,NULL]]),
        union_value(n := 5)::UNION(n INTEGER, s VARCHAR),
        NULL::VARIANT, NULL::INTEGER[], []::INTEGER[], [NULL]::INTEGER[],
        NULL::INTEGER[2], NULL::STRUCT(a INTEGER), NULL::MAP(VARCHAR,INTEGER),
        NULL::UNION(n INTEGER,s VARCHAR)""")
    assert [col.logical_type.name for col in result.columns] == [
        'LIST','ARRAY','STRUCT','MAP','UNION','VARIANT','LIST','LIST','LIST',
        'ARRAY','STRUCT','MAP','UNION']
    row = result.rows[0]
    assert row[:2] == ((3,None,1),(7,2))
    fields = dict(row[2].fields)
    assert set(fields) == {'items','missing'} and fields['missing'] is None
    assert tuple(dict(item.fields) for item in fields['items']) == ({'n':4},{'n':None})
    assert dict(row[3].entries) == {'r':(8,None)}
    assert row[4:] == (UnionValue(0,'n',5),None,None,(),(None,),None,None,None,None)
    assert scalar_row(c, "([{'v':[11,NULL]}]::VARIANT)[1].v[1]::INTEGER") == (11,)


def test_list_array_construction_access_and_length(c):
    result = sql_ok(c, 'SELECT [2::SMALLINT,9::BIGINT,NULL], [2,9,NULL]::INTEGER[3]')
    assert result.rows == (((2,9,None),(2,9,None)),)
    assert result.columns[0].logical_type.children[0][1].name == 'BIGINT'
    assert result.columns[1].logical_type.array_size == 3
    assert result.columns[1].logical_type.children[0][1].name == 'INTEGER'
    for expression in ('[12,7,4]', '[12,7,4]::INTEGER[3]'):
        assert scalar_row(c, ','.join(f'({expression})[{i}]' for i in (1,2,3,-1,-3,0,4,-4))) == (12,7,4,4,12,None,None,None)
    for expression in ('[1,2]::INTEGER[3]', '[1,2,3,4]::INTEGER[3]'):
        scalar_error(c, 'SELECT '+expression, 'Conversion')


def test_list_operations_and_membership(c):
    assert scalar_row(c, """list_slice([9,4,7,2],2,3),
        list_concat([9,NULL],[4,7]), list_reverse([9,NULL,4]),
        flatten([[9,NULL],[],[4,7]]),
        list_transform([9,NULL,4], lambda x: x*2),
        list_filter([9,NULL,4,7], lambda x: x>5)""") == ((4,7),(9,None,4,7),(4,None,9),(9,None,4,7),(18,None,8),(9,7))
    for direction, nulls, expected in [
        ('ASC','NULLS FIRST',[None,2,4,9]),('ASC','NULLS LAST',[2,4,9,None]),
        ('DESC','NULLS FIRST',[None,9,4,2]),('DESC','NULLS LAST',[9,4,2,None])]:
        assert scalar_row(c, f"list_sort([4,NULL,9,2],'{direction}','{nulls}')") == (tuple(expected),)
    distinct = scalar_row(c, 'list_distinct([4,NULL,9,4,2,NULL,9])')[0]
    assert len(distinct) == 3 and set(distinct) == {2,4,9}
    assert scalar_row(c, """list_distinct([]::INTEGER[]), list_distinct([NULL]::INTEGER[]),
        list_contains([4,NULL,9],9), list_contains([4,NULL,9],2),
        list_contains([]::INTEGER[],2), list_contains([NULL]::INTEGER[],2),
        list_contains([4,9],NULL), list_contains(NULL::INTEGER[],4)""") == ((),(),True,False,False,False,None,None)


def test_list_reduction_order_initial_and_null(c):
    assert scalar_row(c, """list_reduce([20,3,2],lambda a,b: a-b),
        list_reduce([20,3,2],lambda a,b: a-b,100),
        list_reduce([7],lambda a,b: a-b), list_reduce([7],lambda a,b: a-b,100),
        list_reduce([]::INTEGER[],lambda a,b: a-b,100),
        list_reduce(NULL::INTEGER[],lambda a,b: a-b),
        list_reduce(NULL::INTEGER[],lambda a,b: a-b,100)""") == (15,75,7,93,100,None,None)
    sql_failure(c, 'SELECT list_reduce([]::INTEGER[],lambda a,b: a-b)')


def test_struct_fields_replacement_and_null(c):
    result = sql_ok(c, "SELECT {'count':7,'label':'oak','missing':NULL::DOUBLE} s")
    assert dict(result.rows[0][0].fields) == {'count':7,'label':'oak','missing':None}
    assert {n:t.name for n,t in result.columns[0].logical_type.children} == {'count':'INTEGER','label':'VARCHAR','missing':'DOUBLE'}
    updated_result = sql_ok(c, """SELECT struct_update({'count':7,'label':'oak','missing':NULL::DOUBLE,'keep':'ash'}, count:=12, label:='birch'),
        ({'count':7,'missing':NULL::INTEGER}).count,
        ({'count':7,'missing':NULL::INTEGER}).missing,
        {'count':NULL::INTEGER} IS NULL, NULL::STRUCT(count INTEGER) IS NULL""")
    updated, count, missing, null_fields, null_struct = updated_result.rows[0]
    assert dict(updated.fields) == {'count':12,'label':'birch','missing':None,'keep':'ash'}
    assert {n:t.name for n,t in updated_result.columns[0].logical_type.children} == {
        'count':'INTEGER','label':'VARCHAR','missing':'DOUBLE','keep':'VARCHAR'}
    assert (count,missing,null_fields,null_struct) == (7,None,False,True)
    scalar_error(c, "SELECT ({'count':7}).absent", 'Binder')


def test_typed_maps_lookup_entries_and_invalid_keys(c):
    result = sql_ok(c, "SELECT map(['oak','ash'],[8,NULL])")
    assert len(result.rows[0][0].entries) == 2
    assert dict(result.rows[0][0].entries) == {'oak':8,'ash':None}
    assert [(n,t.name) for n,t in result.columns[0].logical_type.children] == [('key','VARCHAR'),('value','INTEGER')]
    keys, values, entries, hit, nullvalue, missing = scalar_row(c, """map_keys(m),map_values(m),map_entries(m),m['oak'],m['ash'],m['elm']
        FROM (SELECT map(['oak','ash'],[8,NULL]) m)""")
    assert len(keys) == len(values) == len(entries) == 2
    assert dict(zip(keys,values)) == {'oak':8,'ash':None}
    assert {dict(e.fields)['key']:dict(e.fields)['value'] for e in entries} == {'oak':8,'ash':None}
    assert (hit,nullvalue,missing) == (8,None,None)
    for expression in ("map(['oak','oak'],[1,2])", "map([NULL::VARCHAR],[1])", "map(['oak','ash'],[1])"):
        scalar_error(c, 'SELECT '+expression, 'Invalid Input')


def test_tagged_unions_active_inactive_and_unknown(c):
    sql_ok(c, 'CREATE TABLE tagged(id INTEGER,u UNION(n INTEGER,s VARCHAR))')
    sql_ok(c, "INSERT INTO tagged VALUES (1,union_value(n:=17)),(2,union_value(s:='elm')),(3,union_value(n:=NULL::INTEGER)),(4,NULL)")
    result = sql_ok(c, 'SELECT u FROM tagged ORDER BY id')
    assert result.rows == ((UnionValue(0,'n',17),),(UnionValue(1,'s','elm'),),(UnionValue(0,'n',None),),(None,))
    assert [(n,t.name) for n,t in result.columns[0].logical_type.children] == [('n','INTEGER'),('s','VARCHAR')]
    assert sql_rows(c, 'SELECT union_tag(u)::VARCHAR,union_extract(u,\'n\'),union_extract(u,\'s\') FROM tagged ORDER BY id') == (('n',17,None),('s',None,'elm'),('n',None,None),(None,None,None))
    scalar_error(c, "SELECT union_extract(u,'missing') FROM tagged", 'Binder')


def test_variant_heterogeneous_rows_extraction_and_casts(c):
    sql_ok(c, 'CREATE TABLE variants(id INTEGER,v VARIANT)')
    sql_ok(c, """INSERT INTO variants VALUES (1,19::VARIANT),(2,'cedar'::VARIANT),
        (3,[7,NULL,2]::VARIANT),(4,{'items':[13,5],'flag':true}::VARIANT),(5,NULL)""")
    assert sql_rows(c, """SELECT CASE id WHEN 1 THEN v::INTEGER END,
        CASE id WHEN 2 THEN v::VARCHAR END,
        CASE id WHEN 3 THEN v::INTEGER[] END,
        CASE id WHEN 4 THEN v.items[2]::INTEGER END,
        CASE id WHEN 4 THEN v.flag::BOOLEAN END,
        v.absent::INTEGER, v IS NULL FROM variants ORDER BY id""") == (
        (19,None,None,None,None,None,False), (None,'cedar',None,None,None,None,False),
        (None,None,(7,None,2),None,None,None,False), (None,None,None,5,True,None,False),
        (None,None,None,None,None,None,True))
    assert scalar_row(c, "(12::VARIANT)::INTEGER, ([4,9]::VARIANT)[3]::INTEGER") == (12,None)
    scalar_error(c, "SELECT v::INTEGER FROM variants WHERE id=2", 'Conversion')


def test_variant_text_path_depth_boundary(c):
    for wrapper in ('[v]', "{'x':v}", "CASE WHEN d%2=0 THEN [v]::VARIANT ELSE {'x':v}::VARIANT END"):
        prefix = f"WITH RECURSIVE t(d,v) AS (SELECT 0, 1::VARIANT UNION ALL SELECT d+1, {wrapper}::VARIANT FROM t WHERE d<"
        text = sql_rows(c, prefix+'127) SELECT v::VARCHAR FROM t WHERE d=127')[0][0]
        value = ast.literal_eval(text)
        for depth in range(127,0,-1):
            object_level = wrapper == "{'x':v}" or (wrapper.startswith('CASE') and (depth-1)%2==1)
            if object_level:
                assert isinstance(value,dict) and set(value) == {'x'}
                value = value['x']
            else:
                assert isinstance(value,list) and len(value) == 1
                value = value[0]
        assert value == 1
        scalar_error(c, prefix+'128) SELECT v::VARCHAR FROM t WHERE d=128', 'Invalid Input')
    # A wide, shallow value must not be confused with a deep path.
    text = scalar_row(c, 'range(1024)::VARIANT::VARCHAR')[0]
    assert ast.literal_eval(text) == list(range(1024))
    assert ast.literal_eval(scalar_row(c, "{'x':[3,8]}::VARIANT::VARCHAR")[0]) == {'x':[3,8]}


def test_geometry_kinds_dimensions_empty_and_interchange(c):
    wkts = [
        'POINT (-1.5 2.25)', 'POINT Z (1 2 8)', 'POINT M (1 2 9)', 'POINT ZM (1 2 8 9)',
        'LINESTRING (3 4, -1 6, 8 2)', 'POLYGON ((0 0, 5 0, 5 4, 0 0), (1 1, 2 1, 1 2, 1 1))',
        'MULTIPOINT (1 2, 8 4)', 'MULTILINESTRING ((1 2, 3 4), (8 9, 4 5))',
        'MULTIPOLYGON (((0 0, 3 0, 0 3, 0 0)), ((5 5, 7 5, 5 7, 5 5)))',
        'GEOMETRYCOLLECTION (POINT (7 3), LINESTRING (4 2, 8 9))',
        'GEOMETRYCOLLECTION ZM (POINT ZM (1 2 3 4), LINESTRING ZM (4 5 6 7, 8 9 10 11))']
    wkts += [kind+' EMPTY' for kind in ('POINT','LINESTRING','POLYGON','MULTIPOINT','MULTILINESTRING','MULTIPOLYGON','GEOMETRYCOLLECTION')]
    for wkt in wkts:
        expected = geometry_wkt(wkt)
        text, binary, roundtext = scalar_row(c, f"ST_AsText(g),ST_AsWKB(g),ST_AsText(ST_GeomFromWKB(ST_AsWKB(g))) FROM (SELECT '{wkt}'::GEOMETRY g)")
        assert geometry_wkt(text) == expected
        assert geometry_wkb(binary) == expected
        assert geometry_wkt(roundtext) == expected
    assert scalar_row(c, 'ST_AsText(NULL::GEOMETRY), ST_AsWKB(NULL::GEOMETRY)') == (None,None)


def test_geometry_binary_validation_and_path_depth(c):
    for endian in ('<','>'):
        point = point_binary(-3.5,8.25,endian)
        sql = binary_geometry_sql(point)
        text, binary = scalar_row(c, f'ST_AsText({sql}),ST_AsWKB({sql})')
        expected = ('POINT','',(-3.5,8.25))
        assert geometry_wkt(text) == geometry_wkb(binary) == expected
        for blob in (b'', point[:-1], point+point, collection_binary([point],endian)[:5]+(2).to_bytes(4,'little' if endian=='<' else 'big')+point):
            scalar_error(c, 'SELECT ST_AsWKB('+binary_geometry_sql(blob)+')', 'Invalid Input')
        nested = point
        expected_nested = expected
        for _ in range(15):
            nested = collection_binary([nested],endian)
            expected_nested = ('GEOMETRYCOLLECTION','',(expected_nested,))
        assert geometry_wkb(scalar_row(c, 'ST_AsWKB('+binary_geometry_sql(nested)+')')[0]) == expected_nested
        scalar_error(c, 'SELECT ST_AsWKB('+binary_geometry_sql(collection_binary([nested],endian))+')', 'Invalid Input')
    # Wide collections have many objects, but only two objects per path.
    wide = collection_binary([point_binary(i,-i) for i in range(20)])
    actual = geometry_wkb(scalar_row(c,'ST_AsWKB('+binary_geometry_sql(wide)+')')[0])
    assert actual == ('GEOMETRYCOLLECTION','',tuple(('POINT','',(float(i),float(-i))) for i in range(20)))
    scalar_error(c, "SELECT ST_AsWKB('POINT(broken)'::GEOMETRY)", 'Invalid Input')


def test_geometry_crs_assignment_adoption_and_incompatibility(c):
    assert scalar_row(c, "ST_CRS(g),g.x,g.y FROM (SELECT ST_SetCRS('POINT(-3.5 8.25)'::GEOMETRY,'OGC:CRS84') g)") == ('OGC:CRS84',-3.5,8.25)
    sql_ok(c, "CREATE TABLE locations(g GEOMETRY('OGC:CRS84'))")
    sql_ok(c, "INSERT INTO locations VALUES ('POINT(-3.5 8.25)'::GEOMETRY)")
    assert sql_rows(c, 'SELECT ST_CRS(g),g.x,g.y FROM locations') == (('OGC:CRS84',-3.5,8.25),)
    sql_failure(c, "SELECT ST_SetCRS('POINT(1 2)'::GEOMETRY,'OGC:CRS83')::GEOMETRY('OGC:CRS84')")


def test_geometry_ordinates_and_horizontal_overlap(c):
    for wkt, expected in [
        ('POINT(-1.5 2.25)',(-1.5,2.25,None,None)),('POINT Z(3 4 8)',(3,4,8,None)),
        ('POINT M(5 6 9)',(5,6,None,9)),('POINT ZM(7 8 10 11)',(7,8,10,11)),
        ('POINT EMPTY',(None,)*4),('LINESTRING(1 2,3 4)',(None,)*4),
        ('MULTIPOINT(1 2,3 4)',(None,)*4),('GEOMETRYCOLLECTION(POINT(1 2))',(None,)*4)]:
        assert scalar_row(c, f"g.x,g.y,g.z,g.m FROM (SELECT '{wkt}'::GEOMETRY g)") == expected
    assert scalar_row(c,'(NULL::GEOMETRY).x,(NULL::GEOMETRY).y,(NULL::GEOMETRY).z,(NULL::GEOMETRY).m') == (None,)*4
    for left,right,expected in [
        ('POINT(0 1)','POINT(0 1)',True),('POINT(0 1)','POINT(0 2)',False),
        ('POINT ZM(0 1 -90 500)','POINT ZM(0 1 90 -500)',True),
        ('LINESTRING(0 0,2 2)','LINESTRING(2 2,4 4)',True),
        ('LINESTRING(0 0,2 2)','LINESTRING(3 2,4 4)',False),
        ('LINESTRING(0 0,2 2)','LINESTRING(0 2,0.5 3)',True)]:
        assert scalar_row(c, f"'{left}'::GEOMETRY && '{right}'::GEOMETRY") == (expected,)
