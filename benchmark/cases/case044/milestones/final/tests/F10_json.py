# feature: F10
"""JSON documents, composed paths, typed edits and merge-patch acceptance."""
from collections import Counter

from F01_helpers import Server, error_code, config_value
from F10_helpers import json_set, json_get
from _helpers import parse_json


def test_f10_t01():
    with Server() as server, server.client() as c:
        values = [{"name": "a", "items": [1, True, None, {"name": "b"}]},
                  [3, "x"], "hello\nworld", 17, 1.25, True, False, None]
        for i, value in enumerate(values):
            json_set(c, str(i), value)
            assert json_get(c, str(i)) == value
            assert json_get(c, str(i), '$') == [value]
        assert json_get(c, '0', '$.items[3].name') == ['b']
        assert json_get(c, '0', '$.items[-1].name') == ['b']
        assert json_get(c, '0', '$.items[*]') == [1, True, None, {"name": "b"}]
        assert set(json_get(c, '0', '$..name')) == {'a', 'b'}
        json_set(c, 'obj', {'x': {'v': 3}, 'y': {'v': 8}})
        assert sorted(json_get(c, 'obj', '$.*.v')) == [3, 8]
        for invalid in ('{"x":', '[1,', 'not-json'):
            error_code(c.execute('JSON.SET', '0', '$', invalid))
            assert json_get(c, '0') == values[0]
        for path in ('$.items[', '$['):
            error_code(c.execute('JSON.GET', '0', path))
            error_code(c.execute('JSON.SET', '0', path, '4'))
            assert json_get(c, '0') == values[0]


def test_f10_t02():
    with Server() as server, server.client() as c:
        json_set(c, 'a', {'parent': {}, 'items': [1, 2, 3]})
        json_set(c, 'a', 9, '$.parent.new')
        json_set(c, 'a', 7, '$.items[1]')
        assert json_get(c, 'a') == {'parent': {'new': 9}, 'items': [1, 7, 3]}
        assert c.execute('JSON.MSET', 'a', '$.parent.new', '11', 'b', '$', '{"v":4}',
                         'd', '$', '{"v":null}') == b'OK'
        result = c.execute('JSON.MGET', 'b', 'd', 'missing', '$.v')
        assert [parse_json(v) if v is not None else 'ABSENT' for v in result] == [[4], [None], 'ABSENT']
        assert json_get(c, 'a', '$.parent.new') == [11]
        error_code(c.execute('JSON.SET', 'missing', '$.x', '1'))
        assert c.execute('EXISTS', 'missing') == 0
        assert c.execute('JSON.DEL', 'a', '$.items[1]') == 1
        assert json_get(c, 'a', '$.items') == [[1, 3]]
        json_set(c, 'a', 12, '$.parent.other')
        assert c.execute('JSON.DEL', 'a', '$.parent.*') == 2
        assert json_get(c, 'a', '$.parent') == [{}]
        json_set(c, 'a', 8, '$.items[*]')
        assert json_get(c, 'a', '$.items') == [[8, 8]]
        assert c.execute('JSON.DEL', 'a', '$') == 1
        assert c.execute('EXISTS', 'a') == 0
        assert c.execute('JSON.GET', 'a') is None


def test_f10_t03():
    with Server() as server, server.client() as c:
        json_set(c, 'j', [{"z": 1, "a": 2}, [1, 2], 'abc', 4, 2.5, True, None])
        assert c.execute('JSON.TYPE', 'j', '$[*]') == [b'object', b'array', b'string', b'integer', b'number', b'boolean', b'null']
        assert [set(v) if v is not None else None for v in c.execute('JSON.OBJKEYS', 'j', '$[*]')] == [{b'a', b'z'}, None, None, None, None, None, None]
        assert c.execute('JSON.OBJLEN', 'j', '$[*]') == [2, None, None, None, None, None, None]
        assert c.execute('JSON.ARRLEN', 'j', '$[*]') == [None, 2, None, None, None, None, None]
        assert c.execute('JSON.STRLEN', 'j', '$[*]') == [None, None, 3, None, None, None, None]
        assert json_get(c, 'j', '$[6]') == [None]
        assert json_get(c, 'j', '$[99]') == []
        assert c.execute('JSON.TYPE', 'j', '$[99]') == []
        assert c.execute('JSON.GET', 'absent', '$') is None


