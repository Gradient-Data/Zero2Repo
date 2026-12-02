# feature: F07
import ctypes as C

from F01_build import Node
from F04_helpers import Point, descendants
from F05_ranges import Range
from F06_helpers import source_point, node_signature


class Edit(C.Structure):
    _fields_ = [('start_byte', C.c_uint32), ('old_end_byte', C.c_uint32),
                ('new_end_byte', C.c_uint32), ('start_point', Point),
                ('old_end_point', Point), ('new_end_point', Point)]


def setup_editing(runtime):
    signatures = {
        'ts_tree_edit': ([C.c_void_p, C.POINTER(Edit)], None),
        'ts_node_edit': ([C.POINTER(Node), C.POINTER(Edit)], None),
        'ts_tree_copy': ([C.c_void_p], C.c_void_p),
        'ts_tree_get_changed_ranges': ([C.c_void_p, C.c_void_p, C.POINTER(C.c_uint32)], C.POINTER(Range)),
    }
    for name, (args, result) in signatures.items():
        function = getattr(runtime, name)
        function.argtypes, function.restype = args, result


def apply_edit(runtime, tree, source, start, end, replacement):
    updated = source[:start] + replacement + source[end:]
    edit = Edit(start, end, start + len(replacement), source_point(source, start),
                source_point(source, end), source_point(updated, start + len(replacement)))
    runtime.ts_tree_edit(tree, C.byref(edit))
    return updated, edit


def snapshot(runtime, tree):
    return [(node_signature(runtime, node),
             (runtime.ts_node_start_point(node).row, runtime.ts_node_start_point(node).column),
             (runtime.ts_node_end_point(node).row, runtime.ts_node_end_point(node).column))
            for node in descendants(runtime, runtime.ts_tree_root_node(tree))]
