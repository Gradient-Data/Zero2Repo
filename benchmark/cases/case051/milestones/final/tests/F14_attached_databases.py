# feature: F14
"""Attached database workspace behavior through public SQL/C API results."""
from F01_helpers import sql_ok, sql_rows
from F02_helpers import scalar_error
from F13_helpers import durable_database, durable_connection


def test_named_attachments_and_access_modes(tmp_path):
    existing = tmp_path / 'existing.db'
    with durable_database(existing) as db:
        c = durable_connection(db)
        sql_ok(c, 'CREATE TABLE t(i INTEGER)')
        sql_ok(c, 'INSERT INTO t VALUES (14),(28)')
    with durable_database() as db:
        c = durable_connection(db)
        sql_ok(c, f"ATTACH '{existing}' AS archive (READ_ONLY)")
        sql_ok(c, f"ATTACH '{tmp_path / 'new.db'}' AS fresh")
        sql_ok(c, "ATTACH ':memory:' AS scratch")
        assert sql_rows(c, 'SELECT * FROM archive.main.t ORDER BY i') == ((14,), (28,))
        for name, value in [('fresh', 51), ('scratch', 73)]:
            sql_ok(c, f'CREATE TABLE {name}.main.t(i INTEGER)')
            sql_ok(c, f'INSERT INTO {name}.main.t VALUES ({value})')
            assert sql_rows(c, f'SELECT * FROM {name}.main.t') == ((value,),)
        scalar_error(c, 'INSERT INTO archive.t VALUES (9)', 'Invalid Input')
        scalar_error(c, 'CREATE TABLE archive.forbidden(i INTEGER)', 'Invalid Input')
        scalar_error(c, "ATTACH ':memory:' AS fresh", 'Binder')
        scalar_error(c, f"ATTACH '{tmp_path / 'missing.db'}' AS absent (READ_ONLY)", 'IO')
        assert sql_rows(c, 'SELECT * FROM archive.t ORDER BY i') == ((14,), (28,))
    with durable_database(tmp_path / 'new.db') as db:
        assert sql_rows(durable_connection(db), 'SELECT * FROM t') == ((51,),)


def test_cross_database_relations_and_default_selection():
    with durable_database() as db:
        c = durable_connection(db)
        for name in ['west', 'east']:
            sql_ok(c, f"ATTACH ':memory:' AS {name}")
            sql_ok(c, f'CREATE TABLE {name}.t(id INTEGER, amount INTEGER)')
        sql_ok(c, 'INSERT INTO west.t VALUES (1,10),(2,30),(2,30)')
        sql_ok(c, 'INSERT INTO east.t VALUES (2,7),(3,9)')
        assert sql_rows(c, 'SELECT w.id,w.amount+e.amount FROM west.t w JOIN east.t e USING(id) ORDER BY ALL') == ((2,37),(2,37))
        assert sql_rows(c, 'SELECT * FROM west.t UNION ALL SELECT * FROM east.t ORDER BY ALL') == ((1,10),(2,7),(2,30),(2,30),(3,9))
        sql_ok(c, 'CREATE TABLE east.selected AS SELECT id,amount*2 AS amount FROM west.t WHERE id=2')
        assert sql_rows(c, 'SELECT * FROM east.selected') == ((2,60),(2,60))
        for name, expected in [('west', ((1,10),(2,30),(2,30))), ('east', ((2,7),(3,9)))]:
            sql_ok(c, f'USE {name}')
            assert sql_rows(c, 'SELECT * FROM t ORDER BY ALL') == expected
            assert sql_rows(c, 'SELECT * FROM west.t ORDER BY ALL') == ((1,10),(2,30),(2,30))
        scalar_error(c, 'SELECT * FROM unknown_database.main.t', 'Catalog')
        scalar_error(c, 'USE unknown_database', 'Catalog')


