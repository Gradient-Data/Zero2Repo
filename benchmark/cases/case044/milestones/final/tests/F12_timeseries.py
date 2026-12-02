# feature: F12
"""Timestamped samples, arithmetic and label-selected results through RESP."""
from F01_helpers import Server, error_code
from F12_helpers import (ts_point, ts_latest, ts_samples, ts_info, ts_seed, ts_assert_samples,
                         ts_multi, ts_arithmetic, ts_current, ts_cluster, ts_wait_samples)


def test_f12_t01():
    with Server() as server, server.client() as c:
        ts_seed(c, 's', [(300, 8.5), (100, -2), (200, 4)],
                'RETENTION', 500, 'DUPLICATE_POLICY', 'last', 'LABELS', 'site', 'east')
        assert ts_latest(c.execute('TS.GET', 's')) == (300, 8.5)
        fields = ts_info(c, 's')
        assert fields[b'firstTimestamp'] == 100
        assert fields[b'lastTimestamp'] == 300
        assert fields[b'retentionTime'] == 500
        assert fields[b'duplicatePolicy'] == b'last'
        assert dict(fields[b'labels']) == {b'site': b'east'}
        error_code(c.execute('TS.CREATE', 's'))
        assert c.execute('TS.ALTER', 's', 'RETENTION', 1000, 'DUPLICATE_POLICY', 'first',
                         'LABELS', 'site', 'west', 'kind', 'load') == b'OK'
        fields = ts_info(c, 's')
        assert fields[b'retentionTime'] == 1000
        assert fields[b'duplicatePolicy'] == b'first'
        assert dict(fields[b'labels']) == {b'site': b'west', b'kind': b'load'}
        assert c.execute('TS.ADD', 'auto', 10, 2.5) == 10
        assert ts_info(c, 'auto')[b'retentionTime'] == 0
        error_code(c.execute('TS.ADD', 'auto', 10, 7))
        assert ts_latest(c.execute('TS.GET', 'auto')) == (10, 2.5)
        assert c.execute('TS.MADD', 's', 400, 12, 'auto', 20, -7) == [400, 20]
        assert ts_latest(c.execute('TS.GET', 's')) == (400, 12)
        assert ts_latest(c.execute('TS.GET', 'auto')) == (20, -7)
        timestamp = ts_current(c, 'TS.ADD', 'now', '*', 3.25)
        assert ts_latest(c.execute('TS.GET', 'now')) == (timestamp, 3.25)
        for args in [('TS.ADD', 's', -1, 1), ('TS.ADD', 's', 'bad', 1),
                     ('TS.ADD', 's', 401, 'bad'), ('TS.CREATE', 'bad', 'RETENTION', -1),
                     ('TS.ALTER', 's', 'RETENTION', 'bad')]:
            error_code(c.execute(*args))
        assert ts_latest(c.execute('TS.GET', 's')) == (400, 12)
        for args in [('TS.GET', 'missing'), ('TS.INFO', 'missing'),
                     ('TS.RANGE', 'missing', '-', '+')]:
            error_code(c.execute(*args))


def test_f12_t02():
    with Server() as server, server.client() as c:
        outcomes = {'block': 7, 'first': 7, 'last': 3, 'min': 3, 'max': 7, 'sum': 10}
        for policy, expected in outcomes.items():
            ts_seed(c, policy, [(100, 7)], 'DUPLICATE_POLICY', policy)
            reply = c.execute('TS.ADD', policy, 100, 3)
            if policy == 'block':
                error_code(reply)
            else:
                assert reply == 100
            assert ts_latest(c.execute('TS.GET', policy)) == (100, expected)
            # Exercise both directions of extrema and each insertion override
            # against a deliberately different series policy.
            ts_seed(c, 'o-' + policy, [(100, 7)], 'DUPLICATE_POLICY', 'last' if policy != 'last' else 'first')
            reply = c.execute('TS.ADD', 'o-' + policy, 100, 3, 'ON_DUPLICATE', policy)
            if policy == 'block':
                error_code(reply)
            else:
                assert reply == 100
            assert ts_latest(c.execute('TS.GET', 'o-' + policy)) == (100, expected)
        for policy in ('min', 'max'):
            assert c.execute('TS.ADD', policy, 100, 11) == 100
            assert ts_latest(c.execute('TS.GET', policy)) == (100, 3 if policy == 'min' else 11)
        ts_seed(c, 'default', [(5, 9)])
        error_code(c.execute('TS.ADD', 'default', 5, 1))
        assert ts_latest(c.execute('TS.GET', 'default')) == (5, 9)


