# feature: F13
"""Search lifecycle, query languages, live indexing and geometric selection."""
import math
import random
from F01_helpers import Server, error_code
from F05_helpers import hash_pairs
from F10_helpers import json_set, json_get
from F13_helpers import (search_rows, search_ids, vector_index, vector_docs,
                         vector_blob, restart_search_server)
from _helpers import wait_until


def test_f13_t01():
    with Server() as s:
        with s.client() as c:
            assert c.execute('FT.CREATE', 'allhash', 'SCHEMA', 'tag', 'TAG', 'n', 'NUMERIC') == b'OK'
            assert c.execute('FT.CREATE', 'jsonidx', 'ON', 'JSON', 'PREFIX', 2, 'a:', 'b:', 'SCHEMA', 'tag', 'TAG') == b'OK'
            vector_index(c, 'vidx', 'COSINE', 0.2)
            c.execute('HSET', 'outside', 'tag', 'hash', 'n', 7)
            c.execute('HSET', 'h:hash', 'tag', 'hash')
            c.execute('HSET', 'a:wrongtype', 'tag', 'hash')
            for key in ('a:j', 'b:j', 'c:j'):
                json_set(c, key, {'tag': 'json'})
            error_code(c.execute('FT.CREATE', 'allhash', 'SCHEMA', 'x', 'TAG'))
        for restarted in (False, True):
            if restarted:
                restart_search_server(s)
            with s.client() as c:
                assert set(c.execute('FT._LIST')) == {b'allhash', b'jsonidx', b'vidx'}
                for name, kind, prefixes in [('allhash', b'hash', []), ('jsonidx', b'ReJSON-RL', [b'a:', b'b:'])]:
                    info = hash_pairs(c.execute('FT.INFO', name))
                    assert info[b'index_name'] == name.encode()
                    definition = hash_pairs(info[b'index_definition'])
                    assert definition[b'key_type'] == kind
                    assert set(definition[b'prefixes']) == set(prefixes)
                    fields = {hash_pairs(f)[b'identifier']: hash_pairs(f) for f in info[b'fields']}
                    assert fields[b'tag'][b'type'] == b'tag'
                    if name == 'allhash':
                        assert fields[b'n'][b'type'] == b'numeric'
                vector = {hash_pairs(f)[b'identifier']: hash_pairs(f) for f in hash_pairs(c.execute('FT.INFO', 'vidx'))[b'fields']}[b'v']
                assert vector[b'identifier'] == b'v' and vector[b'type'] == b'vector'
                properties = hash_pairs(vector[b'properties'])
                assert properties[b'vector_type'] == b'FLOAT64'
                assert properties[b'dim'] == 2
                assert properties[b'distance_metric'] == b'COSINE'
                assert float(properties[b'epsilon']) == 0.2
                assert set(search_ids(c, 'FT.SEARCH', 'allhash', '@tag:{hash}')) == {b'outside', b'h:hash'}
                assert set(search_ids(c, 'FT.SEARCH', 'jsonidx', '@tag:{json}')) == {b'a:j', b'b:j'}
        with s.client() as c:
            for name in ('allhash', 'jsonidx', 'vidx'):
                assert c.execute('FT.DROPINDEX', name) == b'OK'
            for command in [('FT.INFO', 'allhash'), ('FT.SEARCH', 'allhash', '*'), ('FT.DROPINDEX', 'allhash')]:
                error_code(c.execute(*command))
        restart_search_server(s)
        with s.client() as c:
            assert c.execute('FT._LIST') == []


def test_f13_t02():
    with Server() as s, s.client() as c:
        for name, options, value in [('plain', (), 'Red,Blue'), ('custom', ('SEPARATOR', ';'), 'Red;Blue'), ('sensitive', ('CASESENSITIVE',), 'Red,Blue')]:
            assert c.execute('FT.CREATE', name, 'PREFIX', 1, name + ':', 'SCHEMA', 'tag', 'TAG', *options) == b'OK'
            c.execute('HSET', name + ':1', 'tag', value)
            c.execute('HSET', name + ':2', 'tag', 'Green')
            assert search_ids(c, 'FT.SEARCH', name, '@tag:{Red}') == [(name + ':1').encode()]
            assert search_ids(c, 'FT.SEARCH', name, '@tag:{red}') == ([] if name == 'sensitive' else [(name + ':1').encode()])
            expected = {b'Red', b'Blue', b'Green'} if name == 'sensitive' else {b'red', b'blue', b'green'}
            tags = c.execute('FT.TAGVALS', name, 'tag')
            assert isinstance(tags, list) and all(isinstance(tag, bytes) for tag in tags), tags
            # Case-insensitive tag identity does not prescribe display casing.
            if name != 'sensitive':
                tags = [tag.lower() for tag in tags]
            assert len(tags) == len(expected) and set(tags) == expected
        for i, sep in enumerate(('', '::')):
            error_code(c.execute('FT.CREATE', 'bad' + str(i), 'SCHEMA', 'tag', 'TAG', 'SEPARATOR', sep))


