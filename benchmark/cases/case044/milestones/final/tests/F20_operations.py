# feature: F20
import socket
import time

from _helpers import (parse_info, parse_fields, parse_json, parse_monitor,
                      wait_until, encode_command)
from F01_helpers import (Server, config_value, output_limit_records, error_code,
                         wait_for_client_count)
from F16_helpers import subscription_ack, subscription_quiet
from F20_helpers import (diagnostic_pairs, client_records, client_gone,
                         pending_output, quiet_pending, drain_to_eof, measured_script_load)


def test_f20_t01():
    with Server() as srv, srv.client() as c:
        wait_for_client_count(c, 1)
        info = parse_info(c.execute('INFO'))
        assert info['redis_version'] and info['velnora_version']
        assert int(info['connected_clients']) == 1
        before = parse_info(c.execute('INFO', 'commandstats'))
        old = int(parse_fields(before.get('cmdstat_set', 'calls=0'), separator=',')['calls'])
        stats = parse_json(c.execute('STATS'))
        for i in range(7):
            assert c.execute('SET', f'diag-{i}', f'value-{i}') == b'OK'
        after = parse_info(c.execute('INFO', 'commandstats'))
        assert int(parse_fields(after['cmdstat_set'], separator=',')['calls']) == old + 7
        newstats = parse_json(c.execute('STATS'))
        assert newstats['rocksdb.number.keys.written'] > stats['rocksdb.number.keys.written']
        assert int(parse_info(c.execute('INFO', 'keyspace'))['used_disk_size']) >= 0
        assert c.execute('DBSIZE', 'SCAN') == b'OK'
        wait_until(lambda remaining: int(parse_fields(parse_info(c.execute('INFO', 'keyspace'))['db0'], separator=',')['keys']) == 7,
                   timeout=8, description='keyspace statistics')
        with srv.client() as other:
            assert other.execute('PING') == b'PONG'
            wait_for_client_count(c, 2)
            assert int(parse_info(c.execute('INFO', 'clients'))['connected_clients']) == 2
        wait_for_client_count(c, 1)
        assert int(parse_info(c.execute('INFO', 'clients'))['connected_clients']) == 1
        registry = {row[0]: row for row in c.execute('COMMAND')}
        assert c.execute('COMMAND', 'COUNT') == len(registry)
        assert set(b'ping get set mset info stats command client monitor slowlog latency disk shutdown compact flushmemtable flushblockcache reset'.split()) <= registry.keys()
        for name, arity, locations in [('ping', -1, [0, 0, 0]), ('get', 2, [1, 1, 1]),
                                        ('mset', -3, [1, -1, 2])]:
            row = c.execute('COMMAND', 'INFO', name)[0]
            assert row[0] == name.encode() and row[1] == arity
            assert row[3:6] == locations
            assert registry[name.encode()] == row
        assert c.execute('COMMAND', 'INFO', 'f20-unknown') == [None]
        for args, expected in [(('GET', 'a'), [b'a']),
                               (('MSET', 'a', 'v', 'b', 'w'), [b'a', b'b']),
                               (('ZUNIONSTORE', 'd', 2, 'a', 'b'), [b'd', b'a', b'b'])]:
            assert c.execute('COMMAND', 'GETKEYS', *args) == expected
        for args in [('GET',), ('GET', 'a', 'b'), ('MSET', 'a')]:
            error_code(c.execute('COMMAND', 'GETKEYS', *args))
        assert c.execute('PING') == b'PONG'
        error_code(c.execute('GET'))
        assert c.execute('MSET', 'a', 'v', 'b', 'w') == b'OK'


def test_f20_t02():
    with Server() as srv, srv.client() as admin, srv.client() as target, srv.client() as reader:
        assert target.execute('CLIENT', 'SETNAME', 'selected') == b'OK'
        identity = target.execute('CLIENT', 'ID')
        assert target.execute('CLIENT', 'GETNAME') == b'selected'
        assert client_records(admin)[identity]['name'] == 'selected'
        assert admin.execute('CLIENT', 'KILL', 'ID', identity) == 1
        client_gone(admin, identity)
        drain_to_eof(target)
        assert admin.execute('CLIENT', 'KILL', 'ID', identity) == 0
        assert reader.execute('SET', 'paused', 'old') == b'OK'
        for mode, operation, expected in [('WRITE', ('SET', 'paused', 'new'), b'OK'),
                                           ('ALL', ('GET', 'paused'), b'new')]:
            with srv.client() as pending:
                assert admin.execute('CLIENT', 'PAUSE', 10000, mode) == b'OK'
                pending.send(*operation)
                quiet_pending(pending)
                if mode == 'WRITE':
                    assert reader.execute('GET', 'paused') == b'old'
                assert admin.execute('CLIENT', 'UNPAUSE') == b'OK'
                assert pending.read_reply() == expected
        with srv.client() as pending:
            assert admin.execute('CLIENT', 'PAUSE', 400, 'ALL') == b'OK'
            start = time.monotonic()
            pending.send('PING')
            quiet_pending(pending, 0.1)
            assert pending.read_reply(timeout=5) == b'PONG'
            assert time.monotonic() - start >= 0.1


