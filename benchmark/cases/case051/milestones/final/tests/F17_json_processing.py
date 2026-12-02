# feature: F17
import json
from collections import Counter

from _helpers import unordered_equal, StructValue
from F01_helpers import sql_ok, sql_rows
from F02_helpers import scalar_error
from F05_helpers import relational_connection
from F15_helpers import (sql_literal, write_text_material, compress_material,
                         decompress_material)
from F17_helpers import (json_sql, json_value, json_relation, json_records_material,
                         rfc6901_select, rfc7396_patch, json_type_shape, json_named_value,
                         json_content_key, assert_json_content)


def test_json_values_validation_and_sql_conversion(relational_connection):
    # F17.T01
    c = relational_connection
    values = [{'branch': [2, 'é', None, False]}, [True, 3.5], 'a"b\nc',
              17, -2.25, True, False, None]
    for value in values:
        text = sql_literal(json.dumps(value, ensure_ascii=False))
        assert sql_rows(c, f'SELECT json_valid({text})') == ((True,),)
        assert_json_content(json_value(c, f'{text}::JSON'), value)
    assert sql_rows(c, "SELECT 'null'::JSON IS NULL, NULL::JSON IS NULL") == ((False, True),)
    for malformed in ['{"a":', '[1,', 'not json']:
        literal = sql_literal(malformed)
        assert sql_rows(c, f'SELECT json_valid({literal})') == ((False,),)
        scalar_error(c, f'SELECT {literal}::JSON', 'Conversion')
    conversions = [
        ('17', 17), ('2.5', 2.5), ('true', True), ("'hello'", 'hello'),
        ('NULL::INTEGER', None), ('[3,NULL,5]', [3, None, 5]),
        ("map(['key','other'],[5,NULL])", {'key':5,'other':None}),
        ("{'n':7,'items':[true,false], 'child':{'name':'elm','missing':NULL}}",
         {'n':7,'items':[True,False],'child':{'name':'elm','missing':None}})]
    for expression, expected in conversions:
        # to_json(SQL NULL) returns SQL NULL, rather than a JSON-null document.
        if expected is None:
            assert sql_rows(c, f'SELECT to_json({expression}) IS NULL') == ((True,),)
        else:
            assert_json_content(json_value(c, f'to_json({expression})'), expected)


def test_json_pointer_rfc6901_and_nulls(relational_connection):
    # F17.T02. RFC 6901 section 5 example, plus scalar kinds and missing selections.
    c = relational_connection
    document = {'foo':['bar','baz'], '':0, 'a/b':1, 'c%d':2, 'e^f':3,
                'g|h':4, 'i\\j':5, 'k"l':6, ' ':7, 'm~n':8,
                'nil':None, 'truth':True, 'number':-1.25, '~1':'escaped'}
    for pointer in ['', '/foo', '/foo/0', '/', '/a~1b', '/c%d', '/e^f',
                    '/g|h', '/i\\j', '/k"l', '/ ', '/m~0n', '/nil',
                    '/truth', '/number', '/~01']:
        expected = rfc6901_select(document, pointer)
        expression = f'json_extract({json_sql(document)}, {sql_literal(pointer)})'
        assert sql_rows(c, f'SELECT {expression} IS NULL') == ((False,),)
        assert_json_content(json_value(c, expression), expected)
        if not isinstance(expected, (list, dict)):
            text = None if expected is None else (json.dumps(expected) if not isinstance(expected, str) else expected)
            assert sql_rows(c, f'SELECT json_extract_string({json_sql(document)}, {sql_literal(pointer)})') == ((text,),)
    for pointer in ['/absent','/foo/2','/foo/99']:
        assert sql_rows(c, f'SELECT json_extract({json_sql(document)}, {sql_literal(pointer)}), '
                       f'json_extract_string({json_sql(document)}, {sql_literal(pointer)})') == ((None,None),)