def test_f13_t03():
    with Server() as s, s.client() as c:
        c.execute('FT.CREATE', 'q', 'PREFIX', 1, 'q:', 'SCHEMA', 'tag', 'TAG', 'n', 'NUMERIC')
        for i in range(14):
            c.execute('HSET', f'q:{i}', 'tag', 'even' if i % 2 == 0 else 'odd', 'n', i, 'extra', 'hidden')
        for command in [('FT.SEARCH', 'q', '*', 'DIALECT', 2), ('FT.SEARCHSQL', 'select * from q')]:
            rows = search_rows(c, *command)
            assert {k for k, _ in rows} == {f'q:{i}'.encode() for i in range(14)}
            for key, fields in rows:
                i = int(key.split(b':')[1])
                assert fields == {b'tag': b'even' if i % 2 == 0 else b'odd', b'n': str(i).encode()}
        selections = [('@n:[3 6]', 'n >= 3 and n <= 6', {3, 4, 5, 6}),
                      ('@n:[(3 (6]', 'n > 3 and n < 6', {4, 5}),
                      ('@tag:{even} @n:[3 8]', 'tag hastag "even" and n >= 3 and n <= 8', {4, 6, 8}),
                      ('(@n:[0 1] | @n:[12 13])', '(n <= 1 or n >= 12)', {0, 1, 12, 13}),
                      ('-@tag:{even}', 'not tag hastag "even"', set(range(1, 14, 2)))]
        for redis, sql, expected in selections:
            for args in [('FT.SEARCH', 'q', redis, 'DIALECT', 2), ('FT.SEARCHSQL', 'select * from q where ' + sql)]:
                assert set(search_ids(c, *args)) == {f'q:{i}'.encode() for i in expected}
        for direction, expected in [('ASC', [3, 4, 5]), ('DESC', [10, 9, 8])]:
            for args in [('FT.SEARCH', 'q', '*', 'RETURN', 1, 'n', 'SORTBY', 'n', direction, 'LIMIT', 3, 3),
                         ('FT.SEARCHSQL', f'select n from q order by n {direction.lower()} limit 3, 3')]:
                assert search_rows(c, *args) == [(f'q:{i}'.encode(), {b'n': str(i).encode()}) for i in expected]


def test_f13_t04():
    with Server() as s, s.client() as c:
        for kind in ('HASH', 'JSON'):
            name = kind.lower()
            c.execute('FT.CREATE', name, 'ON', kind, 'PREFIX', 1, name + ':', 'SCHEMA', 'tag', 'TAG', 'n', 'NUMERIC')
            def put(i, tag, n):
                key = f'{name}:{i}'
                if kind == 'JSON':
                    json_set(c, key, {'tag': tag, 'n': n})
                else:
                    c.execute('HSET', key, 'tag', tag, 'n', n)
            put(0, 'old', 1)
            put(1, 'old', 2)
            assert set(search_ids(c, 'FT.SEARCH', name, '@tag:{old}')) == {f'{name}:0'.encode(), f'{name}:1'.encode()}
            put(0, 'new', 9)
            assert search_rows(c, 'FT.SEARCH', name, '@tag:{new} @n:[9 9]') == [(f'{name}:0'.encode(), {b'tag': b'new', b'n': b'9'})]
            assert search_ids(c, 'FT.SEARCH', name, '@tag:{old}') == [f'{name}:1'.encode()]
            assert search_ids(c, 'FT.SEARCH', name, '@tag:{old} @n:[0 100]') == [f'{name}:1'.encode()]
            assert c.execute('PEXPIRE', f'{name}:1', 100) == 1
            wait_until(lambda remaining: search_ids(c, 'FT.SEARCH', name, '@tag:{old} @n:[0 100]', timeout=remaining) == [], timeout=5, description='expired document excluded by current-field predicate')
            assert c.execute('DEL', f'{name}:0') == 1
            assert search_ids(c, 'FT.SEARCH', name, '@tag:{new}') == []
            put(2, 'kept', 12)
            assert c.execute('FT.DROPINDEX', name) == b'OK'
            if kind == 'JSON':
                assert json_get(c, f'{name}:2') == {'tag': 'kept', 'n': 12}
            else:
                assert hash_pairs(c.execute('HGETALL', f'{name}:2')) == {b'tag': b'kept', b'n': b'12'}


