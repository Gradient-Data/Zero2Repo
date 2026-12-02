# feature: F06
import ctypes as C
import os

from F01_build import CLI, ROOT
from F02_helpers import language_fixture, parse, lookahead, collect
from F04_helpers import descendants
from F06_helpers import (traversal_tree, visible_children,
                         node_signature, tree_expression, cursor_snapshot,
                         source_point, cst_records, graphviz_tree)
from _helpers import run_command, parse_sexpression, parse_xml


# Public visible structure of the caller-supplied grammar and source.
SHAPE = (b'document', [
    (b'statement', [(b'let', []), (b'binding', []), (b'=', []),
                     (b'group', [(b'(', []), (b'number', []), (b')', [])]), (b';', [])]),
    (b'statement', [(b'let', []), (b'binding', []), (b'=', []), (b'number', []), (b';', [])]),
])


SPANS = [
            (b'document', 0, 31), (b'statement', 0, 17), (b'let', 0, 3),
            (b'binding', 4, 9), (b'=', 10, 11), (b'group', 12, 16),
            (b'(', 12, 13), (b'number', 13, 15), (b')', 15, 16), (b';', 16, 17),
            (b'statement', 18, 31), (b'let', 18, 21), (b'binding', 22, 26),
            (b'=', 27, 28), (b'number', 29, 30), (b';', 30, 31)]

def test_f06_t01(tmp_path):
    with traversal_tree(tmp_path) as (r, lang, parser, tree, root, source, path):
        nodes = list(descendants(r, root))
        assert [node_signature(r, n) for n in nodes] == SPANS
        for node in nodes:
            kind, start, end = node_signature(r, node)
            assert r.ts_node_language(node) == lang
            assert r.ts_language_symbol_name(lang, r.ts_node_symbol(node)) == kind
            original = b'identifier' if kind == b'binding' else kind
            assert r.ts_node_grammar_type(node) == original
            assert r.ts_language_symbol_name(lang, r.ts_node_grammar_symbol(node)) == original
            assert r.ts_node_is_named(node) == (kind in {b'document', b'statement', b'binding', b'group', b'number'})
            assert not r.ts_node_is_extra(node)
            assert not r.ts_node_is_error(node)
            assert not r.ts_node_has_error(node)
            assert not r.ts_node_is_missing(node)
            for offset, get in [(start, r.ts_node_start_point), (end, r.ts_node_end_point)]:
                expected = source_point(source, offset)
                actual = get(node)
                assert (actual.row, actual.column) == (expected.row, expected.column)
        leaves = [(r.ts_node_type(n), source[r.ts_node_start_byte(n):r.ts_node_end_byte(n)])
                  for n in nodes if r.ts_node_child_count(n) == 0]
        assert leaves == [(b'let', b'let'), (b'binding', b'alpha'), (b'=', b'='),
                          (b'(', b'('), (b'number', b'42'), (b')', b')'), (b';', b';'),
                          (b'let', b'let'), (b'binding', b'beta'), (b'=', b'='),
                          (b'number', b'7'), (b';', b';')]
        for data, category in [(b'let # note\nalpha = 42;', 'extra'),
                               (b'let alpha = 42', 'missing'),
                               (b'let alpha = @;\nlet beta = 7;', 'error')]:
            other = r.ts_parser_parse_string(parser, None, data, len(data))
            assert other
            try:
                top = r.ts_tree_root_node(other)
                observed = list(descendants(r, top))
                for n in observed:
                    subtree_error = any(r.ts_node_is_error(child) or r.ts_node_is_missing(child)
                                        for child in descendants(r, n))
                    assert r.ts_node_has_error(n) == subtree_error
                if category == 'extra':
                    comments = [n for n in observed if r.ts_node_type(n) == b'comment']
                    assert comments and all(r.ts_node_is_extra(n) for n in comments)
                    assert not r.ts_node_has_error(top)
                    assert all(not r.ts_node_is_extra(n) for n in observed if r.ts_node_type(n) != b'comment')
                else:
                    assert r.ts_node_has_error(top)
                    assert not r.ts_node_is_error(top)
                    flagged = [n for n in observed if (r.ts_node_is_missing(n) if category == 'missing' else r.ts_node_is_error(n))]
                    assert flagged
                    for n in flagged:
                        assert r.ts_node_has_error(n)
                        if category == 'missing':
                            assert r.ts_node_start_byte(n) == r.ts_node_end_byte(n)
                        else:
                            assert r.ts_node_start_byte(n) < r.ts_node_end_byte(n)
            finally:
                r.ts_tree_delete(other)
    # Reuse the earlier language's lookahead observer: states must describe
    # the construct's real before/after context, without fixing numeric IDs.
    state_dir = tmp_path / 'states'
    state_dir.mkdir()
    r, lang, library = language_fixture(state_dir)
    parser, tree, root = parse(r, lang)
    try:
        node = r.ts_node_child(root, 1)
        for state, required, forbidden in [(r.ts_node_parse_state(node), b'identifier', b'='),
                                           (r.ts_node_next_parse_state(node), b'=', b'identifier')]:
            iterator = lookahead(r, lang, state)
            try:
                available = collect(r, lang, iterator)
                assert required in available
                assert forbidden not in available
            finally:
                r.ts_lookahead_iterator_delete(iterator)
        assert r.ts_node_next_parse_state(node) == r.ts_language_next_state(
            lang, r.ts_node_parse_state(node), r.ts_node_grammar_symbol(node))
    finally:
        r.ts_tree_delete(tree)
        r.ts_parser_delete(parser)


