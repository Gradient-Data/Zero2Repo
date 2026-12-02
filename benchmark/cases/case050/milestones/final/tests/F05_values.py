# feature: F05
import base64

from _helpers import assert_data_equal

import pytest

from F02_helpers import (
    build_constraint_driver, inspect_constraints,
    assert_constraint_value, assert_constraint_failure,
)
from F03_helpers import build_structure_driver, inspect_structure
from F05_helpers import (
    build_value_driver, inspect_value, assert_inspected_data,
    assert_inspected_failure, assert_preserved_inspection,
)


@pytest.fixture(scope="module")
def value_driver(tmp_path_factory):
    return build_value_driver(tmp_path_factory.mktemp("f05-values") / "driver")


@pytest.fixture(scope="module")
def constraint_driver(tmp_path_factory):
    return build_constraint_driver(tmp_path_factory.mktemp("f05-constraints") / "driver")


@pytest.fixture(scope="module")
def structure_driver(tmp_path_factory):
    return build_structure_driver(tmp_path_factory.mktemp("f05-structures") / "driver")


def test_value_states_and_scalar_conversions(value_driver):
    for source, reader, kind, expected in [
        ('null', 'null', 'null', None),
        ('false', 'bool', 'bool', False),
        ('true', 'bool', 'bool', True),
        ('-37', 'int64', 'int', -37),
        ('29', 'uint64', 'int', 29),
        ('1.25', 'float64', 'float', 1.25),
        ('"hello ☃"', 'string', 'string', 'hello ☃'),
        (r"'ab\x00\xff'", 'bytes', 'bytes', base64.b64encode(b'ab\0\xff').decode()),
    ]:
        result = inspect_value(value_driver, source, Read=reader)
        assert result['exists'] is True, result
        assert result['is_concrete'] is True, result
        assert result['kind'] == kind, result
        assert set(result['possible']) == {kind}, result
        assert result['error'] is None, result
        assert result['read_error'] is None, result
        assert_data_equal(result['value'], expected)

    for source, possible in [('int', {'int'}), ('int | string', {'int', 'string'})]:
        result = inspect_value(value_driver, source, Read='int64')
        assert result['exists'] is True, result
        assert result['is_concrete'] is False, result
        assert result['kind'] == '_|_', result
        assert set(result['possible']) == possible, result
        assert result['error'] is None, result
        assert_inspected_failure(result, incomplete=True)
        assert result['read_error']['incomplete'] is True, result

    missing = inspect_value(value_driver, 'present: 4', Path='missing', Read='int64')
    assert missing['exists'] is False, missing
    assert missing['error'] is not None, missing
    assert missing['read_error'] is not None, missing
    assert_inspected_failure(missing, incomplete=True)
    conflict = inspect_value(value_driver, '4 & 5', Read='int64')
    assert conflict['exists'] is True, conflict
    assert conflict['kind'] == '_|_', conflict
    assert set(conflict['possible']) == set(), conflict
    assert_inspected_failure(conflict, incomplete=False)
    assert conflict['read_error']['incomplete'] is False, conflict

    for source, reader in [
        ('1', 'null'), ('1', 'bool'), ('true', 'int64'), ('false', 'uint64'),
        ('"text"', 'float64'), ('true', 'string'), ('1', 'bytes'),
        ('1.5', 'int64'),
    ]:
        result = inspect_value(value_driver, source, Read=reader)
        assert result['error'] is None, result
        assert result['read_error']['incomplete'] is False, result
        assert result['above'] is False and result['below'] is False, result
        assert 'value' not in result, result

    # Requested fixed-width ranges, with their adjacent outside values.
    for reader, endpoints in [('int64', (-2**63, 2**63 - 1)),
                              ('uint64', (0, 2**64 - 1))]:
        for number in endpoints:
            result = inspect_value(value_driver, str(number), Read=reader)
            assert result['read_error'] is None, result
            assert result['value'] == number, result
        for number in (endpoints[0] - 1, endpoints[1] + 1):
            result = inspect_value(value_driver, str(number), Read=reader)
            assert result['error'] is None, result
            assert result['read_error'] is not None, result
            assert result['above'] is True or result['below'] is True, result
            assert 'value' not in result, result
    for number in ('1e400', '-1e400', '1e-400', '-1e-400'):
        result = inspect_value(value_driver, number, Read='float64')
        assert result['error'] is None, result
        assert result['read_error'] is not None, result
        assert result['above'] is True or result['below'] is True, result


