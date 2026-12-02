# feature: F01
from decimal import Decimal

from _helpers import StructValue, parse_json_lines, read_json_lines
from F01_helpers import (session_database, sql_ok, sql_rows, sql_failure,
                         shell_run, terminal_session)


def test_database_lifetimes():
    with session_database() as first, session_database() as independent:
        a, b, other = first.connect(), first.connect(), independent.connect()
        sql_ok(a, 'CREATE TABLE lifetime AS SELECT 29 AS n')
        assert sql_rows(b, 'SELECT n FROM lifetime') == ((29,),)
        sql_failure(other, 'SELECT * FROM lifetime')
        a.close()
        sql_ok(b, 'INSERT INTO lifetime VALUES (31)')
        assert sql_rows(b, 'SELECT sum(n) FROM lifetime') == ((60,),)
    with session_database() as reopened:
        c = reopened.connect()
        sql_failure(c, 'SELECT * FROM lifetime')
        assert sql_rows(c, 'SELECT 8*9') == ((72,),)


def test_typed_and_empty_results():
    with session_database() as db:
        c = db.connect()
        query = "SELECT 17::INTEGER AS number, 'heron'::VARCHAR AS bird, 3.25::DECIMAL(6,2) AS amount, NULL::BIGINT AS missing, false AS flag"
        result = sql_ok(c, query)
        assert [x.name for x in result.columns] == ['number','bird','amount','missing','flag']
        assert [x.logical_type.name for x in result.columns] == ['INTEGER','VARCHAR','DECIMAL','BIGINT','BOOLEAN']
        assert (result.columns[2].logical_type.precision, result.columns[2].logical_type.scale) == (6,2)
        assert result.rows == ((17,'heron',Decimal('3.25'),None,False),)
        empty = sql_ok(c, query + ' WHERE false')
        assert empty.rows == () and empty.columns == result.columns
        sql_failure(c, 'SELECT unknown_result_column')


def test_cli_input_entries(tmp_path):
    setup = 'CREATE TEMP TABLE cli_state(n INTEGER); INSERT INTO cli_state VALUES (7),(12);'
    final = 'SELECT sum(n)::BIGINT AS total FROM cli_state;'
    script = tmp_path / 'session.sql'
    script.write_text(setup + '\n' + final)
    runs = [shell_run(['-c', setup + final], home=tmp_path),
            shell_run(text=setup + '\n' + final, home=tmp_path),
            shell_run(text=f'.read {script}\n', home=tmp_path)]
    for result in runs:
        assert result.returncode == 0, result.stderr
        assert parse_json_lines(result.stdout) == ({'total':19},)
    output = tmp_path / 'interactive.jsonl'
    code, transcript = terminal_session(setup + f'\n.once {output}\n' + final + '\n.quit\n', tmp_path)
    assert code == 0, transcript
    assert read_json_lines(output) == ({'total':19},)


def test_batch_bail_and_failure_status(tmp_path):
    for bail in ('on','off'):
        script = tmp_path / f'bail_{bail}.sql'
        script.write_text(f'.bail {bail}\nSELECT 13 AS before_error;\nSELECT * FROM absent_batch_table;\nSELECT 21 AS after_error;\n')
        result = shell_run(text=f'.read {script}\n', home=tmp_path)
        assert result.returncode == 1
        assert result.stderr.strip()
        expected = ({'before_error':13},) if bail == 'on' else ({'before_error':13},{'after_error':21})
        assert parse_json_lines(result.stdout) == expected
    success = shell_run(text='SELECT 13 AS before_error;\nSELECT 21 AS after_error;\n', home=tmp_path)
    assert success.returncode == 0 and parse_json_lines(success.stdout) == ({'before_error':13},{'after_error':21})


def test_error_categories_and_locations():
    with session_database() as db:
        c = db.connect()
        sql_ok(c, 'SET errors_as_json=true')
        for statement, category, token in [
            ('SELEC 37', 'Parser', 'SELEC'),
            ('SELECT * FROM absent_relation', 'Catalog', 'absent_relation'),
            ('SELECT absent_column FROM (VALUES (1)) t(present)', 'Binder', 'absent_column'),
            ("SELECT 1 + [2,3]", 'Binder', '+')]:
            error = sql_failure(c, statement).json()
            assert error['exception_type'] == category
            position = int(error['position'])
            assert 0 <= position < len(statement)
            assert statement[position:].startswith(token)
            if category != 'Parser':
                assert error['name'] == token
            if token == 'absent_column':
                assert error['error_subtype'] == 'COLUMN_NOT_FOUND'
            if token == '+':
                assert error['error_subtype'] == 'NO_MATCHING_FUNCTION'
        assert sql_rows(c, 'SELECT 11 WHERE false') == ()
