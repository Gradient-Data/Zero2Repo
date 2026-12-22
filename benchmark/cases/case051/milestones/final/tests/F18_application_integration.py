# feature: F18
"""Application integration through VelnDB's public C ABI."""
import ctypes as ct
import threading
import time
from decimal import Decimal
from F18_helpers import (P, U, I, S, integration_api, run_native,
                         ArrowSchema, ArrowArray, arrow_chunk)


def test_typed_prepared_bindings():
    run_native('_typed_prepared_bindings')


def _typed_prepared_bindings():
    with integration_api() as a:
        with a.prepared('SELECT $number::INTEGER AS number, $text::VARCHAR AS text') as p:
            assert a.call('nparams', U, [P], p) == 2
            for index, name, kind in ((1, b'number', 4), (2, b'text', 17)):
                pointer = P(a.call('parameter_name', P, [P, U], p, index))
                assert ct.string_at(pointer) == name
                a.call('free', None, [P], pointer)
                assert a.call('param_type', I, [P, U], p, index) == kind
                found = U()
                assert a.call('bind_parameter_index', I, [P, P, S], p, ct.byref(found), name) == 0
                assert found.value == index
            assert a.call('prepared_statement_column_count', U, [P], p) == 2
            for index, name, kind in ((0, b'number', 4), (1, b'text', 17)):
                pointer = P(a.call('prepared_statement_column_name', P, [P, U], p, index))
                assert ct.string_at(pointer) == name
                a.call('free', None, [P], pointer)
                assert a.call('prepared_statement_column_type', I, [P, U], p, index) == kind
            for number, text in ((23, b"x'); DROP TABLE sentinel; --"), (-81, 'café'.encode())):
                assert a.call('bind_int32', I, [P, U, ct.c_int32], p, 1, number) == 0
                assert a.call('bind_varchar', I, [P, U, S], p, 2, text) == 0
                r = a.complete(p)
                assert r.status == 0 and r.error is None
                assert r.rows == ((number, text.decode()),)
            assert a.call('bind_null', I, [P, U], p, 1) == 0
            assert a.complete(p).rows == ((None, 'café'),)
            unknown = U()
            assert a.call('bind_parameter_index', I, [P, P, S], p, ct.byref(unknown), b'absent') == 1
            assert a.call('bind_int32', I, [P, U, ct.c_int32], p, 3, 7) == 1
            assert a.call('clear_bindings', I, [P], p) == 0
            r = a.complete(p)
            assert r.status == 1 and r.error and r.error.message
            status = a.call('bind_varchar', I, [P, U, S], p, 1, b'not-an-integer')
            assert status in (0, 1)
            if status == 1:
                assert a.call('prepare_error', S, [P], p)
            else:
                assert a.call('bind_null', I, [P, U], p, 2) == 0
                r = a.complete(p)
                assert r.status == 1 and r.error and r.error.message
        with a.prepared('SELECT ?::BIGINT + ?::BIGINT') as p:
            for left, right in ((11, -4), (100, 9)):
                for index, value in enumerate((left, right), 1):
                    assert a.call('bind_int64', I, [P, U, ct.c_int64], p, index, value) == 0
                assert a.complete(p).rows == ((left + right,),)


def test_prepared_current_data_and_schema():
    run_native('_prepared_current_data_and_schema')


def _prepared_current_data_and_schema():
    with integration_api() as a:
        a.rows('CREATE TABLE changing(i INTEGER); INSERT INTO changing VALUES (6)')
        with a.prepared('SELECT i+1 AS value FROM changing ORDER BY i') as p:
            assert a.complete(p).rows == ((7,),)
            a.rows('INSERT INTO changing VALUES (2)')
            assert a.complete(p).rows == ((3,), (7,))
            a.rows('ALTER TABLE changing ADD COLUMN extra VARCHAR')
            assert a.complete(p).rows == ((3,), (7,))
            a.rows('ALTER TABLE changing ALTER i TYPE VARCHAR')
            r = a.complete(p)
            assert r.status == 1 and r.error and r.error.message
        a.rows('DROP TABLE changing; CREATE TABLE changing(i INTEGER); INSERT INTO changing VALUES (19)')
        with a.prepared('SELECT i FROM changing') as p:
            assert a.complete(p).rows == ((19,),)
            a.rows('DROP TABLE changing')
            r = a.complete(p)
            assert r.status == 1 and r.error and r.error.message


