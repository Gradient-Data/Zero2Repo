# feature: F11
from F01_helpers import sql_ok, sql_rows
from F02_helpers import scalar_error
from F05_helpers import relational_connection
from _helpers import unordered_equal


def test_insert_mapping_defaults_and_invalid_writes(relational_connection):
    c = relational_connection
    sql_ok(c, "CREATE TABLE t(id INTEGER, label VARCHAR DEFAULT 'unset', spare INTEGER)")
    sql_ok(c, "INSERT INTO t VALUES ('1','first',7)")
    sql_ok(c, "INSERT INTO t(spare,id) SELECT 8,2")
    sql_ok(c, "INSERT INTO t BY NAME SELECT 'third' AS label, 3 AS id")
    sql_ok(c, 'INSERT INTO t(id) VALUES (4)')
    expected = ((1,'first',7),(2,'unset',8),(3,'third',None),(4,'unset',None))
    assert sql_rows(c, 'SELECT * FROM t ORDER BY id') == expected
    for query, category in [
        ('INSERT INTO t(missing) VALUES (1)', 'Binder'),
        ('INSERT INTO t VALUES (5)', 'Binder'),
        ("INSERT INTO t(id) VALUES (5),('bad')", 'Conversion'),
    ]:
        scalar_error(c, query, category)
        assert sql_rows(c, 'SELECT * FROM t ORDER BY id') == expected


def test_query_derived_creation_and_replacement(relational_connection):
    c = relational_connection
    sql_ok(c, "CREATE TABLE t AS SELECT 12::INTEGER AS n, 'sample'::VARCHAR AS tag")
    r = sql_ok(c, 'SELECT * FROM t')
    assert tuple((x.name,x.logical_type.name) for x in r.columns) == (('n','INTEGER'),('tag','VARCHAR'))
    assert r.rows == ((12,'sample'),)
    sql_ok(c, 'CREATE TABLE empty AS SELECT * FROM t WITH NO DATA')
    r = sql_ok(c, 'SELECT * FROM empty')
    assert tuple((x.name,x.logical_type.name) for x in r.columns) == (('n','INTEGER'),('tag','VARCHAR'))
    assert r.rows == ()
    sql_ok(c, "CREATE OR REPLACE TABLE t AS SELECT 'replacement'::VARCHAR AS content")
    r = sql_ok(c, 'SELECT * FROM t')
    assert tuple((x.name,x.logical_type.name) for x in r.columns) == (('content','VARCHAR'),)
    assert r.rows == (('replacement',),)


def test_update_delete_truncate_and_returning(relational_connection):
    c = relational_connection
    sql_ok(c, 'CREATE TABLE t(id INTEGER,a INTEGER,b INTEGER)')
    r = sql_ok(c, 'INSERT INTO t VALUES (1,10,20),(2,30,40),(3,50,60) RETURNING id,a,b')
    assert unordered_equal(r.rows, ((1,10,20),(2,30,40),(3,50,60)))
    r = sql_ok(c, 'UPDATE t SET a=b,b=a WHERE id<=2 RETURNING id,a,b')
    assert unordered_equal(r.rows, ((1,20,10),(2,40,30)))
    sql_ok(c, 'CREATE TABLE source(id INTEGER,v INTEGER)')
    sql_ok(c, 'INSERT INTO source VALUES (2,77),(3,88)')
    r = sql_ok(c, 'UPDATE t SET a=s.v FROM source s WHERE t.id=s.id')
    assert r.rows_changed == 2
    assert sql_rows(c, 'SELECT * FROM t ORDER BY id') == ((1,20,10),(2,77,30),(3,88,60))
    r = sql_ok(c, 'DELETE FROM t USING source s WHERE t.id=s.id AND s.v>80 RETURNING t.id,t.a,t.b')
    assert r.rows == ((3,88,60),)
    assert sql_ok(c, 'DELETE FROM t WHERE id=1').rows_changed == 1
    assert sql_ok(c, 'UPDATE t SET a=0 WHERE id=99').rows_changed == 0
    assert sql_rows(c, 'SELECT * FROM t') == ((2,77,30),)
    assert sql_ok(c, 'TRUNCATE t').rows_changed == 1
    assert sql_rows(c, 'SELECT * FROM t') == ()


