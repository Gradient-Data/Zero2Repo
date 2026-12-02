# feature: F16
import struct
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from _helpers import unordered_equal, StructValue, MapValue, TemporalValue
from F01_helpers import session_database, sql_ok, sql_rows, sql_failure
from F02_helpers import scalar_error
from F05_helpers import relational_connection
from F15_helpers import sql_literal
from F16_helpers import pa, pq, ds, parquet_material, parquet_relation, independent_rows


def test_direct_typed_nested_read_and_import(relational_connection, tmp_path):
    # F16.T01
    c = relational_connection
    schema = pa.schema([('id',pa.int32()),('s',pa.string()),('b',pa.binary()),
        ('d',pa.decimal128(12,3)),('day',pa.date32()),('ts',pa.timestamp('us')),
        ('xs',pa.list_(pa.int32())),('obj',pa.struct([('n',pa.int32()),('s',pa.string())])),
        ('m',pa.map_(pa.string(),pa.int32()))])
    rows = [dict(id=3,s='cedar',b=b'\x00\xff',d=Decimal('12.340'),day=date(2024,2,29),
        ts=datetime(2024,2,29,1,2,3,456789),xs=[4,None,9],obj={'n':None,'s':'leaf'},m=[('a',7),('b',None)]),
        dict(id=8,s='',b=b'',d=Decimal('-0.125'),day=None,ts=None,xs=[],obj={'n':5,'s':None},m=[]),
        dict.fromkeys(schema.names)]
    p = parquet_material(tmp_path/'typed.parquet',rows,schema)
    r = sql_ok(c,f'SELECT * FROM {parquet_relation(p)} ORDER BY id NULLS LAST')
    expected = ((3,'cedar',b'\x00\xff',Decimal('12.340'),TemporalValue(19782,'days'),
        TemporalValue(1709168523456789,'microseconds'),(4,None,9),StructValue((('n',None),('s','leaf'))),MapValue((('a',7),('b',None)))),
        (8,'',b'',Decimal('-0.125'),None,None,(),StructValue((('n',5),('s',None))),MapValue(())),(None,)*9)
    assert r.rows == expected
    assert tuple(col.logical_type.name for col in r.columns)==('INTEGER','VARCHAR','BLOB','DECIMAL','DATE','TIMESTAMP','LIST','STRUCT','MAP')
    assert (r.columns[3].logical_type.precision,r.columns[3].logical_type.scale)==(12,3)
    assert sql_rows(c,f'SELECT s,xs[3],obj.s FROM {parquet_relation(p)} WHERE id<5') == (('cedar',9,'leaf'),)
    sql_ok(c,f'CREATE TABLE imported AS SELECT * FROM {parquet_relation(p)}')
    assert sql_rows(c,'SELECT * FROM imported ORDER BY id NULLS LAST')==expected


def test_multifile_nested_alignment_and_provenance(relational_connection,tmp_path):
    # F16.T02
    c=relational_connection
    a=parquet_material(tmp_path/'a.parquet',[{'id':1,'obj':{'a':4}},{'id':1,'obj':None}],
        pa.schema([('id',pa.int32()),('obj',pa.struct([('a',pa.int32())]))]),row_group_size=1)
    b=parquet_material(tmp_path/'b.parquet',[{'obj':{'b':'elm','a':9},'id':2,'extra':2.5}],
        pa.schema([('obj',pa.struct([('b',pa.string()),('a',pa.int64())])),('id',pa.int64()),('extra',pa.float64())]))
    expected=((1,4,None,None,str(a),0),(1,None,None,None,str(a),1),(2,9,'elm',2.5,str(b),0))
    for source in [[b,a],tmp_path/'[ab].parquet']:
        r=sql_ok(c,f"SELECT id,obj.a,obj.b,extra,filename,file_row_number FROM {parquet_relation(source,'union_by_name=true,filename=true,file_row_number=true')}")
        assert unordered_equal(r.rows,expected)
        assert tuple(col.logical_type.name for col in r.columns[:4])==('BIGINT','BIGINT','VARCHAR','DOUBLE')
    bad=parquet_material(tmp_path/'bad.parquet',[{'id':[1,2]}])
    scalar_error(c,f"SELECT * FROM {parquet_relation([a,bad],'union_by_name=true')}",'Conversion')


