# feature: F18
import json
import re

from F06_helpers import assert_package_rejected, run_package_cli, write_package_files
from F07_helpers import module_metadata


def _module(root, source, version="v0.17.0", extra=None):
    files = {"velnora.mod/module.velnora": 'module: "example.test"\nlanguage: version: "' + version + '"\n',
             "main.velnora": source}
    files.update(extra or {})
    return write_package_files(root, files)


def _run(root, *args):
    return run_package_cli(root, *args)


def _ok(result):
    assert result.returncode == 0, result.stderr.decode()


def _fail(result):
    assert_package_rejected(result)


def _version(root):
    return module_metadata(root, None)["language"]["version"]


def _set_version(root, version):
    write_package_files(root, {
        "velnora.mod/module.velnora": 'module: "example.test"\nlanguage: version: "' + version + '"\n'})


def _rejected_export(root, *args):
    _fail(_run(root, "export", *args))


def _export(root, *args):
    result = _run(root, "export", *args)
    _ok(result)
    return json.loads(result.stdout)


def test_list_migration(tmp_path):
    source = """package p

import "list"

base: 2
extra: [7]
out: [1, base] + 2 * [3]
tail: extra + [4]
head: [5] + extra
rep: [6] * 2
viaCall: list.Concat([[8], [9]]) + extra
nested: {base: 3, v: [base] + [base + 1]}
"""
    root = _module(tmp_path / "main", source, extra={"second.velnora": "package p\nmore: 2 * [3, 4]\n",
                                                      "sub/s.velnora": "package sub\nv: [4] + [5]\n"})
    _ok(_run(root, "fix"))
    assert _export(root, ".") == {"base": 2, "extra": [7], "out": [1, 2, 3, 3], "tail": [7, 4], "head": [5, 7],
                                  "rep": [6, 6], "viaCall": [8, 9, 7], "nested": {"base": 3, "v": [3, 4]},
                                  "more": [3, 4, 3, 4]}
    assert _export(root, "./sub") == {"v": [4, 5]}
    # The rewrite is in the source: no list operand keeps its legacy operator.
    for name in ("main.velnora", "second.velnora", "sub/s.velnora"):
        # Ignore comments and literal contents: they are not expressions.
        code = re.sub(
            r"(?s)//[^\n]*|/\*.*?\*/|\#*(?:\"{3}.*?\"{3}|'{3}.*?'{3}|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*')\#*",
            " ", (root / name).read_text())
        assert not re.search(r"\]\s*[+*]|[+*]\s*\[", code), name
    assert _version(root) == "v0.17.0"
    # The added declaration must not capture or disturb a same-named field.
    shadow = _module(tmp_path / "shadow", 'package p\nlist: "shadow"\nitems: [1] + [2]\n'
                                          'names: {list: "inner", out: 2 * ["a"]}\n')
    _ok(_run(shadow, "fix"))
    assert _export(shadow, ".") == {"list": "shadow", "items": [1, 2], "names": {"list": "inner", "out": ["a", "a"]}}


