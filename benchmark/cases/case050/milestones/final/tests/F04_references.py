# feature: F04
import base64
import json

import pytest

from F02_helpers import (
    build_constraint_driver, inspect_constraints,
    assert_constraint_value, assert_constraint_failure,
)
from F03_helpers import build_structure_driver, inspect_structure
from F04_helpers import build_reference_driver, inspect_reference


@pytest.fixture(scope="module")
def f04_drivers(tmp_path_factory):
    root = tmp_path_factory.mktemp("f04")
    return (build_constraint_driver(root / "constraints"),
            build_structure_driver(root / "structures"),
            build_reference_driver(root / "references"))


def test_lexical_references_and_aliases(f04_drivers):
    constraints, _, _ = f04_drivers
    source = '''
outer: 17
forward: later + 2
later: 6
let Saved = outer
nested: {
    before: outer
    outer: 4
    captured: Saved
    deep: {value: outer}
}
"non identifier"~(Alias): {amount: int}
"non identifier": amount: 9
copy: Alias
'''
    assert_constraint_value(inspect_constraints(constraints, source), {
        "outer": 17, "forward": 8, "later": 6,
        "nested": {"before": 4, "outer": 4, "captured": 17, "deep": {"value": 4}},
        "non identifier": {"amount": 9}, "copy": {"amount": 9},
    })
    # A binding names the refined field, including constraints supplied later.
    for binding in ('let Bound = target', 'target~(Bound): {amount: int}'):
        schema = binding + '\ntarget: {amount: int}\ncopy: Bound'
        assert_constraint_value(inspect_constraints(constraints, schema, 'target: amount: 23'),
                                {"target": {"amount": 23}, "copy": {"amount": 23}})
    missing = inspect_constraints(constraints, 'answer: notDeclared + 1')
    assert_constraint_failure(missing, ["answer"])
    assert any(p["file"] == "source0.velnora" and p["line"] == 1 and p["column"] > 0
               for p in missing["validation"]["positions"]), missing


def test_field_and_element_selection(f04_drivers):
    constraints, _, references = f04_drivers
    source = '''
record: {"odd label": {value: 29}, plain: 5}
items: [13, 2, 31]
label: "odd label"
index: 1 + 1
selected: [record.plain, record[label].value, items[index], items[0]]
'''
    assert_constraint_value(inspect_constraints(constraints, source, path="selected"), [5, 29, 31, 13])
    for expression in ('{x: 1}.missing', '[4, 8][2]', '[4, 8][-1]',
                       '(3).x', 'true[0]', '[4, 8]["x"]'):
        result = inspect_constraints(constraints, 'selected: ' + expression)
        for carrier in ("concrete", "marshal_error"):
            assert result[carrier] is not None, result
            assert ["selected"] in result[carrier]["paths"], result
    for source, refinement, expected in [
        ('label: string\nselected: {a: 7, b: 12}[label]', 'label: "b"', 12),
        ('index: int\nselected: [7, 12][index]', 'index: 1', 12),
    ]:
        assert inspect_reference(references, source, path="selected") == {"failed": True, "incomplete": True}
        assert_constraint_failure(inspect_constraints(constraints, source, path="selected"),
                                  ["selected"], incomplete=True)
        assert_constraint_value(inspect_constraints(constraints, source, refinement, path="selected"), expected)


def test_comprehensions_generate_and_unify(f04_drivers):
    constraints, structures, _ = f04_drivers
    source = '''
input: [5, 1, 4]
ordered: [for i, v in input if v > 1 let doubled = v * 2 {i * 100 + doubled}]
nested: [for a in [2, 4] for b in [3, 1] {a * 10 + b}]
fromFields: {for k, v in {east: 3, west: 8} {"\\(k)": v + 2}}
merged: {for part in [{left: 2}, {right: 9}] {same: part}}
'''
    expected = {"input": [5, 1, 4], "ordered": [10, 208], "nested": [23, 21, 43, 41],
                "fromFields": {"east": 5, "west": 10}, "merged": {"same": {"left": 2, "right": 9}}}
    assert_constraint_value(inspect_constraints(constraints, source), expected)
    for expression, name in [
        ('[for i, v in [5, 1, 4] if v > 1 let doubled = v * 2 {i * 100 + doubled}]', "ordered"),
        ('[for a in [2, 4] for b in [3, 1] {a * 10 + b}]', "nested"),
    ]:
        assert inspect_structure(structures, expression, mode="list")["items"] == expected[name]
    generated = '{for k, v in {east: 3, west: 8} {"\\(k)": v + 2}}'
    assert set(inspect_structure(structures, generated)["labels"]) == {"east", "west"}
    # All iterations must contribute, for both list and struct sources.
    numbers = [8, 1, 6, 3, 9, 2, 7, 4]
    fields = {f"entry_{i}": n for i, n in enumerate(numbers)}
    expanded = ('numbers: ' + json.dumps(numbers) + '\nfields: ' + json.dumps(fields)
                + r'''
result: {
    ordered: [for i, n in numbers if n > 3 {i * 100 + n * 2}]
    mapped: {for k, n in fields {"\(k)": n * 3}}
}
''')
    assert_constraint_value(inspect_constraints(constraints, expanded, path="result"), {
        "ordered": [i * 100 + n * 2 for i, n in enumerate(numbers) if n > 3],
        "mapped": {k: n * 3 for k, n in fields.items()},
    })
    conflict = 'merged: {for v in [2, 9] {same: v}}'
    assert_constraint_failure(inspect_constraints(constraints, conflict), ["merged", "same"])
    assert_constraint_value(inspect_constraints(constraints, '[for v in [] {v}]'), [])


