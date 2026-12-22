# feature: F11
"""Semantic JSON Schema interoperability through public Go APIs."""
import pytest

from F11_helpers import (
    assert_extracted_acceptance, build_jsonschema_driver, extraction_request,
    observe_jsonschemas, schema_validator,
)


DRAFTS = [
    "http://json-schema.org/draft-04/schema#",
    "http://json-schema.org/draft-06/schema#",
    "http://json-schema.org/draft-07/schema#",
    "https://json-schema.org/draft/2019-09/schema",
    "https://json-schema.org/draft/2020-12/schema",
]


@pytest.fixture(scope="module")
def f11_driver(tmp_path_factory):
    return build_jsonschema_driver(tmp_path_factory.mktemp("f11-schema") / "driver")


def test_extract_drafts_and_default_acceptance(f11_driver):
    # Every listed subset gets accepting and rejecting data. The independent
    # validator, rather than a second VELNORA conversion, supplies each verdict.
    primitives = [None, True, 3, 2.5, "red", [], {}]
    cases = [({"type": kind}, primitives) for kind in
             ("null", "boolean", "integer", "number", "string", "array", "object")]
    cases += [
        ({"enum": [None, "red", 4, {"x": 2}]},
         [None, "red", 4, {"x": 2}, "blue", 5, {"x": 3}, {"x": 2, "y": 3}, False]),
        ({"type": "number", "minimum": 2, "maximum": 8, "multipleOf": 0.5},
         [1.5, 2, 2.5, 2.75, 8, 8.5, "4"]),
        ({"type": "string", "minLength": 2, "maxLength": 4, "pattern": "^[ab猫🙂é]+$"},
         ["a", "ab", "abba", "ababa", "ac", 2, "猫", "猫🙂", "猫🙂é猫", "猫🙂é猫a"]),
        ({"type": "object", "properties": {"n": {"type": "integer", "minimum": 2},
                                             "tag": {"enum": ["red", "blue"]}},
          "required": ["n"], "additionalProperties": False},
         [{"n": 2}, {"n": 5, "tag": "blue"}, {}, {"n": 1}, {"n": "2"},
          {"n": 2, "tag": "green"}, {"n": 2, "extra": True}, []]),
        ({"type": "object", "properties": {"label": {"type": "string"}},
          "additionalProperties": {"type": "integer", "minimum": 0}},
         [{}, {"label": "x", "a": 0, "b": 9}, {"a": -1}, {"a": "x"}, {"label": 2}]),
        ({"type": "array", "items": {"type": "integer", "minimum": 1},
          "minItems": 1, "maxItems": 3},
         [[], [1], [1, 2, 3], [1, 2, 3, 4], [0], [1, "2"], {}]),
        ({"allOf": [{"type": "integer", "minimum": 2}, {"maximum": 7}]},
         [1, 2, 7, 8, 2.5, "3"]),
        ({"anyOf": [{"type": "integer", "minimum": 2}, {"type": "string", "pattern": "^ok"}]},
         [2, 20, "okay", 1, "no", None]),
        ({"oneOf": [{"type": "integer", "minimum": 2}, {"type": "integer", "maximum": 6}]},
         [-1, 1, 2, 4, 6, 7, 9, "3"]),
    ]
    requests, expected = [], []
    for index, draft in enumerate(DRAFTS):
        exclusive = ({"minimum": 2, "exclusiveMinimum": True,
                      "maximum": 8, "exclusiveMaximum": True} if index == 0 else
                     {"exclusiveMinimum": 2, "exclusiveMaximum": 8})
        draft_cases = cases + [({"type": "number", **exclusive}, [1, 2, 2.5, 7, 8, 9])]
        # const is outside draft 4's vocabulary and applies from draft 6 on.
        draft_cases += [({"type": "integer", "const": 7}, [6, 7, 8, "7"])]
        for schema, data in draft_cases:
            schema = {"$schema": draft, **schema}
            validator = schema_validator(draft, schema)
            requests.append(extraction_request(schema, data, path="#Schema",
                                               Roots=["#"], Mapping={"": "#Schema"}))
            expected.append([validator.is_valid(value) for value in data])
    for config, draft in [({}, DRAFTS[-1]), ({"Version": DRAFTS[0]}, DRAFTS[0]),
                          ({"Version": DRAFTS[0]}, DRAFTS[2])]:
        schema = {"type": "integer", "const": 7}
        if draft == DRAFTS[2]:
            schema["$schema"] = draft
        data = [6, 7, 8, "7"]
        requests.append(extraction_request(schema, data, path="#Schema",
                                           Roots=["#"], Mapping={"": "#Schema"}, **config))
        expected.append([schema_validator(draft, schema).is_valid(value) for value in data])
    for result, wanted in zip(observe_jsonschemas(f11_driver, requests), expected):
        assert_extracted_acceptance(result, wanted)