def test_alias_opening_and_review(tmp_path):
    source = """package p
#A: a: int
#B: {#A, b: string}
X=value: {n: X.m, m: int}
value: m: 4
out: #B & {a: 1, b: "ok"}
"""
    root = _module(tmp_path / "main", source, "v0.14.0")
    _ok(_run(root, "mod", "upgrade", "v0.18.0"))
    assert _version(root) == "v0.18.0"
    assert _export(root, ".") == {"value": {"n": 4, "m": 4}, "out": {"a": 1, "b": "ok"}}
    # The opened definition still closes other fields and keeps its constraints;
    # the alias still names the field, including what refines it later.
    for probe in ('bad: #B & {a: 1, b: "ok", c: 1}', 'bad: #B & {a: "x", b: "ok"}', 'value: m: "x"'):
        (root / "probe.velnora").write_text("package p\n" + probe + "\n")
        _rejected_export(root, ".")
    (root / "probe.velnora").write_text('package p\nvalue: m: 4\ngood: #B & {a: 2, b: "y"}\n')
    assert _export(root, ".")["good"] == {"a": 2, "b": "y"}
    review = tmp_path / "review"
    _module(review, 'package p\nY=val: {n: Y.m, m: 4}\n', extra={"needs_review.velnora": """package p
#Base: name: string
app: X={#Base, mode: *"c" | string, if X.mode == "a" {extra: string}}
"""})
    result = _run(review, "mod", "upgrade", "v0.18.0")
    _ok(result)
    assert b"needs_review.velnora" in result.stderr
    # Identifying the affected source means not naming the file that needed no review.
    assert b"main.velnora" not in result.stderr, result.stderr
    assert _version(review) == "v0.18.0"
    assert _export(review, "main.velnora") == {"val": {"n": 4, "m": 4}}


def test_upgrade_failure_policies(tmp_path):
    source = 'package p\nX=a: {b: X.c, c: 1}\n'
    other = 'package other\nY=d: {e: Y.f, f: 2}\n'
    for policy in ("default", "partial", "force"):
        root = _module(tmp_path / policy, source, extra={"other/o.velnora": other})
        outside = tmp_path / (policy + ".velnora")
        outside.write_text(source)
        (root / "external.velnora").symlink_to(outside)
        if policy == "default":
            result = _run(root, "mod", "upgrade", "v0.18.0")
        elif policy == "partial":
            result = _run(root, "fix", "-f", "--exp=aliasv2,explicitopen")
        else:
            result = _run(root, "mod", "upgrade", "--force", "v0.18.0")
        _fail(result)
        assert b"external.velnora" in result.stderr
        assert b"other/o.velnora" not in result.stderr, result.stderr
        assert outside.read_text() == source
        assert _version(root) == ("v0.18.0" if policy == "force" else "v0.17.0")
        if policy == "default":
            for name, text in (("main.velnora", source), ("other/o.velnora", other)):
                assert (root / name).read_text() == text
        else:
            # Every convertible file really reached the target form, not only the first.
            _set_version(root, "v0.18.0")
            assert _export(root, "main.velnora") == {"a": {"b": 1, "c": 1}}
            assert _export(root, "other/o.velnora") == {"d": {"e": 2, "f": 2}}
    for target in ("v0.16.0", "v99.0.0", "not-a-version"):
        root = _module(tmp_path / target, source)
        _fail(_run(root, "mod", "upgrade", target))
        assert (root / "main.velnora").read_text() == source
        assert _version(root) == "v0.17.0"
    # A newer target that is not the latest is recorded as requested.
    root = _module(tmp_path / "intermediate", source, "v0.14.0")
    _ok(_run(root, "mod", "upgrade", "v0.16.0"))
    assert _version(root) == "v0.16.0"
    assert _export(root, ".") == {"a": {"b": 1, "c": 1}}