def test_f12_t03():
    with Server() as server, server.client() as c:
        points = [(100, 1), (150, 2), (200, 3)]
        ts_seed(c, 'unlimited', points)
        assert ts_info(c, 'unlimited')[b'retentionTime'] == 0
        ts_assert_samples(c.execute('TS.RANGE', 'unlimited', '-', '+'), points)
        ts_seed(c, 'r', points, 'RETENTION', 50)
        ts_assert_samples(c.execute('TS.RANGE', 'r', '-', '+'), points[1:])
        error_code(c.execute('TS.ADD', 'r', 149, 9))
        assert c.execute('TS.ADD', 'r', 175, 4) == 175
        ts_assert_samples(c.execute('TS.RANGE', 'r', '-', '+'), [(150, 2), (175, 4), (200, 3)])
        assert c.execute('TS.ADD', 'r', 250, 5) == 250
        ts_assert_samples(c.execute('TS.RANGE', 'r', '-', '+'), [(200, 3), (250, 5)])
        error_code(c.execute('TS.ADD', 'r', 199, 6))
        ts_assert_samples(c.execute('TS.REVRANGE', 'r', '-', '+'), [(250, 5), (200, 3)])


def test_f12_t04():
    with Server() as server, server.client() as c:
        points = [(10, -2), (20, 4), (30, 8), (40, 4), (50, 12), (60, 6)]
        ts_seed(c, 's', points)
        for command, reverse in [('TS.RANGE', False), ('TS.REVRANGE', True)]:
            ordered = sorted(points, reverse=reverse)
            ts_assert_samples(c.execute(command, 's', 20, 50), [(t, v) for t, v in ordered if 20 <= t <= 50])
            args = ('FILTER_BY_TS', 10, 20, 30, 40, 50, 'FILTER_BY_VALUE', 4, 8)
            expected = [(t, v) for t, v in ordered if t in {10, 20, 30, 40, 50} and 4 <= v <= 8]
            ts_assert_samples(c.execute(command, 's', '-', '+', *args), expected)
            if not reverse:
                ts_assert_samples(c.execute(command, 's', '-', '+', 'COUNT', 3), ordered[:3])
        assert c.execute('TS.DEL', 's', 20, 40) == 3
        ts_assert_samples(c.execute('TS.RANGE', 's', '-', '+'), [(10, -2), (50, 12), (60, 6)])
        assert c.execute('TS.DEL', 's', 21, 39) == 0
        for bound in (-1, 'bad'):
            error_code(c.execute('TS.RANGE', 's', bound, 100))