def test_alter_preserves_data_and_refuses_partial_changes(relational_connection):
    c = relational_connection
    sql_ok(c, "CREATE TABLE t(id INTEGER, val VARCHAR DEFAULT '6')")
    sql_ok(c, "INSERT INTO t VALUES (1,'12'),(2,'bad')")
    scalar_error(c, 'ALTER TABLE t ALTER val TYPE INTEGER USING val::INTEGER', 'Conversion')
    assert sql_rows(c, 'SELECT * FROM t ORDER BY id') == ((1,'12'),(2,'bad'))
    assert sql_ok(c, 'SELECT val FROM t').columns[0].logical_type.name == 'VARCHAR'
    sql_ok(c, "UPDATE t SET val='15' WHERE id=2")
    sql_ok(c, 'ALTER TABLE t ALTER val TYPE INTEGER USING val::INTEGER+1')
    sql_ok(c, 'ALTER TABLE t RENAME COLUMN val TO amount')
    sql_ok(c, 'ALTER TABLE t RENAME TO renamed')
    sql_ok(c, 'ALTER TABLE renamed ADD COLUMN extra INTEGER DEFAULT 9')
    sql_ok(c, 'ALTER TABLE renamed ADD COLUMN blank INTEGER')
    assert sql_rows(c, 'SELECT * FROM renamed ORDER BY id') == ((1,13,9,None),(2,16,9,None))
    sql_ok(c, 'ALTER TABLE renamed ALTER amount SET DEFAULT 21')
    sql_ok(c, 'INSERT INTO renamed(id) VALUES (3)')
    sql_ok(c, 'ALTER TABLE renamed ALTER amount DROP DEFAULT')
    sql_ok(c, 'INSERT INTO renamed(id) VALUES (4)')
    sql_ok(c, 'ALTER TABLE renamed DROP COLUMN blank')
    assert sql_rows(c, 'SELECT * FROM renamed ORDER BY id') == ((1,13,9),(2,16,9),(3,21,9),(4,None,9))
    sql_ok(c, 'CREATE INDEX keep_amount ON renamed(amount)')
    scalar_error(c, 'ALTER TABLE renamed DROP COLUMN amount', 'Catalog')
    assert sql_rows(c, 'SELECT * FROM renamed ORDER BY id') == ((1,13,9),(2,16,9),(3,21,9),(4,None,9))
    sql_ok(c, 'CREATE TABLE constrained(a INTEGER,b INTEGER,CHECK(a<b))')
    sql_ok(c, 'INSERT INTO constrained VALUES (2,3)')
    scalar_error(c, 'ALTER TABLE constrained DROP COLUMN a', 'Catalog')
    assert sql_rows(c, 'SELECT * FROM constrained') == ((2,3),)


def test_generated_columns_follow_source_updates(relational_connection):
    c = relational_connection
    sql_ok(c, 'CREATE TABLE t(a INTEGER,b INTEGER,g INTEGER GENERATED ALWAYS AS (a*3+b))')
    sql_ok(c, 'INSERT INTO t(a,b) VALUES (2,5),(4,1)')
    assert sql_rows(c, 'SELECT * FROM t ORDER BY a') == ((2,5,11),(4,1,13))
    sql_ok(c, 'UPDATE t SET b=8 WHERE a=2')
    assert sql_rows(c, 'SELECT * FROM t ORDER BY a') == ((2,8,14),(4,1,13))
    scalar_error(c, 'INSERT INTO t VALUES (7,8,9)', 'Binder')
    scalar_error(c, 'UPDATE t SET g=0', 'Binder')
    assert sql_rows(c, 'SELECT * FROM t ORDER BY a') == ((2,8,14),(4,1,13))


def test_nonnull_and_check_constraints(relational_connection):
    c = relational_connection
    sql_ok(c, 'CREATE TABLE t(id INTEGER NOT NULL,v INTEGER CHECK(v>0))')
    sql_ok(c, 'INSERT INTO t VALUES (1,3),(2,NULL)')
    for query in ['INSERT INTO t VALUES (NULL,4)', 'INSERT INTO t VALUES (3,0)', 'UPDATE t SET v=-1 WHERE id=1', 'UPDATE t SET id=NULL WHERE id=2']:
        scalar_error(c, query, 'Constraint')
        assert sql_rows(c, 'SELECT * FROM t ORDER BY id') == ((1,3),(2,None))
    sql_ok(c, 'CREATE TABLE other(n INTEGER)')
    for definition in ['CHECK(missing>0)', 'CHECK(other.n>0)', 'CHECK(sum(n)>0)', 'CHECK(n>(SELECT 0))']:
        scalar_error(c, f'CREATE TABLE invalid(n INTEGER,{definition})', 'Binder' if 'SELECT' not in definition else 'Parser')