def test_detach_reattach_and_default_guard(tmp_path):
    path = tmp_path / 'retained.db'
    with durable_database() as db:
        c = durable_connection(db)
        sql_ok(c, f"ATTACH '{path}' AS kept")
        sql_ok(c, 'CREATE TABLE kept.t(i INTEGER)')
        sql_ok(c, 'INSERT INTO kept.t VALUES (19),(43)')
        sql_ok(c, "ATTACH ':memory:' AS other")
        sql_ok(c, 'USE kept')
        scalar_error(c, 'DETACH kept', 'Binder')
        assert sql_rows(c, 'SELECT * FROM t ORDER BY i') == ((19,),(43,))
        sql_ok(c, 'USE other')
        sql_ok(c, 'DETACH kept')
        scalar_error(c, 'SELECT * FROM kept.main.t', 'Catalog')
        sql_ok(c, f"ATTACH '{path}' AS restored")
        assert sql_rows(c, 'SELECT * FROM restored.t ORDER BY i') == ((19,),(43,))
        scalar_error(c, 'SELECT * FROM kept.main.t', 'Catalog')
        sql_ok(c, 'INSERT INTO restored.t VALUES (67)')
        sql_ok(c, 'DETACH restored')
    with durable_database(path) as db:
        assert sql_rows(durable_connection(db), 'SELECT * FROM t ORDER BY i') == ((19,),(43,),(67,))


def test_single_database_transaction_writes_and_temporary_objects(tmp_path):
    with durable_database() as db:
        c = durable_connection(db)
        for name, value in [('alpha', 11), ('beta', 23)]:
            sql_ok(c, f"ATTACH '{tmp_path / (name + '.db')}' AS {name}")
            sql_ok(c, f'CREATE TABLE {name}.t(i INTEGER)')
            sql_ok(c, f'INSERT INTO {name}.t VALUES ({value})')
        sql_ok(c, 'BEGIN')
        assert sql_rows(c, 'SELECT a.i,b.i FROM alpha.t a CROSS JOIN beta.t b') == ((11,23),)
        sql_ok(c, 'CREATE TEMP TABLE local_t(i INTEGER)')
        sql_ok(c, 'INSERT INTO local_t VALUES (5)')
        sql_ok(c, 'INSERT INTO beta.t SELECT i FROM local_t')
        sql_ok(c, 'UPDATE local_t SET i=8')
        sql_ok(c, 'INSERT INTO beta.t SELECT i FROM local_t')
        sql_ok(c, 'COMMIT')
        assert sql_rows(c, 'SELECT * FROM local_t') == ((8,),)
        assert sql_rows(c, 'SELECT * FROM beta.t ORDER BY i') == ((5,),(8,),(23,))
        sql_ok(c, 'BEGIN')
        sql_ok(c, 'INSERT INTO alpha.t VALUES (99)')
        scalar_error(c, 'INSERT INTO beta.t VALUES (77)', 'TransactionContext')
        sql_ok(c, 'ROLLBACK')
        assert sql_rows(c, 'SELECT * FROM alpha.t') == ((11,),)
        assert sql_rows(c, 'SELECT * FROM beta.t ORDER BY i') == ((5,),(8,),(23,))
        sql_ok(c, 'BEGIN')
        sql_ok(c, 'INSERT INTO beta.t VALUES (31)')
        scalar_error(c, 'CREATE TABLE alpha.forbidden(i INTEGER)', 'TransactionContext')
        sql_ok(c, 'ROLLBACK')
        assert sql_rows(c, 'SELECT * FROM beta.t ORDER BY i') == ((5,),(8,),(23,))
    for name, rows in [('alpha', ((11,),)), ('beta', ((5,),(8,),(23,)))]:
        with durable_database(tmp_path / (name + '.db')) as db:
            assert sql_rows(durable_connection(db), 'SELECT * FROM t ORDER BY i') == rows


