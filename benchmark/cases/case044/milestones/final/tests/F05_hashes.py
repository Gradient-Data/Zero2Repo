# feature: F05
"""Hash acceptance through public RESP commands and selectable hash policies."""
from collections import Counter
import time

from F01_helpers import Server, error_code, config_value
from F05_helpers import (HFE_SETTINGS, hash_pairs, field_info, field_deadlines,
                         field_expire, field_seed, field_timed, fields_eventually,
                         after_field_deadline)


def test_f05_t01():
    with Server() as s, s.client() as c:
        assert c.execute('HSET', 'h', b'', b'', b'a\x00\xff', b'two', b'a\x00\xff', b'two', b'z', b'\xff\x00') == 3
        expected = {b'': b'', b'a\x00\xff': b'two', b'z': b'\xff\x00'}
        assert c.execute('HSET', 'h', b'z', b'changed') == 0
        expected[b'z'] = b'changed'
        assert c.execute('HSETNX', 'h', b'z', b'ignored') == 0
        assert c.execute('HSETNX', 'h', 'new', 'value') == 1
        expected[b'new'] = b'value'
        assert c.execute('HMGET', 'h', 'new', 'missing', b'', 'new') == [b'value', None, b'', b'value']
        for f, v in expected.items():
            assert c.execute('HGET', 'h', f) == v
            assert c.execute('HEXISTS', 'h', f) == 1
        assert c.execute('HGET', 'h', 'missing') is None
        assert c.execute('HEXISTS', 'h', 'missing') == 0
        assert c.execute('HLEN', 'h') == len(expected)
        assert Counter(b'' if f is None else f for f in c.execute('HKEYS', 'h')) == Counter(expected.keys())
        assert Counter(c.execute('HVALS', 'h')) == Counter(expected.values())
        assert hash_pairs(c.execute('HGETALL', 'h')) == expected
        assert c.execute('HDEL', 'h', 'new', 'new', 'missing') == 1
        assert c.execute('HDEL', 'h', *list(expected)) == 3
        assert c.execute('EXISTS', 'h') == 0
        assert c.execute('TYPE', 'h') == b'none'
        assert c.execute('HLEN', 'h') == 0
        assert c.execute('SET', 'wrong', 'string') == b'OK'
        for cmd, args in [('HGET', ('f',)), ('HSET', ('f', 'v')), ('HDEL', ('f',)), ('HGETALL', ())]:
            error_code(c.execute(cmd, 'wrong', *args))
        assert c.execute('GET', 'wrong') == b'string'


def test_f05_t02():
    with Server(HFE_SETTINGS) as s, s.client() as c:
        d = field_seed(c, 'h', 'i', '10')
        for amount, value in [(7, 17), (-30, -13), (13, 0)]:
            assert c.execute('HINCRBY', 'h', 'i', amount) == value
            assert int(c.execute('HGET', 'h', 'i')) == value
            assert field_deadlines(c, 'h', 'i') == [d]
        assert c.execute('HINCRBY', 'h', 'fresh', -9) == -9
        assert float(c.execute('HINCRBYFLOAT', 'h', 'floatzero', '2.5')) == 2.5
        d = field_seed(c, 'h', 'f', '1.25')
        assert float(c.execute('HINCRBYFLOAT', 'h', 'f', '-0.5')) == .75
        assert float(c.execute('HGET', 'h', 'f')) == .75
        assert field_deadlines(c, 'h', 'f') == [d]
        for cmd, value, amount in [('HINCRBY', '9223372036854775807', 1),
                                    ('HINCRBY', '-9223372036854775808', -1),
                                    ('HINCRBY', 'not-a-number', 1),
                                    ('HINCRBYFLOAT', 'bad', '1'),
                                    ('HINCRBYFLOAT', '1e308', '1e308'),
                                    ('HINCRBYFLOAT', '1', 'nan')]:
            d = field_seed(c, 'h', 'bad', value)
            error_code(c.execute(cmd, 'h', 'bad', amount))
            assert c.execute('HGET', 'h', 'bad') == value.encode()
            assert field_deadlines(c, 'h', 'bad') == [d]


