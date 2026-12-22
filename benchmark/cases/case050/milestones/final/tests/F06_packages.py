# feature: F06
import datetime
import os
import platform
import pwd
import re
import socket
from decimal import Decimal

import pytest

from F06_helpers import (
    assert_loaded_packages, assert_package_rejected, build_package_driver,
    export_package_values, inspect_packages, run_package_cli, write_package_files,
)


@pytest.fixture(scope="module")
def f06_loader(tmp_path_factory):
    return build_package_driver(tmp_path_factory.mktemp("f06-driver") / "packages")


def test_package_assembly_and_imports(tmp_path, f06_loader):
    root = write_package_files(tmp_path / "module", {
        "velnora.mod/module.velnora": 'module: "assembly.test/main"\nlanguage: version: "v0.18.0"',
        "root.velnora": 'package app\nroot: 11\n_shared: 7\n',
        "sub/parent.velnora": 'package app\nparent: root + 3\n',
        "sub/leaf/one.velnora": '''package app
import data "assembly.test/main/library:catalog"
local: 5
answer: root + parent + local + data.amount + _shared
_hidden: "consumer"
''',
        "sub/leaf/two.velnora": 'package app\nsibling: local * 2\n',
        "library/lib.velnora": 'package catalog\n_hidden: "library"\namount: 23\n',
    })
    write_package_files(tmp_path, {"outside.velnora": 'package app\nroot: -999\n'})
    expected = {"root": 11, "parent": 14, "local": 5, "answer": 60, "sibling": 10}
    assert_loaded_packages(inspect_packages(f06_loader, root / "sub/leaf", "."), [expected])
    assert export_package_values(root, "./sub/leaf") == [expected]
    assert export_package_values(root, "assembly.test/main/library:catalog") == [{"amount": 23}]

    failures = {
        "missing": {'entry.velnora': 'package p\nimport "assembly.test/main/absent"\nx: absent.x'},
        "cycle": {
            'entry.velnora': 'package p\nimport "assembly.test/main/cycle/b"\nx: b.x',
            'b/b.velnora': 'package b\nimport "assembly.test/main/cycle"\nx: cycle.x',
        },
        "ambiguous": {'a.velnora': 'package first\nx: 1', 'b.velnora': 'package second\ny: 2'},
    }
    for name, files in failures.items():
        directory = write_package_files(root / name, files)
        observed = inspect_packages(f06_loader, directory, ".")
        assert observed and all(item["load_error"] is not None for item in observed), observed
        assert_package_rejected(run_package_cli(directory, "export", "."))
    # Import paths cannot expose a package's private hidden names.
    private = write_package_files(root / "private", {
        "p.velnora": 'package p\nimport "assembly.test/main/library:catalog"\nx: catalog._hidden',
    })
    observed = inspect_packages(f06_loader, private, ".")
    assert len(observed) == 1 and observed[0]["marshal_error"] is not None, observed
    assert_package_rejected(run_package_cli(private, "export", "."))