def test_module_scope_and_loading(tmp_path):
    source = 'package p\nX=a: {b: X.c, c: 1}\n'
    missing = 'package missing\nimport "example.test/lib"\nX=a: {b: X.c, c: lib.v}\n'
    broken = '{{ define "main" }}<p>{{ .Title }}</p>{{ end }}\n'
    nested_module = 'module: "nested.test"\nlanguage: version: "v0.17.0"\n'
    root = _module(tmp_path / "default", source, extra={
        "missing/m.velnora": missing, "broken/b.velnora": broken,
        "nested/velnora.mod/module.velnora": nested_module,
        "nested/n.velnora": source,
    })
    result = _run(root, "mod", "upgrade", "v0.18.0")
    _ok(result)
    assert b"broken/b.velnora" in result.stderr
    assert _version(root) == "v0.18.0"
    assert (root / "broken/b.velnora").read_text() == broken
    assert (root / "nested/n.velnora").read_text() == source
    assert (root / "nested/velnora.mod/module.velnora").read_text() == nested_module
    assert _export(root, ".") == {"a": {"b": 1, "c": 1}}
    # The file with the unresolved import was converted, not merely touched: it
    # evaluates at the target version once its import becomes available.
    write_package_files(root, {"lib/l.velnora": "package lib\nv: 7\n"})
    assert _export(root, "./missing") == {"a": {"b": 7, "c": 7}}
    # A target may be inside this directory tree yet belong to a different
    # module. Its source and version must survive a refused parent upgrade.
    linked = _module(tmp_path / "nested-link", source, extra={
        "nested/velnora.mod/module.velnora": nested_module,
        "nested/n.velnora": source,
    })
    assert _export(linked, "main.velnora") == {"a": {"b": 1, "c": 1}}
    (linked / "through.velnora").symlink_to(linked / "nested/n.velnora")
    snapshot = {name: (linked / name).read_bytes() for name in (
        "main.velnora", "velnora.mod/module.velnora", "nested/n.velnora",
        "nested/velnora.mod/module.velnora",
    )}
    _fail(_run(linked, "mod", "upgrade", "v0.18.0"))
    assert {name: (linked / name).read_bytes() for name in snapshot} == snapshot
    assert _version(linked) == "v0.17.0"
    selected = _module(tmp_path / "selected", source, extra={
        "missing/m.velnora": missing.replace("example.test/lib", "example.test/absent"),
        "ok/o.velnora": "package ok\n" + source.split("\n", 1)[1], "other/o.velnora": "package other\n" + source.split("\n", 1)[1]})
    before = (selected / "missing/m.velnora").read_text()
    _fail(_run(selected, "fix", "--exp=aliasv2", "./missing"))
    assert (selected / "missing/m.velnora").read_text() == before
    # Selection is what limits the rewrite: the named package converts and its sibling stays.
    _ok(_run(selected, "fix", "--exp=aliasv2", "./ok"))
    assert (selected / "other/o.velnora").read_text() == "package other\n" + source.split("\n", 1)[1]
    _set_version(selected, "v0.18.0")
    # Files are named directly: the unselected legacy files would stop package loading.
    assert _export(selected, "ok/o.velnora") == {"a": {"b": 1, "c": 1}}
    _rejected_export(selected, "other/o.velnora")


def test_fix_experiments_and_version(tmp_path):
    for name, source, experiment, expected in (
        ("alias", 'package p\nX=a: {b: X.c, c: 1}\n', "aliasv2", {"a": {"b": 1, "c": 1}}),
        ("open", 'package p\n#A: a: int\n#B: {#A, b: string}\nout: #B & {a: 1, b: "ok"}\n', "explicitopen",
         {"out": {"a": 1, "b": "ok"}}),
    ):
        # The legacy source is refused at the newer version, so evaluating there
        # afterwards shows the migration happened; a cosmetic edit would stay refused.
        unconverted = _module(tmp_path / (name + "-unconverted"), source, "v0.18.0")
        _rejected_export(unconverted, ".")
        for version in ("v0.15.0", "v0.17.0"):
            root = _module(tmp_path / (name + version), source, version)
            _ok(_run(root, "fix", "--exp=" + experiment))
            assert _version(root) == version
            assert _export(root, ".") == expected
            _set_version(root, "v0.18.0")
            assert _export(root, ".") == expected
    for version, experiment in (("v0.14.0", "explicitopen"), ("v0.17.0", "unknown"),
                                ("v0.17.0", "aliasv2,unknown"), ("v0.18.0", "aliasv2")):
        source = 'package p\nout: [1] + [2]\n'
        case = _module(tmp_path / (version + experiment), source, version)
        _fail(_run(case, "fix", "--exp=" + experiment))
        assert _version(case) == version
        assert (case / "main.velnora").read_text() == source
