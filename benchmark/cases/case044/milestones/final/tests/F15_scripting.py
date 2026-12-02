# feature: F15
"""Lua and persistent function acceptance through real RESP connections."""
from F01_helpers import Server, config_value, error_code
from F12_helpers import ts_cluster
from F15_helpers import function_catalog, function_load, script_identity
from _helpers import Invocation, run_concurrently


def test_f15_t01():
    with Server() as s, s.client() as c, s.client() as observer:
        source = b'''local total = 0
for i = 1, tonumber(ARGV[1]) do total = total + i end
redis.call('SET', KEYS[1], ARGV[2])
redis.call('RPUSH', KEYS[2], ARGV[2], string.reverse(ARGV[2]))
return {total, redis.call('GET', KEYS[1]), redis.call('LRANGE', KEYS[2], 0, -1), true, false}'''
        for n, payload in [(7, b'a\x00b\xff'), (12, b'other')]:
            assert c.execute('DEL', 'items') in (0, 1)
            assert c.execute('EVAL', source, 2, 'value', 'items', n, payload) == [
                n * (n + 1) // 2, payload, [payload, payload[::-1]], 1, None]
            assert observer.execute('GET', 'value') == payload
            assert observer.execute('LRANGE', 'items', 0, -1) == [payload, payload[::-1]]
        assert c.execute('EVAL', 'return 6 * 9', 0) == 54
        assert c.execute('EVAL', 'return ARGV[1]', 0, 'scalar') == b'scalar'


def test_f15_t02():
    with Server({'workers': '4'}) as s, s.client() as c, s.client() as observer:
        assert config_value(c, 'lua-strict-key-accessing') == b'no'
        for explicit_disable in (False, True):
            if explicit_disable:
                assert c.execute('CONFIG', 'SET', 'lua-strict-key-accessing', 'no') == b'OK'
            assert c.execute('MSET', 'left', 'before', 'right', 'before') == b'OK'
            # Keys arrive as arguments: strictness is disabled, so isolation
            # must extend beyond the declared-key set.
            source = '''for i=1,1200 do
redis.call('SET', ARGV[1], 'during')
redis.call('SET', ARGV[2], 'during')
end
redis.call('SET', ARGV[1], ARGV[3])
redis.call('SET', ARGV[2], ARGV[3])
return redis.call('MGET', ARGV[1], ARGV[2])'''

            def competing():
                rows = []
                for _ in range(100):
                    rows.append(observer.execute('MGET', 'left', 'right'))
                    assert observer.execute('MSET', 'left', 'competitor', 'right', 'competitor') == b'OK'
                return rows

            history = run_concurrently([
                Invocation('script', (), lambda: c.execute('EVAL', source, 0, 'left', 'right', 'after')),
                Invocation('competitor', (), competing),
            ], timeout=20)
            assert max(row.invoked for row in history) < min(row.returned for row in history), history
            assert history[0].result == [b'after', b'after']
            allowed = [[value, value] for value in (b'before', b'competitor', b'after')]
            assert all(row in allowed for row in history[1].result), history[1].result
            assert observer.execute('MGET', 'left', 'right') in allowed[1:]


def test_f15_t03():
    with Server() as s, s.client() as c, s.client() as observer:
        sources = [b"return redis.call('INCRBY', KEYS[1], ARGV[1])", b"return {ARGV[1], string.upper(ARGV[2])}"]
        identities = [script_identity(source) for source in sources]
        unknown = script_identity(b'return 987654321')
        assert c.execute('SCRIPT', 'EXISTS', *identities, unknown) == [0, 0, 0]
        error_code(c.execute('EVALSHA', unknown, 0), b'NOSCRIPT')
        for source, identity in zip(sources, identities):
            assert c.execute('SCRIPT', 'LOAD', source).lower() == identity
        assert c.execute('SCRIPT', 'EXISTS', *identities, unknown) == [1, 1, 0]
        assert c.execute('EVALSHA', identities[0], 1, 'count', 17) == 17
        assert c.execute('EVALSHA', identities[0], 1, 'count', -4) == 13
        assert observer.execute('GET', 'count') == b'13'
        assert c.execute('EVALSHA', identities[1], 0, 'x', 'mixed') == [b'x', b'MIXED']
        error_code(c.execute('SCRIPT', 'LOAD', 'local = invalid'))
        assert c.execute('SCRIPT', 'EXISTS', *identities) == [1, 1]
        assert c.execute('SCRIPT', 'FLUSH') == b'OK'
        assert c.execute('SCRIPT', 'EXISTS', *identities) == [0, 0]
        for identity in identities:
            error_code(c.execute('EVALSHA', identity, 0), b'NOSCRIPT')
        assert c.execute('EVAL', sources[1], 0, 'again', 'valid') == [b'again', b'VALID']


def test_f15_t04():
    first = """#!lua name=primary
redis.register_function('store', function(keys,args)
redis.call('SET', keys[1], args[1]); return {keys[1],args[1]} end)
redis.register_function('old', function(keys,args) return tonumber(args[1])+3 end)"""
    second = """#!lua name=secondary
redis.register_function('reverse', function(keys,args) return string.reverse(args[1]) end)"""
    replacement = """#!lua name=primary
redis.register_function('new', function(keys,args) return tonumber(args[1])*7 end)"""
    with Server() as s:
        with s.client() as c:
            for code in (first, second):
                function_load(c, code)
            assert function_catalog(c) == (
                {b'primary', b'secondary'},
                {b'store': b'primary', b'old': b'primary', b'reverse': b'secondary'})
            assert c.execute('FCALL', 'store', 1, 'saved', 'payload') == [b'saved', b'payload']
            assert c.execute('GET', 'saved') == b'payload'
            assert c.execute('FCALL', 'old', 0, 8) == 11
            error_code(c.execute('FUNCTION', 'LOAD', replacement))
            assert c.execute('FCALL', 'old', 0, 4) == 7
        s.restart()
        with s.client() as c:
            assert c.execute('FCALL', 'store', 1, 'fresh', 'after-restart') == [b'fresh', b'after-restart']
            assert c.execute('GET', 'fresh') == b'after-restart'
            assert c.execute('FCALL', 'old', 0, 9) == 12
            assert c.execute('FCALL', 'reverse', 0, 'abcde') == b'edcba'
            function_load(c, replacement, replace=True)
            error_code(c.execute('FCALL', 'old', 0, 1))
            error_code(c.execute('FCALL', 'store', 1, 'saved', 'bad'))
            assert c.execute('FCALL', 'new', 0, 6) == 42
            assert function_catalog(c) == ({b'primary', b'secondary'},
                                           {b'new': b'primary', b'reverse': b'secondary'})
            assert c.execute('FUNCTION', 'DELETE', 'primary') == b'OK'
            error_code(c.execute('FCALL', 'new', 0, 2))
            assert c.execute('FCALL', 'reverse', 0, 'second') == b'dnoces'
            assert function_catalog(c) == ({b'secondary'}, {b'reverse': b'secondary'})
            assert c.execute('FUNCTION', 'FLUSH') == b'OK'
            assert function_catalog(c) == (set(), {})
            error_code(c.execute('FCALL', 'reverse', 0, 'missing'))
        s.restart()
        with s.client() as c:
            assert function_catalog(c) == (set(), {})
            error_code(c.execute('FCALL', 'new', 0, 2))


def test_f15_t05():
    read = b"return redis.call('GET', KEYS[1])"
    write = b"return redis.call('SET', KEYS[1], ARGV[1])"
    library = """#!lua name=policies
redis.register_function('read', function(keys,args) return redis.call('GET',keys[1]) end)
redis.register_function('write', function(keys,args) return redis.call('SET',keys[1],args[1]) end)
redis.register_function('readonly_write', function(keys,args) return redis.call('SET',keys[1],args[1]) end, {'no-writes'})
redis.register_function('readonly_read', function(keys,args) return redis.call('GET',keys[1]) end, {'no-writes'})"""
    with Server() as s, s.client() as c, s.client() as observer:
        assert c.execute('SET', 'target', 'original') == b'OK'
        function_load(c, library)
        for source in (read, write):
            assert c.execute('SCRIPT', 'LOAD', source).lower() == script_identity(source)
        for command, body in [('EVAL_RO', read), ('EVALSHA_RO', script_identity(read)),
                              ('FCALL_RO', 'read'), ('FCALL', 'readonly_read')]:
            assert c.execute(command, body, 1, 'target') == b'original'
        for command, body in [('EVAL_RO', write), ('EVALSHA_RO', script_identity(write)),
                              ('FCALL_RO', 'write'), ('FCALL', 'readonly_write')]:
            error_code(c.execute(command, body, 1, 'target', 'forbidden'))
            assert observer.execute('GET', 'target') == b'original'
        assert c.execute('EVAL', write, 1, 'target', 'script-write') == b'OK'
        assert observer.execute('GET', 'target') == b'script-write'
        assert c.execute('FCALL', 'write', 1, 'target', 'function-write') == b'OK'
        assert observer.execute('GET', 'target') == b'function-write'


def test_f15_t06():
    script = "return redis.call('SET', ARGV[1], ARGV[2])"
    library = """#!lua name=strictlib
redis.register_function('strictwrite', function(keys,args) return redis.call('SET',args[1],args[2]) end)
redis.register_function('failafter', function(keys,args)
redis.call('SET',keys[1],args[1]); error('runtime-failure') end)"""
    with Server() as s, s.client() as c, s.client() as observer:
        function_load(c, library)
        for command, body in [('EVAL', script), ('FCALL', 'strictwrite')]:
            # Identical request and initial state on either side of the policy change.
            for strict in ('no', 'yes'):
                assert c.execute('CONFIG', 'SET', 'lua-strict-key-accessing', strict) == b'OK'
                assert c.execute('MSET', 'declared', 'kept', 'outside', 'kept') == b'OK'
                reply = c.execute(command, body, 1, 'declared', 'outside', 'changed')
                if strict == 'yes':
                    error_code(reply)
                    assert observer.execute('MGET', 'declared', 'outside') == [b'kept', b'kept']
                else:
                    assert reply == b'OK'
                    assert observer.execute('MGET', 'declared', 'outside') == [b'kept', b'changed']
            assert c.execute(command, body, 1, 'outside', 'outside', 'admitted') == b'OK'
            assert observer.execute('GET', 'outside') == b'admitted'
        failing = "redis.call('SET',KEYS[1],ARGV[1]); error('runtime-failure')"
        for command, body in [('EVAL', failing), ('FCALL', 'failafter')]:
            assert c.execute('SET', 'prior', 'old') == b'OK'
            error_code(c.execute(command, body, 1, 'prior', 'completed'))
            assert observer.execute('GET', 'prior') == b'completed'
            assert c.execute('PING') == b'PONG'
        error_code(c.execute('EVAL', 'local x = nil; return x.missing', 0))


def test_f15_t07():
    with Server() as s, s.client() as c:
        assert c.execute('EVAL', 'return 23', 0) == 23
        for source in ["redis.register_function('x',function() return 1 end)",
                       '#!lua\nreturn 1', '#!lua name=$invalid\nreturn 1',
                       '#!lua name=invalid\nlocal = broken']:
            error_code(c.execute('FUNCTION', 'LOAD', source))
        error_code(c.execute('FCALL', 'not_registered', 0))
        error_code(c.execute('FCALL_RO', 'not_registered', 0))
        function_load(c, "#!lua name=sandbox\nredis.register_function('valid',function() return 31 end)")
        identity = c.execute('SCRIPT', 'LOAD', 'return 31').lower()
        assert identity == script_identity(b'return 31')
        for command, body in [('EVAL', 'return 31'), ('EVAL_RO', 'return 31'),
                              ('EVALSHA', identity), ('EVALSHA_RO', identity),
                              ('FCALL', 'valid'), ('FCALL_RO', 'valid')]:
            error_code(c.execute(command, body, -1))
            assert c.execute(command, body, 0) == 31
        prohibited = [
            ('EVAL', 'return 1', '0'), ('EVALSHA', identity.decode(), '0'),
            ('EVAL_RO', 'return 1', '0'), ('EVALSHA_RO', identity.decode(), '0'),
            ('FCALL', 'valid', '0'), ('FCALL_RO', 'valid', '0'),
            ('SUBSCRIBE', 'channel'), ('PSUBSCRIBE', '*'), ('SSUBSCRIBE', 'channel'),
            ('MONITOR',), ('REPLICAOF', 'NO', 'ONE'), ('SLAVEOF', 'NO', 'ONE'),
            ('BGSAVE',), ('FLUSHBACKUP',), ('COMPACT',), ('SHUTDOWN',),
            ('FT.CREATE', 'idx', 'SCHEMA', 'tag', 'TAG'), ('FT.DROPINDEX', 'idx'),
            ('WAIT', '1', '1'),
        ]
        assert c.execute('FT.CREATE', 'idx', 'SCHEMA', 'tag', 'TAG') == b'OK'
        for args in prohibited:
            # Arguments are fixed ASCII fixtures; quote each as a Lua literal.
            source = 'return redis.call(' + ','.join(repr(arg) for arg in args) + ')'
            error_code(c.execute('EVAL', source, 0))
            assert c.execute('PING') == b'PONG'
        for operation in ('BLPOP', 'BRPOP'):
            assert c.execute('EVAL', f"return redis.call('{operation}',KEYS[1],0)", 1, 'empty', timeout=5) is None
        assert c.execute('RPUSH', 'ready', 'item') == 1
        assert c.execute('EVAL', "return redis.call('BLPOP',KEYS[1],0)", 1, 'ready') == [b'ready', b'item']
    with Server({'cluster-enabled': 'yes'}) as s, s.client() as c:
        ts_cluster(c, s)
        assert c.execute('EVAL', 'return 47', 0) == 47
        for source in ["return redis.call('CLUSTER','RESET','HARD')",
                       "return redis.call('CLUSTERX','SETNODEID',ARGV[1])"]:
            error_code(c.execute('EVAL', source, 0, 'b' * 40))
            assert c.execute('PING') == b'PONG'
