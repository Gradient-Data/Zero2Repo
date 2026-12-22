# feature: F01
from F01_helpers import session_database, sql_ok, sql_rows, sql_failure, configuration_value, session_csv_records, configuration_allowances, sql_declared_type
from _helpers import StructValue

# SQL spellings and catalogue input types are the public shell.
BOTH_GLOBAL = {'default_order': "'DESC'", 'default_null_order': "'NULLS_FIRST'", 'enable_view_dependencies': 'true'}
BOTH_LOCAL = {'integer_division': 'true', 'error_on_division_by_zero': 'false',
              'ieee_floating_point_ops': 'false', 'max_execution_time': '12345'}
GLOBAL_ONLY = {'enable_external_access':'true', 'allowed_paths':'[]', 'allowed_directories':'[]',
               'lock_configuration':'false', 'allowed_configs':'[]', 'allow_unsigned_extensions':'false'}
LOCAL_ONLY = {'schema':"'main'", 'search_path':"'main'"}


def test_settings_catalogue_and_validation():
    with session_database() as db:
        c = db.connect()
        expected = {name: 'BOOLEAN' for name in ('enable_view_dependencies','integer_division',
                    'error_on_division_by_zero','ieee_floating_point_ops','enable_external_access',
                    'lock_configuration','allow_unsigned_extensions')}
        expected.update({name:'VARCHAR' for name in ('default_order','default_null_order','schema','search_path')})
        expected.update({name:'VARCHAR[]' for name in ('allowed_paths','allowed_directories','allowed_configs')})
        expected['max_execution_time'] = 'BIGINT'
        names = ','.join("'"+n+"'" for n in expected)
        entries = sql_rows(c, f'SELECT name,value,input_type,scope FROM velndb_settings() WHERE name IN ({names})')
        assert {n:sql_declared_type(c,t) for n,v,t,scope in entries} == {
            n:sql_declared_type(c,t) for n,t in expected.items()}
        assert {n:scope for n,v,t,scope in entries if n in GLOBAL_ONLY or n in LOCAL_ONLY} == {
            name: ('LOCAL' if name in LOCAL_ONLY else 'GLOBAL') for name in (*GLOBAL_ONLY,*LOCAL_ONLY)}
        for name, value in {**BOTH_GLOBAL, **BOTH_LOCAL}.items():
            for scope in ('GLOBAL','SESSION'):
                sql_ok(c, f'SET {scope} {name}={value}')
                current = configuration_value(c, name)
                catalogue_value,catalogue_scope = sql_rows(c,
                    f"SELECT value::{expected[name]},scope FROM velndb_settings() WHERE name='{name}'")[0]
                if name == 'default_order':
                    spelling = catalogue_value.upper()
                    catalogue_value = {'ASC':'ASCENDING','DESC':'DESCENDING'}.get(spelling,spelling)
                elif name == 'default_null_order':
                    catalogue_value = catalogue_value.upper()
                assert catalogue_value == current
                assert catalogue_scope == ('LOCAL' if scope == 'SESSION' else 'GLOBAL')
                sql_ok(c, f'RESET {scope} {name}')
        for choices, scope, rejected in ((GLOBAL_ONLY,'GLOBAL','SESSION'),(LOCAL_ONLY,'SESSION','GLOBAL')):
            for name,value in choices.items():
                # Security settings can be irreversible: isolate each choice.
                with session_database() as isolated:
                    probe = isolated.connect()
                    if name == 'enable_external_access':
                        value = 'false'
                    sql_failure(probe, f'SET {rejected} {name}={value}')
                    sql_failure(probe, f'RESET {rejected} {name}')
                    sql_ok(probe, f'SET {scope} {name}={value}')
                    if name == 'enable_external_access':
                        sql_failure(probe, f'RESET {scope} {name}')
                    else:
                        sql_ok(probe, f'RESET {scope} {name}')
        for statement in ('SET absent_setting=1', "SET default_order='sideways'",
                          "SET integer_division='neither'", "SET max_execution_time='not_a_duration'"):
            sql_failure(c, statement)


