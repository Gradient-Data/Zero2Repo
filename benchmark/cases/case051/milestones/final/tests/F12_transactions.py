# feature: F12
"""Transaction guarantees observed through coordinated public SQL connections."""
from F01_helpers import sql_ok, sql_rows, sql_failure
from F02_helpers import scalar_error
from F12_helpers import transaction_connections


def test_autocommit_explicit_boundaries_and_catalog(transaction_connections):
    a, b, _ = transaction_connections
    sql_ok(a, 'CREATE TABLE t(k INTEGER,v INTEGER)')
    sql_ok(a, 'INSERT INTO t VALUES (1,10),(2,20)')
    assert sql_rows(b, 'SELECT * FROM t ORDER BY k') == ((1,10),(2,20))
    for ending in ['ROLLBACK', 'COMMIT']:
        sql_ok(a, 'BEGIN')
        sql_ok(a, 'UPDATE t SET v=v+7')
        sql_ok(a, 'CREATE TABLE made AS SELECT * FROM t')
        assert sql_rows(a, 'SELECT * FROM made ORDER BY k') == ((1,17),(2,27))
        assert sql_rows(a, 'SELECT * FROM t ORDER BY k') == ((1,17),(2,27))
        assert sql_rows(b, 'SELECT * FROM t ORDER BY k') == ((1,10),(2,20))
        scalar_error(b, 'SELECT * FROM made', 'Catalog')
        sql_ok(a, ending)
        if ending == 'ROLLBACK':
            assert sql_rows(b, 'SELECT * FROM t ORDER BY k') == ((1,10),(2,20))
            scalar_error(b, 'SELECT * FROM made', 'Catalog')
        else:
            assert sql_rows(b, 'SELECT * FROM t ORDER BY k') == ((1,17),(2,27))
            assert sql_rows(b, 'SELECT * FROM made ORDER BY k') == ((1,17),(2,27))
    for statement in ['COMMIT', 'ROLLBACK']:
        scalar_error(a, statement, 'TransactionContext')
    sql_ok(a, 'BEGIN')
    scalar_error(a, 'BEGIN', 'TransactionContext')
    sql_ok(a, 'ROLLBACK')
    assert sql_rows(a, 'SELECT * FROM t ORDER BY k') == ((1,17),(2,27))


def test_default_per_database_snapshots(transaction_connections):
    a, b, _ = transaction_connections
    sql_ok(a, "ATTACH ':memory:' AS aux")
    for table in ['t', 'aux.t']:
        sql_ok(a, f'CREATE TABLE {table}(k INTEGER,v INTEGER)')
        sql_ok(a, f'INSERT INTO {table} VALUES (1,10)')
    sql_ok(a, 'BEGIN')
    sql_ok(b, 'UPDATE t SET v=20')
    # BEGIN alone has not fixed the default snapshot.
    assert sql_rows(a, 'SELECT * FROM t') == ((1,20),)
    sql_ok(b, 'UPDATE t SET v=30')
    sql_ok(b, 'UPDATE aux.t SET v=40')
    # Reading the main database did not yet fix the attached database snapshot.
    assert sql_rows(a, 'SELECT * FROM aux.t') == ((1,40),)
    sql_ok(b, 'UPDATE aux.t SET v=50')
    sql_ok(a, 'INSERT INTO t VALUES (2,60)')
    assert sql_rows(a, 'SELECT * FROM t ORDER BY k') == ((1,20),(2,60))
    assert sql_rows(a, 'SELECT * FROM aux.t') == ((1,40),)
    assert sql_rows(b, 'SELECT * FROM t') == ((1,30),)
    sql_ok(a, 'ROLLBACK')
    assert sql_rows(a, 'SELECT * FROM t') == ((1,30),)
    sql_ok(b, 'BEGIN')
    sql_ok(b, 'UPDATE t SET v=99')
    assert sql_rows(a, 'SELECT * FROM t') == ((1,30),)
    sql_ok(b, 'ROLLBACK')
    # A first write also fixes the database snapshot, not just a first read.
    sql_ok(a, 'BEGIN')
    sql_ok(a, 'INSERT INTO t VALUES (3,70)')
    sql_ok(b, 'UPDATE t SET v=80 WHERE k=1')
    assert sql_rows(a, 'SELECT * FROM t ORDER BY k') == ((1,30),(3,70))
    sql_ok(a, 'ROLLBACK')
    assert sql_rows(a, 'SELECT * FROM t') == ((1,80),)


