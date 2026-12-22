# feature: F04
import pytest

from F01_helpers import session_database, sql_ok, sql_rows, sql_failure
from F02_helpers import scalar_row, scalar_error


@pytest.fixture
def c():
    with session_database() as database:
        connection = database.connect()
        sql_ok(connection, 'SET errors_as_json=true')
        yield connection


def test_schema_table_lifecycle_and_cascade(c):
    sql_ok(c, 'CREATE SCHEMA orchard')
    sql_ok(c, 'CREATE SCHEMA meadow')
    sql_ok(c, 'CREATE TABLE orchard.crop(n INTEGER, label VARCHAR)')
    sql_ok(c, "INSERT INTO orchard.crop VALUES (17,'pear')")
    sql_ok(c, 'CREATE TABLE meadow.crop(n INTEGER)')
    sql_ok(c, 'INSERT INTO meadow.crop VALUES (29)')
    scalar_error(c, 'CREATE SCHEMA orchard', 'Catalog')
    scalar_error(c, 'CREATE TABLE orchard.crop(x BOOLEAN)', 'Catalog')
    sql_ok(c, 'CREATE SCHEMA IF NOT EXISTS orchard')
    sql_ok(c, 'CREATE TABLE IF NOT EXISTS orchard.crop(x BOOLEAN)')
    result = sql_ok(c, 'SELECT * FROM orchard.crop')
    assert [(col.name,col.logical_type.name) for col in result.columns] == [('n','INTEGER'),('label','VARCHAR')]
    assert result.rows == ((17,'pear'),)
    assert sql_rows(c, 'SELECT * FROM meadow.crop') == ((29,),)
    scalar_error(c, 'DROP SCHEMA orchard', 'Dependency')
    assert sql_rows(c, 'SELECT * FROM orchard.crop') == ((17,'pear'),)
    sql_ok(c, 'CREATE TYPE orchard.kind AS ENUM (\'fruit\')')
    sql_ok(c, 'CREATE SEQUENCE orchard.serial')
    sql_ok(c, 'DROP SCHEMA orchard CASCADE')
    scalar_error(c, 'SELECT * FROM orchard.crop', 'Catalog')
    scalar_error(c, "SELECT nextval('orchard.serial')", 'Catalog')
    scalar_error(c, "SELECT 'fruit'::orchard.kind", 'Catalog')
    scalar_error(c, 'DROP SCHEMA orchard', 'Catalog')
    sql_ok(c, 'DROP SCHEMA IF EXISTS orchard')
    # Reusing the schema and contained names must not resurrect dropped objects.
    sql_ok(c, 'CREATE SCHEMA orchard')
    scalar_error(c, 'SELECT * FROM orchard.crop', 'Catalog')
    sql_ok(c, 'CREATE TABLE orchard.crop(n INTEGER)')
    sql_ok(c, 'INSERT INTO orchard.crop VALUES (53)')
    assert sql_rows(c, 'SELECT * FROM orchard.crop') == ((53,),)
    sql_ok(c, "CREATE TYPE orchard.kind AS ENUM ('seed')")
    assert scalar_row(c, "'seed'::orchard.kind") == ('seed',)
    sql_ok(c, 'CREATE SEQUENCE orchard.serial START 31')
    assert scalar_row(c, "nextval('orchard.serial')") == (31,)
    sql_ok(c, 'DROP SCHEMA orchard CASCADE')
    sql_ok(c, 'DROP TABLE meadow.crop')
    scalar_error(c, 'SELECT * FROM meadow.crop', 'Catalog')
    sql_ok(c, 'DROP TABLE IF EXISTS meadow.crop')
    sql_ok(c, 'DROP SCHEMA meadow')


def test_schema_selection_and_search_path(c):
    for schema, value in [('north',13),('south',47)]:
        sql_ok(c, f'CREATE SCHEMA {schema}')
        sql_ok(c, f'CREATE TABLE {schema}.marker(n INTEGER)')
        sql_ok(c, f'INSERT INTO {schema}.marker VALUES ({value})')
    sql_ok(c, "SET schema='south'")
    assert sql_rows(c, 'SELECT * FROM marker') == ((47,),)
    sql_ok(c, 'CREATE TABLE local_only(n INTEGER)')
    sql_ok(c, 'INSERT INTO local_only VALUES (83)')
    assert sql_rows(c, 'SELECT * FROM south.local_only') == ((83,),)
    sql_ok(c, "SET search_path='north,south'")
    assert sql_rows(c, 'SELECT * FROM marker') == ((13,),)
    assert sql_rows(c, 'SELECT * FROM local_only') == ((83,),)
    assert sql_rows(c, 'SELECT * FROM south.marker') == ((47,),)
    sql_ok(c, "SET search_path='south,north'")
    assert sql_rows(c, 'SELECT * FROM marker') == ((47,),)
    assert sql_rows(c, 'SELECT * FROM north.marker') == ((13,),)
    scalar_error(c, "SET schema='absent_schema'", 'Catalog')
    scalar_error(c, "SET search_path='absent_schema'", 'Catalog')