def test_discovery_files_patterns_and_workflow_tools(tmp_path):
    root = write_package_files(tmp_path, {
        "velnora.mod/module.velnora": 'module: "discovery.test/main"\nlanguage: version: "v0.18.0"',
        "one/base.velnora": 'package selected\nid: "one"\npayload: 21',
        "one/.extra.velnora": 'package selected\nhiddenDot: 31',
        "one/_extra.velnora": 'package selected\nhiddenUnderscore: 37',
        "one/base_test.velnora": 'package selected\ntestOnly: 41',
        "one/run_tool.velnora": '''package selected
import "tool/file"
toolOnly: 43
command: save: file.Create & {filename: "selected.out", contents: "value=\\(payload)"}
''',
        "two/base.velnora": 'package other\nid: "two"\npayload: 26',
        "two/run_tool.velnora": '''package other
import "tool/file"
command: save: file.Create & {filename: "other.out", contents: "other=\\(payload)"}
''',
        "_hidden/p.velnora": 'package hidden\nid: "underscore"',
        ".hidden/p.velnora": 'package hidden\nid: "dot"',
        "nested/velnora.mod/module.velnora": 'module: "nested.test/main"\nlanguage: version: "v0.18.0"',
        "nested/p.velnora": 'package nested\nid: "nested"',
    })
    assert export_package_values(root, "./one") == [{"id": "one", "payload": 21}]
    discovered = export_package_values(root, "./...")
    assert sorted(discovered, key=lambda value: value["id"]) == [
        {"id": "one", "payload": 21}, {"id": "two", "payload": 26},
    ]
    assert export_package_values(root / "one", "base.velnora", ".extra.velnora", "_extra.velnora") == [
        {"id": "one", "payload": 21, "hiddenDot": 31, "hiddenUnderscore": 37},
    ]
    result = run_package_cli(root, "cmd", "save", "./one")
    assert result.returncode == 0, result.stderr.decode()
    assert (root / "selected.out").read_text() == "value=21"
    assert not (root / "other.out").exists()
    result = run_package_cli(root, "cmd", "save", "./two")
    assert result.returncode == 0, result.stderr.decode()
    assert (root / "other.out").read_text() == "other=26"


def test_default_and_explicit_input_selection(tmp_path):
    root = write_package_files(tmp_path, {
        "velnora.mod/module.velnora": 'module: "selection.test/main"\nlanguage: version: "v0.18.0"',
        "single/a.velnora": 'package chosen\na: 4',
        "single/b.velnora": 'package chosen\nb: 9',
        "single/plain.velnora": 'anonymous: 18',
        "single/_hidden.velnora": 'package chosen\nextra: 25',
        "many/a.velnora": 'package first\na: 6',
        "many/b.velnora": 'package second\nb: 8',
        "none/plain.velnora": 'anonymous: 33',
    })
    assert export_package_values(root / "single") == [{"a": 4, "b": 9}]
    assert export_package_values(root / "single", "a.velnora", "plain.velnora") == [{"a": 4, "anonymous": 18}]
    assert export_package_values(root / "single", "_hidden.velnora", "a.velnora") == [{"a": 4, "extra": 25}]
    assert_package_rejected(run_package_cli(root / "many", "export"))
    assert export_package_values(root / "many", ".:first") == [{"a": 6}]
    assert export_package_values(root / "many", ".:second") == [{"b": 8}]
    assert_package_rejected(run_package_cli(root / "none", "export"))
    assert export_package_values(root / "none", "plain.velnora") == [{"anonymous": 33}]


def test_boolean_build_conditions(tmp_path, f06_loader):
    root = write_package_files(tmp_path, {
        "base.velnora": 'package conditions\nbase: 3',
        "enabled.velnora": '@if((alpha && !beta) || gamma)\npackage conditions\nselected: 17',
        "opposite.velnora": '@if(!alpha && beta)\npackage conditions\nalternate: 29',
        "ignore.velnora": '@ignore()\npackage conditions\nignored: 41',
    })
    for tags, expected in [
        ([], {"base": 3}),
        (["alpha"], {"base": 3, "selected": 17}),
        (["alpha", "beta"], {"base": 3}),
        (["beta"], {"base": 3, "alternate": 29}),
        (["beta", "gamma"], {"base": 3, "selected": 17, "alternate": 29}),
    ]:
        args = [part for tag in tags for part in ("-t", tag)]
        assert export_package_values(root, ".", *args) == [expected]
    write_package_files(root, {"bad.velnora": '@if(alpha &&)\npackage conditions\nbad: 5'})
    assert_package_rejected(run_package_cli(root, "export", "."))
    observed = inspect_packages(f06_loader, root, ".")
    assert len(observed) == 1 and observed[0]["load_error"] is not None, observed