def test_explicit_begin_time_snapshots(transaction_connections):
    a, b, _ = transaction_connections
    sql_ok(a, "ATTACH ':memory:' AS aux")
    for table in ['t', 'aux.t']:
        sql_ok(a, f'CREATE TABLE {table}(v INTEGER)')
        sql_ok(a, f'INSERT INTO {table} VALUES (12)')
    sql_ok(a, 'SET immediate_transaction_mode=true')
    sql_ok(a, 'BEGIN')
    for table in ['t', 'aux.t']:
        sql_ok(b, f'UPDATE {table} SET v=34')
    for table in ['t', 'aux.t']:
        assert sql_rows(a, f'SELECT * FROM {table}') == ((12,),)
    sql_ok(a, 'COMMIT')
    for table in ['t', 'aux.t']:
        assert sql_rows(a, f'SELECT * FROM {table}') == ((34,),)


def test_row_and_catalog_write_conflicts(transaction_connections):
    a, b, observer = transaction_connections
    sql_ok(a, 'CREATE TABLE t(k INTEGER,v INTEGER)')
    sql_ok(a, 'INSERT INTO t VALUES (1,10),(2,20)')
    for operation in ['UPDATE', 'DELETE']:
        sql_ok(a, 'BEGIN')
        sql_ok(b, 'BEGIN')
        assert sql_rows(b, 'SELECT * FROM t WHERE k=1') == ((1,10),)
        first = 'UPDATE t SET v=11 WHERE k=1' if operation == 'UPDATE' else 'DELETE FROM t WHERE k=1'
        competing = 'UPDATE t SET v=99 WHERE k=1' if operation == 'UPDATE' else first
        sql_ok(a, first)
        # Failure may be delivered by the statement or by commit.
        result = b.query(competing)
        sql_ok(a, 'COMMIT')
        if result.status == 0:
            assert result.error is None
            scalar_error(b, 'COMMIT', 'TransactionContext')
        else:
            assert result.status == 1 and result.error is not None
            assert result.error.json()['exception_type'] == 'TransactionContext'
            sql_ok(b, 'ROLLBACK')
        expected = ((1,11),(2,20)) if operation == 'UPDATE' else ((2,20),)
        assert sql_rows(observer, 'SELECT * FROM t ORDER BY k') == expected
        if operation == 'UPDATE':
            sql_ok(a, 'UPDATE t SET v=10 WHERE k=1')
        else:
            sql_ok(a, 'INSERT INTO t VALUES (1,10)')
    sql_ok(a, 'BEGIN')
    sql_ok(b, 'BEGIN')
    sql_ok(a, 'ALTER TABLE t ADD COLUMN extra INTEGER DEFAULT 7')
    result = b.query('ALTER TABLE t RENAME COLUMN v TO other')
    sql_ok(a, 'COMMIT')
    if result.status == 0:
        assert result.error is None
        scalar_error(b, 'COMMIT', 'TransactionContext')
    else:
        assert result.status == 1 and result.error is not None
        assert result.error.json()['exception_type'] == 'TransactionContext'
        sql_ok(b, 'ROLLBACK')
    assert sql_rows(observer, 'SELECT k,v,extra FROM t ORDER BY k') == ((1,10,7),(2,20,7))


def test_aborted_transactions_discard_on_both_endings(transaction_connections):
    a, b, _ = transaction_connections
    sql_ok(a, 'CREATE TABLE t(k INTEGER PRIMARY KEY,v INTEGER)')
    sql_ok(a, 'INSERT INTO t VALUES (1,10)')
    for ending in ['ROLLBACK', 'COMMIT']:
        sql_ok(a, 'BEGIN')
        sql_ok(a, 'UPDATE t SET v=77')
        sql_ok(a, 'INSERT INTO t VALUES (2,20)')
        sql_ok(a, 'CREATE TABLE doomed(v INTEGER)')
        scalar_error(a, 'INSERT INTO t VALUES (1,99)', 'Constraint')
        for statement in ['SELECT * FROM t', 'INSERT INTO t VALUES (3,30)']:
            scalar_error(a, statement, 'TransactionContext')
        sql_ok(a, ending)
        assert sql_rows(a, 'SELECT * FROM t') == ((1,10),)
        assert sql_rows(b, 'SELECT * FROM t') == ((1,10),)
        scalar_error(a, 'SELECT * FROM doomed', 'Catalog')


