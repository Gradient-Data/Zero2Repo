# feature: F09
"""Stream storage, blocking delivery, and consumer-group acceptance tests."""
import time

from F01_helpers import Server, error_code
from F06_helpers import BlockingRequest
from F09_helpers import (assert_no_new_delivery, stream_id, stream_fields, stream_seed, group_read,
                         stream_pending)


def test_f09_t01():
    with Server() as server, server.client() as c:
        for i, invalid in enumerate(('0-0', '18446744073709551616-0',
                                     '1-18446744073709551616')):
            key = f'invalid-new-{i}'
            error_code(c.execute('XADD', key, invalid, 'f', 'bad'))
            assert c.execute('EXISTS', key) == 0
        large_time = 2**63 + 7
        assert c.execute('XADD', 'unsigned', f'{large_time}-0', 'f', 'v') == f'{large_time}-0'.encode()
        assert stream_id(c.execute('XADD', 'unsigned', '*', 'f', 'next')) == (large_time, 1)
        ordered = [b'0-1', b'0-9', b'0-10', b'2-0', b'10-0', b'10-12']
        for identifier in ordered:
            assert c.execute('XADD', 'explicit', identifier, 'f', identifier) == identifier
        assert [row[0] for row in c.execute('XRANGE', 'explicit', '-', '+')] == ordered
        before = c.execute('XRANGE', 'explicit', '-', '+')
        for invalid in ('0-0', '10-12', '9-99', '-1-0', 'abc',
                        '18446744073709551616-0', '11-18446744073709551616'):
            error_code(c.execute('XADD', 'explicit', invalid, 'f', 'bad'))
            assert c.execute('XRANGE', 'explicit', '-', '+') == before
        # Host and server share the Unix clock. Bracket the operation, not a
        # checkout-specific timestamp; no absolute performance promise is made.
        low = time.time_ns() // 1_000_000
        first = stream_id(c.execute('XADD', 'clock', '*', 'f', 'now'))
        high = time.time_ns() // 1_000_000
        assert low <= first[0] <= high and first[1] == 0
        second = stream_id(c.execute('XADD', 'clock', '*', 'f', 'later'))
        high2 = time.time_ns() // 1_000_000
        assert first < second and first[0] <= second[0] <= high2
        assert second[1] == (first[1] + 1 if second[0] == first[0] else 0)
        future = high2 + 86_400_000
        for key, seq, expected in [('future', 7, (future, 8)),
                                   ('rollover', 2**64 - 1, (future + 1, 0))]:
            assert c.execute('XADD', key, f'{future}-{seq}', 'f', 'old') == f'{future}-{seq}'.encode()
            assert stream_id(c.execute('XADD', key, '*', 'f', 'new')) == expected
        terminal = f'{2**64-2}-{2**64-1}'.encode()
        assert c.execute('XADD', 'terminal', terminal, 'f', 'last') == terminal
        error_code(c.execute('XADD', 'terminal', '*', 'f', 'overflow'))
        assert c.execute('XRANGE', 'terminal', '-', '+') == [[terminal, [b'f', b'last']]]


