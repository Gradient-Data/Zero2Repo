# feature: F13
"""Protobuf schema constraints and schema-bound message interoperability."""
import json

import pytest

from F06_helpers import write_package_files, run_package_cli, assert_package_rejected
from F09_helpers import assert_data_meaning, imported_source, conversion_success
from F13_helpers import (
    build_protobuf_driver, observe_protobuf, assert_proto_acceptance,
    build_message_reader, read_protobuf_message,
)


@pytest.fixture(scope="module")
def f13_api(tmp_path_factory):
    return build_protobuf_driver(tmp_path_factory.mktemp("f13-api") / "driver")


@pytest.fixture(scope="module")
def f13_reader(tmp_path_factory):
    return build_message_reader(tmp_path_factory.mktemp("f13-reader") / "driver")


def test_definitions_transitive_imports_and_choices(f13_api, tmp_path):
    write_package_files(tmp_path, {
        "main.proto": '''syntax = "proto3";
package top;
option go_package = "acceptance.test/top";
import "middle.proto";
message Packet {
 middle.Record record = 1;
 repeated middle.Record records = 2;
 map<string, middle.Record> index = 3;
 enum State { IDLE = 0; ACTIVE = 4; }
 State state = 4;
 oneof selection { string label = 5; int32 code = 6; }
}
''',
        "middle.proto": '''syntax = "proto2";
package middle;
option go_package = "acceptance.test/middle";
import "leaf.proto";
message Record { optional leaf.Item item = 1; repeated int32 scores = 2; }
''',
        "leaf.proto": '''syntax = "proto3";
package leaf;
option go_package = "acceptance.test/leaf";
message Item { bool enabled = 1; }
''',
    })
    values = [
        ({}, True),
        ({"record": {"item": {"enabled": True}, "scores": [3, -2]},
          "records": [{"scores": []}, {"item": {"enabled": False}}],
          "index": {"north": {"scores": [8]}}, "state": 4, "label": "chosen"}, True),
        ({"code": 7}, True),
        ({"label": "x", "code": 7}, False),
        ({"record": {"item": {"enabled": "yes"}}}, False),
        ({"records": [{"scores": [1, 2.5]}]}, False),
        ({"records": {}}, False),
        ({"index": {"west": {"item": {"enabled": 1}}}}, False),
        ({"state": 3}, False),
    ]
    observed = observe_protobuf(f13_api, tmp_path, package="acceptance.test/top", enum_mode="int", concrete=False,
        probes=[("#Packet", json.dumps(value)) for value, _ in values])
    assert_proto_acceptance(observed, [ok for _, ok in values])
    # Exercise the proto2 definition itself as well as its transitive use.
    observed = observe_protobuf(f13_api, tmp_path, file="middle.proto",
        package="acceptance.test/middle", probes=[
            ("#Record", '{item: {enabled: true}, scores: [2]}'),
            ("#Record", '{scores: [false]}'),
        ])
    assert_proto_acceptance(observed, [True, False])
    for broken in [
        'syntax="proto3"; package bad; import "absent.proto"; message X { int32 n=1; }',
        'syntax="proto3"; package bad; message X { int32 n = ; }',
        'syntax="proto3"; package bad; message X { Missing n = 1; }',
    ]:
        (tmp_path / "broken.proto").write_text(broken, encoding="utf-8")
        result = observe_protobuf(f13_api, tmp_path, file="broken.proto")
        assert result["import_error"] is not None, result


