# feature: F20
import json
import subprocess
import tempfile

import pytest
import time

from _helpers import candidate_cli, run_process, stop_process
from F02_helpers import build_constraint_driver, inspect_constraints
from F06_helpers import write_package_files
from F20_helpers import (EditorSession, apply_workspace_edits, build_structure_reader,
                         explicit_struct_paths, hover_parts, source_tokens)


@pytest.fixture(scope="module")
def f20_values(tmp_path_factory):
    return build_constraint_driver(tmp_path_factory.mktemp("f20-values") / "driver")


@pytest.fixture(scope="module")
def f20_syntax(tmp_path_factory):
    return build_structure_reader(tmp_path_factory.mktemp("f20-syntax") / "reader")


def test_live_diagnostics(tmp_path):
    for module in (False, True):
        root = tmp_path / ("module" if module else "standalone")
        root.mkdir()
        files = {"doc.velnora": "hello world\n"}
        if module:
            files["velnora.mod/module.velnora"] = 'module: "example.org/test"\nlanguage: version: "v0.11.0"\n'
        write_package_files(root, files)
        uri = (root / "doc.velnora").as_uri()
        session = EditorSession(root)
        try:
            session.notify("textDocument/didOpen", {"textDocument": {"uri": uri, "languageId": "velnora", "version": 1, "text": "hello world\n"}})
            first = session.diagnostics(uri)
            assert first["diagnostics"]
            assert any(d["range"]["start"]["line"] == 0 for d in first["diagnostics"])
            if "version" in first:
                assert first["version"] == 1
            session.notify("textDocument/didChange", {"textDocument": {"uri": uri, "version": 2}, "contentChanges": [{"text": "hello\n"}]})
            fixed = session.diagnostics(uri)
            assert fixed["diagnostics"] == []
            if "version" in fixed:
                assert fixed["version"] == 2
            session.notify("textDocument/didChange", {"textDocument": {"uri": uri, "version": 3}, "contentChanges": [{"text": "hello\nsecond broken\n"}]})
            last = session.diagnostics(uri)
            assert last["diagnostics"]
            assert any(d["range"]["start"]["line"] == 1 for d in last["diagnostics"])
            if "version" in last:
                assert last["version"] == 3
        finally:
            session.close()


def test_shared_sessions(tmp_path):
    source = tmp_path / "doc.velnora"
    source.write_text("field: 1\n")
    uri = source.as_uri()
    socket = tmp_path / "service.sock"
    address = "unix;" + str(socket)
    errors = tempfile.TemporaryFile()
    daemon = subprocess.Popen([candidate_cli(), "lsp", "--listen", address],
                              cwd=tmp_path, stdout=subprocess.DEVNULL, stderr=errors,
                              start_new_session=True)
    sessions = []
    try:
        deadline = time.monotonic() + 15
        while not socket.exists():
            assert daemon.poll() is None, "language server exited before creating its socket"
            assert time.monotonic() < deadline, "language server did not create its socket"
            time.sleep(0.02)
        for _ in range(2):
            sessions.append(EditorSession(tmp_path, ("--remote", address)))
        sessions.append(EditorSession(tmp_path))
        for session in sessions:
            session.notify("textDocument/didOpen", {"textDocument": {"uri": uri, "languageId": "velnora", "version": 1, "text": "field broken\n"}})
            assert session.diagnostics(uri)["diagnostics"]
        sessions[0].notify("textDocument/didChange", {"textDocument": {"uri": uri, "version": 2}, "contentChanges": [{"text": "field: 1\n"}]})
        assert sessions[0].diagnostics(uri)["diagnostics"] == []
        sessions[1].notify("textDocument/didChange", {"textDocument": {"uri": uri, "version": 2}, "contentChanges": [{"text": "other broken\n"}]})
        assert sessions[1].diagnostics(uri)["diagnostics"]
        sessions[1].notify("textDocument/didChange", {"textDocument": {"uri": uri, "version": 3}, "contentChanges": [{"text": "other: 2\n"}]})
        assert sessions[1].diagnostics(uri)["diagnostics"] == []
        sessions[2].notify("textDocument/didChange", {"textDocument": {"uri": uri, "version": 2}, "contentChanges": [{"text": "direct: 3\n"}]})
        assert sessions[2].diagnostics(uri)["diagnostics"] == []
        params = {"textDocument": {"uri": uri}}
        assert {symbol["name"] for symbol in sessions[0].request("textDocument/documentSymbol", params)} == {"field"}
        assert {symbol["name"] for symbol in sessions[1].request("textDocument/documentSymbol", params)} == {"other"}
        assert {symbol["name"] for symbol in sessions[2].request("textDocument/documentSymbol", params)} == {"direct"}
    finally:
        for session in sessions:
            session.close()
        stop_process(daemon)
        errors.close()
    missing = "unix;" + str(tmp_path / "missing.sock")
    failed = run_process([candidate_cli(), "lsp", "--remote", missing], cwd=tmp_path, stdin=b"", timeout=15)
    assert failed.returncode != 0
    assert failed.stderr