def test_database_copy_definitions_data_and_target_restrictions(tmp_path):
    with durable_database() as db:
        c = durable_connection(db)
        for name in ['source', 'whole', 'parts']:
            sql_ok(c, f"ATTACH ':memory:' AS {name}")
        for statement in [
            'USE source', 'CREATE SCHEMA app',
            "CREATE TYPE app.mood AS ENUM ('calm','busy')",
            'CREATE SEQUENCE app.ids START 40',
            "CREATE TABLE app.parent(id INTEGER PRIMARY KEY DEFAULT nextval('app.ids'), label VARCHAR NOT NULL, code INTEGER UNIQUE, qty INTEGER CHECK(qty>0), doubled INTEGER GENERATED ALWAYS AS (qty*2), mood app.mood DEFAULT 'calm')",
            'CREATE INDEX quantity_idx ON app.parent(qty)',
            'CREATE UNIQUE INDEX label_idx ON app.parent(label)',
            'CREATE TABLE app.child(pid INTEGER REFERENCES app.parent(id), note VARCHAR)',
            "INSERT INTO app.parent(label,code,qty) VALUES ('first',6,3)",
            "INSERT INTO app.child VALUES (40,'repeat'),(40,'repeat')",
            'CREATE VIEW app.v AS SELECT label,doubled FROM app.parent',
            'CREATE MACRO app.bump(x) AS x+13',
            'CREATE SCHEMA parts.app',
            'COPY FROM DATABASE source TO whole',
            'COPY FROM DATABASE source TO parts (SCHEMA)',
        ]:
            sql_ok(c, statement)
        assert sql_rows(c, 'SELECT * FROM parts.app.parent') == ()
        assert sql_rows(c, 'SELECT * FROM parts.app.child') == ()
        sql_ok(c, 'COPY FROM DATABASE source TO parts (DATA)')
        for target in ['whole', 'parts']:
            sql_ok(c, f'USE {target}')
            assert sql_rows(c, 'SELECT * FROM app.parent') == ((40,'first',6,3,6,'calm'),)
            assert sql_rows(c, 'SELECT * FROM app.child') == ((40,'repeat'),(40,'repeat'))
            assert sql_rows(c, 'SELECT * FROM app.v') == (('first',6),)
            assert sql_rows(c, 'SELECT app.bump(8)') == ((21,),)
            assert sql_rows(c, "SELECT index_name FROM velndb_indexes() WHERE database_name=current_database() AND schema_name='app' ORDER BY index_name") == (('label_idx',),('quantity_idx',))
            for statement in [
                "INSERT INTO app.parent(id,label,code,qty) VALUES (40,'pk',9,1)",
                "INSERT INTO app.parent(id,label,code,qty) VALUES (90,'first',9,1)",
                "INSERT INTO app.parent(id,label,code,qty) VALUES (90,'unique',6,1)",
                "INSERT INTO app.parent(id,label,code,qty) VALUES (90,NULL,9,1)",
                "INSERT INTO app.parent(id,label,code,qty) VALUES (90,'check',9,0)",
                "INSERT INTO app.child VALUES (999,'orphan')",
            ]:
                scalar_error(c, statement, 'Constraint')
            sql_ok(c, "INSERT INTO app.parent(label,code,qty) VALUES ('second',7,5)")
            assert sql_rows(c, "SELECT id,doubled,mood FROM app.parent WHERE label='second'") == ((41,10,'calm'),)
            sql_ok(c, 'UPDATE app.parent SET qty=9 WHERE id=41')
            assert sql_rows(c, 'SELECT * FROM app.v ORDER BY label') == (('first',6),('second',18))
            scalar_error(c, "INSERT INTO app.parent(id,label,code,qty,mood) VALUES (91,'enum',8,1,'invalid')", 'Conversion')
        sql_ok(c, f"ATTACH '{tmp_path / 'readonly.db'}' AS ro")
        sql_ok(c, 'CREATE TABLE ro.sentinel(i INTEGER)')
        sql_ok(c, 'INSERT INTO ro.sentinel VALUES (17)')
        sql_ok(c, 'DETACH ro')
        sql_ok(c, f"ATTACH '{tmp_path / 'readonly.db'}' AS ro (READ_ONLY)")
        for statement, category in [
            ('COPY FROM DATABASE missing TO whole', 'Binder'),
            ('COPY FROM DATABASE source TO missing', 'Binder'),
            ('COPY FROM DATABASE source TO source', 'Binder'),
            ('COPY FROM DATABASE source TO whole', 'Catalog'),
            ('COPY FROM DATABASE source TO ro', 'Invalid Input'),
        ]:
            scalar_error(c, statement, category)
        assert sql_rows(c, 'SELECT * FROM ro.sentinel') == ((17,),)
        assert sql_rows(c, 'SELECT * FROM whole.app.child') == ((40,'repeat'),(40,'repeat'))