def test_navigation_and_category_aware_iteration(value_driver, structure_driver):
    source = '''plain: 7
"zone.label": {steps: [11, 4, 19]}
opt?: string
#Def: bool
_hidden: 9
_#Private: int
'''
    selected = inspect_value(value_driver, source, Path='"zone.label".steps[1]', Read='int64')
    assert_inspected_data(selected, 4)
    assert selected['read_error'] is None, selected
    assert selected['value'] == 4, selected
    assert inspect_structure(structure_driver, '[11, 4, 19]', mode='list')['items'] == [11, 4, 19]
    assert inspect_structure(structure_driver, '[]', mode='list')['items'] == []

    ordinary = {'plain', '"zone.label"'}
    # A hidden definition belongs to two categories, and whether one request
    # also brings the other category along is left open: 'may' is free either way.
    for options, extra, may in [
        ({}, set(), set()),
        ({'Optional': True}, {'opt?'}, set()),
        ({'Definitions': True}, {'#Def'}, {'_#Private'}),
        ({'Hidden': True}, {'_hidden'}, {'#Def', '_#Private'}),
        ({'Optional': True, 'Definitions': True, 'Hidden': True},
         {'opt?', '#Def', '_hidden', '_#Private'}, set()),
    ]:
        result = inspect_value(value_driver, source, mode='fields', **options)
        assert result['error'] is None, result
        fields = {field['selector']: field for field in result['fields']}
        assert len(fields) == len(result['fields']), result
        assert ordinary | extra <= set(fields) <= ordinary | extra | may, result
        expected_types = {
            'plain': ('StringLabel', False, 'int'),
            '"zone.label"': ('StringLabel', False, 'struct'),
            'opt?': ('StringLabel|OptionalConstraint', True, 'string'),
            '#Def': ('DefinitionLabel', False, 'bool'),
            '_hidden': ('HiddenLabel', False, 'int'),
            '_#Private': ('HiddenDefinitionLabel', False, 'int'),
        }
        for selector, field in fields.items():
            category, optional, possible = expected_types[selector]
            assert field['field_type'] == category, field
            assert field['selector_type'] == category, field
            assert field['optional'] is optional, field
            assert field['value']['error'] is None, field
            assert set(field['value']['possible']) == {possible}, field
        assert_inspected_data(fields['plain']['value'], 7)
        assert_inspected_data(fields['"zone.label"']['value'], {'steps': [11, 4, 19]})
        if '_hidden' in fields:
            assert_inspected_data(fields['_hidden']['value'], 9)


