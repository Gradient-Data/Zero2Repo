# feature: F08
import math
import time

from _helpers import RespError
from F01_helpers import Server, error_code
from F06_helpers import BlockingRequest
from F07_helpers import set_members
from F08_helpers import scored, sphere_distance, geo_close, coordinates


def test_f08_t01():
    with Server() as server, server.client() as c:
        assert c.execute('ZADD', 'z', 2, b'\xff', 2, b'\x00', 2, b'a', -3, b'low') == 4
        assert c.execute('ZADD', 'z', 'NX', 9, b'a', 4, b'new') == 1
        assert [float(v) for v in c.execute('ZMSCORE', 'z', 'a', 'new')] == [2, 4]
        assert c.execute('ZADD', 'z', 'XX', 5, b'new', 1, b'absent') == 0
        assert c.execute('ZSCORE', 'z', 'absent') is None
        for option, score, expected, changed in [('GT', 1, 2, 0), ('GT', 3, 3, 1),
                                                  ('LT', 8, 3, 0), ('LT', -1, -1, 1)]:
            assert c.execute('ZADD', 'z', option, 'CH', score, 'a') == changed
            assert float(c.execute('ZSCORE', 'z', 'a')) == expected
        assert float(c.execute('ZINCRBY', 'z', 1.5, 'a')) == 0.5
        assert float(c.execute('ZINCRBY', 'z', -2.25, 'fresh')) == -2.25
        assert float(c.execute('ZADD', 'z', 'INCR', 0.75, 'fresh')) == -1.5
        assert c.execute('ZADD', 'z', 'NX', 'INCR', 7, 'fresh') is None
        assert c.execute('ZADD', 'z', '+inf', 'hi', '-inf', 'lo') == 2
        expected = [(b'lo', -math.inf), (b'low', -3), (b'fresh', -1.5),
                    (b'a', 0.5), (b'\x00', 2), (b'\xff', 2), (b'new', 5), (b'hi', math.inf)]
        assert scored(c.execute('ZRANGE', 'z', 0, -1, 'WITHSCORES')) == expected
        assert c.execute('ZREVRANGE', 'z', 0, -1) == [m for m, _ in reversed(expected)]
        assert c.execute('ZCARD', 'z') == len(expected)
        for rank, (member, score) in enumerate(expected):
            assert c.execute('ZRANK', 'z', member) == rank
            assert c.execute('ZREVRANK', 'z', member) == len(expected) - rank - 1
            assert float(c.execute('ZSCORE', 'z', member)) == score
        assert c.execute('ZRANK', 'z', 'missing') is None
        values = c.execute('ZMSCORE', 'z', 'a', 'missing', 'hi')
        assert float(values[0]) == 0.5 and values[1] is None and float(values[2]) == math.inf
        for command in [('ZADD', 'z', 'NaN', 'a'), ('ZINCRBY', 'z', '-inf', 'hi')]:
            error_code(c.execute(*command))
            assert scored(c.execute('ZRANGE', 'z', 0, -1, 'WITHSCORES')) == expected
        assert c.execute('ZREM', 'z', 'fresh', 'missing') == 1
        assert c.execute('ZSCORE', 'z', 'fresh') is None


