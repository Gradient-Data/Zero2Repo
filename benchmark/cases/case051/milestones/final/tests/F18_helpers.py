# feature: F18
"""Bounded public C API integration drivers; no private symbols or headers."""
import ctypes as ct
import sys
from pathlib import Path
from contextlib import contextmanager
from _helpers import CAPI, CResult, run_process
from F01_helpers import LIBRARY

P = ct.c_void_p
U = ct.c_uint64
I = ct.c_int
S = ct.c_char_p


def run_native(scenario, *, timeout=240):
    result = run_process([sys.executable, str(Path(__file__).resolve()), scenario], timeout=timeout)
    if result.stdout:
        print(result.stdout.decode('utf-8', errors='replace'), end='')
    assert result.returncode == 0, (result.returncode, result.stdout, result.stderr)


class IntegrationAPI:
    def __init__(self):
        self.api = CAPI(LIBRARY)
        self.db, self.con = P(), P()
        assert self.call('open', I, [S, P], None, ct.byref(self.db)) == 0
        assert self.call('connect', I, [P, P], self.db, ct.byref(self.con)) == 0

    def call(self, name, result, signature, *args):
        try:
            function = self.api.function('velndb_' + name)
        except KeyError:
            function = self.api.bind('velndb_' + name, result, signature)
        return function(*args)

    def destroy(self, kind, handle):
        self.call('destroy_' + kind, None, [P], ct.byref(handle))

    def query(self, sql):
        result = CResult()
        status = self.call('query', I, [P, S, P], self.con, sql.encode(), ct.byref(result))
        try:
            return self.api.consume_result(result, status)
        finally:
            self.destroy('result', result)

    def rows(self, sql):
        result = self.query(sql)
        assert result.status == 0 and result.error is None, result.error
        return result.rows

    @contextmanager
    def prepared(self, sql):
        handle = P()
        status = self.call('prepare', I, [P, S, P], self.con, sql.encode(), ct.byref(handle))
        try:
            assert status == 0, self.call('prepare_error', S, [P], handle)
            yield handle
        finally:
            self.destroy('prepare', handle)

    def execute(self, prepared, streaming=False):
        result = CResult()
        status = self.call('execute_prepared' + ('_streaming' if streaming else ''), I,
                           [P, P], prepared, ct.byref(result))
        return result, status

    def complete(self, prepared):
        result, status = self.execute(prepared)
        try:
            return self.api.consume_result(result, status)
        finally:
            self.destroy('result', result)

    @contextmanager
    def appender(self, table, columns=()):
        app = P()
        assert self.call('appender_create', I, [P, S, S, P], self.con, None, table.encode(), ct.byref(app)) == 0
        try:
            for column in columns:
                assert self.call('appender_add_column', I, [P, S], app, column.encode()) == 0
            yield app
        finally:
            self.call('appender_destroy', I, [P], ct.byref(app))

    def append(self, app, kind, value=None):
        types = {'int32': ct.c_int32, 'int64': ct.c_int64, 'varchar': S, 'value': P}
        args = [app] if kind in ('null', 'default') else [app, value]
        sig = [P] if len(args) == 1 else [P, types[kind]]
        return self.call('append_' + kind, I, sig, *args)

    def end(self, app):
        return self.call('appender_end_row', I, [P], app)

    def flush(self, app):
        return self.call('appender_close', I, [P], app)

    def append_error(self, app):
        assert self.call('appender_error', S, [P], app)

    def close(self):
        self.call('disconnect', None, [P], ct.byref(self.con))
        self.call('close', None, [P], ct.byref(self.db))


@contextmanager
def integration_api():
    api = IntegrationAPI()
    try:
        yield api
    finally:
        api.close()


class ArrowSchema(ct.Structure):
    pass


class ArrowArray(ct.Structure):
    pass


ArrowSchema._fields_ = [('format', S), ('name', S), ('metadata', S), ('flags', ct.c_int64),
    ('n_children', ct.c_int64), ('children', ct.POINTER(ct.POINTER(ArrowSchema))),
    ('dictionary', ct.POINTER(ArrowSchema)), ('release', P), ('private_data', P)]
ArrowArray._fields_ = [('length', ct.c_int64), ('null_count', ct.c_int64), ('offset', ct.c_int64),
    ('n_buffers', ct.c_int64), ('n_children', ct.c_int64), ('buffers', ct.POINTER(P)),
    ('children', ct.POINTER(ct.POINTER(ArrowArray))), ('dictionary', ct.POINTER(ArrowArray)),
    ('release', P), ('private_data', P)]


def arrow_chunk(api, batch):
    """Export independent Arrow data and consume through public conversion entries."""
    schema, array = ArrowSchema(), ArrowArray()
    batch._export_to_c(ct.addressof(array), ct.addressof(schema))
    converted, chunk = P(), P()
    try:
        error = P(api.call('schema_from_arrow', P, [P, P, P], api.con, ct.byref(schema), ct.byref(converted)))
        assert not error, 'Arrow schema conversion failed'
        error = P(api.call('data_chunk_from_arrow', P, [P, P, P, P], api.con, ct.byref(array), converted, ct.byref(chunk)))
        assert not error, 'Arrow array conversion failed'
        return chunk
    finally:
        api.destroy('arrow_converted_schema', converted)
        for item in (schema, array):
            if item.release:
                ct.CFUNCTYPE(None, P)(item.release)(ct.byref(item))


if __name__ == '__main__':
    import F18_application_integration as cases
    getattr(cases, sys.argv[1])()
