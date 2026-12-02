# feature: F16
"""Acknowledged RESP2 subscriptions and bounded, healthy quiet observations."""
import select
from collections import Counter


def subscription_ack(client, command, name, count):
    assert client.execute(command, name) == [command.lower().encode(), name, count]


def subscription_quiet(client):
    """Check both buffered replies and socket arrivals, with live PING barriers.

    No read timeout is converted to absence. EOF, malformed frames and errors
    fail via the RESP reader or the exact PING reply assertion.
    """
    for _ in range(2):
        assert client.execute('PING', b'f16-barrier') == b'f16-barrier'
        readable, _, _ = select.select([client.socket], [], [], 0.2)
        if readable:
            raise AssertionError(f'unexpected subscription frame: {client.read_reply()!r}')
    assert client.execute('PING', b'f16-end') == b'f16-end'


def notification_pair(client, key, event):
    """Assert both notification carriers without pinning their relative order."""
    notification_events(client, [(key, event)])


def notification_events(client, events):
    """Read the exact event multiset without imposing cross-carrier ordering."""
    patterns = (b'__keyspace@0__:*', b'__keyevent@0__:*')
    expected = []
    for key, event in events:
        expected.extend([(b'pmessage', patterns[0], b'__keyspace@0__:' + key, event),
                         (b'pmessage', patterns[1], b'__keyevent@0__:' + event, key)])
    actual = [tuple(client.read_reply()) for _ in expected]
    assert Counter(actual) == Counter(expected), actual


def notification_subscribe(client):
    subscription_ack(client, 'PSUBSCRIBE', b'__keyspace@0__:*', 1)
    subscription_ack(client, 'PSUBSCRIBE', b'__keyevent@0__:*', 2)


def subscriber_counts(client, subcommand, *channels):
    result = client.execute('PUBSUB', subcommand, *channels)
    assert isinstance(result, list) and len(result) == len(channels) * 2, result
    pairs = list(zip(result[::2], result[1::2]))
    assert len(dict(pairs)) == len(channels), result
    return dict(pairs)
