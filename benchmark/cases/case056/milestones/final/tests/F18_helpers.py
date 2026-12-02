# feature: F18
"""Direct Type Server observations, preserving RPC failures and reference semantics."""
from contextlib import contextmanager
from pathlib import Path
from _helpers import (TypeServerClient, file_uri, source_position, HelperError,
                      RpcError, uri_path, position_offset)


@contextmanager
def direct_server(root, *, settings=None):
    settings = settings or {}
    def configuration(params):
        return [settings.get(item['section'], {}) for item in params['items']]
    with TypeServerClient(['node', str(Path.cwd() / 'packages/velnora-typeserver/velnora-typeserver.js'),
                           '--stdio'], configuration=configuration, timeout=45) as client:
        client.initialize({'processId': None, 'rootUri': file_uri(root),
            'workspaceFolders': [{'uri': file_uri(root), 'name': 'project'}],
            'capabilities': {'workspace': {'configuration': True}},
            'initializationOptions': {'disablePullDiagnostics': True}})
        yield client


def type_node(uri, source, marker, *, token=None, occurrence=0):
    token = token or marker
    offset = marker.index(token)
    return {'uri': uri, 'range': {
        'start': source_position(source, marker, occurrence=occurrence, offset=offset),
        'end': source_position(source, marker, occurrence=occurrence, offset=offset + len(token))}}


def current_request(client, method, params):
    # Startup/configuration may invalidate a snapshot between requests. Retry only
    # the published stale status, with a bounded number of fresh snapshots.
    for _ in range(12):
        snapshot = client.snapshot()
        try:
            return client.request(method, {**params, 'snapshot': snapshot})
        except RpcError as error:
            if error.code != -32802:
                raise
    raise AssertionError('Type Server did not provide a usable current snapshot')


def expand_type(payload):
    index = {}
    children = {2: ('returnType',), 3: ('typeArgs',), 4: ('subTypes',), 10: ('candidates',)}

    def collect(value):
        if isinstance(value, dict):
            if 'id' in value and value.get('kind') != 9:
                index[value['id']] = value
            for field in children.get(value.get('kind'), ()):
                if field in value:
                    collect(value[field])
        elif isinstance(value, list):
            for child in value:
                collect(child)
    collect(payload)

    def expand(value, active=frozenset()):
        if isinstance(value, list):
            return [expand(child, active) for child in value]
        if not isinstance(value, dict):
            return value
        if value.get('kind') == 9:
            handle = value['typeReferenceId']
            assert handle in index, payload
            if handle in active:
                raise HelperError('Cyclic type reference', handle)
            return expand(index[handle], active | {handle})
        result = dict(value)
        for field in children.get(value.get('kind'), ()):
            if field in result:
                result[field] = expand(result[field], active)
        return result

    return expand(payload)


def direct_type(client, uri, source, marker, *, token=None, method='getComputedType'):
    return expand_type(current_request(client, 'typeServer/' + method,
                                      {'arg': type_node(uri, source, marker, token=token)}))


def class_payload(value, name, *, instance=True):
    assert value['kind'] == 3, value
    assert value['declaration']['name'] == name, value
    assert value['flags'] & (2 if instance else 1), value
    return value


def direct_import(client, uri, parts, dots=0, *, snapshot=None):
    params = {'sourceUri': uri, 'moduleDescriptor': {'leadingDots': dots, 'nameParts': parts}}
    if snapshot is not None:
        return client.request('typeServer/resolveImport', {**params, 'snapshot': snapshot})
    return current_request(client, 'typeServer/resolveImport', params)


def f18_uri_path(uri):
    """Compare local module locations independent of URI escaping and dot segments."""
    return uri_path(uri).resolve()


def declaration_at(value, uri, source, marker):
    node = value['declaration']['node']
    assert f18_uri_path(node['uri']) == f18_uri_path(uri), value
    span = node['range']
    point = source_position(source, marker)
    target = position_offset(source, point)
    start = position_offset(source, span['start'])
    end = position_offset(source, span['end'])
    assert span['start']['line'] == point['line'] and start <= target < end, value
