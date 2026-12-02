# feature: F12
"""Multiple connections sharing one database, with structured SQL errors."""
import pytest
from F01_helpers import session_database, sql_ok


@pytest.fixture
def transaction_connections():
    with session_database() as database:
        connections = tuple(database.connect() for _ in range(3))
        for connection in connections:
            sql_ok(connection, 'SET errors_as_json=true')
        yield connections
