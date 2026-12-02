# feature: F15
import ast
from collections import Counter
from _helpers import project, write_json
from F03_helpers import SITE, VENV
from F11_helpers import live_server, live_hover
from F15_helpers import ready_organization, organized_document, module_import_bindings


def test_resolved_groups_and_alphabetical_order():
    source = ('import z_local\nimport y_vendor\nimport sys\nimport b_local\n'
              'import a_vendor\nfrom pathlib import PurePath, Path\nimport os\n'
              'from c_local import zebra, alpha\n')
    files = {'main.py': source, 'b_local.py': '', 'z_local.py': '',
             'c_local.py': 'alpha = 1\nzebra = 2\n',
             SITE + '/a_vendor/__init__.py': '', SITE + '/y_vendor/__init__.py': ''}
    with project(files) as root:
        write_json(root / 'velnoraconfig.json', {**VENV, 'pythonVersion': '3.13'})
        with live_server([root]) as client:
            uri = ready_organization(client, root, 'main.py', source)
            output = organized_document(client, uri)
            assert module_import_bindings(output) == [
                ('import', 'os', None),
                ('from', 0, 'pathlib', 'Path', None),
                ('from', 0, 'pathlib', 'PurePath', None),
                ('import', 'sys', None),
                ('import', 'a_vendor', None), ('import', 'y_vendor', None),
                ('import', 'b_local', None),
                ('from', 0, 'c_local', 'alpha', None),
                ('from', 0, 'c_local', 'zebra', None),
                ('import', 'z_local', None)], output


def test_preservation_and_no_applicable_imports():
    tail = ('# Keep the body and its nested imports unchanged.\n'
            'answer = 42\n\ndef calculate():\n'
            '    import sys as nested_system\n    import os as nested_os\n'
            '    return answer, nested_system, nested_os\n')
    source = ('"""Module documentation."""\nimport sys as system\n'
              'from os.path import join as combine, basename as leaf\n'
              'import os as operating\n\n' + tail)
    no_imports = '"""No imports at module scope."""\n' + tail
    with project({'main.py': source, 'plain.py': no_imports}) as root, live_server([root]) as client:
        uri = ready_organization(client, root, 'main.py', source)
        output = organized_document(client, uri)
        assert Counter(module_import_bindings(output)) == Counter(module_import_bindings(source)), output
        assert module_import_bindings(output) == [
            ('import', 'os', 'operating'),
            ('from', 0, 'os.path', 'basename', 'leaf'),
            ('from', 0, 'os.path', 'join', 'combine'),
            ('import', 'sys', 'system')], output
        original_body = [n for n in ast.parse(source).body if not isinstance(n, (ast.Import, ast.ImportFrom))]
        actual_body = [n for n in ast.parse(output).body if not isinstance(n, (ast.Import, ast.ImportFrom))]
        assert [ast.dump(n) for n in actual_body] == [ast.dump(n) for n in original_body], output
        assert tail in output.replace('\r\n', '\n'), output
        plain_uri = ready_organization(client, root, 'plain.py', no_imports)
        assert organized_document(client, plain_uri, no_edits=True) == no_imports


def test_disable_organization_preserves_language_assistance():
    source = 'import sys\nimport os\n\nvalue = 37\ncopy = value\n'
    with project({'main.py': source}) as root:
        for disabled in (False, True):
            # Fresh servers see identical files and buffers; only the setting differs.
            with live_server([root], settings={'velnora': {'disableOrganizeImports': disabled}}) as client:
                uri = ready_organization(client, root, 'main.py', source)
                output = organized_document(client, uri, no_edits=disabled)
                if disabled:
                    assert output == source
                else:
                    assert module_import_bindings(output) == [('import', 'os', None), ('import', 'sys', None)], output
                live_hover(client, uri, source, 'value\n', '(variable) value: Literal[37]')