def test_f05_t03():
    with Server(HFE_SETTINGS) as s, s.client() as c:
        expected = {('keep:%03d' % i).encode(): ('v:%d' % i).encode() for i in range(137)}
        other = {('drop:%03d' % i).encode(): b'other' for i in range(23)}
        for f, v in {**expected, **other}.items():
            assert c.execute('HSET', 'h', f, v) == 1
        expired = field_seed(c, 'h', 'keep:expired', 'invisible', lifetime_ms=300)
        after_field_deadline(expired)
        for pattern, target in [('keep:*', expected), ('drop:*', other), ('no-match:*', {})]:
            cursor, observed = b'0', {}
            for _ in range(1000):
                reply = c.execute('HSCAN', 'h', cursor, 'MATCH', pattern, 'COUNT', 7)
                assert isinstance(reply, list) and len(reply) == 2, reply
                cursor, values = reply
                assert isinstance(cursor, bytes), reply
                assert isinstance(values, list) and len(values) % 2 == 0, reply
                pairs = list(zip(values[::2], values[1::2]))
                for f, v in pairs:
                    assert f in target and v == target[f]
                observed.update(pairs)
                if cursor == b'0':
                    break
            else:
                raise AssertionError('HSCAN did not terminate within bounded traversal')
            assert observed == target


def test_f05_t04():
    with Server() as s, s.client() as c:
        assert config_value(c, 'hash-encoding-mode') == b'legacy'
        assert c.execute('HSET', 'old', 'f', 'old') == 1
        error_code(field_expire(c, 'HEXPIRE', 'old', 90, 'f'))
        assert c.execute('CONFIG', 'SET', 'hash-encoding-mode', 'field-expiration') == b'OK'
        error_code(field_expire(c, 'HEXPIRE', 'old', 90, 'f'))
        assert c.execute('HGET', 'old', 'f') == b'old'
        field_seed(c, 'new')
        assert c.execute('CONFIG', 'SET', 'hash-encoding-mode', 'legacy') == b'OK'
        assert field_expire(c, 'HPEXPIRE', 'new', 300, 'f') == [1]
        fields_eventually(c, 'new', ['f'], [None])
        assert c.execute('HSET', 'later', 'f', 'v') == 1
        error_code(field_expire(c, 'HEXPIRE', 'later', 90, 'f'))
        assert c.execute('HGET', 'later', 'f') == b'v'


