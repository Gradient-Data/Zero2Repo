# feature: F09
import base64
import json
import re
import tomllib
from decimal import Decimal

import pytest

from F02_helpers import build_constraint_driver, inspect_constraints, assert_constraint_value
from F04_helpers import build_reference_driver, inspect_reference
from F06_helpers import assert_package_rejected, run_package_cli, write_package_files
from F08_helpers import builtin_bytes, builtin_failure, builtin_value, velnora_bytes
from F09_helpers import (
    assert_data_meaning, assert_imported_value, assert_source_rejected, build_yaml_reader, fold_ini_names,
    conversion_success, imported_source, json_documents, read_git_document,
    read_ini_document, read_yaml_documents,
)


@pytest.fixture(scope="module")
def f09_values(tmp_path_factory):
    return build_constraint_driver(tmp_path_factory.mktemp("f09-values") / "driver")


@pytest.fixture(scope="module")
def f09_bytes(tmp_path_factory):
    return build_reference_driver(tmp_path_factory.mktemp("f09-bytes") / "driver")


@pytest.fixture(scope="module")
def f09_yaml(tmp_path_factory):
    return build_yaml_reader(tmp_path_factory.mktemp("f09-yaml") / "reader")


def test_import_formats_and_source_errors(tmp_path, f09_values, f09_bytes):
    expected = {"title": "café", "enabled": True, "ratio": 1.25,
                "nested": {"count": 9007199254740993}, "order": [7, 2, 9]}
    sources = {
        "one.json": json.dumps({**expected, "nullable": None}),
        "one.jsonl": json.dumps({**expected, "nullable": None}) + "\n",
        "one.yaml": 'nullable: null\ntitle: café\nenabled: true\nratio: 1.25\nnested:\n  count: 9007199254740993\norder: [7, 2, 9]\n',
        "one.toml": 'title="café"\nenabled=true\nratio=1.25\norder=[7,2,9]\n[nested]\ncount=9007199254740993\n',
        "one.ini": 'title=café\n[nested]\ncount=9007199254740993\n',
        "message.txt": "café\nsecond line\n",
    }
    write_package_files(tmp_path, sources)
    for name in ("one.json", "one.jsonl", "one.yaml", "one.toml"):
        wanted = expected if name.endswith(".toml") else {**expected, "nullable": None}
        assert_imported_value(f09_values, tmp_path, [name], wanted)
    assert_imported_value(f09_values, tmp_path, ["one.ini"],
                          {"title": "café", "nested": {"count": "9007199254740993"}})
    source = imported_source(tmp_path, "text:", "message.txt")
    assert_constraint_value(inspect_constraints(f09_values, source), sources["message.txt"])
    payload = b"\x00\xff\x80A\n\x00"
    (tmp_path / "payload.bin").write_bytes(payload)
    source = imported_source(tmp_path, "binary:", "payload.bin")
    observed = inspect_reference(f09_bytes, source, kind="bytes")
    assert observed["failed"] is False and observed["read_failed"] is False, observed
    assert base64.b64decode(observed["value"], validate=True) == payload
    malformed = {"bad.json": '{"x":', "bad.jsonl": '{"x":1}\n{"x":',
                 "bad.yaml": 'x: [1,', "bad.toml": 'x = [', "bad.ini": '[s]\nx=1\nx=2\n'}
    write_package_files(tmp_path, malformed)
    for name in malformed:
        result = run_package_cli(tmp_path, "import", "-o", "-", "--list", name)
        assert_source_rejected(result, name)


