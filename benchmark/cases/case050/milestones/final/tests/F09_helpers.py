# feature: F09
"""Import/export observations through public commands and value APIs."""
import configparser
import json
import os
import tempfile
from pathlib import Path
from decimal import Decimal

from _helpers import build_go_driver, run_process
from F02_helpers import assert_constraint_value, inspect_constraints
from F06_helpers import assert_package_rejected, run_package_cli


YAML_READER = r'''
package main
import (
 "encoding/json"
 "io"
 "os"
 "go.yaml.in/yaml/v3"
)
func main() {
 d := yaml.NewDecoder(os.Stdin)
 values := []any{}
 for {
  var v any
  err := d.Decode(&v)
  if err == io.EOF { break }
  if err != nil { panic(err) }
  values = append(values, v)
 }
 if err := json.NewEncoder(os.Stdout).Encode(values); err != nil { panic(err) }
}
'''


def build_yaml_reader(output):
    # Keep the independent parser outside the product's module and replacements.
    # The judge image supplies this dependency in its offline module cache.
    with tempfile.TemporaryDirectory(prefix="f09-independent-yaml-") as directory:
        root = Path(directory)
        (root / "go.mod").write_text(
            "module acceptance.invalid/yaml-reader\n\ngo 1.26.0\n\n"
            "require go.yaml.in/yaml/v3 v3.0.5\n", encoding="utf-8",
        )
        environment = dict(os.environ, GOPROXY="off", GOSUMDB="off", GOFLAGS="-mod=mod")
        return build_go_driver(YAML_READER, output, cwd=root, env=environment)


def read_yaml_documents(reader, data):
    result = run_process([reader], stdin=data)
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout, parse_float=Decimal)


def conversion_success(result):
    assert result.returncode == 0, result.stderr.decode()
    return result.stdout


def imported_source(directory, *inputs, options=()):
    return conversion_success(run_package_cli(directory, "import", "-o", "-", *options, *inputs)).decode()


def assert_imported_value(driver, directory, inputs, expected, *, options=()):
    source = imported_source(directory, *inputs, options=options)
    observed = inspect_constraints(driver, source)
    assert_constraint_value(observed, expected)
    assert_data_meaning(observed["value"], expected)
    return source


def assert_source_rejected(result, filename):
    assert_package_rejected(result)
    # Diagnostics carry the input filename, independently of explanatory prose.
    assert filename in result.stderr.decode(), result


def json_documents(data):
    decoder = json.JSONDecoder(parse_float=Decimal)
    rest = data.decode().lstrip()
    values = []
    while rest:
        value, end = decoder.raw_decode(rest)
        values.append(value)
        rest = rest[end:].lstrip()
    assert values, data
    return values


class _RepeatedAssignments(dict):
    """Keep repeated assignments for configparser's INI syntax reader.

    configparser supplies a list of physical value lines during parsing and
    later replaces it with the joined string. Only the former are accumulated.
    The systemd output scenarios use single-line values, so these newlines
    distinguish repeated assignments, not multiline values.
    """
    def __setitem__(self, key, value):
        if key in self and isinstance(self[key], list) and isinstance(value, list):
            self[key].extend(value)
        else:
            super().__setitem__(key, value)


def read_ini_document(data, flavor="generic"):
    """Read output with Python's independent INI parser, without interpolation."""
    parser = configparser.RawConfigParser(
        interpolation=None, strict=(flavor != "systemd"),
        delimiters=("=", ":") if flavor == "python" else ("=",), comment_prefixes=("#", ";"),
        inline_comment_prefixes=None,
        dict_type=_RepeatedAssignments if flavor == "systemd" else dict,
    )
    parser.optionxform = str.lower if flavor == "python" else str
    # A synthetic section lets configparser read INI global properties.
    global_section = "__f09_global_properties__"
    parser.read_string("[" + global_section + "]\n" + data.decode())
    result = {}
    for section in parser.sections():
        values = {}
        for key, value in parser.items(section, raw=True):
            if flavor == "windows" and len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            if flavor == "systemd" and "\n" in value:
                value = value.split("\n")
            values[key] = value
        if section == global_section:
            result.update(values)
        else:
            result[section] = values
    return result


def read_git_document(directory, data):
    """Use git's own public config reader as the independent Git INI oracle."""
    path = directory / "independent.gitconfig"
    path.write_bytes(data)
    result = run_process(["git", "config", "--null", "--file", str(path), "--list"], cwd=directory)
    assert result.returncode == 0, result.stderr.decode()
    values = {}
    for record in result.stdout.split(b"\0")[:-1]:
        key, value = record.decode().split("\n", 1)
        values.setdefault(key, []).append(value)
    return values


def assert_data_meaning(observed, expected):
    """Compare structured data without conflating booleans and numbers."""
    if isinstance(expected, dict):
        assert isinstance(observed, dict) and observed.keys() == expected.keys(), observed
        for key in expected:
            assert_data_meaning(observed[key], expected[key])
    elif isinstance(expected, list):
        assert isinstance(observed, list) and len(observed) == len(expected), observed
        for actual, wanted in zip(observed, expected):
            assert_data_meaning(actual, wanted)
    elif isinstance(expected, bool):
        assert type(observed) is bool and observed == expected, observed
    else:
        assert not isinstance(observed, bool) and observed == expected, observed


def fold_ini_names(value):
    """Compare Windows names case-insensitively without losing duplicate names."""
    if not isinstance(value, dict):
        return value
    folded = {key.casefold(): fold_ini_names(item) for key, item in value.items()}
    assert len(folded) == len(value), value
    return folded