def test_non_destructive_path_refinement(value_driver):
    for source, path, fill, expected in [
        ('node: {count: int & >=2}\ndoubled: node.count * 2', 'node.count', '4',
         {'node': {'count': 4}, 'doubled': 8}),
        ('kept: "yes"', 'new.branch.count', '6',
         {'kept': 'yes', 'new': {'branch': {'count': 6}}}),
        ('close({count: int})', 'count', '5', {'count': 5}),
        ('[int, "keep"]', '[0]', '5', [5, 'keep']),
        ('close({[=~"^slot"]: int})', 'slotA', '3', {'slotA': 3}),
    ]:
        result = inspect_value(value_driver, source, mode='fill', FillPath=path, Fill=fill)
        assert_inspected_data(result['filled'], expected)
        assert_preserved_inspection(result['before'], result['after'])
        assert_preserved_inspection(result['before_selection'], result['after_selection'])

    # FP-05.03 refines the selected prefix without fixing an open tail's length.
    result = inspect_value(value_driver, '[int, ...string]', mode='fill', FillPath='[0]', Fill='5')
    assert result['filled']['error'] is None, result
    assert_inspected_data(result['selection'], 5)
    assert_preserved_inspection(result['before'], result['after'])
    assert_preserved_inspection(result['before_selection'], result['after_selection'])

    for source, path, fill in [
        ('node: count: int & >=2', 'node.count', '1'),
        ('node: count: 4', 'node.count', '5'),
        ('node: count: int', 'node.count', '"bad"'),
        ('close({count: int})', 'extra.deep', '3'),
    ]:
        result = inspect_value(value_driver, source, mode='fill', FillPath=path, Fill=fill)
        assert_inspected_failure(result['filled'], incomplete=False)
        assert_preserved_inspection(result['before'], result['after'])
        assert_preserved_inspection(result['before_selection'], result['after_selection'])

    # Refining with a constraint must retain both it and the old constraint.
    for next_value, accepted, original_accepted in [('5', True, True), ('1', False, False), ('8', False, True)]:
        result = inspect_value(value_driver, 'count: int & >=2', mode='fill',
                               FillPath='count', Fill='<=7', Then=next_value)
        assert result['filled']['error'] is None, result
        assert_inspected_failure(result['selection'], incomplete=True)
        if accepted:
            assert_inspected_data(result['then'], {'count': int(next_value)})
        else:
            assert_inspected_failure(result['then'], incomplete=False)
        if original_accepted:
            assert_inspected_data(result['original_then'], {'count': int(next_value)})
        else:
            assert_inspected_failure(result['original_then'], incomplete=False)
        assert_preserved_inspection(result['before'], result['after'])
        assert_preserved_inspection(result['before_selection'], result['after_selection'])


def test_semantic_equality_and_schema_containment(value_driver):
    left = '{name: "oak", nested: {items: [1, {flag: true}]}, spare?: int}'
    for right, expected in [
        ('{nested: {items: [1, {flag: true}]}, name: "oak", spare?: string, other?: bool}', True),
        ('{name: "oak", nested: {items: [1, {flag: false}]}}', False),
        ('{name: "oak", nested: {items: [1]}}', False),
        ('{name: "oak", nested: {items: [1, {flag: true}]}, extra: 3}', False),
        ('{name: "ash", nested: {items: [1, {flag: true}]}}', False),
    ]:
        result = inspect_value(value_driver, left, mode='equals', Other=right)
        assert result['equal'] is expected, result
        assert result['reverse_equal'] is expected, result
    for a, b, expected in [('3', '1+2', True), ('3', '4', False), ('"3"', '3', False),
                           ('[1,2]', '[2,1]', False)]:
        result = inspect_value(value_driver, a, mode='equals', Other=b)
        assert result['equal'] is expected, result
        assert result['reverse_equal'] is expected, result

    for schema, candidate, final, accepted in [
        ('int & >=2 & <=8', '5', False, True),
        ('5', 'int & >=2 & <=8', False, False),
        ('int & >=2 & <=8', '9', False, False),
        ('int', '"5"', False, False),
        ('{node: {count: int}, items: [...string]}', '{node: {count: 4}, items: ["a","b"]}', False, True),
        ('{node: {count: int}, items: [...string]}', '{node: {count: "bad"}, items: ["a"]}', False, False),
        ('{count: int}', '{count: 4, extra: true}', False, True),
        ('close({count: int})', '{count: 4, extra: true}', False, False),
        ('close({count: int})', '{count: 4}', True, True),
        ('{count?: int}', '{}', False, False),
        ('{count?: int}', '{}', True, True),
        ('{count?: int}', '{count: "bad"}', True, False),
    ]:
        result = inspect_value(value_driver, schema, mode='subsume', Other=candidate, Final=final)
        if accepted:
            assert result['error'] is None, result
        else:
            assert result['error'] is not None, result


