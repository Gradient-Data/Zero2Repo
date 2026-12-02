# feature: F15

from _helpers import unordered_equal, TemporalValue
from datetime import date, datetime
from F01_helpers import session_database, sql_ok, sql_rows, sql_declared_type
from F02_helpers import scalar_error
from F05_helpers import relational_connection
from F15_helpers import (sql_literal, write_text_material, csv_material, csv_relation,
                         csv_result, exchange_csv_records, compress_material)


def test_explicit_csv_interpretation_and_table_import(relational_connection, tmp_path):
    # F15.T01
    c = relational_connection
    p = write_text_material(tmp_path/'typed.csv',
        'discard this preamble\nid;text;day;stamp\n'
        '1;\'semi;colon\';29/02/2024;29/02/2024 13:14:15\n'
        '2;\'it\\\'s\';01/03/2024;01/03/2024 00:00:00\n'
        '3;\'two\nlines\';02/03/2024;02/03/2024 01:02:03\n'
        '4;\'\';NA;NA\n5;NA;03/03/2024;03/03/2024 03:04:05\n')
    options = ("auto_detect=false, columns={'id':'INTEGER','text':'VARCHAR','day':'DATE','stamp':'TIMESTAMP'}, "
               "delim=';', quote=chr(39), escape=chr(92), header=true, skip=1, nullstr='NA', "
               "dateformat='%d/%m/%Y', timestampformat='%d/%m/%Y %H:%M:%S'")
    result = csv_result(c, p, options)
    assert tuple((x.name,x.logical_type.name) for x in result.columns) == (
        ('id','INTEGER'),('text','VARCHAR'),('day','DATE'),('stamp','TIMESTAMP'))
    expected = ((1,'semi;colon','2024-02-29','2024-02-29 13:14:15'),
                (2,"it's",'2024-03-01','2024-03-01 00:00:00'),
                (3,'two\nlines','2024-03-02','2024-03-02 01:02:03'),
                (4,'',None,None),(5,None,'2024-03-03','2024-03-03 03:04:05'))
    expected = tuple((i,t,TemporalValue((date.fromisoformat(d)-date(1970,1,1)).days,'days') if d else None,
                      TemporalValue(int((datetime.fromisoformat(ts)-datetime(1970,1,1)).total_seconds())*1000000,'microseconds') if ts else None)
                     for i,t,d,ts in expected)
    projection = 'id,text,day,stamp'
    assert unordered_equal(csv_result(c,p,options,projection).rows, expected)
    sql_ok(c,'CREATE TABLE imported(id INTEGER,text VARCHAR,day DATE,stamp TIMESTAMP)')
    sql_ok(c, f"COPY imported FROM {sql_literal(p)} (FORMAT CSV, DELIMITER ';', QUOTE '''', ESCAPE '\\', HEADER true, SKIP 1, NULL 'NA', DATEFORMAT '%d/%m/%Y', TIMESTAMPFORMAT '%d/%m/%Y %H:%M:%S')")
    assert unordered_equal(sql_rows(c,f'SELECT {projection} FROM imported'), expected)
    # Double-quote escaping and empty unquoted fields are independently selected.
    p2=write_text_material(tmp_path/'doubled.csv','7,"a""b",\n8,"",filled\n')
    r=csv_result(c,p2,"auto_detect=false,header=false,columns={'i':'INTEGER','s':'VARCHAR','t':'VARCHAR'},quote='\"',escape='\"',nullstr='',allow_quoted_nulls=true")
    assert unordered_equal(r.rows,((7,'a"b',None),(8,None,'filled')))
    r=csv_result(c,p2,"auto_detect=false,header=false,columns={'i':'INTEGER','s':'VARCHAR','t':'VARCHAR'},nullstr='',allow_quoted_nulls=false")
    assert unordered_equal(r.rows,((7,'a"b',None),(8,'','filled')))


