# feature: F02
"""Scalar assertions on the public SQL result and JSON error carriers."""
from F01_helpers import sql_ok, sql_failure
from pathlib import Path
from zipfile import ZipFile
from zoneinfo import ZoneInfo


def scalar_row(connection, expressions):
    result = sql_ok(connection, 'SELECT ' + expressions)
    assert len(result.rows) == 1
    return result.rows[0]


def scalar_error(connection, statement, category):
    error = sql_failure(connection, statement).json()
    assert error['exception_type'] == category, (statement, error)
    return error


def decimal_result(connection, expression, value, precision, scale):
    result = sql_ok(connection, 'SELECT ' + expression)
    assert result.rows == ((value,),)
    logical = result.columns[0].logical_type
    assert (logical.name, logical.precision, logical.scale) == ('DECIMAL', precision, scale)


def iana_2026e_zone(name):
    """Independent, bundled IANA data; never consult product or host zone data."""
    with ZipFile(Path(__file__).with_name('F02_zoneinfo_2026e.zip')) as archive:
        assert archive.read('version').strip() == b'2026e'
        with archive.open(name) as source:
            return ZoneInfo.from_file(source, key=name)