def test_conditional_declarations(f04_drivers):
    constraints, structures, references = f04_drivers
    template = '''enabled: %s
result: {always: 3, if enabled {extra: {value: 11}}}
'''
    for enabled, expected in [('true', {"always": 3, "extra": {"value": 11}}),
                              ('false', {"always": 3})]:
        source = template % enabled
        assert_constraint_value(inspect_constraints(constraints, source, path="result"), expected)
        fields = '{let Enabled = ' + enabled + '\nalways: 3\nif Enabled {extra: {value: 11}}}'
        assert set(inspect_structure(structures, fields)["labels"]) == set(expected)
    assert_constraint_failure(inspect_constraints(constraints, template % '1'), ["result"])
    unresolved = template % 'bool'
    assert inspect_reference(references, unresolved, path="result") == {"failed": True, "incomplete": True}
    assert_constraint_failure(inspect_constraints(constraints, unresolved, path="result"), ["result"], incomplete=True)
    for enabled, expected in [('true', {"always": 3, "extra": {"value": 11}}), ('false', {"always": 3})]:
        assert_constraint_value(inspect_constraints(constraints, unresolved, 'enabled: ' + enabled, path="result"), expected)


def test_interpolation_and_dynamic_labels(f04_drivers):
    constraints, _, references = f04_drivers
    source = r'''
name: "café"
count: 6
text: "hello \(name):\(count + 1):\(true)"
raw: 'x\x00'
blob: '\(raw):\(count * 2)'
label: "slot_\(count + 2)"
fields: {"\(label)": {value: count * 3}}
selected: fields[label].value
'''
    text = inspect_reference(references, source, path="text", kind="string")
    assert text == {"failed": False, "incomplete": False, "read_failed": False,
                    "read_incomplete": False, "value": "hello café:7:true"}
    blob = inspect_reference(references, source, path="blob", kind="bytes")
    assert blob == {"failed": False, "incomplete": False, "read_failed": False,
                    "read_incomplete": False, "value": base64.b64encode(b"x\x00:12").decode()}
    assert_constraint_value(inspect_constraints(constraints, source, path="fields"), {"slot_8": {"value": 18}})
    assert_constraint_value(inspect_constraints(constraints, source, path="selected"), 18)
    for source, path, kind, expected in [
        (r'n: int, result: "n=\(n)"', 'result', 'string', 'n=4'),
        (r"n: int, result: 'n=\(n)'", 'result', 'bytes', base64.b64encode(b'n=4').decode()),
        (r'n: int, result: {"item_\(n)": 7}', 'result', '', {"item_4": 7}),
    ]:
        state = inspect_reference(references, source, path=path, kind=kind)
        assert state["failed"] is True and state["incomplete"] is True, state
        if kind:
            assert state["read_failed"] is True and state["read_incomplete"] is True, state
            assert inspect_reference(references, source, 'n: 4', path=path, kind=kind)["value"] == expected
        else:
            assert_constraint_value(inspect_constraints(constraints, source, 'n: 4', path=path), expected)


def test_reference_cycles_with_refinement(f04_drivers):
    constraints, _, references = f04_drivers
    cycle = 'a: b\nb: c\nc: a'
    assert inspect_reference(references, cycle) == {"failed": True, "incomplete": True}
    unresolved = inspect_constraints(constraints, cycle)
    assert unresolved["validation"] is None, unresolved
    for carrier in ("concrete", "marshal_error"):
        assert unresolved[carrier] is not None, unresolved
    for refinement, expected in [('b: 19', 19), ('c: "resolved"', "resolved")]:
        assert_constraint_value(inspect_constraints(constraints, cycle, refinement),
                                {"a": expected, "b": expected, "c": expected})
    conflict = inspect_constraints(constraints, cycle, 'a: 19\nc: 21')
    assert conflict["validation"] is not None, conflict
    assert conflict["concrete"] is not None and conflict["marshal_error"] is not None, conflict
    assert inspect_reference(references, cycle, 'a: 19\nc: 21') == {"failed": True, "incomplete": False}
