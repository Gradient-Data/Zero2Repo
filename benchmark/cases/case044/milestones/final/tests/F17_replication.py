# feature: F17
"""Acceptance observations of replication, promotion, acknowledgments and namespaces."""
import select
import time

from _helpers import wait_until
from F01_helpers import Server, config_value, error_code
from F02_helpers import authenticated_client, add_namespace, namespace_records, rejected_auth
from F03_helpers import keyspace_cases, seed_case, poll_page
from F17_helpers import replication_info, await_link, follow, await_reply, await_case, assert_unlinked, ReplicationRelay


def test_f17_t01():
    with Server() as source, Server() as replica, source.client() as m, replica.client() as r:
        cases = keyspace_cases()
        saved = [seed_case(m, case) for case in cases]
        deadline = time.time_ns() // 1_000_000 + 300_000
        assert m.execute('SET', 'deadline', 'kept') == b'OK'
        assert m.execute('PEXPIREAT', 'deadline', deadline) == 1
        assert m.execute('SET', 'deleted', 'before') == b'OK'
        follow(r, source)
        for case, expected in zip(cases, saved):
            await_case(r, case, expected)
        await_reply(r, ('GET', 'deleted'), b'before')
        await_reply(r, ('PEXPIRETIME', 'deadline'), deadline)
        assert m.execute('SET', 'string', b'changed\x00\xff') == b'OK'
        assert m.execute('HSET', 'hash', 'later', 'field') == 1
        assert m.execute('DEL', 'deleted') == 1
        next_deadline = deadline + 60_000
        assert m.execute('PEXPIREAT', 'deadline', next_deadline) == 1
        await_reply(r, ('GET', 'string'), b'changed\x00\xff')
        await_reply(r, ('HGET', 'hash', 'later'), b'field')
        await_reply(r, ('GET', 'deleted'), None)
        await_reply(r, ('PEXPIRETIME', 'deadline'), next_deadline)
        assert r.execute('GET', 'deadline') == b'kept'


def test_f17_t02():
    with Server() as source, Server() as replica:
        with source.client() as m, replica.client() as r:
            assert m.execute('MSET', 'retained', 'original', 'removed', 'present') == b'OK'
            follow(r, source)
            await_reply(r, ('GET', 'removed'), b'present')
            assert r.execute('CONFIG', 'REWRITE') == b'OK'
            result = replica.process.stop()
            assert result.returncode == 0, result
            assert m.execute('SET', 'retained', 'during-outage') == b'OK'
            assert m.execute('SET', 'new', 'during-outage') == b'OK'
            assert m.execute('DEL', 'removed') == 1
        replica.process.start()
        replica.ready()
        with source.client() as m, replica.client() as r:
            await_link(r)
            await_reply(r, ('MGET', 'retained', 'new', 'removed'),
                        [b'during-outage', b'during-outage', None])
            assert m.execute('SET', 'new', 'after-reconnect') == b'OK'
            await_reply(r, ('GET', 'new'), b'after-reconnect')
            result = source.process.stop()
            assert result.returncode == 0, result
            await_link(r, 'down')
            source.process.start()
            source.ready()
            await_link(r)
        with source.client() as m, replica.client() as r:
            assert m.execute('SET', 'retained', 'after-source-restart') == b'OK'
            await_reply(r, ('GET', 'retained'), b'after-source-restart')
            assert r.execute('GET', 'new') == b'after-reconnect'