def test_json_paths_wildcards_and_rejections(relational_connection):
    # F17.T03
    c = relational_connection
    document = {'a':[{'v':4},{'v':9}, {'v':None}], 'o':{'first':11,'second':22}}
    j = json_sql(document)
    for path, expected in [('$.a[0].v',4),('$.a[1].v',9),('$.a[-2].v',9),('$.a[#-3].v',4)]:
        assert_json_content(json_value(c, f'json_extract({j},{sql_literal(path)})'), expected)
    result = sql_rows(c, f"SELECT json_extract({j},'$.a[*].v'), json_extract({j},'$.o.*'), "
                      f"json_extract({j},'$.absent[*]'), json_extract({j},'$.a[8]')")[0]
    assert_json_content([json.loads(x) for x in result[0]], [4,9,None])
    assert Counter(json_content_key(json.loads(x)) for x in result[1]) == Counter(json_content_key(x) for x in [11,22])
    assert result[2:] == ((),None)
    sql_ok(c, 'CREATE TABLE paths(j JSON, p VARCHAR)')
    sql_ok(c, f"INSERT INTO paths VALUES ({j}, '$.a[0].v'), ({j}, '$.a[1].v')")
    assert unordered_equal(sql_rows(c,'SELECT json_extract(j,p) FROM paths'), (('4',),('9',)))
    scalar_error(c, f"SELECT json_extract({j}, '$.a[!]' )", 'Binder')
    sql_ok(c, "UPDATE paths SET p='$.a[*].v'")
    scalar_error(c, 'SELECT json_extract(j,p) FROM paths', 'Invalid Input')


def test_json_inspection_and_typed_transformation(relational_connection):
    # F17.T04
    c = relational_connection
    # Inspection kinds are the public json_type strings, not internal type IDs.
    for value, kind in [({},'OBJECT'),([],'ARRAY'),('text','VARCHAR'),
                        (3,('UBIGINT','BIGINT')),(-3,('BIGINT',)),(1.5,'DOUBLE'),(True,'BOOLEAN'),(None,'NULL')]:
        actual_kind = sql_rows(c, f'SELECT json_type({json_sql(value)})')[0][0]
        assert actual_kind in (kind if isinstance(kind, tuple) else (kind,))
    j = json_sql({'name':'oak','sizes':[2,5,None],'child':{'live':True}})
    row = sql_rows(c, f"SELECT json_keys({j}), json_array_length({j},'$.sizes'), json_structure({j})")[0]
    assert set(row[0]) == {'name','sizes','child'}
    assert row[1] == 3
    structure = json.loads(row[2])
    assert set(structure) == {'name','sizes','child'}
    assert structure['name'] == 'VARCHAR'
    assert structure['sizes'] in (['BIGINT'], ['UBIGINT'])
    assert structure['child'] == {'live':'BOOLEAN'}
    document = {'n':'12','bad':'not a number','child':{'flag':True},'items':['3',None,'7']}
    schema = {'n':'INTEGER','bad':'INTEGER','missing':'VARCHAR',
              'child':{'flag':'BOOLEAN'},'items':['INTEGER']}
    expression = f'json_transform({json_sql(document)}, {sql_literal(json.dumps(schema))})'
    result = sql_ok(c, 'SELECT ' + expression)
    assert json_type_shape(result.columns[0].logical_type) == ('STRUCT',frozenset((
        ('n',('INTEGER',())),('bad',('INTEGER',())),('missing',('VARCHAR',())),
        ('child',('STRUCT',frozenset((('flag',('BOOLEAN',())),)))),
        ('items',('LIST',((None,('INTEGER',())),))))))
    assert result.rows == ((StructValue((('n',12),('bad',None),('missing',None),
                          ('child',StructValue((('flag',True),))),('items',(3,None,7)))),),)
    strict_schema = {key:value for key,value in schema.items() if key != 'missing'}
    scalar_error(c, f'SELECT json_transform_strict({json_sql(document)}, {sql_literal(json.dumps(strict_schema))})', 'Invalid Input')
    assert sql_rows(c, "SELECT json_transform_strict('[1,null,3]', '[\"INTEGER\"]')") == (((1,None,3),),)
    result = sql_ok(c, "SELECT json_transform('{\"a\":1,\"b\":null,\"c\":3}', '\"MAP(VARCHAR, INTEGER)\"')")
    assert json_type_shape(result.columns[0].logical_type) == (
        'MAP',(('key',('VARCHAR',())),('value',('INTEGER',()))))
    assert dict(result.rows[0][0].entries) == {'a':1,'b':None,'c':3}
    assert sql_rows(c, "SELECT json_transform_strict('{\"n\":8}', '{\"n\":\"INTEGER\"}')") == ((StructValue((('n',8),)),),)