def test_sequence_allocations_survive_rollback(transaction_connections):
    a, b, _ = transaction_connections
    sql_ok(a, 'CREATE SEQUENCE s START 41 INCREMENT 3')
    sql_ok(a, 'CREATE TABLE t(k BIGINT)')
    assert sql_rows(a, "SELECT nextval('s')") == ((41,),)
    sql_ok(a, 'BEGIN')
    sql_ok(a, "INSERT INTO t VALUES (nextval('s')),(nextval('s'))")
    assert sql_rows(a, 'SELECT * FROM t ORDER BY k') == ((44,),(47,))
    sql_ok(a, 'ROLLBACK')
    assert sql_rows(b, 'SELECT * FROM t') == ()
    assert sql_rows(b, "SELECT nextval('s')") == ((50,),)


def test_read_only_persistent_refusals_and_temporary_writes(transaction_connections):
    a, b, _ = transaction_connections
    sql_ok(a, 'CREATE TABLE p(i INTEGER)')
    sql_ok(a, 'INSERT INTO p VALUES (7)')
    sql_ok(a, 'CREATE SEQUENCE ps START 31')
    sql_ok(a, 'BEGIN TRANSACTION READ ONLY')
    sql_ok(a, 'CREATE TEMP TABLE t(i INTEGER PRIMARY KEY)')
    sql_ok(a, 'INSERT INTO t VALUES (1),(2),(3)')
    sql_ok(a, 'UPDATE t SET i=13 WHERE i=3')
    sql_ok(a, 'DELETE FROM t WHERE i=1')
    sql_ok(a, 'ALTER TABLE t RENAME COLUMN i TO k')
    sql_ok(a, 'CREATE INDEX ti ON t(k)')
    sql_ok(a, 'CREATE TEMP VIEW tv AS SELECT k FROM t')
    sql_ok(a, 'CREATE TEMP TABLE audit(i INTEGER)')
    sql_ok(a, 'CREATE TRIGGER tr AFTER INSERT ON t FOR EACH STATEMENT INSERT INTO audit VALUES (8)')
    sql_ok(a, 'INSERT INTO t VALUES (5)')
    sql_ok(a, 'CREATE TEMP SEQUENCE ts START 11 INCREMENT 2')
    assert sql_rows(a, "SELECT nextval('ts')") == ((11,),)
    assert sql_rows(a, "SELECT setval('ts',21)") == ((21,),)
    assert sql_rows(a, 'SELECT * FROM tv ORDER BY k') == ((2,),(5,),(13,))
    assert sql_rows(a, 'SELECT * FROM audit') == ((8,),)
    sql_ok(a, 'COMMIT')
    assert sql_rows(a, 'SELECT * FROM tv ORDER BY k') == ((2,),(5,),(13,))
    assert sql_rows(a, "SELECT nextval('ts')") == ((23,),)
    scalar_error(b, 'SELECT * FROM t', 'Catalog')
    sql_ok(a, 'BEGIN TRANSACTION READ ONLY')
    for statement in ['DROP TRIGGER tr ON t', 'DROP VIEW tv', 'DROP INDEX ti',
                      'DROP SEQUENCE ts', 'DROP TABLE t']:
        sql_ok(a, statement)
    sql_ok(a, 'COMMIT')
    scalar_error(a, 'SELECT * FROM t', 'Catalog')
    for statement in ['INSERT INTO p VALUES (9)', 'UPDATE p SET i=99',
                      'DELETE FROM p', 'DROP TABLE p', 'CREATE TABLE forbidden(i INTEGER)',
                      'ALTER TABLE p ADD COLUMN j INTEGER', "SELECT nextval('ps')",
                      "SELECT setval('ps',99)"]:
        sql_ok(a, 'BEGIN TRANSACTION READ ONLY')
        scalar_error(a, statement, 'TransactionContext')
        sql_ok(a, 'ROLLBACK')
        assert sql_rows(b, 'SELECT * FROM p') == ((7,),)
    scalar_error(a, 'SELECT * FROM forbidden', 'Catalog')
    assert sql_rows(a, "SELECT nextval('ps')") == ((31,),)


