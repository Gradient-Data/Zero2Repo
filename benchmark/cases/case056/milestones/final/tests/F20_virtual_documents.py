# feature: F20
"""Virtual file substitution through Type Server's public stdio protocol."""
import pytest
from _helpers import project, file_uri, RpcError
from F18_helpers import direct_server, class_payload, type_node, direct_import
from F20_helpers import redirect_types


def test_redirect_imports_and_declarations_without_disk_mutation():
    real = 'quantity: int = 41\ncaption: str = "saved"\n'
    virtual = 'quantity: str = "virtual"\ncaption: bytes = b"generated"\n'
    consumer = 'from inventory import quantity, caption\nresult_quantity = quantity\nresult_caption = caption\n'
    peer_real = 'quantity: bytes = b"archive"\ncaption: bool = True\n'
    peer_virtual = 'quantity: float = 2.5\ncaption: complex = 1j\n'
    peer_consumer = consumer.replace('inventory', 'archive')
    with project({'inventory.py': real, 'generated.py': virtual, 'consumer.py': consumer,
                  'archive.py': peer_real, 'archive_overlay.py': peer_virtual,
                  'peer_consumer.py': peer_consumer}) as root:
        with direct_server(root) as client:
            uri, use_uri = file_uri(root / 'inventory.py'), file_uri(root / 'consumer.py')
            client.open_document(use_uri, consumer)
            redirect_types(client, uri, real, use_uri, consumer, {'quantity': 'int', 'caption': 'str'})
            client.notify('velnora/setVirtualFileRedirect', {
                'realUri': uri, 'virtualUri': file_uri(root / 'generated.py')})
            redirect_types(client, uri, virtual, use_uri, consumer, {'quantity': 'str', 'caption': 'bytes'})
            peer_uri, peer_use = file_uri(root / 'archive.py'), file_uri(root / 'peer_consumer.py')
            client.open_document(peer_use, peer_consumer)
            redirect_types(client, peer_uri, peer_real, peer_use, peer_consumer,
                           {'quantity': 'bytes', 'caption': 'bool'})
            client.notify('velnora/setVirtualFileRedirect', {
                'realUri': peer_uri, 'virtualUri': file_uri(root / 'archive_overlay.py')})
            redirect_types(client, peer_uri, peer_virtual, peer_use, peer_consumer,
                           {'quantity': 'float', 'caption': 'complex'})
            redirect_types(client, uri, virtual, use_uri, consumer, {'quantity': 'str', 'caption': 'bytes'})
            client.notify('velnora/removeVirtualFileRedirect', {'realUri': peer_uri})
            redirect_types(client, peer_uri, peer_real, peer_use, peer_consumer,
                           {'quantity': 'bytes', 'caption': 'bool'})
            redirect_types(client, uri, virtual, use_uri, consumer, {'quantity': 'str', 'caption': 'bytes'})
            assert (root / 'archive.py').read_text() == peer_real
            assert (root / 'inventory.py').read_text() == real
            assert (root / 'generated.py').read_text() == virtual
            assert (root / 'consumer.py').read_text() == consumer


def test_redirect_overrides_already_open_real_document():
    real = 'enabled: bool = True\n'
    virtual = 'enabled: float = 3.5\n'
    consumer = 'from settings_model import enabled\nresult_enabled = enabled\n'
    with project({'settings_model.py': real, 'overlay.py': virtual, 'consumer.py': consumer}) as root:
        with direct_server(root) as client:
            uri, use_uri = file_uri(root / 'settings_model.py'), file_uri(root / 'consumer.py')
            client.open_document(uri, real)
            client.open_document(use_uri, consumer)
            redirect_types(client, uri, real, use_uri, consumer, {'enabled': 'bool'})
            client.notify('velnora/setVirtualFileRedirect', {
                'realUri': uri, 'virtualUri': file_uri(root / 'overlay.py')})
            redirect_types(client, uri, virtual, use_uri, consumer, {'enabled': 'float'})
            assert (root / 'settings_model.py').read_text() == real


def test_removal_restores_dependents_and_invalidates_both_snapshots():
    real = 'payload = 19\n'
    virtual = 'payload = "replacement"\n'
    consumer = 'from model import payload\nresult_payload = payload\n'
    with project({'model.py': real, 'overlay.py': virtual, 'consumer.py': consumer}) as root:
        with direct_server(root) as client:
            uri, use_uri = file_uri(root / 'model.py'), file_uri(root / 'consumer.py')
            client.open_document(uri, real)
            client.open_document(use_uri, consumer)
            redirect_types(client, uri, real, use_uri, consumer, {'payload': 'int'},
                           literals={'payload': 19})
            node = type_node(use_uri, consumer, 'result_payload')
            for method, params, source, expected, prior_type in [
                ('velnora/setVirtualFileRedirect', {'realUri': uri, 'virtualUri': file_uri(root / 'overlay.py')},
                 virtual, 'str', 'int'),
                ('velnora/removeVirtualFileRedirect', {'realUri': uri}, real, 'int', 'str')]:
                # Establish a usable preceding snapshot, then change only the redirect.
                old = client.snapshot()
                class_payload(client.node_request('typeServer/getComputedType', node, old), prior_type)
                cursor = len(client.notifications)
                client.notify(method, params)
                changed = client.snapshot_changed(after=cursor, predicate=lambda p: p['old'] == old)
                assert changed['old'] == old and changed['new'] != old, changed
                with pytest.raises(RpcError) as failure:
                    client.node_request('typeServer/getComputedType', node, old)
                assert failure.value.code == -32802, failure.value.response
                with pytest.raises(RpcError) as failure:
                    direct_import(client, use_uri, ['model'], snapshot=old)
                assert failure.value.code == -32802, failure.value.response
                redirect_types(client, uri, source, use_uri, consumer, {'payload': expected},
                               literals={'payload': 'replacement' if expected == 'str' else 19})
                assert (root / 'model.py').read_text() == real