def test_scope_override_and_reset():
    with session_database() as db:
        a,b = db.connect(), db.connect()
        for name,value in {**BOTH_GLOBAL, **BOTH_LOCAL}.items():
            default = configuration_value(a, name)
            if isinstance(default, bool):
                value = 'false' if default else 'true'
            elif isinstance(default, int):
                value = str(default + 12345)
            elif name == 'default_order':
                value = "'ASCENDING'" if default == 'DESCENDING' else "'DESCENDING'"
            else:
                value = "'NULLS_LAST'" if default == 'NULLS_FIRST' else "'NULLS_FIRST'"
            sql_ok(a, f'SET {name}={value}')
            selected = configuration_value(a, name)
            assert selected != default
            assert configuration_value(b, name) == (selected if name in BOTH_GLOBAL else default)
            sql_ok(a, f'RESET {name}')
            assert configuration_value(a, name) == default
            sql_ok(a, f'SET GLOBAL {name}={value}')
            # Install an explicit local default, then change the global value.
            literal = ('true' if default else 'false') if isinstance(default,bool) else (str(default) if isinstance(default,int) else "'"+str(default)+"'")
            sql_ok(a, f'SET SESSION {name}={literal}')
            assert configuration_value(a, name) == default
            assert sql_rows(a, f"SELECT scope FROM velndb_settings() WHERE name='{name}'") == (('LOCAL',),)
            assert configuration_value(b, name) == selected
            sql_ok(a, f'RESET SESSION {name}')
            assert configuration_value(a, name) == selected
            assert sql_rows(a, f"SELECT scope FROM velndb_settings() WHERE name='{name}'") == (('GLOBAL',),)
            sql_ok(a, f'RESET GLOBAL {name}')
            assert configuration_value(b, name) == default
        sql_ok(a, 'SET GLOBAL integer_division=true')
        sql_ok(b, 'SET SESSION integer_division=false')
        assert sql_rows(a, 'SELECT 9/4') == ((2,),)
        assert sql_rows(b, 'SELECT 9/4') == ((2.25,),)
        sql_ok(b, 'RESET SESSION integer_division')
        assert sql_rows(b, 'SELECT 9/4') == ((2,),)
        for name,value in LOCAL_ONLY.items():
            default = configuration_value(a, name)
            sql_ok(a, 'CREATE SCHEMA IF NOT EXISTS scoped')
            sql_ok(a, f"SET {name}='scoped'")
            assert configuration_value(a, name) == 'scoped'
            sql_ok(a, f'RESET {name}')
            assert configuration_value(a, name) == default


def test_external_access_disable(tmp_path):
    source = tmp_path / 'source.csv'
    source.write_text('n\n14\n23\n')
    with session_database() as db:
        c = db.connect()
        assert sql_rows(c, "SELECT current_setting('enable_external_access'), current_setting('allowed_paths'), current_setting('allowed_directories')") == ((True,(),()),)
        assert sql_rows(c, f"SELECT sum(n) FROM read_csv('{source}')") == ((37,),)
        output = tmp_path / 'before.csv'
        sql_ok(c, f"COPY (SELECT 41 AS n) TO '{output}' (HEADER)")
        assert session_csv_records(output) == (('n',),('41',))
        sql_ok(c, f"ATTACH '{tmp_path / 'before.db'}' AS attached")
        sql_ok(c, 'CREATE TABLE attached.probe AS SELECT 63 AS n')
        assert sql_rows(c, 'SELECT n FROM attached.probe') == ((63,),)
        sql_ok(c, 'SET errors_as_json=true')
        sql_ok(c, 'SET enable_external_access=false')
        for statement in (f"SELECT * FROM read_csv('{source}')",
                          f"COPY (SELECT 9) TO '{tmp_path / 'denied.csv'}'",
                          f"ATTACH '{tmp_path / 'denied.db'}' AS denied",
                          "INSTALL 'json'", f"LOAD '{tmp_path / 'external.velndb_extension'}'"):
            assert sql_failure(c, statement).json()['exception_type'] == 'Permission'
        assert not (tmp_path / 'denied.csv').exists()
        assert not (tmp_path / 'denied.db').exists()
        for statement in ('SET enable_external_access=true', 'RESET enable_external_access'):
            assert sql_failure(c, statement).json()['exception_type'] == 'Invalid Input'
        assert sql_rows(c, "SELECT current_setting('enable_external_access'), sum(i) FROM range(6) t(i)") == ((False,15),)
        sql_ok(c, 'INSERT INTO attached.probe VALUES (71)')
        assert sql_rows(c, 'SELECT sum(n) FROM attached.probe') == ((134,),)


