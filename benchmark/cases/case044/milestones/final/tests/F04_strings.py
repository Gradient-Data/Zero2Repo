# feature: F04
"""String, arithmetic, bitmap and subsequence acceptance through RESP commands."""
import time
from contextlib import ExitStack

from _helpers import Invocation, run_concurrently, is_serializable, wait_until
from F01_helpers import Server, error_code
from F04_helpers import (string_seed, string_state, timed_string_call,
                         lcs_length, is_subsequence, string_history_step, bitmap_seed)


def test_f04_t01():
    with Server() as s, s.client() as c:
        for value in (b'', b'\x00\xff\r\n\xc3\xa9', b'123'):
            string_seed(c, 'a')
            assert c.execute('SET', 'a', value) == b'OK'
            string_state(c, 'a', value, -1)
        assert c.execute('LPUSH', 'list', 'member') == 1
        string_seed(c, 'a')
        assert c.execute('MSET', 'a', b'\xff\x00', 'empty', b'') == b'OK'
        string_state(c, 'a', b'\xff\x00', -1)
        assert c.execute('MGET', 'empty', 'missing', 'a', 'list', 'a') == [b'', None, b'\xff\x00', None, b'\xff\x00']
        assert c.execute('SET', 'list', 'replaced') == b'OK'
        assert c.execute('TYPE', 'list') == b'string'
        assert c.execute('GET', 'list') == b'replaced'


def test_f04_t02():
    with Server() as s, s.client() as c:
        d = string_seed(c, 'a')
        assert c.execute('SET', 'a', 'new', 'NX', 'EX', 99) is None
        string_state(c, 'a', b'old', d)
        assert c.execute('SET', 'missing', 'new', 'XX') is None
        string_state(c, 'missing', None, -2)
        assert c.execute('SET', 'missing', 'created', 'NX') == b'OK'
        assert c.execute('SET', 'a', 'new', 'XX', 'KEEPTTL') == b'OK'
        string_state(c, 'a', b'new', d)
        assert c.execute('MSETNX', 'b', 'B', 'a', 'A') == 0
        assert c.execute('MGET', 'a', 'b') == [b'new', None]
        assert c.execute('MSETNX', 'b', 'B', 'z', 'Z') == 1
        assert c.execute('MGET', 'b', 'z') == [b'B', b'Z']
        assert c.execute('GETSET', 'a', 'replacement') == b'new'
        string_state(c, 'a', b'replacement', -1)
        assert c.execute('GETSET', 'fresh', 'first') is None
        assert c.execute('GETDEL', 'fresh') == b'first'
        assert c.execute('GETDEL', 'fresh') is None
        string_state(c, 'fresh', None, -2)
        with ExitStack() as stack:
            clients = [stack.enter_context(s.client()) for _ in range(4)]
            overlap = False
            for n in range(20):
                c.execute('DEL', 'x', 'y')
                commands = [('MSETNX', b'x', b'A', b'y', b'A'),
                            ('MSETNX', b'x', b'B', b'y', b'B'),
                            ('MGET', b'x', b'y')]
                h = run_concurrently([Invocation(str(i), cmd, lambda cl=cl, cmd=cmd: cl.execute(*cmd))
                                      for i, (cl, cmd) in enumerate(zip(clients, commands))])
                overlap |= max(r.invoked for r in h) < min(r.returned for r in h)
                assert is_serializable(h, {}, string_history_step)
                assert c.execute('MGET', 'x', 'y') in ([b'A', b'A'], [b'B', b'B'])
                c.execute('SET', 'x', 'start')
                commands = [('GETSET', b'x', b'one'), ('GETSET', b'x', b'two'), ('GETDEL', b'x')]
                h = run_concurrently([Invocation(str(i), cmd, lambda cl=cl, cmd=cmd: cl.execute(*cmd))
                                      for i, (cl, cmd) in enumerate(zip(clients, commands))])
                h += run_concurrently([Invocation('final', ('MGET', b'x'), lambda: c.execute('MGET', 'x'))])
                assert is_serializable(h, {b'x': b'start'}, string_history_step)
            assert overlap, 'No overlapping client invocations were observed'