def test_complete_and_batched_results():
    run_native('_complete_and_batched_results')


def _complete_and_batched_results():
    with integration_api() as a:
        sql = 'SELECT i AS ordinal, CASE WHEN i%7=0 THEN NULL ELSE i*3 END AS nullable FROM range(12001) t(i) ORDER BY i'
        expected = tuple((i, None if i%7 == 0 else i*3) for i in range(12001))
        complete = a.query(sql)
        assert complete.rows == expected
        assert tuple((c.name, c.logical_type.name) for c in complete.columns) == (('ordinal', 'BIGINT'), ('nullable', 'BIGINT'))
        with a.prepared(sql) as p:
            r, status = a.execute(p, streaming=True)
            try:
                # consume_result reads public metadata, every fetched chunk and final error.
                fetched = a.api.consume_result(r, status)
                assert fetched.rows == expected
                assert fetched.columns == complete.columns
                assert fetched.error is None and fetched.phase == 'complete'
            finally:
                a.destroy('result', r)
        with a.prepared("SELECT CAST(CASE WHEN i=7000 THEN 'bad' ELSE i::VARCHAR END AS BIGINT) FROM range(15000) t(i)") as p:
            r, status = a.execute(p, streaming=True)
            try:
                failed = a.api.consume_result(r, status)
                assert failed.error and failed.error.message
                assert failed.phase in ('call', 'fetch')
            finally:
                a.destroy('result', r)


def test_live_stream_connection_conflict():
    run_native('_live_stream_connection_conflict')


def _live_stream_connection_conflict():
    with integration_api() as a:
        with a.prepared('SELECT i FROM range(12001) t(i)') as p:
            for release in (False, True):
                r, status = a.execute(p, streaming=True)
                try:
                    assert status == 0
                    conflict = a.query('SELECT 84')
                    assert conflict.status == 1 and conflict.error.error_type == 44
                    assert conflict.error.message
                    if not release:
                        assert a.api.consume_result(r, status).rows == tuple((i,) for i in range(12001))
                        assert a.rows('SELECT 84') == ((84,),)
                finally:
                    a.destroy('result', r)
                assert a.rows('SELECT 84') == ((84,),)


def test_row_appending_and_transactions():
    run_native('_row_appending_and_transactions')


def _row_appending_and_transactions():
    with integration_api() as a:
        a.rows('CREATE TABLE appended(id INTEGER PRIMARY KEY, label VARCHAR DEFAULT (\'fall\' || \'back\'), nums INTEGER[])')
        for ending in ('ROLLBACK', 'COMMIT'):
            a.rows('BEGIN')
            with a.appender('appended') as app:
                assert a.append(app, 'int32', 5) == 0
                assert a.append(app, 'default') == 0
                element_type = P(a.call('create_logical_type', P, [I], 4))
                elements = (P * 3)(*(a.call('create_int32', P, [ct.c_int32], n) for n in (4, 8, 12)))
                value = P(a.call('create_list_value', P, [P, P, U], element_type, elements, 3))
                try:
                    assert a.append(app, 'value', value) == 0
                finally:
                    a.destroy('value', value)
                    for element in elements:
                        a.destroy('value', P(element))
                    a.destroy('logical_type', element_type)
                assert a.end(app) == 0
                assert a.flush(app) == 0
            with a.appender('appended', ('id', 'nums')) as app:
                assert a.append(app, 'int32', 9) == 0
                assert a.append(app, 'null') == 0
                assert a.end(app) == 0 and a.flush(app) == 0
            assert a.rows('SELECT * FROM appended ORDER BY id') == ((5, 'fallback', (4, 8, 12)), (9, 'fallback', None))
            a.rows(ending)
            assert a.rows('SELECT count(*) FROM appended') == ((0 if ending == 'ROLLBACK' else 2,),)
        # Each invalid-append category has its own working appender and error carrier.
        for category in ('too_many', 'incomplete', 'conversion', 'integrity'):
            with a.appender('appended', ('id',)) as app:
                if category == 'incomplete':
                    status = a.end(app)
                elif category == 'conversion':
                    status = a.append(app, 'varchar', b'no-number')
                else:
                    assert a.append(app, 'int32', 5 if category == 'integrity' else 31) == 0
                    status = a.append(app, 'int32', 32) if category == 'too_many' else a.end(app)
                if status == 0:
                    status = a.flush(app)
                assert status == 1, category
                a.append_error(app)
        assert a.rows('SELECT count(*) FROM appended') == ((2,),)


