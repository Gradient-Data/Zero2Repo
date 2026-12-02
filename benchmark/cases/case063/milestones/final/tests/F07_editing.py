# feature: F07
import ctypes as C
import os
import re
import shutil
import statistics
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

from F01_build import CLI, FIXTURE, ROOT, build, prepare_project
from F03_selection import config, environment, invoke, project
from F04_helpers import Point, descendants
from F05_ranges import Range
from F06_helpers import traversal_tree, node_signature, inspection_runtime, source_point
from F07_helpers import Edit, setup_editing, apply_edit, snapshot
from _helpers import run_command


def test_f07_t01(tmp_path):
    with traversal_tree(tmp_path) as (runtime, _, _, tree, root, source, _):
        setup_editing(runtime)
        nodes = list(descendants(runtime, root))
        retained = next(n for n in nodes if node_signature(runtime, n) == (b'binding', 22, 26))
        source, edit = apply_edit(runtime, tree, source, 0, 0, b'\n')
        runtime.ts_node_edit(C.byref(retained), C.byref(edit))
        assert node_signature(runtime, retained) == (b'binding', 23, 27)
        assert (runtime.ts_node_start_point(retained).row, runtime.ts_node_start_point(retained).column) == (2, 4)
        assert [runtime.ts_node_type(n) for n in descendants(runtime, runtime.ts_tree_root_node(tree))] == [runtime.ts_node_type(n) for n in nodes]
        source, edit = apply_edit(runtime, tree, source, 1, 4, b'')
        runtime.ts_node_edit(C.byref(retained), C.byref(edit))
        assert node_signature(runtime, retained) == (b'binding', 20, 24)
        source, edit = apply_edit(runtime, tree, source, 1, 2, b'abc\n')
        runtime.ts_node_edit(C.byref(retained), C.byref(edit))
        assert node_signature(runtime, retained) == (b'binding', 23, 27)
        assert (runtime.ts_node_start_point(retained).row, runtime.ts_node_start_point(retained).column) == (3, 4)
    (tmp_path / 'boundaries').mkdir()
    with traversal_tree(tmp_path / 'boundaries') as (runtime, _, _, _, root, source, _):
        setup_editing(runtime)
        for start, end, replacement, expected in [
            (6, 8, b'x', 4), (4, 7, b'x', 4), (2, 4, b'x', 3),
            (3, 6, b'xy', 5), (4, 4, b'xy', 6),
        ]:
            node = next(n for n in descendants(runtime, root)
                        if node_signature(runtime, n) == (b'binding', 4, 9))
            updated = source[:start] + replacement + source[end:]
            edit = Edit(start, end, start + len(replacement), source_point(source, start),
                        source_point(source, end), source_point(updated, start + len(replacement)))
            runtime.ts_node_edit(C.byref(node), C.byref(edit))
            assert runtime.ts_node_type(node) == b'binding'
            point = runtime.ts_node_start_point(node)
            assert (runtime.ts_node_start_byte(node), point.row, point.column) == (expected, 0, expected)


def test_f07_t02(tmp_path):
    with traversal_tree(tmp_path) as (runtime, _, _, _, _, _, _):
        setup_editing(runtime)
        runtime.ts_point_edit.argtypes = [C.POINTER(Point), C.POINTER(C.c_uint32), C.POINTER(Edit)]
        runtime.ts_range_edit.argtypes = [C.POINTER(Range), C.POINTER(Edit)]
        edit = Edit(2, 6, 5, Point(0, 2), Point(1, 2), Point(1, 1))
        for offset, point, expected in [
            (1, (0, 1), (1, 0, 1)), (2, (0, 2), (2, 0, 2)),
            (4, (1, 0), (5, 1, 1)), (6, (1, 2), (5, 1, 1)),
            (8, (1, 4), (7, 1, 3)),
        ]:
            p, b = Point(*point), C.c_uint32(offset)
            runtime.ts_point_edit(C.byref(p), C.byref(b), C.byref(edit))
            assert (b.value, p.row, p.column) == expected
        span = Range(Point(1, 0), Point(1, 4), 4, 8)
        runtime.ts_range_edit(C.byref(span), C.byref(edit))
        assert (span.start_byte, span.start_point.row, span.start_point.column) == (2, 0, 2)
        assert (span.end_byte, span.end_point.row, span.end_point.column) == (7, 1, 3)
        insertion = Edit(2, 2, 4, Point(0, 2), Point(0, 2), Point(0, 4))
        p, b = Point(0, 2), C.c_uint32(2)
        runtime.ts_point_edit(C.byref(p), C.byref(b), C.byref(insertion))
        assert (b.value, p.row, p.column) == (4, 0, 4)
        span = Range(Point(0, 2), Point(0, 3), 2, 3)
        runtime.ts_range_edit(C.byref(span), C.byref(insertion))
        assert (span.start_byte, span.end_byte) == (4, 5)