def test_typed_and_shorthand_injection(tmp_path):
    write_package_files(tmp_path, {"tags.velnora": '''package injected
text: string @tag(text)
explicit: string @tag(explicit,type=string)
count: int & >=2 & <=9 @tag(count,type=int)
ratio: number @tag(ratio,type=number)
enabled: bool @tag(enabled,type=bool)
mode: "fast" | "safe" @tag(mode,short=fast|safe)
'''})
    values = ["text=007", "explicit=a=b", "count=7", "ratio=2.75", "enabled=true", "safe"]
    expected = {"text": "007", "explicit": "a=b", "count": 7,
                "ratio": Decimal("2.75"), "enabled": True, "mode": "safe"}
    for ordering in (values, list(reversed(values))):
        args = [part for tag in ordering for part in ("-t", tag)]
        data, = export_package_values(tmp_path, ".", *args)
        assert data == expected
        assert type(data["enabled"]) is bool and type(data["count"]) is int
    second = ["text=next", "explicit=word", "count=2", "ratio=-0.5", "enabled=false", "fast"]
    assert export_package_values(tmp_path, ".", *[part for tag in second for part in ("-t", tag)]) == [{
        "text": "next", "explicit": "word", "count": 2, "ratio": Decimal("-0.5"),
        "enabled": False, "mode": "fast",
    }]
    for old, new in [("count=7", "count=2.5"), ("ratio=2.75", "ratio=oops"),
                     ("enabled=true", "enabled=maybe"), ("count=7", "count=10"),
                     ("safe", "mode=unknown")]:
        bad = [new if tag == old else tag for tag in values]
        assert_package_rejected(run_package_cli(tmp_path, "export", ".", *[
            part for tag in bad for part in ("-t", tag)]))
    for unknown in ("unrecognized=value", "unrecognized"):
        assert_package_rejected(run_package_cli(tmp_path, "export", ".", *[
            part for tag in values + [unknown] for part in ("-t", tag)]))


def test_system_variable_injection_and_override(tmp_path):
    write_package_files(tmp_path, {"vars.velnora": '''package system
now: string @tag(clock,var=now)
os: string @tag(system,var=os)
arch: string @tag(machine,var=arch)
cwd: string @tag(directory,var=cwd)
username: string @tag(person,var=username)
hostname: string @tag(host,var=hostname)
random: int @tag(entropy,type=int,var=rand)
'''})
    assert_package_rejected(run_package_cli(tmp_path, "export", "."))
    before = datetime.datetime.now(datetime.timezone.utc)
    data, = export_package_values(tmp_path, ".", "-T")
    after = datetime.datetime.now(datetime.timezone.utc)
    # RFC 3339 is the public carrier for the injected time.
    assert re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt][0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:[Zz]|[+-][0-9]{2}:[0-9]{2})", data["now"]), data["now"]
    timestamp = datetime.datetime.fromisoformat(data["now"].replace("Z", "+00:00").replace("z", "+00:00"))
    # RFC 3339 permits timestamps with whole-second precision.
    assert before - datetime.timedelta(seconds=1) <= timestamp <= after + datetime.timedelta(seconds=1)
    assert data["os"] == platform.system().lower()
    # GOARCH describes the target architecture, independently supplied by Go.
    from _helpers import run_process
    architecture = run_process(["go", "env", "GOARCH"])
    assert architecture.returncode == 0, architecture.stderr
    assert data["arch"] == architecture.stdout.decode().strip()
    assert data["cwd"] == str(tmp_path.resolve())
    assert data["username"] == pwd.getpwuid(os.getuid()).pw_name
    assert data["hostname"] == socket.gethostname()
    # 129 samples including the first run. Every one of the 128 bits must be
    # broadly balanced. For independent uniform bits, Hoeffding plus a union
    # bound gives < 3e-9 false refusal probability across all bit positions.
    # This checks the high bits too, and rejects heavily biased generators.
    samples = [export_package_values(tmp_path, ".", "-T")[0]["random"] for _ in range(128)]
    samples.append(data["random"])
    assert all(type(sample) is int and 0 <= sample < 2**128 for sample in samples), samples
    assert len(set(samples)) == len(samples), samples
    assert max(samples) >= 2**120, samples
    for bit in range(128):
        ones = sum(sample >> bit & 1 for sample in samples)
        assert 24 <= ones <= 105, (bit, ones, samples)
    # Uniform 128-bit values also have independent bit positions: merely
    # duplicating a smaller random word can keep each bit balanced. Across
    # 129 samples, the union probability of any two bit columns being equal
    # or complementary is <= 2*C(128, 2)*2**-129 < 3e-35.
    columns = {tuple(sample >> bit & 1 for sample in samples) for bit in range(128)}
    assert len(columns) == 128, "random bit positions repeat the same sequence"
    assert all(tuple(1 - bit for bit in column) not in columns for column in columns), "random bit positions are complementary"
    # FP-06.06 requires uniform 128-bit draws. Pairwise bit checks alone
    # admit a 64-bit source expanded by linear combinations. Conditional on
    # the first draw, the 128 XOR differences are independent uniform rows.
    # Rank <=116 has a 12-dimensional orthogonal subspace: union bound over
    # <4*2**(12*116) subspaces gives probability <2**-142 for genuine draws.
    basis = {}
    for sample in samples[1:]:
        remainder = sample ^ samples[0]
        while remainder:
            pivot = remainder.bit_length() - 1
            if pivot not in basis:
                basis[pivot] = remainder
                break
            remainder ^= basis[pivot]
    assert len(basis) >= 117, (len(basis), samples)
    overrides = ["clock=2031-03-04T05:06:07Z", "system=custom-system", "machine=custom-arch",
                 "directory=elsewhere", "person=someone", "host=custom-host", "entropy=123"]
    assert export_package_values(tmp_path, ".", "-T", *[
        part for tag in overrides for part in ("-t", tag)]) == [{
            "now": "2031-03-04T05:06:07Z", "os": "custom-system", "arch": "custom-arch",
            "cwd": "elsewhere", "username": "someone", "hostname": "custom-host", "random": 123,
        }]