def test_semantic_rename(tmp_path):
    files = {
        "velnora.mod/module.velnora": 'module: "example.org/test"\nlanguage: version: "v0.14.0"\n',
        "a/a.velnora": "package a\nvalue: 3\nlocal: value\n",
        "c/c.velnora": 'package c\nimport "example.org/test/a"\ncopy: a.value\n',
        "b/b.velnora": 'package b\nimport alias "example.org/test/a"\nresult: ["é😀", alias.value]\nunrelated: {value: 9, copy: value}\n',
    }
    write_package_files(tmp_path, files)
    sources = {(tmp_path / name).as_uri(): text for name, text in files.items() if name.endswith(".velnora")}
    uri = (tmp_path / "b/b.velnora").as_uri()
    session = EditorSession(tmp_path)
    try:
        session.notify("textDocument/didOpen", {"textDocument": {"uri": uri, "languageId": "velnora", "version": 1, "text": files["b/b.velnora"]}})
        # Use editor UTF-16 units: the prefix contains both a multibyte
        # BMP character and a supplementary character (two UTF-16 units).
        line = files["b/b.velnora"].splitlines()[2]
        prefix = line[:line.index("alias.value") + len("alias.")]
        column = len(prefix.encode("utf-16-le")) // 2
        params = {"textDocument": {"uri": uri}, "position": {"line": 2, "character": column + 1}}
        prepared = session.request("textDocument/prepareRename", params)
        assert prepared is not None
        span = prepared.get("range", prepared)
        assert span["start"] == {"line": 2, "character": column}
        assert span["end"] == {"line": 2, "character": column + len("value")}
        edit = session.request("textDocument/rename", {**params, "newName": "amount"})
        result = apply_workspace_edits(edit, sources)
        assert source_tokens(result[(tmp_path / "a/a.velnora").as_uri()]) == source_tokens("package a\namount: 3\nlocal: amount\n")
        assert source_tokens(result[(tmp_path / "c/c.velnora").as_uri()]) == source_tokens('package c\nimport "example.org/test/a"\ncopy: a.amount\n')
        assert source_tokens(result[uri]) == source_tokens('package b\nimport alias "example.org/test/a"\nresult: ["é😀", alias.amount]\nunrelated: {value: 9, copy: value}\n')
        alias_position = {"textDocument": {"uri": uri}, "position": {"line": 1, "character": 9}}
        alias_prepared = session.request("textDocument/prepareRename", alias_position)
        assert alias_prepared is not None
        alias_span = alias_prepared.get("range", alias_prepared)
        assert alias_span == {"start": {"line": 1, "character": 7},
                              "end": {"line": 1, "character": 12}}
        alias_edit = session.request("textDocument/rename", {**alias_position, "newName": "dependency"})
        renamed = apply_workspace_edits(alias_edit, sources)
        assert source_tokens(renamed[(tmp_path / "a/a.velnora").as_uri()]) == source_tokens(files["a/a.velnora"])
        assert source_tokens(renamed[(tmp_path / "c/c.velnora").as_uri()]) == source_tokens(files["c/c.velnora"])
        assert source_tokens(renamed[uri]) == source_tokens('package b\nimport dependency "example.org/test/a"\nresult: ["é😀", dependency.value]\nunrelated: {value: 9, copy: value}\n')
        invalid = {"textDocument": {"uri": uri}, "position": {"line": 2, "character": 0}}
        # A numeric literal is not a declaration or reference.
        invalid["position"] = {"line": 3, "character": 19}
        assert session.request("textDocument/prepareRename", invalid) is None
    finally:
        session.close()