def test_batch_appending_and_transactions():
    run_native('_batch_appending_and_transactions')


def _batch_appending_and_transactions():
    from F16_helpers import pa
    with integration_api() as a:
        a.rows("CREATE TABLE batches(id INTEGER PRIMARY KEY, note VARCHAR DEFAULT 'batch', amount BIGINT, nums INTEGER[])")
        batch = pa.record_batch([pa.array([14, None], type=pa.int64()), pa.array([3, 8], type=pa.int32()), pa.array([[2, None], None], type=pa.list_(pa.int32()))], names=['amount', 'id', 'nums'])
        for ending in ('ROLLBACK', 'COMMIT'):
            a.rows('BEGIN')
            with a.appender('batches', ('amount', 'id', 'nums')) as app:
                chunk = arrow_chunk(a, batch)
                try:
                    assert a.call('append_data_chunk', I, [P, P], app, chunk) == 0
                    assert a.flush(app) == 0
                finally:
                    a.destroy('data_chunk', chunk)
            assert a.rows('SELECT * FROM batches ORDER BY id') == ((3, 'batch', 14, (2, None)), (8, 'batch', None, None))
            a.rows(ending)
            assert a.rows('SELECT count(*) FROM batches') == ((0 if ending == 'ROLLBACK' else 2,),)
        for bad in (batch, pa.record_batch([pa.array([99], type=pa.int64())], names=['amount'])):
            with a.appender('batches', ('amount', 'id', 'nums')) as app:
                chunk = arrow_chunk(a, bad)
                try:
                    status = a.call('append_data_chunk', I, [P, P], app, chunk)
                    if status == 0:
                        status = a.flush(app)
                    assert status == 1
                    a.append_error(app)
                finally:
                    a.destroy('data_chunk', chunk)
        assert a.rows('SELECT * FROM batches ORDER BY id') == ((3, 'batch', 14, (2, None)), (8, 'batch', None, None))


def test_arrow_relation_and_export():
    run_native('_arrow_relation_and_export')