def test_f04_t03():
    with Server() as s, s.client() as c:
        data = b'\xc3\xa9\x00\xffabc'
        d = string_seed(c, 'a', data)
        assert c.execute('APPEND', 'a', b'\x80!') == 9
        data += b'\x80!'
        assert c.execute('STRLEN', 'a') == len(data)
        for start, end, expected in [(0, 0, data[:1]), (2, 5, data[2:6]), (-3, -1, data[-3:]),
                                     (-100, 100, data), (5, 2, b''), (100, 200, b'')]:
            actual = c.execute('GETRANGE', 'a', start, end)
            assert actual == expected if expected else actual in (None, b'')
        assert c.execute('SETRANGE', 'a', 12, b'XY') == 14
        data += b'\x00' * 3 + b'XY'
        string_state(c, 'a', data, d)
        assert c.execute('SETRANGE', 'a', 1, b'XY') == 14
        data = data[:1] + b'XY' + data[3:]
        string_state(c, 'a', data, d)
        error_code(c.execute('SETRANGE', 'a', -1, 'bad'))
        string_state(c, 'a', data, d)
        assert c.execute('STRLEN', 'missing') == 0
        assert c.execute('GETRANGE', 'missing', 0, -1) in (None, b'')
        assert c.execute('APPEND', 'missing', b'\xff') == 1
        assert c.execute('GET', 'missing') == b'\xff'
        assert c.execute('SETRANGE', 'new', 3, b'X') == 4
        assert c.execute('GET', 'new') == b'\x00\x00\x00X'


def test_f04_t04():
    with Server() as s, s.client() as c:
        d = string_seed(c, 'n', b'10')
        for cmd, args, expected in [('INCR', (), 11), ('DECR', (), 10), ('INCRBY', (17,), 27), ('DECRBY', (40,), -13)]:
            assert c.execute(cmd, 'n', *args) == expected
            assert int(c.execute('GET', 'n')) == expected
            assert c.execute('PEXPIRETIME', 'n') == d
        for cmd, args, expected in [('INCR', (), 1), ('DECR', (), -1), ('INCRBY', (7,), 7), ('DECRBY', (8,), -8)]:
            c.execute('DEL', 'zero')
            assert c.execute(cmd, 'zero', *args) == expected
        for value, cmd, amount in [(b'9223372036854775807', 'INCRBY', 1),
                                    (b'-9223372036854775808', 'DECRBY', 1), (b'no-number', 'INCRBY', 1)]:
            d = string_seed(c, 'n', value)
            error_code(c.execute(cmd, 'n', amount))
            string_state(c, 'n', value, d)
        d = string_seed(c, 'f', b'1.25')
        assert float(c.execute('INCRBYFLOAT', 'f', '0.5')) == 1.75
        assert float(c.execute('GET', 'f')) == 1.75
        assert c.execute('PEXPIRETIME', 'f') == d
        assert float(c.execute('INCRBYFLOAT', 'floatzero', '-2.5')) == -2.5
        for value, increment in [(b'abc', '1'), (b'1', 'inf'), (b'1', 'nan'), (b'1e308', '1e308')]:
            d = string_seed(c, 'f', value)
            error_code(c.execute('INCRBYFLOAT', 'f', increment))
            string_state(c, 'f', value, d)


def test_f04_t05():
    with Server() as s, s.client() as c:
        assert c.execute('CAS', 'a', 'old', 'new') == -1
        assert c.execute('CAD', 'a', 'old') == -1
        d = string_seed(c, 'a')
        for cmd, args in [('CAS', ('wrong', 'new')), ('CAD', ('wrong',))]:
            assert c.execute(cmd, 'a', *args) == 0
            string_state(c, 'a', b'old', d)
        assert timed_string_call(c, 'CAS', ('a', 'old', 'new'), 'a', 'PX', 60000) == 1
        assert c.execute('GET', 'a') == b'new'
        assert c.execute('CAD', 'a', 'new') == 1
        string_state(c, 'a', None, -2)
        for option in ('IFEQ', 'IFNE'):
            for present, equal in [(True, True), (True, False), (False, False)]:
                c.execute('DEL', 'a')
                d = string_seed(c, 'a') if present else -2
                expected = b'old' if equal else b'other'
                ok = (present and equal) if option == 'IFEQ' else not equal
                assert c.execute('SET', 'a', 'new', option, expected, 'PX', 60000) == (b'OK' if ok else None)
                if ok:
                    assert c.execute('GET', 'a') == b'new'
                else:
                    string_state(c, 'a', b'old' if present else None, d)
                c.execute('DEL', 'a')
                d = string_seed(c, 'a') if present else -2
                ok = present and (equal if option == 'IFEQ' else not equal)
                assert c.execute('DELEX', 'a', option, expected) == int(ok)
                string_state(c, 'a', None if ok or not present else b'old', -2 if ok or not present else d)


