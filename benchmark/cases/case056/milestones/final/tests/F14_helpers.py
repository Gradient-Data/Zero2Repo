# feature: F14
"""Observe rename results through LSP and apply them to client-owned documents."""
import ast
from _helpers import file_uri, source_position, apply_workspace_edit
from F11_helpers import live_diagnostics
from F13_helpers import open_navigation_files


def ready_rename_project(client, root, files):
    open_navigation_files(client, root, files)
    for name in files:
        if name.endswith(('.py', '.pyi')):
            live_diagnostics(client, file_uri(root / name), version=1)


def request_rename(client, root, filename, text, marker, new_name, *, offset=0):
    return client.at('textDocument/rename', file_uri(root / filename),
                     source_position(text, marker, offset=offset), extra={'newName': new_name})


def expect_renamed_documents(client, root, files, edit, expected):
    documents = {file_uri(root / name): text for name, text in files.items()
                 if name.endswith(('.py', '.pyi'))}
    actual = apply_workspace_edit(documents, edit, versions=client.versions)
    assert set(actual) == set(documents), edit
    for name, text in expected.items():
        result = actual[file_uri(root / name)]
        assert ast.dump(ast.parse(result)) == ast.dump(ast.parse(text)), (name, result, edit)
    return actual


def expect_no_rename(client, edit):
    # Null is an explicit successful no-result response, not a failed probe.
    if edit is not None:
        actual = apply_workspace_edit(client.documents, edit, versions=client.versions)
        assert actual == client.documents, edit
