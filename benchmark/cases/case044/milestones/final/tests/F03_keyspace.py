# feature: F03
"""Acceptance observations for persistent keys and their public lifecycle."""
import time

from _helpers import wait_until, RespError
from F01_helpers import Server, error_code
from F02_helpers import authenticated_client, add_namespace
from F03_helpers import keyspace_cases, seed_case, read_case, poll_page


def test_f03_t01():
    with Server() as server:
        cases = keyspace_cases()
        deadline = time.time_ns() // 1_000_000 + 300_000
        with server.client() as c:
            assert c.execute('SET', 'permanent', 'without-deadline') == b'OK'
            assert c.execute('GET', 'permanent') == b'without-deadline'
            before = [seed_case(c, case) for case in cases]
            for case in cases:
                assert c.execute('PEXPIREAT', case[0], deadline) == 1
                assert c.execute('PEXPIRETIME', case[0]) == deadline
        server.restart()
        with server.client() as c:
            assert c.execute('GET', 'permanent') == b'without-deadline'
            assert c.execute('PEXPIRETIME', 'permanent') == -1
            for case, saved in zip(cases, before):
                assert c.execute('TYPE', case[0]) == case[1]
                assert read_case(c, case) == saved
                assert c.execute('PEXPIRETIME', case[0]) == deadline


def test_f03_t02():
    with Server() as server, server.client() as c:
        assert c.execute('TYPE', 'absent') == b'none'
        assert c.execute('EXISTS', 'absent') == 0
        assert c.execute('DEL', 'absent') == 0
        cases = keyspace_cases()
        for case in cases:
            seed_case(c, case)
        assert c.execute('EXISTS', *[case[0] for case in cases], 'absent') == len(cases)
        assert c.execute('MGET', 'string', 'hash', 'absent', 'list') == [b'a\x00\xffb', None, None, None]
        for case in cases[1:]:
            if case[1] == b'bitmap':
                continue  # GET deliberately supports the bitmap-to-string conversion.
            old = read_case(c, case)
            error_code(c.execute('GET', case[0]))
            assert read_case(c, case) == old
        for command in [('HSET', 'field', 'v'), ('LPUSH', 'v'), ('SADD', 'v'),
                        ('ZADD', 1, 'v'), ('XADD', '*', 'f', 'v'), ('JSON.SET', '$', '{}')]:
            error_code(c.execute(command[0], 'string', *command[1:]))
            assert c.execute('GET', 'string') == b'a\x00\xffb'
        assert c.execute('SET', 'hash', 'replacement') == b'OK'
        assert c.execute('TYPE', 'hash') == b'string'
        assert c.execute('GET', 'hash') == b'replacement'
        assert c.execute('DEL', *[case[0] for case in cases], 'absent') == len(cases)
        for case in cases:
            assert c.execute('TYPE', case[0]) == b'none'
        assert c.execute('EXISTS', *[case[0] for case in cases]) == 0
        assert c.execute('DEL', 'string') == 0