def test_f04_t06():
    with Server() as s, s.client() as c:
        assert c.execute('DIGEST', 'absent') is None
        c.execute('MSET', 'a', b'\x00same\xff', 'b', b'\x00same\xff', 'different', b'other')
        identity = c.execute('DIGEST', 'a')
        assert isinstance(identity, bytes)
        assert c.execute('DIGEST', 'b') == identity == c.execute('DIGEST', 'a')
        candidate = c.execute('DIGEST', 'different')
        assert isinstance(candidate, bytes) and candidate != identity
        assert c.execute('SET', 'a', b'other') == b'OK'
        assert c.execute('DIGEST', 'a') == candidate
        assert c.execute('DEL', 'a') == 1
        assert c.execute('DIGEST', 'a') is None
        assert c.execute('SET', 'a', b'\x00same\xff') == b'OK'
        assert c.execute('DIGEST', 'a') == identity
        for option in ('IFDEQ', 'IFDNE'):
            for comparison in (identity, candidate):
                equal = comparison == identity
                ok = equal if option == 'IFDEQ' else not equal
                d = string_seed(c, 'a', b'\x00same\xff')
                assert c.execute('SET', 'a', 'new', option, comparison, 'KEEPTTL') == (b'OK' if ok else None)
                string_state(c, 'a', b'new' if ok else b'\x00same\xff', d)
                d = string_seed(c, 'a', b'\x00same\xff')
                assert c.execute('DELEX', 'a', option, comparison) == int(ok)
                string_state(c, 'a', None if ok else b'\x00same\xff', -2 if ok else d)
            c.execute('DEL', 'a')
            ok = option == 'IFDNE'
            assert c.execute('SET', 'a', 'created', option, identity) == (b'OK' if ok else None)
            string_state(c, 'a', b'created' if ok else None, -1 if ok else -2)
            c.execute('DEL', 'a')
            assert c.execute('DELEX', 'a', option, identity) == 0


def test_f04_t07():
    with Server() as s, s.client() as c:
        assert c.execute('GETBIT', 'missing', 91) == 0
        assert c.execute('GETBIT', 'missing', 4294967295) == 0
        assert c.execute('SETBIT', 'bits', 0, 1) == 0
        assert c.execute('SETBIT', 'bits', 9, 1) == 0
        assert c.execute('SETBIT', 'bits', 0, 0) == 1
        assert c.execute('GET', 'bits') == b'\x00\x40'
        assert c.execute('GETBIT', 'bits', 9) == 1
        assert c.execute('GETBIT', 'bits', 10) == 0
        bitmap_seed(c, 'a', b'\x81\xf0\x08')
        assert c.execute('BITCOUNT', 'a') == 7
        assert c.execute('BITCOUNT', 'a', 1, 1) == 4
        assert c.execute('BITCOUNT', 'a', 7, 12, 'BIT') == 5
        assert c.execute('BITPOS', 'a', 1) == 0
        assert c.execute('BITPOS', 'a', 0) == 1
        assert c.execute('BITPOS', 'a', 1, 2, 2) == 20
        bitmap_seed(c, 'b', b'\x0f')
        for op, expected in [('AND', b'\x01\x00\x00'), ('OR', b'\x8f\xf0\x08'),
                             ('XOR', b'\x8e\xf0\x08')]:
            assert c.execute('BITOP', op, 'out', 'a', 'b') == 3
            assert c.execute('GET', 'out') == expected
        assert c.execute('BITOP', 'AND', 'out', 'a', 'missing') == 3
        assert c.execute('GET', 'out') == b'\x00\x00\x00'
        assert c.execute('BITOP', 'OR', 'out', 'a', 'missing') == 3
        assert c.execute('GET', 'out') == b'\x81\xf0\x08'
        assert c.execute('BITOP', 'NOT', 'out', 'a') == 3
        assert c.execute('GET', 'out') == b'\x7e\x0f\xf7'
        for cmd in [('GETBIT', 'bits', -1), ('GETBIT', 'bits', 4294967296),
                    ('SETBIT', 'bits', -1, 1), ('SETBIT', 'bits', 4294967296, 1),
                    ('SETBIT', 'bits', 1, 2), ('SETBIT', 'bits', 'bad', 1)]:
            error_code(c.execute(*cmd))
            assert c.execute('GET', 'bits') == b'\x00\x40'