def _arrow_relation_and_export():
    from F16_helpers import pa
    import datetime as dt
    with integration_api() as a:
        schema = pa.schema([
            ('id', pa.int64()), ('flag', pa.bool_()), ('signed', pa.int32()),
            ('unsigned', pa.uint64()), ('floating', pa.float64()), ('text', pa.string()),
            ('binary', pa.binary()), ('money', pa.decimal128(12, 3)),
            ('day', pa.date32()), ('clock', pa.time64('us')), ('stamp', pa.timestamp('us')),
            ('items', pa.list_(pa.int32())),
            ('record', pa.struct([('x', pa.int64()), ('y', pa.string())])),
            ('mapping', pa.map_(pa.string(), pa.int32())),
            ('fixed', pa.list_(pa.int32(), 2))])
        rows = [dict(id=1, flag=True, signed=-12, unsigned=2**63+17, floating=2.25,
            text='λ and text', binary=b'\x00\xff', money=Decimal('-12.375'),
            day=dt.date(2024, 2, 29), clock=dt.time(13, 2, 3, 45), stamp=dt.datetime(2023, 8, 2, 1, 2, 3, 456),
            items=[4, None, -9], record={'x': None, 'y': 'nested'}, mapping=[('key', 17), ('nil', None)], fixed=[6, None]),
            {field.name: (2 if field.name == 'id' else None) for field in schema},
            dict(id=3, flag=False, signed=32, unsigned=4, floating=-.5,
            text='', binary=b'', money=Decimal('0.001'), day=dt.date(1970, 1, 1),
            clock=dt.time(0), stamp=dt.datetime(1970, 1, 1), items=[], record={'x': 9, 'y': None}, mapping=[], fixed=[1, 2])]
        # Distinct row identities cross both caller-supplied input batch boundaries
        # and engine-selected export boundaries. The oracle remains the caller's data.
        templates = rows
        rows = [dict(templates[i % len(templates)], id=i+1) for i in range(6003)]
        source = pa.Table.from_pylist(rows, schema=schema)
        reader = pa.RecordBatchReader.from_batches(schema, source.to_batches(max_chunksize=701))
        stream = (P * 5)()
        reader._export_to_c(ct.addressof(stream))
        try:
            assert a.call('arrow_scan', I, [P, S, P], a.con, b'arrow_input', ct.byref(stream)) == 0
            a.rows('CREATE TABLE imported AS SELECT * FROM arrow_input')
            assert a.rows('SELECT id, signed, text, items, record.x FROM imported ORDER BY id') == tuple(
                (row['id'], row['signed'], row['text'],
                 None if row['items'] is None else tuple(row['items']),
                 None if row['record'] is None else row['record']['x']) for row in rows)
            result = P()
            assert a.call('query_arrow', I, [P, S, P], a.con, b'SELECT * FROM imported ORDER BY id', ct.byref(result)) == 0
            try:
                out_schema = ArrowSchema()
                address = P(ct.addressof(out_schema))
                assert a.call('query_arrow_schema', I, [P, P], result, ct.byref(address)) == 0
                exported_schema = pa.Schema._import_from_c(ct.addressof(out_schema))
                batches = []
                # Completion is the public NULL-release marker, independent of batching.
                # Watchdogs bound broken exporters; empty arrays consume no row reserve.
                started = progress = time.monotonic()
                emitted = 0
                while True:
                    assert time.monotonic()-started < 180, 'Arrow export did not terminate'
                    assert time.monotonic()-progress < 60, 'Arrow export made no row progress'
                    array = ArrowArray()
                    address = P(ct.addressof(array))
                    assert a.call('query_arrow_array', I, [P, P], result, ct.byref(address)) == 0
                    if not array.release:
                        break
                    batch = pa.RecordBatch._import_from_c(ct.addressof(array), exported_schema)
                    emitted += batch.num_rows
                    assert emitted <= source.num_rows, 'Arrow export returned extra rows'
                    if batch.num_rows:
                        batches.append(batch)
                        progress = time.monotonic()
                    else:
                        del batch
                output = pa.Table.from_batches(batches, schema=exported_schema)
                assert output.column_names == source.column_names
                assert output.num_rows == source.num_rows
                def logical(typ):
                    if pa.types.is_string(typ) or pa.types.is_large_string(typ): return ('text',)
                    if pa.types.is_binary(typ) or pa.types.is_large_binary(typ): return ('binary',)
                    if pa.types.is_list(typ) or pa.types.is_large_list(typ):
                        return ('list', logical(typ.value_type))
                    if pa.types.is_fixed_size_list(typ):
                        return ('fixed', typ.list_size, logical(typ.value_type))
                    if pa.types.is_struct(typ):
                        return ('struct', tuple((field.name,logical(field.type)) for field in typ))
                    if pa.types.is_map(typ):
                        return ('map', logical(typ.key_type), logical(typ.item_type))
                    if pa.types.is_decimal(typ): return ('decimal', typ.precision, typ.scale)
                    return typ
                assert tuple(logical(f.type) for f in output.schema) == tuple(logical(f.type) for f in source.schema), (output.schema, source.schema)
                assert output.to_pylist() == source.to_pylist()
            finally:
                a.destroy('arrow', result)
        finally:
            # ArrowArrayStream.release is its fourth pointer.
            if stream[3]:
                ct.CFUNCTYPE(None, P)(stream[3])(ct.byref(stream))


def test_malformed_arrow_rejection():
    run_native('_malformed_arrow_rejection')


