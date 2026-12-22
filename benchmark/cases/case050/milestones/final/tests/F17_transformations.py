# feature: F17
import json
import shutil

import pytest

from _helpers import candidate_cli, run_process
from F06_helpers import (
    assert_package_rejected, export_package_values, run_package_cli,
    write_package_files,
)
from F09_helpers import conversion_success
from F17_helpers import build_transform_reader, read_transform_syntax


@pytest.fixture(scope="module")
def f17_syntax(tmp_path_factory):
    return build_transform_reader(tmp_path_factory.mktemp("f17-reader") / "syntax")


def test_consolidation_preserves_definitions_and_relationships(tmp_path, f17_syntax):
    root = write_package_files(tmp_path / "input", {
        "schema.velnora": '''package config
#Item: {low: int & >=2 & <=8, high: low + 4, label: string}
spare: #Item
''',
        "data.velnora": '''package config
item: #Item & {low: 3, label: "green"}
''',
    })
    for selection in ((), ("-e", "#Item")):
        source = conversion_success(run_package_cli(
            root, "def", "schema.velnora", "data.velnora", *selection,
        )).decode()
        observed = read_transform_syntax(f17_syntax, source)
        output = write_package_files(tmp_path / ("selected" if selection else "whole"), {
            "result.velnora": source,
        })
        if not selection:
            assert ["#Item"] in observed["fields"], observed
            assert export_package_values(output, "result.velnora", "-e", "item") == [
                {"low": 3, "high": 7, "label": "green"},
            ]
            assert_package_rejected(run_package_cli(output, "export", "result.velnora", "-e", "spare"))
        # Both the whole document and selected schema must accept all these
        # refinements, rather than collapsing to the original concrete item.
        for low, high, label, accepted in (
            (2, 6, "blue", True), (8, 12, "amber", True),
            (1, 5, "blue", False), (9, 13, "amber", False),
            (2.5, 6.5, "blue", False),
            (4, 9, "blue", False), (4, 8, 17, False),
        ):
            data = f'{{low: {low}, high: {high}, label: {json.dumps(label)}}}'
            probe = data if selection else "candidate: #Item & " + data
            (output / "probe.velnora").write_text(probe, encoding="utf-8")
            args = ["result.velnora", "probe.velnora"] + ([] if selection else ["-e", "candidate"])
            if accepted:
                assert export_package_values(output, *args) == [
                    {"low": low, "high": high, "label": label},
                ]
            else:
                assert_package_rejected(run_package_cli(output, "export", *args))
    (root / "conflict.velnora").write_text('package config\nitem: low: 99\n', encoding="utf-8")
    assert_package_rejected(run_package_cli(root, "def", "schema.velnora", "data.velnora", "conflict.velnora"))


def test_inline_imports_retains_self_contained_schema(tmp_path, f17_syntax):
    user_import = "inline.test/main/catalog"
    root = write_package_files(tmp_path / "module", {
        "velnora.mod/module.velnora": 'module: "inline.test/main"\nlanguage: version: "v0.18.0"',
        "catalog/schema.velnora": '''package catalog
import "strings"
#Record: {
 amount: int & >=4 & <=12
 twice: amount * 2
 code: strings.MinRunes(3)
}
''',
        "main.velnora": '''package main
import "inline.test/main/catalog"
schema: catalog.#Record
item: schema & {amount: 5, code: "alpha"}
''',
    })
    assert export_package_values(root, "main.velnora", "-e", "item") == [
        {"amount": 5, "twice": 10, "code": "alpha"},
    ]
    expanded = conversion_success(run_package_cli(root, "def", "--inline-imports", "main.velnora")).decode()
    assert user_import not in read_transform_syntax(f17_syntax, expanded)["imports"]
    # This directory is outside the module, and the supplied package is gone.
    shutil.rmtree(root / "catalog")
    standalone = write_package_files(tmp_path / "standalone", {"result.velnora": expanded})
    assert export_package_values(standalone, "result.velnora", "-e", "item") == [
        {"amount": 5, "twice": 10, "code": "alpha"},
    ]
    for amount, twice, code, accepted in (
        (4, 8, "oak", True), (12, 24, "maple", True),
        (3, 6, "oak", False), (13, 26, "maple", False),
        (6.5, 13, "oak", False),
        (6, 13, "oak", False), (6, 12, "ab", False),
    ):
        (standalone / "probe.velnora").write_text(
            'candidate: schema & ' + json.dumps({"amount": amount, "twice": twice, "code": code}),
            encoding="utf-8",
        )
        args = ("result.velnora", "probe.velnora", "-e", "candidate")
        if accepted:
            assert export_package_values(standalone, *args) == [
                {"amount": amount, "twice": twice, "code": code},
            ]
        else:
            assert_package_rejected(run_package_cli(standalone, "export", *args))