def test_definition_and_references(tmp_path, f20_values):
    files = {
        "velnora.mod/module.velnora": 'module: "example.org/test"\nlanguage: version: "v0.14.0"\n',
        "a/a.velnora": "package a\n// Capacity controls the permitted count.\nvalue: int & >=2\nlocal: value\n",
        "b/b.velnora": 'package b\nimport alias "example.org/test/a"\nresult: alias.value\nunresolved: alias.absent\n',
        "a/extra.velnora": "package a\nvalue: <=8\n",
        "c/c.velnora": 'package c\nimport "example.org/test/a"\ncopy: a.value\n',
        "nested/velnora.mod/module.velnora": 'module: "example.org/nested"\nlanguage: version: "v0.14.0"\n',
        "nested/a.velnora": 'package nested\nimport "example.org/test/a"\ncopy: a.value\n' ,
    }
    write_package_files(tmp_path, files)
    a = (tmp_path / "a/a.velnora").as_uri()
    b = (tmp_path / "b/b.velnora").as_uri()
    extra = (tmp_path / "a/extra.velnora").as_uri()
    c = (tmp_path / "c/c.velnora").as_uri()
    session = EditorSession(tmp_path)
    try:
        session.notify("textDocument/didOpen", {"textDocument": {"uri": b, "languageId": "velnora", "version": 1, "text": files["b/b.velnora"]}})
        position = {"textDocument": {"uri": b}, "position": {"line": 2, "character": 15}}
        definitions = session.request("textDocument/definition", position)
        assert definitions
        targets = {(item.get("uri", item.get("targetUri")),
                    item.get("range", item.get("targetSelectionRange"))["start"]["line"],
                    item.get("range", item.get("targetSelectionRange"))["start"]["character"])
                   for item in definitions}
        assert targets == {(a, 2, 0), (extra, 1, 0)}
        sources = {(tmp_path / name).as_uri(): text for name, text in files.items()}
        declarations = {(a, 2, 0), (extra, 1, 0)}
        def check_spans(locations):
            for item in locations:
                uri = item.get("uri", item.get("targetUri"))
                span = item.get("range", item.get("targetSelectionRange"))
                line, column = span["start"]["line"], span["start"]["character"]
                end = (span["end"]["line"], span["end"]["character"])
                if (uri, line, column) in declarations:
                    width = len(sources[uri].splitlines()[line].encode("utf-16-le")) // 2
                    assert ((line, column + len("value")) <= end <= (line, width)
                            or end == (line + 1, 0)), item
                else:
                    assert end == (line, column + len("value")), item
        check_spans(definitions)
        references = session.request("textDocument/references", {**position, "context": {"includeDeclaration": True}})
        found = {(item["uri"], item["range"]["start"]["line"], item["range"]["start"]["character"]) for item in references}
        uses = {(a, 3, 7), (b, 2, 14), (c, 2, 8)}
        assert found == uses | {(a, 2, 0), (extra, 1, 0)}
        check_spans(references)
        references_only = session.request("textDocument/references", {**position, "context": {"includeDeclaration": False}})
        assert {(item["uri"], item["range"]["start"]["line"], item["range"]["start"]["character"])
                for item in references_only} == uses
        check_spans(references_only)
        imported = session.request("textDocument/definition", {"textDocument": {"uri": b}, "position": {"line": 1, "character": 9}})
        assert imported
        def points_to_package(item):
            uri = item.get("uri", item.get("targetUri"))
            if uri not in (a, extra):
                return False
            span = item.get("range", item.get("targetSelectionRange"))
            start = (span["start"]["line"], span["start"]["character"])
            end = (span["end"]["line"], span["end"]["character"])
            # Either actual package clause is a target; its name must be
            # enclosed and the span must remain inside that declaration.
            return (start in {(0, 0), (0, 8)} and
                    end in {(0, 9), (1, 0)})
        assert all(points_to_package(item) for item in imported), imported
        unresolved = {"textDocument": {"uri": b}, "position": {"line": 3, "character": 21}}
        assert session.request("textDocument/definition", unresolved) in (None, [])
        documentation, constraint = hover_parts(session.request("textDocument/hover", position))
        assert "Capacity controls the permitted count." in documentation
        for candidate in ("2", "5", "8"):
            observed = inspect_constraints(f20_values, constraint, candidate)
            assert observed["concrete"] is None, observed
        for candidate in ("1", "9", "2.5", '"five"'):
            assert inspect_constraints(f20_values, constraint, candidate)["concrete"] is not None
    finally:
        session.close()


