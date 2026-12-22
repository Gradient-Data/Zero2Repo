# feature: F11
from pathlib import Path
from _helpers import project, write_files, write_json, file_uri, Process, source_position
from F01_helpers import F01_CLI
from F02_helpers import STANDARD_FILES
from F11_helpers import (live_server, live_diagnostics, live_rule, live_hover,
                         live_refresh, watch_until, watch_change)


def test_watch_source_and_dependency_changes():
    with project({'dep.py': 'value: int = 1\n', 'main.py': 'from dep import value\nanswer: int = value\n'}) as root:
        write_json(root/'velnoraconfig.json', {'include': ['.'], 'exclude': ['dep.py'], 'pythonVersion': '3.13'})
        with Process(['node', str(F01_CLI), '--watch', '--outputjson', '--project', str(root)], timeout=40) as process:
            _, cursor = watch_until(process, 0, lambda r: r['summary']['errorCount'] == 0)
            report, cursor = watch_change(process, cursor, root, {'main.py': 'from dep import value\nanswer: str = value\n'}, lambda r: any(d.get('rule') == 'reportAssignmentType' for d in r['generalDiagnostics']))
            assert any(Path(d['file']) == root/'main.py' and d['range']['start']['line'] == 1 and d['severity'] == 'error' for d in report['generalDiagnostics'])
            _, cursor = watch_change(process, cursor, root, {'main.py': 'from dep import value\nanswer: int = value\n'}, lambda r: r['summary']['errorCount'] == 0)
            report, cursor = watch_change(process, cursor, root, {'dep.py': 'value: str = "changed"\n'}, lambda r: any(d.get('rule') == 'reportAssignmentType' and Path(d['file']) == root/'main.py' for d in r['generalDiagnostics']))
            assert report['summary']['errorCount'] > 0
            assert any(d.get('rule') == 'reportAssignmentType' and Path(d['file']) == root/'main.py' and d['severity'] == 'error' and d['range']['start']['line'] == 1 for d in report['generalDiagnostics'])
            watch_change(process, cursor, root, {'dep.py': 'value: int = 2\n'}, lambda r: r['summary']['errorCount'] == 0)


def test_document_lifecycle_and_standard_default():
    saved = 'value: int = 1\n'
    with project({'main.py': saved}) as root, live_server([root]) as client:
        uri = file_uri(root/'main.py')
        client.open_document(uri, saved)
        assert live_diagnostics(client, uri, version=1) == []
        text = STANDARD_FILES['method.py'] + 'def untyped(argument): return argument\n'
        client.change_document(uri, text, version=2)
        ds = live_diagnostics(client, uri, version=2)
        live_rule(ds, 'reportIncompatibleMethodOverride', line=3)
        assert not any(d.get('code') in ('reportMissingParameterType', 'reportUnknownParameterType') for d in ds), ds
        valid = text.replace('x: str', 'x: int')
        client.change_document(uri, valid, version=3)
        assert not any(d['severity'] == 1 for d in live_diagnostics(client, uri, version=3))
        client.close_document(uri)
        importer = 'from main import value\nanswer: int = value\n'
        other = file_uri(root/'consumer.py')
        client.open_document(other, importer)
        assert live_diagnostics(client, other, version=1) == []
        live_hover(client, other, importer, 'value\nanswer', '(variable) value: int')
        new = file_uri(root/'never_saved.py')
        text = 'fresh: str = "hello"\nbroken: int = fresh\n'
        client.open_document(new, text)
        live_rule(live_diagnostics(client, new, version=1), 'reportAssignmentType', line=1)
        live_hover(client, new, text, 'fresh\n', "(variable) fresh: Literal['hello']")
        assert not (root/'never_saved.py').exists()


