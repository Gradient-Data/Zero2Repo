# feature: F04
import ctypes as C
import os
import shutil

from F01_build import CLI, FIXTURE, ROOT, Node, build, native_runtime
from _helpers import run_command


class Point(C.Structure):
    _fields_ = [('row', C.c_uint32), ('column', C.c_uint32)]


Read = C.CFUNCTYPE(C.c_void_p, C.c_void_p, C.c_uint32, Point, C.POINTER(C.c_uint32))
Decode = C.CFUNCTYPE(C.c_uint32, C.POINTER(C.c_uint8), C.c_uint32, C.POINTER(C.c_int32))


class Input(C.Structure):
    _fields_ = [('payload', C.c_void_p), ('read', Read), ('encoding', C.c_int), ('decode', Decode)]


class Options(C.Structure):
    _fields_ = [('payload', C.c_void_p), ('progress_callback', C.c_void_p)]


def source_language(tmp_path, value_rule=None):
    project = tmp_path / 'grammar'
    project.mkdir()
    grammar = (FIXTURE / 'F04_grammar.js').read_text()
    if value_rule is not None:
        grammar = grammar.replace(r'/[^;@\s]+/', value_rule)
    (project / 'grammar.js').write_text(grammar)
    result = run_command(CLI, ['generate', '--output', str(project / 'src'), str(project / 'grammar.js')], product_dir=ROOT, env=os.environ, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    path = tmp_path / 'language.so'
    result = build(project, path)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    library = C.CDLL(str(path))
    library.quorvex_source_probe.restype = C.c_void_p
    runtime = native_runtime()
    signatures = {
        'ts_parser_new': ([], C.c_void_p),
        'ts_parser_set_language': ([C.c_void_p, C.c_void_p], C.c_bool),
        'ts_parser_parse_string': ([C.c_void_p, C.c_void_p, C.c_char_p, C.c_uint32], C.c_void_p),
        'ts_parser_parse_string_encoding': ([C.c_void_p, C.c_void_p, C.c_char_p, C.c_uint32, C.c_int], C.c_void_p),
        'ts_parser_parse_with_options': ([C.c_void_p, C.c_void_p, Input, Options], C.c_void_p),
        'ts_parser_delete': ([C.c_void_p], None),
        'ts_tree_root_node': ([C.c_void_p], Node),
        'ts_tree_delete': ([C.c_void_p], None),
        'ts_node_type': ([Node], C.c_char_p),
        'ts_node_child_count': ([Node], C.c_uint32),
        'ts_node_child': ([Node, C.c_uint32], Node),
        'ts_node_start_byte': ([Node], C.c_uint32),
        'ts_node_end_byte': ([Node], C.c_uint32),
        'ts_node_start_point': ([Node], Point),
        'ts_node_end_point': ([Node], Point),
        'ts_node_has_error': ([Node], C.c_bool),
        'ts_node_is_error': ([Node], C.c_bool),
        'ts_node_is_missing': ([Node], C.c_bool),
    }
    for name, (args, result_type) in signatures.items():
        function = getattr(runtime, name)
        function.argtypes, function.restype = args, result_type
    return runtime, library, library.quorvex_source_probe()


def descendants(runtime, node):
    yield node
    for i in range(runtime.ts_node_child_count(node)):
        yield from descendants(runtime, runtime.ts_node_child(node, i))


def reader_input(data, encoding=0, decode=None, chunk=3):
    buffers = []
    offsets = []
    @Read
    def read(_payload, offset, point, length):
        offsets.append(offset)
        part = data[offset:offset + chunk]
        length[0] = len(part)
        if not part:
            return None
        buffer = C.create_string_buffer(part)
        buffers.append(buffer)
        return C.addressof(buffer)
    return Input(None, read, encoding, decode or Decode()), offsets, buffers