def test_f06_t02(tmp_path):
    with traversal_tree(tmp_path) as (r, lang, parser, tree, root, source, path):
        def check(node, expected, parent=None):
            kind, children = expected
            assert r.ts_node_type(node) == kind
            if parent is None:
                assert r.ts_node_is_null(r.ts_node_parent(node))
            else:
                assert r.ts_node_eq(r.ts_node_parent(node), parent)
            actual = visible_children(r, node)
            assert len(actual) == len(children)
            total = 1
            for index, (child, description) in enumerate(zip(actual, children)):
                total += check(child, description, node)
                for delta, method in [(-1, r.ts_node_prev_sibling), (1, r.ts_node_next_sibling)]:
                    other = index + delta
                    result = method(child)
                    if 0 <= other < len(actual):
                        assert r.ts_node_eq(result, actual[other])
                    else:
                        assert r.ts_node_is_null(result)
                for delta, method in [(-1, r.ts_node_prev_named_sibling), (1, r.ts_node_next_named_sibling)]:
                    candidates = range(index + delta, len(actual) if delta > 0 else -1, delta)
                    neighbor = next((actual[j] for j in candidates if r.ts_node_is_named(actual[j])), None)
                    result = method(child)
                    if neighbor is None:
                        assert r.ts_node_is_null(result)
                    else:
                        assert r.ts_node_eq(result, neighbor)
            named = [n for n in actual if r.ts_node_is_named(n)]
            got_named = visible_children(r, node, named=True)
            assert len(got_named) == len(named)
            assert all(r.ts_node_eq(a, b) for a, b in zip(named, got_named))
            assert r.ts_node_is_null(r.ts_node_child(node, len(actual)))
            assert r.ts_node_is_null(r.ts_node_named_child(node, len(named)))
            assert r.ts_node_descendant_count(node) == total
            return total
        check(root, SHAPE)
        for method in (r.ts_node_next_sibling, r.ts_node_prev_sibling,
                       r.ts_node_next_named_sibling, r.ts_node_prev_named_sibling):
            assert r.ts_node_is_null(method(root))


