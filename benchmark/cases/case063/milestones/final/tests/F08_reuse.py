# feature: F08
import ctypes as C
import os
import shutil

from F01_build import CLI, FIXTURE, ROOT, build
from F04_helpers import Options, descendants, reader_input, source_language
from _helpers import run_command


class ParseState(C.Structure):
    _fields_ = [('payload', C.c_void_p), ('current_byte_offset', C.c_uint32), ('has_error', C.c_bool)]


Progress = C.CFUNCTYPE(C.c_bool, C.POINTER(ParseState))


def parse_observed(runtime, parser, source, cancel=False):
    seen = []
    @Progress
    def progress(state):
        seen.append((state.contents.current_byte_offset, state.contents.has_error))
        return cancel
    input_data, offsets, buffers = reader_input(source, chunk=128)
    tree = runtime.ts_parser_parse_with_options(parser, None, input_data, Options(None, C.cast(progress, C.c_void_p)))
    return tree, seen


def check_tree(runtime, tree, source, kind, count):
    assert tree
    root = runtime.ts_tree_root_node(tree)
    assert not runtime.ts_node_has_error(root)
    assert runtime.ts_node_end_byte(root) == len(source)
    nodes = list(descendants(runtime, root))
    assert sum(runtime.ts_node_type(node) == kind for node in nodes) == count
    runtime.ts_tree_delete(tree)


def test_f08_t01(tmp_path):
    runtime, library, language = source_language(tmp_path)
    parser = runtime.ts_parser_new()
    try:
        assert runtime.ts_parser_set_language(parser, language)
        source = b'alpha=123;\n' * 4000
        tree, seen = parse_observed(runtime, parser, source)
        check_tree(runtime, tree, source, b'statement', 4000)
        assert seen and all(0 <= offset <= len(source) and not error for offset, error in seen)
        bad = b'alpha=123;\n' * 200 + b'@ ' * 10000
        tree, seen = parse_observed(runtime, parser, bad)
        assert tree
        assert runtime.ts_node_has_error(runtime.ts_tree_root_node(tree))
        runtime.ts_tree_delete(tree)
        assert any(error and 0 <= offset <= len(bad) for offset, error in seen)
        tree, seen = parse_observed(runtime, parser, source, cancel=True)
        assert seen and not tree
    finally:
        runtime.ts_parser_delete(parser)


def test_f08_t02(tmp_path):
    runtime, library, language = source_language(tmp_path)
    runtime.ts_parser_reset.argtypes = [C.c_void_p]
    runtime.ts_parser_reset.restype = None
    parser = runtime.ts_parser_new()
    try:
        assert runtime.ts_parser_set_language(parser, language)
        source = b'alpha=123;\n' * 4000
        tree, seen = parse_observed(runtime, parser, source, cancel=True)
        assert seen and not tree
        tree, seen = parse_observed(runtime, parser, source)
        check_tree(runtime, tree, source, b'statement', 4000)
        tree, seen = parse_observed(runtime, parser, source, cancel=True)
        assert seen and not tree
        runtime.ts_parser_reset(parser)
        other = b'beta=7;\ngamma=8;'
        tree = runtime.ts_parser_parse_string(parser, None, other, len(other))
        check_tree(runtime, tree, other, b'statement', 2)
    finally:
        runtime.ts_parser_delete(parser)


def test_f08_t03(tmp_path):
    first = tmp_path / 'first'
    first.mkdir()
    runtime, library, language = source_language(first)
    project = tmp_path / 'second'
    project.mkdir()
    shutil.copy(FIXTURE / 'F01_basic_grammar.js', project / 'grammar.js')
    result = run_command(CLI, ['generate', '--output', str(project / 'src'), str(project / 'grammar.js')], product_dir=ROOT, env=os.environ, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    output = tmp_path / 'second.so'
    result = build(project, output)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    second = C.CDLL(str(output))
    second.quorvex_basic_cst.restype = C.c_void_p
    parser = runtime.ts_parser_new()
    try:
        for lang, source, kind, count in [(language, b'a=1; b=2;', b'statement', 2),
                                          (language, b'c=3;', b'statement', 1),
                                          (second.quorvex_basic_cst(), b'answer=42', b'assignment', 1),
                                          (language, b'x=8; y=9; z=10;', b'statement', 3)]:
            assert runtime.ts_parser_set_language(parser, lang)
            tree = runtime.ts_parser_parse_string(parser, None, source, len(source))
            check_tree(runtime, tree, source, kind, count)
    finally:
        runtime.ts_parser_delete(parser)
