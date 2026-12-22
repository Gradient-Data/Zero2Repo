# feature: F03
import json

import pytest

from _helpers import build_cli, run_process
from F06_helpers import assert_package_rejected
from F02_helpers import (
    build_constraint_driver, inspect_constraints,
    assert_constraint_value, assert_constraint_failure,
)
from F03_helpers import build_structure_driver, inspect_structure


@pytest.fixture(scope="module")
def constraint_driver(tmp_path_factory):
    return build_constraint_driver(tmp_path_factory.mktemp("f03-constraints") / "driver")


@pytest.fixture(scope="module")
def structure_driver(tmp_path_factory):
    return build_structure_driver(tmp_path_factory.mktemp("f03-structures") / "driver")


def test_recursive_structs_and_closedness(constraint_driver):
    probe = lambda *s: inspect_constraints(constraint_driver, *s)
    left = 'node: {a: int, nested: {x: int}}'
    right = 'node: {a: 7, nested: {x: 3, y: "kept"}, b: true}'
    expected = {"node": {"a": 7, "nested": {"x": 3, "y": "kept"}, "b": True}}
    assert_constraint_value(probe(left, right), expected)
    assert_constraint_value(probe(right, left), expected)
    assert_constraint_failure(probe(left, 'node: {a: 7, nested: {x: "wrong"}}'), ["node", "nested", "x"])
    for schema in ('node: close({a: int})', '#S: {a: int}\nnode: #S'):
        assert_constraint_value(probe(schema, 'node: {a: 7}'), {"node": {"a": 7}})
        assert_constraint_failure(probe(schema, 'node: {a: 7, extra: 8}'), ["node", "extra"])
    nested = '#S: {child: {x: int}}\nnode: #S'
    assert_constraint_value(probe(nested, 'node: child: x: 2'), {"node": {"child": {"x": 2}}})
    assert_constraint_failure(probe(nested, 'node: child: {x: 2, extra: 4}'), ["node", "child", "extra"])
    for schema in ('#S: {child: {x: int, ...}}\nnode: #S',
                   'node: close({[=~"^slot"]: int})'):
        data, expected = (('node: child: {x: 2, extra: 4}', {"node": {"child": {"x": 2, "extra": 4}}})
                          if 'child' in schema else ('node: slotA: 5', {"node": {"slotA": 5}}))
        assert_constraint_value(probe(schema, data), expected)


def test_optional_and_required_fields(constraint_driver, structure_driver):
    optional = 'count?: int & >=2'
    assert_constraint_value(inspect_constraints(constraint_driver, optional), {})
    assert inspect_structure(structure_driver, optional)["labels"] == []
    for marker in ('?', '!'):
        schema = f'count{marker}: int & >=2'
        assert_constraint_value(inspect_constraints(constraint_driver, schema, 'count: 4'), {"count": 4})
        for data in ('count: 1', 'count: "wrong"'):
            assert_constraint_failure(inspect_constraints(constraint_driver, schema, data), ["count"])
    missing = inspect_constraints(constraint_driver, 'count!: int & >=2')
    assert_constraint_failure(missing, ["count"], incomplete=True)


def test_field_patterns_intersect(constraint_driver, structure_driver):
    schema = '{[string]: int, [=~"^meter_"]: >=2, [=~"_limit$"]: <=8}'
    assert_constraint_value(inspect_constraints(constraint_driver, schema), {})
    assert inspect_structure(structure_driver, schema)["labels"] == []
    data = '{meter_limit: 5, meter_rate: 12, other_limit: -3, plain: -10}'
    expected = {"meter_limit": 5, "meter_rate": 12, "other_limit": -3, "plain": -10}
    assert_constraint_value(inspect_constraints(constraint_driver, schema, data), expected)
    assert set(inspect_structure(structure_driver, schema, data)["labels"]) == set(expected)
    for label, value in [('meter_limit', '1'), ('meter_limit', '9'), ('meter_rate', '0'),
                         ('other_limit', '10'), ('plain', '"wrong"')]:
        assert_constraint_failure(inspect_constraints(constraint_driver, schema, f'{label}: {value}'), [label])


