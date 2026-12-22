# feature: F13
"""Durability and ownership judged by SQL after independent process opens."""
from decimal import Decimal
import datetime as dt

from _helpers import TemporalValue
from F01_helpers import sql_ok, sql_rows
from F02_helpers import scalar_error
from F13_helpers import (
    durable_database, durable_connection, refused_open, interrupted_database,
)


def test_persistent_objects_values_and_invalid_files(tmp_path):
    path = tmp_path / 'catalog.db'
    with durable_database(path) as db:
        c = durable_connection(db)
        for sql in [
            'CREATE SCHEMA archive',
            "CREATE TYPE archive.mood AS ENUM ('quiet','loud')",
            'CREATE SEQUENCE archive.ids START 41',
            '''CREATE TABLE archive.items(
                id INTEGER PRIMARY KEY DEFAULT nextval('archive.ids'),
                label VARCHAR NOT NULL UNIQUE, amount DECIMAL(12,3) CHECK(amount>=0),
                mood archive.mood, payload BLOB, tags INTEGER[], stamp DATE)''',
            "INSERT INTO archive.items(label,amount,mood,payload,tags,stamp) VALUES ('first',12.375,'quiet',from_hex('00FF41'),[3,NULL,8],DATE '2024-02-29')",
            'CREATE INDEX item_amount ON archive.items(amount)',
            'CREATE VIEW archive.summary AS SELECT label,amount*2 AS doubled FROM archive.items',
            'CREATE MACRO archive.bump(x) AS x+17',
            'CREATE TABLE archive.audit(mark INTEGER)',
            'CREATE TRIGGER record_insert AFTER INSERT ON archive.items INSERT INTO archive.audit VALUES (73)',
            'CREATE TEMP TABLE transient(i INTEGER)',
            'INSERT INTO transient VALUES (9)',
        ]:
            sql_ok(c, sql)
        assert sql_rows(c, 'SELECT id FROM archive.items') == ((41,),)
    with durable_database(path) as db:
        c = durable_connection(db)
        result = sql_ok(c, "SELECT id,label,amount,mood,payload,tags,stamp FROM archive.items")
        assert result.rows == ((41, 'first', Decimal('12.375'), 'quiet', b'\x00\xffA', (3,None,8),
                                TemporalValue((dt.date(2024,2,29)-dt.date(1970,1,1)).days,'days')),)
        assert tuple(col.logical_type.name for col in result.columns) == ('INTEGER','VARCHAR','DECIMAL','ENUM','BLOB','LIST','DATE')
        assert sql_rows(c, 'SELECT * FROM archive.summary') == (('first',Decimal('24.750')),)
        assert sql_rows(c, 'SELECT archive.bump(5)') == ((22,),)
        assert sql_rows(c, "SELECT index_name FROM velndb_indexes() WHERE schema_name='archive'") == (('item_amount',),)
        scalar_error(c, 'SELECT * FROM transient', 'Catalog')
        for sql in [
            "INSERT INTO archive.items(id,label) VALUES (41,'duplicate')",
            "INSERT INTO archive.items(id,label) VALUES (99,'first')",
            "INSERT INTO archive.items(id,label) VALUES (99,NULL)",
            "INSERT INTO archive.items(id,label,amount) VALUES (99,'negative',-1)",
        ]:
            scalar_error(c, sql, 'Constraint')
        sql_ok(c, "INSERT INTO archive.items(label,amount,mood) VALUES ('second',2.125,'loud')")
        assert sql_rows(c, "SELECT id,mood FROM archive.items WHERE label='second'") == ((42,'loud'),)
        assert sql_rows(c, 'SELECT * FROM archive.audit') == ((73,),)
    invalid = tmp_path / 'not-a-database'
    invalid.write_bytes(b'This is an ordinary text document.\n' * 64)
    refused_open(invalid)
    # A directory cannot be opened as a database, regardless of permission bits.
    refused_open(tmp_path)
    refused_open(tmp_path / 'missing-parent' / 'db')


def test_committed_recovery_after_process_interruption(tmp_path):
    path = tmp_path / 'recover.db'
    with interrupted_database(path) as db:
        c = durable_connection(db)
        sql_ok(c, 'CREATE SCHEMA kept')
        sql_ok(c, 'CREATE TABLE kept.t(id INTEGER PRIMARY KEY, value VARCHAR)')
        sql_ok(c, "INSERT INTO kept.t VALUES (1,'old'),(2,'remove')")
        sql_ok(c, 'BEGIN')
        sql_ok(c, "UPDATE kept.t SET value='committed' WHERE id=1")
        sql_ok(c, 'DELETE FROM kept.t WHERE id=2')
        sql_ok(c, "INSERT INTO kept.t VALUES (3,'new')")
        sql_ok(c, 'CREATE VIEW kept.v AS SELECT * FROM kept.t')
        sql_ok(c, 'COMMIT')
        sql_ok(c, 'BEGIN')
        sql_ok(c, "UPDATE kept.t SET value='unfinished'")
        sql_ok(c, 'DELETE FROM kept.t WHERE id=3')
        sql_ok(c, "INSERT INTO kept.t VALUES (4,'pending')")
        sql_ok(c, 'DROP VIEW kept.v')
        sql_ok(c, 'CREATE SCHEMA discarded')
        sql_ok(c, 'CREATE TABLE kept.unfinished(i INTEGER)')
        assert sql_rows(c, 'SELECT * FROM kept.t ORDER BY id') == ((1,'unfinished'),(4,'pending'))
    with durable_database(path) as db:
        c = durable_connection(db)
        assert sql_rows(c, 'SELECT * FROM kept.v ORDER BY id') == ((1,'committed'),(3,'new'))
        scalar_error(c, 'SELECT * FROM kept.unfinished', 'Catalog')
        assert sql_rows(c, "SELECT schema_name FROM information_schema.schemata WHERE schema_name='discarded'") == ()
        sql_ok(c, 'BEGIN')
        sql_ok(c, "INSERT INTO kept.t VALUES (5,'after recovery')")
        sql_ok(c, 'COMMIT')
    with durable_database(path) as db:
        assert sql_rows(durable_connection(db), 'SELECT * FROM kept.t ORDER BY id') == ((1,'committed'),(3,'new'),(5,'after recovery'))


