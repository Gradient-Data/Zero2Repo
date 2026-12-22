# feature: F16
"""Live publications, independent shard state and actual mutation notifications."""
from collections import Counter

from F01_helpers import Server
from F16_helpers import (subscription_ack, subscription_quiet, notification_pair,
                         notification_subscribe, subscriber_counts, notification_events)


def test_f16_t01():
    with Server() as s, s.client() as pub, s.client() as a, s.client() as b:
        channel, pattern = b'news:west', b'news:*'
        assert pub.execute('PUBLISH', channel, b'not-retained') == 0
        subscription_ack(a, 'SUBSCRIBE', channel, 1)
        subscription_ack(a, 'SUBSCRIBE', channel, 1)
        subscription_ack(a, 'PSUBSCRIBE', pattern, 2)
        subscription_ack(b, 'SUBSCRIBE', channel, 1)
        subscription_quiet(a)
        subscription_quiet(b)
        for payload in (b'\x00hello\xff\r\n', b''):
            assert pub.execute('PUBLISH', channel, payload) == 3
            assert Counter(tuple(a.read_reply()) for _ in range(2)) == Counter([
                (b'message', channel, payload), (b'pmessage', pattern, channel, payload)])
            assert b.read_reply() == [b'message', channel, payload]
        assert pub.execute('PUBLISH', b'other', b'no-match') == 0
        subscription_ack(a, 'UNSUBSCRIBE', channel, 1)
        assert pub.execute('MPUBLISH', channel, b'first', b'second') == 4
        assert Counter(tuple(a.read_reply()) for _ in range(2)) == Counter(
            (b'pmessage', pattern, channel, payload) for payload in (b'first', b'second'))
        assert Counter(tuple(b.read_reply()) for _ in range(2)) == Counter(
            (b'message', channel, payload) for payload in (b'first', b'second'))
        subscription_ack(a, 'PUNSUBSCRIBE', pattern, 0)
        subscription_ack(b, 'UNSUBSCRIBE', channel, 0)
        assert pub.execute('PUBLISH', channel, b'after-unsubscribe') == 0
        # With no remaining subscription RESP2 returns an ordinary PONG.
        assert a.execute('PING') == b'PONG'
        assert b.execute('PING') == b'PONG'


def test_f16_t02():
    with Server() as s, s.client() as pub, s.client() as a, s.client() as b, s.client() as shard:
        common, ordinary, sharded = b'shared', b'ordinary-only', b'shard-only'
        subscription_ack(a, 'SUBSCRIBE', common, 1)
        subscription_ack(a, 'SUBSCRIBE', ordinary, 2)
        subscription_ack(b, 'SUBSCRIBE', common, 1)
        subscription_ack(b, 'PSUBSCRIBE', b'pat:*', 2)
        subscription_ack(shard, 'SSUBSCRIBE', common, 1)
        subscription_ack(shard, 'SSUBSCRIBE', sharded, 2)
        assert set(pub.execute('PUBSUB', 'CHANNELS')) == {common, ordinary}
        assert set(pub.execute('PUBSUB', 'CHANNELS', b'ordinary*')) == {ordinary}
        assert set(pub.execute('PUBSUB', 'SHARDCHANNELS')) == {common, sharded}
        assert set(pub.execute('PUBSUB', 'SHARDCHANNELS', b'shard*')) == {sharded}
        assert pub.execute('PUBSUB', 'NUMPAT') == 1
        assert subscriber_counts(pub, 'NUMSUB', common, ordinary, sharded, b'absent') == {
            common: 2, ordinary: 1, sharded: 0, b'absent': 0}
        assert subscriber_counts(pub, 'SHARDNUMSUB', common, ordinary, sharded) == {
            common: 1, ordinary: 0, sharded: 1}
        assert pub.execute('PUBLISH', common, b'normal') == 2
        for client in (a, b):
            assert client.read_reply() == [b'message', common, b'normal']
        subscription_quiet(shard)
        assert pub.execute('PUBLISH', ordinary, b'ordinary-payload') == 1
        assert a.read_reply() == [b'message', ordinary, b'ordinary-payload']
        assert pub.execute('PUBLISH', b'pat:one', b'pattern') == 1
        assert b.read_reply() == [b'pmessage', b'pat:*', b'pat:one', b'pattern']
        subscription_quiet(a)
        subscription_quiet(b)
        subscription_ack(shard, 'SUNSUBSCRIBE', common, 1)
        assert subscriber_counts(pub, 'SHARDNUMSUB', common, sharded) == {common: 0, sharded: 1}
        assert set(pub.execute('PUBSUB', 'SHARDCHANNELS')) == {sharded}
        assert subscriber_counts(pub, 'NUMSUB', common) == {common: 2}
        subscription_quiet(shard)
        subscription_ack(b, 'PUNSUBSCRIBE', b'pat:*', 1)
        assert pub.execute('PUBSUB', 'NUMPAT') == 0


