# feature: F07
import contextlib
import threading

from _helpers import Invocation, is_serializable, run_concurrently
from F01_helpers import Server, error_code
from F07_helpers import set_members, set_history_step


def test_f07_t01():
    with Server() as server, server.client() as c:
        assert c.execute('SCARD', 'absent') == 0
        assert c.execute('SMEMBERS', 'absent') == []
        assert c.execute('SISMEMBER', 'absent', b'x') == 0
        assert c.execute('SREM', 'absent', b'x') == 0
        members = {b'', b'\x00\xff\r\n', b'other'} | {f'keep:{i:03}'.encode() for i in range(145)}
        assert c.execute('SADD', 's', *members) == len(members)
        assert c.execute('SADD', 's', b'other', b'other') == 0
        assert c.execute('SCARD', 's') == len(members)
        assert set_members(c.execute('SMEMBERS', 's')) == members
        assert c.execute('SMISMEMBER', 's', b'', b'no', b'\x00\xff\r\n') == [1, 0, 1]
        assert c.execute('SISMEMBER', 's', b'other') == 1
        assert c.execute('SREM', 's', b'other', b'other', b'no') == 1
        members.remove(b'other')
        assert set_members(c.execute('SMEMBERS', 's')) == members
        assert c.execute('SCARD', 's') == len(members)
        for pattern, expected in [(b'keep:*', {x for x in members if x.startswith(b'keep:')}),
                                  (b'*', members), (b'absent:*', set())]:
            cursor, seen = b'0', set()
            for _ in range(2000):
                reply = c.execute('SSCAN', 's', cursor, 'MATCH', pattern, 'COUNT', 7)
                assert isinstance(reply, list) and len(reply) == 2, reply
                cursor, page = reply
                assert isinstance(cursor, bytes), reply
                assert isinstance(page, list) and all(isinstance(x, bytes) for x in page), reply
                assert set(page) <= expected
                seen.update(page)
                if cursor == b'0':
                    break
            else:
                raise AssertionError('SSCAN did not finish within bounded observation')
            assert seen == expected
        assert c.execute('SET', 'bad', 'preserved') == b'OK'
        error_code(c.execute('SADD', 'bad', 'x'))
        assert c.execute('GET', 'bad') == b'preserved'


def test_f07_t02():
    with Server() as server, server.client() as c:
        sources = [{b'a', b'b', b'c', b'\x00'}, {b'b', b'c', b'd'}, {b'a', b'c', b'e'}]
        for key, members in zip(('a', 'b', 'c'), sources):
            assert c.execute('SADD', key, *members) == len(members)
        for command, expected in [('SUNION', set.union(*sources)),
                                  ('SINTER', set.intersection(*sources)),
                                  ('SDIFF', sources[0].difference(*sources[1:]))]:
            assert set_members(c.execute(command, 'a', 'b', 'c')) == expected
            assert c.execute('SET', 'dst', 'stale') == b'OK'
            assert c.execute(command + 'STORE', 'dst', 'a', 'b', 'c') == len(expected)
            assert set_members(c.execute('SMEMBERS', 'dst')) == expected
            missing_expected = sources[0] if command in ('SUNION', 'SDIFF') else set()
            assert set_members(c.execute(command, 'a', 'missing')) == missing_expected
            assert c.execute(command + 'STORE', 'dst', 'missing') == 0
            assert c.execute('SMEMBERS', 'dst') == []
        for limit in (1, 2, 8):
            assert c.execute('SINTERCARD', 2, 'a', 'b', 'LIMIT', limit) == min(2, limit)
        assert c.execute('SINTERCARD', 3, 'a', 'b', 'c') == 1
        assert c.execute('SINTERCARD', 2, 'a', 'missing') == 0
        assert c.execute('SUNIONSTORE', 'a', 'a', 'b') == len(sources[0] | sources[1])
        assert set_members(c.execute('SMEMBERS', 'a')) == sources[0] | sources[1]


def test_f07_t03():
    with Server() as server, server.client() as c:
        assert c.execute('SADD', 'src', b'x', b'y') == 2
        assert c.execute('SADD', 'dst', b'y', b'z') == 2
        moved = c.execute('SMOVE', 'src', 'dst', b'x')
        assert type(moved) is int and moved == 1, moved
        assert set_members(c.execute('SMEMBERS', 'src')) == {b'y'}
        assert set_members(c.execute('SMEMBERS', 'dst')) == {b'x', b'y', b'z'}
        moved = c.execute('SMOVE', 'src', 'dst', b'absent')
        assert type(moved) is int and moved == 0, moved
        assert set_members(c.execute('SMEMBERS', 'src')) == {b'y'}
        assert set_members(c.execute('SMEMBERS', 'dst')) == {b'x', b'y', b'z'}
        assert c.execute('SET', 'bad', b'keep') == b'OK'
        error_code(c.execute('SMOVE', 'src', 'bad', b'y'))
        error_code(c.execute('SMOVE', 'bad', 'dst', b'y'))
        assert c.execute('GET', 'bad') == b'keep'
        assert set_members(c.execute('SMEMBERS', 'src')) == {b'y'}
        assert set_members(c.execute('SMEMBERS', 'dst')) == {b'x', b'y', b'z'}
        moved = c.execute('SMOVE', 'src', 'dst', b'y')
        assert type(moved) is int and moved in (0, 1), moved
        assert set_members(c.execute('SMEMBERS', 'dst')) == {b'x', b'y', b'z'}
        assert c.execute('SMEMBERS', 'src') == []
        with contextlib.ExitStack() as stack:
            clients = [stack.enter_context(server.client()) for _ in range(4)]
            for i in range(16):
                c.execute('DEL', 'A', 'B')
                token = f'member:{i}'.encode()
                assert c.execute('SADD', 'A', token, b'anchor') == 2
                assert c.execute('SADD', 'B', b'other') == 1
                commands = [('SMOVE', 'A', 'B', token), ('SMOVE', 'B', 'A', token),
                            ('SMEMBERS', 'A'), ('SMEMBERS', 'B')]
                gate = threading.Barrier(4)

                def invoke(client, command):
                    gate.wait(timeout=3)
                    result = client.execute(*command)
                    if command[0] == 'SMEMBERS':
                        return set_members(result)
                    assert type(result) is int and result in (0, 1), result
                    return result

                history = run_concurrently([Invocation(str(j), cmd,
                    lambda client=client, cmd=cmd: invoke(client, cmd))
                    for j, (client, cmd) in enumerate(zip(clients, commands))])
                assert max(r.invoked for r in history) < min(r.returned for r in history)
                for key in ('A', 'B'):
                    history += run_concurrently([Invocation(key, ('SMEMBERS', key),
                        lambda key=key: set_members(c.execute('SMEMBERS', key)))])
                assert is_serializable(history, {'A': {token, b'anchor'}, 'B': {b'other'}},
                                       set_history_step), history


