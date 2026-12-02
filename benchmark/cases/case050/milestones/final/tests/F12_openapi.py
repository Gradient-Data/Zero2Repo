# feature: F12
"""OpenAPI component and document conversion, and Kubernetes CRD extraction."""
import copy
import json

import pytest

from _helpers import isolated_environment
from F02_helpers import build_constraint_driver, inspect_constraints, assert_constraint_value
from F06_helpers import run_package_cli, assert_package_rejected
from F09_helpers import conversion_success, assert_data_meaning
from F11_helpers import schema_validator, assert_extracted_acceptance
from F12_helpers import (
    build_openapi_driver, observe_openapi, openapi_document, component_validator,
    schema_references, resolve_local_pointer, make_crd,
)


@pytest.fixture(scope="module")
def f12_api(tmp_path_factory):
    return build_openapi_driver(tmp_path_factory.mktemp("f12-api") / "driver")


@pytest.fixture(scope="module")
def f12_values(tmp_path_factory):
    return build_constraint_driver(tmp_path_factory.mktemp("f12-values") / "driver")


def test_component_constraints_and_reference_targets(f12_api):
    cases = [
        ("Boolean", "bool", {"type": "boolean"}, [True, False, 0, "true", None]),
        ("Integer", "int & >=2 & <=7", {"type": "integer", "minimum": 2, "maximum": 7},
         [1, 2, 4, 7, 8, 2.5, "2", True]),
        ("Number", "number & >1.5 & <4.5",
         {"type": "number", "minimum": 1.5, "exclusiveMinimum": True,
          "maximum": 4.5, "exclusiveMaximum": True}, [1.5, 2, 2.5, 4.5, 5, "2"]),
        ("Text", 'string & =~"^[ab]+$" & strings.MinRunes(2) & strings.MaxRunes(4)',
         {"type": "string", "pattern": "^[ab]+$", "minLength": 2, "maxLength": 4},
         ["a", "ab", "abba", "ababa", "ac", 4]),
        ("Null", "null", {"enum": [None]}, [None, "", 0, False, [], {}]),
        ("Nullable", "null | string", {"type": "string", "nullable": True}, [None, "", "ok", 0, False]),
        ("Enum", '"fast" | "safe"', {"type": "string", "enum": ["fast", "safe"]},
         ["fast", "safe", "other", 0, None]),
        ("Array", "[...int]",
         {"type": "array", "items": {"type": "integer"}, "minItems": 1, "maxItems": 3},
         [[], [1], [1, 2, 3], [1, 2, 3, 4], ["1"], {}]),
        ("Object", '{count: int, enabled?: bool}',
         {"type": "object", "properties": {"count": {"type": "integer"}, "enabled": {"type": "boolean"}},
          "required": ["count"], "additionalProperties": False},
         [{"count": 2}, {"count": 2, "enabled": False}, {}, {"count": "2"}, {"count": 2, "enabled": 1}]),
        ("Alternative", '(int & >=3) | (string & =~"^ok")',
         {"anyOf": [{"type": "integer", "minimum": 3}, {"type": "string", "pattern": "^ok"}]},
         [3, 8, "okay", 2, "bad", None]),
        ("Intersection", "number & >=2 & <=7",
         {"allOf": [{"type": "number", "minimum": 2}, {"maximum": 7}]},
         [1, 2, 2.5, 7, 8, "3"]),
        ("Exclusive", "(int & <2) | (int & >6)",
         {"oneOf": [{"type": "integer", "minimum": 2}, {"type": "integer", "maximum": 6}]},
         [0, 1, 2, 4, 6, 7, 9, 2.5, "3"]),
    ]
    schemas = {name: schema for name, _, schema, _ in cases}
    schemas.update({
        "Left": {"type": "object", "properties": {"value": {"type": "integer"},
                 "right": {"$ref": "#/components/schemas/Right"}}, "required": ["value"]},
        "Right": {"type": "object", "properties": {"tag": {"type": "string"},
                  "left": {"$ref": "#/components/schemas/Left"}}, "required": ["tag"]},
    })
    document = openapi_document(schemas)
    source = 'import "strings"\n' + "\n".join(
        "#" + name + ": " + velnora for name, velnora, _, _ in cases)
    source += '\n#Left: {value: int, right?: #Right}\n#Right: {tag: string, left?: #Left}\n'
    probes, expected = [], []
    forms = [(name, values) for name, _, _, values in cases] + [
        ("Left", [{"value": 1}, {"value": 1, "right": {"tag": "x", "left": {"value": 2}}},
                  {"value": 1, "right": {"tag": 2}}, {"value": 1, "right": {}},
                  {"value": 1, "right": {"tag": "x", "left": {"value": "2"}}}]),
        ("Right", [{"tag": "x"}, {"tag": "x", "left": {"value": 2}}, {"tag": 2},
                   {"tag": "x", "left": {"value": "2"}}]),
    ]
    for name, values in forms:
        validator = component_validator(document, name)
        expected.extend(validator.is_valid(value) for value in values)
        probes.extend({"Path": "#" + name, "Data": value} for value in values)
    extra = {"count": 2, "extra": 3}
    probes.append({"Path": "#Object", "Data": extra})
    expected.append(component_validator(document, "Object").is_valid(extra))
    extracted, generated, unresolved = observe_openapi(f12_api, [
        {"Mode": "extract", "Document": document, "Probes": probes},
        {"Mode": "generate", "Source": source},
        {"Mode": "extract", "Document": openapi_document({
            "Dangling": {"$ref": "#/components/schemas/Missing"}})},
    ])
    assert_extracted_acceptance(extracted, expected)
    assert generated["error"] is None, generated
    output = generated["document"]
    assert output["openapi"].startswith("3.0."), output
    assert set(schemas) <= output["components"]["schemas"].keys(), output
    # The legacy generator loses array length validators; extraction still
    # checks both bounds above, and whole-document generation checks them below.
    generation_oracles = copy.deepcopy(document)
    generation_oracles["components"]["schemas"]["Array"] = {"type": "array", "items": {"type": "integer"}}
    for name, values in forms:
        want = component_validator(generation_oracles, name)
        actual = component_validator(output, name)
        assert [actual.is_valid(value) for value in values] == [want.is_valid(value) for value in values], (name, output)
    assert unresolved["error"] is not None, unresolved