def test_selected_roots_and_local_references(f11_driver):
    document = {"catalog": {
        "Base": {"type": "integer", "minimum": 2},
        "Small": {"allOf": [{"$ref": "#/catalog/Base"}, {"maximum": 7}]},
        "Label": {"type": "string", "pattern": "^ready$"},
    }}
    mapping = {"catalog.Base": "#Base", "catalog.Small": "#Small", "catalog.Label": "#Label"}
    probes = [{"Path": "#Small", "Data": value} for value in [2, 7, 1, 8, "3"]]
    probes += [{"Path": "#Label", "Data": value} for value in ["ready", "waiting", 3]]
    requests = [extraction_request(document, [2, 7, 1, 8, "3"],
                                   Root="#/catalog/Small", SingleRoot=True, Mapping=mapping)]
    requests += [{"Mode": "extract", "Schema": document, "Mapping": mapping, "Probes": probes,
                  **config} for config in
                 ({"Root": "#/catalog"}, {"Roots": ["#/catalog/Small", "#/catalog/Label"]})]
    local = {"$id": "https://schemas.example.invalid/root", "type": "object",
             "definitions": {"Count": {"$id": "count", "type": "integer", "minimum": 3},
                             "Alias": {"$ref": "count"}},
             "properties": {"count": {"$ref": "#/definitions/Alias"}}, "required": ["count"]}
    data = [{"count": 3}, {"count": 9}, {"count": 2}, {"count": "3"}, {}]
    requests.append(extraction_request(local, data))
    for config in ({"Root": "#/catalog/Absent", "SingleRoot": True},
                   {"Root": "#/absent"}, {"Roots": ["#/catalog/Small", "#/absent"]}):
        requests.append(extraction_request(document, [], Mapping=mapping, **config))
    requests.append(extraction_request({"$ref": "#/definitions/Absent"}, []))
    results = observe_jsonschemas(f11_driver, requests)
    assert_extracted_acceptance(results[0], [True, True, False, False, False])
    for result in results[1:3]:
        assert_extracted_acceptance(result, [True, True, False, False, False, True, False, False])
    validator = schema_validator(DRAFTS[-1], local)
    assert_extracted_acceptance(results[3], [validator.is_valid(value) for value in data])
    for result in results[4:]:
        assert result["error"] is not None, result


def test_strict_keywords_and_unsupported_features(f11_driver):
    requests, expectations = [], []
    # Unsupported validation features remain known keywords in their own draft.
    variants = [({"unknownValidation": True}, "keyword"),
                ({"$dynamicAnchor": "node"}, "feature"),
                ({"$dynamicRef": "#"}, "feature")]
    for extra, kind in variants:
        schema = {"$schema": DRAFTS[-1], "type": "integer", "minimum": 3, **extra}
        for flags in ({}, {"StrictKeywords": True}, {"StrictFeatures": True}, {"Strict": True}):
            rejects = flags.get("Strict", False) or flags.get(
                "StrictKeywords" if kind == "keyword" else "StrictFeatures", False)
            requests.append(extraction_request(schema, [3, 8, 2, "3"], **flags))
            expectations.append(None if rejects else [True, True, False, False])
    # Vocabulary selection: const is unknown in draft 4, supported in draft 6.
    for draft in (DRAFTS[0], DRAFTS[1]):
        requests.append(extraction_request({"$schema": draft, "type": "integer", "const": 7},
                                           [6, 7], StrictKeywords=True))
        expectations.append(None if draft == DRAFTS[0] else [False, True])
    # Without a declaration, the 2020-12 dynamic vocabulary is known, yet its
    # unsupported validation meaning must still be refused in feature mode.
    default_schema = {"type": "integer", "minimum": 3, "$dynamicAnchor": "node"}
    for flags, expected in [({"StrictKeywords": True}, [True, False]),
                            ({"StrictFeatures": True}, None)]:
        requests.append(extraction_request(default_schema, [3, 2], **flags))
        expectations.append(expected)
    for result, expected in zip(observe_jsonschemas(f11_driver, requests), expectations):
        if expected is None:
            assert result["error"] is not None, result
        else:
            assert_extracted_acceptance(result, expected)


