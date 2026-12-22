# feature: F05
import ctypes as C

from F04_helpers import Point, descendants, source_language


class Range(C.Structure):
    _fields_ = [('start_point', Point), ('end_point', Point),
                ('start_byte', C.c_uint32), ('end_byte', C.c_uint32)]


def setup_ranges(tmp_path):
    runtime, library, language = source_language(tmp_path)
    signatures = {
        'ts_parser_set_included_ranges': ([C.c_void_p, C.POINTER(Range), C.c_uint32], C.c_bool),
        'ts_parser_included_ranges': ([C.c_void_p, C.POINTER(C.c_uint32)], C.POINTER(Range)),
        'ts_tree_included_ranges': ([C.c_void_p, C.POINTER(C.c_uint32)], C.POINTER(Range)),
    }
    for name, (args, result) in signatures.items():
        function = getattr(runtime, name)
        function.argtypes, function.restype = args, result
    parser = runtime.ts_parser_new()
    assert runtime.ts_parser_set_language(parser, language)
    return runtime, library, parser


def selection(*pairs):
    return (Range * len(pairs))(*(Range(Point(0, start), Point(0, end), start, end)
                                 for start, end in pairs))


def read_ranges(runtime, owner, tree=False):
    count = C.c_uint32()
    pointer = (runtime.ts_tree_included_ranges if tree else runtime.ts_parser_included_ranges)(owner, C.byref(count))
    result = [(x.start_byte, x.end_byte, x.start_point.row, x.start_point.column,
               x.end_point.row, x.end_point.column) for x in pointer[:count.value]]
    if tree:
        libc = C.CDLL(None)
        libc.free.argtypes = [C.c_void_p]
        libc.free(pointer)
    return result


def parse_values(runtime, parser, source):
    tree = runtime.ts_parser_parse_string(parser, None, source, len(source))
    assert tree
    root = runtime.ts_tree_root_node(tree)
    assert not runtime.ts_node_has_error(root)
    values = [(source[runtime.ts_node_start_byte(n):runtime.ts_node_end_byte(n)],
               runtime.ts_node_start_byte(n), runtime.ts_node_end_byte(n),
               runtime.ts_node_start_point(n).column, runtime.ts_node_end_point(n).column)
              for n in descendants(runtime, root) if runtime.ts_node_type(n) == b'value']
    return tree, values


def test_f05_t01(tmp_path):
    r, library, parser = setup_ranges(tmp_path)
    source = b'a=one; b=two; c=three;'
    first, second, third = (0, 6), (7, 13), (14, 22)
    for pairs, expected in [([second], [(b'two', 9, 12, 9, 12)]),
                            ([first, third], [(b'one', 2, 5, 2, 5), (b'three', 16, 21, 16, 21)]),
                            ([], [(b'one', 2, 5, 2, 5), (b'two', 9, 12, 9, 12), (b'three', 16, 21, 16, 21)])]:
        ranges = selection(*pairs)
        assert r.ts_parser_set_included_ranges(parser, ranges, len(ranges))
        tree, values = parse_values(r, parser, source)
        assert values == expected
        r.ts_tree_delete(tree)
    r.ts_parser_delete(parser)


def test_f05_t02(tmp_path):
    r, library, parser = setup_ranges(tmp_path)
    source = b'a=one; b=two; c=three;'
    valid = selection((7, 13))
    assert r.ts_parser_set_included_ranges(parser, valid, len(valid))
    expected = [(7, 13, 0, 7, 0, 13)]
    for pairs in [[(0, 10), (7, 13)], [(14, 22), (0, 6)], [(13, 7)]]:
        invalid = selection(*pairs)
        assert not r.ts_parser_set_included_ranges(parser, invalid, len(invalid))
        assert read_ranges(r, parser) == expected
        tree, values = parse_values(r, parser, source)
        assert values == [(b'two', 9, 12, 9, 12)]
        assert read_ranges(r, tree, tree=True) == expected
        r.ts_tree_delete(tree)
    r.ts_parser_delete(parser)


def test_f05_t03(tmp_path):
    r, library, parser = setup_ranges(tmp_path)
    source = b'a=one; b=two; c=three;'
    initial = selection((0, 6), (14, 22))
    assert r.ts_parser_set_included_ranges(parser, initial, len(initial))
    old_tree, values = parse_values(r, parser, source)
    assert [v[0] for v in values] == [b'one', b'three']
    old_ranges = [(0, 6, 0, 0, 0, 6), (14, 22, 0, 14, 0, 22)]
    assert read_ranges(r, parser) == old_ranges
    assert read_ranges(r, old_tree, tree=True) == old_ranges
    replacement = selection((7, 13))
    assert r.ts_parser_set_included_ranges(parser, replacement, len(replacement))
    assert read_ranges(r, parser) == [(7, 13, 0, 7, 0, 13)]
    new_tree, values = parse_values(r, parser, source)
    assert [v[0] for v in values] == [b'two']
    assert read_ranges(r, new_tree, tree=True) == [(7, 13, 0, 7, 0, 13)]
    assert read_ranges(r, old_tree, tree=True) == old_ranges
    r.ts_tree_delete(new_tree)
    r.ts_tree_delete(old_tree)
    r.ts_parser_delete(parser)
