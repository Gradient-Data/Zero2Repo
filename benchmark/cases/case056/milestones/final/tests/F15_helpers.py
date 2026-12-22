# feature: F15
"""Organization observations through executeCommand and client-applied edits."""
import ast
from _helpers import apply_workspace_edit, file_uri
from F11_helpers import live_diagnostics


def ready_organization(client, root, filename, text):
    uri = file_uri(root / filename)
    client.open_document(uri, text)
    live_diagnostics(client, uri, version=1)
    return uri


def organized_document(client, uri, *, no_edits=False):
    # The server may also request application of the returned edit. Decline
    # that request: we inspect and apply the command result to our own copy.
    client.handlers.setdefault('workspace/applyEdit', lambda params: {'applied': False})
    result = client.execute_command('velnora.organizeimports', [uri])
    # The disabled command returns []; null is also a successful no-edit form.
    # Errors still propagate from the RPC helper, never masquerading as absence.
    if result is None or result == []:
        return client.documents[uri]
    if no_edits:
        assert all(not edits for edits in result.get('changes', {}).values()), result
        assert all('textDocument' in change and not change['edits']
                   for change in result.get('documentChanges', [])), result
    documents = apply_workspace_edit(client.documents, result, versions=client.versions)
    assert set(documents) == set(client.documents), result
    assert all(documents[key] == value for key, value in client.documents.items() if key != uri), result
    return documents[uri]


def module_import_bindings(text):
    """Flatten module imports without constraining wrapping or split statements."""
    bindings = []
    for node in ast.parse(text).body:
        if isinstance(node, ast.Import):
            bindings.extend(('import', alias.name, alias.asname) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            bindings.extend(('from', node.level, node.module, alias.name, alias.asname)
                            for alias in node.names)
    return bindings