def test_f20_t03():
    with Server() as srv, srv.client() as c, srv.client() as monitor:
        assert config_value(c, 'slowlog-log-slower-than') == b'200000'
        assert config_value(c, 'slowlog-max-len') == b'128'
        assert monitor.execute('MONITOR') == b'OK'
        args = (b'sEt', b'trace-key', b'a\x00"\\z')
        assert c.execute(*args) == b'OK'
        record = parse_monitor(monitor.read_reply())
        assert record.argv == args
        assert monitor.execute('RESET') == b'RESET'
        assert c.execute('CONFIG', 'SET', 'slowlog-max-len', 3) == b'OK'
        assert c.execute('CONFIG', 'SET', 'slowlog-log-slower-than', 0) == b'OK'
        intervals = {}
        for i in range(6):
            start = time.monotonic_ns()
            assert c.execute('SET', f'slow-{i}', f'v-{i}') == b'OK'
            intervals[f'slow-{i}'.encode()] = (time.monotonic_ns() - start) / 1000
        rows = c.execute('SLOWLOG', 'GET', '*')
        assert len(rows) == 3
        assert [[row[3][0].upper(), *row[3][1:]] for row in rows] == [[b'SET', f'slow-{i}'.encode(), f'v-{i}'.encode()] for i in (5, 4, 3)]
        assert all(isinstance(row[2], int) and 0 <= row[2] <= intervals[row[3][1]] for row in rows)
        assert c.execute('CONFIG', 'SET', 'slowlog-log-slower-than', -1) == b'OK'
        frozen = c.execute('SLOWLOG', 'GET', '*')
        assert c.execute('SET', 'disabled-log', 'x') == b'OK'
        assert c.execute('SLOWLOG', 'GET', '*') == frozen
        assert c.execute('SLOWLOG', 'RESET') == b'OK'
        assert c.execute('SLOWLOG', 'LEN') == 0
        assert c.execute('SLOWLOG', 'GET', '*') == []
        assert c.execute('CONFIG', 'SET', 'slowlog-log-slower-than', 1) == b'OK'
        enclosing_load = measured_script_load(c)
        rows = c.execute('SLOWLOG', 'GET', '*')
        loads = [row for row in rows if [arg.upper() for arg in row[3][:2]] == [b'SCRIPT', b'LOAD']]
        assert len(loads) == 1, rows
        assert isinstance(loads[0][2], int) and 1 <= loads[0][2] <= enclosing_load
        print('measured SCRIPT LOAD slowlog usec:', loads[0][2], flush=True)
        assert c.execute('CONFIG', 'SET', 'slowlog-log-slower-than', -1) == b'OK'
        assert c.execute('SLOWLOG', 'RESET') == b'OK'
        assert c.execute('CONFIG', 'SET', 'slowlog-log-slower-than', 10000000) == b'OK'
        start = time.monotonic_ns()
        assert c.execute('SET', 'fast', 'x') == b'OK'
        assert (time.monotonic_ns() - start) / 1000 < 10000000, 'environment exceeded slowlog observation bound'
        assert c.execute('SLOWLOG', 'GET', '*') == []