def test_f17_t03():
    # Public, bounded gap setup validated on the baseline: disable retained
    # history, stop the replica, then synchronously flush intervening writes.
    # Read the source's own feed cursor; never equate source/replica offsets.
    with Server({'rocksdb.wal_ttl_seconds': '0',
                 'rocksdb.wal_size_limit_mb': '0'}) as source, Server() as replica:
        cases = keyspace_cases()
        with source.client() as m, replica.client() as r:
            saved = [seed_case(m, case) for case in cases]
            deadline = time.time_ns() // 1_000_000 + 300_000
            assert m.execute('MSET', 'removed-in-gap', 'old', 'expires-in-gap', 'kept') == b'OK'
            assert m.execute('PEXPIREAT', 'expires-in-gap', deadline) == 1
            follow(r, source)
            await_reply(r, ('GET', 'removed-in-gap'), b'old')
            for case, expected in zip(cases, saved):
                await_case(r, case, expected)
            # Consume a source-issued continuation rather than invent a position.
            _, cursor, _ = poll_page(m, 0, 1000)
            assert poll_page(m, cursor, 1000)[2] == []
            assert r.execute('CONFIG', 'REWRITE') == b'OK'
            result = replica.process.stop()
            assert result.returncode == 0, result
            assert m.execute('SET', 'string', b'replaced-in-gap\x00\xff') == b'OK'
            saved[0] = b'replaced-in-gap\x00\xff'
            assert m.execute('DEL', 'removed-in-gap') == 1
            assert poll_page(m, cursor, 1000)[2] == [
                (b'default', [b'SET', b'string', b'replaced-in-gap\x00\xff']),
                (b'default', [b'DEL', b'removed-in-gap']),
            ]
            for index in range(4):
                assert m.execute('SET', f'new-in-gap-{index}', f'value-{index}') == b'OK'
                assert m.execute('FLUSHMEMTABLE', timeout=120) == b'OK'
            # This is a setup precondition, not evidence from a self-reported
            # full-sync counter: the previously valid history is unavailable.
            error_code(m.execute('POLLUPDATES', cursor, 'MAX', 1000, 'FORMAT', 'RESP'))
        source.restart()
        with source.client() as m:
            error_code(m.execute('POLLUPDATES', cursor, 'MAX', 1000, 'FORMAT', 'RESP'))
        replica.process.start()
        replica.ready()
        with source.client() as m, replica.client() as r:
            # Link state and restored contents are separate observations.
            await_link(r)
            for case, expected in zip(cases, saved):
                await_case(r, case, expected)
            await_reply(r, ('GET', 'removed-in-gap'), None)
            await_reply(r, ('GET', 'expires-in-gap'), b'kept')
            await_reply(r, ('PEXPIRETIME', 'expires-in-gap'), deadline)
            for index in range(4):
                await_reply(r, ('GET', f'new-in-gap-{index}'), f'value-{index}'.encode())
            assert m.execute('SET', 'after-full-recovery', 'incremental') == b'OK'
            await_reply(r, ('GET', 'after-full-recovery'), b'incremental')
            assert m.execute('HSET', 'hash', 'post-recovery', 'field') == 1
            await_reply(r, ('HGET', 'hash', 'post-recovery'), b'field')


def test_f17_t04():
    with Server() as source, Server() as replica, source.client() as m, replica.client() as r:
        assert replication_info(m)['role'] == 'master'
        assert m.execute('ROLE')[0] == b'master'
        assert m.execute('SET', 'preserved', 'snapshot') == b'OK'
        follow(r, source, 'SLAVEOF')
        await_reply(r, ('GET', 'preserved'), b'snapshot')
        info = replication_info(r)
        assert info['role'] == 'slave' and info['master_link_status'] == 'up'
        assert info['master_host'] == '127.0.0.1' and int(info['master_port']) == source.port
        role = r.execute('ROLE')
        assert role[:4] == [b'slave', b'127.0.0.1', str(source.port).encode(), b'connected']
        result = source.process.stop()
        assert result.returncode == 0, result
        await_link(r, 'down')
        assert_unlinked(r, .2)
        assert r.execute('REPLICAOF', 'NO', 'ONE') == b'OK'
        assert r.execute('ROLE')[0] == b'master'
        assert replication_info(r)['role'] == 'master'
        assert r.execute('GET', 'preserved') == b'snapshot'
        assert r.execute('SET', 'preserved', 'promoted') == b'OK'
        source.process.start()
        source.ready()
        with source.client() as fresh:
            assert fresh.execute('GET', 'preserved') == b'snapshot'
            assert fresh.execute('SET', 'preserved', 'source-independent') == b'OK'
            assert r.execute('GET', 'preserved') == b'promoted'
            assert r.execute('SET', 'independent', 'replica-only') == b'OK'
            assert fresh.execute('GET', 'independent') is None


