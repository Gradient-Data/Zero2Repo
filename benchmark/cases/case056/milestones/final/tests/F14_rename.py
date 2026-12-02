# feature: F14
from _helpers import project, file_uri, source_position, write_json
from F03_helpers import SITE, VENV
from F11_helpers import live_server, live_diagnostics
from F13_helpers import navigation_point, expect_navigation
from F14_helpers import (ready_rename_project, request_rename,
                         expect_renamed_documents, expect_no_rename)


def test_rename_declaration_updates_semantic_references():
    files = {
        'model.py': 'class Beacon:\n    def clone(self) -> "Beacon":\n        return Beacon()\n',
        'main.py': 'from model import Beacon\nitem: "Beacon" = Beacon()\n',
        'extra.py': 'import model\nother: "model.Beacon" = model.Beacon()\n',
        'unrelated.py': 'class Beacon: pass\nlocal = Beacon()\nlabel = "Beacon"\n',
    }
    expected = {
        'model.py': 'class Lantern:\n    def clone(self) -> "Lantern":\n        return Lantern()\n',
        'main.py': 'from model import Lantern\nitem: "Lantern" = Lantern()\n',
        'extra.py': 'import model\nother: "model.Lantern" = model.Lantern()\n',
        'unrelated.py': files['unrelated.py'],
    }
    with project(files) as root, live_server([root]) as client:
        ready_rename_project(client, root, {name: text for name, text in files.items() if name != 'extra.py'})
        edit = request_rename(client, root, 'model.py', files['model.py'], 'Beacon:', 'Lantern')
        expect_renamed_documents(client, root, files, edit, expected)


def test_rename_imported_reference_targets_project_declaration():
    files = {
        'factory.py': 'def assemble(value: int) -> int:\n    return value\n',
        'main.py': 'from factory import assemble\nresult = assemble(7)\n',
        'consumer.py': 'import factory\nresult = factory.assemble(8)\n',
        'other.py': 'def assemble(value: str) -> str:\n    return value\nresult = assemble("x")\n',
    }
    expected = {
        'factory.py': 'def construct(value: int) -> int:\n    return value\n',
        'main.py': 'from factory import construct\nresult = construct(7)\n',
        'consumer.py': 'import factory\nresult = factory.construct(8)\n',
        'other.py': files['other.py'],
    }
    with project(files) as root, live_server([root]) as client:
        ready_rename_project(client, root, files)
        edit = request_rename(client, root, 'main.py', files['main.py'], 'assemble(7)', 'construct')
        actual = expect_renamed_documents(client, root, files, edit, expected)
        for uri, text in actual.items():
            client.change_document(uri, text, version=2)
        for uri in actual:
            live_diagnostics(client, uri, version=2)
        target = navigation_point(root, 'factory.py', actual[file_uri(root/'factory.py')], 'construct(')
        for filename in ['main.py', 'consumer.py']:
            uri = file_uri(root / filename)
            expect_navigation(client.at('textDocument/definition', uri,
                source_position(actual[uri], 'construct(')), [target])
        uri = file_uri(root/'other.py')
        expect_navigation(client.at('textDocument/definition', uri,
            source_position(actual[uri], 'assemble("x")')),
            [navigation_point(root, 'other.py', actual[uri], 'assemble(value')])


def test_rename_coordinates_stubs_and_respects_boundaries():
    files = {
        'api/__init__.py': 'class Device:\n    def transmit(self, value):\n        return value\n',
        'api/__init__.pyi': 'class Device:\n    def transmit(self, value: int) -> int: ...\n',
        'main.py': 'from api import Device\nfrom vendor import Remote\nresult = Device().transmit(3)\nexternal = Remote()\nnumber = 314\n',
        'consumer.py': 'from api import Device\ndef use(device: Device):\n    return device.transmit(4)\n',
    }
    library = 'class Remote:\n    pass\n'
    with project({**files, SITE + '/vendor/__init__.py': library}) as root:
        write_json(root/'velnoraconfig.json', {**VENV, 'include': ['main.py', 'consumer.py', 'api'], 'exclude': ['venvs'],
            'pythonVersion': '3.13', 'useLibraryCodeForTypes': True})
        with live_server([root]) as client:
            ready_rename_project(client, root, files)
            edit = request_rename(client, root, 'main.py', files['main.py'], 'transmit(3)', 'send_packet')
            expected = {name: text.replace('transmit', 'send_packet') for name, text in files.items()}
            expect_renamed_documents(client, root, files, edit, expected)
            # Establish that the library symbol resolves before testing its boundary.
            uri = file_uri(root/'main.py')
            expect_navigation(client.at('textDocument/definition', uri,
                source_position(files['main.py'], 'Remote()')),
                [navigation_point(root, SITE + '/vendor/__init__.py', library, 'Remote:')])
            for marker in ['Remote()', '314']:
                result = request_rename(client, root, 'main.py', files['main.py'], marker, 'Replacement')
                expect_no_rename(client, result)
            assert (root / SITE / 'vendor/__init__.py').read_text() == library
