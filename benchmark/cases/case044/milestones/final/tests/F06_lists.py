# feature: F06
"""Acceptance tests for ordered lists, atomic transfers and blocking queues."""
import contextlib
import time
import threading

from _helpers import Invocation, run_concurrently, is_serializable
from F01_helpers import Server, error_code
from F06_helpers import BlockingRequest, list_history_step


def test_f06_t01():
    with Server() as server, server.client() as c:
        model = []
        for command, values in [('RPUSH', [b'a', b'\x00\xff', b'']),
                                ('LPUSH', [b'b', b'c']), ('RPUSH', [b'a', b'd', b'a'])]:
            for value in values:
                model.insert(0, value) if command == 'LPUSH' else model.append(value)
            assert c.execute(command, 'q', *values) == len(model)
            assert c.execute('LRANGE', 'q', 0, -1) == model
            assert c.execute('LLEN', 'q') == len(model)
        for index in (0, 2, 4, -1, -3):
            assert c.execute('LINDEX', 'q', index) == model[index]
        for start, stop in [(1, 4), (-4, -2), (-100, 100), (5, 2), (100, 200)]:
            lo = max(0, start if start >= 0 else len(model) + start)
            hi = stop if stop >= 0 else len(model) + stop
            expected = model[lo:hi+1] if hi >= lo else []
            assert c.execute('LRANGE', 'q', start, stop) == expected
        assert c.execute('LSET', 'q', -2, b'replaced') == b'OK'
        model[-2] = b'replaced'
        for where, value in [('BEFORE', b'pre'), ('AFTER', b'post')]:
            index = model.index(b'a') + (where == 'AFTER')
            model.insert(index, value)
            assert c.execute('LINSERT', 'q', where, b'a', value) == len(model)
            assert c.execute('LRANGE', 'q', 0, -1) == model
        for count in (1, -1, 0):
            # Re-seed so direction can be distinguished by surviving neighbors.
            c.execute('DEL', 'rem')
            values = [b'x', b'a', b'x', b'b', b'x', b'c', b'x']
            assert c.execute('RPUSH', 'rem', *values) == len(values)
            indices = [i for i, v in enumerate(values) if v == b'x']
            chosen = indices[:count] if count > 0 else indices[count:] if count < 0 else indices
            expected = [v for i, v in enumerate(values) if i not in chosen]
            assert c.execute('LREM', 'rem', count, b'x') == len(chosen)
            assert c.execute('LRANGE', 'rem', 0, -1) == expected
        # Counted pop has an original-repository empty-element reply bug;
        # empty payloads remain covered by indexed and scalar-pop observations.
        assert c.execute('RPUSH', 'empty-payload', b'') == 1
        assert c.execute('LPOP', 'empty-payload') == b''
        empty_index = model.index(b'')
        assert c.execute('LSET', 'q', empty_index, b'filled') == b'OK'
        model[empty_index] = b'filled'
        assert c.execute('LTRIM', 'q', -7, -2) == b'OK'
        model = model[-7:-1]
        assert c.execute('LRANGE', 'q', 0, -1) == model
        assert c.execute('LTRIM', 'q', -100, 100) == b'OK'
        assert c.execute('LRANGE', 'q', 0, -1) == model
        assert c.execute('LPOP', 'q') == model.pop(0)
        assert c.execute('RPOP', 'q', 2) == [model.pop(), model.pop()]
        assert c.execute('LPOP', 'q', 100) == model
        assert c.execute('TYPE', 'q') == b'none'
        assert c.execute('RPUSH', 'q', b'a', b'b') == 2
        assert c.execute('RPOP', 'q', 100) == [b'b', b'a']
        assert c.execute('EXISTS', 'q') == 0
        assert c.execute('RPUSH', 'q', b'a') == 1
        assert c.execute('LTRIM', 'q', 4, 2) == b'OK'
        assert c.execute('TYPE', 'q') == b'none'
        assert c.execute('RPUSH', 'multi', b'1', b'2', b'3') == 3
        assert c.execute('LMPOP', 2, 'absent', 'multi', 'RIGHT', 'COUNT', 2) == [b'multi', [b'3', b'2']]
        assert c.execute('LMPOP', 1, 'multi', 'LEFT', 'COUNT', 9) == [b'multi', [b'1']]
        assert c.execute('TYPE', 'multi') == b'none'