def test_generation_reuse_documentation_and_expansion(f12_api):
    source = '''
// A reusable postal location.
#Address: {
    // Postal routing code.
    code: int & >=10 & <=99
    street: string
}
// Delivery information.
#Delivery: {
    home: #Address
    work: #Address
    // Optional delivery instructions.
    note?: string
}
'''
    shared, expanded = observe_openapi(f12_api, [
        {"Mode": "generate", "Source": source},
        {"Mode": "generate", "Source": source, "ExpandReferences": True},
    ])
    for result in (shared, expanded):
        assert result["error"] is None, result
        doc = result["document"]
        record = doc["components"]["schemas"]["Delivery"]
        assert record["description"].strip() == "Delivery information.", record
        assert set(record["required"]) == {"home", "work"}, record
        assert record["properties"]["note"]["description"].strip() == "Optional delivery instructions.", record
        address = {"code": 42, "street": "Main"}
        good = {"home": address, "work": address}
        values = [good, {**good, "note": "Leave inside"}]
        for field in ("home", "work"):
            values += [{**good, field: {**address, "code": endpoint}} for endpoint in (10, 99)]
            values += [{**good, field: bad} for bad in
                       ({"code": 9, "street": "Main"}, {"code": 100, "street": "Main"},
                        {"code": "42", "street": "Main"}, {"code": 42}, {"street": "Main"})]
            values.append({key: value for key, value in good.items() if key != field})
        values += [{**good, "note": 1}]
        validator = component_validator(doc, "Delivery")
        assert [validator.is_valid(value) for value in values] == (
            [True, True] + ([True, True] + [False] * 6) * 2 + [False]), doc
    shared_doc = shared["document"]
    record = shared_doc["components"]["schemas"]["Delivery"]
    home_refs = schema_references(record["properties"]["home"])
    work_refs = schema_references(record["properties"]["work"])
    assert home_refs & work_refs, record
    for ref in home_refs & work_refs:
        address = resolve_local_pointer(shared_doc, ref)
        assert address["description"].strip() == "A reusable postal location.", address
        assert address["properties"]["code"]["description"].strip() == "Postal routing code.", address
    assert not schema_references(expanded["document"]["components"]["schemas"]["Delivery"]), expanded