def test_immediate_keys_composite_nulls_and_atomicity(relational_connection):
    c = relational_connection
    for suffix, declaration in [('uq','UNIQUE(a,b)'),('pk','PRIMARY KEY(a,b)'),('ix','')]:
        sql_ok(c, f'CREATE TABLE {suffix}(a INTEGER,b INTEGER{","+declaration if declaration else ""})')
        if suffix == 'ix':
            sql_ok(c, 'CREATE UNIQUE INDEX unique_pair ON ix(a,b)')
        sql_ok(c, f'INSERT INTO {suffix} VALUES (1,2),(1,3)')
        for query in [f'INSERT INTO {suffix} VALUES (4,5),(4,5)', f'INSERT INTO {suffix} VALUES (6,7),(1,2)', f'UPDATE {suffix} SET b=2 WHERE b=3']:
            scalar_error(c, query, 'Constraint')
            assert sql_rows(c, f'SELECT * FROM {suffix} ORDER BY b') == ((1,2),(1,3))
        if suffix == 'pk':
            for values in ['(NULL,2)','(1,NULL)']:
                scalar_error(c, f'INSERT INTO pk VALUES {values}', 'Constraint')
            assert sql_rows(c, 'SELECT * FROM pk ORDER BY b') == ((1,2),(1,3))
        else:
            sql_ok(c, f'INSERT INTO {suffix} VALUES (NULL,2),(NULL,2),(1,NULL),(1,NULL)')
            assert unordered_equal(sql_rows(c, f'SELECT * FROM {suffix}'), ((1,2),(1,3),(None,2),(None,2),(1,None),(1,None)))


def test_foreign_key_integrity_and_declarations(relational_connection):
    c = relational_connection
    sql_ok(c, 'CREATE TABLE parent(a INTEGER,b INTEGER,PRIMARY KEY(a,b))')
    sql_ok(c, 'INSERT INTO parent VALUES (1,2),(3,4)')
    sql_ok(c, 'CREATE TABLE child(a INTEGER,b INTEGER,FOREIGN KEY(a,b) REFERENCES parent(a,b))')
    sql_ok(c, 'INSERT INTO child VALUES (1,2),(NULL,99),(99,NULL)')
    for query in ['INSERT INTO child VALUES (8,9)', 'UPDATE child SET b=7 WHERE a=1', 'DELETE FROM parent WHERE a=1', 'UPDATE parent SET b=5 WHERE a=1']:
        scalar_error(c, query, 'Constraint')
        assert unordered_equal(sql_rows(c, 'SELECT * FROM child'), ((1,2),(None,99),(99,None)))
        assert sql_rows(c, 'SELECT * FROM parent ORDER BY a') == ((1,2),(3,4))
    sql_ok(c, 'UPDATE child SET a=3,b=4 WHERE a=1')
    sql_ok(c, 'DELETE FROM parent WHERE a=1')
    assert sql_rows(c, 'SELECT * FROM parent') == ((3,4),)
    sql_ok(c, 'CREATE TABLE eligible(k INTEGER UNIQUE)')
    sql_ok(c, 'CREATE TABLE linked(k INTEGER REFERENCES eligible(k))')
    sql_ok(c, 'INSERT INTO eligible VALUES (7)')
    sql_ok(c, 'INSERT INTO linked VALUES (7)')
    assert sql_rows(c, 'SELECT * FROM linked') == ((7,),)
    sql_ok(c, 'CREATE TABLE delayed(k INTEGER UNIQUE DEFERRED)')
    scalar_error(c, 'CREATE TABLE bad(k INTEGER REFERENCES delayed(k))', 'Binder')
    sql_ok(c, 'CREATE TABLE plain(k INTEGER)')
    for query, category in [
        ('CREATE TABLE bad(k INTEGER REFERENCES absent(k))','Catalog'),
        ('CREATE TABLE bad(k INTEGER REFERENCES plain(k))','Binder'),
        ('CREATE TABLE bad(k BIGINT REFERENCES eligible(k))','Binder'),
        ('CREATE TABLE bad(k INTEGER,FOREIGN KEY(k) REFERENCES parent(a,b))','Parser'),
    ]:
        scalar_error(c, query, category)