def test_definitions_and_hidden_values(constraint_driver, structure_driver):
    source = '#Bound: int & >=2\n_limit: int & <=8\n#Unused: string\n_spare: bool\nvalue: #Bound & _limit'
    assert_constraint_value(inspect_constraints(constraint_driver, source, 'value: 5'), {"value": 5})
    for name in ('#Bound', '_limit', '#Unused', '_spare'):
        result = inspect_structure(structure_driver, source, mode="lookup", name=name)
        assert result == {"exists": True, "valid": True, "concrete": False}, result
    for value in ('1', '9', '"wrong"'):
        assert_constraint_failure(inspect_constraints(constraint_driver, source, f'value: {value}'), ["value"])


def test_closed_and_open_lists(constraint_driver, structure_driver):
    for schema, data, expected in [
        ('[int, string]', '[3, "tail"]', [3, "tail"]),
        ('[int, ...string]', '[3]', [3]),
        ('[int, ...string]', '[3, "a", "b"]', [3, "a", "b"]),
        ('[...int]', '[]', []),
        ('[int, ...int]', '[3, 4, 5]', [3, 4, 5]),
    ]:
        assert_constraint_value(inspect_constraints(constraint_driver, schema, data), expected)
        assert inspect_structure(structure_driver, schema, data, mode="list")["items"] == expected
    for schema, data, path in [
        ('[int, string]', '[3]', None),
        ('[int, string]', '[3, "a", "b"]', None),
        ('[int, string]', '["bad", "a"]', ['0']),
        ('[int, string]', '[3, 4]', ['1']),
        ('[int, ...string]', '[]', None),
        ('[int, ...string]', '[3, "a", 4]', ['2']),
    ]:
        assert_constraint_failure(inspect_constraints(constraint_driver, schema, data), path)
    # FP-03.05 requires the conflicting position, but does not prioritize it
    # over the unresolved open tail when complete data is requested.
    result = inspect_constraints(constraint_driver, '[int, ...int]', '[3, string, ...string]')
    assert result["validation"] is not None, result
    assert ["1"] in result["validation"]["paths"], result
    assert result["concrete"] is not None and result["marshal_error"] is not None, result
    assert "value" not in result, result
    # Close the length so every carrier can identify the element conflict.
    result = inspect_constraints(constraint_driver, '[int, ...int]', '[3, string, ...string]', '[3, _]')
    assert_constraint_failure(result, ["1"])


def test_embedding_and_explicit_spreading(tmp_path):
    cli = build_cli(tmp_path / 'velnora')
    (tmp_path / 'velnora.mod').mkdir()
    (tmp_path / 'velnora.mod' / 'module.velnora').write_text(
        'module: "structure.test"\nlanguage: version: "v0.18.0"\n', encoding='utf-8')
    source = tmp_path / 'main.velnora'
    for expression, data, expected in [
        ('{#S}', 'a: 3', {"a": 3}),
        ('{#S...}', 'a: 3, extra: true', {"a": 3, "extra": True}),
        ('{{a: >=2}, {b: string}}', 'a: 3, b: "ok"', {"a": 3, "b": "ok"}),
        ('{#S}', 'a: 3, extra: true', None),
        ('{#S...}', 'a: "bad", extra: true', None),
        ('{{a: >=2}, {b: string}}', 'a: 1, b: "ok"', None),
    ]:
        source.write_text(f'package structure\n#S: {{a: int}}\nresult: {expression}\nresult: {{{data}}}\n', encoding='utf-8')
        result = run_process([cli, 'export', '.', '-e', 'result'], cwd=tmp_path)
        if expected is None:
            assert_package_rejected(result)
        else:
            assert result.returncode == 0, result.stderr.decode()
            assert json.loads(result.stdout) == expected
