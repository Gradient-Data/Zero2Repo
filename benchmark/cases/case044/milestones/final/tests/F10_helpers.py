# feature: F10
"""JSON command readers that preserve JSON null versus RESP absence."""
import json

from _helpers import parse_json


def json_set(client, key, value, path='$'):
    assert client.execute('JSON.SET', key, path, json.dumps(value)) == b'OK'


def json_get(client, key, *paths):
    # Absence is deliberately not mapped to JSON null by this reader.
    return parse_json(client.execute('JSON.GET', key, *paths))

