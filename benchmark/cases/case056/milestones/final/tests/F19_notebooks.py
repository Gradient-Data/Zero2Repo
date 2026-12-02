# feature: F19
"""Notebook behavior through public Type Server stdio interactions."""
from _helpers import project, file_uri, write_json, RpcError
from F18_helpers import direct_server, direct_type, class_payload
from F19_helpers import (notebook_open, notebook_change, notebook_structure,
                         notebook_close, notebook_diagnostics, notebook_server)


def test_ordered_cell_visibility():
    first = 'early = 37\nfuture\n'
    second = 'middle = early\nfuture = "later"\n'
    third = 'last = future\nnumber = early\n'
    with project({'velnoraconfig.json': '{"typeCheckingMode": "basic"}'}) as root, direct_server(root) as client:
        book = file_uri(root / 'ordered.ipynb')
        cells = [('vscode-notebook-cell:/ordered.ipynb#' + str(i), text)
                 for i, text in enumerate((first, second, third))]
        notebook_open(client, book, cells)
        for cell, text, marker, name in [
            (cells[0][0], first, 'early', 'int'),
            (cells[1][0], second, 'middle', 'int'),
            (cells[2][0], third, 'last', 'str'),
            (cells[2][0], third, 'number', 'int')]:
            class_payload(direct_type(client, cell, text, marker), name)
        unknown = direct_type(client, cells[0][0], first, 'future')
        assert (unknown['kind'], unknown['name']) == (0, 'unknown'), unknown
        notebook_diagnostics(client, cells[0][0], first, 'reportUndefinedVariable', ['future'])
        for cell, text in cells[1:]:
            notebook_diagnostics(client, cell, text, 'reportUndefinedVariable', [])


def test_notebook_cell_mutations():
    definition = 'shared = 19\n'
    use = 'result = shared\n'
    with project({'velnoraconfig.json': '{"typeCheckingMode": "basic"}'}) as root, direct_server(root) as client:
        book = file_uri(root / 'changes.ipynb')
        a, b, c, d = ['vscode-notebook-cell:/changes.ipynb#' + x for x in 'abcd']
        notebook_open(client, book, [(a, definition), (b, use)])
        class_payload(direct_type(client, b, use, 'result'), 'int')
        notebook_diagnostics(client, b, use, 'reportUndefinedVariable', [])
        cursor = len(client.notifications)
        notebook_change(client, book, 2, texts=[(a, 2, 'shared = "edited"\n')])
        class_payload(direct_type(client, b, use, 'result'), 'str')
        notebook_diagnostics(client, b, use, 'reportUndefinedVariable', [], after=cursor)
        cursor = len(client.notifications)
        notebook_change(client, book, 3, structure=notebook_structure(1, 0,
            added=[c], opened=[(c, 'shared = True\n')]))
        class_payload(direct_type(client, b, use, 'result'), 'bool')
        notebook_diagnostics(client, b, use, 'reportUndefinedVariable', [], after=cursor)
        cursor = len(client.notifications)
        notebook_change(client, book, 4, structure=notebook_structure(1, 1, closed=[c]))
        class_payload(direct_type(client, b, use, 'result'), 'str')
        notebook_diagnostics(client, b, use, 'reportUndefinedVariable', [], after=cursor)
        cursor = len(client.notifications)
        notebook_change(client, book, 5, structure=notebook_structure(0, 1,
            added=[d], opened=[(d, 'shared = b"replacement"\n')], closed=[a]))
        class_payload(direct_type(client, b, use, 'result'), 'bytes')
        notebook_diagnostics(client, b, use, 'reportUndefinedVariable', [], after=cursor)
        cursor = len(client.notifications)
        notebook_change(client, book, 6, structure=notebook_structure(0, 2, added=[b, d]))
        value = direct_type(client, b, use, 'result')
        assert (value.get('kind'), value.get('name')) == (0, 'unknown'), value
        notebook_diagnostics(client, b, use, 'reportUndefinedVariable', ['shared'], after=cursor)
        cursor = len(client.notifications)
        notebook_change(client, book, 7, structure=notebook_structure(0, 2, added=[d, b]))
        class_payload(direct_type(client, b, use, 'result'), 'bytes')
        notebook_diagnostics(client, b, use, 'reportUndefinedVariable', [], after=cursor)
        cursor = len(client.notifications)
        notebook_change(client, book, 8, structure=notebook_structure(0, 1, closed=[d]))
        value = direct_type(client, b, use, 'result')
        assert (value.get('kind'), value.get('name')) == (0, 'unknown'), value
        notebook_diagnostics(client, b, use, 'reportUndefinedVariable', ['shared'], after=cursor)