def test_checkpoints_preserve_state_and_transaction_boundaries(tmp_path):
    path = tmp_path / 'checkpoint.db'
    with interrupted_database(path) as db:
        a, b = durable_connection(db), durable_connection(db)
        sql_ok(a, 'CREATE TABLE t(i INTEGER)')
        sql_ok(a, 'INSERT INTO t VALUES (11),(27)')
        sql_ok(a, 'CHECKPOINT')
        sql_ok(b, 'BEGIN')
        sql_ok(b, 'UPDATE t SET i=i+100')
        assert sql_rows(b, 'SELECT * FROM t ORDER BY i') == ((111,),(127,))
        checkpoint = a.query('CHECKPOINT')
        if checkpoint.status == 0:
            assert checkpoint.error is None
            checkpoint.rows  # Complete consumption also has to succeed.
        else:
            assert checkpoint.status == 1 and checkpoint.error is not None
            assert checkpoint.error.json()['exception_type'] == 'TransactionContext'
        assert sql_rows(a, 'SELECT * FROM t ORDER BY i') == ((11,),(27,))
        sql_ok(b, 'ROLLBACK')
        sql_ok(a, 'CHECKPOINT')
        sql_ok(a, 'BEGIN')
        sql_ok(a, 'INSERT INTO t VALUES (99)')
        scalar_error(a, 'CHECKPOINT', 'TransactionContext')
        sql_ok(a, 'ROLLBACK')
        assert sql_rows(b, 'SELECT * FROM t ORDER BY i') == ((11,),(27,))
        sql_ok(a, 'CHECKPOINT')
        sql_ok(b, 'BEGIN')
        sql_ok(b, 'DELETE FROM t')
        assert sql_rows(b, 'SELECT * FROM t') == ()
    with durable_database(path) as db:
        assert sql_rows(durable_connection(db), 'SELECT * FROM t ORDER BY i') == ((11,),(27,))


def test_readonly_queries_write_refusals_and_invalid_opens(tmp_path):
    path = tmp_path / 'readonly.db'
    with durable_database(path) as db:
        c = durable_connection(db)
        sql_ok(c, 'CREATE TABLE t(i INTEGER)')
        sql_ok(c, 'INSERT INTO t VALUES (13),(29)')
    with durable_database(path, readonly=True) as db:
        c = durable_connection(db)
        assert sql_rows(c, 'SELECT * FROM t ORDER BY i') == ((13,),(29,))
        for sql in ['INSERT INTO t VALUES (7)', 'UPDATE t SET i=0', 'DELETE FROM t',
                    'CREATE TABLE forbidden(i INTEGER)', 'ALTER TABLE t ADD COLUMN j INTEGER', 'DROP TABLE t']:
            scalar_error(c, sql, 'Invalid Input')
        assert sql_rows(c, 'SELECT * FROM t ORDER BY i') == ((13,),(29,))
    refused_open(tmp_path / 'absent.db', readonly=True)
    refused_open(None, readonly=True)
    refused_open(':memory:', readonly=True)
    with durable_database(path) as db:
        c = durable_connection(db)
        assert sql_rows(c, 'SELECT * FROM t ORDER BY i') == ((13,),(29,))
        scalar_error(c, 'SELECT * FROM forbidden', 'Catalog')


def test_cross_process_ownership_combinations(tmp_path):
    path = tmp_path / 'ownership.db'
    with durable_database(path) as db:
        c = durable_connection(db)
        sql_ok(c, 'CREATE TABLE t(i INTEGER)')
        sql_ok(c, 'INSERT INTO t VALUES (37)')
        for readonly in (False, True):
            refused_open(path, readonly=readonly)
        assert sql_rows(c, 'SELECT * FROM t') == ((37,),)
        sql_ok(c, 'INSERT INTO t VALUES (51)')
    with durable_database(path, readonly=True) as first:
        a = durable_connection(first)
        with durable_database(path, readonly=True) as second:
            b = durable_connection(second)
            assert sql_rows(a, 'SELECT * FROM t ORDER BY i') == ((37,),(51,))
            assert sql_rows(b, 'SELECT * FROM t ORDER BY i') == ((37,),(51,))
            refused_open(path)
        refused_open(path)
        assert sql_rows(a, 'SELECT * FROM t ORDER BY i') == ((37,),(51,))
    with durable_database(path) as db:
        c = durable_connection(db)
        sql_ok(c, 'INSERT INTO t VALUES (68)')
        assert sql_rows(c, 'SELECT * FROM t ORDER BY i') == ((37,),(51,),(68,))