def test_conflict_actions_targets_and_deferred_restrictions(relational_connection):
    c = relational_connection
    sql_ok(c, 'CREATE TABLE t(id INTEGER PRIMARY KEY,v INTEGER)')
    sql_ok(c, 'INSERT INTO t VALUES (1,10)')
    sql_ok(c, 'INSERT INTO t VALUES (1,99),(2,20) ON CONFLICT DO NOTHING')
    assert sql_rows(c, 'SELECT * FROM t ORDER BY id') == ((1,10),(2,20))
    sql_ok(c, 'INSERT INTO t VALUES (1,7),(2,5),(3,30) ON CONFLICT(id) DO UPDATE SET v=t.v+excluded.v WHERE excluded.v>6')
    assert sql_rows(c, 'SELECT * FROM t ORDER BY id') == ((1,17),(2,20),(3,30))
    sql_ok(c, 'INSERT INTO t VALUES (1,2) ON CONFLICT DO UPDATE SET v=t.v+excluded.v')
    assert sql_rows(c, 'SELECT * FROM t ORDER BY id') == ((1,19),(2,20),(3,30))
    sql_ok(c, 'CREATE TABLE multi(a INTEGER UNIQUE,b INTEGER UNIQUE)')
    sql_ok(c, 'INSERT INTO multi VALUES (1,10),(2,20)')
    sql_ok(c, 'INSERT INTO multi VALUES (1,30),(3,20),(4,40) ON CONFLICT DO NOTHING')
    expected = ((1,10),(2,20),(4,40))
    assert sql_rows(c, 'SELECT * FROM multi ORDER BY a') == expected
    scalar_error(c, 'INSERT INTO multi VALUES (1,30) ON CONFLICT DO UPDATE SET b=excluded.b', 'Binder')
    scalar_error(c, 'INSERT INTO multi VALUES (5,20) ON CONFLICT(a) DO NOTHING', 'Constraint')
    assert sql_rows(c, 'SELECT * FROM multi ORDER BY a') == expected
    sql_ok(c, 'CREATE TABLE no_key(a INTEGER)')
    scalar_error(c, 'INSERT INTO no_key VALUES (1) ON CONFLICT DO NOTHING', 'Binder')
    scalar_error(c, 'INSERT INTO t VALUES (4,40) ON CONFLICT(v) DO NOTHING', 'Binder')
    sql_ok(c, 'CREATE TABLE deferred(k INTEGER UNIQUE DEFERRED)')
    for action in ['DO NOTHING','DO UPDATE SET k=excluded.k']:
        scalar_error(c, f'INSERT INTO deferred VALUES (1) ON CONFLICT {action}', 'Binder')
    scalar_error(c, 'INSERT INTO deferred VALUES (1) ON CONFLICT(k) DO NOTHING', 'Binder')
    assert sql_rows(c, 'SELECT * FROM deferred') == ()
    sql_ok(c, 'CREATE TABLE mixed(a INTEGER UNIQUE DEFERRED,b INTEGER UNIQUE)')
    sql_ok(c, 'INSERT INTO mixed VALUES (1,10)')
    for action in ['DO NOTHING','DO UPDATE SET a=excluded.a']:
        scalar_error(c, f'INSERT INTO mixed VALUES (2,10) ON CONFLICT {action}', 'Binder')
    sql_ok(c, 'INSERT INTO mixed VALUES (2,10),(3,30) ON CONFLICT(b) DO NOTHING')
    assert sql_rows(c, 'SELECT * FROM mixed ORDER BY a') == ((1,10),(3,30))