def test_f06_t02():
    with Server() as server, server.client() as c:
        for command in ('LPUSHX', 'RPUSHX'):
            assert c.execute(command, 'missing', b'x', b'y') == 0
            assert c.execute('EXISTS', 'missing') == 0
        for command, args, expected in [('LLEN', (), 0), ('LRANGE', (0, -1), []),
                                        ('LINDEX', (0,), None), ('LPOP', (), None),
                                        ('RPOP', (2,), None), ('LINSERT', ('BEFORE', 'p', 'v'), 0)]:
            assert c.execute(command, 'missing', *args) == expected
        error_code(c.execute('LSET', 'missing', 0, 'v'))
        assert c.execute('TYPE', 'missing') == b'none'
        assert c.execute('RPUSH', 'q', b'p', b'z') == 2
        assert c.execute('LPUSHX', 'q', b'a', b'b') == 4
        assert c.execute('RPUSHX', 'q', b'c', b'd') == 6
        expected = [b'b', b'a', b'p', b'z', b'c', b'd']
        assert c.execute('LRANGE', 'q', 0, -1) == expected
        for index in (6, -7):
            assert c.execute('LINDEX', 'q', index) is None
            error_code(c.execute('LSET', 'q', index, 'v'))
            assert c.execute('LRANGE', 'q', 0, -1) == expected
        assert c.execute('LINSERT', 'q', 'AFTER', b'not-a-pivot', b'v') == -1
        assert c.execute('LRANGE', 'q', 0, -1) == expected
        assert c.execute('SET', 'scalar', b'original') == b'OK'
        for command, args in [('LPUSH', (b'v',)), ('RPOP', ()), ('LRANGE', (0, -1)),
                              ('LSET', (0, b'v')), ('LPOS', (b'v',))]:
            error_code(c.execute(command, 'scalar', *args))
            assert c.execute('GET', 'scalar') == b'original'


def test_f06_t03():
    with Server() as server, server.client() as c:
        values = [b'x', b'a', b'x', b'b', b'x', b'c', b'x', b'x']
        assert c.execute('RPUSH', 'q', *values) == len(values)
        assert c.execute('LPOS', 'q', b'x') == 0
        for rank, positions in [(1, [0, 2, 4, 6, 7]), (2, [2, 4, 6, 7]),
                                (-1, [7, 6, 4, 2, 0]), (-2, [6, 4, 2, 0])]:
            assert c.execute('LPOS', 'q', b'x', 'RANK', rank) == positions[0]
            for count in (1, 3, 0):
                assert c.execute('LPOS', 'q', b'x', 'RANK', rank, 'COUNT', count) == [str(p).encode() for p in (positions[:count] if count else positions)]
        assert c.execute('LPOS', 'q', b'x', 'COUNT', 0) == [b'0', b'2', b'4', b'6', b'7']
        for key, value in [('q', b'no-match'), ('missing', b'x')]:
            assert c.execute('LPOS', key, value) is None
            assert c.execute('LPOS', key, value, 'COUNT', 0) == []
        assert c.execute('LPOS', 'q', b'x', 'RANK', 8) is None
        error_code(c.execute('LPOS', 'q', b'x', 'RANK', 0))
        assert c.execute('LPOP', 'q') == b'x'
        assert c.execute('LPOS', 'q', b'x', 'COUNT', 0) == [b'1', b'3', b'5', b'6']