def test_whole_document_opt_in_dialects_and_schema_data_mixture(f12_values, tmp_path):
    draft2020 = "https://json-schema.org/draft/2020-12/schema"
    instances = [{"amount": 2.5, "note": None, "mode": "ready"},
                 {"amount": 8, "note": "memo", "mode": "ready"},
                 {"amount": 2, "note": None, "mode": "ready"},
                 {"amount": "3", "note": None, "mode": "ready"},
                 {"amount": 3, "note": 1, "mode": "ready"},
                 {"amount": 3, "note": None, "mode": "other"},
                 {"note": None, "mode": "ready"}]
    for instance in instances:
        instance["samples"] = [1]
    for samples in ([], [1, 2, 3, 4], ["1"]):
        instances.append({**instances[0], "samples": samples})
    instances.append({**instances[0], "unexpected": True})
    for version, dialect in [("3.0.0", "openapi"), ("3.1.0", draft2020)]:
        root = tmp_path / version
        root.mkdir()
        env = isolated_environment(root, updates={"VELNORA_EXPERIMENT": "openapiv2"})
        schema = {"type": "object", "properties": {
            "amount": ({"type": "number", "minimum": 2, "exclusiveMinimum": True}
                       if dialect == "openapi" else {"type": "number", "exclusiveMinimum": 2}),
            "note": ({"type": "string", "nullable": True} if dialect == "openapi"
                     else {"type": ["string", "null"]}),
            "mode": ({"type": "string", "enum": ["ready"]} if dialect == "openapi" else {"const": "ready"}),
            "samples": {"type": "array", "items": {"type": "integer"}, "minItems": 1, "maxItems": 3},
        }, "required": ["amount", "note", "mode", "samples"], "additionalProperties": False}
        doc = openapi_document({"Payload": schema}, version)
        ordinary = {"type": "integer", "minimum": 100, "nested": [True, None, "text"]}
        doc["x-catalog"] = ordinary
        doc["paths"] = {"/receive": {"post": {"summary": "Accept a payload", "responses": {
            "200": {"description": "Accepted", "content": {"application/json": {
                "schema": {"$ref": "#/components/schemas/Payload"},
                "example": instances[0]}}}}}}}
        positions = [('paths."/receive".post.responses."200".content."application/json".schema.#',
                      ["paths", "/receive", "post", "responses", "200", "content", "application/json", "schema"])]
        if dialect != "openapi":
            doc["webhooks"] = {"incoming": {"post": {"requestBody": {"content": {
                "application/json": {"schema": schema}}}}}}
            positions.append(('webhooks.incoming.post.requestBody.content."application/json".schema.#',
                              ["webhooks", "incoming", "post", "requestBody", "content", "application/json", "schema"]))
        (root / "input.json").write_text(json.dumps(doc), encoding="utf-8")
        imported = conversion_success(run_package_cli(root, "import", "-o", "-", "openapi:", "input.json", env=env)).decode()
        assert_constraint_value(inspect_constraints(f12_values, imported, path="info"), doc["info"])
        assert_data_meaning(inspect_constraints(f12_values, imported, path='"x-catalog"')["value"], ordinary)
        assert_constraint_value(inspect_constraints(f12_values, imported,
            path='paths."/receive".post.responses."200".content."application/json".example'), instances[0])
        expected = [schema_validator(dialect, schema).is_valid(value) for value in instances]
        assert expected == [True, True] + [False] * (len(instances) - 2)
        for velnora_path, _ in positions:
            actual = []
            for value in instances:
                observation = inspect_constraints(f12_values, imported + "\nprobe: " + velnora_path + " & " + json.dumps(value), path="probe")
                actual.append(observation["concrete"] is None)
            assert actual == expected, imported
        # The inactive arm has a working component-schema baseline and does
        # not promise whole-document preservation.
        if dialect == "openapi":
            inactive = isolated_environment(root, updates={"VELNORA_EXPERIMENT": ""})
            component_source = conversion_success(run_package_cli(root, "import", "-o", "-", "openapi:", "input.json", env=inactive)).decode()
            assert_constraint_value(inspect_constraints(f12_values, component_source + '\nprobe: #Payload & ' + json.dumps(instances[0]), path="probe"), instances[0])
            missing = inspect_constraints(f12_values, component_source, path="paths")
            assert missing["concrete"] is not None, missing
        # Generate independently from designated VELNORA constraints, rather than
        # proving only that the product can read back its own output.
        generation = 'import "list"\nopenapi: ' + json.dumps(version) + '''
info: {title: "Schema interoperability", version: "1"}
"x-catalog": ''' + json.dumps(ordinary) + '''
#Payload: {amount: number & >2, note: null | string, mode: "ready", samples: [...int] & list.MinItems(1) & list.MaxItems(3)}
paths: "/receive": post: {
    summary: "Accept a payload"
    responses: "200": {description: "Accepted", content: "application/json": {schema: #: #Payload}}
}
'''
        if dialect != "openapi":
            generation += 'webhooks: incoming: post: requestBody: content: "application/json": schema: #: #Payload\n'
        (root / "generate.velnora").write_text(generation, encoding="utf-8")
        result = run_package_cli(root, "export", "--out", "openapi", "generate.velnora", env=env)
        output = json.loads(conversion_success(result))
        assert output["openapi"] == version
        assert_data_meaning(output["x-catalog"], ordinary)
        assert output["info"] == doc["info"]
        assert output["paths"]["/receive"]["post"]["summary"] == "Accept a payload"
        for _, parts in positions:
            generated_schema = output
            for part in parts:
                generated_schema = generated_schema[part]
            validator = schema_validator(dialect, {**output, **generated_schema})
            assert [validator.is_valid(value) for value in instances] == expected, output
        mixed = generation.replace("schema: #: #Payload", 'schema: {#: #Payload, type: "object"}', 1)
        (root / "mixed.velnora").write_text(mixed, encoding="utf-8")
        assert_package_rejected(run_package_cli(root, "export", "--out", "openapi", "mixed.velnora", env=env))