def test_merge_patch_rfc7396_and_sql_null_order(relational_connection):
    # F17.T05. Section 2's independent standard oracle, including RFC Appendix A cases.
    c = relational_connection
    cases = [({'a':'b'},{'a':'c'}), ({'a':'b'},{'b':'c'}), ({'a':'b'},{'a':None}),
             ({'a':'b','b':'c'},{'a':None}), ({'a':['b']},{'a':'c'}),
             ({'a':'c'},{'a':['b']}), ({'a':{'b':'c'}},{'a':{'b':'d','c':None}}),
             ({'a':[{'b':'c'}]},{'a':[1]}), (['a','b'],['c','d']),
             ({'a':'b'},['c']), ({'a':'foo'},None), ({'a':'foo'},'bar'),
             ({'e':None},{'a':1}), ([1,2],{'a':'b'}), ({},{'a':{'bb':{'ccc':None}}})]
    for target, patch in cases:
        assert_json_content(json_value(c, f'json_merge_patch({json_sql(target)}, {json_sql(patch)})'), rfc7396_patch(target, patch))
    target, patches = {'a':{'x':1},'b':2}, [{'a':{'y':3}}, {'a':{'x':None},'b':4}, {'b':None}]
    expected = target
    for patch in patches:
        expected = rfc7396_patch(expected, patch)
    assert_json_content(json_value(c, 'json_merge_patch(' + ','.join(json_sql(x) for x in [target,*patches]) + ')'), expected)
    assert sql_rows(c, "SELECT json_merge_patch('{\"x\":1}', NULL) IS NULL, json_merge_patch(NULL,NULL) IS NULL") == ((True,True),)
    assert_json_content(json_value(c, "json_merge_patch('{\"x\":1}', NULL, '{\"y\":2}')"), {'y':2})
    assert_json_content(json_value(c, "json_merge_patch(NULL, '{\"y\":2}')"), {'y':2})


def test_coalescing_deep_merge(relational_connection):
    # F17.T06: explicit expected content distinguishes this operation from Merge Patch.
    c = relational_connection
    cases = [
        ({'a':{'x':1,'y':2},'b':3}, {'a':{'y':None,'z':4},'b':None,'absent':None},
         {'a':{'x':1,'y':2,'z':4},'b':3}),
        ({'a':None}, {'a':None,'b':2}, {'a':None,'b':2}),
        ({'a':[1,2]}, {'a':[9]}, {'a':[9]}),
        ({'a':{'v':1}}, {'a':7}, {'a':7}),
        ({'a':7}, {'a':{'v':None}}, {'a':{'v':None}}),
        (17, {'a':None}, {'a':None}),
        ({'a':1}, None, {'a':1}), ([1,2], [3], [3]),
        ('old', False, False), (None, None, None)]
    for target, patch, expected in cases:
        assert_json_content(json_value(c, f'json_deep_merge({json_sql(target)},{json_sql(patch)})'), expected)
    assert_json_content(json_value(c, "json_deep_merge('{\"a\":1}', '{\"a\":null}', '{\"b\":2}', '{\"a\":3}')"), {'a':3,'b':2})
    assert sql_rows(c, "SELECT json_deep_merge('{\"a\":1}',NULL) IS NULL, json_deep_merge(NULL,NULL) IS NULL") == ((True,True),)
    assert_json_content(json_value(c, "json_deep_merge('{\"a\":1}',NULL,'{\"b\":2}')"), {'b':2})
    assert_json_content(json_value(c, "json_deep_merge(NULL,'{\"b\":2}')"), {'b':2})