def test_f09_t02():
    with Server() as server, server.client() as c:
        assert c.execute('XADD', 'absent', 'NOMKSTREAM', '*', 'f', 'v') is None
        assert c.execute('EXISTS', 'absent') == 0
        fields = [b'z', b'\x00\xff', b'a', b'', b'z', b'repeated']
        assert c.execute('XADD', 's', '1-0', *fields) == b'1-0'
        entries = [[b'1-0', fields]]
        for identifier in (b'2-0', b'2-1', b'10-0', b'20-0'):
            assert c.execute('XADD', 's', 'NOMKSTREAM', identifier, 'f', identifier) == identifier
            entries.append([identifier, [b'f', identifier]])
        assert c.execute('XLEN', 's') == len(entries)
        assert c.execute('XRANGE', 's', '-', '+') == entries
        assert c.execute('XRANGE', 's', '2-0', '10-0') == entries[1:4]
        assert c.execute('XRANGE', 's', '(2-0', '(20-0', 'COUNT', 1) == entries[2:3]
        assert c.execute('XREVRANGE', 's', '+', '-') == entries[::-1]
        assert c.execute('XREVRANGE', 's', '(20-0', '(2-0', 'COUNT', 2) == entries[2:4][::-1]
        info = stream_fields(c.execute('XINFO', 'STREAM', 's'))
        assert info[b'length'] == 5
        assert info[b'first-entry'][0] == entries[0][0] and info[b'last-entry'] == entries[-1]
        assert info[b'last-generated-id'] == b'20-0'
        assert c.execute('XGROUP', 'CREATE', 's', 'g', '0') == b'OK'
        assert c.execute('XDEL', 's', '2-0', '99-0') == 1
        entries.pop(1)
        assert c.execute('XRANGE', 's', '-', '+') == entries
        assert c.execute('XTRIM', 's', 'MAXLEN', '=', 3) == 1
        entries = entries[-3:]
        assert c.execute('XRANGE', 's', '-', '+') == entries
        assert c.execute('XTRIM', 's', 'MINID', '=', '10-0') == 1
        assert c.execute('XRANGE', 's', '-', '+') == entries[1:]
        assert c.execute('XTRIM', 's', 'MAXLEN', '=', 0) == 2
        assert c.execute('XLEN', 's') == 0
        assert [stream_fields(x)[b'name'] for x in c.execute('XINFO', 'GROUPS', 's')] == [b'g']
        assert c.execute('XADD', 's', '21-0', 'f', 'after-trim') == b'21-0'
        assert c.execute('XDEL', 's', '21-0') == 1
        assert c.execute('XLEN', 's') == 0
        assert [stream_fields(x)[b'name'] for x in c.execute('XINFO', 'GROUPS', 's')] == [b'g']
        assert c.execute('SET', 'scalar', 'keep') == b'OK'
        for command, args in [('XADD', ('*', 'f', 'v')), ('XRANGE', ('-', '+')), ('XLEN', ())]:
            error_code(c.execute(command, 'scalar', *args))
            assert c.execute('GET', 'scalar') == b'keep'


def test_f09_t03():
    with Server() as server, server.client() as c:
        a = stream_seed(c, 'a', 4)
        b = stream_seed(c, 'b', 3)
        reply = c.execute('XREAD', 'COUNT', 2, 'STREAMS', 'a', 'b', '1-0', '2-0')
        assert dict(reply) == {b'a': a[1:3], b'b': b[2:]}
        assert c.execute('XREAD', 'STREAMS', 'a', 'b', '4-0', '3-0') is None
        with BlockingRequest(server, 'stream-timeout') as request:
            before = time.monotonic()
            request.client.send('XREAD', 'BLOCK', 350, 'STREAMS', 'a', '$')
            assert request.result() is None
            assert time.monotonic() - before >= 0.28
        with BlockingRequest(server, 'stream-wakeup') as request:
            request.start(c, 'XREAD', 'BLOCK', 0, 'COUNT', 1, 'STREAMS', 'a', 'b', '$', '$')
            request.pending()
            assert c.execute('XADD', 'b', '4-0', 'f', 'awake') == b'4-0'
            assert request.result() == [[b'b', [[b'4-0', [b'f', b'awake']]]]]
        assert c.execute('PING') == b'PONG'


def test_f09_t04():
    with Server() as server, server.client() as c:
        error_code(c.execute('XGROUP', 'CREATE', 's', 'g', '0'))
        assert c.execute('EXISTS', 's') == 0
        assert c.execute('XGROUP', 'CREATE', 's', 'g', '0', 'MKSTREAM') == b'OK'
        assert c.execute('TYPE', 's') == b'stream'
        assert c.execute('XLEN', 's') == 0
        error_code(c.execute('XGROUP', 'CREATE', 's', 'g', '0'), b'BUSYGROUP')
        error_code(c.execute('XGROUP', 'CREATECONSUMER', 's', 'absent', 'c'), b'NOGROUP')
        assert c.execute('XGROUP', 'CREATECONSUMER', 's', 'g', 'c') == 1
        assert c.execute('XGROUP', 'CREATECONSUMER', 's', 'g', 'c') == 0
        groups = {r[b'name']: r for r in map(stream_fields, c.execute('XINFO', 'GROUPS', 's'))}
        assert set(groups) == {b'g'}
        assert groups[b'g'][b'consumers'] == 1 and groups[b'g'][b'pending'] == 0
        consumers = list(map(stream_fields, c.execute('XINFO', 'CONSUMERS', 's', 'g')))
        assert len(consumers) == 1 and consumers[0][b'name'] == b'c'
        assert consumers[0][b'pending'] == 0
        assert isinstance(consumers[0][b'idle'], int) and consumers[0][b'idle'] >= 0
        assert c.execute('XGROUP', 'DELCONSUMER', 's', 'g', 'c') == 0
        assert c.execute('XINFO', 'CONSUMERS', 's', 'g') == []
        assert c.execute('XGROUP', 'DESTROY', 's', 'g') == 1
        assert c.execute('XGROUP', 'DESTROY', 's', 'g') == 0
        assert c.execute('XINFO', 'GROUPS', 's') == []
        error_code(c.execute('XGROUP', 'CREATECONSUMER', 's', 'g', 'c'), b'NOGROUP')


