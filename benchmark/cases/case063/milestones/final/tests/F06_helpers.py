# feature: F06
import ctypes as C
import os
import shutil
from contextlib import contextmanager

from F01_build import CLI, FIXTURE, ROOT, Node, build, native_runtime
from F04_helpers import Point, descendants
from _helpers import run_command, parse_json, strip_sgr


class Cursor(C.Structure):
    _fields_ = [('tree', C.c_void_p), ('id', C.c_void_p), ('context', C.c_uint32 * 3)]


def inspection_runtime():
    runtime = native_runtime()
    signatures = {
        'ts_parser_new': ([], C.c_void_p),
        'ts_parser_set_language': ([C.c_void_p, C.c_void_p], C.c_bool),
        'ts_parser_parse_string': ([C.c_void_p, C.c_void_p, C.c_char_p, C.c_uint32], C.c_void_p),
        'ts_parser_delete': ([C.c_void_p], None),
        'ts_tree_root_node': ([C.c_void_p], Node),
        'ts_tree_delete': ([C.c_void_p], None),
        'ts_tree_print_dot_graph': ([C.c_void_p, C.c_int], None),
        'ts_node_string': ([Node], C.c_void_p),
        'ts_node_eq': ([Node, Node], C.c_bool),
        'ts_node_child_count': ([Node], C.c_uint32),
        'ts_node_named_child_count': ([Node], C.c_uint32),
        'ts_node_descendant_count': ([Node], C.c_uint32),
        'ts_node_child': ([Node, C.c_uint32], Node),
        'ts_node_named_child': ([Node, C.c_uint32], Node),
        'ts_node_child_by_field_name': ([Node, C.c_char_p, C.c_uint32], Node),
        'ts_node_child_by_field_id': ([Node, C.c_uint16], Node),
        'ts_node_field_name_for_child': ([Node, C.c_uint32], C.c_char_p),
        'ts_node_field_name_for_named_child': ([Node, C.c_uint32], C.c_char_p),
        'ts_language_field_id_for_name': ([C.c_void_p, C.c_char_p, C.c_uint32], C.c_uint16),
        'ts_language_symbol_name': ([C.c_void_p, C.c_uint16], C.c_char_p),
        'ts_language_next_state': ([C.c_void_p, C.c_uint16, C.c_uint16], C.c_uint16),
        'ts_tree_cursor_new': ([Node], Cursor),
        'ts_tree_cursor_copy': ([C.POINTER(Cursor)], Cursor),
        'ts_tree_cursor_delete': ([C.POINTER(Cursor)], None),
        'ts_tree_cursor_reset': ([C.POINTER(Cursor), Node], None),
        'ts_tree_cursor_reset_to': ([C.POINTER(Cursor), C.POINTER(Cursor)], None),
        'ts_tree_cursor_current_node': ([C.POINTER(Cursor)], Node),
        'ts_tree_cursor_current_field_name': ([C.POINTER(Cursor)], C.c_char_p),
        'ts_tree_cursor_current_field_id': ([C.POINTER(Cursor)], C.c_uint16),
        'ts_tree_cursor_goto_descendant': ([C.POINTER(Cursor), C.c_uint32], None),
        'ts_tree_cursor_goto_first_child_for_byte': ([C.POINTER(Cursor), C.c_uint32], C.c_int64),
        'ts_tree_cursor_goto_first_child_for_point': ([C.POINTER(Cursor), Point], C.c_int64),
    }
    for name in ('type', 'grammar_type'):
        signatures['ts_node_' + name] = ([Node], C.c_char_p)
    signatures['ts_node_language'] = ([Node], C.c_void_p)
    for name in ('symbol', 'grammar_symbol', 'parse_state', 'next_parse_state'):
        signatures['ts_node_' + name] = ([Node], C.c_uint16)
    for name in ('is_null', 'is_named', 'is_extra', 'is_error', 'has_error', 'is_missing'):
        signatures['ts_node_' + name] = ([Node], C.c_bool)
    for name in ('start_byte', 'end_byte'):
        signatures['ts_node_' + name] = ([Node], C.c_uint32)
    for name in ('start_point', 'end_point'):
        signatures['ts_node_' + name] = ([Node], Point)
    for name in ('parent', 'next_sibling', 'prev_sibling', 'next_named_sibling', 'prev_named_sibling'):
        signatures['ts_node_' + name] = ([Node], Node)
    for name in ('first_child_for_byte', 'first_named_child_for_byte'):
        signatures['ts_node_' + name] = ([Node, C.c_uint32], Node)
    for prefix in ('', 'named_'):
        signatures['ts_node_' + prefix + 'descendant_for_byte_range'] = ([Node, C.c_uint32, C.c_uint32], Node)
        signatures['ts_node_' + prefix + 'descendant_for_point_range'] = ([Node, Point, Point], Node)
    for name in ('parent', 'first_child', 'last_child', 'next_sibling', 'previous_sibling'):
        signatures['ts_tree_cursor_goto_' + name] = ([C.POINTER(Cursor)], C.c_bool)
    for name in ('depth', 'descendant_index'):
        signatures['ts_tree_cursor_current_' + name] = ([C.POINTER(Cursor)], C.c_uint32)
    for name, (args, result) in signatures.items():
        function = getattr(runtime, name)
        function.argtypes, function.restype = args, result
    return runtime


