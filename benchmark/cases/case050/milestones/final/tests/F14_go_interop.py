# feature: F14
"""Acceptance tests for Go values, generated schemas and Go constraints."""
import base64

import pytest

from _helpers import assert_data_equal
from F14_helpers import (
    assert_go_schema, build_interop_driver, generate_go_schema,
    make_go_source_module, observe_interop,
)


@pytest.fixture(scope="module")
def interop(tmp_path_factory):
    return build_interop_driver(tmp_path_factory.mktemp("f14-driver") / "interop")


def test_encode_go_values_and_types(interop):
    # Each category has a content oracle independent of a VELNORA round trip.
    values = [
        ("bool", True, "bool"), ("bool", False, "bool"),
        ("string", "雪\ntext", "string"), ("int64", -9007199254740993, "int"),
        ("uint64", 18446744073709551615, "int"), ("float32", 1.25, "float"),
        ("float64", -6.5, "float"), ("array", [9, -2, 4], "list"),
        ("slice", [8, 3, -7, 2], "list"), ("map", {"left": 17, "right": -8}, "struct"),
        ("record", {"name": "delta", "items": [6, 2], "nested": {"x": [True, False]}}, "struct"),
        ("pointer", 23, "int"), ("pointer", None, "null"),
    ]
    for type_name, value, kind in values:
        observed = observe_interop(interop, "encode", type_name, data=value)
        assert observed["error"] is None, observed
        assert observed["kind"] == kind, observed
        assert_data_equal(observed["value"], value)
    for type_name, data, expected in [
        ("bytes", base64.b64encode(bytes([0, 255, 65, 128])).decode(), bytes([0, 255, 65, 128])),
    ]:
        observed = observe_interop(interop, "encode", type_name, data=data)
        assert observed["error"] is None, observed
        assert observed["kind"] == "bytes", observed
        assert base64.b64decode(observed["bytes"], validate=True) == expected

    probes = {
        "bool": [("true", True), ('"true"', False)],
        "string": [('"word"', True), ("1", False)],
        "bytes": [("'abc'", True), ('"abc"', False)],
        "bytearray": [("''", True), ("'a'", True), ("'abcd'", True), ("[1, 2, 3]", False)],
        "array": [("[8, 2, 6]", True), ("[8, 2]", False), ("[8, 2, 6, 4]", False),
                  ('[8, "2", 6]', False)],
        "slice": [("[]", True), ("[5, 4, 3, 2]", True), ('["5"]', False)],
        "map": [("{a: 5, b: -2}", True), ('{a: "5"}', False)],
        "record": [(' {name: "n", items: [3], nested: {a: [true, false]}}', True),
                   ('{name: "n", items: [3], nested: {a: [1]}}', False)],
        "pointer": [("null", True), ("19", True), ('"19"', False)],
    }
    # All fixed-width integer families must retain both endpoints and reject
    # overflow as well as fractional numbers. Go int/uint use 64-bit ranges.
    for signed in (True, False):
        for bits in (8, 16, 32, 64):
            name = ("int" if signed else "uint") + str(bits)
            lower = -(2 ** (bits - 1)) if signed else 0
            upper = 2 ** (bits - (1 if signed else 0)) - 1
            probes[name] = [(str(lower), True), (str(upper), True),
                            (str(lower - 1), False), (str(upper + 1), False), ("1.5", False)]
    probes["int"] = probes["int64"]
    probes["uint"] = probes["uint64"]
    probes["uintptr"] = probes["uint64"]
    # Floating type conversion supplies general numeric constraints.
    for name in ("float32", "float64"):
        probes[name] = [("1.25", True), ("-17", True), ("1e1000", True), ("-1e1000", True), ('"1.25"', False)]
    for name, cases in probes.items():
        observed = observe_interop(interop, "type", name, probes=[("", data) for data, _ in cases])
        assert observed["error"] is None, observed
        assert [err is None for err in observed["checks"]] == [ok for _, ok in cases], (name, observed)
    for name in ("channel", "function", "complex"):
        observed = observe_interop(interop, "encode", name)
        assert observed["error"] is not None, observed


