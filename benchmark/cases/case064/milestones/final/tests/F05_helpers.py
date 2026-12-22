# feature: F05
"""Semantic readers for public state deltas and named-node markup."""

import json
import re

from F04_helpers import rich_positions, text_positions


def decode_delta(state):
    """Read state, retaining node names/attrs and ignoring only run segmentation."""
    assert state['type'] == 'delta', state
    attrs = {}
    for key, op in state.get('attrs', {}).items():
        assert op['type'] == 'insert', op
        value = op['value']
        attrs[key] = (decode_delta(value) if isinstance(value, dict)
                      and value.get('type') == 'delta' else value)
    positions = []
    for op in state.get('children', []):
        assert op['type'] == 'insert', op
        content = op['insert']
        if isinstance(content, str):
            positions.extend(rich_positions({'children': [op]}))
        else:
            assert isinstance(content, list), op
            for value in content:
                if isinstance(value, dict) and value.get('type') == 'delta':
                    positions.append(('node', decode_delta(value), op.get('format', {})))
                else:
                    positions.extend(rich_positions({'children': [dict(op, insert=[value])]}))
    return {'name': state.get('name'), 'attrs': attrs, 'positions': positions}


def apply_plain_change(positions, edits):
    """Independent edit-position model; edits are caller-specified tuples."""
    result = [(kind, value, dict(fmt)) for kind, value, fmt in positions]
    cursor = 0
    for kind, value, *rest in edits:
        if kind == 'insert':
            result[cursor:cursor] = value
            cursor += len(value)
        elif kind == 'delete':
            del result[cursor:cursor + value]
        elif kind == 'retain':
            assert cursor + value <= len(result)
            if rest:
                for i in range(cursor, cursor + value):
                    tag, item, fmt = result[i]
                    fmt = dict(fmt)
                    for key, setting in rest[0].items():
                        if setting is None:
                            fmt.pop(key, None)
                        else:
                            fmt[key] = setting
                    result[i] = (tag, item, fmt)
            cursor += value
        else:
            raise AssertionError(f'Unknown model edit: {kind}')
    return result


def parse_named_markup(source):
    """Read fragments with named tags and JSON-literal or node attributes.

    Text is preserved, not stripped. Spaces in tag syntax, attribute order,
    and self-closing versus explicitly closed empty nodes are immaterial.
    Malformed output fails; no parse failure becomes an empty tree.
    """
    decoder = json.JSONDecoder()
    i = 0

    def space():
        nonlocal i
        while i < len(source) and source[i].isspace():
            i += 1

    def name():
        nonlocal i
        match = re.match(r'[A-Za-z_][A-Za-z_0-9.-]*', source[i:])
        assert match, (i, source)
        i += len(match[0])
        return match[0]

    def element():
        nonlocal i
        assert source[i] == '<'
        i += 1
        tag = name()
        attrs = {}
        while True:
            space()
            if source.startswith('/>', i):
                i += 2
                return {'name': tag, 'attrs': attrs, 'children': []}
            if source.startswith('>', i):
                i += 1
                break
            key = name()
            assert key not in attrs
            space()
            assert source[i] == '='
            i += 1
            space()
            if source.startswith('<', i):
                attrs[key] = element()
            else:
                attrs[key], i = decoder.raw_decode(source, i)
        children = fragment()
        assert source.startswith('</', i), (i, source)
        i += 2
        assert name() == tag
        space()
        assert source[i] == '>'
        i += 1
        return {'name': tag, 'attrs': attrs, 'children': children}

    def fragment():
        nonlocal i
        children = []
        while i < len(source) and not source.startswith('</', i):
            if source[i] == '<':
                children.append(element())
            else:
                end = source.find('<', i)
                end = len(source) if end == -1 else end
                children.append(source[i:end])
                i = end
        return children

    result = fragment()
    assert i == len(source), (i, source)
    return result


# Preparation uses public edits; every assertion has an independent Python oracle.
TREE_SETUP = r'''
import * as delta from 'lib0/delta';
const doc = new Y.Doc();
const root = doc.get('source', 'Panel');
root.setAttr('count', 2);
root.setAttr('config', {enabled: false, labels: ['one', 'two']});
root.insert(0, 'hi', {strong: true});
const leaf = new Y.Node('Leaf');
root.insert(2, [leaf], {role: 'child'});
leaf.setAttr('level', 3);
leaf.insert(0, 'inside', {ink: 'blue'});
root.insert(3, [{id: 7}]);
root.insert(4, 'end');
'''


def assert_semantic_equal(actual, expected):
    """Compare semantic values without Python's boolean/number equivalence."""
    if isinstance(expected, dict):
        assert isinstance(actual, dict) and actual.keys() == expected.keys(), (actual, expected)
        for key in expected:
            assert_semantic_equal(actual[key], expected[key])
    elif isinstance(expected, (list, tuple)):
        assert type(actual) is type(expected) and len(actual) == len(expected), (actual, expected)
        for observed, wanted in zip(actual, expected):
            assert_semantic_equal(observed, wanted)
    else:
        if type(expected) in (int, float):
            assert type(actual) in (int, float), (actual, expected)
        else:
            assert type(actual) is type(expected), (actual, expected)
        assert actual == expected, (actual, expected)


def _expected_tree():
    return {'name': 'Panel', 'attrs': {
        'count': 2, 'config': {'enabled': False, 'labels': ['one', 'two']}},
        'positions': text_positions('hi', {'strong': True}) + [
            ('node', {'name': 'Leaf', 'attrs': {'level': 3},
                      'positions': text_positions('inside', {'ink': 'blue'})},
             {'role': 'child'}), ('embed', {'id': 7}, {})] + text_positions('end')}