def test_csv_option_utf8_size_boundaries(relational_connection, tmp_path):
    # F15.T02: byte lengths, not Unicode code-point counts.
    c=relational_connection
    for i,delimiter in enumerate(['|','||','|||','||||','éé','😀']):
        p=write_text_material(tmp_path/f'boundary{i}.csv', f'17{delimiter}oak\n23{delimiter}elm\n')
        r=csv_result(c,p,f"auto_detect=false,header=false,columns={{'n':'INTEGER','s':'VARCHAR'}},delim={sql_literal(delimiter)},quote='',escape=''")
        assert unordered_equal(r.rows,((17,'oak'),(23,'elm')))
    p=write_text_material(tmp_path/'single.csv','a,b|c\n"literal"\n')
    assert unordered_equal(csv_result(c,p,"auto_detect=false,header=false,columns={'s':'VARCHAR'},delim='',quote='',escape=''").rows,
                           (('a,b|c',),('"literal"',)))
    for option,value in [('delim','|||||'),('delim','ééx'),('quote','xx'),('quote','é'),('escape','xx'),('escape','é')]:
        opts = "auto_detect=false,header=false,columns={'s':'VARCHAR'}," + option + '=' + sql_literal(value)
        scalar_error(c, f"SELECT * FROM {csv_relation(p, opts)}", 'Invalid Input')


def test_auto_dialects_header_and_explicit_overrides(relational_connection, tmp_path):
    # F15.T03: each finite inference member is witnessed, without ambiguous dialects.
    c=relational_connection
    scenarios=[(',', '"', '"'),('|',"'", "'"),(';','"','\\'),('\t',"'",'\\'),(',', '"', "'"),('|', "'", '"'),(',',None,None)]
    for i,(delimiter,quote,escape) in enumerate(scenarios):
        rows=[('record','payload'),(11,'plain'),(19,'next')]
        if quote:
            rows=[('record','payload'),(11,f'left{delimiter}right'),(19,f'a{delimiter}{quote}b')]
            p=csv_material(tmp_path/f'auto{i}.csv',rows,delimiter=delimiter,quotechar=quote,
                           escapechar=escape if escape!=quote else None,doublequote=escape==quote)
        else:
            p=write_text_material(tmp_path/f'auto{i}.csv','record,payload\n11,a"b\n19,c\'d\n')
            rows=[('record','payload'),(11,'a"b'),(19,"c'd")]
        r=csv_result(c,p,'sample_size=-1')
        assert tuple((x.name,x.logical_type.name) for x in r.columns)==(('record','BIGINT'),('payload','VARCHAR'))
        assert unordered_equal(r.rows,tuple(rows[1:]))
    # No escaping is needed in this unambiguous quoted dialect.
    p=write_text_material(tmp_path/'noescape.csv','record;payload\n31;"a;b"\n41;"c;d"\n')
    assert unordered_equal(csv_result(c,p,'sample_size=-1').rows,((31,'a;b'),(41,'c;d')))
    p=write_text_material(tmp_path/'override.csv','007|"one,two"\n009|"three,four"\n')
    r=csv_result(c,p,"delim='|',quote='\"',escape='\"',header=false,columns={'code':'VARCHAR','label':'VARCHAR'}")
    assert tuple(x.name for x in r.columns)==('code','label')
    assert unordered_equal(r.rows,(('007','one,two'),('009','three,four')))
    # A text-looking first record is data when header is explicitly disabled.
    p=write_text_material(tmp_path/'head.csv','n,label\n5,five\n8,eight\n')
    assert unordered_equal(csv_result(c,p,"header=false,all_varchar=true").rows,
                           (('n','label'),('5','five'),('8','eight')))