def test_deferred_keys_final_state_and_implicit_atomicity(transaction_connections):
    a, b, _ = transaction_connections
    sql_ok(a, 'CREATE TABLE t(k INTEGER PRIMARY KEY DEFERRED,u INTEGER UNIQUE DEFERRED)')
    sql_ok(a, 'INSERT INTO t VALUES (1,10),(2,20)')
    # Repair each kind of duplicate while it remains readable in the transaction.
    sql_ok(a, 'BEGIN')
    sql_ok(a, 'INSERT INTO t VALUES (1,30),(3,20)')
    assert sql_rows(a, 'SELECT * FROM t ORDER BY k,u') == ((1,10),(1,30),(2,20),(3,20))
    sql_ok(a, 'UPDATE t SET k=4 WHERE u=30')
    sql_ok(a, 'DELETE FROM t WHERE k=2')
    sql_ok(a, 'COMMIT')
    expected = ((1,10),(3,20),(4,30))
    assert sql_rows(b, 'SELECT * FROM t ORDER BY k') == expected
    for values in ['(1,40)', '(5,20)']:
        sql_ok(a, 'BEGIN')
        sql_ok(a, 'INSERT INTO t VALUES (6,60)')
        sql_ok(a, f'INSERT INTO t VALUES {values}')
        scalar_error(a, 'COMMIT', 'TransactionContext')
        assert sql_rows(b, 'SELECT * FROM t ORDER BY k') == expected
        assert sql_rows(a, 'SELECT * FROM t ORDER BY k') == expected
    for values in ['(7,70),(7,80)', '(7,70),(8,70)']:
        # Autocommit-finalization failures expose the C API type even though
        # this path does not apply errors_as_json to its diagnostic text.
        assert sql_failure(a, f'INSERT INTO t VALUES {values}').error_type == 10
        assert sql_rows(a, 'SELECT * FROM t ORDER BY k') == expected
    sql_ok(a, 'BEGIN')
    scalar_error(a, 'INSERT INTO t VALUES (NULL,90)', 'Constraint')
    sql_ok(a, 'ROLLBACK')
    assert sql_rows(a, 'SELECT * FROM t ORDER BY k') == expected


def test_deferred_target_restrictions_and_immediate_precedence(transaction_connections):
    a, _, _ = transaction_connections
    sql_ok(a, 'CREATE TABLE parent(k INTEGER PRIMARY KEY DEFERRED,u INTEGER UNIQUE DEFERRED)')
    sql_ok(a, 'INSERT INTO parent VALUES (1,10)')
    for key in ['k','u']:
        scalar_error(a, f'CREATE TABLE child(x INTEGER REFERENCES parent({key}))', 'Binder')
        for action in ['DO NOTHING', 'DO UPDATE SET u=excluded.u']:
            scalar_error(a, f'INSERT INTO parent VALUES (1,10) ON CONFLICT({key}) {action}', 'Binder')
    assert sql_rows(a, 'SELECT * FROM parent') == ((1,10),)
    sql_ok(a, 'CREATE TABLE mixed(k INTEGER UNIQUE DEFERRED,UNIQUE(k))')
    sql_ok(a, 'INSERT INTO mixed VALUES (1)')
    sql_ok(a, 'BEGIN')
    scalar_error(a, 'INSERT INTO mixed VALUES (1)', 'Constraint')
    sql_ok(a, 'ROLLBACK')
    assert sql_rows(a, 'SELECT * FROM mixed') == ((1,),)
    sql_ok(a, 'CREATE TABLE eligible(k INTEGER PRIMARY KEY)')
    sql_ok(a, 'CREATE TABLE child(x INTEGER REFERENCES eligible(k))')
    sql_ok(a, 'INSERT INTO eligible VALUES (9)')
    sql_ok(a, 'INSERT INTO child VALUES (9)')
    assert sql_rows(a, 'SELECT * FROM child') == ((9,),)


def test_competing_deferred_keys_cannot_both_commit(transaction_connections):
    a, b, observer = transaction_connections
    # Distinct constraints each need a competing-key observation.
    for declaration in ['PRIMARY KEY DEFERRED', 'UNIQUE DEFERRED']:
        sql_ok(a, f'CREATE TABLE t(k INTEGER {declaration},owner INTEGER)')
        for connection in [a,b]:
            sql_ok(connection, 'BEGIN')
        sql_ok(a, 'INSERT INTO t VALUES (17,1),(21,1)')
        sql_ok(b, 'INSERT INTO t VALUES (17,2),(22,2)')
        assert sql_rows(a, 'SELECT * FROM t ORDER BY k') == ((17,1),(21,1))
        assert sql_rows(b, 'SELECT * FROM t ORDER BY k') == ((17,2),(22,2))
        outcomes = []
        for connection in [a,b]:
            result = connection.query('COMMIT')
            if result.status == 0:
                assert result.error is None
                outcomes.append(True)
            else:
                assert result.status == 1 and result.error is not None
                assert result.error.json()['exception_type'] == 'TransactionContext'
                outcomes.append(False)
        assert sum(outcomes) == 1
        winner = 1 if outcomes[0] else 2
        extra = 21 if outcomes[0] else 22
        assert sql_rows(observer, 'SELECT * FROM t ORDER BY k') == ((17,winner),(extra,winner))
        sql_ok(a, 'DROP TABLE t')
