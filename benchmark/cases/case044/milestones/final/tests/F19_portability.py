# feature: F19
import shutil
import time

from _helpers import parse_info, wait_until
from F01_helpers import Server, error_code
from F02_helpers import add_namespace, authenticated_client
from F03_helpers import seed_case, read_case
from F05_helpers import HFE_SETTINGS, field_seed, field_deadlines, hash_pairs, after_field_deadline
from F17_helpers import await_reply
from F19_helpers import (RedisTarget, exporter, portable_cases, restored_contents,
                         rdb_fixture, assert_rdb_contents, await_portable, backup_removed)


def test_f19_t01():
    with Server({'max-backup-to-keep': '1'}) as source, Server() as recovered:
        with source.client() as c:
            assert c.execute('SET', 'saved', 'before') == b'OK'
            assert c.execute('SET', 'deleted', 'retained') == b'OK'
            deadline = time.time_ns() // 1000000 + 180000
            assert c.execute('PEXPIREAT', 'saved', deadline) == 1
            start = int(time.time())
            assert c.execute('BGSAVE') == b'OK'
            def complete(remaining):
                info = parse_info(c.execute('INFO', 'persistence', timeout=remaining))
                assert info['bgsave_in_progress'] in ('0', '1'), info
                return info if info['bgsave_in_progress'] == '0' else False
            info = wait_until(complete, timeout=30, description='backup completion')
            assert info['last_bgsave_status'] == 'ok'
            saved_time = c.execute('LASTSAVE')
            assert start <= saved_time <= int(time.time())
            assert int(info['last_bgsave_time']) == saved_time
            assert c.execute('SET', 'saved', 'after') == b'OK'
            assert c.execute('DEL', 'deleted') == 1
            assert c.execute('SET', 'added', 'live-only') == b'OK'
            assert c.execute('PEXPIREAT', 'added', deadline + 60000) == 1
            assert recovered.process.stop().returncode == 0
            try:
                shutil.rmtree(recovered.root / 'db')
            except FileNotFoundError:
                pass  # Empty stores may allocate their database directory lazily.
            shutil.copytree(source.root / 'backup', recovered.root / 'db')
            recovered.process.start()
            recovered.ready()
            with recovered.client() as r:
                assert r.execute('GET', 'saved') == b'before'
                assert r.execute('PEXPIRETIME', 'saved') == deadline
                assert r.execute('GET', 'deleted') == b'retained'
                assert r.execute('EXISTS', 'added') == 0
            assert c.execute('FLUSHBACKUP') == b'OK'
            wait_until(lambda remaining: backup_removed(source.root / 'backup'), timeout=30,
                       description='opaque backup removal')
            assert c.execute('GET', 'saved') == b'after'
            assert c.execute('GET', 'added') == b'live-only'
            assert c.execute('PEXPIRETIME', 'added') == deadline + 60000
            assert c.execute('EXISTS', 'deleted') == 0


def test_f19_t02():
    with Server() as source, Server() as target:
        with source.client() as c, target.client() as r:
            assert c.execute('DUMP', 'absent') is None
            for case in portable_cases():
                expected = seed_case(c, case)
                payload = c.execute('DUMP', case[0])
                assert isinstance(payload, bytes) and payload
                assert c.execute('DEL', case[0]) == 1
                key = b'copy-' + case[0]
                assert r.execute('RESTORE', key, 0, payload) == b'OK'
                restored_contents(r, case, key, expected)
                assert r.execute('PTTL', key) == -1
                error_code(r.execute('RESTORE', b'bad-' + key, 0, payload[:-1]))
                assert r.execute('EXISTS', b'bad-' + key) == 0
                broken = payload[:-1] + bytes([payload[-1] ^ 0x80])
                error_code(r.execute('RESTORE', b'corrupt-' + key, 0, broken))
                assert r.execute('EXISTS', b'corrupt-' + key) == 0
            error_code(r.execute('RESTORE', 'bad', 0, b'not a serialized key'))
            assert r.execute('EXISTS', 'bad') == 0