def test_whole_file_single_candidate_and_text_only(relational_connection, tmp_path):
    # F15.T04: late records participate in whole-file inference.
    c=relational_connection
    for candidate, good, converted in [
        ('BOOLEAN',['true','FALSE'],[True,False]),
        ('BIGINT',['17','-23'],[17,-23]),
        ('DOUBLE',['1.25','-2.5'],[1.25,-2.5]),
        ('DATE',['2024-02-29','2025-01-03'],[TemporalValue(19782,'days'),TemporalValue(20091,'days')])]:
        records=[(good[0],good[0])]*2600+[(good[1],'not-convertible')]
        p=csv_material(tmp_path/f'{candidate}.csv', records)
        options=f"delim=',',quote='\"',escape='\"',header=false,sample_size=-1,auto_type_candidates=['{candidate}']"
        r=csv_result(c,p,options)
        expected=[(converted[0],good[0])]*2600+[(converted[1],'not-convertible')]
        assert unordered_equal(r.rows,expected)
        types=sql_rows(c,f'SELECT typeof(column0),typeof(column1) FROM {csv_relation(p,options)} LIMIT 1')
        assert len(types) == 1
        assert tuple(sql_declared_type(c, t) for t in types[0]) == tuple(
            sql_declared_type(c, t) for t in (candidate, 'VARCHAR'))
        r=csv_result(c,p,options+',all_varchar=true')
        assert tuple(x.logical_type.name for x in r.columns)==('VARCHAR','VARCHAR')
        assert unordered_equal(r.rows,records)


def test_default_csv_numeric_type_inference(relational_connection, tmp_path):
    # F15.T05
    c=relational_connection
    rows=[('TrUe','9223372036854775807','9223372036854775808',str(2**127),'1.25'),
          ('false','-9223372036854775808',str(-(2**100)),str(-(2**140)),'-2.5'),
          ('','','','','')]
    p=csv_material(tmp_path/'numbers.csv',rows)
    options="delim=',',header=false,sample_size=-1,nullstr=''"
    types = sql_rows(c,f'SELECT typeof(column0),typeof(column1),typeof(column2),typeof(column3),typeof(column4) FROM {csv_relation(p,options)} LIMIT 1')
    assert len(types) == 1
    assert tuple(sql_declared_type(c, t) for t in types[0]) == tuple(
        sql_declared_type(c, t) for t in ('BOOLEAN','BIGINT','HUGEINT','BIGNUM','DOUBLE'))
    r=csv_result(c,p,options,'column0,column1,column2,(column3+1)::VARCHAR,column4')
    assert unordered_equal(r.rows,((True,2**63-1,2**63,str(2**127+1),1.25),
        (False,-2**63,-2**100,str(-(2**140)+1),-2.5),(None,None,None,None,None)))


def test_strict_csv_failures_and_source_locations(relational_connection, tmp_path):
    # F15.T06: fixed diagnostic labels carry locations, not free prose matching.
    c=relational_connection
    options="auto_detect=false,header=false,columns={'id':'INTEGER','s':'VARCHAR'},strict_mode=true,null_padding=false,ignore_errors=false,parallel=false"
    p=write_text_material(tmp_path/'valid.csv','1,oak\n2,elm\n')
    assert unordered_equal(csv_result(c,p,options).rows,((1,'oak'),(2,'elm')))
    for name,text,category in [('quote','1,oak\n2,"closed"oops\n3,elm\n','Invalid Input'),
                               ('wide','1,oak\n2,elm,extra\n','Invalid Input'),
                               ('short','1,oak\n2\n','Invalid Input'),
                               ('cast','1,oak\nwrong,elm\n','Conversion')]:
        p=write_text_material(tmp_path/f'{name}.csv',text)
        error=scalar_error(c,f'SELECT * FROM {csv_relation(p,options)}',category)
        lines=error['exception_message'].splitlines()
        assert 'CSV Error on Line: 2' in lines
        assert f'  file = {p}' in lines
    scalar_error(c,f"SELECT * FROM {csv_relation(tmp_path/'missing.csv',options)}",'IO')