def test_f06_t03(tmp_path):
    with traversal_tree(tmp_path) as (r, lang, parser, tree, root, source, path):
        for node in descendants(r, root):
            kind = r.ts_node_type(node)
            fields = {b'item': b'binding', b'value': None} if kind == b'statement' else ({b'inner': b'number'} if kind == b'group' else {})
            for name in (b'item', b'value', b'inner', b'unknown'):
                ident = r.ts_language_field_id_for_name(lang, name, len(name))
                by_name = r.ts_node_child_by_field_name(node, name, len(name))
                by_id = r.ts_node_child_by_field_id(node, ident)
                if name not in fields:
                    assert r.ts_node_is_null(by_name)
                    assert r.ts_node_is_null(by_id)
                else:
                    expected_index = 1 if name in (b'item', b'inner') else 3
                    expected = r.ts_node_child(node, expected_index)
                    assert r.ts_node_eq(by_name, expected)
                    assert r.ts_node_eq(by_id, expected)
                    if fields[name] is not None:
                        assert r.ts_node_type(by_name) == fields[name]
            for named in (False, True):
                children = visible_children(r, node, named)
                reader = r.ts_node_field_name_for_named_child if named else r.ts_node_field_name_for_child
                expected_fields = ([b'item', b'value'] if named else [None, b'item', None, b'value', None]) if kind == b'statement' else (([b'inner'] if named else [None, b'inner', None]) if kind == b'group' else [None] * len(children))
                assert [reader(node, i) for i in range(len(children))] == expected_fields
                assert reader(node, len(children)) is None


def test_f06_t04(tmp_path):
    with traversal_tree(tmp_path) as (r, lang, parser, tree, root, source, path):
        queries = [(0, 31, b'document', b'document'), (0, 17, b'statement', b'statement'),
                   (0, 3, b'let', b'statement'), (4, 9, b'binding', b'binding'),
                   (12, 13, b'(', b'group'), (13, 14, b'number', b'number'),
                   (12, 16, b'group', b'group'), (10, 16, b'statement', b'statement'),
                   (18, 21, b'let', b'statement'), (29, 30, b'number', b'number')]
        expected_nodes = list(descendants(r, root))
        for start, end, all_kind, named_kind in queries:
            for named, expected_kind in [(False, all_kind), (True, named_kind)]:
                prefix = 'ts_node_' + ('named_' if named else '') + 'descendant_for_'
                for suffix, args in [('byte_range', (start, end)),
                                     ('point_range', (source_point(source, start), source_point(source, end)))]:
                    result = getattr(r, prefix + suffix)(root, *args)
                    # Find the independently specified enclosing kind at this range.
                    expected = [n for n in expected_nodes if r.ts_node_type(n) == expected_kind
                                and r.ts_node_start_byte(n) <= start and r.ts_node_end_byte(n) >= end]
                    assert len(expected) == 1
                    assert r.ts_node_eq(result, expected[0])
        for named in (False, True):
            prefix = 'ts_node_' + ('named_' if named else '') + 'descendant_for_'
            assert r.ts_node_is_null(getattr(r, prefix + 'byte_range')(root, 15, 13))
            assert r.ts_node_is_null(getattr(r, prefix + 'point_range')(root, source_point(source, 18), source_point(source, 13)))
        first = r.ts_node_child(root, 0)
        for location, all_index, named_index in [(0, 0, 1), (3, 1, 1), (9, 2, 3),
                                                  (11, 3, 3), (16, 4, None), (17, None, None), (99, None, None)]:
            for method, index in [(r.ts_node_first_child_for_byte, all_index),
                                  (r.ts_node_first_named_child_for_byte, named_index)]:
                result = method(first, location)
                if index is None:
                    assert r.ts_node_is_null(result)
                else:
                    assert r.ts_node_eq(result, r.ts_node_child(first, index))
        group = r.ts_node_child(first, 3)
        assert r.ts_node_eq(r.ts_node_named_descendant_for_byte_range(group, 12, 16), group)


