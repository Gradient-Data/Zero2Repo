# feature: F09
import ctypes as C

from F01_build import Node
from F04_helpers import Point
from F06_helpers import traversal_tree


class Capture(C.Structure):
    _fields_ = [('node', Node), ('index', C.c_uint32)]


class Match(C.Structure):
    _fields_ = [('id', C.c_uint32), ('pattern_index', C.c_uint16),
                ('capture_count', C.c_uint16), ('captures', C.POINTER(Capture))]


def query_api(runtime):
    signatures = {
        'ts_query_new': ([C.c_void_p, C.c_char_p, C.c_uint32, C.POINTER(C.c_uint32), C.POINTER(C.c_int)], C.c_void_p),
        'ts_query_delete': ([C.c_void_p], None),
        'ts_query_cursor_new': ([], C.c_void_p),
        'ts_query_cursor_delete': ([C.c_void_p], None),
        'ts_query_cursor_exec': ([C.c_void_p, C.c_void_p, Node], None),
        'ts_query_cursor_next_match': ([C.c_void_p, C.POINTER(Match)], C.c_bool),
    }
    for unit, typ in [('byte', C.c_uint32), ('point', Point)]:
        for prefix in ('', 'containing_'):
            signatures['ts_query_cursor_set_' + prefix + unit + '_range'] = ([C.c_void_p, typ, typ], C.c_bool)
    for name, (arguments, result) in signatures.items():
        function = getattr(runtime, name)
        function.argtypes, function.restype = arguments, result


def run_matches(runtime, query, cursor, root, capture_count=2):
    runtime.ts_query_cursor_exec(cursor, query, root)
    match = Match()
    results = []
    # This source/query has exactly two possible matches. Probe exhaustion
    # once more, before dereferencing an unexpected match's capture pointer.
    for _ in range(3):
        if not runtime.ts_query_cursor_next_match(cursor, C.byref(match)):
            return sorted(results)
        assert len(results) < 2, 'Query cursor did not exhaust after its two possible matches'
        assert match.pattern_index == 0 and match.capture_count == capture_count
        results.append(tuple(sorted((c.index, runtime.ts_node_start_byte(c.node), runtime.ts_node_end_byte(c.node))
                                    for c in match.captures[:match.capture_count])))
    raise AssertionError('Query cursor failed to exhaust')


def setup_query(runtime, language):
    query_api(runtime)
    source = b'(statement item: (binding) @item value: (_) @value)'
    offset, error = C.c_uint32(), C.c_int()
    query = runtime.ts_query_new(language, source, len(source), C.byref(offset), C.byref(error))
    assert query, (offset.value, error.value)
    cursor = runtime.ts_query_cursor_new()
    assert cursor
    return query, cursor


def test_query_ranges_intersection_and_containment(tmp_path):
    with traversal_tree(tmp_path, b'let alpha = 42;\nlet beta = 7;') as (r, language, _, _, root, _, _):
        query, cursor = setup_query(r, language)
        try:
            baseline = run_matches(r, query, cursor, root)
            assert baseline == [((0, 4, 9), (1, 12, 14)), ((0, 20, 24), (1, 27, 28))]
            assert r.ts_query_cursor_set_byte_range(cursor, 13, 14)
            assert run_matches(r, query, cursor, root) == baseline[:1]
            assert r.ts_query_cursor_set_containing_point_range(cursor, Point(0, 4), Point(0, 13))
            assert run_matches(r, query, cursor, root) == []
            assert r.ts_query_cursor_set_containing_point_range(cursor, Point(0, 0), Point(0, 15))
            assert run_matches(r, query, cursor, root) == baseline[:1]
            assert r.ts_query_cursor_set_byte_range(cursor, 0, 0)
            assert r.ts_query_cursor_set_containing_point_range(cursor, Point(0, 0), Point(0, 0))
            assert r.ts_query_cursor_set_point_range(cursor, Point(1, 11), Point(1, 12))
            assert run_matches(r, query, cursor, root) == baseline[1:]
            assert r.ts_query_cursor_set_containing_byte_range(cursor, 20, 27)
            assert run_matches(r, query, cursor, root) == []
            assert r.ts_query_cursor_set_containing_byte_range(cursor, 16, 29)
            assert run_matches(r, query, cursor, root) == baseline[1:]
        finally:
            r.ts_query_cursor_delete(cursor)
            r.ts_query_delete(query)


def test_query_ranges_reject_reversed_and_keep_previous(tmp_path):
    with traversal_tree(tmp_path, b'let alpha = 42;\nlet beta = 7;') as (r, language, _, _, root, _, _):
        query, cursor = setup_query(r, language)
        try:
            baseline = run_matches(r, query, cursor, root)
            assert baseline == [((0, 4, 9), (1, 12, 14)), ((0, 20, 24), (1, 27, 28))]
            for unit in ('byte', 'point'):
                for prefix in ('', 'containing_'):
                    setter = getattr(r, 'ts_query_cursor_set_' + prefix + unit + '_range')
                    first, end, invalid, zero = ((0, 15, 16, 0) if unit == 'byte' else
                                                  (Point(0, 0), Point(0, 15), Point(1, 0), Point(0, 0)))
                    assert setter(cursor, first, end)
                    assert run_matches(r, query, cursor, root) == baseline[:1]
                    assert not setter(cursor, invalid, end)
                    assert run_matches(r, query, cursor, root) == baseline[:1]
                    assert setter(cursor, first, zero)
                    assert run_matches(r, query, cursor, root) == baseline
        finally:
            r.ts_query_cursor_delete(cursor)
            r.ts_query_delete(query)