def test_row_rejects_locations_categories_and_null_padding(relational_connection, tmp_path):
    # F15.T07
    c=relational_connection
    p=write_text_material(tmp_path/'reject.csv','1,oak\nwrong,elm\n3,ash,extra\n4\n5,pine\n5,pine\n')
    options="auto_detect=false,header=false,columns={'id':'INTEGER','s':'VARCHAR'},strict_mode=true,null_padding=false,ignore_errors=true,store_rejects=true,parallel=false"
    assert unordered_equal(csv_result(c,p,options).rows,((1,'oak'),(5,'pine'),(5,'pine')))
    r=sql_rows(c,'SELECT s.file_path,e.line,e.error_type FROM reject_errors e JOIN reject_scans s USING(scan_id,file_id)')
    assert unordered_equal(r,((str(p),2,'CAST'),(str(p),3,'TOO MANY COLUMNS'),(str(p),4,'MISSING COLUMNS')))
    p2=write_text_material(tmp_path/'padding.csv','1,oak\n4\n5,pine\n')
    base="auto_detect=false,header=false,columns={'id':'INTEGER','s':'VARCHAR'},strict_mode=true,ignore_errors=false"
    scalar_error(c,f'SELECT * FROM {csv_relation(p2,base+",null_padding=false")}', 'Invalid Input')
    assert unordered_equal(csv_result(c,p2,base+',null_padding=true').rows,((1,'oak'),(4,None),(5,'pine')))


def test_multifile_alignment_and_filename(relational_connection, tmp_path):
    # F15.T08
    c=relational_connection
    a=write_text_material(tmp_path/'a.csv','id,label\n1,oak\n1,oak\n')
    b=write_text_material(tmp_path/'b.csv','label,id,score\nelm,2,1.5\n')
    opts="header=true,union_by_name=true,filename=true,sample_size=-1"
    expected=((1,'oak',None,str(a)),(1,'oak',None,str(a)),(2,'elm',1.5,str(b)))
    for source in [[b,a],tmp_path/'[ab].csv']:
        r=csv_result(c,source,opts,'id,label,score,filename')
        assert unordered_equal(r.rows,expected)
        assert tuple(x.logical_type.name for x in r.columns)==('BIGINT','VARCHAR','DOUBLE','VARCHAR')
    d=write_text_material(tmp_path/'d.csv','different,heading\n3,ash\n')
    assert unordered_equal(csv_result(c,[a,d],"auto_detect=false,header=true,columns={'id':'INTEGER','label':'VARCHAR'},union_by_name=false,filename=true",'id,label,filename').rows,
        ((1,'oak',str(a)),(1,'oak',str(a)),(3,'ash',str(d))))
    # Same-named numeric columns choose a compatible common type.
    e=write_text_material(tmp_path/'e.csv','id,label\n2.5,fir\n')
    r=csv_result(c,[a,e],'header=true,union_by_name=true','id,label')
    assert tuple(x.logical_type.name for x in r.columns)==('DOUBLE','VARCHAR')
    assert unordered_equal(r.rows,((1.0,'oak'),(1.0,'oak'),(2.5,'fir')))
    incompatible = "auto_detect=false,header=true,columns={'id':'INTEGER','label':'VARCHAR'},strict_mode=true,null_padding=false,union_by_name=false"
    bad_positional=write_text_material(tmp_path/'bad_positional.csv','label,id\nelm,2\n')
    scalar_error(c,f"SELECT * FROM {csv_relation([a,bad_positional], incompatible)}", 'Conversion')