def test_scalar_ranges_and_enum_representations(f13_api, tmp_path):
    # Each declared scalar has distinct acceptance evidence; the integer
    # probes distinguish signedness, width, integrality and scalar type.
    scalar_probes = {
        "bool": (["true", "false"], ["1", '"true"']),
        "string": (['""', '"hello 世界"'], ["1", "'bytes'"]),
        "bytes": (["''", "'\\x00\\xffabc'"], ['"text"', "17"]),
        "float": (["0", "-3.4028234e38", "3.4028234e38"],
                  ["-3.5e38", "3.5e38", '"1.5"']),
        "double": (["1.25", "-1.7976931348623157e308", "1.7976931348623157e308"],
                   ["-1.8e308", "1.8e308", '"1.5"']),
    }
    for scalar, signed, bits in [
        ("int32", True, 32), ("sint32", True, 32), ("sfixed32", True, 32),
        ("uint32", False, 32), ("fixed32", False, 32),
        ("int64", True, 64), ("sint64", True, 64), ("sfixed64", True, 64),
        ("uint64", False, 64), ("fixed64", False, 64),
    ]:
        low = -(2 ** (bits - 1)) if signed else 0
        high = 2 ** (bits - int(signed)) - 1
        scalar_probes[scalar] = (
            [str(low), str(high), "17"],
            [str(low - 1), str(high + 1), "1.5", '"17"', "true"],
        )
    source = 'syntax="proto3"; package scalar;\n' + '\n'.join(
        f'message M{index} {{ {scalar} value = 1; }}'
        for index, scalar in enumerate(scalar_probes)
    )
    probes, expected = [], []
    for index, (_, (valid, invalid)) in enumerate(scalar_probes.items()):
        probes.extend((f"#M{index}", "{value: " + value + "}") for value in valid + invalid)
        expected.extend([True] * len(valid) + [False] * len(invalid))
    assert_proto_acceptance(observe_protobuf(f13_api, tmp_path, source=source,
                                            probes=probes), expected)
    enum_source = '''syntax="proto3"; package choices;
enum Mode { NONE = 0; FAST = 3; SAFE = 8; }
message Choice { Mode mode = 1; }
'''
    for mode in ("int", "json"):
        good = ['"NONE"', '"FAST"', '"SAFE"'] if mode == "json" else ["0", "3", "8"]
        bad = ["1", "-1", '"OTHER"', "true"]
        bad += ["3"] if mode == "json" else ['"FAST"']
        probes = [("#Choice", "{mode: " + value + "}") for value in good + bad]
        observed = observe_protobuf(f13_api, tmp_path, source=enum_source,
            enum_mode=mode, probes=probes, read_paths=["#Mode_value"])
        assert_proto_acceptance(observed, [True] * len(good) + [False] * len(bad))
        assert observed["values"] == [{"error": None, "value": {"NONE": 0, "FAST": 3, "SAFE": 8}}]
    (tmp_path / "enum.proto").write_text(enum_source, encoding="utf-8")
    schema = imported_source(tmp_path, "proto", "enum.proto")
    (tmp_path / "default.velnora").write_text(schema, encoding="utf-8")
    (tmp_path / "enum.json").write_text('{"mode": 3}', encoding="utf-8")
    value = conversion_success(run_package_cli(tmp_path, "export", "default.velnora",
                                              "-d", "#Choice", "enum.json"))
    assert json.loads(value) == {"mode": 3}


def test_field_annotations_refine_and_require(f13_api, tmp_path):
    source = '''syntax="proto3"; package annotated;
import "velnoraproto/velnora.proto";
message Limits {
 int32 lower = 1 [(velnora.opt).required = true, (velnora.val) = ">=2 & <=9"];
 int32 upper = 2 [(velnora.val) = ">=lower"];
}
'''
    probes = [
        ("#Limits", '{lower: 2, upper: 7}'),
        ("#Limits", '{lower: 9}'),
        ("#Limits", '{}'),
        ("#Limits", '{lower: 1}'),
        ("#Limits", '{lower: 10}'),
        ("#Limits", '{lower: 5, upper: 4}'),
    ]
    assert_proto_acceptance(observe_protobuf(f13_api, tmp_path, source=source,
        probes=probes), [True, True, False, False, False, False])
    for constraint in (">=", "true"):
        broken = ('syntax="proto3"; package bad; import "velnoraproto/velnora.proto"; '
                  'message Bad { int32 value = 1 [(velnora.opt).required = true, '
                  '(velnora.val) = ' + json.dumps(constraint) + ']; }')
        result = observe_protobuf(f13_api, tmp_path, source=broken)
        assert result["import_error"] is not None or result["build_error"] is not None, result


MESSAGE_PROTO = '''syntax = "proto3";
package wire;
message Packet {
 enum Mode { NONE = 0; FAST = 3; SAFE = 8; }
 message Child { string title = 1; }
 int64 total_count = 1;
 uint64 serial = 2;
 bytes payload = 3;
 repeated int32 samples = 4;
 Mode mode = 5;
 Child child = 6;
 bool enabled = 7;
 string title = 8;
}
'''