def _malformed_arrow_rejection():
    from F16_helpers import pa
    with integration_api() as a:
        # Storage stays fully allocated even for the inconsistent declared lengths.
        batch = pa.record_batch([pa.array(['abcdefghij', 'klmno'])], names=['value'])
        for defect in ('valid', 'schema', 'length', 'offsets'):
            schema, array = ArrowSchema(), ArrowArray()
            batch._export_to_c(ct.addressof(array), ct.addressof(schema))
            converted, chunk = P(), P()
            original_children = array.n_children
            child = array.children[0].contents
            original_length = child.length
            offsets = ct.cast(child.buffers[1], ct.POINTER(ct.c_int32))
            original_offset = offsets[2]
            try:
                err = P(a.call('schema_from_arrow', P, [P, P, P], a.con, ct.byref(schema), ct.byref(converted)))
                assert not err
                if defect == 'schema':
                    array.n_children = 0
                elif defect == 'length':
                    child.length = 1
                elif defect == 'offsets':
                    offsets[2] = 5
                err = P(a.call('data_chunk_from_arrow', P, [P, P, P, P], a.con, ct.byref(array), converted, ct.byref(chunk)))
                if defect == 'valid':
                    assert not err
                    assert a.call('data_chunk_get_size', U, [P], chunk) == 2
                    vector = a.call('data_chunk_get_vector', P, [P, U], chunk, 0)
                    logical = P(a.call('create_logical_type', P, [I], 17))
                    try:
                        description = a.api.logical_type(logical)
                        assert tuple(a.api.decode_vector(vector, description, i) for i in range(2)) == ('abcdefghij', 'klmno')
                    finally:
                        a.destroy('logical_type', logical)
                else:
                    assert err, defect
                    assert a.call('error_data_has_error', ct.c_bool, [P], err)
                    assert a.call('error_data_message', S, [P], err)
                    a.destroy('error_data', err)
            finally:
                array.n_children = original_children
                child.length = original_length
                offsets[2] = original_offset
                if chunk:
                    a.destroy('data_chunk', chunk)
                a.destroy('arrow_converted_schema', converted)
                for item in (array, schema):
                    if item.release:
                        ct.CFUNCTYPE(None, P)(item.release)(ct.byref(item))


def test_cancel_running_query_and_reuse():
    run_native('_cancel_running_query_and_reuse')


def _cancel_running_query_and_reuse():
    with integration_api() as a:
        assert a.rows('SELECT sum(i) FROM range(1000) t(i)') == ((499500,),)
        done = threading.Event()
        outcomes = []
        def execute():
            try:
                outcomes.append(a.query('SELECT sum(sin(i::DOUBLE)*cos(j::DOUBLE)) FROM range(1000000000) t(i), range(1000) u(j)'))
            finally:
                done.set()
        worker = threading.Thread(target=execute, daemon=True)
        worker.start()
        # Repeated cancellation avoids relying on a particular scheduling instant.
        deadline = time.monotonic() + 15
        interruptions = 0
        while not done.wait(.05) and time.monotonic() < deadline:
            a.call('interrupt', None, [P], a.con)
            interruptions += 1
        assert interruptions > 0, 'Query ended before the application requested cancellation'
        assert done.wait(1), 'Running query did not respond to connection cancellation'
        worker.join()
        assert len(outcomes) == 1
        result = outcomes[0]
        assert result.error and result.error.error_type == 29 and result.error.message
        assert a.rows('SELECT sum(i) FROM range(31) t(i)') == ((465,),)


def test_execution_allowance_milliseconds(capfd):
    with capfd.disabled():
        run_native('_execution_allowance_milliseconds', timeout=1200)