def test_diagnostic_scope_retains_imported_types():
    imported = 'value: str = "text"\nbroken: int = "bad"\n'
    main = 'from dep import value\nanswer: int = value\n'
    with project({'main.py': main, 'dep.py': imported}) as root:
        settings = {}
        with live_server([root], settings=settings) as client:
            uri, dep = file_uri(root/'main.py'), file_uri(root/'dep.py')
            client.open_document(dep, imported)
            live_rule(live_diagnostics(client, dep, version=1), 'reportAssignmentType')
            cursor = len(client.notifications)
            client.close_document(dep)
            assert live_diagnostics(client, dep, after=cursor, accept=lambda ds: ds == []) == []
            client.open_document(uri, main)
            live_rule(live_diagnostics(client, uri, version=1), 'reportAssignmentType')
            live_hover(client, uri, main, 'value\nanswer', '(variable) value: str')
            cursor = len(client.notifications)
            settings['python'] = {'analysis': {'diagnosticMode': 'workspace'}}
            client.configure({})
            live_rule(live_diagnostics(client, dep, after=cursor, accept=lambda ds: any(d.get('code') == 'reportAssignmentType' for d in ds)), 'reportAssignmentType')


def test_separate_workspace_configurations():
    text = 'import sys\nif sys.platform == "win32":\n    value: int = 1\nelse:\n    value: str = "linux"\nanswer: int = value\n'
    with project() as base:
        roots = [base/'windows', base/'linux']
        for root, platform in zip(roots, ['Windows', 'Linux']):
            write_files(root, {'main.py': text})
            write_json(root/'velnoraconfig.json', {'pythonPlatform': platform})
        with live_server(roots) as client:
            for root, kind in zip(roots, ['int', 'str']):
                uri = file_uri(root/'main.py')
                client.open_document(uri, text)
                ds = live_diagnostics(client, uri, version=1)
                if kind == 'int':
                    assert not any(d['severity'] == 1 for d in ds), ds
                else:
                    live_rule(ds, 'reportAssignmentType', line=5)
                live_hover(client, uri, text, 'value\n', '(variable) value: ' + ("Literal[1]" if kind == 'int' else "Literal['linux']"))


def test_dependency_edits_across_symlink_spellings():
    main = 'from dep import value\nanswer: int = value\n'
    alias = main.replace('from dep', 'from alias')
    with project({'dep.py': 'value: int = 1\n', 'main.py': main, 'other.py': alias}) as root:
        (root/'alias.py').symlink_to(root/'dep.py')
        with live_server([root]) as client:
            uris = [file_uri(root/name) for name in ['main.py', 'other.py']]
            for uri, text in zip(uris, [main, alias]):
                client.open_document(uri, text)
                assert live_diagnostics(client, uri, version=1) == []
            cursor = len(client.notifications)
            write_files(root, {'dep.py': 'value: str = "changed"\n'})
            live_refresh(client, [(root/'dep.py', 2)])
            for uri, text in zip(uris, [main, alias]):
                live_rule(live_diagnostics(client, uri, after=cursor, accept=lambda ds: any(d.get('code') == 'reportAssignmentType' for d in ds)), 'reportAssignmentType')
                live_hover(client, uri, text, 'value\nanswer', '(variable) value: str')
            cursor = len(client.notifications)
            write_files(root, {'dep.py': 'value: int = 2\n'})
            live_refresh(client, [(root/'alias.py', 2)])
            for uri, text in zip(uris, [main, alias]):
                assert live_diagnostics(client, uri, after=cursor, accept=lambda ds: ds == []) == []
                live_hover(client, uri, text, 'value\nanswer', '(variable) value: int')


def test_configuration_refresh_then_restart_discovers_stubs():
    text = 'import sys\nif sys.platform == "win32":\n    value: int = 1\nelse:\n    value: str = "linux"\nanswer: int = value\nimport installed_f11\nresult = installed_f11.item\n'
    with project({'main.py': text}) as root:
        config = root/'velnoraconfig.json'
        write_json(config, {'pythonPlatform': 'Linux', 'stubPath': 'typings'})
        with live_server([root]) as client:
            uri = file_uri(root/'main.py')
            client.open_document(uri, text)
            ds = live_diagnostics(client, uri, version=1)
            live_rule(ds, 'reportAssignmentType')
            live_rule(ds, 'reportMissingImports')
            cursor = len(client.notifications)
            write_json(config, {'pythonPlatform': 'Windows', 'stubPath': 'typings'})
            live_refresh(client, [(config, 2)])
            ds = live_diagnostics(client, uri, after=cursor, accept=lambda ds: not any(d.get('code') == 'reportAssignmentType' for d in ds))
            live_rule(ds, 'reportMissingImports')
            live_hover(client, uri, text, 'value\n', '(variable) value: Literal[1]')
            write_files(root, {'typings/installed_f11/__init__.pyi': 'item: bytes\n'})
            cursor = len(client.notifications)
            client.execute_command('velnora.restartserver', [])
            ds = live_diagnostics(client, uri, after=cursor, accept=lambda ds: not any(d.get('code') == 'reportMissingImports' for d in ds))
            assert not any(d['severity'] == 1 for d in ds), ds
            live_hover(client, uri, text, 'result =', '(variable) result: bytes')


