# feature: F18
"""Acceptance coverage for direct Type Server queries through stdio JSON-RPC."""
import re
import pytest
from _helpers import project, file_uri, write_json, write_files, RpcError
from F03_helpers import make_python_environment
from F08_helpers import LIST_PRODUCER
from F18_helpers import (direct_server, type_node, current_request, expand_type,
                         direct_type, class_payload, direct_import, f18_uri_path, declaration_at)


def test_query_kinds_and_no_type():
    source = 'annotated: int | str = 7\ncontextual: int | str = 29\npass\n'
    with project({'main.py': source}) as root, direct_server(root) as client:
        version = client.protocol_version()
        number = r'(?:0|[1-9][0-9]*)'
        identifier = rf'(?:{number}|[0-9]*[A-Za-z-][0-9A-Za-z-]*)'
        prerelease = rf'{identifier}(?:\.{identifier})*'
        build = r'[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*'
        assert re.fullmatch(rf'{number}\.{number}\.{number}(?:-{prerelease})?(?:\+{build})?', version), version
        uri = file_uri(root / 'main.py')
        client.open_document(uri, source)
        computed = direct_type(client, uri, source, 'annotated')
        class_payload(computed, 'int')
        assert computed['literalValue'] == 7
        declaration = {'kind': 0, 'category': 1, 'name': 'annotated',
                       'node': type_node(uri, source, 'annotated')}
        declared = expand_type(current_request(client, 'typeServer/getDeclaredType', {'arg': declaration}))
        expected = direct_type(client, uri, source, '29', method='getExpectedType')
        for value in (declared, expected):
            assert value['kind'] == 4, value
            assert {class_payload(t, t['declaration']['name'])['declaration']['name']
                    for t in value['subTypes']} == {'int', 'str'}, value
        for method in ('getComputedType', 'getDeclaredType', 'getExpectedType'):
            assert direct_type(client, uri, source, 'pass', method=method) is None
        assert direct_type(client, uri, source, '29', method='getComputedType')['literalValue'] == 29


def test_structured_type_distinctions():
    source = '''from typing import Any
class Parcel:
    pass
parcel = Parcel()
def signature(value: int) -> str:
    return str(value)
def inspect(dynamic: Any, unknown, mixed: int | str, values: list[int]):
    dynamic
    unknown
    mixed
    values
    signature
    Parcel
    parcel
    83
    True
    "violet"
    signature(51)
'''
    with project({'main.py': source}) as root, direct_server(root) as client:
        uri = file_uri(root / 'main.py')
        client.open_document(uri, source)
        def query(token):
            return direct_type(client, uri, source, '    ' + token + '\n', token=token)
        for token, name in [('dynamic', 'any'), ('unknown', 'unknown')]:
            value = query(token)
            assert (value['kind'], value['name']) == (0, name), value
        union = query('mixed')
        assert union['kind'] == 4, union
        assert {class_payload(t, t['declaration']['name'])['declaration']['name']
                for t in union['subTypes']} == {'int', 'str'}, union
        generic = class_payload(query('values'), 'list')
        assert len(generic['typeArgs']) == 1, generic
        class_payload(generic['typeArgs'][0], 'int')
        cls = class_payload(query('Parcel'), 'Parcel', instance=False)
        instance = class_payload(query('parcel'), 'Parcel')
        assert not cls['flags'] & 2 and not instance['flags'] & 1
        for value in (cls, instance):
            declaration_at(value, uri, source, 'Parcel:')
        signature = query('signature')
        assert signature['kind'] == 2 and signature['flags'] & 4, signature
        assert signature['declaration']['name'] == 'signature'
        declaration_at(signature, uri, source, 'signature(value:')
        class_payload(signature['returnType'], 'str')
        class_payload(direct_type(client, uri, source, '51', method='getExpectedType'), 'int')
        for token, name, literal in [('83', 'int', 83), ('True', 'bool', True), ('"violet"', 'str', 'violet')]:
            value = class_payload(query(token), name)
            assert value['flags'] & 8, value
            assert type(value['literalValue']) is type(literal) and value['literalValue'] == literal


def test_retained_overload_candidates():
    source = LIST_PRODUCER + '''
def ambiguous(value: list[Any]):
    ambiguous_result = select(value)
def concrete(value: list[int]):
    concrete_result = select(value)
def ordinary(value: list[int] | list[str], dynamic: Any, unknown):
    value
    dynamic
    unknown
'''
    with project({'main.py': source}) as root, direct_server(root) as client:
        uri = file_uri(root / 'main.py')
        client.open_document(uri, source)
        retained = direct_type(client, uri, source, 'ambiguous_result')
        assert retained['kind'] == 10, retained
        def element(value):
            class_payload(value, 'list')
            assert len(value['typeArgs']) == 1, value
            arg = value['typeArgs'][0]
            class_payload(arg, arg['declaration']['name'])
            return arg['declaration']['name']
        assert {element(t) for t in retained['candidates']} == {'int', 'str'}, retained
        assert element(direct_type(client, uri, source, 'concrete_result')) == 'int'
        assert direct_type(client, uri, source, '    value\n', token='value')['kind'] == 4
        for token, name in [('dynamic', 'any'), ('unknown', 'unknown')]:
            value = direct_type(client, uri, source, '    ' + token + '\n', token=token)
            assert (value['kind'], value['name']) == (0, name), value


