# feature: F10
"""Editor observations for flow reachability, using the shared LSP transport."""
from pathlib import Path
from _helpers import LspClient, file_uri, project, write_json


def flow_editor_diagnostics(source, settings):
    with project({'main.py': source}) as root:
        write_json(root / 'velnoraconfig.json', {'pythonVersion': '3.13', **settings})
        uri = file_uri(root / 'main.py')
        with LspClient(['node', str(Path.cwd() / 'packages/velnora/langserver.index.js'), '--stdio'],
                       configuration=lambda params: [{} for _ in params['items']], timeout=45) as client:
            client.initialize({
                'processId': None, 'rootUri': file_uri(root),
                'workspaceFolders': [{'uri': file_uri(root), 'name': 'flow'}],
                'capabilities': {'textDocument': {'publishDiagnostics': {
                    'versionSupport': True, 'tagSupport': {'valueSet': [1, 2]}}}},
            })
            client.open_document(uri, source)
            publication = client.diagnostics(uri, predicate=lambda p: p.get('version') == 1)
            assert publication['uri'] == uri, publication
            client.shutdown()
            return publication['diagnostics']