def test_connection_local_temporary_tables():
    with session_database() as database:
        owner, other = database.connect(), database.connect()
        for connection in (owner,other):
            sql_ok(connection, 'SET errors_as_json=true')
        sql_ok(owner, 'CREATE TABLE shared(n INTEGER)')
        sql_ok(owner, 'INSERT INTO shared VALUES (23)')
        sql_ok(owner, 'CREATE TEMP TABLE shared(n INTEGER)')
        sql_ok(owner, 'INSERT INTO shared VALUES (61)')
        sql_ok(owner, 'CREATE TEMP TABLE private_only(n INTEGER)')
        sql_ok(owner, 'INSERT INTO private_only VALUES (97)')
        assert sql_rows(owner, 'SELECT * FROM shared') == ((61,),)
        assert sql_rows(owner, 'SELECT * FROM private_only') == ((97,),)
        assert sql_rows(other, 'SELECT * FROM shared') == ((23,),)
        scalar_error(other, 'SELECT * FROM private_only', 'Catalog')
        sql_ok(other, 'CREATE TEMP TABLE private_only(n INTEGER)')
        sql_ok(other, 'INSERT INTO private_only VALUES (41)')
        assert sql_rows(owner, 'SELECT * FROM private_only') == ((97,),)
        assert sql_rows(other, 'SELECT * FROM private_only') == ((41,),)
        owner.close()
        fresh = database.connect()
        sql_ok(fresh, 'SET errors_as_json=true')
        assert sql_rows(fresh, 'SELECT * FROM shared') == ((23,),)
        scalar_error(fresh, 'SELECT * FROM private_only', 'Catalog')
        assert sql_rows(other, 'SELECT * FROM private_only') == ((41,),)


def test_aliases_and_ordered_enumerations(c):
    sql_ok(c, 'CREATE TYPE tally AS BIGINT')
    sql_ok(c, 'CREATE TABLE counts(n tally)')
    sql_ok(c, 'INSERT INTO counts VALUES (5000000000)')
    result = sql_ok(c, 'SELECT n FROM counts')
    assert result.columns[0].logical_type.name == 'BIGINT'
    assert result.rows == ((5000000000,),)
    sql_ok(c, "CREATE TYPE season AS ENUM ('zest','Zest','amber')")
    sql_ok(c, 'CREATE TABLE seasons(s season)')
    sql_ok(c, "INSERT INTO seasons VALUES ('amber'),('Zest'),('zest')")
    assert sql_rows(c, 'SELECT s FROM seasons ORDER BY s') == (('zest',),('Zest',),('amber',))
    assert scalar_row(c, "'zest'::season < 'Zest'::season, 'Zest'::season < 'amber'::season, 'zest'::season = 'Zest'::season") == (True,True,False)
    scalar_error(c, "INSERT INTO seasons VALUES ('ZEST')", 'Conversion')
    sql_ok(c, 'CREATE TYPE empty_kind AS ENUM ()')
    result = sql_ok(c, 'SELECT NULL::empty_kind')
    assert result.columns[0].logical_type.name == 'ENUM'
    assert result.rows == ((None,),)
    scalar_error(c, "SELECT 'anything'::empty_kind", 'Conversion')
    sql_failure(c, "CREATE TYPE repeated AS ENUM ('a','a')")
    sql_failure(c, "CREATE TYPE null_label AS ENUM ('a',NULL)")