def test_f08_t02():
    with Server() as server, server.client() as c:
        assert c.execute('ZADD', 'z', -2, 'a', 0, 'b', 2, 'c', 2, 'd', 5, 'e') == 5
        assert c.execute('ZRANGE', 'z', 1, 3) == [b'b', b'c', b'd']
        assert c.execute('ZRANGE', 'z', -3, -1) == [b'c', b'd', b'e']
        assert c.execute('ZRANGE', 'z', 1, 3, 'REV') == [b'd', b'c', b'b']
        assert c.execute('ZRANGE', 'z', 20, 30) == []
        assert c.execute('ZCOUNT', 'z', 0, 2) == 3
        assert c.execute('ZCOUNT', 'z', '(0', '(5') == 2
        assert c.execute('ZRANGEBYSCORE', 'z', '(0', 5, 'LIMIT', 1, 2) == [b'd', b'e']
        assert c.execute('ZREVRANGEBYSCORE', 'z', 5, '(0', 'LIMIT', 1, 2) == [b'd', b'c']
        assert c.execute('ZRANGE', 'z', 5, '(0', 'BYSCORE', 'REV', 'LIMIT', 1, 2) == [b'd', b'c']
        assert c.execute('SET', 'dst', 'stale') == b'OK'
        assert c.execute('ZRANGESTORE', 'dst', 'z', '(0', 5, 'BYSCORE', 'LIMIT', 1, 2) == 2
        assert scored(c.execute('ZRANGE', 'dst', 0, -1, 'WITHSCORES')) == [(b'd', 2), (b'e', 5)]
        assert c.execute('ZRANGESTORE', 'dst', 'z', 0, 1) == 2
        assert scored(c.execute('ZRANGE', 'dst', 0, -1, 'WITHSCORES')) == [(b'a', -2), (b'b', 0)]
        assert c.execute('ZADD', 'lex', 0, 'a', 0, 'b', 0, 'c', 0, 'd') == 4
        assert c.execute('ZLEXCOUNT', 'lex', '[b', '(d') == 2
        assert c.execute('ZRANGEBYLEX', 'lex', '[b', '+') == [b'b', b'c', b'd']
        assert c.execute('ZREVRANGEBYLEX', 'lex', '[d', '(a', 'LIMIT', 1, 2) == [b'c', b'b']
        assert c.execute('ZRANGE', 'lex', '[b', '(d', 'BYLEX') == [b'b', b'c']
        assert c.execute('ZRANGESTORE', 'dst', 'lex', '[b', '(d', 'BYLEX') == 2
        assert c.execute('ZRANGE', 'dst', 0, -1) == [b'b', b'c']
        assert c.execute('ZREMRANGEBYLEX', 'lex', '[b', '(d') == 2
        assert c.execute('ZRANGE', 'lex', 0, -1) == [b'a', b'd']
        assert c.execute('ZREMRANGEBYSCORE', 'z', '(0', 2) == 2
        assert c.execute('ZRANGE', 'z', 0, -1) == [b'a', b'b', b'e']
        assert c.execute('ZREMRANGEBYRANK', 'z', -2, -1) == 2
        assert c.execute('ZRANGE', 'z', 0, -1) == [b'a']
        assert c.execute('ZRANGESTORE', 'dst', 'missing', 0, -1) == 0
        assert c.execute('ZRANGE', 'dst', 0, -1) == []


def test_f08_t03():
    with Server() as server, server.client() as c:
        assert c.execute('ZADD', 'a', 2, 'shared', 7, 'a-only') == 2
        assert c.execute('ZADD', 'b', 5, 'shared', 3, 'b-only') == 2
        for command in ('ZUNION', 'ZINTER'):
            for options, common, left, right in [((), 7, 7, 3),
                    (('WEIGHTS', 2, -3), -11, 14, -9),
                    (('WEIGHTS', 2, 3, 'AGGREGATE', 'SUM'), 19, 14, 9),
                    (('WEIGHTS', 2, 3, 'AGGREGATE', 'MIN'), 4, 14, 9),
                    (('WEIGHTS', 2, 3, 'AGGREGATE', 'MAX'), 15, 14, 9)]:
                expected = {b'shared': common}
                if command == 'ZUNION':
                    expected.update({b'a-only': left, b'b-only': right})
                assert dict(scored(c.execute(command, 2, 'a', 'b', *options, 'WITHSCORES'))) == expected
                assert c.execute('SET', 'dst', 'stale') == b'OK'
                assert c.execute(command + 'STORE', 'dst', 2, 'a', 'b', *options) == len(expected)
                assert dict(scored(c.execute('ZRANGE', 'dst', 0, -1, 'WITHSCORES'))) == expected
            missing = {b'shared': 2, b'a-only': 7} if command == 'ZUNION' else {}
            assert dict(scored(c.execute(command, 2, 'a', 'missing', 'WITHSCORES'))) == missing
            assert c.execute(command + 'STORE', 'dst', 2, 'a', 'missing') == len(missing)
            assert dict(scored(c.execute('ZRANGE', 'dst', 0, -1, 'WITHSCORES'))) == missing
        assert scored(c.execute('ZDIFF', 2, 'a', 'b', 'WITHSCORES')) == [(b'a-only', 7)]
        assert c.execute('ZDIFFSTORE', 'dst', 2, 'a', 'b') == 1
        assert scored(c.execute('ZRANGE', 'dst', 0, -1, 'WITHSCORES')) == [(b'a-only', 7)]
        assert dict(scored(c.execute('ZDIFF', 2, 'a', 'missing', 'WITHSCORES'))) == {b'shared': 2, b'a-only': 7}
        assert c.execute('ZDIFFSTORE', 'dst', 2, 'missing', 'a') == 0
        assert c.execute('ZRANGE', 'dst', 0, -1) == []
        # The third source changes both membership and every aggregate.
        sources = [{b'common': 2, b'pair': -3, b'left': 7, b'edge': 6},
                   {b'common': 5, b'pair': 4, b'middle': -2},
                   {b'common': -4, b'right': 9, b'edge': 8}]
        keys, weights = ['three-a', 'three-b', 'three-c'], [2, -3, 4]
        for key, source in zip(keys, sources):
            assert c.execute('ZADD', key, *[x for m, score in source.items() for x in (score, m)]) == len(source)
        for command in ('ZUNION', 'ZINTER', 'ZDIFF'):
            aggregations = [('SUM', sum), ('MIN', min), ('MAX', max)] if command != 'ZDIFF' else [(None, None)]
            for aggregation, combine in aggregations:
                members = (set.union(*map(set, sources)) if command == 'ZUNION' else
                           set.intersection(*map(set, sources)) if command == 'ZINTER' else
                           set(sources[0]).difference(*map(set, sources[1:])))
                expected = {m: (combine([source[m]*w for source, w in zip(sources, weights) if m in source])
                                if combine else sources[0][m]) for m in members}
                options = ['WEIGHTS', *weights, 'AGGREGATE', aggregation] if combine else []
                assert dict(scored(c.execute(command, 3, *keys, *options, 'WITHSCORES'))) == expected
                assert c.execute(command+'STORE', 'dst', 3, *keys, *options) == len(expected)
                assert dict(scored(c.execute('ZRANGE', 'dst', 0, -1, 'WITHSCORES'))) == expected