def test_snapshot_invalidation_and_stale_refusal():
    source = 'payload = 17\n'
    replacement = 'payload = "changed"\n'
    with project({'main.py': source, 'peer.py': 'item = True\n'}) as root, direct_server(root) as client:
        uri = file_uri(root / 'main.py')
        client.open_document(uri, source)
        class_payload(direct_type(client, uri, source, 'payload'), 'int')
        old = client.snapshot()
        node = type_node(uri, source, 'payload')
        first = client.node_request('typeServer/getComputedType', node, old)
        class_payload(first, 'int')
        assert first['literalValue'] == 17
        # Exercise a declaration returned by the public query under the same snapshot.
        class_payload(client.node_request('typeServer/getComputedType', first['declaration'], old),
                      'int', instance=False)
        assert f18_uri_path(direct_import(client, uri, ['peer'], snapshot=old)) == root / 'peer.py'
        cursor = len(client.notifications)
        client.change_document(uri, replacement, version=2)
        changed = client.snapshot_changed(after=cursor, predicate=lambda p: p['old'] == old)
        assert changed['old'] == old and changed['new'] != old, changed
        for method in ('getComputedType', 'getDeclaredType', 'getExpectedType'):
            with pytest.raises(RpcError) as failure:
                client.node_request('typeServer/' + method, node, old)
            assert failure.value.code == -32802, failure.value.response
        with pytest.raises(RpcError) as failure:
            direct_import(client, uri, ['peer'], snapshot=old)
        assert failure.value.code == -32802, failure.value.response
        fresh = client.snapshot()
        # One edit can invalidate analysis more than once; follow the reported
        # old/new chain rather than assuming one increment or notification.
        seen = {old}
        for _ in range(12):
            assert changed['new'] not in seen, changed
            seen.add(changed['new'])
            if changed['new'] == fresh:
                break
            previous = changed['new']
            changed = client.snapshot_changed(after=cursor, predicate=lambda p: p['old'] == previous)
        else:
            raise AssertionError('Snapshot notifications did not reach current snapshot')
        value = class_payload(expand_type(client.node_request('typeServer/getComputedType',
            type_node(uri, replacement, 'payload'), fresh)), 'str')
        assert value['literalValue'] == 'changed'


def test_import_resolution_and_missing_location():
    files = {'main.py': 'import utility\n', 'utility.py': 'value = 1\n',
             'pkg/__init__.py': '', 'pkg/main.py': 'from . import utility\n',
             'pkg/utility.py': 'value = "local"\n',
             'pkg/child/__init__.py': '', 'pkg/child/main.py': 'from .. import utility\n'}
    with project(files) as root, direct_server(root) as client:
        uri = file_uri(root / 'main.py')
        client.open_document(uri, files['main.py'])
        for source, parts, dots, destination in [
            ('main.py', ['utility'], 0, 'utility.py'),
            ('main.py', ['pkg', 'utility'], 0, 'pkg/utility.py'),
            ('pkg/main.py', ['utility'], 1, 'pkg/utility.py'),
            ('pkg/child/main.py', ['utility'], 2, 'pkg/utility.py')]:
            actual = direct_import(client, file_uri(root / source), parts, dots)
            assert f18_uri_path(actual) == root / destination, actual
        assert direct_import(client, uri, ['absent_module_f18']) is None
        assert direct_import(client, file_uri(root / 'pkg/main.py'), ['absent_module_f18'], 1) is None
        assert f18_uri_path(direct_import(client, uri, ['utility'])) == root / 'utility.py'


def test_project_environment_types_and_search_locations():
    source = '''import sys
from installed_fixture import installed_value
from stub_fixture import stub_value
if sys.version_info >= (3, 12):
    version_value = 101
else:
    version_value = "older"
if sys.platform == "win32":
    platform_value = True
else:
    platform_value = "other"
version_result = version_value
platform_result = platform_value
installed_result = installed_value
stub_result = stub_value
'''
    with project({'main.py': source, 'stub_fixture.py': 'stub_value = 1\n',
                  'typings/stub_fixture.pyi': 'stub_value: bytes\n'}) as root:
        python, site = make_python_environment(root, 'selected-python')
        write_files(site, {'installed_fixture.py': 'installed_value: float = 2.5\n'})
        for version, platform, expected_version, expected_platform in [
            ('3.11', 'Linux', 'str', 'str'), ('3.13', 'Linux', 'int', 'str'),
            ('3.13', 'Windows', 'int', 'bool')]:
            write_json(root / 'velnoraconfig.json', {'pythonVersion': version,
                'pythonPlatform': platform, 'stubPath': 'typings'})
            with direct_server(root, settings={'python': {'pythonPath': str(python)}}) as client:
                uri = file_uri(root / 'main.py')
                client.open_document(uri, source)
                for marker, expected in [('version_result', expected_version),
                                         ('platform_result', expected_platform),
                                         ('installed_result', 'float'), ('stub_result', 'bytes')]:
                    class_payload(direct_type(client, uri, source, marker), expected)
                paths = current_request(client, 'typeServer/getPythonSearchPaths', {'fromUri': file_uri(root)})
                assert isinstance(paths, list), paths
                assert site in {f18_uri_path(path) for path in paths}, paths
                assert f18_uri_path(direct_import(client, uri, ['installed_fixture'])) == site / 'installed_fixture.py'
                assert f18_uri_path(direct_import(client, uri, ['stub_fixture'])) == root / 'typings/stub_fixture.pyi'
