# feature: F10
from F01_helpers import session_database, sql_ok, sql_rows
from F02_helpers import scalar_error
from F05_helpers import relational_connection


def test_views_current_data_lifecycle_and_temporary_scope():
    # F10.T01: read through both connections; no creation-time materialization.
    with session_database() as database:
        owner, reader = database.connect(), database.connect()
        for c in (owner, reader):
            sql_ok(c, 'SET errors_as_json=true')
        sql_ok(owner, 'CREATE TABLE readings(k INTEGER, amount INTEGER)')
        sql_ok(owner, 'INSERT INTO readings VALUES (1,7),(2,11)')
        sql_ok(owner, 'CREATE VIEW scaled(key, total) AS SELECT k, amount*3 FROM readings')
        result = sql_ok(reader, 'SELECT * FROM scaled ORDER BY key')
        assert tuple(col.name for col in result.columns) == ('key', 'total')
        assert result.rows == ((1,21),(2,33))
        sql_ok(owner, 'UPDATE readings SET amount=13 WHERE k=1')
        sql_ok(owner, 'INSERT INTO readings VALUES (3,17)')
        assert sql_rows(reader, 'SELECT * FROM scaled ORDER BY key') == ((1,39),(2,33),(3,51))
        sql_ok(owner, 'BEGIN')
        sql_ok(owner, 'UPDATE readings SET amount=19 WHERE k=2')
        assert sql_rows(owner, 'SELECT total FROM scaled WHERE key=2') == ((57,),)
        assert sql_rows(reader, 'SELECT total FROM scaled WHERE key=2') == ((33,),)
        sql_ok(owner, 'ROLLBACK')
        for statement, category in [
            ('INSERT INTO scaled VALUES (4,99)', 'Catalog'),
            ('UPDATE scaled SET total=0', 'Binder'),
            ('DELETE FROM scaled', 'Binder'),
        ]:
            scalar_error(owner, statement, category)
            assert sql_rows(reader, 'SELECT * FROM scaled ORDER BY key') == ((1,39),(2,33),(3,51))
        sql_ok(owner, 'CREATE OR REPLACE VIEW scaled AS SELECT sum(amount) AS total FROM readings')
        assert sql_rows(reader, 'SELECT * FROM scaled') == ((41,),)
        sql_ok(owner, 'CREATE TEMP VIEW private_reading AS SELECT total+5 AS n FROM scaled')
        assert sql_rows(owner, 'SELECT * FROM private_reading') == ((46,),)
        scalar_error(reader, 'SELECT * FROM private_reading', 'Catalog')
        owner.close()
        fresh = database.connect()
        sql_ok(fresh, 'SET errors_as_json=true')
        scalar_error(fresh, 'SELECT * FROM private_reading', 'Catalog')
        assert sql_rows(fresh, 'SELECT * FROM scaled') == ((41,),)
        sql_ok(fresh, 'DROP VIEW scaled')
        scalar_error(reader, 'SELECT * FROM scaled', 'Catalog')