def test_f08_t04():
    with Server() as server, server.client() as c:
        assert c.execute('ZADD', 'z', 1, 'a', 3, 'b', 8, 'c') == 3
        assert scored(c.execute('ZPOPMIN', 'z', 2)) == [(b'a', 1), (b'b', 3)]
        assert scored(c.execute('ZPOPMAX', 'z')) == [(b'c', 8)]
        assert c.execute('ZPOPMIN', 'z') == []
        for command, expected, remaining in [('BZPOPMIN', (b'a', 1), [(b'b', 9)]),
                                               ('BZPOPMAX', (b'b', 9), [(b'a', 1)])]:
            assert c.execute('DEL', 'z') in (0, 1)
            assert c.execute('ZADD', 'z', 1, 'a', 9, 'b') == 2
            reply = c.execute(command, 'missing', 'z', 1)
            assert reply[0] == b'z' and (reply[1], float(reply[2])) == expected
            assert scored(c.execute('ZRANGE', 'z', 0, -1, 'WITHSCORES')) == remaining
            with BlockingRequest(server, command + '-timeout') as request:
                duration = 0.6 if command == 'BZPOPMIN' else 1.1
                before = time.monotonic()
                request.client.send(command, 'empty', duration)
                assert request.result(timeout=4) is None
                assert time.monotonic() - before >= duration - 0.01
            with BlockingRequest(server, command + '-forever') as request:
                request.start(c, command, 'waiting', 0)
                request.pending()
                assert c.execute('ZADD', 'waiting', 4.5, 'delivered') == 1
                reply = request.result()
                assert reply[0:2] == [b'waiting', b'delivered'] and float(reply[2]) == 4.5
                assert c.execute('ZCARD', 'waiting') == 0