def test_f12_t05():
    with Server() as server, server.client() as c:
        points = [(101, 2), (105, 4), (109, 9), (110, 6), (114, 10), (118, 14), (141, 3), (145, 7)]
        ts_seed(c, 's', points)
        kinds = ('avg', 'sum', 'min', 'max', 'range', 'count', 'first', 'last', 'std.p', 'std.s', 'var.p', 'var.s')
        for kind in kinds:
            expected = [(t, ts_arithmetic(kind, [v for stamp, v in points if t <= stamp < t+10])) for t in (100, 110, 140)]
            ts_assert_samples(c.execute('TS.RANGE', 's', '-', '+', 'AGGREGATION', kind, 10), expected)
        for location, offset in [('START', 0), ('MID', 5), ('END', 10)]:
            groups = {}
            for t, v in points:
                bucket = 3 + ((t-3)//10)*10
                groups.setdefault(bucket, []).append(v)
            expected = [(t+offset, sum(v)) for t, v in sorted(groups.items())]
            ts_assert_samples(c.execute('TS.RANGE', 's', '-', '+', 'AGGREGATION', 'sum', 10,
                                        'ALIGN', 3, 'BUCKETTIMESTAMP', location), expected)
        # Filter first: values excluded here must not enter a bucket's sum.
        args = ('FILTER_BY_TS', 101, 105, 109, 110, 114, 118, 141, 145,
                'FILTER_BY_VALUE', 4, 10, 'AGGREGATION', 'sum', 10)
        expected = [(100, 13), (110, 16), (140, 7)]
        ts_assert_samples(c.execute('TS.RANGE', 's', '-', '+', *args), expected)
        ts_assert_samples(c.execute('TS.REVRANGE', 's', '-', '+', *args), expected[::-1])
        # The original's aggregate COUNT is dependable for one sample per bucket.
        ts_seed(c, 'sparse', [(101, 3), (111, 7), (141, 11)])
        ts_assert_samples(c.execute('TS.RANGE', 'sparse', '-', '+', 'AGGREGATION', 'sum', 10,
                                    'COUNT', 2), [(100, 3), (110, 7)])
        for duration in (0, -1, 'bad'):
            error_code(c.execute('TS.RANGE', 's', '-', '+', 'AGGREGATION', 'sum', duration))


def test_f12_t06():
    with Server() as server, server.client() as c:
        for key in ('src', 'dst', 'mean', 'other', 'tail', 'up'):
            ts_seed(c, key, [])
        for src, dst in [('src', 'src'), ('missing', 'dst'), ('src', 'missing')]:
            error_code(c.execute('TS.CREATERULE', src, dst, 'AGGREGATION', 'sum', 10))
        assert c.execute('TS.CREATERULE', 'src', 'dst', 'AGGREGATION', 'sum', 10) == b'OK'
        assert c.execute('TS.CREATERULE', 'src', 'mean', 'AGGREGATION', 'avg', 10) == b'OK'
        # A receiving source, receiving destination, and downstream destination.
        for src, dst in [('dst', 'tail'), ('other', 'dst'), ('up', 'src')]:
            error_code(c.execute('TS.CREATERULE', src, dst, 'AGGREGATION', 'sum', 10))
        for t, v in [(1, 2), (4, 5), (9, 8)]:
            assert c.execute('TS.ADD', 'src', t, v) == t
        ts_assert_samples(c.execute('TS.RANGE', 'dst', '-', '+'), [])
        ts_assert_samples(c.execute('TS.RANGE', 'mean', '-', '+'), [])
        assert c.execute('TS.ADD', 'src', 10, 11) == 10
        ts_wait_samples(c, 'dst', [(0, 15)])
        ts_wait_samples(c, 'mean', [(0, 5)])
        assert c.execute('TS.ADD', 'src', 15, 13) == 15
        ts_assert_samples(c.execute('TS.RANGE', 'dst', '-', '+'), [(0, 15)])
        assert c.execute('TS.ADD', 'src', 20, 17) == 20
        ts_wait_samples(c, 'dst', [(0, 15), (10, 24)])
        ts_wait_samples(c, 'mean', [(0, 5), (10, 12)])
        ts_assert_samples(c.execute('TS.RANGE', 'src', '-', '+'), [(1, 2), (4, 5), (9, 8), (10, 11), (15, 13), (20, 17)])


def test_f12_t07():
    with Server() as server, server.client() as c:
        labels = {'a': {'kind': 'cpu', 'site': 'east', 'rack': 'r1'},
                  'b': {'kind': 'cpu', 'site': 'west', 'rack': 'r2'},
                  'c': {'kind': 'cpu', 'site': 'east'},
                  'd': {'kind': 'mem', 'site': 'east', 'rack': 'r1'}}
        for i, (key, fields) in enumerate(labels.items()):
            ts_seed(c, key, [(100, i+1), (200, i+5)], 'LABELS',
                    *[item for pair in fields.items() for item in pair])
        queries = [(('kind=cpu',), {'a', 'b', 'c'}),
                   (('kind=cpu', 'site!=east'), {'b'}),
                   (('kind=cpu', 'rack!='), {'a', 'b'}),
                   (('kind=cpu', 'rack='), {'c'}),
                   (('kind=cpu', 'site=(east,west)'), {'a', 'b', 'c'}),
                   (('kind=cpu', 'site!=(west)'), {'a', 'c'}),
                   (('kind=cpu', 'site=east', 'rack=r1'), {'a'})]
        for predicates, keys in queries:
            expected = {key.encode() for key in keys}
            assert set(c.execute('TS.QUERYINDEX', *predicates)) == expected
            result = ts_multi(c.execute('TS.MGET', 'WITHLABELS', 'FILTER', *predicates))
            assert set(result) == expected
            for key in keys:
                fields, point = result[key.encode()]
                assert fields == {k.encode(): v.encode() for k, v in labels[key].items()}
                assert ts_latest(point) == (200, list(labels).index(key)+5)
        result = ts_multi(c.execute('TS.MGET', 'SELECTED_LABELS', 'site', 'FILTER', 'kind=cpu'))
        assert set(result) == {b'a', b'b', b'c'}
        for key, (fields, point) in result.items():
            assert fields == {b'site': labels[key.decode()]['site'].encode()}
        for command in ('TS.MRANGE', 'TS.MREVRANGE'):
            result = ts_multi(c.execute(command, 100, 200, 'WITHLABELS', 'FILTER', 'kind=cpu', 'site=east'))
            assert set(result) == {b'a', b'c'}
            for key, (fields, points) in result.items():
                i = list(labels).index(key.decode())
                expected = [(100, i+1), (200, i+5)]
                ts_assert_samples(points, expected if command == 'TS.MRANGE' else expected[::-1])
                assert fields == {k.encode(): v.encode() for k, v in labels[key.decode()].items()}
        for command in [('TS.QUERYINDEX', 'site!=west'), ('TS.MGET', 'FILTER', 'rack!='),
                        ('TS.MRANGE', '-', '+', 'FILTER', 'rack=')]:
            error_code(c.execute(*command))
        assert c.execute('TS.ALTER', 'a', 'LABELS', 'kind', 'io', 'site', 'south') == b'OK'
        for predicates, expected in [(('kind=cpu',), {b'b', b'c'}),
                                     (('site=east',), {b'c', b'd'}),
                                     (('site=south',), {b'a'}),
                                     (('rack=r1',), {b'd'})]:
            assert set(c.execute('TS.QUERYINDEX', *predicates)) == expected
            assert set(ts_multi(c.execute('TS.MGET', 'FILTER', *predicates))) == expected
        result = ts_multi(c.execute('TS.MGET', 'WITHLABELS', 'FILTER', 'kind=io'))
        assert set(result) == {b'a'}
        assert result[b'a'][0] == {b'kind': b'io', b'site': b'south'}
        assert ts_latest(result[b'a'][1]) == (200, 5)
    with Server({'cluster-enabled': 'yes'}) as server, server.client() as c:
        ts_cluster(c, server)
        ts_seed(c, 'plain', [(10, 2)])
        error_code(c.execute('TS.CREATE', 'labeled', 'LABELS', 'kind', 'cpu'))
        assert c.execute('EXISTS', 'labeled') == 0
        error_code(c.execute('TS.ALTER', 'plain', 'RETENTION', 20, 'LABELS', 'kind', 'cpu'))
        fields = ts_info(c, 'plain')
        assert fields[b'labels'] == [] and fields[b'retentionTime'] == 0
        assert c.execute('TS.ALTER', 'plain', 'RETENTION', 30) == b'OK'
        assert ts_info(c, 'plain')[b'retentionTime'] == 30
        for command in [('TS.QUERYINDEX', 'kind=cpu'), ('TS.MGET', 'FILTER', 'kind=cpu'),
                        ('TS.MRANGE', '-', '+', 'FILTER', 'kind=cpu'),
                        ('TS.MREVRANGE', '-', '+', 'FILTER', 'kind=cpu')]:
            error_code(c.execute(*command))
        assert ts_latest(c.execute('TS.GET', 'plain')) == (10, 2)


def test_f12_t08():
    with Server() as server, server.client() as c:
        series = {'a': ('east', [(100, 2), (200, 4)]),
                  'b': ('east', [(100, 8), (200, 10), (300, 3)]),
                  'c': ('east', [(100, 14), (200, 16), (300, 7)]),
                  'd': ('west', [(100, 20), (200, 30)]),
                  'e': ('west', [(100, 40), (200, 50)]),
                  'no-group': (None, [(100, 1000), (200, 2000)])}
        for key, (group, points) in series.items():
            options = ['LABELS', 'kind', 'load'] + (['site', group] if group else [])
            ts_seed(c, key, points, *options)
        for reducer in ('avg', 'sum', 'min', 'max', 'range', 'count', 'std.p', 'std.s', 'var.p', 'var.s'):
            for command in ('TS.MRANGE', 'TS.MREVRANGE'):
                result = ts_multi(c.execute(command, '-', '+', 'FILTER', 'kind=load',
                                            'GROUPBY', 'site', 'REDUCE', reducer))
                assert set(result) == {b'site=east', b'site=west'}
                for group in ('east', 'west'):
                    buckets = {}
                    for site, points in series.values():
                        if site == group:
                            for t, v in points:
                                buckets.setdefault(t, []).append(v)
                    expected = [(t, ts_arithmetic(reducer, v)) for t, v in sorted(buckets.items(), reverse=command == 'TS.MREVRANGE')]
                    ts_assert_samples(result[('site='+group).encode()][1], expected)


def test_f12_t09():
    with Server() as server, server.client() as c:
        assert c.execute('TS.INCRBY', 'missing', 5, 'TIMESTAMP', 100) == 100
        assert ts_latest(c.execute('TS.GET', 'missing')) == (100, 5)
        assert c.execute('TS.DECRBY', 'negative', 3, 'TIMESTAMP', 100) == 100
        assert ts_latest(c.execute('TS.GET', 'negative')) == (100, -3)
        for command, initial in [('TS.INCRBY', 4), ('TS.DECRBY', -4)]:
            ts_seed(c, command, [])
            assert c.execute(command, command, 4, 'TIMESTAMP', 100) == 100
            assert ts_latest(c.execute('TS.GET', command)) == (100, initial)
        for policy in ('block', 'first', 'last', 'min', 'max', 'sum'):
            ts_seed(c, policy, [(100, 10), (200, 20)], 'DUPLICATE_POLICY', policy)
            assert c.execute('TS.INCRBY', policy, 3, 'TIMESTAMP', 200) == 200
            assert ts_latest(c.execute('TS.GET', policy)) == (200, 23)
            assert c.execute('TS.DECRBY', policy, 5, 'TIMESTAMP', 250) == 250
            ts_assert_samples(c.execute('TS.RANGE', policy, '-', '+'), [(100, 10), (200, 23), (250, 18)])
            for command in ('TS.INCRBY', 'TS.DECRBY'):
                error_code(c.execute(command, policy, 99, 'TIMESTAMP', 249))
            assert ts_latest(c.execute('TS.GET', policy)) == (250, 18)
        for command, value in [('TS.INCRBY', 6), ('TS.DECRBY', -6)]:
            key = 'now-' + command
            timestamp = ts_current(c, command, key, 6)
            assert ts_latest(c.execute('TS.GET', key)) == (timestamp, value)
            later = ts_current(c, command, key, 6)
            assert later >= timestamp
            assert ts_latest(c.execute('TS.GET', key)) == (later, 2 * value)