def test_f06_t05(tmp_path):
    with traversal_tree(tmp_path) as (r, lang, parser, tree, root, source, path):
        for starting_node, shape in [(root, SHAPE), (r.ts_node_child(root, 0), SHAPE[1][0])]:
            cursor = r.ts_tree_cursor_new(starting_node)
            pointer = C.byref(cursor)
            def failed(method):
                before = cursor_snapshot(r, cursor)
                assert not method(pointer)
                assert cursor_snapshot(r, cursor) == before
            def visit(expected, depth, index, field):
                kind, children = expected
                current = r.ts_tree_cursor_current_node(pointer)
                assert r.ts_node_type(current) == kind
                assert r.ts_tree_cursor_current_depth(pointer) == depth
                assert r.ts_tree_cursor_current_descendant_index(pointer) == index
                assert r.ts_tree_cursor_current_field_name(pointer) == field
                ident = r.ts_language_field_id_for_name(lang, field, len(field)) if field else 0
                assert r.ts_tree_cursor_current_field_id(pointer) == ident
                origin = cursor_snapshot(r, cursor)
                if not children:
                    failed(r.ts_tree_cursor_goto_first_child)
                    failed(r.ts_tree_cursor_goto_last_child)
                    return 1
                assert r.ts_tree_cursor_goto_first_child(pointer)
                failed(r.ts_tree_cursor_goto_previous_sibling)
                size, child_snapshots = 1, []
                for i, child_shape in enumerate(children):
                    child_field = ({1: b'item', 3: b'value'}.get(i) if kind == b'statement'
                                   else (b'inner' if kind == b'group' and i == 1 else None))
                    size += visit(child_shape, depth + 1, index + size, child_field)
                    child_snapshots.append(cursor_snapshot(r, cursor))
                    if i + 1 < len(children):
                        assert r.ts_tree_cursor_goto_next_sibling(pointer)
                failed(r.ts_tree_cursor_goto_next_sibling)
                assert r.ts_tree_cursor_goto_parent(pointer)
                assert cursor_snapshot(r, cursor) == origin
                assert r.ts_tree_cursor_goto_last_child(pointer)
                for i in range(len(children) - 1, -1, -1):
                    assert cursor_snapshot(r, cursor) == child_snapshots[i]
                    if i:
                        assert r.ts_tree_cursor_goto_previous_sibling(pointer)
                failed(r.ts_tree_cursor_goto_previous_sibling)
                assert r.ts_tree_cursor_goto_parent(pointer)
                assert cursor_snapshot(r, cursor) == origin
                return size
            try:
                for method in (r.ts_tree_cursor_goto_parent, r.ts_tree_cursor_goto_next_sibling,
                               r.ts_tree_cursor_goto_previous_sibling):
                    failed(method)
                visit(shape, 0, 0, None)
            finally:
                r.ts_tree_cursor_delete(pointer)


