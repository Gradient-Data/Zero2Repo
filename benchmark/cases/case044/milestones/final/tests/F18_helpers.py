# feature: F18
"""Cluster setup and readers using the public RESP management interface."""
import binascii
from contextlib import ExitStack, contextmanager

from F01_helpers import Server, error_code
from _helpers import parse_info

NODE_IDS = tuple(f'{i:040x}' for i in range(1, 5))


def redis_slot(key):
    """Redis 3.0 Cluster Specification: hash tags and CRC16/XMODEM.

    binascii.crc_hqx is the independent standard-library CRC implementation.
    """
    start = key.find(b'{')
    if start >= 0:
        end = key.find(b'}', start + 1)
        if end > start + 1:
            key = key[start + 1:end]
    return binascii.crc_hqx(key, 0) % 16384


def slot_key(low, high=None):
    high = low if high is None else high
    for number in range(200000):
        key = f'key-{number}'.encode()
        if low <= redis_slot(key) <= high:
            return key
    raise AssertionError('no fixture key in requested slot interval')


def topology(servers, assignments, replica=None):
    return '\n'.join(
        f'{NODE_IDS[i]} 127.0.0.1 {server.port} '
        + (f'slave {NODE_IDS[replica]}' if replica is not None and i == len(servers) - 1
           else f'master - {assignments[i]}'.rstrip())
        for i, server in enumerate(servers))


@contextmanager
def cluster(assignments=('0-8191', '8192-16383'), replica=None):
    with ExitStack() as stack:
        servers = [stack.enter_context(Server({'cluster-enabled': 'yes'})) for _ in assignments]
        clients = [stack.enter_context(s.client()) for s in servers]
        nodes = topology(servers, assignments, replica)
        for i, client in enumerate(clients):
            assert client.execute('CLUSTERX', 'SETNODEID', NODE_IDS[i]) == b'OK'
            assert client.execute('CLUSTERX', 'SETNODES', nodes, 1) == b'OK'
        yield servers, clients, nodes


def cluster_info(client):
    reply = client.execute('CLUSTER', 'INFO')
    assert isinstance(reply, bytes), reply
    return {key: value.strip() for key, value in parse_info(reply).items()}


def moved(reply, key, server):
    error_code(reply, b'MOVED')
    assert reply.data.split() == [b'MOVED', str(redis_slot(key)).encode(),
                                  f'127.0.0.1:{server.port}'.encode()], reply


def slot_rows(client):
    rows = client.execute('CLUSTER', 'SLOTS')
    assert isinstance(rows, list), rows
    ownership = {}
    for row in rows:
        assert isinstance(row, list) and len(row) >= 3, row
        first, last = row[:2]
        assert isinstance(first, int) and isinstance(last, int) and 0 <= first <= last < 16384, row
        endpoints = row[2:]
        for endpoint in endpoints:
            assert isinstance(endpoint, list) and len(endpoint) == 3, endpoint
            assert isinstance(endpoint[0], bytes) and isinstance(endpoint[1], int) and isinstance(endpoint[2], bytes), endpoint
        for slot in range(first, last + 1):
            assert slot not in ownership, (slot, row)
            ownership[slot] = (endpoints[0], {tuple(endpoint) for endpoint in endpoints[1:]})
    return ownership