def test_composition_and_computed_placement(tmp_path, f09_values):
    write_package_files(tmp_path, {"left.json": '{"left":{"a":3}}',
                                   "right.json": '{"right":{"b":5}}'})
    assert_imported_value(f09_values, tmp_path, ["left.json", "right.json"],
                          {"left": {"a": 3}, "right": {"b": 5}})
    assert_imported_value(f09_values, tmp_path, ["left.json"],
                          {"outer": {"inner": {"left": {"a": 3}}}},
                          options=("-l", '"outer"', "-l", '"inner"'))
    records = [{"group": "red", "name": "first", "n": 11},
               {"group": "blue", "name": "middle", "n": 17},
               {"group": "red", "name": "last", "n": 23}]
    (tmp_path / "records.jsonl").write_text("\n".join(map(json.dumps, records)))
    assert_imported_value(f09_values, tmp_path, ["records.jsonl"],
                          {"red": [records[0], records[2]], "blue": [records[1]]},
                          options=("--list", "-l", "group"))
    assert_imported_value(f09_values, tmp_path, ["records.jsonl"],
                          {f"records.jsonl:{i}/3": {r["name"]: r} for i, r in enumerate(records)},
                          options=("--with-context", "-l", '"\\(path.Base(filename)):\\(index)/\\(recordCount)"',
                                   "-l", "data.name"))
    (tmp_path / "conflict.jsonl").write_text('{"name":"same","n":1}\n{"name":"same","n":2}\n')
    collision = run_package_cli(tmp_path, "import", "-o", "-", "-l", "name", "conflict.jsonl")
    if collision.returncode == 0:
        observed = inspect_constraints(f09_values, collision.stdout.decode())
        assert observed["validation"] is not None, observed
        assert ["same", "n"] in observed["validation"]["paths"], observed
    else:
        # FP-09.02 permits refusing the collision during input conversion.
        # Read the import shell's path/category header, not explanation prose.
        assert_source_rejected(collision, "conflict.jsonl")
        assert re.search(r"(?m)^same\.n: (?:conflicting values|invalid value)(?=[:\s]|$)",
                         collision.stderr.decode()), collision
    assert_package_rejected(run_package_cli(tmp_path, "export", "-l", "name", "conflict.jsonl"))


def test_multidocument_treatments(tmp_path, f09_values):
    records = [{"name": "north", "v": 8}, {"name": "south", "v": 3}, {"name": "east", "v": 19}]
    sources = {"stream.jsonl": "\n".join(map(json.dumps, records)),
               "stream.yaml": "---\n" + "---\n".join(f'name: {r["name"]}\nv: {r["v"]}\n' for r in records)}
    for name, source in sources.items():
        directory = write_package_files(tmp_path / name, {name: source})
        assert_imported_value(f09_values, directory, [name], records, options=("--list",))
        assert_imported_value(f09_values, directory, [name], {r["name"]: r for r in records},
                              options=("-l", "name"))
        assert_source_rejected(run_package_cli(directory, "import", "-o", "-", name), name)
        conversion_success(run_package_cli(directory, "import", "--files", name))
        generated = list(directory.glob("*.velnora"))
        assert len(generated) == len(records), generated
        # The complete set is measured by value, without a filename-numbering convention.
        observed = []
        for file in generated:
            item = inspect_constraints(f09_values, file.read_text())
            assert item["validation"] is None and item["marshal_error"] is None, item
            observed.append(item["value"])
        assert sorted(observed, key=lambda r: r["name"]) == sorted(records, key=lambda r: r["name"])