@contextmanager
def traversal_tree(tmp_path, source=b'let alpha = (42);\nlet beta = 7;'):
    project = tmp_path / 'grammar'
    project.mkdir()
    shutil.copy(FIXTURE / 'F06_grammar.js', project / 'grammar.js')
    result = run_command(CLI, ['generate', '--output', str(project / 'src'), str(project / 'grammar.js')], product_dir=ROOT, env=os.environ, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    path = tmp_path / 'language.so'
    result = build(project, path)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    library = C.CDLL(str(path))
    library.quorvex_traversal.restype = C.c_void_p
    language = library.quorvex_traversal()
    runtime = inspection_runtime()
    parser = runtime.ts_parser_new()
    assert parser
    tree = None
    try:
        assert runtime.ts_parser_set_language(parser, language)
        tree = runtime.ts_parser_parse_string(parser, None, source, len(source))
        assert tree
        yield runtime, language, parser, tree, runtime.ts_tree_root_node(tree), source, path
    finally:
        if tree:
            runtime.ts_tree_delete(tree)
        runtime.ts_parser_delete(parser)


def visible_children(runtime, node, named=False):
    count = runtime.ts_node_named_child_count if named else runtime.ts_node_child_count
    get = runtime.ts_node_named_child if named else runtime.ts_node_child
    return [get(node, i) for i in range(count(node))]


def node_signature(runtime, node):
    assert not runtime.ts_node_is_null(node)
    return (runtime.ts_node_type(node), runtime.ts_node_start_byte(node), runtime.ts_node_end_byte(node))


def tree_expression(runtime, node):
    pointer = runtime.ts_node_string(node)
    assert pointer
    try:
        return C.string_at(pointer)
    finally:
        libc = C.CDLL(None)
        libc.free.argtypes = [C.c_void_p]
        libc.free(pointer)


def cursor_snapshot(runtime, cursor):
    pointer = C.byref(cursor)
    return (node_signature(runtime, runtime.ts_tree_cursor_current_node(pointer)),
            runtime.ts_tree_cursor_current_depth(pointer),
            runtime.ts_tree_cursor_current_descendant_index(pointer),
            runtime.ts_tree_cursor_current_field_name(pointer),
            runtime.ts_tree_cursor_current_field_id(pointer))


def source_point(source, offset):
    prefix = source[:offset]
    return Point(prefix.count(b'\n'), len(prefix.rsplit(b'\n', 1)[-1]))


def cst_records(data):
    """Read range-prefixed, indented CST records; ignore ANSI SGR styling."""
    import re
    text = strip_sgr(data.decode())
    records, parents = [], []
    for line in text.splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r'(\d+):(\d+)[ \t]*- (\d+):(\d+)([ \t]*)(.*)', line)
        assert match, f'Invalid CST record: {line!r}'
        a, b, c, d, indentation, content = match.groups()
        field = None
        if content.startswith('"'):
            import json
            kind, leaf_text = json.loads(content), None
        else:
            item = re.fullmatch(r'(?:(\w+): )?(\w+)(?: `([^`]*)`)?', content)
            assert item, f'Invalid CST content: {content!r}'
            field, kind, leaf_text = item.groups()
        depth = len(indentation.expandtabs())
        while parents and parents[-1][0] >= depth:
            parents.pop()
        parent = parents[-1][1] if parents else None
        records.append((kind, field, (int(a), int(b), int(c), int(d)), leaf_text, parent))
        parents.append((depth, len(records) - 1))
    return records


def graphviz_tree(path):
    """Parse a complete DOT file using Graphviz's installed format reader."""
    result = run_command('dot', ['-Kdot', '-Tjson', str(path)], product_dir=ROOT, env=os.environ)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    return parse_json(result.stdout)