def test_generate_dialects_constraints_and_explicit_open(f11_driver):
    source = '''
import "strings"
import "list"
#Record: {
    count: int & >2 & <9
    label: string & =~"^[ab猫🙂é]+$" & strings.MinRunes(2) & strings.MaxRunes(4)
    enabled?: bool
    mode: "fast" | "safe"
    items: [...int] & list.MinItems(1) & list.MaxItems(3)
    choice: null | int
}
'''
    valid = {"count": 3, "label": "ab", "mode": "fast", "items": [1], "choice": None}
    instances = [valid, {**valid, "label": "猫🙂é猫", "enabled": False, "mode": "safe", "items": [1, 2, 3], "choice": 4}]
    for key, value in [("count", 2), ("count", 9), ("count", 3.5), ("label", "a"),
                       ("label", "ababa"), ("label", "ac"), ("label", "猫"), ("label", "猫🙂é猫a"), ("enabled", 1), ("mode", "other"),
                       ("items", []), ("items", [1, 2, 3, 4]), ("items", [1, "x"]), ("choice", True)]:
        instances.append({**valid, key: value})
    for key in valid:
        instances.append({name: value for name, value in valid.items() if name != key})
    instances.append({**valid, "extra": "allowed only when explicit-open output is requested"})
    requests = [{"Mode": "generate", "Source": source, "Paths": ["#Record"],
                 "Version": version, "ExplicitOpen": explicit}
                for version, explicit in [(DRAFTS[2], False), (DRAFTS[-1], False),
                                          ("openapi", False), ("", False), ("", True)]]
    for request, result in zip(requests, observe_jsonschemas(f11_driver, requests)):
        assert result["error"] is None, result
        schema = result["schema"]
        draft = request["Version"] or DRAFTS[-1]
        if draft != "openapi":
            assert schema["$schema"] == draft, schema
        validator = schema_validator(draft, schema)
        expected = [True, True] + [False] * (len(instances) - 3) + [request["ExplicitOpen"]]
        assert [validator.is_valid(value) for value in instances] == expected, schema
    # Exercise the remaining primitive kinds and homogeneous/tuple list forms.
    scalar_source = '#N: number & >=1.5 & <=4.5\n#S: string\n#B: bool\n#Z: null\n#Tuple: [string, int]\n'
    forms = [("#N", [1.5, 2.5, 4.5, 1, 5, "2"], [True, True, True, False, False, False]),
             ("#S", ["", "x", 1], [True, True, False]),
             ("#B", [True, False, 0], [True, True, False]),
             ("#Z", [None, False, ""], [True, False, False]),
             ("#Tuple", [["x", 2], ["x"], ["x", 2, 3], [2, "x"]], [True, False, False, False])]
    # OpenAPI 3.0 has no heterogeneous tuple representation.
    requests = [{"Mode": "generate", "Source": scalar_source, "Paths": [path], "Version": draft}
                for draft in (DRAFTS[2], DRAFTS[-1], "openapi")
                for path, _, _ in forms if draft != "openapi" or path != "#Tuple"]
    expectations = [(draft, values, expected) for draft in (DRAFTS[2], DRAFTS[-1], "openapi")
                    for path, values, expected in forms if draft != "openapi" or path != "#Tuple"]
    for result, (draft, values, expected) in zip(observe_jsonschemas(f11_driver, requests), expectations):
        assert result["error"] is None, result
        validator = schema_validator(draft, result["schema"])
        assert [validator.is_valid(value) for value in values] == expected, result


def test_permissive_generation_and_shared_definitions(f11_driver):
    source = '''
#Limited: {[...], [>=1 & <4]: int}
#Tuple: [string, int]
#Address: {street: string, code: int & >=10 & <=99}
#Person: {name: string, home: #Address, work: #Address}
#Company: {name: string, address: #Address}
'''
    requests = [{"Mode": "generate", "Source": source, "Paths": [path], "Version": draft}
                for path, draft in [("#Limited", DRAFTS[-1]), ("#Limited", DRAFTS[2]),
                                    ("#Tuple", "openapi")]]
    requests.append({"Mode": "many", "Source": source, "Paths": ["#Person", "#Company"]})
    results = observe_jsonschemas(f11_driver, requests)
    for result, draft, valid in zip(results[:3], [DRAFTS[-1], DRAFTS[2], "openapi"],
                                    [[[], ["free"], ["free", 2, 3, 4, "free"]],
                                     [[], [True, 1], [None, 2, 3, 4, False]], [["road", 7]]]):
        assert result["error"] is None, result
        validator = schema_validator(draft, result["schema"])
        assert all(validator.is_valid(value) for value in valid), result
    result = results[3]
    assert result["error"] is None, result
    assert len(result["schemas"]) == 2, result
    address = {"street": "Main", "code": 42}
    person = {"name": "A", "home": address, "work": address}
    company = {"name": "B", "address": address}
    for schema, good, fields in zip(result["schemas"], [person, company], [("home", "work"), ("address",)]):
        # The shared root is explicitly supplied by the caller; definition names
        # and the decision to inline or reference remain unpinned.
        validator = schema_validator(DRAFTS[-1], {**schema, "$defs": result["definitions"]})
        assert validator.is_valid(good), schema
        assert not validator.is_valid({**good, "name": 1}), schema
        assert not validator.is_valid({key: value for key, value in good.items() if key != "name"}), schema
        for field in fields:
            for endpoint in (10, 99):
                assert validator.is_valid({**good, field: {**address, "code": endpoint}}), schema
            for bad_address in ({"street": "Main", "code": 9}, {"street": "Main", "code": 100},
                                {"street": 3, "code": 42},
                                {"street": "Main"}, {"code": 42}, {**address, "extra": True}):
                assert not validator.is_valid({**good, field: bad_address}), schema
            assert not validator.is_valid({key: value for key, value in good.items() if key != field}), schema