def test_export_formats_expressions_and_constraints(tmp_path, f09_values, f09_yaml):
    data = {"title": "café", "enabled": True, "nested": {"count": 27}, "order": [7, 2, 9]}
    write_package_files(tmp_path, {"data.velnora": json.dumps(data),
                                   "select.velnora": 'first: {n: 31}\nsecond: {n: 47}',
                                   "schema.velnora": 'amount: int & >=5\nlabel: string',
                                   "text.velnora": 's: "café\\n"\nb: ' + velnora_bytes(b"\x00\xffz") + '\nn: 4'})
    for encoding in ("json", "jsonl", "yaml", "toml", "velnora"):
        output = conversion_success(run_package_cli(tmp_path, "export", "--out", encoding, "data.velnora"))
        if encoding in ("json", "jsonl"):
            observed = json_documents(output)
            assert_data_meaning(observed, [data])
        elif encoding == "yaml":
            assert_data_meaning(read_yaml_documents(f09_yaml, output), [data])
        elif encoding == "toml":
            assert_data_meaning(tomllib.loads(output.decode()), data)
        else:
            observed = inspect_constraints(f09_values, output.decode())
            assert_constraint_value(observed, data)
            assert_data_meaning(observed["value"], data)
    ini = conversion_success(run_package_cli(tmp_path, "export", "--out", "ini", "select.velnora"))
    assert read_ini_document(ini) == {"first": {"n": "31"}, "second": {"n": "47"}}
    for encoding in ("json", "jsonl", "yaml"):
        output = conversion_success(run_package_cli(tmp_path, "export", "--out", encoding,
                                                    "-e", "second", "-e", "first", "select.velnora"))
        if encoding == "yaml":
            observed = read_yaml_documents(f09_yaml, output)
        else:
            observed = json_documents(output)
        assert observed == [{"n": 47}, {"n": 31}]
    # Text output frames each string with a terminating LF; binary is unframed.
    for encoding, expression, expected in (("text", "s", "café\n\n".encode()),
                                            ("binary", "s", "café\n".encode()),
                                            ("binary", "b", b"\x00\xffz")):
        output = conversion_success(run_package_cli(tmp_path, "export", "--out", encoding,
                                                    "-e", expression, "text.velnora"))
        assert output == expected
    for encoding, expression in (("text", "b"), ("text", "n"), ("binary", "n"), ("toml", "n")):
        assert_package_rejected(run_package_cli(tmp_path, "export", "--out", encoding,
                                                "-e", expression, "text.velnora"))
    schema = conversion_success(run_package_cli(tmp_path, "eval", "--out", "velnora", "schema.velnora")).decode()
    for amount, label in ((5, "edge"), (21, "another")):
        assert_constraint_value(inspect_constraints(f09_values, schema, f'amount: {amount}\nlabel: {json.dumps(label)}'),
                                {"amount": amount, "label": label})
    for wrong in ('amount: 4\nlabel: "ok"', 'amount: 5.5\nlabel: "ok"', 'amount: 8\nlabel: 3'):
        assert inspect_constraints(f09_values, schema, wrong)["validation"] is not None
    for encoding in ("json", "yaml", "toml", "ini", "velnora"):
        assert_package_rejected(run_package_cli(tmp_path, "export", "--out", encoding, "schema.velnora"))


def test_import_write_destinations_and_overwrite(tmp_path, f09_values):
    write_package_files(tmp_path, {"input.json": '{"value":37}'})
    destination = tmp_path / "generated" / "chosen.velnora"
    destination.parent.mkdir()
    conversion_success(run_package_cli(tmp_path, "import", "-o", str(destination), "input.json"))
    assert_constraint_value(inspect_constraints(f09_values, destination.read_text()), {"value": 37})
    previous = destination.read_bytes()
    (tmp_path / "input.json").write_text('{"value":53}')
    result = run_package_cli(tmp_path, "import", "-o", str(destination), "input.json")
    if result.returncode != 0:
        assert_package_rejected(result)
    assert destination.read_bytes() == previous
    conversion_success(run_package_cli(tmp_path, "import", "-f", "-o", str(destination), "input.json"))
    assert_constraint_value(inspect_constraints(f09_values, destination.read_text()), {"value": 53})
    # A regular file cannot serve as the parent directory, even for root.
    (tmp_path / "blocked").write_text("parent is a file")
    result = run_package_cli(tmp_path, "import", "-o", "blocked/child.velnora", "input.json")
    assert_package_rejected(result)
    assert (tmp_path / "blocked").read_text() == "parent is a file"


def test_base64_and_hex_standard_vectors(f09_values, f09_bytes):
    # Independent RFC 4648 encoders anchor both directions, including padding
    # lengths, the standard alphabet's final two symbols, and non-text bytes.
    for payload in (b"", b"f", b"fo", b"foo", b"\xfb\xff\x00\x80", bytes(range(256))):
        encoded = base64.b64encode(payload).decode()
        hexadecimal = payload.hex()
        builtin_value(f09_values, ["encoding/base64"], f'base64.Encode(null, {velnora_bytes(payload)})', encoded)
        builtin_bytes(f09_bytes, ["encoding/base64"], f'base64.Decode(null, {json.dumps(encoded)})', payload)
        # Hex letter case carries no information under RFC 4648 section 8.
        observed = inspect_constraints(f09_values, 'import "encoding/hex"\nresult: hex.Encode(' + velnora_bytes(payload) + ')', path="result")
        assert observed["marshal_error"] is None, observed
        assert observed["value"].lower() == hexadecimal
        builtin_bytes(f09_bytes, ["encoding/hex"], f'hex.Decode({json.dumps(hexadecimal.upper())})', payload)
    for expression in ('base64.Decode(null, "Zg")', 'base64.Decode(null, "!@==")',
                       'base64.Decode(null, "Zm9v!@==")'):
        builtin_failure(f09_values, ["encoding/base64"], expression)
    for expression in ('hex.Decode("0")', 'hex.Decode("gg")', 'hex.Decode("0061gg")'):
        builtin_failure(f09_values, ["encoding/hex"], expression)