def test_sequence_progression_defaults_bounds_and_exhaustion(c):
    # Each expected progression is fixed independently, not derived from product metadata.
    definitions = [
        ('up','',[1,2,3],False),
        ('down','INCREMENT -1',[-1,-2,-3],False),
        ('edge_up','START 9223372036854775807 CYCLE',[9223372036854775807,1,2],False),
        ('edge_down','INCREMENT -1 START -9223372036854775808 CYCLE',[-9223372036854775808,-1,-2],False),
        ('offset_seq','START 8 INCREMENT 3 MINVALUE 2 MAXVALUE 14',[8,11,14],True),
        ('bounded_up','MINVALUE 4 MAXVALUE 6',[4,5,6],True),
        ('bounded_down','INCREMENT -2 MINVALUE -8 MAXVALUE -2',[-2,-4,-6,-8],True),
        ('cycle_up','START 5 INCREMENT 2 MINVALUE 3 MAXVALUE 7 CYCLE',[5,7,3,5],False),
        ('cycle_down','START 0 INCREMENT -2 MINVALUE -2 MAXVALUE 4 CYCLE',[0,-2,4,2],False),
    ]
    for name, options, values, exhausts in definitions:
        sql_ok(c, f'CREATE SEQUENCE {name} {options}')
        scalar_error(c, f"SELECT currval('{name}')", 'Sequence')
        for value in values:
            assert scalar_row(c, f"nextval('{name}')") == (value,)
            assert scalar_row(c, f"currval('{name}')") == (value,)
            assert scalar_row(c, f"currval('{name}')") == (value,)
        if exhausts:
            scalar_error(c, f"SELECT nextval('{name}')", 'Sequence')
            assert scalar_row(c, f"currval('{name}')") == (values[-1],)
    # Assignment accepts the default signed-64 bounds; cycling above observes
    # their allocation. Noncycling overflow at these endpoints is an original
    # limitation recorded in the F04 ledger, not an inclusive-allocation promise.
    for name, edge in [('up',9223372036854775807),('down',-9223372036854775808)]:
        assert scalar_row(c, f"setval('{name}',{edge},false)") == (edge,)

    for options in ('INCREMENT 0','MINVALUE 9 MAXVALUE 4','MINVALUE 4 START 3','MAXVALUE 9 START 10'):
        scalar_error(c, 'CREATE SEQUENCE invalid_seq '+options, 'Parser')


def test_sequence_assignment_allocated_and_pending(c):
    sql_ok(c, 'CREATE SEQUENCE assigned MINVALUE 10 MAXVALUE 30 INCREMENT 3')
    scalar_error(c, "SELECT currval('assigned')", 'Sequence')
    assert scalar_row(c, "setval('assigned',13,false)") == (13,)
    scalar_error(c, "SELECT currval('assigned')", 'Sequence')
    assert scalar_row(c, "nextval('assigned')") == (13,)
    assert scalar_row(c, "setval('assigned',22,false)") == (22,)
    assert scalar_row(c, "currval('assigned')") == (13,)
    assert scalar_row(c, "nextval('assigned')") == (22,)
    for args, value in [('16',16),('19,true',19)]:
        assert scalar_row(c, f"setval('assigned',{args})") == (value,)
        assert scalar_row(c, "currval('assigned')") == (value,)
        assert scalar_row(c, "nextval('assigned')") == (value+3,)
    for edge in (10,30):
        assert scalar_row(c, f"setval('assigned',{edge},false)") == (edge,)
        assert scalar_row(c, "nextval('assigned')") == (edge,)
    for value in (9,31):
        scalar_error(c, f"SELECT setval('assigned',{value},false)", 'Sequence')
        assert scalar_row(c, "currval('assigned')") == (30,)


def test_case_insensitive_identifiers_and_case_sensitive_values(c):
    sql_ok(c, 'CREATE SCHEMA MiXeD')
    sql_ok(c, 'CREATE TABLE mixed.CrOp("Leaf Count" INTEGER, "tag!?" VARCHAR)')
    sql_ok(c, "INSERT INTO MIXED.crop VALUES (7,'Birch'),(9,'birch')")
    assert sql_rows(c, 'SELECT "LEAF COUNT", "TAG!?" FROM "mIxEd"."cRoP" ORDER BY "leaf count"') == ((7,'Birch'),(9,'birch'))
    assert sql_rows(c, "SELECT \"Leaf Count\" FROM mixed.crop WHERE \"tag!?\"='birch'") == ((9,),)
    scalar_error(c, 'CREATE TABLE "MIXED"."CROP"(n INTEGER)', 'Catalog')
    sql_ok(c, 'CREATE TYPE mixed."Shade!" AS ENUM (\'Blue\',\'blue\')')
    sql_ok(c, 'CREATE TABLE mixed."Paint Box"(s mixed."sHADE!")')
    sql_ok(c, "INSERT INTO MIXED.\"paint box\" VALUES ('Blue'),('blue')")
    assert sql_rows(c, 'SELECT s FROM mixed."PAINT BOX" ORDER BY s') == (('Blue',),('blue',))
    scalar_error(c, "INSERT INTO mixed.\"Paint Box\" VALUES ('BLUE')", 'Conversion')
    sql_ok(c, 'CREATE SEQUENCE mixed."Serial No!" START 12')
    assert scalar_row(c, "nextval('MIXED.\"sERIAL nO!\"')") == (12,)