def test_close_releases_notebook_visibility():
    independent = 'control = True\n'
    definition = 'notebook_only = "unsaved"\n'
    use = 'result = notebook_only\n'
    with project({'control.py': independent}) as root, direct_server(root) as client:
        control = file_uri(root / 'control.py')
        client.open_document(control, independent)
        book = file_uri(root / 'unsaved.ipynb')
        a, b = ['vscode-notebook-cell:/unsaved.ipynb#' + x for x in 'ab']
        notebook_open(client, book, [(a, definition), (b, use)])
        class_payload(direct_type(client, b, use, 'result'), 'str')
        class_payload(direct_type(client, control, independent, 'control'), 'bool')
        notebook_close(client, book, [a, b])
        # These are new node queries in the same live server. No notebook open,
        # edit, or structure operation may intervene and rebuild the chain.
        for cell, source, marker in [(b, use, 'result'), (a, definition, 'notebook_only')]:
            try:
                value = direct_type(client, cell, source, marker)
            except RpcError as error:
                # A closed, unsaved document has no parseable source. The
                # reference reports a failed request on this path. All other
                # RPC and transport errors remain failures.
                assert error.code == -32603, error.response
                continue
            assert value is None or (value.get('kind') == 0 and value.get('name') == 'unknown'), value
        class_payload(direct_type(client, control, independent, 'control'), 'bool')


def test_registered_cells_use_nearest_workspace():
    source = '''import sys
from environment_marker import value
environment_result = value
if sys.version_info >= (3, 12):
    version_value = b"recent"
else:
    version_value = "older"
if sys.platform == "win32":
    platform_value = True
else:
    platform_value = 23
version_result = version_value
platform_result = platform_value
def needs_string(item: str) -> None:
    pass
needs_string(value)
'''
    files = {'environment_marker.py': 'value: int = 1\n',
             'inner/environment_marker.py': 'value: str = "nested"\n'}
    with project(files) as root:
        inner = root / 'inner'
        write_json(root / 'velnoraconfig.json', {'typeCheckingMode': 'basic',
                   'pythonVersion': '3.10', 'pythonPlatform': 'Linux'})
        write_json(inner / 'velnoraconfig.json', {'typeCheckingMode': 'basic',
                   'pythonVersion': '3.13', 'pythonPlatform': 'Windows'})
        with notebook_server([root, inner]) as client:
            for directory, label, env_type, version_type, platform_type in [
                (inner, 'inside', 'str', 'bytes', 'bool'),
                (root, 'outside', 'int', 'str', 'int')]:
                # Neither identifier's path locates its notebook. Association is
                # supplied by notebook registration, rather than by path spelling.
                cell = 'vscode-notebook-cell:/unrelated/opaque#' + label
                notebook_open(client, file_uri(directory / (label + '.ipynb')), [(cell, source)])
                for marker, expected in [('environment_result', env_type),
                                         ('version_result', version_type),
                                         ('platform_result', platform_type)]:
                    class_payload(direct_type(client, cell, source, marker), expected)
                notebook_diagnostics(client, cell, source, 'reportArgumentType',
                                     [('needs_string(value)', 'value')] if directory == root else [])