def test_f04_t08():
    with Server() as s, s.client() as c:
        assert c.execute('BITFIELD', 'a', 'GET', 'u8', 16) == [0]
        assert c.execute('SET', 'a', b'') == b'OK'
        assert c.execute('BITFIELD', 'a', 'SET', 'u4', 0, 15, 'SET', 'i4', 4, -2) == [0, 0]
        assert c.execute('GET', 'a') == b'\xfe'
        assert c.execute('BITFIELD_RO', 'a', 'GET', 'u4', 0, 'GET', 'i4', 4) == [15, -2]
        assert c.execute('BITFIELD', 'a', 'INCRBY', 'u4', 0, 1) == [0]
        assert c.execute('GET', 'a') == b'\x0e'
        assert c.execute('BITFIELD', 'a', 'OVERFLOW', 'SAT', 'INCRBY', 'i4', 4, -20) == [-8]
        assert c.execute('GET', 'a') == b'\x08'
        assert c.execute('BITFIELD', 'a', 'OVERFLOW', 'FAIL', 'INCRBY', 'i4', 4, -1) == [None]
        assert c.execute('GET', 'a') == b'\x08'
        assert c.execute('BITFIELD', 'a', 'OVERFLOW', 'SAT', 'INCRBY', 'u4', 0, 100) == [15]
        assert c.execute('BITFIELD', 'a', 'SET', 'u8', 24, 129) == [0]
        assert c.execute('GET', 'a') == b'\xf8\x00\x00\x81'
        for kind, value in [('i1', -1), ('i64', 9223372036854775807), ('u63', 9223372036854775807)]:
            c.execute('DEL', 'wide')
            assert c.execute('BITFIELD', 'wide', 'SET', kind, 0, value, 'GET', kind, 0) == [0, value]
        for args in [('SET', 'u8', 0, 0), ('INCRBY', 'u8', 0, 1)]:
            error_code(c.execute('BITFIELD_RO', 'a', *args))
            assert c.execute('GET', 'a') == b'\xf8\x00\x00\x81'
        for kind in ('u64', 'i65', 'u0', 'i0'):
            error_code(c.execute('BITFIELD', 'a', 'GET', kind, 0))
        # An unaligned field spans three bytes. Derive the expected bytes from
        # bit positions, independently of the product's field reader.
        data = b'\xa5\x37\xc9\x6b'
        offset, width = 5, 13
        shift = len(data)*8 - offset - width
        mask = (1 << width) - 1
        raw = (int.from_bytes(data, 'big') >> shift) & mask
        old = raw - (1 << width) if raw & (1 << (width-1)) else raw
        assert c.execute('SET', 'unaligned', data) == b'OK'
        assert c.execute('BITFIELD_RO', 'unaligned', 'GET', 'i13', offset) == [old]
        for operation, operand, expected in [('SET', -31, -31), ('INCRBY', 19, -12)]:
            assert c.execute('BITFIELD', 'unaligned', operation, 'i13', offset, operand) == [old if operation == 'SET' else expected]
            bits = (int.from_bytes(data, 'big') & ~(mask << shift)) | ((expected & mask) << shift)
            data = bits.to_bytes(len(data), 'big')
            assert c.execute('GET', 'unaligned') == data
            assert c.execute('BITFIELD_RO', 'unaligned', 'GET', 'i13', offset) == [expected]
            old = expected


def test_f04_t09():
    with Server() as s, s.client() as c:
        for a, b in [(b'ABCBDAB', b'BDCABA'), (b'abXXcdYYYef', b'abZZcdQQQef'),
                     (b'\x00\xffa', b'\xff\x00a'), (b'', b'abc'),
                     (b'abcdeXf', b'abcdeYf')]:
            c.execute('MSET', 'a', a, 'b', b)
            length = lcs_length(a, b)
            result = c.execute('LCS', 'a', 'b')
            assert isinstance(result, bytes) and len(result) == length
            assert is_subsequence(result, a) and is_subsequence(result, b)
            assert c.execute('LCS', 'a', 'b', 'LEN') == length
            for minimum in (0, 1, 3):
                reply = c.execute('LCS', 'a', 'b', 'IDX', 'WITHMATCHLEN', 'MINMATCHLEN', minimum)
                fields = dict(zip(reply[::2], reply[1::2]))
                assert fields[b'len'] == length
                ranges = fields[b'matches']
                ordered = sorted(ranges, key=lambda r: r[0][0])
                last_a = last_b = -1
                total = 0
                for ar, br, count in ordered:
                    x, y = ar; u, v = br
                    assert 0 <= x <= y < len(a) and 0 <= u <= v < len(b)
                    assert x > last_a and u > last_b
                    assert not (total and x == last_a + 1 and u == last_b + 1)
                    assert count == y-x+1 == v-u+1 and count >= minimum
                    assert a[x:y+1] == b[u:v+1]
                    last_a, last_b = y, v
                    total += count
                if minimum <= 1:
                    assert total == length
                # No contiguous match can reach this minimum, regardless of range grouping.
                if a == b'abXXcdYYYef' and minimum == 3:
                    assert ranges == []
                if a == b'abcdeXf':
                    expected = [[[0, 4], [0, 4], 5]]
                    if minimum <= 1:
                        expected.append([[6, 6], [6, 6], 1])
                    assert ordered == expected
                    bare = c.execute('LCS', 'a', 'b', 'IDX', 'MINMATCHLEN', minimum)
                    bare_fields = dict(zip(bare[::2], bare[1::2]))
                    assert bare_fields[b'len'] == length
                    assert sorted(bare_fields[b'matches'], key=lambda r: r[0][0]) == [r[:2] for r in expected]