def test_f06_t06(tmp_path):
    with traversal_tree(tmp_path) as (r, lang, parser, tree, root, source, path):
        cursor = r.ts_tree_cursor_new(root)
        a = C.byref(cursor)
        r.ts_tree_cursor_goto_descendant(a, 5)
        assert cursor_snapshot(r, cursor)[:4] == ((b'group', 12, 16), 2, 5, b'value')
        copied = r.ts_tree_cursor_copy(a)
        b = C.byref(copied)
        try:
            saved = cursor_snapshot(r, cursor)
            assert cursor_snapshot(r, copied) == saved
            assert r.ts_tree_cursor_goto_first_child(b)
            assert node_signature(r, r.ts_tree_cursor_current_node(b)) == (b'(', 12, 13)
            assert cursor_snapshot(r, cursor) == saved
            copied_position = cursor_snapshot(r, copied)
            r.ts_tree_cursor_goto_descendant(a, 14)
            assert cursor_snapshot(r, cursor)[:3] == ((b'number', 29, 30), 2, 14)
            assert cursor_snapshot(r, copied) == copied_position
            r.ts_tree_cursor_goto_descendant(a, 3)
            assert cursor_snapshot(r, cursor)[:3] == ((b'binding', 4, 9), 2, 3)
            group = r.ts_node_child(r.ts_node_child(root, 0), 3)
            r.ts_tree_cursor_reset(a, group)
            assert cursor_snapshot(r, cursor)[:4] == ((b'group', 12, 16), 0, 0, None)
            for move in (r.ts_tree_cursor_goto_parent, r.ts_tree_cursor_goto_next_sibling,
                         r.ts_tree_cursor_goto_previous_sibling):
                before = cursor_snapshot(r, cursor)
                assert not move(a)
                assert cursor_snapshot(r, cursor) == before
            r.ts_tree_cursor_goto_descendant(a, 2)
            assert cursor_snapshot(r, cursor)[:4] == ((b'number', 13, 15), 1, 2, b'inner')
            # reset_to preserves the source cursor's root and ancestry.
            r.ts_tree_cursor_reset_to(a, b)
            assert cursor_snapshot(r, cursor) == cursor_snapshot(r, copied)
            assert r.ts_tree_cursor_goto_parent(a)
            assert r.ts_tree_cursor_goto_parent(a)
            assert r.ts_node_type(r.ts_tree_cursor_current_node(a)) == b'statement'
            assert r.ts_tree_cursor_goto_parent(a)
            assert r.ts_node_eq(r.ts_tree_cursor_current_node(a), root)
            assert r.ts_tree_cursor_current_depth(a) == 0
            assert r.ts_tree_cursor_current_descendant_index(a) == 0
            boundary = cursor_snapshot(r, cursor)
            assert not r.ts_tree_cursor_goto_parent(a)
            assert cursor_snapshot(r, cursor) == boundary
            assert cursor_snapshot(r, copied) == copied_position
            statement = r.ts_node_child(root, 0)
            for method, location, index, expected in [
                (r.ts_tree_cursor_goto_first_child_for_byte, 9, 2, (b'=', 10, 11)),
                (r.ts_tree_cursor_goto_first_child_for_point, source_point(source, 11), 3, (b'group', 12, 16)),
            ]:
                r.ts_tree_cursor_reset(a, statement)
                assert method(a, location) == index
                assert node_signature(r, r.ts_tree_cursor_current_node(a)) == expected
                assert r.ts_tree_cursor_current_depth(a) == 1
            for method, location in [(r.ts_tree_cursor_goto_first_child_for_byte, 17),
                                      (r.ts_tree_cursor_goto_first_child_for_point, source_point(source, 17))]:
                r.ts_tree_cursor_reset(a, statement)
                before = cursor_snapshot(r, cursor)
                assert method(a, location) == -1
                assert cursor_snapshot(r, cursor) == before
        finally:
            r.ts_tree_cursor_delete(b)
            r.ts_tree_cursor_delete(a)


def test_f06_t07(tmp_path):
    with traversal_tree(tmp_path) as (r, lang, parser, tree, root, source, path):
        assert parse_sexpression(tree_expression(r, root)) == (
            'document', ('statement', 'item:', ('binding',), 'value:',
                         ('group', 'inner:', ('number',))),
            ('statement', 'item:', ('binding',), 'value:', ('number',)))
        statement = r.ts_node_child(root, 1)
        assert parse_sexpression(tree_expression(r, statement)) == (
            'statement', 'item:', ('binding',), 'value:', ('number',))
        assert parse_sexpression(tree_expression(r, r.ts_node_child(statement, 1))) == ('binding',)