def test_f07_t04(tmp_path, capfd):
    grammar = tmp_path / 'grammar'
    grammar.mkdir()
    shutil.copy(FIXTURE / 'F07_perf_grammar.js', grammar / 'grammar.js')
    result = run_command(CLI, ['generate', '--output', str(grammar / 'src'), str(grammar / 'grammar.js')], product_dir=ROOT, env=os.environ, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    library_path = tmp_path / 'language.so'
    result = build(grammar, library_path)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    library = C.CDLL(str(library_path))
    library.quorvex_edit_performance.restype = C.c_void_p
    runtime = inspection_runtime()
    setup_editing(runtime)
    parser = runtime.ts_parser_new()
    assert parser and runtime.ts_parser_set_language(parser, library.quorvex_edit_performance())
    samples = [[], []]
    try:
        prepared = []
        def validate(tree, length, names):
            assert tree
            root = runtime.ts_tree_root_node(tree)
            assert not runtime.ts_node_has_error(root)
            assert runtime.ts_node_end_byte(root) == length + 17
            nodes = list(descendants(runtime, root))
            identifiers = [(runtime.ts_node_type(n), runtime.ts_node_start_byte(n), runtime.ts_node_end_byte(n))
                           for n in nodes if runtime.ts_node_type(n) in {b'a_identifier', b'other_identifier'}]
            assert identifiers == [(names[0], 0, 5), (names[1], 7, 12)]
            blocks = [node_signature(runtime, n) for n in nodes if runtime.ts_node_type(n) == b'block_text']
            assert blocks == [(b'block_text', 15, 15 + length)]
        for length in (100000, 1000000):
            pairs = []
            source = b'alpha; bravo; [' + b'a' * length + b'];'
            for position, replacement, expected in [
                (0, b'b', (b'other_identifier', b'other_identifier')),
                (7, b'a', (b'a_identifier', b'a_identifier')),
            ]:
                old = runtime.ts_parser_parse_string(parser, None, source, len(source))
                validate(old, length, (b'a_identifier', b'other_identifier'))
                updated = source[:position] + replacement + source[position + 1:]
                edit = Edit(position, position + 1, position + 1,
                            Point(0, position), Point(0, position + 1), Point(0, position + 1))
                runtime.ts_tree_edit(old, C.byref(edit))
                pairs.append((old, updated, expected))
            prepared.append(pairs)
        try:
            for round_number in range(10):
                for index in (round_number % 2, 1 - round_number % 2):
                    elapsed = 0
                    for repetition in range(101):
                        old, source, names = prepared[index][(repetition + round_number) % 2]
                        started = time.perf_counter_ns()
                        tree = runtime.ts_parser_parse_string(parser, old, source, len(source))
                        elapsed += time.perf_counter_ns() - started
                        # FP-07.02/.03: the timed result must interpret the edit;
                        # checking happens outside the parse interval.
                        validate(tree, (100000, 1000000)[index], names)
                        runtime.ts_tree_delete(tree)
                    if round_number:
                        samples[index].append(elapsed)
            # Repaired workload: reference ratios 1.006/1.010; full reparse
            # 9.928 (F07-reference.log, reference-final.log, F07-cold.log).
            # The unchanged <5 bound leaves a wide reserve for judge load.
            ratio = statistics.median(samples[1]) / statistics.median(samples[0])
            with capfd.disabled():
                print('incremental timing samples:', samples, 'ratio:', ratio)
            assert ratio < 5, (ratio, samples)
        finally:
            for pairs in prepared:
                for old, _, _ in pairs:
                    runtime.ts_tree_delete(old)
    finally:
        runtime.ts_parser_delete(parser)


def test_f07_t07(tmp_path):
    env = environment(tmp_path)
    repo = project(tmp_path / 'repos/quorvex-edit', [
        {'name': 'sample', 'path': '.', 'scope': 'source.sample', 'file-types': ['sample']},
    ])
    cfg = config(tmp_path, repo.parent)
    source = tmp_path / 'input.sample'
    source.write_text('alpha')
    base = ['parse', '--xml', '--config-path', str(cfg)]
    # Successive application: 'alpha' -> 'zzalpha' -> 'zzaha' (end column 5).
    # Only the first edit gives 7, only the second (on 'alpha') gives 3, and
    # no edit gives 5 only by coincidence, so a third edit extends the result.
    for edits, end in [(['0 0 zz', '3 2 '], 5), (['0 0 zz', '3 2 ', '5 0 qq'], 7),
                       (['5 0 bc'], 7)]:
        result = invoke([*base, '--edits', *edits, '--', str(source)], repo, env)
        assert result.returncode == 0, result.stderr.decode(errors='replace')
        versions = [source.read_text()]
        for edit in edits:
            position, deleted, inserted = edit.split(' ', 2)
            position, deleted = int(position), int(deleted)
            text = versions[-1]
            versions.append(text[:position] + inserted + text[position + deleted:])
        xml = ET.fromstring(result.stdout.lstrip())
        assert xml.tag == 'sources' and len(xml)
        previous = -1
        for record in xml:
            assert record.tag == 'source' and record.attrib['name'] == str(source)
            assert len(record) == 1
            document = record[0]
            assert document.tag == 'document' and len(document) == 1
            leaf = document[0]
            assert leaf.tag == 'sample' and len(leaf) == 0
            # Initial/intermediate snapshots are optional. Every emitted tree
            # must describe a real successive document, and the last is final.
            index = next((i for i in range(previous + 1, len(versions))
                          if versions[i] == leaf.text), None)
            assert index is not None, (edits, result.stdout)
            assert tuple(int(leaf.attrib[k]) for k in ('srow', 'scol', 'erow', 'ecol')) == (0, 0, 0, len(versions[index]))
            previous = index
        assert previous == len(versions) - 1
        assert len(versions[-1]) == end
    for malformed in ('bad', '0 x y'):
        invalid = invoke([*base, '--edits', malformed, '--', str(source)], repo, env)
        assert invalid.returncode != 0 and invalid.stderr, malformed


def test_f07_t03(tmp_path):
    with traversal_tree(tmp_path) as (runtime, _, parser, tree, _, source, _):
        setup_editing(runtime)
        current = tree
        try:
            for start, end, replacement in [(12, 16, b'99'), (0, 0, b'\n'), (5, 10, b'gamma')]:
                source, _ = apply_edit(runtime, current, source, start, end, replacement)
                updated = runtime.ts_parser_parse_string(parser, current, source, len(source))
                assert updated
                fresh = runtime.ts_parser_parse_string(parser, None, source, len(source))
                assert fresh
                try:
                    assert snapshot(runtime, updated) == snapshot(runtime, fresh)
                    assert not runtime.ts_node_has_error(runtime.ts_tree_root_node(updated))
                    assert runtime.ts_node_end_byte(runtime.ts_tree_root_node(updated)) == len(source)
                    named = [runtime.ts_node_type(n) for n in descendants(runtime, runtime.ts_tree_root_node(updated)) if runtime.ts_node_is_named(n)]
                    assert named == [b'document', b'statement', b'binding', b'number', b'statement', b'binding', b'number']
                finally:
                    runtime.ts_tree_delete(fresh)
                if current != tree:
                    runtime.ts_tree_delete(current)
                current = updated
        finally:
            if current != tree:
                runtime.ts_tree_delete(current)
    scanner_dir = tmp_path / 'scanner'
    scanner_dir.mkdir()
    grammar = prepare_project(scanner_dir)
    library_path = scanner_dir / 'language.so'
    built = build(grammar, library_path)
    assert built.returncode == 0, built.stderr.decode(errors='replace')
    library = C.CDLL(str(library_path))
    library.quorvex_external_tokens.restype = C.c_void_p
    runtime = inspection_runtime()
    setup_editing(runtime)
    parser = runtime.ts_parser_new()
    assert parser and runtime.ts_parser_set_language(parser, library.quorvex_external_tokens())
    source = b'x + %(text)'
    old = runtime.ts_parser_parse_string(parser, None, source, len(source))
    assert old
    try:
        source, _ = apply_edit(runtime, old, source, 0, 1, b'long')
        updated = runtime.ts_parser_parse_string(parser, old, source, len(source))
        assert updated
        try:
            root = runtime.ts_tree_root_node(updated)
            assert not runtime.ts_node_has_error(root)
            assert [(runtime.ts_node_type(n), runtime.ts_node_start_byte(n), runtime.ts_node_end_byte(n))
                    for n in descendants(runtime, root) if runtime.ts_node_is_named(n)] == [
                        (b'expression', 0, 14), (b'sum', 0, 14),
                        (b'expression', 0, 4), (b'identifier', 0, 4),
                        (b'expression', 7, 14), (b'string', 7, 14)]
        finally:
            runtime.ts_tree_delete(updated)
    finally:
        runtime.ts_tree_delete(old)
        runtime.ts_parser_delete(parser)


def test_f07_t05(tmp_path):
    with traversal_tree(tmp_path) as (runtime, _, parser, tree, _, source, _):
        setup_editing(runtime)
        def named_spans(t):
            return [(runtime.ts_node_type(n), runtime.ts_node_start_byte(n), runtime.ts_node_end_byte(n))
                    for n in descendants(runtime, runtime.ts_tree_root_node(t)) if runtime.ts_node_is_named(n)]
        assert named_spans(tree) == [
            (b'document', 0, 31), (b'statement', 0, 17), (b'binding', 4, 9),
            (b'group', 12, 16), (b'number', 13, 15), (b'statement', 18, 31),
            (b'binding', 22, 26), (b'number', 29, 30)]
        source, _ = apply_edit(runtime, tree, source, 12, 16, b'42')
        updated = runtime.ts_parser_parse_string(parser, tree, source, len(source))
        assert updated
        try:
            assert named_spans(updated) == [
                (b'document', 0, 29), (b'statement', 0, 15), (b'binding', 4, 9),
                (b'number', 12, 14), (b'statement', 16, 29),
                (b'binding', 20, 24), (b'number', 27, 28)]
            count = C.c_uint32()
            ranges = runtime.ts_tree_get_changed_ranges(tree, updated, C.byref(count))
            for position in range(12, 14):
                assert any(ranges[i].start_byte <= position < ranges[i].end_byte for i in range(count.value))
            C.CDLL(None).free(C.cast(ranges, C.c_void_p))
        finally:
            runtime.ts_tree_delete(updated)
    (tmp_path / 'shift').mkdir()
    with traversal_tree(tmp_path / 'shift') as (runtime, _, parser, tree, _, source, _):
        setup_editing(runtime)
        source, _ = apply_edit(runtime, tree, source, 0, 0, b'\n')
        updated = runtime.ts_parser_parse_string(parser, tree, source, len(source))
        assert updated
        try:
            count = C.c_uint32()
            ranges = runtime.ts_tree_get_changed_ranges(tree, updated, C.byref(count))
            assert count.value == 0
            C.CDLL(None).free(C.cast(ranges, C.c_void_p))
        finally:
            runtime.ts_tree_delete(updated)


def test_f07_t06(tmp_path):
    with traversal_tree(tmp_path) as (runtime, language, _, tree, _, source, _):
        setup_editing(runtime)
        before = snapshot(runtime, tree)
        copies = [runtime.ts_tree_copy(tree) for _ in range(2)]
        assert all(copies)

        def work(copy, replacement):
            parser = runtime.ts_parser_new()
            assert parser and runtime.ts_parser_set_language(parser, language)
            try:
                edited, _ = apply_edit(runtime, copy, source, 12, 16, replacement)
                updated = runtime.ts_parser_parse_string(parser, copy, edited, len(edited))
                assert updated
                try:
                    assert not runtime.ts_node_has_error(runtime.ts_tree_root_node(updated))
                    root = runtime.ts_tree_root_node(updated)
                    kinds = [runtime.ts_node_type(n) for n in descendants(runtime, root)
                             if runtime.ts_node_is_named(n)]
                    return snapshot(runtime, updated), kinds
                finally:
                    runtime.ts_tree_delete(updated)
            finally:
                runtime.ts_tree_delete(copy)
                runtime.ts_parser_delete(parser)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(work, copies[0], b'123'), pool.submit(work, copies[1], b'7')]
            results = [f.result() for f in futures]
        expected_kinds = [b'document', b'statement', b'binding', b'number',
                          b'statement', b'binding', b'number']
        assert all(kinds == expected_kinds for _, kinds in results)
        assert results[0][0][0][0] == (b'document', 0, len(source) - 1)
        assert results[1][0][0][0] == (b'document', 0, len(source) - 3)
        assert snapshot(runtime, tree) == before
        disposable = runtime.ts_tree_copy(tree)
        survivor = runtime.ts_tree_copy(disposable)
        assert disposable and survivor
        runtime.ts_tree_delete(disposable)
        try:
            assert snapshot(runtime, survivor) == before
        finally:
            runtime.ts_tree_delete(survivor)