def test_disable_assistance_retains_type_checking():
    text = 'value: int = 1\nbroken: str = value\n'
    with project({'main.py': text}) as root:
        settings = {}
        with live_server([root], settings=settings) as client:
            uri = file_uri(root/'main.py')
            client.open_document(uri, text)
            live_rule(live_diagnostics(client, uri, version=1), 'reportAssignmentType')
            live_hover(client, uri, text, 'value\n', '(variable) value: Literal[1]')
            settings['velnora'] = {'disableLanguageServices': True}
            client.configure({})
            # A new version forces a fresh positive diagnostic observation.
            client.change_document(uri, text+'\n', version=2)
            live_rule(live_diagnostics(client, uri, version=2), 'reportAssignmentType')
            assert client.at('textDocument/hover', uri, source_position(text, 'value\n')) is None
            settings['velnora'] = {'disableLanguageServices': False}
            client.configure({})
            client.change_document(uri, text, version=3)
            live_rule(live_diagnostics(client, uri, version=3), 'reportAssignmentType')
            live_hover(client, uri, text, 'value\n', '(variable) value: Literal[1]')


def test_disable_tagged_hints_retains_ordinary_diagnostics():
    text = ('from typing_extensions import deprecated\nimport os\n'
            '@deprecated("replacement")\ndef old() -> None: pass\nold()\n'
            'def work(value: int | str) -> None:\n    if isinstance(value, int):\n        pass\n    elif isinstance(value, str):\n        pass\n    else:\n        print(value)\n'
            'broken: int = "bad"\n')
    with project({'main.py': text}) as root:
        write_json(root/'velnoraconfig.json', {'reportUnusedImport': 'warning', 'reportDeprecated': 'none', 'reportUnreachable': 'warning'})
        settings = {}
        with live_server([root], settings=settings) as client:
            uri = file_uri(root/'main.py')
            client.open_document(uri, text)
            ds = live_diagnostics(client, uri, version=1)
            # An ordinary warning can carry the visual annotation itself;
            # a separate hint diagnostic is not needed for the same effect.
            assert any(1 in d.get('tags', []) and d['range']['start']['line'] == 1 for d in ds), ds
            assert any(1 in d.get('tags', []) and d['range']['start']['line'] <= 11 <= d['range']['end']['line'] for d in ds), ds
            assert any(2 in d.get('tags', []) and d['range']['start']['line'] == 4 and d['severity'] == 4 for d in ds), ds
            for rule in ['reportUnusedImport', 'reportUnreachable']:
                live_rule(ds, rule, severity=2)
            live_rule(ds, 'reportAssignmentType')
            settings['velnora'] = {'disableTaggedHints': True}
            client.configure({})
            client.change_document(uri, text+'\n', version=2)
            ds = live_diagnostics(client, uri, version=2,
                                  accept=lambda ds: all(not d.get('tags') for d in ds))
            assert all(not d.get('tags') for d in ds), ds
            for rule in ['reportUnusedImport', 'reportUnreachable']:
                live_rule(ds, rule, severity=2)
            live_rule(ds, 'reportAssignmentType')
            client.change_document(uri, text+'# velnora: reportDeprecated=warning\n', version=3)
            ds = live_diagnostics(client, uri, version=3)
            assert all(not d.get('tags') for d in ds), ds
            live_rule(ds, 'reportDeprecated', severity=2, line=4)
            live_rule(ds, 'reportAssignmentType')