def test_merge_order_categories_and_repeated_modifications(relational_connection):
    c = relational_connection
    sql_ok(c, 'CREATE TABLE t(id INTEGER,v INTEGER)')
    sql_ok(c, 'INSERT INTO t VALUES (1,10),(2,20),(3,30),(5,50)')
    sql_ok(c, 'CREATE TABLE s(id INTEGER,v INTEGER)')
    sql_ok(c, 'INSERT INTO s VALUES (1,7),(2,-1),(4,40)')
    sql_ok(c, '''MERGE INTO t USING s ON t.id=s.id
        WHEN MATCHED AND s.v<0 THEN DELETE
        WHEN MATCHED AND s.v>0 THEN UPDATE SET v=t.v+s.v
        WHEN MATCHED THEN UPDATE SET v=999
        WHEN NOT MATCHED AND s.v>0 THEN INSERT VALUES(s.id,s.v)
        WHEN NOT MATCHED BY SOURCE AND t.id=3 THEN DELETE
        WHEN NOT MATCHED BY SOURCE THEN UPDATE SET v=t.v+1''')
    expected = ((1,17),(4,40),(5,51))
    assert sql_rows(c, 'SELECT * FROM t ORDER BY id') == expected
    sql_ok(c, 'DELETE FROM s')
    sql_ok(c, 'INSERT INTO s VALUES (1,2),(1,3)')
    for actions in ['WHEN MATCHED THEN UPDATE SET v=s.v',
                    'WHEN MATCHED AND s.v=2 THEN UPDATE SET v=0 WHEN MATCHED THEN DELETE']:
        scalar_error(c, 'MERGE INTO t USING s ON t.id=s.id '+actions, 'Invalid Input')
        assert sql_rows(c, 'SELECT * FROM t ORDER BY id') == expected
    sql_ok(c, 'MERGE INTO t USING s ON t.id=s.id WHEN MATCHED AND s.v=2 THEN UPDATE SET v=23')
    assert sql_rows(c, 'SELECT * FROM t ORDER BY id') == ((1,23),(4,40),(5,51))


def test_statement_triggers_timing_events_and_rollback(relational_connection):
    c = relational_connection
    sql_ok(c, 'CREATE TABLE t(id INTEGER)')
    sql_ok(c, 'CREATE TABLE log(event VARCHAR,timing VARCHAR,n INTEGER)')
    for event in ['INSERT','UPDATE','DELETE']:
        for timing in ['BEFORE','AFTER']:
            sql_ok(c, f"CREATE TRIGGER tr_{event}_{timing} {timing} {event} ON t FOR EACH STATEMENT INSERT INTO log SELECT '{event}','{timing}',sum(id) FROM t")
    sql_ok(c, 'INSERT INTO t VALUES (2),(4)')
    sql_ok(c, 'UPDATE t SET id=id+1 WHERE id=2')
    sql_ok(c, 'DELETE FROM t WHERE id=4')
    sql_ok(c, 'UPDATE t SET id=99 WHERE false')
    sql_ok(c, 'DELETE FROM t WHERE false')
    sql_ok(c, 'INSERT INTO t SELECT 1 WHERE false')
    assert unordered_equal(sql_rows(c, 'SELECT * FROM log'), (
        ('INSERT','BEFORE',None),('INSERT','AFTER',6),('UPDATE','BEFORE',6),('UPDATE','AFTER',7),
        ('DELETE','BEFORE',7),('DELETE','AFTER',3),('UPDATE','BEFORE',3),('UPDATE','AFTER',3),
        ('DELETE','BEFORE',3),('DELETE','AFTER',3),('INSERT','BEFORE',3),('INSERT','AFTER',3)))
    assert sql_rows(c, 'SELECT * FROM t') == ((3,),)
    sql_ok(c, 'CREATE TABLE counter(n INTEGER)')
    sql_ok(c, 'INSERT INTO counter VALUES (0)')
    sql_ok(c, 'CREATE TRIGGER count_it BEFORE INSERT ON t FOR EACH STATEMENT UPDATE counter SET n=n+1')
    sql_ok(c, 'INSERT INTO t VALUES (8),(9)')
    assert sql_rows(c, 'SELECT * FROM counter') == ((1,),)
    sql_ok(c, 'CREATE TABLE scratch(n INTEGER)')
    sql_ok(c, 'INSERT INTO scratch VALUES (1),(2)')
    sql_ok(c, 'CREATE TRIGGER clear_it AFTER DELETE ON t FOR EACH STATEMENT DELETE FROM scratch')
    sql_ok(c, 'DELETE FROM t WHERE id=8')
    assert sql_rows(c, 'SELECT * FROM scratch') == ()
    for timing in ['BEFORE','AFTER']:
        sql_ok(c, f'CREATE TABLE fail_{timing}(id INTEGER)')
        sql_ok(c, f'CREATE TABLE strict_{timing}(id INTEGER UNIQUE)')
        sql_ok(c, f'INSERT INTO strict_{timing} VALUES (7)')
        sql_ok(c, f'CREATE TRIGGER fail_tr_{timing} {timing} INSERT ON fail_{timing} FOR EACH STATEMENT INSERT INTO strict_{timing} VALUES (8),(7)')
        scalar_error(c, f'INSERT INTO fail_{timing} VALUES (1),(2)', 'Constraint')
        assert sql_rows(c, f'SELECT * FROM fail_{timing}') == ()
        assert sql_rows(c, f'SELECT * FROM strict_{timing}') == ((7,),)