def test_decode_into_typed_go_destinations(interop):
    cases = [
        ("record", '{name: "nested", items: [31, -4, 7], nested: {a: [false, true], b: []}}',
         {"name": "nested", "items": [31, -4, 7], "nested": {"a": [False, True], "b": []}}),
        ("array", "[17, 5, -9]", [17, 5, -9]),
        ("slice", "[12, 3, 8, -1]", [12, 3, 8, -1]),
        ("map", "{west: 3, east: -4}", {"west": 3, "east": -4}),
        ("pointer", "27", 27), ("pointer", "null", None),
        ("bytes", "'a\\x00\\xff'", base64.b64encode(b"a\x00\xff").decode()),
        ("int8", "-128", -128), ("uint8", "255", 255),
        ("int64", "9223372036854775807", 9223372036854775807),
        ("float64", "3.125", 3.125),
    ]
    for name, source, expected in cases:
        observed = observe_interop(interop, "decode", name, source=source)
        assert observed["error"] is None, observed
        assert_data_equal(observed["value"], expected)
    for name, source, option in [
        ("int8", '"wrong"', ""), ("record", "[1, 2]", ""),
        ("slice", '[1, "bad", 3]', ""), ("int8", "int", ""),
        ("record", '{name: "x", items: [int], nested: {}}', ""),
        ("int8", "128", ""), ("int8", "-129", ""),
        ("uint8", "256", ""), ("uint8", "-1", ""),
        ("int64", "9223372036854775808", ""),
        ("uint64", "18446744073709551616", ""), ("int8", "1.5", ""),
        ("float32", "1e39", ""), ("int8", "7", "nonpointer"),
    ]:
        observed = observe_interop(interop, "decode", name, source=source, constraint=option)
        assert observed["error"] is not None, observed


CODEC_SOURCE = r'''
package models
import "interop.test/dep"
const Limit = 37
const Greeting = "schema\nvalue"
type Envelope struct { Child dep.Child }
type Mixed struct {
 F string `json:"j" yaml:"y" toml:"t"`
 Count int `json:"cj,omitempty" yaml:"cy,omitempty" toml:"ct,omitempty"`
 Zero int `json:"zj,omitzero" yaml:"zy,omitzero" toml:"zt,omitzero"`
 Ptr *int `json:"pj" yaml:"py" toml:"pt"`
 Hidden int `json:"-" yaml:"-" toml:"-"`
 Quote int `json:"qj,string" yaml:"qy" toml:"qt"`
}
type Cross struct {
 A int `json:"aj,omitempty" yaml:"ay" toml:"at"`
 B int `json:"bj" yaml:"by,omitempty" toml:"bt,omitempty"`
 Flag bool `json:"fj,omitempty" yaml:"fy,omitempty" toml:"ft,omitempty"`
}
type OnlyYaml struct { F string `yaml:"chosen"` }
type Bare struct { V int }
type Base struct { N int `json:"nj" yaml:"ny" toml:"nt"` }
type Embedded struct {
 Base
 S string `json:"sj" yaml:"sy" toml:"st"`
}
type Inlined struct {
 Base `yaml:",inline"`
 S string `json:"sj" yaml:"sy" toml:"st"`
}
'''