def test_f07_t04():
    with Server() as server, server.client() as c:
        population = {b'', b'\x00\xff', b'a', b'b', b'c', b'd', b'e'}
        assert c.execute('SADD', 's', *population) == len(population)
        assert c.execute('SRANDMEMBER', 's') in population
        for count in (0, 3, 30):
            sample = set_members(c.execute('SRANDMEMBER', 's', count))
            assert len(sample) == min(count, len(population)) and sample <= population
        repeated = c.execute('SRANDMEMBER', 's', -25)
        assert isinstance(repeated, list) and len(repeated) == 25
        assert set(repeated) <= population
        assert set_members(c.execute('SMEMBERS', 's')) == population
        first = c.execute('SPOP', 's')
        assert first in population
        remaining = population - {first}
        assert set_members(c.execute('SMEMBERS', 's')) == remaining
        assert c.execute('SPOP', 's', 0) == []
        popped = set_members(c.execute('SPOP', 's', 2))
        assert len(popped) == 2 and popped <= remaining
        remaining -= popped
        assert set_members(c.execute('SMEMBERS', 's')) == remaining
        assert set_members(c.execute('SPOP', 's', 50)) == remaining
        assert c.execute('SCARD', 's') == 0
        assert c.execute('SPOP', 's') is None
        assert c.execute('SPOP', 's', 2) == []
        assert c.execute('SRANDMEMBER', 's') is None
        assert c.execute('SRANDMEMBER', 's', -3) == []


def test_f07_t05():
    with Server() as server, server.client() as c:
        values = [0, 2, 9, 42, 65537, 2**63 - 1, 2**63, 2**64 - 1]
        assert c.execute('SICARD', 'si') == 0
        assert c.execute('SIEXISTS', 'si', 0, 9) == [0, 0]
        assert c.execute('SIADD', 'si', *reversed(values)) == len(values)
        assert c.execute('SIADD', 'si', 0, 9) == 0
        assert c.execute('SICARD', 'si') == len(values)
        assert c.execute('SIEXISTS', 'si', 2**64 - 1, 8, 0, 2**63) == [1, 0, 1, 1]
        # Value-bounded traversal includes zero; ordinal traversal's default
        # zero cursor cannot expose it in the original (recorded in ledger).
        def read(command, *args):
            reply = c.execute(command, 'si', *args)
            assert isinstance(reply, list) and all(isinstance(x, bytes) for x in reply), reply
            return list(map(int, reply))
        assert read('SIRANGEBYVALUE', 0, 2**64 - 1) == values
        assert read('SIREVRANGEBYVALUE', 2**64 - 1, 0) == values[::-1]
        assert read('SIRANGEBYVALUE', '(9', '(9223372036854775808') == values[3:6]
        assert read('SIREVRANGEBYVALUE', '(9223372036854775808', '(9') == values[3:6][::-1]
        assert read('SIRANGEBYVALUE', 2, 2**64 - 1, 'LIMIT', 2, 3) == values[3:6]
        assert read('SIREVRANGEBYVALUE', 2**64 - 1, 2, 'LIMIT', 1, 2) == values[-3:-1][::-1]
        assert read('SIRANGE', 1, 3) == values[2:5]
        assert read('SIREVRANGE', 1, 3) == values[-4:-1][::-1]
        assert read('SIRANGE', 1, 2, 'CURSOR', 9) == values[4:6]
        assert read('SIREVRANGE', 1, 2, 'CURSOR', 2**63) == values[3:5][::-1]
        assert read('SIRANGE', 0, 4, 'CURSOR', 10) == values[3:7]
        for command in ('SIADD', 'SIREM', 'SIEXISTS'):
            for invalid in ('-1', '1.5', '18446744073709551616'):
                error_code(c.execute(command, 'si', invalid))
                assert read('SIRANGEBYVALUE', 0, 2**64 - 1) == values
        assert c.execute('SIREM', 'si', 9, 8, 2**64 - 1) == 2
        assert c.execute('SIREM', 'si', 9, 2**64 - 1) == 0
        assert c.execute('SICARD', 'si') == len(values) - 2
        assert read('SIRANGEBYVALUE', 0, 2**64 - 1) == [v for v in values if v not in (9, 2**64 - 1)]