def test_f13_t05():
    # Independently computed geometry for q=(1,0): unique distances for each metric.
    vectors = [[1, 0], [2, 1], [0, 2], [-2, 1], [4, 3], [0.5, 1]]
    orders = {'L2': [0, 5, 1, 2, 3, 4], 'COSINE': [0, 1, 4, 5, 2, 3], 'IP': [4, 1, 0, 5, 2, 3]}
    with Server() as s, s.client() as c:
        for metric in orders:
            vector_index(c, metric.lower(), metric)
            vector_index(c, 'five' + metric.lower(), metric, dimension=5)
        for metric, order in orders.items():
            name = metric.lower()
            vector_docs(c, name, vectors)
            for count in (3, 9):
                expected = [f'{name}:{i}'.encode() for i in order[:count]]
                assert search_ids(c, 'FT.SEARCHSQL', f'select n from {name} order by v <-> [1,0] limit {count}') == expected
                assert search_ids(c, 'FT.SEARCH', name, f'*=>[KNN {count} @v $q]', 'PARAMS', 2, 'q', vector_blob([1, 0])) == expected

        # Fresh coordinates and two queries expose fixed rankings, stale query
        # results, and distance calculations that drop later components.
        rng = random.SystemRandom()
        vectors = [[rng.uniform(-5, 5) for _ in range(5)] for _ in range(9)]
        queries = [[rng.uniform(-5, 5) for _ in range(5)] for _ in range(2)]
        for metric in ('L2', 'COSINE', 'IP'):
            name = 'five' + metric.lower()
            vector_docs(c, name, vectors)
            for query in queries:
                dot = lambda v: sum(x*y for x, y in zip(v, query))
                distances = [math.dist(v, query) if metric == 'L2' else
                             -dot(v) if metric == 'IP' else
                             1-dot(v)/(math.hypot(*v)*math.hypot(*query)) for v in vectors]
                literal = '[' + ','.join(map(repr, query)) + ']'
                for count in (4, 12):
                    for args in [('FT.SEARCHSQL', f'select n from {name} order by v <-> {literal} limit {count}'),
                                 ('FT.SEARCH', name, f'*=>[KNN {count} @v $q]', 'PARAMS', 2, 'q', vector_blob(query))]:
                        ids = search_ids(c, *args)
                        lookup = {f'{name}:{i}'.encode(): distance for i, distance in enumerate(distances)}
                        assert all(key in lookup for key in ids), ids
                        assert [lookup[key] for key in ids] == sorted(distances)[:count]