def test_f03_t03():
    with Server() as server, server.client() as c:
        for command in ('TTL', 'PTTL', 'EXPIRETIME', 'PEXPIRETIME'):
            assert c.execute(command, 'missing') == -2
        for command in ('EXPIRE', 'PEXPIRE', 'EXPIREAT', 'PEXPIREAT'):
            assert c.execute(command, 'missing', 100) == 0
        assert c.execute('PERSIST', 'missing') == 0
        assert c.execute('SET', 'clock', 'value') == b'OK'
        for command in ('TTL', 'PTTL', 'EXPIRETIME', 'PEXPIRETIME'):
            assert c.execute(command, 'clock') == -1
        assert c.execute('PERSIST', 'clock') == 0
        for command, amount, scale in [('EXPIRE', 60, 1000), ('PEXPIRE', 60_321, 1)]:
            start = time.time_ns() // 1_000_000
            assert c.execute(command, 'clock', amount) == 1
            end = time.time_ns() // 1_000_000
            deadline = c.execute('PEXPIRETIME', 'clock')
            assert start + amount * scale <= deadline <= end + amount * scale
            assert c.execute('GET', 'clock') == b'value'
        for command, absolute, scale in [
                ('EXPIREAT', int(time.time()) + 120, 1000),
                ('PEXPIREAT', time.time_ns() // 1_000_000 + 120_987, 1)]:
            assert c.execute(command, 'clock', absolute) == 1
            deadline = absolute * scale
            assert c.execute('PEXPIRETIME', 'clock') == deadline
            assert c.execute('EXPIRETIME', 'clock') == deadline // 1000
            for inspect, divisor in [('PTTL', 1), ('TTL', 1000)]:
                start = time.time_ns() // 1_000_000
                remaining = c.execute(inspect, 'clock')
                end = time.time_ns() // 1_000_000
                assert (deadline - end) // divisor <= remaining <= (deadline - start) // divisor
        assert c.execute('PERSIST', 'clock') == 1
        assert c.execute('GET', 'clock') == b'value'
        for inspect in ('TTL', 'PTTL', 'EXPIRETIME', 'PEXPIRETIME'):
            assert c.execute(inspect, 'clock') == -1
        for command in ('EXPIRE', 'PEXPIRE'):
            assert c.execute('SET', 'clock', 'value') == b'OK'
            assert c.execute(command, 'clock', 0) == 1
            wait_until(lambda remaining: c.execute('EXISTS', 'clock', timeout=remaining) == 0,
                       timeout=2, description='zero-duration deadline passed')
            assert c.execute('GET', 'clock') is None
            assert c.execute('TTL', 'clock') == -2
        for command, value in [('EXPIREAT', 1), ('PEXPIREAT', 1)]:
            assert c.execute('SET', 'clock', 'value') == b'OK'
            assert c.execute(command, 'clock', value) == 1
            assert c.execute('EXISTS', 'clock') == 0
        assert c.execute('SET', 'clock', 'value') == b'OK'
        assert c.execute('PEXPIRE', 'clock', 150) == 1
        wait_until(lambda remaining: c.execute('EXISTS', 'clock', timeout=remaining) == 0,
                   timeout=5, description='key deadline passed')
        assert c.execute('GET', 'clock') is None
        assert c.execute('PTTL', 'clock') == -2


def test_f03_t04():
    with Server() as server, server.client() as c:
        assert c.execute('SET', 'edge', 'kept') == b'OK'
        # Only positive representable results are promised, not overflow arithmetic.
        max_ms = (1 << 63) - 1
        for command, argument, expected in [
                ('PEXPIREAT', max_ms, max_ms),
                ('EXPIREAT', max_ms // 1000, max_ms // 1000 * 1000)]:
            assert c.execute(command, 'edge', argument) == 1
            assert c.execute('PEXPIRETIME', 'edge') == expected
            assert c.execute('GET', 'edge') == b'kept'
        for command, amount, scale in [('EXPIRE', max_ms // 1000 - 10_000_000_000, 1000),
                                        ('PEXPIRE', max_ms - 10_000_000_000_000, 1)]:
            start = time.time_ns() // 1_000_000
            assert c.execute(command, 'edge', amount) == 1
            end = time.time_ns() // 1_000_000
            assert start + amount * scale <= c.execute('PEXPIRETIME', 'edge') <= end + amount * scale
        saved = c.execute('PEXPIRETIME', 'edge')
        for command in ('EXPIRE', 'PEXPIRE', 'EXPIREAT', 'PEXPIREAT'):
            for argument in ('1.5', 'tomorrow', str(1 << 63)):
                error_code(c.execute(command, 'edge', argument))
                assert c.execute('GET', 'edge') == b'kept'
                assert c.execute('PEXPIRETIME', 'edge') == saved
        for command, duration in [('EXPIRE', -1), ('PEXPIRE', -1000)]:
            assert c.execute('SET', 'past', 'value') == b'OK'
            assert c.execute(command, 'past', duration) == 1
            assert c.execute('GET', 'past') is None
            assert c.execute('PTTL', 'past') == -2


def test_f03_t05():
    with Server() as server, server.client() as c:
        for case in keyspace_cases():
            src, dst = case[0] + b'-src', case[0] + b'-dst'
            original = seed_case(c, case, src)
            deadline = time.time_ns() // 1_000_000 + 180_000
            assert c.execute('PEXPIREAT', src, deadline) == 1
            assert c.execute('COPY', src, dst) == 1
            assert read_case(c, case, dst) == original
            assert c.execute('PEXPIRETIME', dst) == deadline
            # Replacing a whole value can detach an incorrectly shared object.
            # Mutate its contents in place, in both directions, before replacement.
            edits = {
                b'string': ('SETRANGE', 0, 'q'),
                b'hash': ('HSET', 'x', 'changed'),
                b'list': ('LPUSH', 'changed'),
                b'set': ('SREM', 'one'),
                b'zset': ('ZINCRBY', 5, 'one'),
                b'bitmap': ('SETBIT', 9, 0),
                b'sortedint': ('SIREM', 7),
                b'stream': ('XDEL', '1-0'),
                b'json': ('JSON.SET', '$.a', '[9]'),
                b'tdigest': ('TDIGEST.ADD', -9),
                b'ts': ('TS.ADD', 300, 9),
            }
            if case[0] in edits:
                for changing, untouched in ((src, dst), (dst, src)):
                    assert c.execute('COPY', src, dst, 'REPLACE') == 1
                    for key in (src, dst):
                        assert read_case(c, case, key) == original
                        assert c.execute('PEXPIRETIME', key) == deadline
                    command, *args = edits[case[0]]
                    reply = c.execute(command, changing, *args)
                    assert not isinstance(reply, RespError), reply
                    assert read_case(c, case, changing) != original
                    assert read_case(c, case, untouched) == original
                    assert c.execute('DEL', changing) == 1
                    seed_case(c, case, changing)
                    assert c.execute('PEXPIREAT', changing, deadline) == 1
            assert c.execute('SET', dst, 'collision') == b'OK'
            assert c.execute('COPY', src, dst) == 0
            assert c.execute('RENAMENX', src, dst) == 0
            assert c.execute('GET', dst) == b'collision'
            assert read_case(c, case, src) == original
            assert c.execute('PEXPIRETIME', src) == deadline
            assert c.execute('COPY', src, dst, 'REPLACE') == 1
            assert c.execute('SET', src, 'mutated') == b'OK'
            assert read_case(c, case, dst) == original
            assert c.execute('PEXPIRETIME', dst) == deadline
            assert c.execute('RENAME', dst, src) == b'OK'
            assert c.execute('TYPE', dst) == b'none'
            assert read_case(c, case, src) == original
            assert c.execute('PEXPIRETIME', src) == deadline
            for command, extra, expected in [('RENAME', [], b'OK'), ('RENAMENX', [], 0),
                                              ('COPY', [], 0), ('COPY', ['REPLACE'], 1)]:
                assert c.execute(command, src, src, *extra) == expected
                assert read_case(c, case, src) == original
                assert c.execute('PEXPIRETIME', src) == deadline
            assert c.execute('RENAMENX', src, dst) == 1
            assert c.execute('TYPE', src) == b'none'
            assert read_case(c, case, dst) == original
            assert c.execute('PEXPIRETIME', dst) == deadline
            # Change the copied destination while keeping the source alive, too.
            seed_case(c, case, src)
            assert c.execute('COPY', src, dst, 'REPLACE') == 1
            assert c.execute('SET', dst, 'independent') == b'OK'
            assert read_case(c, case, src) == original
        # FP-03.05 independence also applies to mutable sketches. Membership
        # positives and inserted counters avoid assuming individual negatives.
        import random
        rng = random.Random(305)
        from F11_helpers import population, summary_fields
        for changing, untouched in ((b'sketch-a', b'sketch-b'), (b'sketch-b', b'sketch-a')):
            witnessed = False
            for _ in range(8):
                assert c.execute('DEL', b'sketch-a', b'sketch-b') in (0, 1, 2)
                assert c.execute('BF.RESERVE', b'sketch-a', .001, 100) == b'OK'
                assert c.execute('COPY', b'sketch-a', b'sketch-b') == 1
                candidate = population(rng, 1)[0]
                if c.execute('BF.EXISTS', changing, candidate):
                    continue
                assert c.execute('BF.ADD', changing, candidate) == 1
                assert summary_fields(c, 'BF.INFO', changing)[b'Number of items inserted'] == 1
                assert summary_fields(c, 'BF.INFO', untouched)[b'Number of items inserted'] == 0
                witnessed = True
                break
            # A uniform probe's false-positive bound is .003; independent
            # populations give failure probability <= .003**8.
            assert witnessed
            assert c.execute('DEL', b'sketch-a', b'sketch-b') == 2
            assert c.execute('CF.ADD', b'sketch-a', b'occurrence') == 1
            assert c.execute('COPY', b'sketch-a', b'sketch-b') == 1
            assert c.execute('CF.ADD', changing, b'occurrence') == 1
            assert c.execute('CF.DEL', changing, b'occurrence') == 1
            assert c.execute('CF.EXISTS', changing, b'occurrence') == 1
            assert c.execute('CF.DEL', changing, b'occurrence') == 1
            assert c.execute('CF.EXISTS', untouched, b'occurrence') == 1
            witnessed = False
            for _ in range(8):
                assert c.execute('DEL', b'sketch-a', b'sketch-b') == 2
                values = population(rng, 2000)
                c.execute('PFADD', b'sketch-a', *values[:1000])
                assert c.execute('COPY', b'sketch-a', b'sketch-b') == 1
                before = c.execute('PFCOUNT', untouched)
                c.execute('PFADD', changing, *values[1000:])
                assert c.execute('PFCOUNT', untouched) == before
                witnessed |= c.execute('PFCOUNT', changing) != before
            # Both 1000/2000 populations have >=99% accurate estimates; their
            # 5% bands are disjoint. Union bound .02, eight populations <=.02**8.
            assert witnessed
        assert c.execute('SET', 'target', 'retained') == b'OK'
        for command in ('RENAME', 'RENAMENX', 'COPY'):
            error_code(c.execute(command, 'missing', 'target'))
            assert c.execute('GET', 'target') == b'retained'
            assert c.execute('EXISTS', 'missing') == 0


def test_f03_t06():
    with Server() as server, server.client() as c:
        assert c.execute('RANDOMKEY') == b''
        keys = {b'g:cat', b'g:car', b'g:cot', b'g:Cat', b'g:dog', b'g:c*t',
                b'g:c?t', b'g:c[t', b'g:\xff', b'other'}
        for key in keys:
            assert c.execute('SET', key, 'live') == b'OK'
        assert c.execute('SET', 'expired', 'gone') == b'OK'
        assert c.execute('PEXPIREAT', 'expired', 1) == 1
        # Explicit independent byte-glob outcomes, with no implementation matcher.
        patterns = [
            (b'*', keys), (b'g:c?t', {b'g:cat', b'g:cot', b'g:c*t', b'g:c?t', b'g:c[t'}),
            (b'g:c[a-o]t', {b'g:cat', b'g:cot'}), (b'g:c[ao]t', {b'g:cat', b'g:cot'}),
            (b'g:c[^a]t', {b'g:cot', b'g:c*t', b'g:c?t', b'g:c[t'}),
            (b'g:c\\*t', {b'g:c*t'}), (b'g:c\\?t', {b'g:c?t'}),
            (b'g:c\\[t', {b'g:c[t'}), (b'g:?', {b'g:\xff'}), (b'absent*', set())]
        for pattern, expected in patterns:
            assert set(c.execute('KEYS', pattern)) == expected
            seen, cursor = set(), b'0'
            for _ in range(1000):
                reply = c.execute('SCAN', cursor, 'MATCH', pattern, 'COUNT', 2)
                assert isinstance(reply, list) and len(reply) == 2, reply
                cursor, page = reply
                assert isinstance(cursor, bytes) and isinstance(page, list), reply
                assert set(page) <= expected
                seen.update(page)
                if cursor == b'0':
                    break
            else:
                raise AssertionError('SCAN did not complete within bounded observations')
            assert seen == expected
        for _ in range(20):
            assert c.execute('RANDOMKEY') in keys
        assert c.execute('FLUSHDB') == b'OK'
        assert c.execute('RANDOMKEY') == b''


def test_f03_t07():
    with Server({'requirepass': 'admin'}) as server, authenticated_client(server, 'admin') as admin:
        add_namespace(admin, 'alpha', 'alpha-token')
        add_namespace(admin, 'beta', 'beta-token')
        with authenticated_client(server, 'alpha-token') as a, authenticated_client(server, 'beta-token') as b:
            for client, value in [(admin, 'default'), (a, 'alpha'), (b, 'beta')]:
                assert client.execute('SET', 'same', value) == b'OK'
                assert client.execute('RPUSH', 'collection', value) == 1
            assert a.execute('FLUSHDB') == b'OK'
            assert a.execute('EXISTS', 'same', 'collection') == 0
            for client, value in [(admin, b'default'), (b, b'beta')]:
                assert client.execute('GET', 'same') == value
                assert client.execute('LRANGE', 'collection', 0, -1) == [value]
            assert admin.execute('FLUSHALL') == b'OK'
            for client in (admin, a, b):
                assert client.execute('EXISTS', 'same', 'collection') == 0
                assert client.execute('KEYS', '*') == []


def test_f03_t08():
    with Server() as server, server.client() as c:
        expected = [[b'SET', b'feed-' + str(i).encode(), b'value-' + str(i).encode()] for i in range(7)]
        expected += [[b'DEL', b'feed-1']]
        for command in expected:
            result = c.execute(command[0].swapcase(), *command[1:])
            assert result == (1 if command[0] == b'DEL' else b'OK')
        position, collected, pages = 0, [], 0
        for _ in range(30):
            latest, next_position, changes = poll_page(c, position, 2)
            if not changes:
                assert latest == next_position == position
                break
            assert position < next_position <= latest
            assert len(changes) <= 2
            assert all(namespace == b'default' for namespace, command in changes)
            collected.extend(command for namespace, command in changes)
            position = next_position
            pages += 1
        else:
            raise AssertionError('change feed did not reach its end')
        assert pages >= 2
        assert collected == expected
        latest2, next2, changes = poll_page(c, position, 1000)
        assert (latest2, next2, changes) == (position, position, [])
        assert c.execute('SET', 'after', 'new') == b'OK'
        latest2, next2, changes = poll_page(c, position, 1)
        assert changes == [(b'default', [b'SET', b'after', b'new'])]
        assert latest2 == next2 > position
        assert poll_page(c, next2, 1) == (next2, next2, [])
        for limit in (0, -1, 1001, '1.5', 'invalid'):
            error_code(c.execute('POLLUPDATES', next2, 'MAX', limit, 'FORMAT', 'RESP'))

    # Establish an actual lost continuation, not a position beyond the end.
    with Server({'rocksdb.wal_ttl_seconds': '0',
                 'rocksdb.wal_size_limit_mb': '0'}) as server, server.client() as c:
        assert c.execute('SET', 'feed-anchor', 'retained-data') == b'OK'
        _, cursor, changes = poll_page(c, 0, 1000)
        assert changes == [(b'default', [b'SET', b'feed-anchor', b'retained-data'])]
        assert poll_page(c, cursor, 1000)[1:] == (cursor, [])
        assert c.execute('SET', 'feed-gap', 'before-flush') == b'OK'
        _, end, changes = poll_page(c, cursor, 1000)
        assert changes == [(b'default', [b'SET', b'feed-gap', b'before-flush'])]
        assert end != cursor
        assert c.execute('FLUSHMEMTABLE', timeout=120) == b'OK'
        error_code(c.execute('POLLUPDATES', cursor, 'MAX', 1000, 'FORMAT', 'RESP'))
        assert c.execute('GET', 'feed-anchor') == b'retained-data'
        assert c.execute('GET', 'feed-gap') == b'before-flush'
        assert poll_page(c, end, 1000)[1:] == (end, [])
        assert c.execute('SET', 'feed-gap', 'after-flush') == b'OK'
        _, next_position, changes = poll_page(c, end, 1000)
        assert changes == [(b'default', [b'SET', b'feed-gap', b'after-flush'])]
        assert next_position != end


def test_f03_t09():
    with Server({'requirepass': 'admin'}) as server, authenticated_client(server, 'admin') as admin:
        add_namespace(admin, 'source', 'source-token')
        add_namespace(admin, 'destination', 'dest-token')
        with authenticated_client(server, 'source-token') as src, authenticated_client(server, 'dest-token') as dst:
            deadline = time.time_ns() // 1_000_000 + 180_000
            assert src.execute('RPUSH', 'move', 'one', 'two') == 2
            assert src.execute('PEXPIREAT', 'move', deadline) == 1
            assert src.execute('MOVEX', 'move', 'dest-token') == 1
            assert src.execute('TYPE', 'move') == b'none'
            assert dst.execute('LRANGE', 'move', 0, -1) == [b'one', b'two']
            assert dst.execute('PEXPIRETIME', 'move') == deadline
            assert src.execute('MOVEX', 'missing', 'dest-token') == 0
            assert dst.execute('EXISTS', 'missing') == 0
            assert src.execute('SET', 'move', 'source') == b'OK'
            assert src.execute('PEXPIREAT', 'move', deadline) == 1
            assert src.execute('MOVEX', 'move', 'dest-token') == 0
            assert src.execute('MOVEX', 'move', 'source-token') == 0
            error_code(src.execute('MOVEX', 'move', 'invalid-token'))
            assert src.execute('GET', 'move') == b'source'
            assert src.execute('PEXPIRETIME', 'move') == deadline
            assert dst.execute('LRANGE', 'move', 0, -1) == [b'one', b'two']
            assert dst.execute('PEXPIRETIME', 'move') == deadline
        with server.client() as unauth:
            error_code(unauth.execute('MOVEX', 'move', 'dest-token'), b'NOAUTH')
    with Server() as server, server.client() as c:
        assert c.execute('SET', 'move', 'retained') == b'OK'
        error_code(c.execute('MOVEX', 'move', 'invalid-token'))
        assert c.execute('GET', 'move') == b'retained'