def test_language_version_precedence_and_validation(tmp_path):
    alias = '_alias: X={a: 13, b: X.a}\nout: _alias.b\n'
    loose = write_package_files(tmp_path / "loose", {
        "plain.velnora": alias,
        "marked.velnora": '@version(v0.17.0)\n' + alias,
    })
    assert export_package_values(loose, "plain.velnora", "--language-version", "v0.17.0") == [{"out": 13}]
    assert_package_rejected(run_package_cli(loose, "export", "plain.velnora", "--language-version", "v0.18.0"))
    assert export_package_values(loose, "marked.velnora", "--language-version", "v0.18.0") == [{"out": 13}]
    module = write_package_files(tmp_path / "module", {
        "velnora.mod/module.velnora": 'module: "versions.test/main"\nlanguage: version: "v0.17.0"',
        "p.velnora": 'package p\n' + alias,
    })
    assert export_package_values(module, ".", "--language-version", "v0.18.0") == [{"out": 13}]
    write_package_files(module, {"p.velnora": '@version(v0.17.0)\npackage p\n' + alias})
    assert_package_rejected(run_package_cli(module, "export", "."))
    write_package_files(module, {"p.velnora": 'package p\n' + alias,
                               "velnora.mod/module.velnora": 'module: "versions.test/main"\nlanguage: version: "v0.18.0"'})
    assert_package_rejected(run_package_cli(module, "export", ".", "--language-version", "v0.17.0"))
    write_package_files(module, {"p.velnora": 'package p\nout: 19'})
    for version in ("v0.8.0-alpha.0", "v0.8.0", "v0.12.0", "v0.18.0"):
        write_package_files(module, {"velnora.mod/module.velnora": f'module: "versions.test/main"\nlanguage: version: "{version}"'})
        assert export_package_values(module, ".") == [{"out": 19}]
    for version in ("v0.7.0", "v0.8.0-alpha", "v0.18.1", "v0.19.0", "v0.8", "0.8.0", "invalid"):
        write_package_files(module, {"velnora.mod/module.velnora": f'module: "versions.test/main"\nlanguage: version: "{version}"'})
        assert_package_rejected(run_package_cli(module, "export", "."))