def test_f10_t04():
    with Server() as server, server.client() as c:
        # Each edit selects multiple compatible values and an incompatible one.
        scenarios = [
            ('JSON.STRAPPEND', ['a', 5, 'bc'], ('"!"',), [2, None, 3], ['a!', 5, 'bc!'], False),
            ('JSON.ARRAPPEND', [[1], False, []], ('2', 'null'), [3, None, 2], [[1, 2, None], False, [2, None]], False),
            ('JSON.TOGGLE', [True, 5, False], (), [0, None, 1], [False, 5, True], False),
            ('JSON.NUMINCRBY', [2, 'x', 1.5], ('3',), [5, None, 4.5], [5, 'x', 4.5], True),
            ('JSON.NUMMULTBY', [2, 'x', 1.5], ('-2',), [-4, None, -3], [-4, 'x', -3], True),
            ('JSON.ARRINSERT', [[1, 3], 'x', [4, 6]], (1, '2'), [3, None, 3], [[1, 2, 3], 'x', [4, 2, 6]], False),
            ('JSON.ARRPOP', [[1, 3], 'x', [4, 6]], (), [3, None, 6], [[1], 'x', [4]], 'elements'),
            ('JSON.ARRTRIM', [[1, 2, 3], 'x', [4, 5, 6]], (1, 1), [1, None, 1], [[2], 'x', [5]], False),
            ('JSON.ARRINDEX', [[1, 2], 'x', [2, 3]], ('2',), [1, None, 0], [[1, 2], 'x', [2, 3]], False),
        ]
        assert c.execute('SET', 'plain', 'ordinary') == b'OK'
        for command, initial, args, expected, final, encoding in scenarios:
            json_set(c, 'j', initial)
            reply = c.execute(command, 'j', '$[*]', *args)
            if encoding is True:
                reply = parse_json(reply)
            elif encoding == 'elements':
                reply = [parse_json(v) if v is not None else None for v in reply]
            # Mutation traversal order is not a promise; document positions
            # independently establish which matches were actually changed.
            assert Counter(reply) == Counter(expected), (command, reply)
            assert json_get(c, 'j') == final, command
            failure = error_code(c.execute(command, 'plain', '$[*]', *args))
            assert b'WRONGTYPE' in failure.data.split(), failure
            assert c.execute('GET', 'plain') == b'ordinary'


def test_f10_t05():
    with Server() as server, server.client() as c:
        for index, expected in [(0, [8, 9, 1, 2, 3]), (-3, [8, 9, 1, 2, 3]),
                                (-1, [1, 2, 8, 9, 3]), (3, [1, 2, 3, 8, 9]),
                                (4, [1, 2, 3]), (-4, [1, 2, 3])]:
            json_set(c, 'a', [1, 2, 3])
            assert c.execute('JSON.ARRINSERT', 'a', '$', index, '8', '9') == [5 if len(expected) == 5 else None]
            assert json_get(c, 'a') == expected
        for args, expected, remaining in [((), 3, [1, 2]), ((99,), 3, [1, 2]),
                                           ((-99,), 1, [2, 3]), ((-2,), 2, [1, 3])]:
            json_set(c, 'a', [1, 2, 3])
            assert [parse_json(v) for v in c.execute('JSON.ARRPOP', 'a', '$', *args)] == [expected]
            assert json_get(c, 'a') == remaining
        json_set(c, 'a', [])
        assert c.execute('JSON.ARRPOP', 'a') == [None]
        for start, end, expected in [(1, 2, [1, 2]), (-3, -1, [1, 2, 3]), (-99, 99, [0, 1, 2, 3]), (3, 1, []), (9, 12, [])]:
            json_set(c, 'a', [0, 1, 2, 3])
            assert c.execute('JSON.ARRTRIM', 'a', '$', start, end) == [len(expected)]
            assert json_get(c, 'a') == expected
        json_set(c, 'a', [1, 2, 1, {'x': 3}, 2])
        for needle, bounds, expected in [('1', (), 0), ('1', (1, 0), 2), ('2', (0, 1), -1),
                                          ('2', (-99, 99), 1), ('2', (99, 0), 4),
                                          ('1', (-3, -1), 2), ('{"x":3}', (), 3), ('9', (), -1)]:
            assert c.execute('JSON.ARRINDEX', 'a', '$', needle, *bounds) == [expected]


