# feature: F13
"""Readers and fixtures for the public search commands."""
import struct
from F05_helpers import hash_pairs
from F10_helpers import json_set


def search_rows(c, *args, timeout=None):
    reply = c.execute(*args, timeout=timeout)
    assert isinstance(reply, list) and reply and isinstance(reply[0], int), reply
    assert len(reply) == 1 + 2 * reply[0], reply
    rows = [(reply[i], hash_pairs(reply[i + 1])) for i in range(1, len(reply), 2)]
    assert all(isinstance(key, bytes) for key, _ in rows), reply
    assert len({key for key, _ in rows}) == len(rows), reply
    return rows


def search_ids(c, *args, timeout=None):
    return [key for key, fields in search_rows(c, *args, timeout=timeout)]


def vector_index(c, name, metric, epsilon=None, *, dimension=2):
    options = ['TYPE', 'FLOAT64', 'DIM', dimension, 'DISTANCE_METRIC', metric]
    if epsilon is not None:
        options += ['EPSILON', epsilon]
    assert c.execute('FT.CREATE', name, 'ON', 'JSON', 'PREFIX', 1, name + ':',
                     'SCHEMA', 'tag', 'TAG', 'n', 'NUMERIC', 'v', 'VECTOR',
                     'HNSW', len(options), *options) == b'OK'


def vector_docs(c, name, vectors):
    for i, vector in enumerate(vectors):
        json_set(c, f'{name}:{i}', {'v': vector, 'tag': 'yes' if i % 2 == 0 else 'no', 'n': i})


def vector_blob(vector):
    return struct.pack('<' + 'd' * len(vector), *vector)


def restart_search_server(server):
    """Require clean shutdown, allowing storage cleanup under shared-host load."""
    return server.restart(shutdown_timeout=30)
