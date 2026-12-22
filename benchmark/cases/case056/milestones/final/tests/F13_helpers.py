# feature: F13
"""Navigation observations; RPC and transport failures are never empty answers."""
from contextlib import contextmanager
from pathlib import Path
from _helpers import LspClient, file_uri, source_position


@contextmanager
def navigation_server(root):
    # Declaration support selects the public source/stub navigation pair.
    with LspClient(['node', str(Path.cwd() / 'packages/velnora/langserver.index.js'), '--stdio'],
                   configuration=lambda p: [{} for _ in p['items']], timeout=40) as client:
        client.initialize({'processId': None, 'rootUri': file_uri(root),
            'workspaceFolders': [{'uri': file_uri(root), 'name': root.name}],
            'capabilities': {'workspace': {'configuration': True}, 'textDocument': {
                'declaration': {}, 'documentSymbol': {'hierarchicalDocumentSymbolSupport': True}}},
            'initializationOptions': {'disablePullDiagnostics': True}})
        yield client


def navigation_point(root, filename, text, marker, *, offset=0, occurrence=0):
    return file_uri(root / filename), source_position(text, marker, offset=offset, occurrence=occurrence)


def range_contains(span, point):
    pair = lambda p: (p['line'], p['character'])
    return pair(span['start']) <= pair(point) < pair(span['end'])


def navigation_locations(result):
    if result is None:
        return []
    entries = result if isinstance(result, list) else [result]
    locations = []
    for entry in entries:
        if 'targetUri' in entry:
            locations.append((entry['targetUri'], entry['targetSelectionRange']))
        else:
            locations.append((entry['uri'], entry['range']))
    return locations


def expect_navigation(result, expected, *, optional=()):
    actual = navigation_locations(result)
    # Cover all independently located destinations and reject unrelated extras;
    # ordering, duplicate results and enclosing declaration ranges are immaterial.
    def matches(uri, span, target_uri, point):
        # These fixtures have undecorated declarations and single-line names.
        # A destination may enclose the declaration, but must identify its line.
        return (uri == target_uri and span['start']['line'] == point['line']
                and range_contains(span, point))
    for uri, point in expected:
        assert any(matches(u, r, uri, point) for u, r in actual), (expected, result)
    for uri, span in actual:
        candidates = {(u, p['line'], p['character']) for u, p in [*expected, *optional]
                      if matches(uri, span, u, p)}
        assert candidates, (expected, result)


def open_navigation_files(client, root, files):
    for name, text in files.items():
        if name.endswith(('.py', '.pyi')):
            client.open_document(file_uri(root / name), text)