def test_f06_t04():
    with Server() as server, server.client() as c:
        for src_end, dst_end in [('LEFT', 'RIGHT'), ('RIGHT', 'LEFT'),
                                 ('LEFT', 'LEFT'), ('RIGHT', 'RIGHT')]:
            c.execute('DEL', 'src', 'dst')
            assert c.execute('RPUSH', 'src', b'a', b'\x00\xff', b'c') == 3
            assert c.execute('RPUSH', 'dst', b'd', b'e') == 2
            source, destination = [b'a', b'\x00\xff', b'c'], [b'd', b'e']
            value = source.pop(0 if src_end == 'LEFT' else -1)
            destination.insert(0, value) if dst_end == 'LEFT' else destination.append(value)
            assert c.execute('LMOVE', 'src', 'dst', src_end, dst_end) == value
            assert c.execute('LRANGE', 'src', 0, -1) == source
            assert c.execute('LRANGE', 'dst', 0, -1) == destination
            value = source.pop(0 if src_end == 'LEFT' else -1)
            source.insert(0, value) if dst_end == 'LEFT' else source.append(value)
            assert c.execute('LMOVE', 'src', 'src', src_end, dst_end) == value
            assert c.execute('LRANGE', 'src', 0, -1) == source
        assert c.execute('RPUSH', 'single', b'only') == 1
        assert c.execute('LMOVE', 'single', 'new-dst', 'RIGHT', 'LEFT') == b'only'
        assert c.execute('TYPE', 'single') == b'none'
        assert c.execute('LRANGE', 'new-dst', 0, -1) == [b'only']
        assert c.execute('SET', 'bad', b'keep') == b'OK'
        old = c.execute('LRANGE', 'src', 0, -1)
        error_code(c.execute('LMOVE', 'src', 'bad', 'LEFT', 'RIGHT'))
        assert c.execute('LRANGE', 'src', 0, -1) == old
        assert c.execute('GET', 'bad') == b'keep'
        assert c.execute('LMOVE', 'missing', 'dst', 'LEFT', 'LEFT') is None
        # Each LRANGE is one atomic observation, never a two-key snapshot.
        with contextlib.ExitStack() as stack:
            clients = [stack.enter_context(server.client()) for _ in range(4)]
            for round_number in range(12):
                c.execute('DEL', 'A', 'B')
                a = [f'{round_number}:{i}'.encode() for i in range(3)]
                assert c.execute('RPUSH', 'A', *a) == 3
                assert c.execute('RPUSH', 'B', b'other') == 1
                commands = [('LMOVE', 'A', 'B', 'LEFT', 'RIGHT'),
                            ('LMOVE', 'B', 'A', 'RIGHT', 'LEFT'),
                            ('LRANGE', 'A', 0, -1), ('LRANGE', 'B', 0, -1)]
                gate = threading.Barrier(4)

                def invoke(client, cmd):
                    gate.wait(timeout=3)
                    return client.execute(*cmd)

                history = run_concurrently([Invocation(str(i), cmd,
                    lambda client=client, cmd=cmd: invoke(client, cmd))
                    for i, (client, cmd) in enumerate(zip(clients, commands))])
                assert max(r.invoked for r in history) < min(r.returned for r in history)
                for key in ('A', 'B'):
                    history += run_concurrently([Invocation(key, ('LRANGE', key, 0, -1),
                        lambda key=key: c.execute('LRANGE', key, 0, -1))])
                assert is_serializable(history, {'A': a, 'B': [b'other']}, list_history_step), history


def test_f06_t05():
    with Server() as server, server.client() as c:
        for command, end in [('BLPOP', 'LEFT'), ('BRPOP', 'RIGHT')]:
            c.execute('DEL', 'first', 'second')
            assert c.execute('RPUSH', 'first', b'a', b'b') == 2
            assert c.execute('RPUSH', 'second', b'c', b'd') == 2
            assert c.execute(command, 'second', 'first', 1) == [b'second', b'c' if end == 'LEFT' else b'd']
            assert c.execute('LRANGE', 'first', 0, -1) == [b'a', b'b']
            with BlockingRequest(server, command) as request:
                request.start(c, command, 'empty-a', 'empty-b', 0 if command == 'BLPOP' else 3)
                request.pending()
                assert c.execute('RPUSH', 'empty-b', b'\x00\xff', b'z') == 2
                assert request.result() == [b'empty-b', b'\x00\xff' if end == 'LEFT' else b'z']
                assert c.execute('LRANGE', 'empty-b', 0, -1) == ([b'z'] if end == 'LEFT' else [b'\x00\xff'])
                c.execute('DEL', 'empty-b')
            with BlockingRequest(server, command + '-timeout') as request:
                before = time.monotonic()
                request.client.send(command, 'never', 1)
                assert request.result() is None
                assert time.monotonic() - before >= 0.8
        with BlockingRequest(server, 'move') as request:
            assert c.execute('RPUSH', 'target', b'existing') == 1
            request.start(c, 'BLMOVE', 'new-source', 'target', 'RIGHT', 'LEFT', 0)
            request.pending()
            assert c.execute('RPUSH', 'new-source', b'a', b'b') == 2
            assert request.result() == b'b'
            assert c.execute('LRANGE', 'new-source', 0, -1) == [b'a']
            assert c.execute('LRANGE', 'target', 0, -1) == [b'b', b'existing']
        with BlockingRequest(server, 'move-timeout') as request:
            before = time.monotonic()
            request.client.send('BLMOVE', 'never', 'target', 'LEFT', 'RIGHT', 1)
            assert request.result() is None
            assert time.monotonic() - before >= 0.8
            assert c.execute('LRANGE', 'target', 0, -1) == [b'b', b'existing']
        with BlockingRequest(server, 'multi') as request:
            request.start(c, 'BLMPOP', 0, 2, 'never', 'batch', 'RIGHT', 'COUNT', 3)
            request.pending()
            assert c.execute('RPUSH', 'batch', b'1', b'2') == 2
            assert request.result() == [b'batch', [b'2', b'1']]
            assert c.execute('TYPE', 'batch') == b'none'
        with BlockingRequest(server, 'multi-timeout') as request:
            before = time.monotonic()
            request.client.send('BLMPOP', 1, 1, 'never', 'LEFT', 'COUNT', 2)
            assert request.result() is None
            assert time.monotonic() - before >= 0.8
        assert c.execute('PING') == b'PONG'