def test_f19_t03():
    with Server() as server:
        with server.client() as c:
            assert c.execute('SET', 'source', 'payload') == b'OK'
            payload = c.execute('DUMP', 'source')
            assert c.execute('SET', 'collision', 'original') == b'OK'
            error_code(c.execute('RESTORE', 'collision', 1, payload, 'ABSTTL'))
            assert c.execute('GET', 'collision') == b'original'
            assert c.execute('RESTORE', 'collision', 0, payload, 'REPLACE') == b'OK'
            assert c.execute('GET', 'collision') == b'payload'
            assert c.execute('PTTL', 'collision') == -1
            before = time.time_ns() // 1000000
            assert c.execute('RESTORE', 'relative', 180000, payload) == b'OK'
            after = time.time_ns() // 1000000
            assert before + 180000 <= c.execute('PEXPIRETIME', 'relative') <= after + 180000
            deadline = after + 120000
            assert c.execute('RESTORE', 'absolute', deadline, payload, 'ABSTTL') == b'OK'
            assert c.execute('PEXPIRETIME', 'absolute') == deadline
            assert c.execute('GET', 'relative') == c.execute('GET', 'absolute') == b'payload'
            assert c.execute('RESTORE', 'past', 1, payload, 'ABSTTL') == b'OK'
            assert c.execute('EXISTS', 'past') == 0
            assert c.execute('RESTORE', 'collision', 1, payload, 'ABSTTL', 'REPLACE') == b'OK'
            assert c.execute('EXISTS', 'collision') == 0
            error_code(c.execute('RESTORE', 'negative', -1, payload))
            assert c.execute('EXISTS', 'negative') == 0
            assert c.execute('RESTORE', 'short', 150, payload) == b'OK'
            assert c.execute('GET', 'short') == b'payload'
            await_reply(c, ('EXISTS', 'short'), 0)


def test_f19_t04():
    with Server() as server:
        with server.client() as c:
            for version in range(1, 11):
                prefix = f'v{version}-'.encode()
                other = prefix + b'other-'
                path = server.workspace.file(f'input-{version}.rdb', rdb_fixture(version, [(0, prefix), (7, other)]))
                assert c.execute('RDB', 'LOAD', str(path)) == b'OK'
                assert_rdb_contents(c, prefix)
                assert c.execute('EXISTS', other + b'string') == 0
                assert c.execute('RDB', 'LOAD', str(path), 'DB', 7) == b'OK'
                assert_rdb_contents(c, other)
                if version == 9:
                    # Same valid records; only the enabled integrity trailer changes.
                    data = path.read_bytes()
                    damaged = data[:-1] + bytes([data[-1] ^ 1])
                    assert int.from_bytes(damaged[-8:], 'little') != 0
                    bad_crc = server.workspace.file('checksum.rdb', damaged)
                    error_code(c.execute('RDB', 'LOAD', str(bad_crc), 'NX'))
                    # Whole-file import does not promise rollback of earlier records.
                    assert_rdb_contents(c, prefix)
                assert c.execute('SET', prefix + b'string', 'preserved') == b'OK'
                assert c.execute('DEL', prefix + b'list') == 1
                assert c.execute('RDB', 'LOAD', str(path), 'NX') == b'OK'
                assert c.execute('GET', prefix + b'string') == b'preserved'
                assert c.execute('LRANGE', prefix + b'list', 0, -1) == [b'first', b'second', b'first']
            path = server.workspace.file('max-db.rdb', rdb_fixture(10, [(4294967295, b'max-')]))
            assert c.execute('RDB', 'LOAD', str(path), 'DB', 4294967295) == b'OK'
            assert_rdb_contents(c, b'max-')
            for db in (-1, 4294967296, 'bad'):
                error_code(c.execute('RDB', 'LOAD', str(path), 'DB', db))
            for name, data in [('bad', b'not an RDB'), ('version', b'REDIS0011\xff' + bytes(8)),
                               ('old-version', b'REDIS0000\xff'),
                               ('truncated', b'REDIS0010\x00\x05abc'),
                               ('type', b'REDIS0010\x07')]:
                invalid = server.workspace.file(name + '.rdb', data)
                error_code(c.execute('RDB', 'LOAD', str(invalid)))
            error_code(c.execute('RDB', 'LOAD', str(server.root / 'missing.rdb')))
            assert c.execute('PING') == b'PONG'