def test_f05_t05():
    with Server(HFE_SETTINGS) as s, s.client() as c:
        for cmd, unit, relative in [('HEXPIRE', 1000, True), ('HPEXPIRE', 1, True),
                                    ('HEXPIREAT', 1000, False), ('HPEXPIREAT', 1, False)]:
            assert c.execute('HSET', cmd, 'f', 'v', 'p', 'persistent') == 2
            amount = 90 if unit == 1000 else 90000
            if not relative:
                amount += time.time_ns() // (1000000 * unit)
            result, ds = field_timed(c, cmd, cmd, amount, ['f'], unit, relative)
            assert result == [1]
            d = ds[0]
            assert field_info(c, 'HEXPIRETIME', cmd, 'f', 'p', 'missing') == [(d + 999) // 1000, -1, -2]
            for read, divisor in [('HPTTL', 1), ('HTTL', 1000)]:
                before = time.time_ns() // 1000000
                ttl, persistent, missing = field_info(c, read, cmd, 'f', 'p', 'missing')
                after = time.time_ns() // 1000000
                assert (d - after + divisor - 1) // divisor <= ttl <= (d - before + divisor - 1) // divisor
                assert (persistent, missing) == (-1, -2)
            assert field_info(c, 'HPERSIST', cmd, 'f', 'p', 'missing') == [1, -1, -2]
            assert field_deadlines(c, cmd, 'f', 'p', 'missing') == [-1, -1, -2]
            assert field_expire(c, 'HPEXPIRE', cmd, 300, 'f') == [1]
            fields_eventually(c, cmd, ['f', 'p'], [None, b'persistent'])
            assert field_deadlines(c, cmd, 'f') == [-2]
            assert c.execute('HGET', cmd, 'f') is None
            assert c.execute('HEXISTS', cmd, 'f') == 0
            assert field_info(c, 'HPERSIST', cmd, 'f') == [-2]
            assert c.execute('HKEYS', cmd) == [b'p']
            assert c.execute('HVALS', cmd) == [b'persistent']
            assert hash_pairs(c.execute('HGETALL', cmd)) == {b'p': b'persistent'}


def test_f05_t06():
    with Server(HFE_SETTINGS) as s, s.client() as c:
        d = field_seed(c, 'h', 'ttl')
        assert c.execute('HSET', 'h', 'p', 'persistent') == 1
        for condition, amount, expected in [('NX', d+1000, [0, 1, -2]),
                                             ('XX', d+2000, [1, 1, -2])]:
            assert field_expire(c, 'HPEXPIREAT', 'h', amount, 'ttl', 'p', 'missing', condition=condition) == expected
        assert field_deadlines(c, 'h', 'ttl', 'p') == [d+2000, d+2000]
        for condition, amount, result in [('GT', d+1000, 0), ('GT', d+2000, 0), ('GT', d+3000, 1),
                                           ('LT', d+4000, 0), ('LT', d+3000, 0), ('LT', d+1000, 1)]:
            old = field_deadlines(c, 'h', 'ttl')[0]
            assert field_expire(c, 'HPEXPIREAT', 'h', amount, 'ttl', condition=condition) == [result]
            assert field_deadlines(c, 'h', 'ttl') == [amount if result else old]
        assert c.execute('HSET', 'h', 'infinite', 'v') == 1
        for condition in ('GT', 'XX'):
            assert field_expire(c, 'HPEXPIREAT', 'h', d, 'infinite', condition=condition) == [0]
            assert field_deadlines(c, 'h', 'infinite') == [-1]
        assert field_expire(c, 'HPEXPIREAT', 'h', d, 'infinite', condition='LT') == [1]
        assert field_expire(c, 'HEXPIRE', 'h', 0, 'ttl', 'missing') == [2, -2]
        assert field_expire(c, 'HPEXPIREAT', 'h', 1, 'p', condition='LT') == [2]
        assert c.execute('HMGET', 'h', 'ttl', 'p', 'infinite') == [None, None, b'v']
        assert field_deadlines(c, 'h', 'ttl', 'p', 'infinite') == [-2, -2, d]


def test_f05_t07():
    maximum = 70368744177663
    with Server(HFE_SETTINGS) as s, s.client() as c:
        d = field_seed(c, 'h')
        for cmd, amount in [('HPEXPIREAT', maximum+1), ('HEXPIREAT', maximum//1000+1),
                            ('HPEXPIRE', maximum), ('HEXPIRE', maximum//1000),
                            ('HPEXPIRE', -1), ('HEXPIRE', '1.5'), ('HPEXPIREAT', 'bad'),
                            ('HPEXPIREAT', '9223372036854775808')]:
            error_code(field_expire(c, cmd, 'h', amount, 'f'))
            assert c.execute('HGET', 'h', 'f') == b'value'
            assert field_deadlines(c, 'h', 'f') == [d]
        for cmd, amount, expected in [('HPEXPIREAT', maximum, maximum),
                                      ('HEXPIREAT', maximum//1000, maximum//1000*1000)]:
            assert field_expire(c, cmd, 'h', amount, 'f') == [1]
            assert field_deadlines(c, 'h', 'f') == [expected]
        # Safely inside the moving relative boundary, yet close enough to expose
        # mistaken lower limits; exact equality is covered by absolute assignment.
        amount = maximum - time.time_ns()//1000000 - 60000
        assert field_timed(c, 'HPEXPIRE', 'h', amount, ['f'], 1, True)[0] == [1]


def test_f05_t08():
    with Server(HFE_SETTINGS) as s, s.client() as c:
        field_seed(c, 'h', 'replace', 'old')
        assert c.execute('HSET', 'h', 'replace', 'new') == 0
        assert field_deadlines(c, 'h', 'replace') == [-1]
        assert c.execute('HGET', 'h', 'replace') == b'new'
        d = field_seed(c, 'h', 'nx', 'old')
        assert c.execute('HSETNX', 'h', 'nx', 'ignored') == 0
        assert field_deadlines(c, 'h', 'nx') == [d]
        assert field_expire(c, 'HPEXPIRE', 'h', 300, 'nx') == [1]
        fields_eventually(c, 'h', ['nx'], [None])
        assert c.execute('HSETNX', 'h', 'nx', 'reborn') == 1
        assert c.execute('HGET', 'h', 'nx') == b'reborn'
        assert field_deadlines(c, 'h', 'nx') == [-1]
        field_seed(c, 'shortkey', 'f')
        kd = time.time_ns()//1000000 + 500
        assert c.execute('PEXPIREAT', 'shortkey', kd) == 1
        fd = field_seed(c, 'shortkey', 'f', 'later')
        assert fd > kd
        assert c.execute('PEXPIRETIME', 'shortkey') == kd
        fields_eventually(c, 'shortkey', ['f'], [None])
        assert c.execute('EXISTS', 'shortkey') == 0
        assert field_deadlines(c, 'shortkey', 'f') == [-2]


def test_f05_t09():
    with Server(HFE_SETTINGS) as s, s.client() as c:
        assert config_value(c, 'hash-length-mode') == b'accurate'
        for mode in ('accurate', 'approximate'):
            assert c.execute('CONFIG', 'SET', 'hash-length-mode', mode) == b'OK'
            key = mode
            fields = ['f%d' % i for i in range(9)]
            assert c.execute('HSET', key, *[x for f in fields for x in (f, 'v')]) == 9
            assert c.execute('HLEN', key) == 9
            assert c.execute('HDEL', key, fields[-1]) == 1
            d = time.time_ns()//1000000 + 300
            assert field_expire(c, 'HPEXPIREAT', key, d, *fields[:4]) == [1]*4
            after_field_deadline(d)
            count = c.execute('HLEN', key)
            if mode == 'accurate':
                assert count == 4
            else:
                assert 4 <= count <= 8
            assert hash_pairs(c.execute('HGETALL', key)) == {f.encode(): b'v' for f in fields[4:8]}
            assert c.execute('CONFIG', 'SET', 'hash-length-mode', 'accurate') == b'OK'
            assert c.execute('HLEN', key) == 4


def test_f05_t10():
    with Server(HFE_SETTINGS) as s, s.client() as c:
        d = field_seed(c, 'h', 'a', 'A')
        kd = time.time_ns()//1000000 + 240000
        assert c.execute('PEXPIREAT', 'h', kd) == 1
        for condition in ('FNX', 'FXX'):
            # Put a qualifying field first, so a sequential partial write cannot
            # hide behind encountering the failing field before any mutation.
            pairs = ('b', 'bad', 'a', 'bad') if condition == 'FNX' else ('a', 'bad', 'b', 'bad')
            assert c.execute('HSETEX', 'h', condition, 'PX', 90000, 'FIELDS', 2, *pairs) == 0
            assert c.execute('HMGET', 'h', 'a', 'b') == [b'A', None]
            assert field_deadlines(c, 'h', 'a', 'b') == [d, -2]
        assert c.execute('HSETEX', 'h', 'FNX', 'FIELDS', 3, 'b', 'first', 'b', 'last', 'c', 'C') == 1
        assert c.execute('HMGET', 'h', 'b', 'c') == [b'last', b'C']
        assert c.execute('HSETEX', 'h', 'FXX', 'KEEPTTL', 'FIELDS', 3, 'a', 'first', 'a', 'last', 'b', 'B') == 1
        assert c.execute('HMGET', 'h', 'a', 'b') == [b'last', b'B']
        assert field_deadlines(c, 'h', 'a', 'b') == [d, -1]
        assert c.execute('HSETEX', 'h', 'FIELDS', 1, 'a', 'persistent') == 1
        assert field_deadlines(c, 'h', 'a') == [-1]
        for mode, unit, relative in [('EX', 1000, True), ('PX', 1, True), ('EXAT', 1000, False), ('PXAT', 1, False)]:
            amount = 90 if unit == 1000 else 90000
            if not relative:
                amount += time.time_ns()//(1000000*unit)
            before = time.time_ns()//1000000
            assert c.execute('HSETEX', 'h', mode, amount, 'FIELDS', 2, 'a', 'newA', 'b', 'newB') == 1
            after = time.time_ns()//1000000
            da, db = field_deadlines(c, 'h', 'a', 'b')
            assert da == db
            assert before+amount*unit <= da <= after+amount*unit if relative else da == amount*unit
            assert c.execute('HMGET', 'h', 'a', 'b') == [b'newA', b'newB']
            assert c.execute('PEXPIRETIME', 'h') == kd
        assert c.execute('HSETEX', 'h', 'PXAT', 1, 'FIELDS', 1, 'a', 'gone') == 1
        assert c.execute('HMGET', 'h', 'a', 'b') == [None, b'newB']
        assert c.execute('HSETEX', 'h', 'FNX', 'FIELDS', 1, 'a', 'reborn') == 1
        assert c.execute('HGET', 'h', 'a') == b'reborn'
        assert c.execute('HSETEX', 'h', 'PX', 300, 'FIELDS', 1, 'short', 'temporary') == 1
        fields_eventually(c, 'h', ['short'], [None])
        assert c.execute('PEXPIRETIME', 'h') == kd


def test_f05_t11():
    with Server(HFE_SETTINGS) as s, s.client() as c:
        d = field_seed(c, 'h', 'a', 'A')
        assert c.execute('HSET', 'h', 'empty', b'') == 1
        kd = time.time_ns()//1000000 + 240000
        assert c.execute('PEXPIREAT', 'h', kd) == 1
        assert c.execute('HGETEX', 'h', 'FIELDS', 4, 'empty', 'missing', 'a', 'a') == [b'', None, b'A', b'A']
        assert field_deadlines(c, 'h', 'a', 'empty', 'missing') == [d, -1, -2]
        for mode, unit, relative in [('EX', 1000, True), ('PX', 1, True), ('EXAT', 1000, False), ('PXAT', 1, False)]:
            amount = 90 if unit == 1000 else 90000
            if not relative:
                amount += time.time_ns()//(1000000*unit)
            before = time.time_ns()//1000000
            assert c.execute('HGETEX', 'h', mode, amount, 'FIELDS', 3, 'a', 'missing', 'empty') == [b'A', None, b'']
            after = time.time_ns()//1000000
            da, dm, de = field_deadlines(c, 'h', 'a', 'missing', 'empty')
            assert da == de and dm == -2
            assert before+amount*unit <= da <= after+amount*unit if relative else da == amount*unit
            assert c.execute('PEXPIRETIME', 'h') == kd
        assert c.execute('HGETEX', 'h', 'PERSIST', 'FIELDS', 3, 'a', 'missing', 'empty') == [b'A', None, b'']
        assert field_deadlines(c, 'h', 'a', 'empty', 'missing') == [-1, -1, -2]
        assert c.execute('HSET', 'h', 'short', 'temporary') == 1
        assert c.execute('HGETEX', 'h', 'PX', 300, 'FIELDS', 1, 'short') == [b'temporary']
        fields_eventually(c, 'h', ['short'], [None])
        assert c.execute('PEXPIRETIME', 'h') == kd
        assert c.execute('HGETEX', 'h', 'PXAT', 1, 'FIELDS', 3, 'empty', 'a', 'missing') == [b'', b'A', None]
        assert c.execute('HMGET', 'h', 'a', 'empty', 'missing') == [None, None, None]
        assert field_deadlines(c, 'h', 'a', 'empty', 'missing') == [-2, -2, -2]
