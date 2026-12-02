# feature: F20
"""Catalog visibility, relation metadata and independently observed diagnostics."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import threading
import re
import time

from _helpers import unordered_equal
from F01_helpers import session_database, sql_ok, sql_rows, sql_declared_type
from F02_helpers import scalar_error
from F18_helpers import integration_api
from F19_helpers import register_scalar
from F20_helpers import (catalog_records, diagnostic_plan, diagnostic_nodes,
                         run_diagnostic_native)


def test_transactional_catalog_objects_and_definitions():
    with session_database() as db:
        c, observer = db.connect(), db.connect()
        sql_ok(c, "ATTACH ':memory:' AS annex")
        assert sql_rows(c, "SELECT database_name FROM velndb_databases() WHERE database_name='annex'") == (('annex',),)
        inventory = {'schemas':1,'tables':2,'columns':6,'views':1,'types':1,
                     'functions':1,'sequences':1,'indexes':1,'constraints':4,'triggers':1}
        sql_ok(c, 'BEGIN')
        sql_ok(c, 'CREATE SCHEMA diag')
        sql_ok(c, "CREATE TYPE diag.shade AS ENUM ('ochre','violet')")
        sql_ok(c, 'CREATE TABLE diag.items(id INTEGER PRIMARY KEY, v INTEGER UNIQUE IMMEDIATE, d INTEGER UNIQUE DEFERRED, note VARCHAR DEFAULT \'seed\')')
        sql_ok(c, 'CREATE TABLE diag.audit(i INTEGER)')
        sql_ok(c, 'CREATE VIEW diag.visible AS SELECT id+7 AS shifted FROM diag.items')
        sql_ok(c, 'CREATE MACRO diag.scale(x) AS x*3+2')
        sql_ok(c, 'CREATE SEQUENCE diag.serial START 13 INCREMENT 4 MINVALUE 1 MAXVALUE 97 CYCLE')
        sql_ok(c, 'CREATE UNIQUE INDEX note_idx ON diag.items(note)')
        sql_ok(c, 'CREATE TRIGGER stamp AFTER INSERT ON diag.items FOR EACH ROW INSERT INTO diag.audit VALUES (NEW.id)')
        sql_ok(c, 'CREATE TEMP TABLE fleeting(z INTEGER NOT NULL)')
        assert sql_rows(c, "SELECT database_name,schema_name FROM velndb_schemas() WHERE schema_name='diag'") == (('memory','diag'),)
        assert sql_rows(observer, "SELECT schema_name FROM velndb_schemas() WHERE schema_name='diag'") == ()
        for relation in inventory:
            assert sql_rows(observer, f"SELECT schema_name FROM velndb_{relation}() WHERE schema_name='diag'") == ()
        tables = catalog_records(c, "SELECT database_name,schema_name,table_name,temporary,sql FROM velndb_tables() WHERE schema_name='diag' OR table_name='fleeting'")
        assert {(r['database_name'],r['schema_name'],r['table_name'],r['temporary']) for r in tables} == {('memory','diag','items',False),('memory','diag','audit',False),('temp','main','fleeting',True)}
        columns = sql_rows(c, "SELECT column_name,data_type,is_nullable FROM velndb_columns() WHERE schema_name='diag' AND table_name='items' ORDER BY column_index")
        assert tuple((n,sql_declared_type(c,t),nullable) for n,t,nullable in columns) == tuple(
            (n,sql_declared_type(c,t),nullable) for n,t,nullable in
            (('id','INTEGER',False),('v','INTEGER',True),('d','INTEGER',True),('note','VARCHAR',True)))
        assert sql_rows(c, "SELECT column_name,is_nullable FROM information_schema.columns WHERE table_schema='diag' AND table_name='items' ORDER BY ordinal_position") == (('id','NO'),('v','YES'),('d','YES'),('note','YES'))
        constraints = sql_rows(c, "SELECT constraint_type,constraint_column_names,constraint_check_mode FROM velndb_constraints() WHERE schema_name='diag' AND table_name='items'")
        assert unordered_equal(constraints, (('PRIMARY KEY',('id',),'DEFAULT'),('UNIQUE',('v',),'IMMEDIATE'),('UNIQUE',('d',),'DEFERRED'),('NOT NULL',('id',),'DEFAULT')))
        assert unordered_equal(sql_rows(c, "SELECT constraint_type,is_deferrable,initially_deferred FROM information_schema.table_constraints WHERE table_schema='diag' AND constraint_type IN ('PRIMARY KEY','UNIQUE')"), (('PRIMARY KEY','NO','NO'),('UNIQUE','NO','NO'),('UNIQUE','YES','YES')))
        assert sql_rows(c, "SELECT database_name,schema_name,type_name,logical_type,labels FROM velndb_types() WHERE schema_name='diag'") == (('memory','diag','shade','ENUM',('ochre','violet')),)
        macro = catalog_records(c, "SELECT database_name,schema_name,function_name,function_type,parameters,macro_definition FROM velndb_functions() WHERE schema_name='diag'")
        assert len(macro) == 1
        m = macro[0]
        assert (m['database_name'],m['schema_name'],m['function_name'],m['function_type'],m['parameters']) == ('memory','diag','scale','macro',('x',))
        # Evaluate the published definition, rather than its incidental SQL layout.
        assert sql_rows(c, 'SELECT '+m['macro_definition']+' FROM (VALUES (5),(-2)) t(x) ORDER BY x') == ((-4,),(17,))
        assert {('abs','scalar'),('range','table'),('sum','aggregate')} <= set(sql_rows(c, "SELECT DISTINCT function_name,function_type FROM velndb_functions() WHERE function_name IN ('abs','sum','range')"))
        bigint = sql_declared_type(c, 'BIGINT')
        overloads = sql_rows(c, "SELECT return_type,parameter_types FROM velndb_functions() WHERE function_name='abs' AND function_type='scalar'")
        matching = [(result, params) for result, params in overloads
                    if tuple(sql_declared_type(c,t) for t in params) == (bigint,)]
        assert len(matching) == 1 and sql_declared_type(c, matching[0][0]) == bigint
        double = sql_declared_type(c, 'DOUBLE')
        overloads = sql_rows(c, "SELECT return_type,parameter_types FROM velndb_functions() WHERE function_name='avg' AND function_type='aggregate'")
        aggregate_types = [(result,) for result, params in overloads
                           if tuple(sql_declared_type(c,t) for t in params) == (double,)]
        assert len(aggregate_types) == 1 and aggregate_types[0][0]
        described_aggregate = catalog_records(c, 'DESCRIBE SELECT avg(x) AS mean FROM (VALUES (1.0::DOUBLE),(2.0::DOUBLE)) t(x)')
        assert sql_declared_type(c, aggregate_types[0][0]) == sql_declared_type(c, described_aggregate[0]['column_type'])
        seq = catalog_records(c, "SELECT database_name,schema_name,sequence_name,temporary,start_value,min_value,max_value,increment_by,cycle,sql FROM velndb_sequences() WHERE schema_name='diag'")
        assert len(seq) == 1
        assert tuple(seq[0][k] for k in ('database_name','schema_name','sequence_name','temporary','start_value','min_value','max_value','increment_by','cycle')) == ('memory','diag','serial',False,13,1,97,4,True)
        index = catalog_records(c, "SELECT database_name,schema_name,table_name,index_name,is_unique,sql FROM velndb_indexes() WHERE schema_name='diag'")
        assert len(index) == 1
        assert tuple(index[0][k] for k in ('database_name','schema_name','table_name','index_name','is_unique')) == ('memory','diag','items','note_idx',True)
        view = catalog_records(c, "SELECT database_name,schema_name,view_name,temporary,sql FROM velndb_views() WHERE schema_name='diag'")
        assert len(view) == 1
        assert tuple(view[0][k] for k in ('database_name','schema_name','view_name','temporary')) == ('memory','diag','visible',False)
        trigger = catalog_records(c, "SELECT database_name,schema_name,table_name,trigger_name,temporary,action_timing,event_manipulation,for_each,sql FROM velndb_triggers() WHERE schema_name='diag'")
        assert len(trigger) == 1
        assert tuple(trigger[0][k] for k in ('database_name','schema_name','table_name','trigger_name','temporary','action_timing','event_manipulation','for_each')) == ('memory','diag','items','stamp',False,'AFTER','INSERT','ROW')
        sql_ok(c, "SET schema='diag'")
        # Round-tripping definitions is not the oracle: independently known schema,
        # view result, sequence progression and trigger effect are checked below.
        for kind, name, record in [('VIEW','diag.visible',view[0]),('INDEX','diag.note_idx',index[0]),('TRIGGER','stamp ON diag.items',trigger[0]),('SEQUENCE','diag.serial',seq[0])]:
            sql_ok(c, f'DROP {kind} {name}')
            sql_ok(c, record['sql'])
        sql_ok(c, "INSERT INTO diag.items(id,v,d) VALUES (4,10,20)")
        assert sql_rows(c, 'SELECT * FROM diag.visible') == ((11,),)
        assert sql_rows(c, 'SELECT * FROM diag.audit') == ((4,),)
        assert sql_rows(c, "SELECT nextval('diag.serial')") == ((13,),)
        assert sql_rows(c, "SELECT nextval('diag.serial')") == ((17,),)
        assert sql_rows(c, 'SELECT note FROM diag.items') == (('seed',),)
        sql_ok(c, "SET schema='main'")
        # Rebuild tables from the reported definitions in an independent database,
        # then judge them against the source declarations rather than a round trip.
        with session_database() as rebuilt:
            copy = rebuilt.connect()
            sql_ok(copy, 'SET errors_as_json=true')
            sql_ok(copy, 'CREATE SCHEMA diag')
            sql_ok(copy, "SET schema='diag'")
            for record in tables:
                sql_ok(copy, record['sql'])
            description = catalog_records(copy, 'DESCRIBE diag.items')
            assert [(r['column_name'],sql_declared_type(copy,r['column_type']),r['null']) for r in description] == [
                (n,sql_declared_type(copy,t),nullable) for n,t,nullable in
                [('id','INTEGER','NO'),('v','INTEGER','YES'),('d','INTEGER','YES'),('note','VARCHAR','YES')]]
            sql_ok(copy, index[0]['sql'])
            sql_ok(copy, "INSERT INTO diag.items(id,v,d) VALUES (1,2,3)")
            assert sql_rows(copy, 'SELECT * FROM diag.items') == ((1,2,3,'seed'),)
            scalar_error(copy, "INSERT INTO diag.items VALUES (2,4,5,'seed')", 'Constraint')
            assert sql_rows(copy, 'SELECT * FROM diag.items') == ((1,2,3,'seed'),)
            # Definitions must retain each declared key independently of the
            # separately reconstructed note index.
            for values in ("(1,4,5,'primary')", "(2,2,5,'immediate')"):
                scalar_error(copy, 'INSERT INTO diag.items VALUES '+values, 'Constraint')
                assert sql_rows(copy, 'SELECT * FROM diag.items') == ((1,2,3,'seed'),)
            sql_ok(copy, 'BEGIN')
            sql_ok(copy, "INSERT INTO diag.items VALUES (2,4,3,'deferred')")
            assert sql_rows(copy, 'SELECT * FROM diag.items ORDER BY id') == (
                (1,2,3,'seed'),(2,4,3,'deferred'))
            scalar_error(copy, 'COMMIT', 'TransactionContext')
            assert sql_rows(copy, 'SELECT * FROM diag.items') == ((1,2,3,'seed'),)
        sql_ok(c, 'COMMIT')
        for relation, count in inventory.items():
            assert sql_rows(observer, f"SELECT count(*) FROM velndb_{relation}() WHERE schema_name='diag'") == ((count,),)
        all_columns = sql_rows(observer, "SELECT table_name,column_name,data_type FROM velndb_columns() WHERE schema_name='diag'")
        assert unordered_equal([(table,name,sql_declared_type(observer,typ)) for table,name,typ in all_columns],
            [(table,name,sql_declared_type(observer,typ)) for table,name,typ in
             [('audit','i','INTEGER'),('items','id','INTEGER'),('items','v','INTEGER'),
              ('items','d','INTEGER'),('items','note','VARCHAR'),('visible','shifted','INTEGER')]])
        sql_ok(observer, 'BEGIN')
        assert sql_rows(observer, "SELECT table_name FROM velndb_tables() WHERE schema_name='diag' ORDER BY table_name") == (('audit',),('items',))
        sql_ok(c, 'ALTER TABLE diag.items ADD COLUMN fresh BOOLEAN')
        assert sql_rows(observer, "SELECT column_name FROM velndb_columns() WHERE schema_name='diag' AND table_name='items' ORDER BY column_index") == (('id',),('v',),('d',),('note',))
        assert sql_rows(c, "SELECT column_name FROM velndb_columns() WHERE schema_name='diag' AND table_name='items' ORDER BY column_index") == (('id',),('v',),('d',),('note',),('fresh',))
        sql_ok(observer, 'COMMIT')
        assert sql_rows(observer, "SELECT column_name FROM velndb_columns() WHERE schema_name='diag' AND table_name='items' AND column_name='fresh'") == (('fresh',),)
        sql_ok(c, 'BEGIN')
        sql_ok(c, 'DROP VIEW diag.visible')
        assert sql_rows(c, "SELECT view_name FROM velndb_views() WHERE schema_name='diag'") == ()
        assert sql_rows(observer, "SELECT view_name FROM velndb_views() WHERE schema_name='diag'") == (('visible',),)
        sql_ok(c, 'ROLLBACK')
        assert sql_rows(c, "SELECT view_name FROM velndb_views() WHERE schema_name='diag'") == (('visible',),)
        sql_ok(c, 'DROP SCHEMA diag CASCADE')
        for relation in ('schemas','tables','columns','views','types','functions','sequences','indexes','constraints','triggers'):
            assert sql_rows(observer, f"SELECT schema_name FROM velndb_{relation}() WHERE schema_name='diag'") == ()


def test_describe_output_names_types_order_and_nullability():
    with session_database() as db:
        c = db.connect()
        sql_ok(c, 'CREATE TABLE described(id INTEGER NOT NULL, label VARCHAR, cost DECIMAL(8,2))')
        sql_ok(c, "INSERT INTO described VALUES (9,'elm',12.50),(3,NULL,-7.25)")
        rows = catalog_records(c, 'DESCRIBE described')
        assert [(r['column_name'],sql_declared_type(c,r['column_type']),r['null']) for r in rows] == [
            (n,sql_declared_type(c,t),nullable) for n,t,nullable in [('id','INTEGER','NO'),('label','VARCHAR','YES'),('cost','DECIMAL(8,2)','YES')]]
        rows = catalog_records(c, 'DESCRIBE SELECT cost AS amount, label AS species, id AS identity FROM described WHERE id>0')
        assert [(r['column_name'],sql_declared_type(c,r['column_type']),r['null']) for r in rows] == [
            (n,sql_declared_type(c,t),nullable) for n,t,nullable in [('amount','DECIMAL(8,2)','YES'),('species','VARCHAR','YES'),('identity','INTEGER','NO')]]
        empty = catalog_records(c, 'DESCRIBE SELECT label AS leaf, id AS identifier FROM described WHERE false')
        assert [(r['column_name'],sql_declared_type(c,r['column_type']),r['null']) for r in empty] == [
            (n,sql_declared_type(c,t),nullable) for n,t,nullable in [('leaf','VARCHAR','YES'),('identifier','INTEGER','NO')]]


def test_summary_population_null_percentages_and_extrema():
    with session_database() as db:
        c = db.connect()
        sql_ok(c, 'CREATE TABLE summarized(n INTEGER, word VARCHAR, vacant INTEGER)')
        sql_ok(c, "INSERT INTO summarized VALUES (-7,'birch',NULL),(12,'ash',NULL),(NULL,NULL,NULL),(3,'elm',NULL)")
        def check_summary(query, expected):
            records = catalog_records(c, query)
            assert len(records) == len(expected)
            assert {r['column_name'] for r in records} == set(expected)
            for r in records:
                count, lo, hi, percentage = expected[r['column_name']]
                assert (r['count'],r['min'],r['max']) == (count,lo,hi), r
                if count:
                    assert Decimal(str(r['null_percentage'])) == Decimal(percentage), r
        for query, expected in [
            ('SUMMARIZE summarized', {'n':(4,'-7','12',25),'word':(4,'ash','elm',25),'vacant':(4,None,None,100)}),
            ('SUMMARIZE SELECT n,word,vacant FROM summarized WHERE n>=3', {'n':(2,'3','12',0),'word':(2,'ash','elm',0),'vacant':(2,None,None,100)}),
            ('SUMMARIZE SELECT n,word,vacant FROM summarized WHERE false', {'n':(0,None,None,None),'word':(0,None,None,None),'vacant':(0,None,None,None)})]:
            check_summary(query, expected)
        # Repeating the same public query must reflect changed source values,
        # not a cached description from the first call.
        sql_ok(c, "INSERT INTO summarized VALUES (-70,'zebra',NULL),(120,'acacia',NULL),(NULL,NULL,NULL),(NULL,NULL,NULL)")
        check_summary('SUMMARIZE summarized', {
            'n':(8,'-70','120',37.5), 'word':(8,'acacia','zebra',37.5),
            'vacant':(8,None,None,100)})


def test_explain_operations_estimates_without_modification():
    with session_database() as db:
        c = db.connect()
        sql_ok(c, 'CREATE TABLE plan_source AS SELECT i AS id, i%5 AS g FROM range(60) t(i)')
        sql_ok(c, 'CREATE TABLE plan_other AS SELECT i AS id FROM range(15) t(i)')
        # Disable optimizer transformations so the requested relational operations
        # remain present, without requiring any particular physical tree shape.
        sql_ok(c, 'PRAGMA disable_optimizer')
        sql_ok(c, 'CREATE VIEW planned AS SELECT s.g,sum(s.id) AS total FROM plan_source s JOIN plan_other o ON s.id=o.id WHERE s.id%3=1 GROUP BY s.g')
        query = 'SELECT * FROM planned ORDER BY total'
        nodes = diagnostic_nodes(diagnostic_plan(c, query))
        names = {n['name'].strip() for n in nodes}
        assert any('SCAN' in n for n in names), names
        assert 'FILTER' in names, names
        assert any('JOIN' in n or 'CROSS_PRODUCT' in n for n in names), names
        assert any('GROUP_BY' in n or 'AGGREGATE' in n for n in names), names
        assert 'ORDER_BY' in names, names
        estimates = [n['extra_info']['Estimated Cardinality'] for n in nodes if 'Estimated Cardinality' in n['extra_info']]
        assert estimates and all(isinstance(e,str) and re.fullmatch(r'[0-9]+',e) for e in estimates), estimates
        assert any(int(e)>0 for e in estimates), estimates
        before = tuple((i,i%5) for i in range(60))
        assert sql_rows(c, 'SELECT * FROM plan_source ORDER BY id') == before
        for statement in ('INSERT INTO plan_source VALUES (99,9)', 'UPDATE plan_source SET g=81 WHERE id=4', 'DELETE FROM plan_source WHERE id<10'):
            modification = diagnostic_nodes(diagnostic_plan(c, statement))
            assert any(statement.split()[0] in n['name'] for n in modification), modification
            assert sql_rows(c, 'SELECT * FROM plan_source ORDER BY id') == before


def test_analyze_actual_rows_modifications_and_elapsed_time():
    run_diagnostic_native('_analyze_actual_rows_modifications_and_elapsed_time')


def _analyze_actual_rows_modifications_and_elapsed_time():
    with integration_api() as a:
        a.rows('SET threads=1')
        a.rows('CREATE TABLE measured(value BIGINT)')
        entered, release = threading.Event(), threading.Event()
        gate_times = {}
        def transform(x):
            if not entered.is_set():
                gate_times['enter'] = time.monotonic()
                entered.set()
                assert release.wait(10), 'External gate was not released'
                gate_times['resume'] = time.monotonic()
            return x*3+1
        live = register_scalar(a, 'f20_gate', transform)
        statement = 'INSERT INTO measured SELECT f20_gate(i) FROM range(7) t(i)'
        reports = []
        for interval in (.08,.25,.60):
            a.rows('DELETE FROM measured')
            entered.clear()
            release.clear()
            def execute():
                before = time.monotonic()
                document = diagnostic_plan(a, statement, analyze=True)
                return document,before,time.monotonic()
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(execute)
                try:
                    assert entered.wait(10), 'Analysis never executed registered computation'
                    # Only this external release interval changes between trials.
                    time.sleep(interval)
                    gate_times['release'] = time.monotonic()
                finally:
                    release.set()
                doc, before, after = future.result(timeout=15)
            assert not live[1], live[1]
            assert a.rows('SELECT value FROM measured ORDER BY value') == tuple((i*3+1,) for i in range(7))
            nodes = diagnostic_nodes(doc['operator'], analyze=True)
            assert any(n['type']=='TABLE_SCAN' and n['intermediate_rows']==7 for n in nodes), nodes
            assert any(n['type']=='PROJECTION' and n['intermediate_rows']==7 for n in nodes), nodes
            assert any(n['type']=='INSERT' for n in nodes), nodes
            elapsed = doc['query']['total_time']
            assert isinstance(elapsed,(int,float))
            # Independent bounds: query includes the entire externally held gate
            # and cannot exceed the complete public call. Five milliseconds is a
            # measurement tolerance specified by FP-20.05.
            lower = gate_times['release']-gate_times['enter']
            upper = after-before
            assert lower-.005 <= elapsed <= upper+.005, (lower,elapsed,upper)
            reports.append((lower,elapsed,upper))
        print('F20 independent timing bounds (seconds):', reports)
        # Selection analysis reports the actual filtered population, not the
        # input population or a single count for every operator.
        a.rows('PRAGMA disable_optimizer')
        previous = 7
        for population in (7,23,103):
            if population > previous:
                a.rows(f'INSERT INTO measured SELECT i*3+1 FROM range({previous},{population}) t(i)')
            previous = population
            doc = diagnostic_plan(a, 'SELECT value FROM measured WHERE value>10 ORDER BY value', analyze=True)
            nodes = diagnostic_nodes(doc['operator'], analyze=True)
            selected_rows = tuple((i*3+1,) for i in range(population) if i*3+1 > 10)
            assert a.rows('SELECT value FROM measured WHERE value>10 ORDER BY value') == selected_rows
            assert any(n['type']=='TABLE_SCAN' and n['intermediate_rows']==population for n in nodes), nodes
            assert any(n['type']=='FILTER' and n['intermediate_rows']==len(selected_rows) for n in nodes), nodes
            assert any(n['type']=='ORDER_BY' and n['intermediate_rows']==len(selected_rows) for n in nodes), nodes