def test_f20_t04():
    with Server() as srv, srv.client() as c:
        assert c.execute('SET', 'k', 'v') == b'OK'
        assert c.execute('LATENCY', 'HISTOGRAM') == []
    boundaries = [1, 100, 10000, 1000000, 10000000]
    with Server({'histogram-bucket-boundaries': ','.join(map(str, boundaries))}) as srv, srv.client() as c:
        assert c.execute('LATENCY', 'HISTOGRAM', 'get', 'hset') == []
        enclosing = []
        for i in range(12):
            start = time.monotonic_ns()
            assert c.execute('GET', 'missing') is None
            enclosing.append((time.monotonic_ns() - start) / 1000)
            result = diagnostic_pairs(c.execute('LATENCY', 'HISTOGRAM', 'get', 'hset'))
            assert set(result) == {b'get'}
            fields = diagnostic_pairs(result[b'get'])
            assert fields[b'calls'] == i + 1
            buckets = diagnostic_pairs(fields[b'histogram_usec'])
            assert buckets[b'inf'] == i + 1
            last = 0
            for boundary in boundaries:
                count = buckets.get(boundary, 0)
                assert last <= count <= i + 1
                # The client interval encloses the entire isolated execution.
                assert count >= sum(duration < boundary for duration in enclosing)
                last = count
            assert max(enclosing) < boundaries[-1], 'environment exceeded finite observation bound'
        before = diagnostic_pairs(c.execute('LATENCY', 'HISTOGRAM', 'script'))
        old_fields = diagnostic_pairs(before[b'script']) if b'script' in before else {}
        old_calls = old_fields.get(b'calls', 0)
        old_buckets = diagnostic_pairs(old_fields[b'histogram_usec']) if old_fields else {}
        load_intervals = [measured_script_load(c) for _ in range(3)]
        fields = diagnostic_pairs(diagnostic_pairs(c.execute('LATENCY', 'HISTOGRAM', 'script'))[b'script'])
        buckets = diagnostic_pairs(fields[b'histogram_usec'])
        assert fields[b'calls'] - old_calls == 3
        assert buckets[b'inf'] - old_buckets.get(b'inf', 0) == 3
        assert buckets.get(1, 0) - old_buckets.get(1, 0) < 3
        last = 0
        for boundary in boundaries:
            count = buckets.get(boundary, 0) - old_buckets.get(boundary, 0)
            assert last <= count <= 3
            assert count >= sum(duration < boundary for duration in load_intervals)
            last = count
        print('SCRIPT LOAD histogram deltas:',
              {boundary: buckets.get(boundary, 0) - old_buckets.get(boundary, 0)
               for boundary in boundaries}, flush=True)



def test_f20_t05():
    payload = b'output-' * (1024 * 1024)
    with Server() as srv, srv.client() as admin:
        defaults = output_limit_records(config_value(admin, 'client-output-buffer-limit'))
        assert defaults[b'normal'] == defaults[b'pubsub'] == defaults[b'slave'] == (0, 0, 0)
        assert admin.execute('SET', 'big', payload) == b'OK'
        for explicit in (False, True):
            if explicit:
                assert admin.execute('CONFIG', 'SET', 'client-output-buffer-limit', 'normal 0 0 0 pubsub 0 0 0') == b'OK'
            with srv.client() as normal, srv.client() as sub:
                subscription_ack(sub, 'SUBSCRIBE', b'backlog', 1)
                normal_id = normal.execute('CLIENT', 'ID')
                sub_id = sub.execute('CLIENT', 'ID')
                normal.send('GET', 'big')
                assert admin.execute('PUBLISH', 'backlog', payload) == 1
                pending_output(admin, normal_id, 1048576)
                pending_output(admin, sub_id, 1048576)
                assert normal.read_reply() == payload
                assert sub.read_reply() == [b'message', b'backlog', payload]
                assert normal.execute('PING') == b'PONG'
                assert sub.execute('PING') == b'PONG'
        for limited in ('normal', 'pubsub'):
            spec = f'{limited} 1048576 0 0 ' + ('pubsub' if limited == 'normal' else 'normal') + ' 0 0 0'
            assert admin.execute('CONFIG', 'SET', 'client-output-buffer-limit', spec) == b'OK'
            def frame_size(n):
                if limited == 'normal':
                    return n + len(str(n)) + 5
                return len(encode_command(b'message', b'backlog', b'x' * n))
            n = 1048576
            n -= frame_size(n) - 1048576
            assert frame_size(n) == 1048576
            for delta in (-1, 0):
                boundary = b'x' * (n + delta)
                assert frame_size(len(boundary)) == 1048576 + delta
                assert admin.execute('SET', 'boundary', boundary) == b'OK'
                with srv.client() as normal, srv.client() as sub:
                    normal_id = normal.execute('CLIENT', 'ID')
                    sub_id = sub.execute('CLIENT', 'ID')
                    subscription_ack(sub, 'SUBSCRIBE', b'backlog', 1)
                    normal.send('GET', 'boundary' if limited == 'normal' else 'big')
                    message = boundary if limited == 'pubsub' else payload
                    assert admin.execute('PUBLISH', 'backlog', message) == 1
                    affected, survivor = (normal, sub) if limited == 'normal' else (sub, normal)
                    if delta == 0:
                        client_gone(admin, normal_id if limited == 'normal' else sub_id)
                        drain_to_eof(affected)
                    else:
                        expected = boundary if limited == 'normal' else [b'message', b'backlog', boundary]
                        assert affected.read_reply() == expected
                        assert affected.execute('PING') == b'PONG'
                    expected = [b'message', b'backlog', payload] if limited == 'normal' else payload
                    assert survivor.read_reply() == expected
                    assert survivor.execute('PING') == b'PONG'