def test_import_go_sources_and_codec_preferences(interop, tmp_path):
    # Explicit codecs, default tag fallback, reordered preference, and no-tag
    # fallback are distinct choices, not a codec/input Cartesian product.
    for index, codec in enumerate((None, "json", "jsonv2", "yaml", "toml", "yaml,json")):
        root = make_go_source_module(tmp_path / str(index), {
            "models/types.go": CODEC_SOURCE,
            "dep/child.go": 'package dep\ntype Child struct { Code int `json:"code"` }\n',
        })
        generate_go_schema(root, "./models", codec=codec)
        selected = "yaml" if codec in ("yaml", "yaml,json") else ("toml" if codec == "toml" else "json")
        suffix = {"json": "j", "yaml": "y", "toml": "t"}[selected]
        quoted = "14" if selected == "json" else 14
        valid = {suffix: "payload", "q" + suffix: quoted, "p" + suffix: 19}
        if codec == "jsonv2":
            valid["c" + suffix] = 0
        # Under YAML the documents leave the spelling of an untagged Go field open
        # (kept, or lower-cased as common Go YAML codecs do). The product's choice is
        # read once and must then hold for every untagged name the YAML pass uses.
        yaml_untagged = codec in ("yaml", "yaml,json")
        keep = True
        if yaml_untagged:
            spellings = observe_interop(interop, "package", directory=root / "models",
                                        probes=[("#Bare", '{"V": 9}'), ("#Bare", '{"v": 9}')])
            accepted = [error is None for error in spellings["checks"]]
            assert accepted.count(True) == 1, spellings
            keep = accepted[0]
        def untagged(name, other=False):
            return name if (not yaml_untagged or keep != other) else name.lower()
        dependency_field = (untagged("Code") if codec == "yaml" else
                            "Code" if codec == "toml" else "code")
        child_key, bare_key = untagged("Child"), untagged("V")
        probes = [("#Mixed", valid, True),
                  ("#Mixed", {**valid, "p" + suffix: 19}, True),
                  ("#Mixed", {**valid, "p" + suffix: None}, selected != "toml"),
                  ("#Mixed", {**valid, "p" + suffix: "nineteen"}, False),
                  ("#Mixed", {**valid, "c" + suffix: "bad"}, False),
                  ("#Mixed", {**valid, "z" + suffix: "bad"}, False),
                  ("#Mixed", {**valid, "q" + suffix: 14 if selected == "json" else "14"}, False),
                  ("#Mixed", {**valid, "Hidden": 1}, False),
                  ("#Mixed", {key: value for key, value in valid.items() if key != suffix}, False),
                  ("#Bare", {bare_key: 9}, True), ("#Bare", {bare_key: "9"}, False),
                  ("#Envelope", {child_key: {dependency_field: 11}}, True),
                  ("#Envelope", {child_key: {dependency_field: "11"}}, False)]
        if yaml_untagged:
            probes += [("#Bare", {untagged("V", True): 9}, False),
                       ("#Envelope", {untagged("Child", True): {dependency_field: 11}}, False)]
            if codec == "yaml":
                probes.append(("#Envelope", {child_key: {untagged("Code", True): 11}}, False))
        if codec == "jsonv2":
            probes.append(("#Mixed", {key: value for key, value in valid.items()
                                          if key != "c" + suffix}, False))
        # Conflicting omission tags distinguish selection from combining codecs.
        if codec == "jsonv2":
            cross = {"aj": 1, "bj": 9, "fj": False}
            required = ("aj", "bj", "fj")
        elif selected == "json":
            cross, required = {"bj": 9}, ("bj",)
        else:
            cross, required = {"a" + suffix: 1}, ("a" + suffix,)
        probes.append(("#Cross", cross, True))
        for field in required:
            probes.append(("#Cross", {k: v for k, v in cross.items() if k != field}, False))
        probes.append(("#Cross", {**cross, "a" + suffix: "bad"}, False))
        # Only the selected codec can make a field optional.
        full = {**valid, "c" + suffix: 8, "z" + suffix: 9}
        probes.append(("#Mixed", full, True))
        yaml_tag_selected = codec in (None, "yaml", "yaml,json")
        yaml_name = "chosen" if yaml_tag_selected else "F"
        probes += [("#OnlyYaml", {yaml_name: "value"}, True),
                   ("#OnlyYaml", {"F" if yaml_tag_selected else "chosen": "value"}, False)]
        base = {"n" + suffix: 5}
        embedded = {untagged("Base"): base, "s" + suffix: "outer"} if selected == "yaml" else {
            **base, "s" + suffix: "outer"}
        if selected == "yaml":
            probes.append(("#Embedded", {untagged("Base", True): base, "s" + suffix: "outer"}, False))
        probes += [("#Embedded", embedded, True),
                   ("#Embedded", {**embedded, "s" + suffix: 3}, False),
                   ("#Inlined", {**base, "s" + suffix: "outer"}, True),
                   ("#Inlined", {"s" + suffix: "outer"}, False)]
        assert_go_schema(interop, root / "models", probes,
                         reads=["#Limit", "#Greeting"], expected_values=[37, "schema\nvalue"])