def test_f16_t03():
    with Server() as s, s.client() as writer, s.client() as sub:
        notification_subscribe(sub)
        # Each arm starts with the same absent key and varies only category flags.
        for flags, enabled in [('KE$g', True), ('KE', False)]:
            key = b'category-arm'
            assert writer.execute('CONFIG', 'SET', 'notify-keyspace-events', flags) == b'OK'
            assert writer.execute('SET', key, b'original') == b'OK'
            assert writer.execute('GET', key) == b'original'
            if enabled:
                notification_pair(sub, key, b'set')
            else:
                subscription_quiet(sub)
            assert writer.execute('SET', key, b'rejected', 'NX') is None
            assert writer.execute('GET', key) == b'original'
            assert writer.execute('SET', key + b'-absent', b'rejected', 'XX') is None
            assert writer.execute('GET', key + b'-absent') is None
            subscription_quiet(sub)
            assert writer.execute('DEL', key, key + b'-absent') == 1
            assert writer.execute('GET', key) is None
            if enabled:
                notification_pair(sub, key, b'del')
            assert writer.execute('DEL', key) == 0
            subscription_quiet(sub)
        # Each category can be independently enabled: deletion remains live.
        assert writer.execute('CONFIG', 'SET', 'notify-keyspace-events', 'KEg') == b'OK'
        assert writer.execute('SET', b'category', b'value') == b'OK'
        assert writer.execute('GET', b'category') == b'value'
        subscription_quiet(sub)
        assert writer.execute('DEL', b'category') == 1
        notification_pair(sub, b'category', b'del')
        assert writer.execute('CONFIG', 'SET', 'notify-keyspace-events', 'KE$') == b'OK'
        assert writer.execute('SET', b'category', b'new') == b'OK'
        notification_pair(sub, b'category', b'set')
        assert writer.execute('DEL', b'category') == 1
        assert writer.execute('GET', b'category') is None
        subscription_quiet(sub)


        # Selecting a single channel form must not implicitly enable the other.
        for flags, pattern, channel, payload in [
                ('K$', b'__keyspace@0__:*', b'__keyspace@0__:form', b'set'),
                ('E$', b'__keyevent@0__:*', b'__keyevent@0__:set', b'form')]:
            assert writer.execute('CONFIG', 'SET', 'notify-keyspace-events', flags) == b'OK'
            assert writer.execute('SET', b'form', b'content') == b'OK'
            assert writer.execute('GET', b'form') == b'content'
            assert sub.read_reply() == [b'pmessage', pattern, channel, payload]
            subscription_quiet(sub)
            assert writer.execute('DEL', b'form') == 1
            assert writer.execute('GET', b'form') is None
            subscription_quiet(sub)


def test_f16_t04():
    with Server({'notify-keyspace-events': 'KE$g'}) as s, s.client() as tx, s.client() as observer, s.client() as sub:
        notification_subscribe(sub)
        for completion in ('EXEC', 'DISCARD'):
            assert tx.execute('MULTI') == b'OK'
            for command in [('SET', b'tx-a', b'first'), ('SET', b'tx-b', b'second'), ('DEL', b'tx-a')]:
                assert tx.execute(*command) == b'QUEUED'
            assert observer.execute('MGET', b'tx-a', b'tx-b') == [None, None]
            subscription_quiet(sub)
            assert tx.execute(completion) == ([b'OK', b'OK', 1] if completion == 'EXEC' else b'OK')
            if completion == 'EXEC':
                assert observer.execute('MGET', b'tx-a', b'tx-b') == [None, b'second']
                # The ordering promise is completion versus queued execution;
                # no total order across notification channels is imposed.
                notification_events(sub, [(b'tx-a', b'set'), (b'tx-b', b'set'), (b'tx-a', b'del')])
            else:
                assert observer.execute('MGET', b'tx-a', b'tx-b') == [None, None]
            subscription_quiet(sub)
            # Clear committed state before the otherwise identical discard arm.
            if completion == 'EXEC':
                assert observer.execute('DEL', b'tx-b') == 1
                notification_pair(sub, b'tx-b', b'del')
        assert observer.execute('SET', b'live-after-discard', b'visible') == b'OK'
        assert observer.execute('GET', b'live-after-discard') == b'visible'
        notification_pair(sub, b'live-after-discard', b'set')