def test_csv_export_formats_compression_and_access_error(relational_connection, tmp_path):
    # F15.T09: independently parse actual bytes as well as reading them back.
    c=relational_connection
    sql_ok(c,'CREATE TABLE outbound(id INTEGER,s VARCHAR,d DATE,t TIMESTAMP)')
    sql_ok(c,"INSERT INTO outbound VALUES (1,'a;line'||chr(10)||'it''s',DATE '2024-02-29',TIMESTAMP '2024-02-29 12:34:56'),(2,'',NULL,NULL),(3,NULL,DATE '2025-01-03',TIMESTAMP '2025-01-03 00:00:00'),(3,NULL,DATE '2025-01-03',TIMESTAMP '2025-01-03 00:00:00')")
    source=((1,"a;line\nit's",'2024-02-29','2024-02-29 12:34:56'),(2,'',None,None),
            (3,None,'2025-01-03','2025-01-03 00:00:00'),(3,None,'2025-01-03','2025-01-03 00:00:00'))
    source = tuple((i,t,TemporalValue((date.fromisoformat(d)-date(1970,1,1)).days,'days') if d else None,
                    TemporalValue(int((datetime.fromisoformat(ts)-datetime(1970,1,1)).total_seconds())*1000000,'microseconds') if ts else None)
                   for i,t,d,ts in source)
    for compression in ['none','gzip','zstd']:
        p=tmp_path/f'export_{compression}.csv'
        sql_ok(c,f"COPY (SELECT * FROM outbound ORDER BY id) TO {sql_literal(p)} (FORMAT CSV,HEADER true,DELIMITER ';',QUOTE '''',ESCAPE '\\',NULL 'MISSING',DATEFORMAT '%d/%m/%Y',TIMESTAMPFORMAT '%d/%m/%Y %H:%M:%S',COMPRESSION '{compression}')")
        parsed=exchange_csv_records(p,compression=compression,delimiter=';',quotechar="'",escapechar='\\',doublequote=False)
        assert parsed[0]==('id','s','d','t')
        assert unordered_equal(parsed[1:],(('1',"a;line\nit's",'29/02/2024','29/02/2024 12:34:56'),('2','','MISSING','MISSING'),('3','MISSING','03/01/2025','03/01/2025 00:00:00'),('3','MISSING','03/01/2025','03/01/2025 00:00:00')))
        opts=f"auto_detect=false,columns={{'id':'INTEGER','s':'VARCHAR','d':'DATE','t':'TIMESTAMP'}},header=true,delim=';',quote=chr(39),escape=chr(92),nullstr='MISSING',dateformat='%d/%m/%Y',timestampformat='%d/%m/%Y %H:%M:%S',compression='{compression}'"
        assert unordered_equal(csv_result(c,p,opts,'id,s,d,t').rows,source)
        # Independently compressed input prevents a paired fake codec passing.
        independent=tmp_path/f'input_{compression}.csv'
        independent.write_bytes(compress_material(b'id,s\n7,cedar\n8,\n',compression))
        assert unordered_equal(csv_result(c,independent,f"header=true,columns={{'id':'INTEGER','s':'VARCHAR'}},compression='{compression}'").rows,((7,'cedar'),(8,None)))
    p=tmp_path/'no_header.csv'
    sql_ok(c,f"COPY (SELECT id,s FROM outbound WHERE id=2) TO {sql_literal(p)} (FORMAT CSV,HEADER false)")
    assert exchange_csv_records(p)==(('2',''),)
    scalar_error(c,f"COPY outbound TO {sql_literal(tmp_path/'absent'/'out.csv')} (FORMAT CSV)",'IO')