def test_transition_relations_contents_empty_and_restrictions(relational_connection):
    c = relational_connection
    sql_ok(c, 'CREATE TABLE t(id INTEGER PRIMARY KEY,v INTEGER)')
    sql_ok(c, 'INSERT INTO t VALUES (1,10),(2,20),(3,30)')
    sql_ok(c, 'CREATE TABLE log(event VARCHAR,id INTEGER,v INTEGER)')
    for event, ref, image in [('INSERT','NEW','inserted'),('DELETE','OLD','deleted')]:
        sql_ok(c, f"CREATE TRIGGER tr_{event} AFTER {event} ON t REFERENCING {ref} TABLE AS r FOR EACH STATEMENT INSERT INTO log SELECT '{image}',id,v FROM r")
    for ref, image in [('OLD','old'),('NEW','new')]:
        sql_ok(c, f"CREATE TRIGGER tr_{ref} AFTER UPDATE ON t REFERENCING {ref} TABLE AS r FOR EACH STATEMENT INSERT INTO log SELECT '{image}',id,v FROM r")
    sql_ok(c, 'INSERT INTO t VALUES (4,40),(5,50)')
    sql_ok(c, 'UPDATE t SET v=v+3 WHERE id IN (1,4)')
    sql_ok(c, 'DELETE FROM t WHERE id=2')
    expected = (('inserted',4,40),('inserted',5,50),('old',1,10),('old',4,40),('new',1,13),('new',4,43),('deleted',2,20))
    assert unordered_equal(sql_rows(c, 'SELECT * FROM log'), expected)
    sql_ok(c, 'CREATE TABLE counts(n INTEGER)')
    sql_ok(c, 'CREATE TRIGGER empty_tr AFTER UPDATE ON t REFERENCING OLD TABLE AS o NEW TABLE AS n FOR EACH STATEMENT INSERT INTO counts SELECT (SELECT count(*) FROM o)+(SELECT count(*) FROM n)')
    sql_ok(c, 'UPDATE t SET v=0 WHERE false')
    sql_ok(c, 'DELETE FROM t WHERE false')
    sql_ok(c, 'INSERT INTO t SELECT 6,60 WHERE false')
    assert unordered_equal(sql_rows(c, 'SELECT * FROM log'), expected)
    assert sql_rows(c, 'SELECT * FROM counts') == ((0,),)
    scalar_error(c, 'CREATE TRIGGER invalid BEFORE INSERT ON t REFERENCING NEW TABLE AS r FOR EACH STATEMENT INSERT INTO log SELECT \'bad\',id,v FROM r', 'Binder')
    scalar_error(c, 'INSERT INTO t VALUES (1,99) ON CONFLICT(id) DO UPDATE SET v=excluded.v', 'Not implemented')
    assert sql_rows(c, 'SELECT * FROM t ORDER BY id') == ((1,13),(3,30),(4,43),(5,50))