def test_crd_versions_identity_metadata_validation_and_ignored_resources(f12_api):
    schemas = {
        "v1": {"type": "object", "properties": {"spec": {"type": "object", "properties": {
            "replicas": {"type": "integer", "minimum": 1}}, "required": ["replicas"]}}, "required": ["spec"]},
        "v2": {"type": "object", "properties": {"spec": {"type": "object", "properties": {
            "replicas": {"type": "integer", "minimum": 3}, "image": {"type": "string"}},
            "required": ["replicas", "image"]}}, "required": ["spec"]},
    }
    crd = make_crd("garden.example", "Planter", "Namespaced", schemas)
    other = {"apiVersion": "v1", "kind": "ConfigMap", "data": {"sample": "ordinary resource"}}
    requests, expectations = [], []
    for scope in ("Namespaced", "Cluster"):
        resource = copy.deepcopy(crd)
        resource["spec"]["scope"] = scope
        probes, expected = [], []
        for version in schemas:
            good = {"apiVersion": "garden.example/" + version, "kind": "Planter",
                    "metadata": {"name": "fern", "namespace": "greenhouse"},
                    "spec": {"replicas": 3, **({"image": "planter:2"} if version == "v2" else {})}}
            values = [good]
            expected_version = [True]
            for field, bad in [("apiVersion", "other.example/" + version),
                               ("apiVersion", "garden.example/other"), ("kind", "Other")]:
                values.append({**good, field: bad})
                expected_version.append(False)
            for metadata in ({}, {"namespace": "greenhouse"}, {"name": 7, "namespace": "greenhouse"},
                             {"name": "fern", "namespace": 7}, {"name": "fern"}):
                values.append({**good, "metadata": metadata})
                expected_version.append(scope == "Cluster" and metadata == {"name": "fern"})
            values.append({key: value for key, value in good.items() if key != "metadata"})
            expected_version.append(False)
            for bad_spec in ({"replicas": 0}, {"replicas": "3"}, {},
                             *([{"replicas": 2, "image": "planter:2"}, {"replicas": 3},
                                {"replicas": 3, "image": 7}] if version == "v2" else [])):
                values.append({**good, "spec": bad_spec})
                expected_version.append(False)
            values.append({key: value for key, value in good.items() if key != "spec"})
            expected_version.append(False)
            probes.extend({"Version": version, "Data": value} for value in values)
            expected.append((version, expected_version))
        # Single/list equivalence needs one live CRD baseline. The separate
        # cluster-scope arm changes only the namespace requirement.
        documents = (resource, [other, resource, other]) if scope == "Namespaced" else (resource,)
        for document in documents:
            requests.append({"Mode": "crd", "Document": document, "Probes": probes})
            expectations.append((resource, expected))
    requests.append({"Mode": "crd", "Document": [other]})
    results = observe_openapi(f12_api, requests)
    for result, (resource, expected) in zip(results, expectations):
        assert result["error"] is None, result
        assert len(result["crds"]) == 1, result
        item = result["crds"][0]
        assert item["data"]["spec"]["group"] == resource["spec"]["group"]
        assert item["data"]["spec"]["names"] == resource["spec"]["names"]
        assert item["data"]["spec"]["scope"] == resource["spec"]["scope"]
        assert set(item["versions"]) == set(schemas), item
        for version, expected_version in expected:
            check = item["versions"][version]
            assert check["build_error"] is None, check
            assert [error is None for error in check["validation_errors"]] == expected_version, (version, check)
    assert results[-1]["error"] is None, results[-1]
    assert results[-1]["crds"] == [], results[-1]