def test_xml_interpretation_and_rejections(tmp_path, f09_values):
    write_package_files(tmp_path, {"tree.xml": '<catalog edition="summer"><group id="g7"><entry rank="2">café</entry><other>middle</other><entry rank="1">second</entry></group><empty/></catalog>' ,
                                   "mixed.xml": '<root>before<child>inside</child>after</root>',
                                   "broken.xml": '<root><child></root>', "data.velnora": 'value: 5'})
    assert_imported_value(f09_values, tmp_path, ["xml+koala:", "tree.xml"],
                          {"catalog": {"$edition": "summer", "group": {"$id": "g7",
                           "entry": [{"$rank": "2", "$$": "café"}, {"$rank": "1", "$$": "second"}],
                           "other": {"$$": "middle"}}, "empty": {}}})
    for name in ("mixed.xml", "broken.xml"):
        assert_package_rejected(run_package_cli(tmp_path, "import", "-o", "-", "xml+koala:", name))
    assert_package_rejected(run_package_cli(tmp_path, "import", "-o", "-", "xml:", "tree.xml"))
    for encoding in ("xml", "xml+koala"):
        assert_package_rejected(run_package_cli(tmp_path, "export", "--out", encoding, "data.velnora"))


def test_generic_ini_values_and_malformed_entries(tmp_path, f09_values):
    source = 'global =  padded  \n[Section]\nquoted = "literal"\npath = C:\\folder\\file\ncomment = one ; two # three\n[Section]\nextra = more\n'
    write_package_files(tmp_path, {"generic.ini": source})
    assert_imported_value(f09_values, tmp_path, ["generic.ini"],
                          {"global": "padded", "Section": {"quoted": '"literal"',
                           "path": 'C:\\folder\\file', "comment": "one ; two # three", "extra": "more"}})
    malformed = ['key=first\nkey=second\n', '=value\n', '[]\nkey=value\n', '[s]\nkey\n']
    for index, source in enumerate(malformed):
        name = f"invalid-{index}.ini"
        (tmp_path / name).write_text(source)
        assert_source_rejected(run_package_cli(tmp_path, "import", "-o", "-", name), name)


def test_ini_flavor_semantics(tmp_path, f09_values):
    cases = [
        ("git", '[Remote "Origin"]\nURL="https://host/Repo"\nfetch=one\nfetch=two\n[Core]\nBare\nAssigned=true\nName="line\\nnext\\t\\\"quoted\\\""\n',
         {"remote": {"Origin": {"url": "https://host/Repo", "fetch": ["one", "two"]}},
          "core": {"bare": True, "assigned": "true", "name": 'line\nnext\t"quoted"'}}),
        ("python", '[Meta]\nName: %(raw)s\nLong = first\n  second\nQuoted = "literal"\n',
         {"Meta": {"name": "%(raw)s", "long": "first\nsecond", "quoted": '"literal"'}}),
        ("systemd", '[Service]\nEnv=A=1\nEnv=B=2\nQuote="literal"\nCommand=one\\\ntwo\n',
         {"Service": {"Env": ["A=1", "B=2"], "Quote": '"literal"', "Command": "one two"}}),
        ("windows", '[Settings]\nTitle="  caption  "\nPath=C:\\folder\\file\ntitle=ignored\n[settings]\nNew=ignored\n',
         {"Settings": {"Title": "  caption  ", "Path": 'C:\\folder\\file'}}),
    ]
    for flavor, source, expected in cases:
        name = flavor + ".conf"
        (tmp_path / name).write_text(source)
        if flavor == "windows":
            source = imported_source(tmp_path, f"ini+flavor={flavor}:", name)
            observed = inspect_constraints(f09_values, source)
            for carrier in ("validation", "concrete", "marshal_error"):
                assert observed[carrier] is None, observed
            assert fold_ini_names(observed["value"]) == fold_ini_names(expected)
        else:
            assert_imported_value(f09_values, tmp_path, [f"ini+flavor={flavor}:", name], expected)
    for source in ('[Meta]\nKey=one\nKEY=two\n', '[Meta]\na=one\n[Meta]\nb=two\n'):
        (tmp_path / "invalid.conf").write_text(source)
        assert_source_rejected(run_package_cli(tmp_path, "import", "-o", "-", "ini+flavor=python:", "invalid.conf"), "invalid.conf")