def test_f08_t05():
    with Server() as server, server.client() as c:
        a, b = (12.25, 41.75), (13.5, 43.25)
        assert c.execute('GEOADD', 'g', *a, 'a', *b, 'b') == 2
        reply = c.execute('GEOPOS', 'g', 'a', 'b', 'missing')
        coordinates(reply[0], a)
        coordinates(reply[1], b)
        assert reply[2] is None
        for unit, factor in [('m', 1), ('km', 1000), ('ft', 0.3048), ('mi', 1609.344)]:
            geo_close(float(c.execute('GEODIST', 'g', 'a', 'b', unit)) * factor, sphere_distance(a, b))
        geo_close(c.execute('GEODIST', 'g', 'a', 'b'), sphere_distance(a, b))
        geo_close(c.execute('GEODIST', 'g', 'a', 'a'), 0)
        assert c.execute('GEODIST', 'g', 'a', 'missing') is None
        a = (-73.2, 40.5)
        assert c.execute('GEOADD', 'g', *a, 'a') == 0
        coordinates(c.execute('GEOPOS', 'g', 'a')[0], a)
        geo_close(c.execute('GEODIST', 'g', 'a', 'b'), sphere_distance(a, b))
        for lon, lat in [(180, 0), (-180, 0), (0, 85.05112878), (0, -85.05112878)]:
            c.execute('DEL', 'edge')
            assert c.execute('GEOADD', 'edge', lon, lat, 'p') == 1
            coordinates(c.execute('GEOPOS', 'edge', 'p')[0], (lon, lat))
        for lon, lat in [(180.1, 0), (-180.1, 0), (0, 85.1), (0, -85.1), ('bad', 0), (0, 'bad')]:
            error_code(c.execute('GEOADD', 'g', lon, lat, 'a'))
            coordinates(c.execute('GEOPOS', 'g', 'a')[0], a)
        error_code(c.execute('GEODIST', 'g', 'a', 'b', 'yards'))


def test_f08_t06():
    with Server() as server, server.client() as c:
        points = {b'center': (0, 0), b'east': (1, 0), b'north': (0, 0.7),
                  b'diagonal': (1, 1), b'far': (3, 0)}
        assert c.execute('GEOADD', 'g', *(v for m, p in points.items() for v in (*p, m))) == 5
        circle = [b'center', b'north', b'east']
        for origin in [('FROMLONLAT', 0, 0), ('FROMMEMBER', 'center')]:
            assert c.execute('GEOSEARCH', 'g', *origin, 'BYRADIUS', 130, 'km', 'ASC') == circle
            assert c.execute('GEOSEARCH', 'g', *origin, 'BYRADIUS', 130, 'km', 'DESC', 'COUNT', 2) == list(reversed(circle))[:2]
            assert set_members(c.execute('GEOSEARCH', 'g', *origin, 'BYBOX', 300, 120, 'km')) == {b'center', b'east'}
            assert set_members(c.execute('GEOSEARCH', 'g', *origin, 'BYBOX', 160, 300, 'km')) == {b'center', b'north'}
        assert c.execute('GEORADIUS', 'g', 0, 0, 130, 'km', 'ASC') == circle
        assert c.execute('GEORADIUSBYMEMBER', 'g', 'center', 130, 'km', 'DESC') == list(reversed(circle))
        detailed = c.execute('GEOSEARCH', 'g', 'FROMMEMBER', 'center', 'BYRADIUS', 130, 'km', 'ASC', 'WITHDIST', 'WITHCOORD')
        assert len(detailed) == 3
        for row, member in zip(detailed, circle):
            assert len(row) == 3 and row[0] == member
            geo_close(float(row[1]) * 1000, sphere_distance(points[b'center'], points[member]))
            coordinates(row[2], points[member])
        for command in [('GEOSEARCHSTORE', 'dst', 'g', 'FROMMEMBER', 'center', 'BYRADIUS', 130, 'km'),
                        ('GEORADIUS', 'g', 0, 0, 130, 'km', 'STORE', 'dst'),
                        ('GEORADIUSBYMEMBER', 'g', 'center', 130, 'km', 'STORE', 'dst')]:
            assert c.execute('SET', 'dst', 'stale') == b'OK'
            assert c.execute(*command) == 3
            assert set_members(c.execute('ZRANGE', 'dst', 0, -1)) == set(circle)
            for member in circle:
                coordinates(c.execute('GEOPOS', 'dst', member)[0], points[member])
        for command in [('GEOSEARCHSTORE', 'dst', 'g', 'FROMMEMBER', 'center', 'BYRADIUS', 130, 'km', 'STOREDIST'),
                        ('GEORADIUS', 'g', 0, 0, 130, 'km', 'STOREDIST', 'dst')]:
            assert c.execute(*command) == 3
            result = dict(scored(c.execute('ZRANGE', 'dst', 0, -1, 'WITHSCORES')))
            assert set(result) == set(circle)
            for member, value in result.items():
                geo_close(value * 1000, sphere_distance(points[b'center'], points[member]))
        assert c.execute('GEOSEARCH', 'missing', 'FROMLONLAT', 0, 0, 'BYRADIUS', 1, 'km') == []
        error_code(c.execute('GEOSEARCH', 'g', 'FROMMEMBER', 'absent-center', 'BYRADIUS', 1, 'km'))
        assert c.execute('GEOSEARCHSTORE', 'dst', 'g', 'FROMLONLAT', 50, 50, 'BYRADIUS', 1, 'km') == 0
        assert c.execute('ZCARD', 'dst') == 0
        for shape in [('BYRADIUS', 2, 'yards')]:
            error_code(c.execute('GEOSEARCH', 'g', 'FROMMEMBER', 'center', *shape))
        assert c.execute('ZCARD', 'g') == 5