def test_f20_t06():
    payload = b's' * (12 * 1024 * 1024)
    with Server({'client-output-buffer-limit': 'pubsub 0 524288 4'}) as srv, srv.client() as admin, srv.client() as sub:
        sub.socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 65536)
        identity = sub.execute('CLIENT', 'ID')
        subscription_ack(sub, 'SUBSCRIBE', b'soft', 1)
        start = time.monotonic()
        for interval in range(2):
            assert admin.execute('PUBLISH', 'soft', payload) == 1
            pending_output(admin, identity, 524288)
            time.sleep(2.2)
            assert identity in client_records(admin)
            assert sub.read_reply(timeout=15) == [b'message', b'soft', payload]
            assert sub.execute('PING') == b'PONG'
            wait_until(lambda remaining: int(client_records(admin)[identity]['obuf']) == 0,
                       timeout=5, description='fully drained output')
            if interval == 0:
                # Make the second backlog start after the first timer would
                # have expired, while both individual backlogs stay short.
                time.sleep(3)
        assert time.monotonic() - start > 4
        assert admin.execute('PUBLISH', 'soft', payload) == 1
        pending_output(admin, identity, 524288)
        time.sleep(5.2)
        assert admin.execute('PUBLISH', 'soft', 'trigger') in (0, 1)
        client_gone(admin, identity)
        drain_to_eof(sub)


def test_f20_t07():
    with Server() as srv, srv.client() as c:
        assert c.execute('SET', 'maintain', b'live\x00value') == b'OK'
        assert c.execute('HSET', 'hash', 'f', 'v') == 1
        for operation in ('FLUSHMEMTABLE', 'COMPACT', 'FLUSHBLOCKCACHE'):
            assert c.execute(operation, timeout=120) == b'OK'
            assert c.execute('GET', 'maintain') == b'live\x00value'
            assert c.execute('HGET', 'hash', 'f') == b'v'
        for key in ('maintain', 'hash'):
            usage = c.execute('DISK', 'USAGE', key)
            assert isinstance(usage, int) and usage >= 0
        assert c.execute('DISK', 'USAGE', 'absent') is None
        c.send('SHUTDOWN')
        result = srv.process.wait(timeout=15)
        assert result.returncode == 0
        try:
            with socket.create_connection(srv.address, timeout=1):
                raise AssertionError('stopped instance still accepts connections')
        except ConnectionRefusedError:
            pass


def test_f20_t08():
    with Server() as srv, srv.client() as c, srv.client() as other:
        assert c.execute('SET', 'watched', 'initial') == b'OK'
        assert c.execute('WATCH', 'watched') == b'OK'
        assert other.execute('SET', 'watched', 'conflict') == b'OK'
        assert c.execute('MULTI') == b'OK'
        assert c.execute('SET', 'control', 'bad') == b'QUEUED'
        assert c.execute('EXEC') is None
        assert c.execute('WATCH', 'watched') == b'OK'
        assert c.execute('RESET') == b'RESET'
        assert other.execute('SET', 'watched', 'after-reset') == b'OK'
        assert c.execute('MULTI') == b'OK'
        assert c.execute('SET', 'fresh', 'applied') == b'QUEUED'
        assert c.execute('EXEC') == [b'OK']
        assert other.execute('GET', 'fresh') == b'applied'
        assert c.execute('MULTI') == b'OK'
        assert c.execute('SET', 'watched', 'discarded') == b'QUEUED'
        assert c.execute('RESET') == b'RESET'
        assert c.execute('GET', 'watched') == b'after-reset'
        subscription_ack(c, 'SUBSCRIBE', b'reset-channel', 1)
        subscription_ack(c, 'PSUBSCRIBE', b'reset-*', 2)
        assert c.execute('RESET') == b'RESET'
        assert other.execute('PUBLISH', 'reset-channel', 'unused') == 0
        subscription_quiet(c)
        assert c.execute('MONITOR') == b'OK'
        assert other.execute('SET', 'monitored', 'before') == b'OK'
        assert parse_monitor(c.read_reply()).argv == (b'SET', b'monitored', b'before')
        assert c.execute('RESET') == b'RESET'
        assert other.execute('SET', 'monitored', 'after') == b'OK'
        subscription_quiet(c)
        assert c.execute('GET', 'monitored') == b'after'