def test_export_all_codecs_default_and_nested_values(relational_connection,tmp_path):
    # F16.T03
    c=relational_connection
    sql_ok(c,"CREATE TABLE outbound AS SELECT 11::INTEGER id, 12.340::DECIMAL(12,3) d, [2,NULL,8] xs, {'n':NULL::INTEGER,'s':'fern'} obj, map(['k'],[9]) m, true flag, from_hex('00FF') bytes, DATE '2024-02-29' calendar_day, TIMESTAMP '2024-02-29 01:02:03.456789' ts UNION ALL SELECT 12,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL")
    expected=[{'id':11,'d':Decimal('12.340'),'xs':[2,None,8],'obj':{'n':None,'s':'fern'},'m':[('k',9)],'flag':True,'bytes':b'\x00\xff','calendar_day':date(2024,2,29),'ts':datetime(2024,2,29,1,2,3,456789)},
        {'id':12,'d':None,'xs':None,'obj':None,'m':None,'flag':None,'bytes':None,'calendar_day':None,'ts':None}]
    for codec,physical in [(None,'SNAPPY'),('uncompressed','UNCOMPRESSED'),('snappy','SNAPPY'),('gzip','GZIP'),('zstd','ZSTD'),('brotli','BROTLI'),('lz4_raw','LZ4')]:
        p=tmp_path/f'{codec}.parquet'
        options='' if codec is None else f",COMPRESSION '{codec}'"
        sql_ok(c,f'COPY (SELECT * FROM outbound ORDER BY id) TO {sql_literal(p)} (FORMAT PARQUET{options})')
        assert unordered_equal(independent_rows(p),expected)
        assert pq.ParquetFile(p).schema_arrow.field('d').type==pa.decimal128(12,3)
        meta=pq.ParquetFile(p).metadata
        assert {meta.row_group(g).column(j).compression for g in range(meta.num_row_groups) for j in range(meta.num_columns)}=={physical}
        r=sql_ok(c,f'SELECT * FROM {parquet_relation(p)} ORDER BY id')
        assert (r.columns[1].logical_type.precision,r.columns[1].logical_type.scale)==(12,3)
        assert r.rows[0][1]==Decimal('12.340') and r.rows[0][2]==(2,None,8)
        assert r.rows[1]==(12,)+(None,)*8
    scalar_error(c,f"COPY outbound TO {sql_literal(tmp_path/'bad.parquet')} (FORMAT PARQUET,COMPRESSION 'imaginary')",'Binder')


def test_compression_levels_and_invalid_combinations(relational_connection,tmp_path):
    # F16.T04; no compression-ratio promise.
    c=relational_connection
    for level in [-131072,-37,0,7,22]:
        p=tmp_path/f'level{level}.parquet'
        sql_ok(c,f"COPY (SELECT 19::INTEGER n,'reed' s) TO {sql_literal(p)} (FORMAT PARQUET,COMPRESSION zstd,COMPRESSION_LEVEL {level})")
        assert independent_rows(p)==[{'n':19,'s':'reed'}]
        assert pq.ParquetFile(p).metadata.row_group(0).column(0).compression=='ZSTD'
    for level in [-131073,23]:
        scalar_error(c,f"COPY (SELECT 1) TO {sql_literal(tmp_path/'range.parquet')} (FORMAT PARQUET,COMPRESSION zstd,COMPRESSION_LEVEL {level})",'Binder')
    for codec in [None,'uncompressed','snappy','gzip','brotli','lz4_raw']:
        option='' if codec is None else f',COMPRESSION {codec}'
        scalar_error(c,f"COPY (SELECT 1) TO {sql_literal(tmp_path/'option.parquet')} (FORMAT PARQUET{option},COMPRESSION_LEVEL 1)",'Binder')


