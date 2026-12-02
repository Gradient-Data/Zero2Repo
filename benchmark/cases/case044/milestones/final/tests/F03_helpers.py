# feature: F03
"""Public keyspace fixtures and direct RESP result readers."""
from _helpers import RespError, parse_json


def keyspace_cases():
    # Each tuple is (key/type, writes without key, read without key, normalizer).
    return [
        (b'string', b'string', [('SET', b'a\x00\xffb')], ('GET',), bytes),
        (b'hash', b'hash', [('HSET', 'x', 'one', 'y', 'two')], ('HGETALL',),
         lambda v: dict(zip(v[::2], v[1::2]))),
        (b'list', b'list', [('RPUSH', 'one', 'two')], ('LRANGE', 0, -1), list),
        (b'set', b'set', [('SADD', 'one', 'two')], ('SMEMBERS',), set),
        (b'zset', b'zset', [('ZADD', 1, 'one', 3, 'two')], ('ZRANGE', 0, -1, 'WITHSCORES'),
         lambda v: [(member, float(score)) for member, score in zip(v[::2], v[1::2])]),
        (b'bitmap', b'bitmap', [('SETBIT', 9, 1), ('SETBIT', 23, 1)], ('GET',), bytes),
        (b'sortedint', b'sortedint', [('SIADD', 7, 42)], ('SIRANGE', 0, 10), lambda v: list(map(int, v))),
        (b'stream', b'stream', [('XADD', '1-0', 'f', 'one'), ('XADD', '2-0', 'f', 'two')],
         ('XRANGE', '-', '+'), list),
        (b'bloom', b'MBbloom--', [('BF.ADD', 'one'), ('BF.ADD', 'two')], ('BF.MEXISTS', 'one', 'two'), list),
        (b'json', b'ReJSON-RL', [('JSON.SET', '$', '{"a":[1,2],"b":"three"}')], ('JSON.GET',), parse_json),
        (b'hll', b'hyperloglog', [('PFADD', 'one', 'two', 'three')], ('PFCOUNT',), int),
        (b'tdigest', b'TDIS-TYPE', [('TDIGEST.CREATE',), ('TDIGEST.ADD', 3, 7)], ('TDIGEST.MIN',), float),
        (b'ts', b'timeseries', [('TS.CREATE',), ('TS.ADD', 100, 3), ('TS.ADD', 200, 7)],
         ('TS.RANGE', '-', '+'), lambda v: [(int(t), float(n)) for t, n in v]),
        (b'cf', b'MBbloomCF', [('CF.ADD', 'one'), ('CF.ADD', 'two')], ('CF.MEXISTS', 'one', 'two'), list),
    ]


def seed_case(client, case, key=None):
    name, kind, writes, read, normalize = case
    key = name if key is None else key
    for command, *args in writes:
        reply = client.execute(command, key, *args)
        assert not isinstance(reply, RespError), reply
    assert client.execute('TYPE', key) == kind
    contents = read_case(client, case, key)
    expected = {
        b'string': b'a\x00\xffb', b'hash': {b'x': b'one', b'y': b'two'},
        b'list': [b'one', b'two'], b'set': {b'one', b'two'},
        b'zset': [(b'one', 1.0), (b'two', 3.0)], b'bitmap': b'\x00\x40\x01',
        b'sortedint': [7, 42],
        b'stream': [[b'1-0', [b'f', b'one']], [b'2-0', [b'f', b'two']]],
        b'bloom': [1, 1], b'json': {'a': [1, 2], 'b': 'three'},
        b'tdigest': (3.0, 7.0, 2), b'ts': [(100, 3.0), (200, 7.0)], b'cf': [1, 1],
    }
    if name == b'hll':
        # Persistence compares the actual estimate before and after restart.
        assert contents > 0
    else:
        assert contents == expected[name], (name, contents)
    return contents


def read_case(client, case, key=None, *, timeout=None):
    name, kind, writes, read, normalize = case
    key = name if key is None else key
    if name == b'tdigest':
        # Exact extrema and count describe both original observations; a
        # retained minimum alone cannot establish preservation of the summary.
        from F05_helpers import hash_pairs
        results = [client.execute('TDIGEST.' + op, key, timeout=timeout)
                   for op in ('MIN', 'MAX', 'INFO')]
        assert all(not isinstance(reply, RespError) for reply in results), results
        count = hash_pairs(results[2])[b'Observations']
        assert isinstance(count, int), count
        return float(results[0]), float(results[1]), count
    reply = client.execute(read[0], key, *read[1:], timeout=timeout)
    assert not isinstance(reply, RespError), reply
    if name == b'bitmap':
        assert isinstance(reply, bytes), reply
        assert client.execute('BITCOUNT', key, timeout=timeout) == sum(byte.bit_count() for byte in reply)
    return normalize(reply)


def poll_page(client, position, limit):
    frame = client.execute('POLLUPDATES', position, 'MAX', limit, 'FORMAT', 'RESP')
    assert isinstance(frame, list) and len(frame) % 2 == 0, frame
    fields = dict(zip(frame[::2], frame[1::2]))
    assert set(fields) == {b'latest_sequence', b'next_sequence', b'updates'}, fields
    assert isinstance(fields[b'latest_sequence'], int), fields
    assert isinstance(fields[b'next_sequence'], int), fields
    groups = fields[b'updates']
    assert isinstance(groups, list) and len(groups) % 2 == 0, groups
    commands = []
    for namespace, updates in zip(groups[::2], groups[1::2]):
        assert isinstance(namespace, bytes) and isinstance(updates, list), groups
        for command in updates:
            assert isinstance(command, list) and all(isinstance(arg, bytes) for arg in command), command
            commands.append((namespace, command))
    return fields[b'latest_sequence'], fields[b'next_sequence'], commands