def _execution_allowance_milliseconds():
    with integration_api() as a:
        assert a.rows("SELECT current_setting('max_execution_time')") == ((0,),)
        a.rows('SET threads=1')
        # Each family is finite and has a cheap, independent exact oracle.
        def workloads(n):
            return [
                (f'SELECT sum(i%7) FROM range({n}) t(i)', (n//7*21 + sum(range(n%7)),)),
                (f'SELECT count(*) FROM range({n//100}) t(i), range(100) u(j) WHERE (i+j)%97=0',
                 (sum((n//100-1-((-j)%97))//97+1 for j in range(100) if (-j)%97<n//100),)),
                (f'SELECT sum(c) FROM (SELECT i%100003 AS g,count(*) c FROM range({n}) t(i) GROUP BY g)', (n,)),
                (f'SELECT sum(i) FROM (SELECT i FROM range({n}) t(i) ORDER BY i DESC OFFSET 1)', ((n-1)*(n-2)//2,)),
                (f'SELECT sum(r) FROM (SELECT row_number() OVER (PARTITION BY i%31 ORDER BY hash(i)) r FROM range({n}) t(i))',
                 (sum((n//31+(r<n%31))*(n//31+(r<n%31)+1)//2 for r in range(31)),))]
        # Compare exact-result outcomes across the same family's separated work sizes.
        # Factor-16 deadline reserves avoid imposing a polling/unwind latency SLA.
        # Reference repeated long bands: .298-1.369s; short bands: .00060-.00231s;
        # intermediate allowances: 18-76ms (F18-reference-calibration.log).
        import math
        def timed(sql, expected):
            start = time.monotonic()
            assert a.rows(sql) == (expected,)
            return time.monotonic()-start
        for family in range(5):
            a.rows('SET max_execution_time=0')
            short_sql, short_expected = workloads(100)[family]
            timed(short_sql, short_expected)  # warm up before measuring
            short_times = [timed(short_sql, short_expected) for _ in range(3)]
            n = 20000
            for _ in range(9):
                sql, expected = workloads(n)[family]
                baseline = timed(sql, expected)
                if baseline >= max(.1, 256*max(short_times)):
                    baselines = [timed(sql, expected) for _ in range(3)]
                    if min(baselines) >= max(.1, 256*max(short_times)):
                        break
                n *= 3
            else:
                raise AssertionError(('Cannot calibrate finite execution-limit workload', family, n, short_times))
            low = max(1, math.floor(1000*min(baselines)/16))
            high = math.ceil(1000*max(baselines)*16)
            print('allowance calibration', family, n, short_times, baselines, low, high, flush=True)
            intervals = []
            for _ in range(3):
                a.rows(f'SET max_execution_time={high}')
                assert a.rows(short_sql) == (short_expected,)
                assert a.rows(sql) == (expected,)
                a.rows(f'SET max_execution_time={low}')
                assert a.rows(short_sql) == (short_expected,)
                started = time.monotonic()
                result = a.query(sql)
                elapsed = time.monotonic()-started
                intervals.append((result.status, elapsed))
                print('allowance outcome', family, low, result.status, elapsed, flush=True)
                assert result.status == 1 and result.error and result.error.error_type == 29
                assert result.error.message
                # A genuine deadline cannot expire immediately; there is no upper
                # bound here on polling, unwinding or error materialization time.
                assert elapsed >= low/2000, (low, elapsed)
                a.rows('SET max_execution_time=0')
                assert a.rows(short_sql) == (short_expected,)
            assert a.rows(sql) == (expected,)
            print('allowance verified', family, intervals, flush=True)


def test_named_variable_binding_precedence():
    run_native('_named_variable_binding_precedence')


def _named_variable_binding_precedence():
    with integration_api() as a:
        a.rows('SET VARIABLE item=12')
        with a.prepared('SELECT $item::INTEGER AS item') as p:
            assert a.complete(p).rows == ((12,),)
            a.rows('SET VARIABLE item=29')
            assert a.complete(p).rows == ((29,),)
            assert a.call('bind_int32', I, [P, U, ct.c_int32], p, 1, 77) == 0
            assert a.complete(p).rows == ((77,),)
            a.rows('SET VARIABLE item=-3')
            assert a.complete(p).rows == ((77,),)
            assert a.call('clear_bindings', I, [P], p) == 0
            assert a.complete(p).rows == ((-3,),)
            a.rows('RESET VARIABLE item')
            result = a.complete(p)
            assert result.status == 1 and result.error and result.error.message
        for parameter, variable in (('$1', '"1"'), ('$"1name"', '"1name"'), ('?', '"1"')):
            a.rows(f'SET VARIABLE {variable}=41')
            with a.prepared(f'SELECT {parameter}::INTEGER') as p:
                result = a.complete(p)
                assert result.status == 1 and result.error and result.error.message
                assert a.call('bind_int32', I, [P, U, ct.c_int32], p, 1, 93) == 0
                assert a.complete(p).rows == ((93,),)
