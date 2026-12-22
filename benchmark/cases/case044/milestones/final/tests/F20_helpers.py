# feature: F20
"""Bounded operational observations through public RESP commands."""
import select
import time

from _helpers import parse_client_list, wait_until
from F05_helpers import hash_pairs as diagnostic_pairs


def client_records(client):
    return {int(row['id']): row for row in
            parse_client_list(client.execute('CLIENT', 'LIST'))}


def client_gone(observer, identity):
    wait_until(lambda remaining: identity not in client_records(observer),
               timeout=8, description='selected client disconnection')
    assert observer.execute('PING') == b'PONG'


def pending_output(observer, identity, threshold):
    def probe(remaining):
        rows = client_records(observer)
        assert identity in rows, 'client closed before backlog observation'
        return int(rows[identity]['obuf']) > threshold
    wait_until(probe, timeout=5, description='real pending client output')


def quiet_pending(client, seconds=0.15):
    assert not client._buffer
    assert not select.select([client.socket], [], [], seconds)[0], 'paused command replied early'


def drain_to_eof(client):
    # Closure may follow already queued bytes; consume them without accepting a
    # timeout as closure. No subsequent requests can run on the selected socket.
    client.socket.settimeout(8)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            data = client.socket.recv(65536)
        except ConnectionResetError:
            return
        if not data:
            return
    raise AssertionError('selected connection did not close')


def measured_script_load(client):
    """Fresh synchronous work with an independently verified content identity.

    A 128 KiB source avoids treating a possibly sub-microsecond GET as slow.
    The client interval is only an upper bound, never a throughput requirement.
    """
    import hashlib
    import os
    source = b'--' + os.urandom(65536).hex().encode() + b'\nreturn 1'
    expected = hashlib.sha1(source).hexdigest().encode()
    start = time.monotonic_ns()
    assert client.execute('SCRIPT', 'LOAD', source) == expected
    return (time.monotonic_ns() - start) / 1000
