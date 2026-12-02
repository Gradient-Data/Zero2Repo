# feature: F02
import ctypes as C
import json
import os
import shutil

from F01_build import CLI, FIXTURE, ROOT, Node, build, native_runtime
from _helpers import run_command


class Metadata(C.Structure):
    _fields_ = [('major', C.c_uint8), ('minor', C.c_uint8), ('patch', C.c_uint8)]


def language_fixture(tmp_path, abi=15, version='0.255.7'):
    project = tmp_path / 'grammar'
    project.mkdir()
    shutil.copy(FIXTURE / 'F02_inspection_grammar.js', project / 'grammar.js')
    (project / 'quorvex.json').write_text(json.dumps({'metadata': {'version': version}}))
    result = run_command(CLI, ['generate', '--abi', str(abi), '--output', str(project / 'src'), str(project / 'grammar.js')], product_dir=ROOT, env=os.environ, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    library = tmp_path / 'language.so'
    result = build(project, library)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    lib = C.CDLL(str(library))
    lib.quorvex_inspection.restype = C.c_void_p
    lang = lib.quorvex_inspection()
    runtime = native_runtime()
    signatures = {
        'ts_language_symbol_count': ([C.c_void_p], C.c_uint32),
        'ts_language_field_count': ([C.c_void_p], C.c_uint32),
        'ts_language_state_count': ([C.c_void_p], C.c_uint32),
        'ts_language_abi_version': ([C.c_void_p], C.c_uint32),
        'ts_language_name': ([C.c_void_p], C.c_char_p),
        'ts_language_metadata': ([C.c_void_p], C.POINTER(Metadata)),
        'ts_language_symbol_name': ([C.c_void_p, C.c_uint16], C.c_char_p),
        'ts_language_symbol_type': ([C.c_void_p, C.c_uint16], C.c_int),
        'ts_language_symbol_for_name': ([C.c_void_p, C.c_char_p, C.c_uint32, C.c_bool], C.c_uint16),
        'ts_language_field_name_for_id': ([C.c_void_p, C.c_uint16], C.c_char_p),
        'ts_language_field_id_for_name': ([C.c_void_p, C.c_char_p, C.c_uint32], C.c_uint16),
        'ts_language_supertypes': ([C.c_void_p, C.POINTER(C.c_uint32)], C.POINTER(C.c_uint16)),
        'ts_language_subtypes': ([C.c_void_p, C.c_uint16, C.POINTER(C.c_uint32)], C.POINTER(C.c_uint16)),
        'ts_language_next_state': ([C.c_void_p, C.c_uint16, C.c_uint16], C.c_uint16),
        'ts_parser_new': ([], C.c_void_p),
        'ts_parser_set_language': ([C.c_void_p, C.c_void_p], C.c_bool),
        'ts_parser_parse_string': ([C.c_void_p, C.c_void_p, C.c_char_p, C.c_uint32], C.c_void_p),
        'ts_parser_delete': ([C.c_void_p], None),
        'ts_tree_root_node': ([C.c_void_p], Node),
        'ts_tree_delete': ([C.c_void_p], None),
        'ts_node_child': ([Node, C.c_uint32], Node),
        'ts_node_grammar_symbol': ([Node], C.c_uint16),
        'ts_node_symbol': ([Node], C.c_uint16),
        'ts_node_parse_state': ([Node], C.c_uint16),
        'ts_node_next_parse_state': ([Node], C.c_uint16),
        'ts_lookahead_iterator_new': ([C.c_void_p, C.c_uint16], C.c_void_p),
        'ts_lookahead_iterator_next': ([C.c_void_p], C.c_bool),
        'ts_lookahead_iterator_current_symbol': ([C.c_void_p], C.c_uint16),
        'ts_lookahead_iterator_current_symbol_name': ([C.c_void_p], C.c_char_p),
        'ts_lookahead_iterator_reset_state': ([C.c_void_p, C.c_uint16], C.c_bool),
        'ts_lookahead_iterator_delete': ([C.c_void_p], None),
    }
    for name, (args, result_type) in signatures.items():
        function = getattr(runtime, name)
        function.argtypes, function.restype = args, result_type
    return runtime, lang, lib


def symbol(runtime, lang, name, named=True):
    return runtime.ts_language_symbol_for_name(lang, name, len(name), named)


def parse(runtime, lang):
    parser = runtime.ts_parser_new()
    assert runtime.ts_parser_set_language(parser, lang)
    source = b'let alpha = 42;'
    tree = runtime.ts_parser_parse_string(parser, None, source, len(source))
    assert tree
    return parser, tree, runtime.ts_tree_root_node(tree)


def symbols(runtime, lang, function, *args):
    count = C.c_uint32()
    values = function(lang, *args, C.byref(count))
    return {runtime.ts_language_symbol_name(lang, values[i]) for i in range(count.value)}


def lookahead(runtime, lang, state):
    iterator = runtime.ts_lookahead_iterator_new(lang, state)
    assert iterator
    return iterator


def collect(runtime, lang, iterator):
    found = set()
    for _ in range(runtime.ts_language_symbol_count(lang) + 1):
        if not runtime.ts_lookahead_iterator_next(iterator):
            return found
        ident = runtime.ts_lookahead_iterator_current_symbol(iterator)
        name = runtime.ts_lookahead_iterator_current_symbol_name(iterator)
        assert name == runtime.ts_language_symbol_name(lang, ident)
        found.add(name)
    raise AssertionError('Lookahead did not terminate')


