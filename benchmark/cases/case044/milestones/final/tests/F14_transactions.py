# feature: F14
"""Transactions observed through independent RESP client connections."""
from F01_helpers import Server, error_code
from _helpers import Invocation, run_concurrently


def test_f14_t01():
    with Server() as s, s.client() as c, s.client() as observer:
        assert c.execute('MSET', 'left', 'old', 'right', 'old') == b'OK'
        assert c.execute('MULTI') == b'OK'
        commands = [('SET', 'own', b'\x00first\xff'), ('GET', 'own'),
                    ('APPEND', 'own', b'next'), ('GET', 'own')]
        for command in commands:
            assert c.execute(*command) == b'QUEUED'
        assert observer.execute('GET', 'own') is None
        assert c.execute('EXEC') == [b'OK', b'\x00first\xff', 11, b'\x00first\xffnext']
        assert observer.execute('GET', 'own') == b'\x00first\xffnext'

        # A single MGET is an atomic observation. Separate GETs could straddle
        # a legitimate commit and must not be treated as a torn snapshot.
        for round_number in range(3):
            before = str(round_number).encode()
            after = str(round_number + 1).encode()
            assert c.execute('MSET', 'left', before, 'right', before) == b'OK'
            assert c.execute('MULTI') == b'OK'
            for i in range(256):
                value = after if i == 255 else f'inflight-{i}'.encode()
                for key in ('left', 'right'):
                    assert c.execute('SET', key, value) == b'QUEUED'
            assert observer.execute('MGET', 'left', 'right') == [before, before]

            def observe():
                snapshots = [observer.execute('MGET', 'left', 'right') for _ in range(150)]
                assert all(row in ([before, before], [after, after]) for row in snapshots), snapshots
                return snapshots

            history = run_concurrently([
                Invocation('commit', (), lambda: c.execute('EXEC')),
                Invocation('snapshots', (), observe),
            ], timeout=15)
            assert history[0].result == [b'OK'] * 512
            assert observer.execute('MGET', 'left', 'right') == [after, after]


def test_f14_t02():
    with Server() as s, s.client() as c, s.client() as observer:
        for command in ('EXEC', 'DISCARD'):
            error_code(c.execute(command))
            assert c.execute('PING') == b'PONG'
        assert c.execute('SET', 'target', 'retained') == b'OK'
        assert c.execute('MULTI') == b'OK'
        assert c.execute('SET', 'target', 'lost') == b'QUEUED'
        assert c.execute('SET', 'new', 'lost') == b'QUEUED'
        assert c.execute('DISCARD') == b'OK'
        assert observer.execute('MGET', 'target', 'new') == [b'retained', None]
        assert c.execute('SET', 'ordinary', 'visible') == b'OK'
        assert observer.execute('GET', 'ordinary') == b'visible'
        assert c.execute('MULTI') == b'OK'
        error_code(c.execute('MULTI'))
        assert c.execute('DISCARD') == b'OK'
        assert c.execute('PING') == b'PONG'


def test_f14_t03():
    prohibited = [('WATCH', 'watched'), ('UNWATCH',),
                  ('SUBSCRIBE', 'channel'), ('UNSUBSCRIBE', 'channel'),
                  ('PSUBSCRIBE', 'pattern*'), ('PUNSUBSCRIBE', 'pattern*'),
                  ('SSUBSCRIBE', 'shard'), ('SUNSUBSCRIBE', 'shard'),
                  ('MONITOR',), ('SHUTDOWN',), ('WAIT', 1, 1),
                  ('FT.CREATE', 'idx', 'SCHEMA', 'tag', 'TAG'),
                  ('FT.DROPINDEX', 'idx'), ('READONLY',), ('READWRITE',)]
    with Server() as s, s.client() as c, s.client() as observer:
        assert c.execute('FT.CREATE', 'idx', 'SCHEMA', 'tag', 'TAG') == b'OK'
        for bad in [('NOT-A-COMMAND',), ('SET', 'missing-value'), *prohibited]:
            assert c.execute('MSET', 'first', 'kept', 'last', 'kept') == b'OK'
            assert c.execute('MULTI') == b'OK'
            assert c.execute('SET', 'first', 'changed') == b'QUEUED'
            error_code(c.execute(*bad))
            assert c.execute('SET', 'last', 'changed') == b'QUEUED'
            error_code(c.execute('EXEC'), b'EXECABORT')
            assert observer.execute('MGET', 'first', 'last') == [b'kept', b'kept']
            assert c.execute('PING') == b'PONG'
        assert c.execute('SET', 'wrongtype', 'string') == b'OK'
        assert c.execute('MULTI') == b'OK'
        for command in [('SET', 'first', 'committed'), ('LPUSH', 'wrongtype', 'x'),
                        ('SET', 'last', 'also-committed'), ('GET', 'first')]:
            assert c.execute(*command) == b'QUEUED'
        result = c.execute('EXEC')
        assert isinstance(result, list) and len(result) == 4, result
        assert result[0] == b'OK'
        error_code(result[1])
        assert result[2:] == [b'OK', b'committed']
        assert observer.execute('MGET', 'first', 'last', 'wrongtype') == [b'committed', b'also-committed', b'string']