def test_f06_t08(tmp_path):
    from collections import Counter
    with traversal_tree(tmp_path) as (r, lang, parser, tree, root, source, path):
        expected = []
        def describe(shape, parent=None, field=None):
            kind, children = shape
            index = len(expected)
            expected_kind, start, end = SPANS[index]
            assert kind == expected_kind
            a, b = source_point(source, start), source_point(source, end)
            text = source[start:end].decode() if not children and kind in {b'binding', b'number'} else None
            expected.append((kind.decode(), field, (a.row, a.column, b.row, b.column), text, parent))
            for i, child in enumerate(children):
                child_field = ({1: 'item', 3: 'value'}.get(i) if kind == b'statement'
                               else ('inner' if kind == b'group' and i == 1 else None))
                describe(child, index, child_field)
        describe(SHAPE)
        outputs = {}
        for flag in ('--cst', '--xml'):
            result = run_command(CLI, ['parse', '--lib-path', str(path), '--lang-name', 'traversal', flag],
                                 product_dir=ROOT, env=os.environ, input=source)
            assert result.returncode == 0, result.stderr.decode(errors='replace')
            outputs[flag] = result.stdout
        assert cst_records(outputs['--cst']) == expected
        # The CLI emits a blank line before its XML declaration.
        xml = parse_xml(outputs['--xml'].lstrip(b' \t\r\n'))
        assert xml.tag == 'sources'
        sources = xml.findall('source')
        assert len(sources) == 1
        documents = list(sources[0])
        assert len(documents) == 1
        def xml_check(element, index):
            kind, field, span, text, parent = expected[index]
            assert element.tag == kind
            assert element.attrib.get('field') == field
            assert tuple(int(element.attrib[k]) for k in ('srow', 'scol', 'erow', 'ecol')) == span
            named = [i for i, row in enumerate(expected) if row[4] == index
                     and row[0] in {'document', 'statement', 'binding', 'group', 'number'}]
            assert len(element) == len(named)
            for child, target in zip(element, named):
                xml_check(child, target)
            if not named:
                assert element.text == text
            elif kind == 'group':
                assert element.text.strip() == '('
                assert element[0].tail.strip() == ')'
            elif kind == 'statement':
                assert element.text.strip() == 'let'
                assert element[0].tail.strip() == '='
                assert element[-1].tail.strip() == ';'
        xml_check(documents[0], 0)
        dot = tmp_path / 'tree.dot'
        with dot.open('wb') as stream:
            r.ts_tree_print_dot_graph(tree, stream.fileno())
        graph = graphviz_tree(dot)
        labels, attributes = {}, {}
        for node in graph['objects']:
            if 'label' in node:
                labels[node['_gvid']] = node['label']
                attributes[node['_gvid']] = node
        visible_kinds = {row[0] for row in expected}
        selected = {identity for identity, label in labels.items() if label in visible_kinds}
        assert Counter(labels[i] for i in selected) == Counter(row[0] for row in expected)
        edges = {}
        for edge in graph['edges']:
            edges.setdefault(edge['tail'], []).append(edge['head'])
        # Hidden graph nodes may sit between visible nodes. Collapse those
        # paths without depending on their names, count, numbering or layout.
        visible_edges = {}
        for identity in selected:
            pending = list(edges.get(identity, []))
            seen = set()
            visible_edges[identity] = []
            while pending:
                child = pending.pop()
                assert child not in seen, 'Graph contains a cycle or shared tree child'
                seen.add(child)
                if child in selected:
                    visible_edges[identity].append(child)
                else:
                    pending.extend(edges.get(child, []))
        roots = [i for i in selected if labels[i] == 'document']
        assert len(roots) == 1
        parent_counts = Counter(child for children in visible_edges.values() for child in children)
        assert parent_counts[roots[0]] == 0
        assert all(parent_counts[i] == 1 for i in selected - {roots[0]})
        visited = set()
        def actual_shape(identity):
            assert identity not in visited, 'Graph repeats a visible occurrence'
            visited.add(identity)
            return (labels[identity], tuple(sorted(actual_shape(child) for child in visible_edges[identity])))
        def wanted_shape(shape):
            return (shape[0].decode(), tuple(sorted(wanted_shape(child) for child in shape[1])))
        # FP-06.07 fixes ancestry, not DOT node identities or sibling layout.
        assert actual_shape(roots[0]) == wanted_shape(SHAPE)
        assert visited == selected
        tooltip = attributes[roots[0]]['tooltip']
        range_line = [line for line in tooltip.splitlines() if line.startswith('range: ')]
        assert range_line == [f'range: 0 - {len(source)}']