def test_f13_t06():
    with Server() as s, s.client() as c:
        vector_index(c, 'large', 'L2')
        for metric in ('L2', 'COSINE'):
            for epsilon in (None, 0, 0.2):
                name = metric.lower() + str(epsilon).replace('.', '')
                vector_index(c, name, metric, epsilon)
        for metric in ('L2', 'COSINE'):
            for epsilon in (None, 0, 0.2):
                name = metric.lower() + str(epsilon).replace('.', '')
                vectors = [[1, 0], [1, 0.5], [0, 1], [-1, 0], [2, 0]]
                if metric == 'L2' and epsilon is None:
                    vectors += [[100000001, 0], [100000002, 0], [100000000, 0]]
                vector_docs(c, name, vectors)
                distances = [math.dist([1, 0], v) if metric == 'L2' else 1 - v[0] / math.hypot(*v) for v in vectors]
                threshold = 1
                tolerance = 0.01 if epsilon is None else epsilon
                required = {f'{name}:{i}'.encode() for i, d in enumerate(distances) if d < threshold}
                allowed = {f'{name}:{i}'.encode() for i, d in enumerate(distances) if d <= threshold * (1 + tolerance)}
                for args in [('FT.SEARCHSQL', f'select n from {name} where v <-> [1,0] < {threshold}'),
                             ('FT.SEARCH', name, '@v:[VECTOR_RANGE 1 $q]', 'PARAMS', 2, 'q', vector_blob([1, 0]))]:
                    actual = set(search_ids(c, *args))
                    assert required <= actual <= allowed
                for fraction in (.25, .75, 1.25):
                    allowed_fraction = {f'{name}:{i}'.encode() for i, d in enumerate(distances)
                                        if d <= fraction * (1 + tolerance)}
                    for args in [('FT.SEARCHSQL', f'select n from {name} where v <-> [1,0] < {fraction}'),
                                 ('FT.SEARCH', name, f'@v:[VECTOR_RANGE {fraction} $q]',
                                  'PARAMS', 2, 'q', vector_blob([1, 0]))]:
                        assert set(search_ids(c, *args)) <= allowed_fraction
                actual = set(search_ids(c, 'FT.SEARCHSQL', f'select n from {name} where n >= 2 and v <-> [1,0] < 1'))
                eligible = {f'{name}:{i}'.encode() for i in range(2, len(vectors))}
                assert required & eligible <= actual <= allowed & eligible
                actual = set(search_ids(c, 'FT.SEARCHSQL', f'select n from {name} where tag hastag "yes" and v <-> [1,0] < 1'))
                eligible = {f'{name}:{i}'.encode() for i in range(0, len(vectors), 2)}
                assert required & eligible <= actual <= allowed & eligible
                if metric == 'L2' and epsilon is None:
                    # All three large coordinates collapse in single precision.
                    # Two are half a unit from the query; the third is outside
                    # the default tolerated unit-distance boundary.
                    expected = {f'{name}:5'.encode(), f'{name}:6'.encode()}
                    assert set(search_ids(c, 'FT.SEARCHSQL', f'select n from {name} where v <-> [100000001.5,0] < 1')) == expected
                    assert set(search_ids(c, 'FT.SEARCH', name, '@v:[VECTOR_RANGE 1 $q]', 'PARAMS', 2, 'q', vector_blob([100000001.5, 0]))) == expected
        vectors = [[i + 1, 1] for i in range(24)]
        vector_docs(c, 'large', vectors)
        ids = search_ids(c, 'FT.SEARCHSQL', 'select n from large order by v <-> [0,0] limit 7')
        assert len(ids) <= 7
        positions = [int(key.split(b':')[1]) for key in ids]
        assert all(0 <= i < 24 for i in positions)
        assert positions == sorted(positions)
        ids = search_ids(c, 'FT.SEARCHSQL', 'select n from large where v <-> [0,0] < 8 limit 4')
        assert len(ids) <= 4
        assert all(math.hypot(*vectors[int(key.split(b':')[1])]) <= 8.08 for key in ids)


def test_f13_t07():
    with Server() as s, s.client() as c:
        vector_index(c, 'valid', 'L2')
        vector_index(c, 'cos', 'COSINE')
        bad_schemas = [('TYPE', 'FLOAT32', 'DIM', 2, 'DISTANCE_METRIC', 'L2'),
                       ('DIM', 2, 'DISTANCE_METRIC', 'L2'),
                       ('TYPE', 'FLOAT64', 'DISTANCE_METRIC', 'L2'),
                       ('TYPE', 'FLOAT64', 'DIM', 2)]
        for i, options in enumerate(bad_schemas):
            error_code(c.execute('FT.CREATE', f'bad{i}', 'SCHEMA', 'v', 'VECTOR', 'HNSW', len(options), *options))
        vector_docs(c, 'valid', [[1, 0], [2, 0]])
        sqls = ['select from valid', 'select absent from valid', 'select * from valid where absent = 3',
                'select * from valid where tag > 2', 'select * from valid where n hastag "yes"',
                'select * from valid order by v <-> [1,2,3] limit 1',
                'select * from valid where v <-> [1,0] < -1']
        sqls += ['select * from cos where v <-> [1,0] < 2.1', 'select * from cos where v <-> [1,0] < -0.1']
        for sql in sqls:
            error_code(c.execute('FT.SEARCHSQL', sql))
        for query, blob in [('@n:[', [1, 0]), ('@absent:{x}', [1, 0]), ('*=>[KNN 1 @v $q]', [1, 2, 3])]:
            error_code(c.execute('FT.SEARCH', 'valid', query, 'PARAMS', 2, 'q', vector_blob(blob)))
        assert search_ids(c, 'FT.SEARCH', 'valid', '@n:[0 0]') == [b'valid:0']
