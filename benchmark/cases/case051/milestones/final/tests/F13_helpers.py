# feature: F13
"""File-backed public API sessions and termination of their owned workers."""
import signal
from contextlib import contextmanager

import pytest
from _helpers import Database, ProductError
from F01_helpers import LIBRARY, sql_ok


def durable_database(path=None, *, readonly=False):
    return Database(LIBRARY, path, config={
        'access_mode': 'READ_ONLY' if readonly else 'READ_WRITE',
    })


def durable_connection(database):
    connection = database.connect()
    sql_ok(connection, 'SET errors_as_json=true')
    return connection


def refused_open(path, *, readonly=False):
    with pytest.raises(ProductError) as caught:
        with durable_database(path, readonly=readonly):
            pass
    assert caught.value.status == 1
    assert caught.value.error.message


@contextmanager
def interrupted_database(path):
    """Abort only this session's worker, without native disconnect/checkpoint.

    _abort is the shared transport's lifecycle cleanup, not a product entry.
    The SQL calls have completed before this context exits, so no sleep or
    race decides whether the committed transaction reached its public result.
    """
    database = durable_database(path)
    try:
        yield database
    finally:
        database._abort()
        assert database._process.exitcode == -signal.SIGKILL