JSON_SOURCE = r'''
package models
import "encoding/json"
type Left struct { Clash string `json:"clash"`; Left int `json:"left"` }
type Right struct { Clash string `json:"clash"`; Right bool `json:"right"` }
type Conflict struct { Left; Right; Own int `json:"own"` }
type Shadow struct { Left; Clash int `json:"clash"` }
type Tagged struct { Clash string `json:"Clash"` }
type Untagged struct { Clash int }
type Winner struct { Tagged; Untagged }
type Named struct { Left `json:"base"` }
type Fields struct {
 Renamed string `json:"renamed"`
 Ignored int `json:"-"`
 private int
 Empty int `json:"empty,omitempty"`
 Zero int `json:"zero,omitzero"`
 Pointer *int `json:"pointer"`
}
type Hidden struct { Value string `json:"value"` }
const Dropped = 71
type Uses struct { H Hidden `json:"h"`; Keep bool `json:"keep"` }
type Custom struct { Name string `json:"name"` }
func (v *Custom) UnmarshalJSON(data []byte) error {
 type Plain Custom
 return json.Unmarshal(data, (*Plain)(v))
}
'''


def test_json_field_rules_and_omissions(interop, tmp_path):
    for omitted in (False, True):
        root = make_go_source_module(tmp_path / str(omitted), {"models/types.go": JSON_SOURCE})
        output = root / "generated" / "schema.velnora"
        output.parent.mkdir()
        generate_go_schema(root, "./models", codec="json", outfile=output,
                           omit=["models.Hidden", "models.Dropped", "models.Custom.UnmarshalJSON"] if omitted else [])
        probes = [
            ("#Fields", {"renamed": "r"}, True),
            ("#Fields", {"renamed": "r", "empty": 3, "zero": 4, "pointer": None}, True),
            ("#Fields", {"renamed": "r", "pointer": 5}, True),
            ("#Fields", {}, False),
            ("#Fields", {"renamed": 3}, False),
            ("#Fields", {"renamed": "r", "empty": "3"}, False),
            ("#Fields", {"renamed": "r", "zero": "4"}, False),
            ("#Fields", {"renamed": "r", "pointer": "5"}, False),
            ("#Fields", {"renamed": "r", "Ignored": 1}, False),
            ("#Fields", {"renamed": "r", "private": 1}, False),
            ("#Conflict", {"left": 3, "right": True, "own": 8}, True),
            ("#Conflict", {"left": 3, "right": True, "own": 8, "clash": "x"}, False),
            ("#Shadow", {"left": 3, "clash": 17}, True),
            ("#Shadow", {"left": 3, "clash": "x"}, False),
            ("#Winner", {"Clash": "tagged"}, True),
            ("#Winner", {"Clash": 12}, False),
            ("#Named", {"base": {"left": 4, "clash": "x"}}, True),
            ("#Named", {"left": 4, "clash": "x"}, False),
            ("#Uses", {"h": {"value": "kept"}, "keep": True}, True),
            ("#Uses", {"h": 19, "keep": True}, omitted),
            ("#Uses", {"h": {"arbitrary": [1, False]}, "keep": True}, omitted),
            ("#Uses", {"h": 19, "keep": "wrong"}, False),
            ("#Custom", {"name": "kept"}, True),
            ("#Custom", 22, not omitted),
            ("#Custom", {"name": 22}, not omitted),
        ]
        # Pointer presence without an omission tag is not a requirement here.
        # Supply it in every field-rule probe so each refusal isolates its rule.
        probes = [(path, {"pointer": None, **data} if path == "#Fields" else data, accepted)
                  for path, data, accepted in probes]
        observed = assert_go_schema(interop, output.parent, probes, file=output)
        declarations = set(observed["declarations"])
        assert {"#Fields", "#Uses", "#Custom"} <= declarations, observed
        assert ("#Hidden" in declarations) is not omitted, observed
        assert ("#Dropped" in declarations) is not omitted, observed