def test_f09_t05():
    with Server() as server, server.client() as c, server.client() as other:
        entries = stream_seed(c, count=4)
        assert c.execute('XGROUP', 'CREATE', 's', 'g', '0') == b'OK'
        # Two live requesters consume the same group position, not a broadcast.
        with BlockingRequest(server, 'group-waiter') as request:
            assert c.execute('XGROUP', 'CREATE', 's', 'live', '$') == b'OK'
            request.start(c, 'XREADGROUP', 'GROUP', 'live', 'waiting', 'BLOCK', 0,
                          'COUNT', 1, 'STREAMS', 's', '>')
            request.pending()
            assert c.execute('XADD', 's', '5-0', 'f', '5') == b'5-0'
            assert request.result() == [[b's', [[b'5-0', [b'f', b'5']]]]]
            assert_no_new_delivery(group_read(other, 'second', group='live'))
            assert stream_pending(c, group='live')[b'5-0'][0] == b'waiting'
            assert c.execute('XACK', 's', 'live', '5-0') == 1
        assert group_read(c, 'a', count=2) == [[b's', entries[:2]]]
        assert group_read(other, 'b', count=2) == [[b's', entries[2:]]]
        pending = stream_pending(c)
        assert {k: (v[0], v[2]) for k, v in pending.items()} == {
            row[0]: (b'a' if i < 2 else b'b', 1) for i, row in enumerate(entries)}
        # Keep overlapping IDs pending in another group: finite-bound
        # inspection must retain the requested group's own owners and counts.
        assert c.execute('XGROUP', 'CREATE', 's', 'isolated', '1-0') == b'OK'
        assert group_read(other, 'outsider', group='isolated', count=2) == [[b's', entries[1:3]]]
        assert {k: (v[0], v[2]) for k, v in stream_pending(c).items()} == {
            row[0]: (b'a' if i < 2 else b'b', 1) for i, row in enumerate(entries)}
        assert {k: (v[0], v[2]) for k, v in stream_pending(c, group='isolated').items()} == {
            row[0]: (b'outsider', 1) for row in entries[1:3]}
        assert c.execute('XACK', 's', 'isolated', '2-0', '3-0') == 2
        assert c.execute('XGROUP', 'DESTROY', 's', 'isolated') == 1
        summary = c.execute('XPENDING', 's', 'g')
        assert summary[:3] == [4, b'1-0', b'4-0']
        assert {owner: int(count) for owner, count in summary[3]} == {b'a': 2, b'b': 2}
        assert group_read(c, 'a', '0') == [[b's', entries[:2]]]
        assert {k: v[2] for k, v in stream_pending(c).items()} == {
            b'1-0': 2, b'2-0': 2, b'3-0': 1, b'4-0': 1}
        assert c.execute('XACK', 's', 'g', '1-0', '99-0') == 1
        assert c.execute('XACK', 's', 'g', '1-0') == 0
        assert set(stream_pending(c)) == {b'2-0', b'3-0', b'4-0'}
        assert group_read(c, 'untracked', noack=True) == [[b's', [[b'5-0', [b'f', b'5']]]]]
        assert c.execute('XACK', 's', 'g', '5-0') == 0
        assert set(stream_pending(c)) == {b'2-0', b'3-0', b'4-0'}
        assert_no_new_delivery(group_read(other, 'b'))
        assert c.execute('XACK', 's', 'g', '2-0', '3-0', '4-0') == 3
        assert stream_pending(c) == {}


