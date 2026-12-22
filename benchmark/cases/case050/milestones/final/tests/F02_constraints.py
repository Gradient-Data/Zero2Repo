# feature: F02
import base64
import json

import pytest

from F02_helpers import (
    assert_constraint_failure,
    assert_constraint_value,
    build_constraint_driver,
    inspect_constraints,
)


@pytest.fixture(scope="module")
def constraint_driver(tmp_path_factory):
    return build_constraint_driver(tmp_path_factory.mktemp("f02") / "driver")


def test_constraint_intersection(constraint_driver):
    probe = lambda *s: inspect_constraints(constraint_driver, *s)
    constraints = ('item: int', 'item: >=3', 'item: <9')
    for order in (constraints, constraints[::-1]):
        unresolved = probe(*order)
        assert_constraint_failure(unresolved, ["item"], incomplete=True)
        assert_constraint_value(probe(*order, 'item: 6'), {"item": 6})
        for candidate in ('2', '9', '4.5', '"six"'):
            assert_constraint_failure(probe(*order, f'item: {candidate}'), ["item"])
    assert_constraint_value(probe('item: int\nitem: >=3\nitem: 6'), {"item": 6})
    for sources in [("item: 4\nitem: 5",), ("item: 4", "item: 5"),
                    ("item: int", "item: string"), ("item: <3", "item: >=3")]:
        result = probe(*sources)
        assert_constraint_failure(result, ["item"])
        positions = result["validation"]["positions"]
        assert positions, result
        assert all(p["file"] in {f"source{i}.velnora" for i in range(len(sources))}
                   and p["line"] > 0 and p["column"] > 0 for p in positions), result


def test_primitive_constraints_and_bounds(constraint_driver):
    # Each named kind has both admission and rejection evidence; number also admits integers.
    cases = [
        ('null', ['null'], ['false', '0']),
        ('bool', ['true', 'false'], ['1', '"true"']),
        ('int', ['-7', '0', '8'], ['2.5', '"8"']),
        ('number', ['-1.25', '0', '7.5'], ['true', '"7.5"']),
        ('string', ['""', '"violet"'], ["'violet'", '4']),
        ('bytes', ["''", "'violet'"], ['"violet"', 'false']),
    ]
    for constraint, accepted, refused in cases:
        for literal in accepted:
            result = inspect_constraints(constraint_driver, f'item: {constraint}', f'item: {literal}')
            # Read bytes through the JSON representation provided by MarshalJSON.
            expected = {"null": None, "true": True, "false": False, "''": "", "'violet'": base64.b64encode(b"violet").decode()}
            value = expected[literal] if literal in expected else json.loads(literal)
            assert_constraint_value(result, {"item": value})
        for literal in refused:
            assert_constraint_failure(inspect_constraints(constraint_driver, f'item: {constraint}', f'item: {literal}'), ["item"])
    for bound, accepted, refused in [
        ('>=2.5 & <=7.5', ['2.5', '5', '7.5'], ['2.25', '7.75']),
        ('>2.5 & <7.5', ['2.75', '5', '7.25'], ['2.5', '7.5']),
    ]:
        for literal in accepted:
            assert_constraint_value(inspect_constraints(constraint_driver, f'item: {bound}', f'item: {literal}'), {"item": float(literal)})
        for literal in refused:
            assert_constraint_failure(inspect_constraints(constraint_driver, f'item: {bound}', f'item: {literal}'), ["item"])


def test_alternative_narrowing(constraint_driver):
    probe = lambda *s: inspect_constraints(constraint_driver, *s)
    for alternatives in ('item: 2 | 5 | 8', 'item: 8 | 2 | 5'):
        remaining = probe(alternatives, 'item: >=5')
        assert_constraint_failure(remaining, ["item"], incomplete=True)
        selected = inspect_constraints(constraint_driver, alternatives, 'item: >=5', path='item')
        assert selected["preferred"] is False, selected
        for n in (5, 8):
            assert_constraint_value(probe(alternatives, 'item: >=5', f'item: {n}'), {"item": n})
        for n in (2, 6):
            assert_constraint_failure(probe(alternatives, 'item: >=5', f'item: {n}'), ["item"])
        assert_constraint_failure(probe(alternatives, 'item: >8'), ["item"])
    equivalent = inspect_constraints(constraint_driver, '(int & 5) | (>=0 & 5)')
    assert_constraint_value(equivalent, 5)


def test_default_preferences(constraint_driver):
    probe = lambda *s: inspect_constraints(constraint_driver, *s)
    result = probe('*3 | 6 | 9')
    assert_constraint_value(result, 3)
    assert result['preferred'] is True, result
    assert result['default_error'] is None and result['default_value'] == 3, result
    for n in (6, 9):
        assert_constraint_value(probe('*3 | 6 | 9', str(n)), n)
    assert_constraint_value(probe('*3 | 6 | 9', '*3 | 6'), 3)
    shared = probe('*(3 | 6) | 9', '*(6 | 9) | 3')
    assert_constraint_value(shared, 6)
    assert shared['preferred'] is True and shared['default_value'] == 6, shared
    assert_constraint_value(probe('*int | string', '4'), 4)
    for sources, survivors in [
        (('*3 | 6 | 9', '3 | *6 | 9'), (3, 6, 9)),
        (('*3 | 6 | 9', '>3'), (6, 9)),
        (('*(3 | 6) | 9',), (3, 6, 9)),
    ]:
        result = probe(*sources)
        assert_constraint_failure(result, None, incomplete=True)
        assert result['default_error'] is not None, result
        # Incompatible/eliminated preferences must not reappear after further filtering.
        if len(sources) > 1:
            assert result['preferred'] is False, result
        for n in survivors:
            assert_constraint_value(probe(*sources, str(n)), n)
    assert_constraint_value(probe('*3 | 6 | 9', '>6'), 9)


def test_incomplete_schema_output_and_refinement(constraint_driver):
    for schema, accepted, refused, expected in [
        ('payload: int', 'payload: 12', 'payload: "bad"', 12),
        ('payload: >=2 & <8', 'payload: 4', 'payload: 8', 4),
        ('payload: "red" | "blue"', 'payload: "blue"', 'payload: "green"', 'blue'),
    ]:
        result = inspect_constraints(constraint_driver, schema, syntax=True)
        assert_constraint_failure(result, ["payload"], incomplete=True)
        # No source spelling is pinned: the AST's formatted source must preserve its constraint.
        for source in (schema, result['syntax']):
            roundtrip = inspect_constraints(constraint_driver, source)
            assert_constraint_failure(roundtrip, ["payload"], incomplete=True)
            refined = inspect_constraints(constraint_driver, source, accepted)
            assert_constraint_value(refined, {"payload": expected})
            assert_constraint_failure(inspect_constraints(constraint_driver, source, refused), ["payload"])