def test_source_syntax_and_independent_metadata(value_driver, constraint_driver):
    schema = '{count: int & >=2 & <=7, label: string}'
    raw = inspect_value(value_driver, schema, mode='syntax')
    assert raw['rebuilt']['error'] is None, raw
    assert_inspected_failure(raw['rebuilt'], incomplete=True)
    assert_constraint_value(inspect_constraints(constraint_driver, raw['source'], '{count: 5, label: "live"}'),
                            {'count': 5, 'label': 'live'})
    for data, path in [('{count: 1, label: "live"}', ['count']),
                       ('{count: 8, label: "live"}', ['count']),
                       ('{count: 5.5, label: "live"}', ['count']),
                       ('{count: 5, label: 2}', ['label'])]:
        assert_constraint_failure(inspect_constraints(constraint_driver, raw['source'], data), path)
    unresolved = inspect_value(value_driver, schema, mode='syntax', Concrete=True)
    # Concrete source refusal must survive rebuilding; its error subtype is
    # not assigned by the interface.
    if unresolved['format_error'] is not None:
        assert 'source' not in unresolved and 'rebuilt' not in unresolved, unresolved
    else:
        for key in ('error', 'concrete_error', 'marshal_error'):
            assert unresolved['rebuilt'][key] is not None, unresolved
        assert 'data' not in unresolved['rebuilt'], unresolved
    concrete = inspect_value(value_driver, '{count: 2+3, label: "live", #S: int, opt?: string}',
                             mode='syntax', Concrete=True)
    assert_inspected_data(concrete['rebuilt'], {'count': 5, 'label': 'live'})
    output_fields = inspect_value(value_driver, concrete['source'], mode='fields',
                                  Definitions=True, Hidden=True, Optional=True)
    assert output_fields['error'] is None, output_fields
    assert {field['selector'] for field in output_fields['fields']} == {'count', 'label'}, output_fields

    unresolved_metadata = inspect_value(
        value_driver, '// Level documentation.\nlevel: int & >=2 @measure("bound", unit=m)\n',
        mode='metadata', Path='level', Attribute='measure')
    assert unresolved_metadata['value']['error'] is None, unresolved_metadata
    assert_inspected_failure(unresolved_metadata['value'], incomplete=True)
    assert [text.strip() for text in unresolved_metadata['docs']] == ['Level documentation.'], unresolved_metadata
    assert unresolved_metadata['attribute_error'] is None, unresolved_metadata
    assert unresolved_metadata['argument_error'] is None, unresolved_metadata
    assert unresolved_metadata['argument'] == 'bound', unresolved_metadata
    assert unresolved_metadata['lookup_error'] is None, unresolved_metadata
    assert unresolved_metadata['found'] is True, unresolved_metadata
    assert unresolved_metadata['unit'] == 'm', unresolved_metadata
    assert unresolved_metadata['position'] == {'valid': True, 'file': 'inspection.velnora', 'line': 2, 'column': 1}, unresolved_metadata

    source = ('// Distance documentation.\n'
              'distance: 17 @measure("linear", unit=km)\n'
              '// Time documentation.\n'
              'duration: 23 @measure("temporal", unit=s)\n'
              'nested: {target: 31}\n'
              'ref: nested.target\n'
              'computed: distance + duration\n')
    for path, doc, argument, unit, line, value in [
        ('distance', 'Distance documentation.', 'linear', 'km', 2, 17),
        ('duration', 'Time documentation.', 'temporal', 's', 4, 23),
    ]:
        result = inspect_value(value_driver, source, mode='metadata', Path=path, Attribute='measure')
        assert [text.strip() for text in result['docs']] == [doc], result
        assert result['attribute_error'] is None, result
        assert result['attribute_name'] == 'measure', result
        assert result['argument_error'] is None, result
        assert result['argument'] == argument, result
        assert result['lookup_error'] is None and result['found'] is True, result
        assert result['unit'] == unit, result
        assert result['position'] == {'valid': True, 'file': 'inspection.velnora', 'line': line, 'column': 1}, result
        assert_inspected_data(result['value'], value)

    ref = inspect_value(value_driver, source, mode='metadata', Path='ref')
    assert ref['reference_exists'] is True, ref
    assert ref['reference_path'] == 'nested.target', ref
    assert_inspected_data(ref['reference_target'], 31)
    assert_inspected_data(ref['reference_root'], {
        'distance': 17, 'duration': 23, 'nested': {'target': 31}, 'ref': 31, 'computed': 40,
    })
    for path, value in [('distance', 17), ('computed', 40)]:
        result = inspect_value(value_driver, source, mode='metadata', Path=path)
        assert_inspected_data(result['value'], value)
        assert result['reference_exists'] is False, result
        assert result['reference_path'] == '', result