def test_f08_t07():
    with Server() as server, server.client() as c:
        for create in [('RPUSH', 'l', '11', '2', '-3'), ('SADD', 's', '11', '2', '-3'),
                       ('ZADD', 'z', 1, '11', 3, '2', 2, '-3')]:
            assert c.execute(*create) == 3
        for key in ('l', 's', 'z'):
            assert c.execute('SORT', key) == [b'-3', b'2', b'11']
            assert c.execute('SORT', key, 'DESC') == [b'11', b'2', b'-3']
            assert c.execute('SORT', key, 'ALPHA') == [b'-3', b'11', b'2']
            assert c.execute('SORT_RO', key, 'ALPHA', 'DESC', 'LIMIT', 1, 2) == [b'11', b'-3']
            assert c.execute('DEL', 'dst') in (0, 1)
            if key != 'l':
                assert c.execute('RPUSH', 'dst', 'stale', 'old') == 2
            assert c.execute('SORT', key, 'LIMIT', 1, 2, 'STORE', 'dst') == 2
            assert c.execute('LRANGE', 'dst', 0, -1) == [b'2', b'11']
        assert c.execute('RPUSH', 'ids', 'a', 'b', 'c') == 3
        assert c.execute('MSET', 'weight:a', 20, 'weight:b', -4, 'name:a', 'zeta', 'name:b', 'alpha', 'name:c', '') == b'OK'
        assert c.execute('HSET', 'row:a', 'rank', 20, 'label', 'A') == 2
        assert c.execute('HSET', 'row:b', 'rank', -4, 'label', 'B') == 2
        for pattern in ('weight:*', 'row:*->rank'):
            assert c.execute('SORT', 'ids', 'BY', pattern, 'GET', '#') == [b'b', b'c', b'a']
        assert c.execute('SORT', 'ids', 'ALPHA', 'BY', 'name:*') == [b'c', b'b', b'a']
        projected = [b'b', b'B', b'alpha', b'c', None, b'', b'a', b'A', b'zeta']
        assert c.execute('SORT', 'ids', 'BY', 'weight:*', 'GET', '#', 'GET', 'row:*->label', 'GET', 'name:*') == projected
        assert c.execute('SORT', 'ids', 'BY', 'row:*->rank', 'GET', 'row:*->label', 'STORE', 'dst') == 3
        assert c.execute('LRANGE', 'dst', 0, -1) == [b'B', b'', b'A']


def test_f08_t08():
    with Server() as server, server.client() as c:
        for kind, create in [('list', 'RPUSH'), ('set', 'SADD'), ('zset', 'ZADD')]:
            values = [str(i) for i in reversed(range(512))]
            args = values if kind != 'zset' else [v for i, m in enumerate(values) for v in (i, m)]
            assert c.execute(create, kind, *args) == 512
            assert c.execute('SORT', kind) == [str(i).encode() for i in range(512)]
            extra = ('513',) if kind != 'zset' else (600, '513')
            assert c.execute(create, kind, *extra) == (513 if kind == 'list' else 1)
            assert c.execute('RPUSH', 'dst', 'preserved') == 1
            assert isinstance(c.execute('SORT', kind, 'STORE', 'dst'), RespError)
            assert c.execute('LRANGE', 'dst', 0, -1) == [b'preserved']
            assert c.execute('DEL', 'dst') == 1
        assert c.execute('RPUSH', 'bad', 'abc', '2') == 2
        assert isinstance(c.execute('SORT', 'bad'), RespError)
        assert c.execute('SORT', 'bad', 'ALPHA') == [b'2', b'abc']
        assert c.execute('RPUSH', 'good', '2', '1') == 2
        assert c.execute('RPUSH', 'dst', 'preserved') == 1
        error_code(c.execute('SORT_RO', 'good', 'STORE', 'dst'))
        assert c.execute('LRANGE', 'dst', 0, -1) == [b'preserved']
        assert c.execute('SORT_RO', 'good') == [b'1', b'2']