def test_schema_bound_json_and_text_messages(f13_reader, tmp_path):
    (tmp_path / "message.proto").write_text(MESSAGE_PROTO, encoding="utf-8")
    schema = imported_source(tmp_path, "proto", "message.proto")
    # The original JSON interpreter only visits fields present in the bound
    # schema. Promote this message's fields before binding; generated scalar
    # constraints and Protobuf attributes still come from the imported schema.
    schema += """
#Packet: {
 totalCount: _, serial: _, payload: _, samples: [..._], mode: _,
 child: {title: _}, enabled: _, title: _
}
"""
    (tmp_path / "schema.velnora").write_text(schema, encoding="utf-8")
    canonical = {
        "totalCount": "-9007199254741017", "serial": "18446744073709551610",
        "payload": "AP9BQgo=", "samples": [8, -3, 8, 1], "mode": "SAFE",
        "child": {"title": "nested"}, "enabled": True, "title": "Hello 世界",
    }
    text = '''total_count: -9007199254741017
serial: 18446744073709551610
payload: "\\000\\377AB\\n"
samples: 8 samples: -3 samples: 8 samples: 1
mode: SAFE
child { title: "nested" }
enabled: true
title: "Hello 世界"
'''
    expected_velnora = dict(canonical, totalCount=int(canonical["totalCount"]),
                        serial=int(canonical["serial"]), mode=8)
    for qualifier, filename, data, format in [
        ("json+pb:", "message.json", json.dumps(canonical), "json"),
        ("textproto:", "message.textproto", text, "textproto"),
    ]:
        assert read_protobuf_message(f13_reader, MESSAGE_PROTO, data, format) == canonical
        (tmp_path / filename).write_text(data, encoding="utf-8")
        imported = conversion_success(run_package_cli(tmp_path, "export", "schema.velnora",
            "-d", "#Packet", qualifier, filename, "--out", "velnora")).decode()
        (tmp_path / "value.velnora").write_text(imported, encoding="utf-8")
        value = conversion_success(run_package_cli(tmp_path, "export", "value.velnora"))
        assert_data_meaning(json.loads(value), expected_velnora)
        for output_format in ("json+pb", "textproto"):
            encoded = conversion_success(run_package_cli(tmp_path, "export", "schema.velnora",
                "-d", "#Packet", qualifier, filename, "--out", output_format))
            oracle_format = "json" if output_format == "json+pb" else "textproto"
            assert read_protobuf_message(f13_reader, MESSAGE_PROTO, encoded, oracle_format) == canonical
        invalid = [
            json.dumps(dict(canonical, mystery=1)),
            json.dumps(dict(canonical, samples=[2**31])),
            json.dumps(dict(canonical, mode="MISSING")),
        ] if format == "json" else [text.replace('samples: -3', 'samples: 2147483648'),
                                     text.replace('mode: SAFE', 'mode: MISSING')]
        for bad in invalid:
            (tmp_path / filename).write_text(bad, encoding="utf-8")
            result = run_package_cli(tmp_path, "export", "schema.velnora", "-d", "#Packet",
                                     qualifier, filename)
            assert_package_rejected(result)
        # A second represented message rejects a constant-output converter.
        # Only the same-format export is repeated; the first message already
        # covers the cross-format combinations.
        alternate = dict(canonical, totalCount="271828", serial="42", payload="AQIDBA==",
                         samples=[-7, 5], mode="FAST", child={"title": "other"}, title="Changed", enabled=False)
        alternate_text = '''total_count: 271828
serial: 42
payload: "\\001\\002\\003\\004"
samples: -7 samples: 5
mode: FAST
child { title: "other" }
enabled: false
title: "Changed"
'''
        alternate_data = json.dumps(alternate) if format == "json" else alternate_text
        # The independent proto3 reader omits the default-valued boolean from
        # its canonical JSON; either explicit false or omission has that value.
        expected_alternate = {k: v for k, v in alternate.items() if k != "enabled"}
        assert read_protobuf_message(f13_reader, MESSAGE_PROTO, alternate_data, format) == expected_alternate
        (tmp_path / filename).write_text(alternate_data, encoding="utf-8")
        output_format = "json+pb" if format == "json" else "textproto"
        encoded = conversion_success(run_package_cli(tmp_path, "export", "schema.velnora",
            "-d", "#Packet", qualifier, filename, "--out", output_format))
        assert read_protobuf_message(f13_reader, MESSAGE_PROTO, encoded, format) == expected_alternate