def test_predeclared_path_allowances(tmp_path):
    permitted = tmp_path / 'permitted'
    child = permitted / 'child'
    child.mkdir(parents=True)
    one = tmp_path / 'one.csv'
    two = tmp_path / 'two.csv'
    second_child = tmp_path / 'second_allowed' / 'child'
    second_child.mkdir(parents=True)
    outside = tmp_path / 'outside.csv'
    sibling = tmp_path / 'permitted_sibling'
    sibling.mkdir()
    lookalike = tmp_path / 'one.csv.extra'
    for path,n in ((one,17),(two,101),(child/'nested.csv',29),
                   (second_child/'nested.csv',107),(outside,43),
                   (sibling/'nested.csv',61),(lookalike,73)):
        path.write_text(f'n\n{n}\n')
    with session_database() as db:
        c = db.connect()
        sql_ok(c, f"SET allowed_paths=['{one}','{two}']")
        sql_ok(c, f"SET allowed_directories=['{permitted}','{second_child.parent}']")
        declared = configuration_allowances(c)
        assert declared[0] == frozenset(map(str, (one,two)))
        # A directory's trailing separator is incidental; complete membership is not.
        assert {p.rstrip('/') for p in declared[1]} == {str(permitted), str(second_child.parent)}
        sql_ok(c, 'SET errors_as_json=true')
        # The denied inputs exist and can be read before the permission changes.
        for path,n in ((outside,43),(sibling/'nested.csv',61),(lookalike,73)):
            assert sql_rows(c, f"SELECT n FROM read_csv('{path}')") == ((n,),)
        sql_ok(c, 'SET enable_external_access=false')
        before = configuration_allowances(c)
        for path,n in ((one,17),(two,101),(child/'nested.csv',29),
                       (second_child/'nested.csv',107)):
            assert sql_rows(c, f"SELECT n FROM read_csv('{path}')") == ((n,),)
        for path in (outside, permitted/'..'/'outside.csv',
                     sibling/'nested.csv', lookalike):
            assert sql_failure(c, f"SELECT * FROM read_csv('{path}')").json()['exception_type'] == 'Permission'
        denied_output = sibling/'denied.csv'
        assert sql_failure(c, f"COPY (SELECT 89 AS n) TO '{denied_output}'").json()['exception_type'] == 'Permission'
        assert not denied_output.exists()
        for name in ('allowed_paths','allowed_directories'):
            sql_failure(c, f"SET {name}=['{tmp_path}']")
            sql_failure(c, f'RESET {name}')
            assert configuration_allowances(c) == before
        assert sql_rows(c, f"SELECT n FROM read_csv('{one}')") == ((17,),)
        assert sql_rows(c, f"SELECT n FROM read_csv('{child/'nested.csv'}')") == ((29,),)
        target = child/'written.csv'
        sql_ok(c, f"COPY (SELECT 53 AS n) TO '{target}' (HEADER)")
        assert session_csv_records(target) == (('n',),('53',))


def test_configuration_lock_and_exceptions():
    with session_database() as db:
        c = db.connect()
        assert sql_rows(c, "SELECT current_setting('lock_configuration')") == ((False,),)
        for name in ('absent_setting','lock_configuration','allowed_configs'):
            sql_failure(c, f"SET allowed_configs=['{name}']")
        sql_ok(c, 'CREATE SCHEMA alternate')
        sql_ok(c, "SET allowed_configs=['integer_division','default_order']")
        assert frozenset(name.casefold() for name in sql_rows(c, "SELECT current_setting('allowed_configs')")[0][0]) == {'integer_division','default_order'}
        sql_ok(c, 'SET lock_configuration=true')
        sql_ok(c, 'SET integer_division=true')
        assert sql_rows(c, 'SELECT 7/2') == ((3,),)
        sql_ok(c, 'RESET integer_division')
        assert sql_rows(c, 'SELECT 7/2') == ((3.5,),)
        sql_ok(c, "SET default_order='DESC'")
        assert sql_rows(c, 'SELECT x FROM (VALUES (2),(8),(5)) t(x) ORDER BY x') == ((8,),(5,),(2,))
        sql_ok(c, 'RESET default_order')
        assert sql_rows(c, 'SELECT x FROM (VALUES (2),(8),(5)) t(x) ORDER BY x') == ((2,),(5,),(8,))
        for name in ('schema','search_path'):
            sql_ok(c, f"SET {name}='alternate'")
            assert sql_rows(c, f"SELECT current_setting('{name}')") == (('alternate',),)
            sql_ok(c, f'RESET {name}')
        before = sql_rows(c, "SELECT current_setting('lock_configuration'), current_setting('allowed_configs'), current_setting('default_null_order')")
        for statement in ('SET lock_configuration=false','RESET lock_configuration',
                          "SET allowed_configs=['default_null_order']",'RESET allowed_configs',
                          "SET default_null_order='NULLS_FIRST'",'RESET default_null_order'):
            sql_failure(c, statement)
            assert sql_rows(c, "SELECT current_setting('lock_configuration'), current_setting('allowed_configs'), current_setting('default_null_order')") == before