def test_hive_partitions_conflict_overwrite_append(relational_connection,tmp_path):
    # F16.T05
    c=relational_connection; folder=tmp_path/'dataset'
    sql_ok(c,"CREATE TABLE parts(id INTEGER,p VARCHAR,q VARCHAR); INSERT INTO parts VALUES (1,'north','east'),(2,'south','west'),(2,'south','west'),(3,NULL,'east'),(4,'north','west'),(5,'south',NULL)")
    def write(extra=''):
        sql_ok(c,f'COPY parts TO {sql_literal(folder)} (FORMAT PARQUET,PARTITION_BY(p,q){extra})')
    def observe(expected):
        files=list(folder.rglob('*.parquet')); assert files
        # Inspect both selected Hive keys on each file path, allowing directory order.
        path_keys = []
        for file in files:
            bindings = [component.partition('=') for component in file.relative_to(folder).parts[:-1]]
            selected = [(key,value) for key,separator,value in bindings if separator and key in ('p','q')]
            assert sorted(key for key,value in selected) == ['p','q']
            keys = dict(selected)
            path_keys.append((keys['p'],keys['q']))
        assert set(path_keys) == {('north','east'),('south','west'),
            ('__HIVE_DEFAULT_PARTITION__','east'),('north','west'),
            ('south','__HIVE_DEFAULT_PARTITION__')}
        parsed=ds.dataset(folder,format='parquet',partitioning='hive').to_table().to_pylist()
        assert unordered_equal([(r['id'],r['p'],r['q']) for r in parsed],expected)
        assert unordered_equal(sql_rows(c,f"SELECT id,p,q FROM {parquet_relation(folder/'**/*.parquet','hive_partitioning=true')}"),expected)
    expected=((1,'north','east'),(2,'south','west'),(2,'south','west'),
              (3,None,'east'),(4,'north','west'),(5,'south',None))
    write(); observe(expected)
    snapshot={p.relative_to(folder):p.read_bytes() for p in folder.rglob('*.parquet')}
    sql_failure(c,f'COPY parts TO {sql_literal(folder)} (FORMAT PARQUET,PARTITION_BY(p,q))')
    assert snapshot=={p.relative_to(folder):p.read_bytes() for p in folder.rglob('*.parquet')}
    write(',APPEND true'); observe(expected*2)
    write(',OVERWRITE true'); observe(expected)


def test_schema_counts_compression_and_present_absent_statistics(relational_connection,tmp_path):
    # F16.T06
    c=relational_connection
    rows=[{'n':8,'s':'oak'},{'n':None,'s':None},{'n':-3,'s':'elm'},{'n':4,'s':'yew'}]
    schema=pa.schema([('n',pa.int32()),('s',pa.string())])
    for stats in [True,False]:
        p=parquet_material(tmp_path/f'stats{stats}.parquet',rows,schema,compression='gzip',row_group_size=2,write_statistics=stats)
        meta=pq.ParquetFile(p).metadata
        assert sql_rows(c,f'SELECT num_rows,num_row_groups FROM parquet_file_metadata({sql_literal(p)})')==((meta.num_rows,meta.num_row_groups),)
        assert unordered_equal(sql_rows(c,f"SELECT name,type FROM parquet_schema({sql_literal(p)}) WHERE num_children IS NULL"),(('n','INT32'),('s','BYTE_ARRAY')))
        result=sql_rows(c,f'SELECT row_group_id,path_in_schema,num_values,compression,stats_min_value,stats_max_value,stats_null_count FROM parquet_metadata({sql_literal(p)})')
        expected=[]
        for g in range(meta.num_row_groups):
            for j in range(meta.num_columns):
                col=meta.row_group(g).column(j); st=col.statistics
                expected.append((g,col.path_in_schema,col.num_values,col.compression,str(st.min) if st else None,str(st.max) if st else None,st.null_count if st else None))
        assert unordered_equal(result,expected)