def test_logical_database_transfer_definitions_values_and_failures(tmp_path):
    # F15.T10
    folder=tmp_path/'logical'
    with session_database() as db:
        c=db.connect(); sql_ok(c,'SET errors_as_json=true')
        for statement in [
            'CREATE SCHEMA archive',
            "CREATE TYPE archive.mood AS ENUM ('quiet','busy')",
            'CREATE SEQUENCE archive.serial START 41',
            "CREATE TABLE archive.items(id INTEGER PRIMARY KEY DEFAULT nextval('archive.serial'),m archive.mood NOT NULL,qty INTEGER CHECK(qty>0),tag VARCHAR UNIQUE)",
            "INSERT INTO archive.items(m,qty,tag) VALUES ('quiet',3,'oak'),('busy',7,NULL)",
            'CREATE TABLE archive.empty_table(n INTEGER)',
            'CREATE INDEX qty_idx ON archive.items(qty)',
            'CREATE VIEW archive.summary AS SELECT sum(qty) AS total FROM archive.items',
            'CREATE MACRO archive.bump(x) AS x+9',
            'CREATE MACRO archive.selected() AS TABLE SELECT id,qty FROM archive.items WHERE qty>4',
            'CREATE TEMP TABLE transient(n INTEGER)',
            'INSERT INTO transient VALUES (99)',
            f'EXPORT DATABASE {sql_literal(folder)} (FORMAT CSV)',
        ]: sql_ok(c,statement)
    assert (folder/'schema.sql').is_file() and (folder/'load.sql').is_file()
    datafiles=list(folder.glob('*.csv'))
    assert datafiles
    # All exported row data must contain the independently known persistent rows.
    records=[row for p in datafiles for row in exchange_csv_records(p)]
    assert ('41','quiet','3','oak') in records and ('42','busy','7','') in records
    with session_database() as db:
        c=db.connect(); sql_ok(c,'SET errors_as_json=true')
        sql_ok(c,f'IMPORT DATABASE {sql_literal(folder)}')
        assert sql_rows(c,'SELECT id,m::VARCHAR,qty,tag FROM archive.items ORDER BY id')==((41,'quiet',3,'oak'),(42,'busy',7,None))
        empty=sql_ok(c,'SELECT * FROM archive.empty_table')
        assert empty.rows==()
        assert tuple((col.name,col.logical_type.name) for col in empty.columns)==(('n','INTEGER'),)
        assert sql_rows(c,'SELECT * FROM archive.summary')==((10,),)
        assert sql_rows(c,'SELECT archive.bump(6),archive.bump(11)')==((15,20),)
        assert sql_rows(c,'SELECT * FROM archive.selected()')==((42,7),)
        assert sql_rows(c,"SELECT index_name FROM velndb_indexes() WHERE schema_name='archive'")==(('qty_idx',),)
        scalar_error(c,'SELECT * FROM transient','Catalog')
        for statement in ["INSERT INTO archive.items VALUES (41,'quiet',1,'new')", "INSERT INTO archive.items VALUES (50,NULL,1,'new')", "INSERT INTO archive.items VALUES (50,'quiet',0,'new')", "INSERT INTO archive.items VALUES (50,'quiet',1,'oak')"]:
            scalar_error(c,statement,'Constraint')
        scalar_error(c,"INSERT INTO archive.items VALUES (50,'other',1,'new')",'Conversion')
        sql_ok(c,"INSERT INTO archive.items(m,qty,tag) VALUES ('busy',11,'elm')")
        assert sql_rows(c,"SELECT id FROM archive.items WHERE tag='elm'")==((43,),)
        assert sql_rows(c,'SELECT * FROM archive.summary')==((21,),)
        assert sql_rows(c,'SELECT * FROM archive.selected() ORDER BY id')==((42,7),(43,11))
        scalar_error(c,f'IMPORT DATABASE {sql_literal(folder)}','Catalog')
    # Distinct invalid-import causes use fresh destinations.
    def invalid_import(path, category):
        with session_database() as db:
            c=db.connect(); sql_ok(c,'SET errors_as_json=true')
            scalar_error(c,f'IMPORT DATABASE {sql_literal(path)}',category)
    invalid_import(tmp_path/'no_export','IO')
    schema=folder/'schema.sql'
    original=schema.read_bytes()
    try:
        schema.write_text('CREATE TABLE invalid( ;',encoding='utf-8')
        invalid_import(folder,'Parser')
    finally:
        schema.write_bytes(original)
    data=next(p for p in datafiles if ('41','quiet','3','oak') in exchange_csv_records(p))
    data.unlink()
    invalid_import(folder,'IO')