def test_macro_arguments_lifecycle_and_temporary_scope():
    # F10.T02: the same binding obligations apply to scalar and table macros.
    with session_database() as database:
        owner, reader = database.connect(), database.connect()
        for c in (owner, reader):
            sql_ok(c, 'SET errors_as_json=true')
        sql_ok(owner, 'CREATE MACRO adjust(a,b:=3,c:=2) AS a*b+c')
        sql_ok(owner, 'CREATE MACRO adjusted(a,b:=3,c:=2) AS TABLE SELECT a*b+c AS answer')
        for name, prefix in [('adjust','SELECT '),('adjusted','SELECT * FROM ')]:
            for arguments, expected in [('4',14),('4,5,7',27),('4,b:=5',22),
                                        ('4,c:=7,b:=5',27),('a:=6,b:=2,c:=1',13)]:
                assert sql_rows(reader, f'{prefix}{name}({arguments})') == ((expected,),)
            for arguments in ['', '1,2,3,4', '4,unknown:=5', '4,b:=5,b:=6', '4,a:=5']:
                scalar_error(reader, f'{prefix}{name}({arguments})', 'Binder')
        # A relation macro must also compute a real variable-size relation.
        sql_ok(owner, 'CREATE TABLE samples(n INTEGER)')
        sql_ok(owner, 'INSERT INTO samples VALUES (2),(5),(8)')
        sql_ok(owner, 'CREATE MACRO selected(lo,delta:=4) AS TABLE SELECT n+delta AS v FROM samples WHERE n>=lo')
        assert sql_rows(reader, 'SELECT * FROM selected(5) ORDER BY v') == ((9,),(12,))
        assert sql_rows(reader, 'SELECT * FROM selected(2,delta:=1) ORDER BY v') == ((3,),(6,),(9,))
        for name, tail, invocation in [
            ('adjust', 'a-b-c', 'SELECT adjust(9)'),
            ('adjusted', 'TABLE SELECT a-b-c AS answer', 'SELECT * FROM adjusted(9)'),
        ]:
            sql_ok(owner, f'CREATE OR REPLACE MACRO {name}(a,b:=3,c:=2) AS {tail}')
            assert sql_rows(reader, invocation) == ((4,),)
            sql_ok(owner, f'DROP MACRO {"TABLE " if name == "adjusted" else ""}{name}')
            scalar_error(reader, invocation, 'Catalog')
        sql_ok(owner, 'CREATE TEMP MACRO local_scalar(x) AS x*7')
        sql_ok(owner, 'CREATE TEMP MACRO local_table(x) AS TABLE SELECT x-3 AS v')
        for statement, expected in [('SELECT local_scalar(6)',42),('SELECT * FROM local_table(11)',8)]:
            assert sql_rows(owner, statement) == ((expected,),)
            scalar_error(reader, statement, 'Catalog')
        owner.close()
        fresh = database.connect()
        sql_ok(fresh, 'SET errors_as_json=true')
        scalar_error(fresh, 'SELECT local_scalar(6)', 'Catalog')
        scalar_error(fresh, 'SELECT * FROM local_table(11)', 'Catalog')
        assert sql_rows(fresh, 'SELECT * FROM selected(5) ORDER BY v') == ((9,),(12,))


def test_composition_source_resolution_and_evolving_schema(relational_connection):
    # F10.T03: source resolution is observed on the view-reading path.
    c = relational_connection
    sql_ok(c, 'CREATE MACRO twice(x) AS x*2')
    sql_ok(c, 'CREATE MACRO shifted(x) AS twice(x)+3')
    sql_ok(c, 'CREATE MACRO expanded(x) AS TABLE SELECT shifted(x) AS n')
    sql_ok(c, 'CREATE VIEW inner_v AS SELECT * FROM expanded(8)')
    sql_ok(c, 'CREATE VIEW outer_v AS SELECT twice(n) AS n FROM inner_v')
    assert sql_rows(c, 'SELECT * FROM outer_v') == ((38,),)
    sql_ok(c, 'CREATE MACRO from_view(delta) AS TABLE SELECT n+delta AS n FROM outer_v')
    assert sql_rows(c, 'SELECT * FROM from_view(5)') == ((43,),)
    for schema, value in [('home',23),('away',71)]:
        sql_ok(c, f'CREATE SCHEMA {schema}')
        sql_ok(c, f'CREATE TABLE {schema}.source(n INTEGER)')
        sql_ok(c, f'INSERT INTO {schema}.source VALUES ({value})')
    sql_ok(c, "SET schema='home'")
    sql_ok(c, 'CREATE VIEW home.bound AS SELECT n+1 AS n FROM source')
    sql_ok(c, "SET schema='away'")
    assert sql_rows(c, 'SELECT * FROM home.bound') == ((24,),)
    sql_ok(c, "ATTACH ':memory:' AS elsewhere")
    sql_ok(c, 'CREATE SCHEMA elsewhere.home')
    sql_ok(c, 'CREATE TABLE elsewhere.home.source AS SELECT 109 AS n')
    sql_ok(c, 'USE elsewhere.home')
    assert sql_rows(c, 'SELECT * FROM memory.home.bound') == ((24,),)
    sql_ok(c, 'USE memory.main')
    # Do not SET dependency protection: the disabled default is part of this path.
    sql_ok(c, 'CREATE TABLE evolving(old_name INTEGER)')
    sql_ok(c, 'INSERT INTO evolving VALUES (31)')
    sql_ok(c, 'CREATE VIEW all_columns AS SELECT * FROM evolving')
    sql_ok(c, 'CREATE VIEW explicit_column AS SELECT old_name FROM evolving')
    assert sql_rows(c, 'SELECT * FROM explicit_column') == ((31,),)
    sql_ok(c, 'ALTER TABLE evolving RENAME old_name TO new_name')
    sql_ok(c, 'ALTER TABLE evolving ADD COLUMN label VARCHAR DEFAULT \'seed\'')
    sql_ok(c, 'ALTER TABLE evolving ALTER new_name TYPE VARCHAR')
    result = sql_ok(c, 'SELECT * FROM all_columns')
    assert tuple((col.name,col.logical_type.name) for col in result.columns) == (
        ('new_name','VARCHAR'),('label','VARCHAR'))
    assert result.rows == (('31','seed'),)
    scalar_error(c, 'SELECT * FROM explicit_column', 'Binder')
    sql_ok(c, 'DROP TABLE evolving')
    sql_ok(c, 'CREATE TABLE evolving(reborn BOOLEAN)')
    sql_ok(c, 'INSERT INTO evolving VALUES (true)')
    result = sql_ok(c, 'SELECT * FROM all_columns')
    assert tuple((col.name,col.logical_type.name) for col in result.columns) == (('reborn','BOOLEAN'),)
    assert result.rows == ((True,),)