def test_symbols_and_formatting(tmp_path, f20_values, f20_syntax):
    source = "outer:inner:42\nother:7\n"
    path = tmp_path / "doc.velnora"
    path.write_text(source)
    uri = path.as_uri()
    session = EditorSession(tmp_path, capabilities={"textDocument": {"codeAction": {"resolveSupport": {"properties": ["edit"]}}}})
    try:
        session.notify("textDocument/didOpen", {"textDocument": {"uri": uri, "languageId": "velnora", "version": 1, "text": source}})
        symbols = session.request("textDocument/documentSymbol", {"textDocument": {"uri": uri}})
        named = {item["name"]: item for item in symbols}
        assert {"outer", "other"} <= named.keys()
        for name, line in (("outer", 0), ("other", 1)):
            span = named[name]["range"]
            assert span["start"] == {"line": line, "character": 0}
            end = (span["end"]["line"], span["end"]["character"])
            # Enclose the full declaration; allow its trailing line break.
            assert end in {(line, len(source.splitlines()[line].encode("utf-16-le")) // 2), (line + 1, 0)}
        actions = session.request("textDocument/codeAction", {
            "textDocument": {"uri": uri},
            "range": {"start": {"line": 0, "character": 7}, "end": {"line": 0, "character": 7}},
            "context": {"diagnostics": []},
        })
        selected = [action for action in actions if action.get("kind") == "refactor.rewrite.convertToStruct"]
        assert selected, actions
        assert ["outer"] not in explicit_struct_paths(f20_syntax, source)
        expanded_with_braces = False
        for action in selected:
            if action.get("edit") is None:
                action = session.request("codeAction/resolve", action)
            expanded = apply_workspace_edits(action["edit"], {uri: source})[uri]
            expanded_with_braces |= ["outer"] in explicit_struct_paths(f20_syntax, expanded)
            observed = inspect_constraints(f20_values, expanded)
            assert observed["concrete"] is None, observed
            assert observed["value"] == {"outer": {"inner": 42}, "other": 7}
        assert expanded_with_braces
        edits = session.request("textDocument/formatting", {"textDocument": {"uri": uri}, "options": {"tabSize": 4, "insertSpaces": True}})
        formatted = apply_workspace_edits({"changes": {uri: edits or []}}, {uri: source})[uri]
        variant = "outer: inner: 42\nother: 7\n"
        variant_path = tmp_path / "variant.velnora"
        variant_path.write_text(variant)
        variant_uri = variant_path.as_uri()
        session.notify("textDocument/didOpen", {"textDocument": {"uri": variant_uri, "languageId": "velnora", "version": 1, "text": variant}})
        variant_edits = session.request("textDocument/formatting", {"textDocument": {"uri": variant_uri}, "options": {"tabSize": 4, "insertSpaces": True}})
        variant_formatted = apply_workspace_edits({"changes": {variant_uri: variant_edits or []}}, {variant_uri: variant})[variant_uri]
        assert formatted == variant_formatted
        path.write_text(formatted)
        result = run_process([candidate_cli(), "export", "--out", "json", str(path)], cwd=tmp_path)
        assert result.returncode == 0, result.stderr.decode()
        assert json.loads(result.stdout) == {"outer": {"inner": 42}, "other": 7}
        broken = "fresh:inner:42\nretained:7\nbroken: [1,\n"
        session.notify("textDocument/didChange", {"textDocument": {"uri": uri, "version": 2}, "contentChanges": [{"text": broken}]})
        remaining = session.request("textDocument/documentSymbol", {"textDocument": {"uri": uri}})
        assert remaining, "The current malformed source still has identifiable declarations"
        named = {item["name"]: item for item in remaining}
        assert {"fresh", "retained"} <= named.keys()
        for name, line in (("fresh", 0), ("retained", 1)):
            span = named[name]["range"]
            assert span["start"] == {"line": line, "character": 0}
            end = (span["end"]["line"], span["end"]["character"])
            assert end in {(line, len(broken.splitlines()[line].encode("utf-16-le")) // 2), (line + 1, 0)}
    finally:
        session.close()