def test_f14_t04():
    with Server() as s, s.client() as c, s.client() as writer:
        # Watch several keys, including one initially missing, and accumulate
        # registration across calls. Each watched position must guard execution.
        for key in ('a', 'b', 'missing'):
            assert writer.execute('DEL', 'missing') in (0, 1)
            assert writer.execute('MSET', 'a', 'old', 'b', 'old', 'target', 'kept') == b'OK'
            assert c.execute('WATCH', 'a', 'b') == b'OK'
            assert c.execute('WATCH', 'missing') == b'OK'
            assert c.execute('MULTI') == b'OK'
            assert c.execute('SET', 'target', 'forbidden') == b'QUEUED'
            assert writer.execute('SET', key, 'changed') == b'OK'
            assert c.execute('EXEC') is None  # RESP null: positive conflict carrier
            assert writer.execute('GET', 'target') == b'kept'
            assert c.execute('MULTI') == b'OK'
            assert c.execute('SET', 'target', 'after-conflict') == b'QUEUED'
            assert c.execute('EXEC') == [b'OK']
            assert writer.execute('GET', 'target') == b'after-conflict'

        for clearing in ('UNWATCH', 'EXEC', 'DISCARD'):
            assert c.execute('WATCH', 'a') == b'OK'
            if clearing == 'UNWATCH':
                assert writer.execute('SET', 'a', 'dirty') == b'OK'
                assert c.execute('UNWATCH') == b'OK'
            else:
                if clearing == 'DISCARD':
                    assert writer.execute('SET', 'a', 'dirty-before-discard') == b'OK'
                assert c.execute('MULTI') == b'OK'
                assert c.execute('SET', 'target', clearing) == b'QUEUED'
                assert c.execute(clearing) == ([b'OK'] if clearing == 'EXEC' else b'OK')
            assert writer.execute('SET', 'a', 'later') == b'OK'
            assert c.execute('MULTI') == b'OK'
            assert c.execute('SET', 'target', 'cleared-' + clearing) == b'QUEUED'
            assert c.execute('EXEC') == [b'OK']
            assert writer.execute('GET', 'target') == ('cleared-' + clearing).encode()
        assert c.execute('WATCH', 'a') == b'OK'
        assert writer.execute('SET', 'unwatched', 'changed') == b'OK'
        assert c.execute('MULTI') == b'OK'
        assert c.execute('SET', 'target', 'unrelated') == b'QUEUED'
        assert c.execute('EXEC') == [b'OK']
        assert writer.execute('GET', 'target') == b'unrelated'


def test_f14_t05():
    with Server() as s, s.client() as c:
        assert c.execute('MULTI') == b'OK'
        commands = [('BLPOP', 'empty', 0), ('BRPOP', 'empty', 0),
                    ('RPUSH', 'ready', 'payload'), ('BLPOP', 'ready', 0),
                    ('SET', 'after', 'executed'), ('GET', 'after')]
        for command in commands:
            assert c.execute(*command) == b'QUEUED'
        # Infinite blocking timeouts cannot finish without the transaction rule;
        # the I/O deadline bounds a broken implementation, not normal latency.
        assert c.execute('EXEC', timeout=5) == [None, None, 1, [b'ready', b'payload'], b'OK', b'executed']
        assert c.execute('GET', 'after') == b'executed'
        assert c.execute('LRANGE', 'ready', 0, -1) == []