def test_local_json_framing_schema_and_failures(relational_connection, tmp_path):
    # F17.T07
    c = relational_connection
    records = [{'id':17,'label':'birch'},{'id':23}, {'id':31,'label':None}]
    for framing in ['newline_delimited','array','unstructured']:
        p = json_records_material(tmp_path/f'{framing}.json',records,framing)
        for format_name in [framing,'auto']:
            result = sql_ok(c, f'SELECT id,label FROM {json_relation(p, "format="+sql_literal(format_name)+",sample_size=-1,map_inference_threshold=-1,field_appearance_threshold=0")}' )
            assert unordered_equal(result.rows, ((17,'birch'),(23,None),(31,None)))
        columns = "columns={'id':'VARCHAR','label':'VARCHAR'}"
        result = sql_ok(c, f'SELECT id,label FROM {json_relation(p, columns)}' )
        assert tuple(x.logical_type.name for x in result.columns) == ('VARCHAR','VARCHAR')
        assert unordered_equal(result.rows, (('17','birch'),('23',None),('31',None)))
    p = json_records_material(tmp_path/'explicit.json', records, 'array')
    explicit = json_relation(p, "auto_detect=false,format='array',columns={'id':'INTEGER','label':'VARCHAR'}")
    assert unordered_equal(sql_rows(c, 'SELECT id,label FROM '+explicit),
                           ((17,'birch'),(23,None),(31,None)))
    scalar_error(c, 'SELECT * FROM '+json_relation(p,"auto_detect=false,format='array'"), 'Binder')
    p = json_records_material(tmp_path/'records.json', records, 'newline_delimited')
    scalar_error(c, 'SELECT * FROM '+json_relation(p,"format='array'"), 'Invalid Input')
    p = write_text_material(tmp_path/'pretty.json', '[\n {"id":1},\n {"id":2}\n]')
    scalar_error(c, 'SELECT * FROM '+json_relation(p,"format='newline_delimited'"), 'Invalid Input')


def test_multiple_json_files_compression_and_input_errors(relational_connection, tmp_path):
    # F17.T08
    c = relational_connection
    a = json_records_material(tmp_path/'part_a.json',[{'id':1,'a':'oak'},{'id':1,'a':'oak'}],'newline_delimited')
    b = json_records_material(tmp_path/'part_b.json',[{'id':2,'b':True}],'newline_delimited')
    for source in [[a,b],tmp_path/'part_*.json']:
        result = sql_ok(c, 'SELECT id,a,b FROM '+json_relation(source,'union_by_name=true,sample_size=-1,map_inference_threshold=-1,field_appearance_threshold=0'))
        assert tuple(x.logical_type.name for x in result.columns) == ('BIGINT','VARCHAR','BOOLEAN')
        assert unordered_equal(result.rows, ((1,'oak',None),(1,'oak',None),(2,None,True)))
    records = [{'id':8,'text':'é\nquoted "value"'}, {'id':9,'text':None}, {'id':8,'text':'é\nquoted "value"'}]
    data = '\n'.join(json.dumps(row,ensure_ascii=False) for row in records).encode()
    for compression,suffix in [('none','json'),('gzip','json.gz'),('zstd','json.zst')]:
        p = tmp_path/f'compressed.{suffix}'
        p.write_bytes(compress_material(data,compression))
        assert unordered_equal(sql_rows(c,'SELECT id,text FROM '+json_relation(p,'sample_size=-1,map_inference_threshold=-1,field_appearance_threshold=0')),
                               tuple((row['id'],row['text']) for row in records))
    scalar_error(c,'SELECT * FROM '+json_relation(tmp_path/'missing.json'), 'IO')
    bad = write_text_material(tmp_path/'bad.json','{"id":1}\n{"id": }\n')
    scalar_error(c,'SELECT * FROM '+json_relation(bad,"format='newline_delimited',ignore_errors=false"), 'Invalid Input')


def test_json_export_framing_compression_and_errors(relational_connection, tmp_path):
    # F17.T09: each option is observed without a redundant framing/compression product.
    c = relational_connection
    sql_ok(c, 'CREATE TABLE export_rows(id INTEGER,label VARCHAR,flag BOOLEAN,nums INTEGER[])')
    sql_ok(c, "INSERT INTO export_rows VALUES (5,'é\n\"oak\"',true,[1,NULL]),(8,NULL,false,[]),(5,'é\n\"oak\"',true,[1,NULL])")
    expected = [{'id':5,'label':'é\n"oak"','flag':True,'nums':[1,None]},
                {'id':8,'label':None,'flag':False,'nums':[]},
                {'id':5,'label':'é\n"oak"','flag':True,'nums':[1,None]}]
    for index,(array,compression) in enumerate([(False,'none'),(True,'none'),(False,'gzip'),(True,'zstd')]):
        path = tmp_path/f'out{index}.json'
        source = 'export_rows' if index == 1 else '(SELECT * FROM export_rows)'
        sql_ok(c, f"COPY {source} TO {sql_literal(path)} (FORMAT JSON, ARRAY {str(array).lower()}, COMPRESSION '{compression}')")
        text = decompress_material(path.read_bytes(),compression).decode('utf-8')
        actual = json.loads(text) if array else [json.loads(line) for line in text.splitlines()]
        assert Counter(json_content_key(row) for row in actual) == Counter(json_content_key(row) for row in expected)
    scalar_error(c, f"COPY export_rows TO {sql_literal(tmp_path/'missing'/'out.json')} (FORMAT JSON)", 'IO')