def test_f17_t05():
    with Server({'requirepass': 'upstream-secret', 'db-name': 'matching'}) as source, \
            Server({'masterauth': 'upstream-secret', 'db-name': 'matching'}) as replica, \
            authenticated_client(source, 'upstream-secret') as m, replica.client() as r:
        assert m.execute('SET', 'policy', 'source-value') == b'OK'
        follow(r, source)
        await_reply(r, ('GET', 'policy'), b'source-value')
        assert config_value(r, 'slave-read-only') == b'yes'
        error_code(r.execute('SET', 'policy', 'forbidden'), b'READONLY')
        assert r.execute('GET', 'policy') == b'source-value'
        assert r.execute('CONFIG', 'SET', 'slave-read-only', 'no') == b'OK'
        assert r.execute('SET', 'local', 'permitted') == b'OK'
        assert r.execute('GET', 'local') == b'permitted'
        assert m.execute('GET', 'local') is None
        assert r.execute('CONFIG', 'SET', 'slave-read-only', 'yes') == b'OK'
        error_code(r.execute('DEL', 'policy'), b'READONLY')
        assert r.execute('GET', 'policy') == b'source-value'
        # Each invalid upstream has the same reachable source and a healthy control.
        for settings in ({'masterauth': 'wrong-secret', 'db-name': 'matching'},
                         {'masterauth': 'upstream-secret', 'db-name': 'different'}):
            with Server(settings) as invalid, invalid.client() as bad:
                assert bad.execute('REPLICAOF', '127.0.0.1', source.port) == b'OK'
                assert_unlinked(bad)
                assert bad.execute('GET', 'policy') is None
                error_code(bad.execute('SET', 'policy', 'forbidden'), b'READONLY')
                assert m.execute('GET', 'policy') == b'source-value'
        # Recover the authentication variant through its public configuration.
        with Server({'masterauth': 'wrong-secret', 'db-name': 'matching'}) as invalid, invalid.client() as bad:
            assert bad.execute('REPLICAOF', '127.0.0.1', source.port) == b'OK'
            assert_unlinked(bad, .2)
            assert bad.execute('CONFIG', 'SET', 'masterauth', 'upstream-secret') == b'OK'
            await_link(bad)
            await_reply(bad, ('GET', 'policy'), b'source-value')


def test_f17_t06():
    with Server() as source, Server() as replica, source.client() as m, \
            source.client() as ordinary, replica.client() as r, ReplicationRelay(source) as relay:
        assert ordinary.execute('PING') == b'PONG'
        assert m.execute('SET', 'ack', 'no-replica') == b'OK'
        started = time.monotonic()
        assert m.execute('WAIT', 1, 150, timeout=5) == 0
        assert time.monotonic() - started >= .1, 'returned before the requested timeout'
        # The original deliberately rejects zero requested replicas (ledger PRD request).
        error_code(m.execute('WAIT', 0, 0))
        follow(r, relay)
        assert m.execute('SET', 'ack', 'one-replica') == b'OK'
        assert m.execute('WAIT', 1, 5000, timeout=10) == 1
        assert r.execute('GET', 'ack') == b'one-replica'
        assert m.execute('WAIT', 2, 150, timeout=5) == 1
        # Hold all replica-to-source bytes, keeping the live connection open.
        relay.pause()
        try:
            assert replication_info(m)['connected_slaves'] == '1'
            assert m.execute('SET', 'ack', 'not-yet-acknowledged') == b'OK'
            assert m.execute('WAIT', 1, 200, timeout=5) == 0
            # No writes on this client: wait still targets the latest server position.
            assert ordinary.execute('WAIT', 1, 200, timeout=5) == 0
        finally:
            relay.resume()
        assert m.execute('WAIT', 1, 5000, timeout=10) == 1
        assert r.execute('GET', 'ack') == b'not-yet-acknowledged'
        assert ordinary.execute('WAIT', 1, 5000, timeout=10) == 1
        assert r.execute('REPLICAOF', 'NO', 'ONE') == b'OK'
        wait_until(lambda remaining: replication_info(m, remaining)['connected_slaves'] == '0',
                   timeout=10, description='detached replica connection removed')
        assert m.execute('SET', 'ack', 'await-later-replica') == b'OK'
        m.send('WAIT', 1, 0)
        assert not select.select([m.socket], [], [], .3)[0], 'zero timeout returned without an acknowledgment'
        # The same blocked request completes when an actual replica catches up.
        follow(r, relay)
        assert m.read_reply(timeout=30) == 1
        assert r.execute('GET', 'ack') == b'await-later-replica'
        assert m.execute('SET', 'ack', 'next-position') == b'OK'
        assert m.execute('WAIT', 1, 5000, timeout=10) == 1
        assert r.execute('GET', 'ack') == b'next-position'


