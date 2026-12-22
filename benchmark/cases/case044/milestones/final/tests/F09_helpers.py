# feature: F09
"""Direct readers for public stream RESP records."""
import re


def stream_id(value):
    assert isinstance(value, bytes) and re.fullmatch(rb'[0-9]+-[0-9]+', value), value
    return tuple(map(int, value.split(b'-')))


def stream_fields(reply):
    assert isinstance(reply, list) and len(reply) % 2 == 0, reply
    result = dict(zip(reply[::2], reply[1::2]))
    assert len(result) * 2 == len(reply), reply
    return result


def stream_seed(client, key='s', count=5):
    entries = [[f'{i}-0'.encode(), [b'f', str(i).encode()]] for i in range(1, count + 1)]
    for identifier, fields in entries:
        assert client.execute('XADD', key, identifier, *fields) == identifier
    return entries


def group_read(client, consumer, position='>', *, key='s', group='g', count=100, noack=False):
    args = ['XREADGROUP', 'GROUP', group, consumer, 'COUNT', count]
    if noack:
        args.append('NOACK')
    return client.execute(*args, 'STREAMS', key, position)


def assert_no_new_delivery(reply, key=b's'):
    """A '>' group read with nothing new delivers no entry: the reply may omit the stream's row or carry it
    with an empty entry array (the Contract's XREADGROUP reply allows both)."""
    assert reply in ([], [[key, []]]), reply


def stream_pending(client, *, key='s', group='g'):
    # A finite public stream bound avoids the original's multi-group '+'
    # scan bug while still covering every possible pending ID in this stream.
    end = stream_fields(client.execute('XINFO', 'STREAM', key))[b'last-generated-id']
    reply = client.execute('XPENDING', key, group, '-', end, 100)
    assert isinstance(reply, list), reply
    result = {}
    for row in reply:
        assert isinstance(row, list) and len(row) == 4, row
        identifier, owner, idle, deliveries = row
        stream_id(identifier)
        assert isinstance(owner, bytes) and isinstance(idle, int) and idle >= 0, row
        assert isinstance(deliveries, int) and deliveries >= 1, row
        assert identifier not in result, reply
        result[identifier] = (owner, idle, deliveries)
    return result
