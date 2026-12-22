# feature: F05
"""Isolated relational-query sessions using the earlier public C API transport."""
import pytest
from F01_helpers import session_database, sql_ok


@pytest.fixture
def relational_connection():
    with session_database() as database:
        connection = database.connect()
        sql_ok(connection, 'SET errors_as_json=true')
        yield connection
