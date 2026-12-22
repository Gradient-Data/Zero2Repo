# feature: F19
"""Notebook protocol input construction and cell diagnostic observations."""
from contextlib import contextmanager
from pathlib import Path
from _helpers import TypeServerClient, file_uri
from F18_helpers import type_node


def notebook_open(client, uri, cells):
    client.notify('notebookDocument/didOpen', {
        'notebookDocument': {'uri': uri, 'notebookType': 'jupyter-notebook', 'version': 1,
            'cells': [{'kind': 2, 'document': cell} for cell, text in cells]},
        'cellTextDocuments': [notebook_cell_item(cell, text) for cell, text in cells]})


def notebook_cell_item(uri, text, version=1):
    return {'uri': uri, 'languageId': 'python', 'version': version, 'text': text}


def notebook_change(client, uri, version, *, structure=None, texts=()):
    cells = {}
    if structure is not None:
        cells['structure'] = structure
    if texts:
        cells['textContent'] = [{'document': {'uri': cell, 'version': cell_version},
                                 'changes': [{'text': text}]} for cell, cell_version, text in texts]
    client.notify('notebookDocument/didChange', {
        'notebookDocument': {'uri': uri, 'version': version}, 'change': {'cells': cells}})


def notebook_structure(start, delete_count, *, added=(), opened=(), closed=()):
    return {'array': {'start': start, 'deleteCount': delete_count,
                      'cells': [{'kind': 2, 'document': uri} for uri in added]},
            'didOpen': [notebook_cell_item(uri, text) for uri, text in opened],
            'didClose': [{'uri': uri} for uri in closed]}


def notebook_close(client, uri, cells):
    client.notify('notebookDocument/didClose', {'notebookDocument': {'uri': uri},
        'cellTextDocuments': [{'uri': cell} for cell in cells]})


def notebook_diagnostics(client, uri, source, rule, markers, *, after=0):
    """Wait for the requested diagnostic state; never map a failed probe to absence.

    Cell analysis may publish intermediate states. A bounded transport deadline
    requires a publication for this URI locating every requested issue. Diagnostic
    extents may cover the offending token or its enclosing expression.
    """
    expected = [type_node(uri, source, marker[0], token=marker[1])['range']
                if isinstance(marker, tuple) else type_node(uri, source, marker)['range']
                for marker in markers]
    def locates(actual, target):
        point = lambda p: (p['line'], p['character'])
        return (actual['start']['line'] == target['start']['line'] and
                point(actual['start']) < point(target['end']) and
                point(target['start']) < point(actual['end']))
    def matches(params):
        relevant = [d for d in params['diagnostics'] if d.get('code') == rule]
        return (all(d['severity'] == 1 for d in relevant) and
                all(any(locates(d['range'], r) for d in relevant) for r in expected) and
                all(any(locates(d['range'], r) for r in expected) for d in relevant))
    result = client.diagnostics(uri, after=after, predicate=matches)
    assert result['uri'] == uri, result
    assert matches(result), result
    return result


@contextmanager
def notebook_server(roots):
    """Initialize a Type Server with multiple workspace folders."""
    with TypeServerClient(['node', str(Path.cwd() / 'packages/velnora-typeserver/velnora-typeserver.js'),
                           '--stdio'], configuration=lambda p: [{} for _ in p['items']],
                          timeout=45) as client:
        client.initialize({'processId': None, 'rootUri': file_uri(roots[0]),
            'workspaceFolders': [{'uri': file_uri(root), 'name': root.name} for root in roots],
            'capabilities': {'workspace': {'configuration': True, 'workspaceFolders': True}},
            'initializationOptions': {'disablePullDiagnostics': True}})
        yield client
