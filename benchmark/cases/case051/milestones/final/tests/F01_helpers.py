# feature: F01
"""Explicit shell transports and SQL result assertions, reusable by later features."""
import csv
import errno
import os
from pathlib import Path
import pty
import select
import subprocess
import time

from _helpers import Database, parse_json_lines, run_process

LIBRARY = 'build/release/src/libvelndb.so'
SHELL = 'build/release/velndb'


def session_database():
    return Database(LIBRARY)


def sql_ok(connection, sql):
    result = connection.query(sql)
    assert result.status == 0 and result.error is None, (sql, result.error)
    return result


def sql_rows(connection, sql):
    return sql_ok(connection, sql).rows


def sql_declared_type(connection, declaration):
    """Resolve a public SQL declaration without imposing its textual layout."""
    assert isinstance(declaration, str) and declaration.strip(), declaration
    result = sql_ok(connection, f'SELECT CAST(NULL AS {declaration}) AS declared_type')
    assert len(result.columns) == 1 and result.columns[0].name == 'declared_type'
    assert result.rows == ((None,),)
    return result.columns[0].logical_type


def sql_failure(connection, sql):
    result = connection.query(sql)
    assert result.status == 1 and result.error is not None, (sql, result)
    assert result.error.message
    return result.error


def shell_run(arguments=(), *, text=None, home=None):
    env = os.environ.copy()
    if home is not None:
        env['HOME'] = str(home)
        env['VELNDB_HISTORY'] = str(Path(home) / 'history')
    return run_process([SHELL, '-batch', '-init', '/dev/null', '-jsonlines', *arguments],
                       input=None if text is None else text.encode(), env=env)


def terminal_session(commands, home, timeout=20):
    """Run on a real tty; return raw transcript and status, never parse prompts."""
    master, slave = pty.openpty()
    env = dict(os.environ, HOME=str(home), VELNDB_HISTORY=str(Path(home) / 'history'), TERM='dumb')
    process = subprocess.Popen([SHELL, '-init', '/dev/null', '-jsonlines', '-dark-mode'],
                               stdin=slave, stdout=slave, stderr=slave, env=env)
    os.close(slave)
    transcript = bytearray()
    deadline = time.monotonic() + timeout
    try:
        os.write(master, commands.encode())
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AssertionError('Interactive session exceeded deadline')
            if select.select([master], [], [], min(remaining, .1))[0]:
                try:
                    data = os.read(master, 65536)
                except OSError as error:
                    if error.errno != errno.EIO:
                        raise
                    break
                if not data:
                    break
                transcript.extend(data)
            elif process.poll() is not None:
                break
        return process.wait(timeout=max(.01, deadline-time.monotonic())), bytes(transcript)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        os.close(master)


def configuration_value(connection, name):
    """Read a typed setting; accept the public synonymous ordering spellings."""
    value = sql_rows(connection, f"SELECT current_setting('{name}')")[0][0]
    if name == 'default_order':
        spelling = value.upper()
        return {'ASC':'ASCENDING', 'DESC':'DESCENDING'}.get(spelling, spelling)
    if name == 'default_null_order':
        return value.upper()
    return value


def session_csv_records(path):
    """Read a COPY output using the independent CSV parser."""
    with open(path, newline='', encoding='utf-8') as stream:
        return tuple(tuple(row) for row in csv.reader(stream))


def configuration_allowances(connection):
    """Read allowance membership without imposing catalogue enumeration order."""
    row = sql_rows(connection, "SELECT current_setting('allowed_paths'), current_setting('allowed_directories')")[0]
    return tuple(frozenset(paths) for paths in row)