def test_ini_export_representability_and_atomic_refusal(tmp_path):
    cases = [
        ("ini", 'global: "ready"\nSection: {Path: "C:\\\\dir", Value: "x ; y # z"}',
         {"global": "ready", "Section": {"Path": 'C:\\dir', "Value": "x ; y # z"}}),
        ("ini+flavor=python", 'Meta: {Name: "package", Long: "first\\nsecond", Raw: "%(name)s"}',
         {"Meta": {"name": "package", "long": "first\nsecond", "raw": "%(name)s"}}),
        ("ini+flavor=windows", 'Settings: {Title: "  caption  ", Path: "C:\\\\dir"}',
         {"Settings": {"Title": "  caption  ", "Path": 'C:\\dir'}}),
        ("ini+flavor=systemd", 'Service: {Environment: ["A=1", "B=2"], Quote: "\\\"literal\\\""}',
         {"Service": {"Environment": ["A=1", "B=2"], "Quote": '"literal"'}}),
    ]
    for encoding, source, expected in cases:
        (tmp_path / "output.velnora").write_text(source)
        output = conversion_success(run_package_cli(tmp_path, "export", "--out", encoding, "output.velnora"))
        flavor = encoding.split("=")[-1] if "=" in encoding else "generic"
        observed = read_ini_document(output, flavor)
        if flavor == "windows":
            assert fold_ini_names(observed) == fold_ini_names(expected)
        else:
            assert observed == expected
    (tmp_path / "output.velnora").write_text('Core: Name: " spaced "\nremote: Origin: {url: "https://host/repo", fetch: ["one", "two"]}')
    output = conversion_success(run_package_cli(tmp_path, "export", "--out", "ini+flavor=git", "output.velnora"))
    assert read_git_document(tmp_path, output) == {"core.name": [" spaced "], "remote.Origin.url": ["https://host/repo"],
                                                  "remote.Origin.fetch": ["one", "two"]}
    # Each selected flavor's unsupported nesting and/or repeated values must
    # fail after a valid earlier field without delivering a partial document.
    failures = [("ini", 'broken: child: value: "x"', "broken.child"),
                ("ini", 'broken: ["a", "b"]', "broken"),
                ("ini+flavor=python", 'broken: child: value: "x"', "broken.child"),
                ("ini+flavor=windows", 'broken: child: value: "x"', "broken.child"),
                ("ini+flavor=python", 'broken: ["a", "b"]', "broken"),
                ("ini+flavor=windows", 'broken: ["a", "b"]', "broken"),
                ("ini+flavor=systemd", 'broken: child: value: "x"', "broken.child"),
                ("ini+flavor=git", 'broken: child: ["x", {a: 3}]', "broken.child")]
    for encoding, bad, path in failures:
        (tmp_path / "reject.velnora").write_text('safe: "earlier value"\n' + bad)
        result = run_package_cli(tmp_path, "export", "--out", encoding, "reject.velnora")
        assert_package_rejected(result)
        assert result.stdout == b"", result
        # Read the diagnostic's path slot, allowing arbitrary explanation text.
        assert " at " + path + ":" in result.stderr.decode(), result
        destination = tmp_path / "refused.ini"
        result = run_package_cli(tmp_path, "export", "-o", encoding + ":" + str(destination), "reject.velnora")
        assert_package_rejected(result)
        assert " at " + path + ":" in result.stderr.decode(), result
        assert not destination.exists(), result