def test_whole_file_json_nested_type_inference(relational_connection, tmp_path):
    # F17.T10: late fractional values, missing fields and JSON nulls participate.
    c = relational_connection
    first = {'id':1,'flag':True,'integer':-9223372036854775808,'positive':0,'number':2,
             'text':'cedar','child':{'count':3},'items':[1,None,4]}
    last = {'id':2,'flag':False,'integer':-1,'positive':9223372036854775807,'number':2.5,
            'text':'elm','child':{'count':None,'name':'leaf'},'items':[7,8]}
    records = [first]*30000 + [{'id':3,'flag':None,'integer':None,'number':None,'text':None,'child':None,'items':None},
                            {'id':4},last]
    path = json_records_material(tmp_path/'infer.json',records,'newline_delimited')
    relation = json_relation(path,'sample_size=-1,map_inference_threshold=-1,field_appearance_threshold=0')
    result = sql_ok(c, f'SELECT id,flag,integer,positive,number,text,child,items FROM {relation}')
    scalar = lambda name: (name,())
    assert tuple(json_type_shape(col.logical_type) for col in result.columns) == (
        scalar('BIGINT'),scalar('BOOLEAN'),scalar('BIGINT'),scalar('BIGINT'),scalar('DOUBLE'),scalar('VARCHAR'),
        ('STRUCT',frozenset((('count',scalar('BIGINT')),('name',scalar('VARCHAR'))))),
        ('LIST',((None,scalar('BIGINT')),)))
    expected = [(1,True,-9223372036854775808,0,2.0,'cedar',StructValue((('count',3),('name',None))),(1,None,4))]*30000
    expected += [(3,None,None,None,None,None,None,None),(4,None,None,None,None,None,None,None),
                 (2,False,-1,9223372036854775807,2.5,'elm',StructValue((('count',None),('name','leaf'))),(7,8))]
    assert unordered_equal([json_named_value(row) for row in result.rows],
                           [json_named_value(row) for row in expected])
    nested_records = [
        {'flags':[True,None,False], 'fractions':[1,2.5], 'words':['oak','elm'],
         'objects':[{'v':4},{'v':None,'s':'seed'}],
         'wide':{f'k{i}':i for i in range(600)}, 'sparse':{'left':1}},
        {'flags':[], 'fractions':[None,-3.25], 'words':[None,'birch'],
         'objects':[{'v':8}], 'wide':None, 'sparse':{'right':2}}]
    path = json_records_material(tmp_path/'nested.json',nested_records,'array')
    relation = json_relation(path,'sample_size=-1,map_inference_threshold=-1,field_appearance_threshold=0')
    result = sql_ok(c, 'SELECT flags,fractions,words,objects,wide,sparse FROM '+relation)
    shapes = tuple(json_type_shape(col.logical_type) for col in result.columns)
    assert shapes[:4] == (
        ('LIST',((None,scalar('BOOLEAN')),)), ('LIST',((None,scalar('DOUBLE')),)),
        ('LIST',((None,scalar('VARCHAR')),)),
        ('LIST',((None,('STRUCT',frozenset((('v',scalar('BIGINT')),('s',scalar('VARCHAR')))))),)))
    assert shapes[4] == ('STRUCT',frozenset((f'k{i}',scalar('BIGINT')) for i in range(600)))
    assert shapes[5] == ('STRUCT',frozenset((('left',scalar('BIGINT')),('right',scalar('BIGINT')))))
    expected = [((True,None,False),(1.0,2.5),('oak','elm'),
                 (StructValue((('v',4),('s',None))),StructValue((('v',None),('s','seed')))),
                 StructValue(tuple((f'k{i}',i) for i in range(600))),StructValue((('left',1),('right',None)))),
                ((),(None,-3.25),(None,'birch'),(StructValue((('v',8),('s',None))),),
                 None,StructValue((('left',None),('right',2))))]
    assert unordered_equal([json_named_value(row) for row in result.rows],
                           [json_named_value(row) for row in expected])
