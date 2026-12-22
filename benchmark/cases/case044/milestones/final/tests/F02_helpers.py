# feature: F02
"""Authentication and public namespace records, reusable by later features."""
from contextlib import contextmanager

from F01_helpers import error_code


@contextmanager
def authenticated_client(server, token):
    with server.client() as client:
        assert client.execute("AUTH", token) == b"OK"
        yield client


def add_namespace(admin, name, token):
    assert admin.execute("NAMESPACE", "ADD", name, token) == b"OK"
    expected = token.encode() if isinstance(token, str) else token
    assert admin.execute("NAMESPACE", "GET", name) == expected


def namespace_records(admin):
    reply = admin.execute("NAMESPACE", "GET", "*")
    assert isinstance(reply, list) and len(reply) % 2 == 0, reply
    records = {}
    for name, token in zip(reply[::2], reply[1::2]):
        assert isinstance(name, bytes) and isinstance(token, bytes), reply
        assert name not in records, reply
        records[name] = token
    return records


def rejected_auth(server, token):
    with server.client() as client:
        error_code(client.execute("AUTH", token))
        error_code(client.execute("GET", "auth-probe"), b"NOAUTH")