def test_crd_cli_group_selection_ambiguity_and_invalid_definitions(f12_values, tmp_path):
    resources = []
    for group, kind, version, lower, upper in (
            ("orchard.example", "Container", "v1", 2, 8),
            ("meadow.example", "Vessel", "v2", 10, 20)):
        schema = {"type": "object", "properties": {"spec": {
            "type": "object", "properties": {"capacity": {
                "type": "integer", "minimum": lower, "maximum": upper}},
            "required": ["capacity"]}}, "required": ["spec"]}
        resources.append(make_crd(group, kind, "Cluster", {version: schema}))

    # Both explicit choices matter: always taking the first group fails the
    # second choice, and ignoring the filter leaves the excluded version file.
    # The single-group automatic choice is the live baseline for ambiguity.
    same_group = copy.deepcopy(resources)
    same_group[1]["spec"]["group"] = same_group[0]["spec"]["group"]
    same_group[1]["metadata"]["name"] = (same_group[1]["spec"]["names"]["plural"] + "." +
                                         same_group[1]["spec"]["group"])
    scenarios = [(resources, resource["spec"]["group"], [resource])
                 for resource in resources]
    scenarios.append((same_group, None, same_group))
    for index, (documents, group, selected_resources) in enumerate(scenarios):
        directory = tmp_path / ("valid-" + str(index))
        directory.mkdir()
        env = isolated_environment(directory)
        (directory / "resources.json").write_text(json.dumps(documents), encoding="utf-8")
        options = [] if group is None else ["--group", group]
        conversion_success(run_package_cli(directory, "get", "crd", *options, "resources.json", env=env))
        for selected in selected_resources:
            spec = selected["spec"]
            for declaration in spec["versions"]:
                version = declaration["name"]
                # This is the recorded output path and public definition form,
                # rather than discovery by glob, prose or generated AST contents.
                generated = directory / version / (spec["names"]["singular"] + ".velnora")
                source = generated.read_text(encoding="utf-8")
                schema = declaration["schema"]["openAPIV3Schema"]
                bounds = schema["properties"]["spec"]["properties"]["capacity"]
                good = {"apiVersion": spec["group"] + "/" + version,
                        "kind": spec["names"]["kind"], "metadata": {"name": "seed-bin"},
                        "spec": {"capacity": bounds["minimum"]}}
                definition = "#" + spec["names"]["kind"]
                for capacity in (bounds["minimum"], bounds["maximum"]):
                    value = {**good, "spec": {"capacity": capacity}}
                    observation = inspect_constraints(f12_values,
                        source + "\nprobe: " + definition + " & " + json.dumps(value), path="probe")
                    assert_constraint_value(observation, value)
                rejected = [
                    {**good, "spec": {"capacity": bounds["minimum"] - 1}},
                    {**good, "spec": {"capacity": bounds["maximum"] + 1}},
                    {**good, "spec": {"capacity": "several"}},
                    {**good, "spec": {}},
                    {**good, "apiVersion": "unselected.example/" + version},
                    {**good, "kind": "Other"},
                    {key: value for key, value in good.items() if key != "metadata"},
                ]
                for value in rejected:
                    observation = inspect_constraints(f12_values,
                        source + "\nprobe: " + definition + " & " + json.dumps(value), path="probe")
                    assert observation["concrete"] is not None, observation
        if group is not None:
            for excluded in documents:
                if excluded["spec"]["group"] != group:
                    for declaration in excluded["spec"]["versions"]:
                        excluded_file = (directory / declaration["name"] /
                                         (excluded["spec"]["names"]["singular"] + ".velnora"))
                        assert not excluded_file.exists(), excluded_file

    malformed = copy.deepcopy(resources[0])
    malformed["spec"]["scope"] = "Regional"
    missing_schema = copy.deepcopy(resources[0])
    del missing_schema["spec"]["versions"][0]["schema"]
    failures = [(resources, []),
                ([malformed], ["--group", resources[0]["spec"]["group"]]),
                ([missing_schema], ["--group", resources[0]["spec"]["group"]])]
    for index, (documents, options) in enumerate(failures):
        directory = tmp_path / ("invalid-" + str(index))
        directory.mkdir()
        env = isolated_environment(directory)
        (directory / "resources.json").write_text(json.dumps(documents), encoding="utf-8")
        assert_package_rejected(run_package_cli(
            directory, "get", "crd", *options, "resources.json", env=env))