def test_associate_constraints_and_validate_without_completion(interop):
    scenarios = [
        ("sum", {"A": 2, "B": 5, "C": 7}, "", True, True),
        ("sum", {"A": 2, "B": 5, "C": 8}, "", True, False),
        ("sum", {"A": 1, "B": 2, "C": 3}, "", True, False),
        # Validation can infer consistency but must not write the inferred C.
        ("sum", {"A": 2, "B": 5, "C": 0}, "", True, True),
        ("plain", {"A": 3, "B": 4, "C": 7}, "{A: _, B: _, C: A+B}", True, True),
        ("plain", {"A": 3, "B": 4, "C": 8}, "{A: _, B: _, C: A+B}", True, False),
        ("plain", {"A": 3, "B": 4, "C": 7}, "{A: string}", False, False),
        ("sum", {"A": 2, "B": 5, "C": 7}, "{C: <5}", False, False),
    ]
    for type_name, data, constraint, associated, valid in scenarios:
        observed = observe_interop(interop, "validate", type_name, data=data, constraint=constraint)
        assert (observed["association_error"] is None) is associated, observed
        if associated:
            assert (observed["error"] is None) is valid, observed
        # Compare actual contents, including omitted zeros supplied by Go JSON.
        expected = {key: value for key, value in data.items() if value != 0} if type_name == "sum" else data
        assert observed["value"] == expected, observed


def test_complete_unique_values_and_preserve_failed_structs(interop):
    scenarios = [
        ("sum", {"A": 2, "B": 5}, {"A": 2, "B": 5, "C": 7}, True),
        ("sum", {"B": 4, "C": 9}, {"A": 5, "B": 4, "C": 9}, True),
        ("sum", {"A": 6, "C": 10}, {"A": 6, "B": 4, "C": 10}, True),
        ("zero", {"A": 8, "B": 3}, {"A": 8, "B": 3, "C": 11}, True),
        ("pointers", {"A": 3, "B": 6, "C": None}, {"A": 3, "B": 6, "C": 9}, True),
        ("pointers", {"A": None, "B": 2, "C": 8}, {"A": 6, "B": 2, "C": 8}, True),
        ("sum", {"A": 1, "B": 2}, {"A": 1, "B": 2}, False),
        ("sum", {"A": 7}, {"A": 7}, False),
        ("sum", {"A": 3, "B": 4, "C": 8}, {"A": 3, "B": 4, "C": 8}, False),
        ("zero", {"B": 4}, {"B": 4}, False),
        ("pointers", {"A": 4, "B": None, "C": None}, {"A": 4, "B": None, "C": None}, False),
        ("pointers", {"A": 4, "B": 3, "C": 9}, {"A": 4, "B": 3, "C": 9}, False),
    ]
    # Association must affect completion as well as validation. One request
    # supplies the missing information; another excludes the inferred value.
    scenarios = [(*scenario, "") for scenario in scenarios] + [
        ("pointers", {"A": 3, "B": None, "C": None}, {"A": 3, "B": 6, "C": 9}, True, "{C: 9}"),
        ("sum", {"A": 2, "B": 5}, {"A": 2, "B": 5}, False, "{C: <=6}"),
    ]
    for name, data, expected, success, constraint in scenarios:
        observed = observe_interop(interop, "complete", name, data=data, constraint=constraint)
        assert observed["association_error"] is None, observed
        assert (observed["error"] is None) is success, observed
        assert observed["value"] == expected, observed