def test_view_dependency_protection_and_cascade(relational_connection):
    # F10.T04: rejection must leave both source and dependent view usable.
    c = relational_connection
    sql_ok(c, 'SET enable_view_dependencies=true')
    sql_ok(c, 'CREATE TABLE protected(n INTEGER)')
    sql_ok(c, 'INSERT INTO protected VALUES (37),(43)')
    sql_ok(c, 'CREATE VIEW dependent AS SELECT n*2 AS doubled FROM protected')
    assert sql_rows(c, 'SELECT * FROM dependent ORDER BY doubled') == ((74,),(86,))
    for statement in ['ALTER TABLE protected ALTER n TYPE VARCHAR',
                      'ALTER TABLE protected RENAME n TO renamed',
                      'DROP TABLE protected']:
        scalar_error(c, statement, 'Dependency')
        result = sql_ok(c, 'SELECT * FROM protected ORDER BY n')
        assert tuple((col.name,col.logical_type.name) for col in result.columns) == (('n','INTEGER'),)
        assert result.rows == ((37,),(43,))
        assert sql_rows(c, 'SELECT * FROM dependent ORDER BY doubled') == ((74,),(86,))
    sql_ok(c, 'DROP TABLE protected CASCADE')
    scalar_error(c, 'SELECT * FROM protected', 'Catalog')
    scalar_error(c, 'SELECT * FROM dependent', 'Catalog')
    sql_ok(c, 'CREATE TABLE protected(n INTEGER)')
    sql_ok(c, 'INSERT INTO protected VALUES (59)')
    assert sql_rows(c, 'SELECT * FROM protected') == ((59,),)
    scalar_error(c, 'SELECT * FROM dependent', 'Catalog')


def test_ordinary_and_deferred_view_binding(relational_connection):
    # F10.T05: distinguish creation validation from read-time validation.
    c = relational_connection
    scalar_error(c, 'CREATE VIEW ordinary AS SELECT n+4 AS v FROM future_source', 'Catalog')
    scalar_error(c, 'SELECT * FROM ordinary', 'Catalog')
    sql_ok(c, 'CREATE VIEW delayed WITH (DEFER_BINDING) AS SELECT n+4 AS v FROM future_source')
    scalar_error(c, 'SELECT * FROM delayed', 'Catalog')
    sql_ok(c, 'CREATE TABLE future_source(wrong_column INTEGER)')
    sql_ok(c, 'INSERT INTO future_source VALUES (61)')
    scalar_error(c, 'SELECT * FROM delayed', 'Binder')
    scalar_error(c, 'CREATE VIEW ordinary AS SELECT n+4 AS v FROM future_source', 'Binder')
    sql_ok(c, 'ALTER TABLE future_source RENAME wrong_column TO n')
    assert sql_rows(c, 'SELECT * FROM delayed') == ((65,),)
    sql_ok(c, 'CREATE VIEW ordinary AS SELECT n+4 AS v FROM future_source')
    assert sql_rows(c, 'SELECT * FROM ordinary') == ((65,),)
    sql_ok(c, 'INSERT INTO future_source VALUES (73)')
    assert sql_rows(c, 'SELECT * FROM delayed ORDER BY v') == ((65,),(77,))