def test_row_triggers_occurrences_values_and_definition_limits(relational_connection):
    c = relational_connection
    sql_ok(c, 'CREATE TABLE t(id INTEGER,v VARCHAR)')
    sql_ok(c, 'CREATE TABLE log(event VARCHAR,id INTEGER,v VARCHAR)')
    sql_ok(c, "CREATE TRIGGER ins AFTER INSERT ON t FOR EACH ROW INSERT INTO log VALUES ('in',NEW.id,NEW.v)")
    sql_ok(c, "CREATE TRIGGER del AFTER DELETE ON t FOR EACH ROW INSERT INTO log VALUES ('out',OLD.id,OLD.v)")
    sql_ok(c, "INSERT INTO t VALUES (1,'same'),(1,'same'),(2,'other')")
    sql_ok(c, 'DELETE FROM t WHERE id=1')
    expected = (('in',1,'same'),('in',1,'same'),('in',2,'other'),('out',1,'same'),('out',1,'same'))
    assert unordered_equal(sql_rows(c, 'SELECT * FROM log'), expected)
    assert sql_rows(c, 'SELECT * FROM t') == ((2,'other'),)
    sql_ok(c, 'DELETE FROM t WHERE false')
    assert unordered_equal(sql_rows(c, 'SELECT * FROM log'), expected)
    sql_ok(c, 'CREATE TABLE scratch(id INTEGER)')
    sql_ok(c, 'INSERT INTO scratch VALUES (2),(3),(4)')
    sql_ok(c, 'CREATE TRIGGER clear AFTER DELETE ON t FOR EACH ROW DELETE FROM scratch WHERE id=OLD.id')
    sql_ok(c, 'DELETE FROM t')
    assert sql_rows(c, 'SELECT * FROM scratch ORDER BY id') == ((3,),(4,))
    for query, category in [
        ('CREATE TRIGGER bad BEFORE INSERT ON t FOR EACH ROW INSERT INTO scratch VALUES (NEW.id)', 'Not implemented'),
        ('CREATE TRIGGER bad AFTER UPDATE ON t FOR EACH ROW INSERT INTO scratch VALUES (NEW.id)', 'Not implemented'),
        ('CREATE TRIGGER bad AFTER INSERT ON t FOR EACH ROW UPDATE scratch SET id=NEW.id', 'Not implemented'),
        ('CREATE TRIGGER bad AFTER INSERT ON t FOR EACH ROW INSERT INTO scratch VALUES (99)', 'Binder'),
    ]:
        scalar_error(c, query, category)


def test_trigger_combinations_recursion_and_cascades(relational_connection):
    c = relational_connection
    sql_ok(c, 'CREATE TABLE t(id INTEGER)')
    sql_ok(c, 'CREATE TABLE effects(id INTEGER)')
    sql_ok(c, 'CREATE TRIGGER row_tr AFTER INSERT ON t FOR EACH ROW INSERT INTO effects VALUES (NEW.id)')
    scalar_error(c, 'INSERT INTO t VALUES (1) RETURNING id', 'Not implemented')
    assert sql_rows(c, 'SELECT * FROM t') == ()
    assert sql_rows(c, 'SELECT * FROM effects') == ()
    for query in [
        'CREATE TRIGGER stmt AFTER INSERT ON t FOR EACH STATEMENT INSERT INTO effects VALUES (9)',
        'CREATE TRIGGER trans AFTER INSERT ON t REFERENCING NEW TABLE AS r FOR EACH ROW INSERT INTO effects SELECT id FROM r',
    ]:
        scalar_error(c, query, 'Not implemented' if 'REFERENCING' not in query else 'Binder')
    sql_ok(c, 'CREATE TABLE generated(a INTEGER,g INTEGER GENERATED ALWAYS AS(a+1))')
    scalar_error(c, 'CREATE TRIGGER gen AFTER INSERT ON generated FOR EACH ROW INSERT INTO effects VALUES (NEW.a)', 'Not implemented')
    sql_ok(c, 'CREATE TABLE st(id INTEGER)')
    sql_ok(c, 'CREATE TRIGGER statement_tr BEFORE INSERT ON st FOR EACH STATEMENT INSERT INTO effects VALUES (7)')
    scalar_error(c, 'CREATE TRIGGER mixed AFTER INSERT ON st FOR EACH ROW INSERT INTO effects VALUES (NEW.id)', 'Not implemented')
    # FP-11.14 fixes refusal and atomic effects, not its detection phase.
    def refuse_chain(definition, invocation, name, owner, tables):
        before = {table: sql_rows(c, f'SELECT * FROM {table} ORDER BY ALL')
                  for table in tables}
        result = c.query(definition)
        if result.status == 1:
            assert result.error is not None and result.error.message
            assert result.error.json()['exception_type'] == 'Not implemented'
            assert sql_rows(c, f"SELECT trigger_name FROM velndb_triggers() WHERE trigger_name='{name}' AND table_name='{owner}'") == ()
        else:
            assert result.status == 0 and result.error is None
            scalar_error(c, invocation, 'Not implemented')
            sql_ok(c, f'DROP TRIGGER {name} ON {owner}')
        for table, rows in before.items():
            assert sql_rows(c, f'SELECT * FROM {table} ORDER BY ALL') == rows

    refuse_chain('CREATE TRIGGER self BEFORE INSERT ON st FOR EACH STATEMENT INSERT INTO st VALUES (7)',
                 'INSERT INTO st VALUES (1)', 'self', 'st', ['st','effects'])
    sql_ok(c, 'CREATE TABLE a(id INTEGER)')
    sql_ok(c, 'CREATE TABLE b(id INTEGER)')
    sql_ok(c, 'CREATE TRIGGER ab AFTER INSERT ON a FOR EACH STATEMENT INSERT INTO b SELECT * FROM a')
    refuse_chain('CREATE TRIGGER ba AFTER INSERT ON b FOR EACH STATEMENT INSERT INTO a SELECT * FROM b',
                 'INSERT INTO a VALUES (3)', 'ba', 'b', ['a','b','effects'])
    sql_ok(c, 'INSERT INTO a VALUES (3)')
    assert sql_rows(c, 'SELECT * FROM a') == ((3,),)
    assert sql_rows(c, 'SELECT * FROM b') == ((3,),)
    sql_ok(c, 'CREATE TABLE casc(id INTEGER)')
    refuse_chain('CREATE TRIGGER cascade AFTER INSERT ON casc FOR EACH ROW INSERT INTO t VALUES (NEW.id)',
                 'INSERT INTO casc VALUES (5)', 'cascade', 'casc', ['casc','t','effects'])
    sql_ok(c, 'CREATE TABLE early(id INTEGER)')
    sql_ok(c, 'CREATE TABLE later(id INTEGER)')
    sql_ok(c, 'CREATE TRIGGER early_tr AFTER INSERT ON early FOR EACH ROW INSERT INTO later VALUES (NEW.id)')
    refuse_chain('CREATE TRIGGER later_tr AFTER INSERT ON later FOR EACH ROW INSERT INTO effects VALUES (NEW.id)',
                 'INSERT INTO early VALUES (2),(4)', 'later_tr', 'later', ['early','later','effects'])