def test_trim_removes_implied_fields_and_preserves_contributions(tmp_path, f17_syntax):
    source = '''#Settings: {mode: "safe", keep: int}
settings: #Settings
settings: {mode: "safe", keep: 19}
devices: [string]: {fixed: 7, level: int & >=0 & <=10}
devices: lamp: {fixed: 7, level: 6, note: "desk"}
'''
    root = write_package_files(tmp_path, {"data.velnora": source})
    expected = {"settings": {"mode": "safe", "keep": 19},
                "devices": {"lamp": {"fixed": 7, "level": 6, "note": "desk"}}}
    assert export_package_values(root, "data.velnora") == [expected]
    before = read_transform_syntax(f17_syntax, source)["fields"]
    removed = [["settings", "mode"], ["devices", "lamp", "fixed"]]
    for path in removed:
        assert path in before, before
    conversion_success(run_package_cli(root, "trim", "data.velnora"))
    trimmed = (root / "data.velnora").read_text(encoding="utf-8")
    after = read_transform_syntax(f17_syntax, trimmed)["fields"]
    for path in removed:
        assert path not in after, after
    for path in (["settings", "keep"], ["devices", "lamp", "level"], ["devices", "lamp", "note"]):
        assert path in after, after
    assert export_package_values(root, "data.velnora") == [expected]
    # Remaining constraints must still reject incompatible contributions.
    for probe in ('settings: mode: "unsafe"', 'devices: lamp: level: 11'):
        (root / "probe.velnora").write_text(probe, encoding="utf-8")
        assert_package_rejected(run_package_cli(root, "export", "data.velnora", "probe.velnora"))


def test_trim_outputs_simulation_and_failures(tmp_path, f17_syntax):
    source = '''units: [string]: {fixed: 23, count: int}
units: first: {fixed: 23, count: 5}
'''
    expected = {"units": {"first": {"fixed": 23, "count": 5}}}
    # Identical initial states: only the simulation option differs.
    for simulation in (False, True):
        root = write_package_files(tmp_path / ("simulation" if simulation else "write"), {
            "data.velnora": source,
        })
        assert export_package_values(root, "data.velnora") == [expected]
        args = ("-n",) if simulation else ()
        conversion_success(run_package_cli(root, "trim", *args, "data.velnora"))
        current = (root / "data.velnora").read_text(encoding="utf-8")
        if simulation:
            assert current == source
            # The original exposes no proposed-removal carrier; see ledger.
        else:
            fields = read_transform_syntax(f17_syntax, current)["fields"]
            assert ["units", "first", "fixed"] not in fields, fields
            assert ["units", "first", "count"] in fields, fields
        assert export_package_values(root, "data.velnora") == [expected]
    direct = conversion_success(run_process(
        [candidate_cli(), "trim", "-"], cwd=tmp_path, stdin=source,
    )).decode()
    fields = read_transform_syntax(f17_syntax, direct)["fields"]
    assert ["units", "first", "fixed"] not in fields, fields
    assert ["units", "first", "count"] in fields, fields
    direct_root = write_package_files(tmp_path / "direct", {"result.velnora": direct})
    assert export_package_values(direct_root, "result.velnora") == [expected]
    for name, bad_source in (
        ("syntax", "units: {"),
        ("loading", 'package p\nimport missing "missing.test/package"\nvalue: missing.value'),
        ("conflict", source + '\nunits: first: fixed: 24\n'),
    ):
        directory = write_package_files(tmp_path / name, {"bad.velnora": bad_source})
        assert_package_rejected(run_package_cli(directory, "trim", "bad.velnora"))
    # The harness runs as an unprivileged user, so this is a real write error.
    locked = write_package_files(tmp_path / "locked", {"data.velnora": source})
    target = locked / "data.velnora"
    target.chmod(0o444)
    locked.chmod(0o555)
    try:
        assert_package_rejected(run_package_cli(locked, "trim", "data.velnora"))
        assert target.read_text(encoding="utf-8") == source
    finally:
        locked.chmod(0o755)
        target.chmod(0o644)