def test_f19_t05():
    with Server({'requirepass': 'admin'}) as source, RedisTarget() as target:
        with authenticated_client(source, 'admin') as admin:
            add_namespace(admin, 'selected', 'token')
            assert admin.execute('SET', 'excluded', 'private') == b'OK'
        with authenticated_client(source, 'token') as c, target.client() as r:
            cases = portable_cases()
            expected = [seed_case(c, case) for case in cases]
            assert c.execute('SET', 'deadline', b'timed\x00\xff') == b'OK'
            deadline = time.time_ns() // 1000000 + 180321
            assert c.execute('PEXPIREAT', 'deadline', deadline) == 1
            with exporter(source, target, 'selected'):
                await_reply(r, ('GET', 'deadline'), b'timed\x00\xff')
                for case, value in zip(cases, expected):
                    key = case[0]
                    if key == b'sortedint':
                        await_reply(r, ('ZRANGE', key, 0, -1, 'WITHSCORES'), [b'7', b'7', b'42', b'42'])
                    elif key == b'bitmap':
                        await_reply(r, ('BITCOUNT', key), 2)
                        assert r.execute('GETBIT', key, 9) == r.execute('GETBIT', key, 23) == 1
                    else:
                        await_portable(r, case, value)
                assert r.execute('PEXPIRETIME', 'deadline') == deadline // 1000 * 1000
                assert r.execute('EXISTS', 'excluded') == 0
                assert r.execute('DBSIZE') == len(cases) + 1


def test_f19_t06():
    with Server(HFE_SETTINGS) as source, RedisTarget() as target:
        with source.client() as c, target.client() as r:
            assert c.execute('RPUSH', 'order', 'a', 'b') == 2
            assert c.execute('SET', 'deleted', 'old') == b'OK'
            deadline = field_seed(c, 'fields', 'live', 'retained')
            assert c.execute('HSET', 'fields', 'expired', 'gone', 'persistent', 'plain') == 2
            expired = field_seed(c, 'fields', 'expired', 'gone', lifetime_ms=200)
            after_field_deadline(expired)
            process = exporter(source, target)
            with process:
                await_reply(r, ('LRANGE', 'order', 0, -1), [b'a', b'b'])
                await_reply(r, ('GET', 'deleted'), b'old')
                await_reply(r, ('HGET', 'fields', 'live'), b'retained')
                assert hash_pairs(r.execute('HGETALL', 'fields')) == {b'live': b'retained', b'persistent': b'plain'}
                assert field_deadlines(r, 'fields', 'live') == [deadline]
                assert c.execute('SET', 'changed', b'new\x00\xff') == b'OK'
                assert c.execute('SADD', 'live-set', b'm\x00\xff') == 1
                assert c.execute('ZADD', 'live-zset', -3, b'z\x00\xff') == 1
                assert c.execute('SETBIT', 'live-bitmap', 501, 1) == 0
                await_reply(r, ('GET', 'changed'), b'new\x00\xff')
                await_reply(r, ('SMEMBERS', 'live-set'), [b'm\x00\xff'])
                await_reply(r, ('ZRANGE', 'live-zset', 0, -1, 'WITHSCORES'), [b'z\x00\xff', b'-3'])
                await_reply(r, ('GETBIT', 'live-bitmap', 501), 1)
                assert c.execute('RPUSH', 'order', 'c') == 3
                await_reply(r, ('LRANGE', 'order', 0, -1), [b'a', b'b', b'c'])
                assert process.stop().returncode == 0
                assert c.execute('DEL', 'deleted') == 1
                assert c.execute('LPOP', 'order') == b'a'
                assert c.execute('LPUSH', 'order', 'head') == 3
                assert c.execute('RPUSH', 'order', 'tail') == 4
                next_deadline = field_seed(c, 'fields', 'new', 'incremental')
                elapsed = field_seed(c, 'fields', 'transient', 'gone', lifetime_ms=200)
                after_field_deadline(elapsed)
                assert c.execute('HPEXPIREAT', 'fields', 1, 'FIELDS', 1, 'live') == [2]
                process.start()
                await_reply(r, ('LRANGE', 'order', 0, -1), [b'head', b'b', b'c', b'tail'])
                await_reply(r, ('EXISTS', 'deleted'), 0)
                await_reply(r, ('HGET', 'fields', 'new'), b'incremental')
                assert hash_pairs(r.execute('HGETALL', 'fields')) == {b'new': b'incremental', b'persistent': b'plain'}
                assert field_deadlines(r, 'fields', 'new') == [next_deadline]
                assert c.execute('RPUSH', 'order', 'barrier') == 5
                await_reply(r, ('LRANGE', 'order', 0, -1), [b'head', b'b', b'c', b'tail', b'barrier'])