def test_f10_t06():
    with Server() as server, server.client() as c:
        initial = [{'a': 1}, [1, 2], 7, -2.5, {}, [], 0, 'keep', True, None]
        json_set(c, 'j', initial)
        assert c.execute('JSON.CLEAR', 'j', '$[*]') == 4
        assert json_get(c, 'j') == [{}, [], 0, 0, {}, [], 0, 'keep', True, None]
        assert c.execute('JSON.CLEAR', 'j', '$[*]') == 0
        assert c.execute('JSON.CLEAR', 'j', '$') == 1
        assert json_get(c, 'j') == []
        assert c.execute('EXISTS', 'j') == 1
        assert c.execute('JSON.DEL', 'j') == 1
        assert c.execute('EXISTS', 'j') == 0


def test_f10_t07():
    # Independent RFC 7396 Appendix A vectors: arrays replace; null deletes
    # object members; scalar patches replace the whole target.
    vectors = [(' {"a":"b"}', '{"a":"c"}', {'a': 'c'}),
               ('{"a":"b"}', '{"b":"c"}', {'a': 'b', 'b': 'c'}),
               ('{"a":"b","b":"c"}', '{"a":null}', {'b': 'c'}),
               ('{"a":["b"]}', '{"a":"c"}', {'a': 'c'}),
               ('{"a":"c"}', '{"a":["b"]}', {'a': ['b']}),
               ('{"a":{"b":"c"}}', '{"a":{"b":"d","c":null}}', {'a': {'b': 'd'}}),
               ('["a","b"]', '["c","d"]', ['c', 'd']),
               ('{"a":"b"}', 'null', None), ('{"a":"foo"}', '"bar"', 'bar'),
               ('null', '{"a":{"bb":{"ccc":null}}}', {'a': {'bb': {}}})]
    with Server() as server, server.client() as c:
        for target, patch, expected in vectors:
            assert c.execute('JSON.SET', 'j', '$', target) == b'OK'
            assert c.execute('JSON.MERGE', 'j', '$', patch) == b'OK'
            assert json_get(c, 'j') == expected
        json_set(c, 'j', {'rows': [{'a': 1, 'b': 2}, {'a': 3}], 'keep': 8})
        assert c.execute('JSON.MERGE', 'j', '$.rows[*]', '{"a":null,"c":4}') == b'OK'
        assert json_get(c, 'j') == {'rows': [{'b': 2, 'c': 4}, {'c': 4}], 'keep': 8}
        assert c.execute('JSON.MERGE', 'j', '$.rows[0]', 'null') == b'OK'
        assert json_get(c, 'j') == {'rows': [{'c': 4}], 'keep': 8}
        assert c.execute('JSON.MERGE', 'j', '$.keep', 'null') == b'OK'
        assert json_get(c, 'j') == {'rows': [{'c': 4}]}


def test_f10_t08():
    for settings, limit in [({}, 1024), ({'json-max-nesting-depth': '7'}, 7),
                             ({'json-max-nesting-depth': '13'}, 13)]:
        with Server(settings) as server, server.client() as c:
            assert int(config_value(c, 'json-max-nesting-depth')) == limit
            # Read the selected leaf, avoiding a depth limit in the test's own
            # JSON decoder and making admission more than a reported setting.
            for depth in (limit - 1, limit):
                document = '[' * depth + '23' + ']' * depth
                assert c.execute('JSON.SET', 'j', '$', document) == b'OK'
                assert json_get(c, 'j', '$' + '[0]' * depth) == [23]
            too_deep = '[' * (limit + 1) + '24' + ']' * (limit + 1)
            error_code(c.execute('JSON.SET', 'j', '$', too_deep))
            assert json_get(c, 'j', '$' + '[0]' * limit) == [23]
            # Mixed objects and arrays count as containers alike.
            document = '{"a":' * limit + '25' + '}' * limit
            assert c.execute('JSON.SET', 'obj', '$', document) == b'OK'
            assert json_get(c, 'obj', '$' + '.a' * limit) == [25]
            error_code(c.execute('JSON.SET', 'obj', '$', '{"a":' + document + '}'))