def test_f17_t07():
    with Server({'requirepass': 'source-secret'}) as source, \
            Server({'requirepass': 'replica-secret', 'masterauth': 'source-secret'}) as replica, \
            authenticated_client(source, 'source-secret') as m, \
            authenticated_client(replica, 'replica-secret') as r:
        assert config_value(m, 'repl-namespace-enabled') == b'no'
        assert config_value(r, 'repl-namespace-enabled') == b'no'
        follow(r, source)
        add_namespace(m, 'tenant', 'old-token')
        assert m.execute('SET', 'barrier', 'default-mode') == b'OK'
        await_reply(r, ('GET', 'barrier'), b'default-mode')
        assert namespace_records(r) == {b'__namespace': b'replica-secret'}
        rejected_auth(replica, 'old-token')
        assert m.execute('NAMESPACE', 'DEL', 'tenant') == b'OK'
        assert m.execute('CONFIG', 'SET', 'repl-namespace-enabled', 'yes') == b'OK'
        assert r.execute('CONFIG', 'SET', 'repl-namespace-enabled', 'yes') == b'OK'
        add_namespace(m, 'tenant', 'old-token')
        with authenticated_client(source, 'old-token') as tenant:
            assert tenant.execute('SET', 'private', 'tenant-data') == b'OK'
        wait_until(lambda remaining: namespace_records(r) == {b'__namespace': b'replica-secret', b'tenant': b'old-token'},
                   timeout=30, description='replicated namespace definition')
        with authenticated_client(replica, 'old-token') as tenant:
            await_reply(tenant, ('GET', 'private'), b'tenant-data')
        assert config_value(r, 'masterauth') == b'source-secret'
        for command in [('NAMESPACE', 'ADD', 'local', 'local-token'),
                        ('NAMESPACE', 'SET', 'tenant', 'local-token'),
                        ('NAMESPACE', 'DEL', 'tenant')]:
            error_code(r.execute(*command))
            assert namespace_records(r) == {b'__namespace': b'replica-secret', b'tenant': b'old-token'}
        error_code(r.execute('CONFIG', 'SET', 'repl-namespace-enabled', 'no'))
        assert config_value(r, 'repl-namespace-enabled') == b'yes'
        assert m.execute('NAMESPACE', 'SET', 'tenant', 'new-token') == b'OK'
        wait_until(lambda remaining: namespace_records(r) == {b'__namespace': b'replica-secret', b'tenant': b'new-token'},
                   timeout=30, description='replicated token rotation')
        rejected_auth(replica, 'old-token')
        with authenticated_client(replica, 'new-token') as tenant:
            assert tenant.execute('GET', 'private') == b'tenant-data'
        assert m.execute('NAMESPACE', 'DEL', 'tenant') == b'OK'
        wait_until(lambda remaining: namespace_records(r) == {b'__namespace': b'replica-secret'}, timeout=30,
                   description='replicated namespace deletion')
        rejected_auth(replica, 'new-token')
        assert config_value(r, 'masterauth') == b'source-secret'
        assert m.execute('SET', 'barrier', 'after-namespace-changes') == b'OK'
        await_reply(r, ('GET', 'barrier'), b'after-namespace-changes')