def test_f09_t06():
    with Server() as server, server.client() as c:
        entries = stream_seed(c, count=5)
        assert c.execute('XGROUP', 'CREATE', 's', 'g', '0') == b'OK'
        assert group_read(c, 'original') == [[b's', entries]]
        assert c.execute('XCLAIM', 's', 'g', 'new', 86_400_000, '1-0') == []
        assert stream_pending(c)[b'1-0'][0] == b'original'
        time.sleep(0.12)
        assert c.execute('XCLAIM', 's', 'g', 'new', 40, '1-0') == entries[:1]
        assert c.execute('XCLAIM', 's', 'g', 'new', 0, '1-0') == entries[:1]
        assert stream_pending(c)[b'1-0'][0] == b'new'
        assert group_read(c, 'new', '0') == [[b's', entries[:1]]]
        assert group_read(c, 'original', '0') == [[b's', entries[1:]]]
        denied = c.execute('XAUTOCLAIM', 's', 'g', 'auto', 86_400_000, '0-0', 'COUNT', 10)
        assert isinstance(denied, list) and denied[1] == []
        assert {v[0] for v in stream_pending(c).values()} == {b'new', b'original'}
        assert c.execute('XDEL', 's', '3-0') == 1
        time.sleep(0.12)
        cursor, claimed, deleted = b'0-0', [], []
        for _ in range(20):
            reply = c.execute('XAUTOCLAIM', 's', 'g', 'auto', 40, cursor, 'COUNT', 1)
            assert isinstance(reply, list) and len(reply) == 3, reply
            cursor, page, removed = reply
            stream_id(cursor)
            claimed.extend(page)
            deleted.extend(removed)
            if cursor == b'0-0':
                break
        else:
            raise AssertionError('automatic claim continuation did not finish')
        assert claimed == entries[:2] + entries[3:]
        assert deleted == [b'3-0']
        pending = stream_pending(c)
        assert set(pending) == {b'1-0', b'2-0', b'4-0', b'5-0'}
        assert {v[0] for v in pending.values()} == {b'auto'}
        assert group_read(c, 'auto', '0') == [[b's', entries[:2] + entries[3:]]]
        assert c.execute('XACK', 's', 'g', '3-0') == 0
        assert c.execute('XACK', 's', 'g', *pending) == 4


def test_f09_t07():
    with Server() as server, server.client() as c:
        entries = stream_seed(c, count=4)
        assert c.execute('XGROUP', 'CREATE', 's', 'g', '2-0') == b'OK'
        assert c.execute('XGROUP', 'CREATE', 's', 'tail', '$') == b'OK'
        assert group_read(c, 'a', count=1) == [[b's', entries[2:3]]]
        assert group_read(c, 'b') == [[b's', entries[3:]]]
        assert_no_new_delivery(group_read(c, 'tail-reader', group='tail'))
        assert c.execute('XADD', 's', '5-0', 'f', '5') == b'5-0'
        fifth = [b'5-0', [b'f', b'5']]
        assert group_read(c, 'tail-reader', group='tail') == [[b's', [fifth]]]
        assert c.execute('XGROUP', 'DESTROY', 's', 'tail') == 1
        assert group_read(c, 'a', '0') == [[b's', entries[2:3]]]
        assert group_read(c, 'b', '0') == [[b's', entries[3:]]]
        assert c.execute('XGROUP', 'SETID', 's', 'g', '0-0') == b'OK'
        assert group_read(c, 'replay', count=2) == [[b's', entries[:2]]]
        assert c.execute('XGROUP', 'SETID', 's', 'g', '$') == b'OK'
        assert_no_new_delivery(group_read(c, 'replay'))
        assert c.execute('XADD', 's', '6-0', 'f', '6') == b'6-0'
        assert group_read(c, 'b') == [[b's', [[b'6-0', [b'f', b'6']]]]]
        assert c.execute('XGROUP', 'DELCONSUMER', 's', 'g', 'b') == 2
        assert c.execute('XACK', 's', 'g', '4-0', '6-0') == 0
        pending = stream_pending(c)
        assert {k: v[0] for k, v in pending.items()} == {b'1-0': b'replay', b'2-0': b'replay', b'3-0': b'a'}
        consumers = {r[b'name']: r[b'pending'] for r in map(stream_fields, c.execute('XINFO', 'CONSUMERS', 's', 'g'))}
        assert consumers == {b'a': 1, b'replay': 2}
        assert c.execute('XGROUP', 'DELCONSUMER', 's', 'g', 'b') == 0
        assert c.execute('XRANGE', 's', '-', '+') == entries + [fifth, [b'6-0', [b'f', b'6']]]