def test_variable_lifecycle_and_cardinality():
    with session_database() as db:
        a,b = db.connect(),db.connect()
        sql_ok(a, 'SET VARIABLE sample=6*7')
        assert sql_rows(a, "SELECT getvariable('sample'), $sample") == ((42,42),)
        assert sql_rows(b, "SELECT getvariable('sample')") == ((None,),)
        sql_failure(b, 'SELECT $sample')
        sql_ok(a, "SET VARIABLE sample=[4,NULL,9]")
        result = sql_ok(a, "SELECT getvariable('sample')")
        assert result.rows == (((4,None,9),),)
        assert result.columns[0].logical_type.name == 'LIST'
        sql_ok(a, "SET VARIABLE record={'bird':'tern','count':3}")
        assert sql_rows(a, 'SELECT $record') == ((StructValue((('bird','tern'),('count',3))),),)
        sql_ok(a, 'SET VARIABLE empty=NULL::INTEGER')
        assert sql_rows(a, "SELECT getvariable('empty')") == ((None,),)
        assert sql_rows(a, "SELECT value::INTEGER[] FROM velndb_variables() WHERE name='sample'") == (((4,None,9),),)
        entries = sql_rows(a, "SELECT name, value, type FROM velndb_variables() WHERE name IN ('sample','record','empty')")
        assert {n:sql_declared_type(a,t) for n,v,t in entries} == {
            n:sql_declared_type(a,t) for n,t in {
                'sample':'INTEGER[]','record':'STRUCT(bird VARCHAR, count INTEGER)','empty':'INTEGER'}.items()}
        sql_ok(a, 'SET VARIABLE sample=(SELECT sum(i) FROM range(5) t(i))')
        assert sql_rows(a, 'SELECT $sample') == ((10,),)
        sql_failure(a, 'SET VARIABLE sample=(SELECT i FROM range(2) t(i))')
        assert sql_rows(a, 'SELECT $sample') == ((10,),)
        sql_ok(a, 'RESET VARIABLE sample')
        assert sql_rows(a, "SELECT getvariable('sample')") == ((None,),)
        assert sql_rows(a, "SELECT name FROM velndb_variables() WHERE name='sample'") == ()
        sql_failure(a, 'SELECT $sample')


def test_ordering_defaults_and_explicit_precedence():
    with session_database() as db:
        c = db.connect()
        base = 'SELECT x FROM (VALUES (8),(2),(NULL),(5)) t(x) ORDER BY x'
        assert sql_rows(c, base) == ((2,),(5,),(8,),(None,))
        assert sql_rows(c, base+' DESC') == ((8,),(5,),(2,),(None,))
        for policy,first_asc,first_desc in [('NULLS_FIRST',True,True),('NULLS_LAST',False,False),
                                            ('SQLITE',True,False),('POSTGRES',False,True)]:
            sql_ok(c, f"SET default_null_order='{policy}'")
            for direction,first,values in [('ASC',first_asc,[2,5,8]),('DESC',first_desc,[8,5,2])]:
                sql_ok(c, f"SET default_order='{direction}'")
                expected = ([None]+values) if first else (values+[None])
                assert sql_rows(c, base) == tuple((v,) for v in expected)
                # Each explicit choice overrides the selected defaults.
                assert sql_rows(c, base+' ASC NULLS LAST') == ((2,),(5,),(8,),(None,))
                assert sql_rows(c, base+' DESC NULLS FIRST') == ((None,),(8,),(5,),(2,))