def test_malformed_metadata_truncation_and_inaccessible_files(relational_connection,tmp_path):
    # F16.T07
    c=relational_connection
    good=parquet_material(tmp_path/'valid.parquet',[{'n':17},{'n':23}])
    assert sql_rows(c,f'SELECT n FROM {parquet_relation(good)} ORDER BY n')==((17,),(23,))
    raw=good.read_bytes()
    cases=[('garbage',b'not a parquet file'),('truncated',raw[:len(raw)//2]),
           ('metadata',raw[:-8]+struct.pack('<I',len(raw)+100)+b'PAR1')]
    for name,data in cases:
        p=tmp_path/f'{name}.parquet'; p.write_bytes(data)
        scalar_error(c,f'SELECT * FROM {parquet_relation(p)}','Invalid Input')
    scalar_error(c,f"SELECT * FROM {parquet_relation(tmp_path/'missing.parquet')}",'IO')
    assert sql_rows(c,f'SELECT sum(n) FROM {parquet_relation(good)}')==((40,),)


def test_parquet_database_transfer_and_definition_data_mismatch(tmp_path):
    # F16.T08
    folder=tmp_path/'export'
    with session_database() as db:
        c=db.connect(); sql_ok(c,'SET errors_as_json=true')
        for statement in ['CREATE SCHEMA archive',"CREATE TYPE archive.mood AS ENUM ('calm','busy')",
            'CREATE SEQUENCE archive.serial START 51',
            "CREATE TABLE archive.items(id INTEGER PRIMARY KEY DEFAULT nextval('archive.serial'),m archive.mood NOT NULL,qty INTEGER CHECK(qty>0))",
            "INSERT INTO archive.items(m,qty) VALUES ('calm',4),('busy',9)",
            'CREATE TABLE archive.empty(n INTEGER)','CREATE INDEX qty_idx ON archive.items(qty)',
            'CREATE VIEW archive.total AS SELECT sum(qty) total FROM archive.items',
            'CREATE MACRO archive.bump(x) AS x+4',f'EXPORT DATABASE {sql_literal(folder)} (FORMAT PARQUET)']:
            sql_ok(c,statement)
    assert (folder/'schema.sql').is_file() and (folder/'load.sql').is_file()
    files=list(folder.glob('*.parquet')); assert files
    parsed=[r for p in files for r in independent_rows(p)]
    assert unordered_equal(parsed,[{'id':51,'m':'calm','qty':4},{'id':52,'m':'busy','qty':9}])
    with session_database() as db:
        c=db.connect(); sql_ok(c,'SET errors_as_json=true'); sql_ok(c,f'IMPORT DATABASE {sql_literal(folder)}')
        assert sql_rows(c,'SELECT id,m::VARCHAR,qty FROM archive.items ORDER BY id')==((51,'calm',4),(52,'busy',9))
        assert sql_rows(c,'SELECT * FROM archive.empty')==()
        assert sql_rows(c,'SELECT * FROM archive.total')==((13,),)
        assert sql_rows(c,'SELECT archive.bump(7)')==((11,),)
        assert sql_rows(c,"SELECT index_name FROM velndb_indexes() WHERE schema_name='archive'")==(('qty_idx',),)
        for stmt in ["INSERT INTO archive.items VALUES (51,'calm',1)","INSERT INTO archive.items VALUES (60,NULL,1)","INSERT INTO archive.items VALUES (60,'calm',0)"]:
            scalar_error(c,stmt,'Constraint')
        scalar_error(c,"INSERT INTO archive.items VALUES (60,'unknown',1)",'Conversion')
        sql_ok(c,"INSERT INTO archive.items(m,qty) VALUES ('calm',2)")
        assert sql_rows(c,'SELECT max(id) FROM archive.items')==((53,),)
    data=next(p for p in files if {'id':51,'m':'calm','qty':4} in independent_rows(p))
    parquet_material(data,[{'id':'cannot convert','m':'calm','qty':4}])
    with session_database() as db:
        c=db.connect(); sql_ok(c,'SET errors_as_json=true')
        scalar_error(c,f'IMPORT DATABASE {sql_literal(folder)}','Conversion')