def test_f04_t10():
    with Server() as s, s.client() as c:
        for mode in ('EX', 'PX', 'EXAT', 'PXAT'):
            amount = {'EX': 60, 'PX': 60001, 'EXAT': int(time.time())+60,
                      'PXAT': time.time_ns()//1_000_000+60001}[mode]
            assert timed_string_call(c, 'SET', ('a', b'value'), 'a', mode, amount) == b'OK'
            assert c.execute('GET', 'a') == b'value'
            assert timed_string_call(c, 'GETEX', ('a',), 'a', mode, amount) == b'value'
            d = c.execute('PEXPIRETIME', 'a')
            assert c.execute('GETEX', 'a') == b'value'
            string_state(c, 'a', b'value', d)
            assert c.execute('GETEX', 'a', 'PERSIST') == b'value'
            string_state(c, 'a', b'value', -1)
            for bad in (0, -1):
                d = string_seed(c, 'a')
                error_code(c.execute('SET', 'a', 'bad', mode, bad))
                string_state(c, 'a', b'old', d)
                error_code(c.execute('GETEX', 'a', mode, bad))
                string_state(c, 'a', b'old', d)
        for mode in ('EXAT', 'PXAT'):
            assert c.execute('SET', 'a', 'past', mode, 1) == b'OK'
            string_state(c, 'a', None, -2)
        assert c.execute('SET', 'a', 'soon', 'PX', 1000) == b'OK'
        assert c.execute('GET', 'a') == b'soon'
        wait_until(lambda _: c.execute('GET', 'a') is None, timeout=8)
        string_state(c, 'a', None, -2)


def test_f04_t11():
    with Server() as s, s.client() as c:
        assert c.execute('MSETEX', 2, 'a', 'A', 'b', 'B') == 1
        assert c.execute('MGET', 'a', 'b') == [b'A', b'B']
        for key in ('a', 'b'):
            assert c.execute('PEXPIRETIME', key) == -1
        da = string_seed(c, 'a', b'A')
        db = string_seed(c, 'b', b'B', lifetime_ms=240_000)
        assert c.execute('MSETEX', 2, 'a', 'bad', 'new', 'bad', 'NX') == 0
        assert c.execute('MSETEX', 2, 'a', 'bad', 'new', 'bad', 'XX') == 0
        string_state(c, 'a', b'A', da)
        string_state(c, 'b', b'B', db)
        string_state(c, 'new', None, -2)
        assert c.execute('MSETEX', 2, 'x', 'X', 'y', 'Y', 'NX') == 1
        assert c.execute('MGET', 'x', 'y') == [b'X', b'Y']
        assert c.execute('MSETEX', 2, 'a', 'AA', 'b', 'BB', 'XX', 'KEEPTTL') == 1
        string_state(c, 'a', b'AA', da)
        string_state(c, 'b', b'BB', db)
        for mode in ('EX', 'PX', 'EXAT', 'PXAT'):
            amount = {'EX': 60, 'PX': 60001, 'EXAT': int(time.time())+60,
                      'PXAT': time.time_ns()//1_000_000+60001}[mode]
            assert timed_string_call(c, 'MSETEX', (2, 'a', 'one', 'b', 'two'), 'a', mode, amount) == 1
            deadline = c.execute('PEXPIRETIME', 'a')
            string_state(c, 'a', b'one', deadline)
            string_state(c, 'b', b'two', deadline)
        assert c.execute('MSETEX', 2, 'a', 'final', 'z', 'new', 'KEEPTTL') == 1
        string_state(c, 'a', b'final', deadline)
        string_state(c, 'z', b'new', -1)
        assert c.execute('MSETEX', 2, 'a', 'reset', 'b', 'reset') == 1
        string_state(c, 'a', b'reset', -1)
        string_state(c, 'b', b'reset', -1)