def test_named_column_expression_indexes_and_write_consistency(relational_connection):
    c = relational_connection
    sql_ok(c, 'CREATE TABLE t(id INTEGER,v INTEGER)')
    sql_ok(c, 'INSERT INTO t VALUES (1,10),(2,10),(3,30)')
    sql_ok(c, 'CREATE INDEX by_v ON t(v)')
    sql_ok(c, 'CREATE INDEX by_expr ON t((v+id))')
    scalar_error(c, 'CREATE INDEX by_v ON t(id)', 'Catalog')
    sql_ok(c, 'CREATE INDEX IF NOT EXISTS by_v ON t(v)')
    scalar_error(c, 'CREATE INDEX bad ON t(missing)', 'Binder')
    scalar_error(c, 'CREATE UNIQUE INDEX bad_unique ON t(v)', 'Constraint')
    assert sql_rows(c, 'SELECT * FROM t ORDER BY id') == ((1,10),(2,10),(3,30))
    sql_ok(c, 'INSERT INTO t VALUES (4,40)')
    sql_ok(c, 'UPDATE t SET v=21 WHERE id=2')
    sql_ok(c, 'DELETE FROM t WHERE id=3')
    assert sql_rows(c, 'SELECT * FROM t WHERE v=10') == ((1,10),)
    assert sql_rows(c, 'SELECT * FROM t WHERE v+id=23') == ((2,21),)
    assert sql_rows(c, 'SELECT * FROM t WHERE v>=20 ORDER BY id') == ((2,21),(4,40))
    sql_ok(c, 'DROP INDEX by_v')
    sql_ok(c, 'DROP INDEX by_expr')
    assert sql_rows(c, 'SELECT * FROM t ORDER BY id') == ((1,10),(2,21),(4,40))
    sql_ok(c, 'CREATE UNIQUE INDEX uniq_expr ON t((v+id))')
    scalar_error(c, 'INSERT INTO t VALUES (5,6)', 'Constraint')
    assert sql_rows(c, 'SELECT * FROM t ORDER BY id') == ((1,10),(2,21),(4,40))
    sql_ok(c, 'DROP INDEX uniq_expr')
    sql_ok(c, 'INSERT INTO t VALUES (5,6)')
    assert sql_rows(c, 'SELECT * FROM t WHERE v+id=11 ORDER BY id') == ((1,10),(5,6))
