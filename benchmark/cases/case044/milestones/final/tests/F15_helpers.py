# feature: F15
"""Lua public record readers and an independent FIPS SHA-1 oracle."""
import hashlib

from F05_helpers import hash_pairs


def script_identity(source):
    return hashlib.sha1(source).hexdigest().encode()


def function_catalog(client):
    libraries = client.execute('FUNCTION', 'LIST')
    functions = client.execute('FUNCTION', 'LISTFUNC')
    assert isinstance(libraries, list), libraries
    assert isinstance(functions, list), functions
    libs = set()
    for record in libraries:
        fields = hash_pairs(record)
        name = fields[b'library_name']
        assert name not in libs, libraries
        libs.add(name)
    funcs = {}
    for record in functions:
        fields = hash_pairs(record)
        name = fields[b'function_name']
        assert name not in funcs, functions
        funcs[name] = fields[b'from_library']
    return libs, funcs


def function_load(client, source, *, replace=False):
    options = ('REPLACE',) if replace else ()
    reply = client.execute('FUNCTION', 'LOAD', *options, source)
    assert isinstance(reply, bytes), reply
    return reply
