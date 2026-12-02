# feature: F18
"""Externally managed topology, routing, replica reads, transfers and reset."""
import os

from F01_helpers import Server, error_code
from F17_helpers import await_link, await_reply, replication_info
from F18_helpers import (NODE_IDS, cluster, cluster_info, moved, redis_slot,
                         slot_key, slot_rows, topology)
from _helpers import wait_until


def test_f18_t01():
    with Server() as standalone, standalone.client() as plain:
        assert plain.execute('PING') == b'PONG'
        for command in [('CLUSTER', 'NODES'), ('CLUSTERX', 'VERSION'),
                        ('CLUSTER', 'KEYSLOT', 'key')]:
            error_code(plain.execute(*command))
    with Server({'cluster-enabled': 'yes'}) as unassigned, unassigned.client() as c:
        assert c.execute('PING') == b'PONG'
        assert isinstance(c.execute('INFO', 'server'), bytes)
        error_code(c.execute('CLUSTER', 'NODES'), b'CLUSTERDOWN')
    with cluster(('0-8191', '8192-16383', ''), replica=0) as (servers, clients, nodes):
        info = cluster_info(clients[0])
        assert info['cluster_state'] == 'ok'
        assert int(info['cluster_slots_assigned']) == 16384
        assert int(info['cluster_known_nodes']) == 3
        rows = slot_rows(clients[0])
        assert set(rows) == set(range(16384))
        for slot in range(16384):
            owner = 0 if slot < 8192 else 1
            replicas = {(b'127.0.0.1', servers[2].port, NODE_IDS[2].encode())} if owner == 0 else set()
            assert rows[slot] == ([b'127.0.0.1', servers[owner].port, NODE_IDS[owner].encode()], replicas)
        records = {line.split()[0]: line.split() for line in clients[0].execute('CLUSTER', 'NODES').splitlines()}
        for i in range(3):
            assert (b'slave' if i == 2 else b'master') in records[NODE_IDS[i].encode()][2].split(b',')
        assert records[NODE_IDS[2].encode()][3] == NODE_IDS[0].encode()
        key = slot_key(0, 8191)
        assert clients[0].execute('SET', key, 'owned') == b'OK'
        moved(clients[1].execute('GET', key), key, servers[0])
        # A primary with no assigned slots can still serve keyless inspection.
        empty_nodes = topology(servers, ('0-8191', '8192-16383', ''))
        assert clients[2].execute('CLUSTERX', 'SETNODES', empty_nodes, 2) == b'OK'
        assert clients[2].execute('PING') == b'PONG'
        assert isinstance(clients[2].execute('INFO', 'server'), bytes)


def test_f18_t02():
    with cluster(('0-7000', '9000-16383')) as (servers, clients, nodes):
        keys = [b'123456789', b'plain', b'a{shared}b', b'other{shared}',
                b'{}empty', b'prefix{unfinished', b'\x00\xff{binary\x00}\xfe',
                b'{outer{inner}end}', b'foo{{bar}}zap']
        keys += [slot_key(0), slot_key(7000), slot_key(9000), slot_key(16383), slot_key(8000)]
        for number, key in enumerate(keys):
            slot = redis_slot(key)
            assert clients[0].execute('CLUSTER', 'KEYSLOT', key) == slot
            if 7000 < slot < 9000:
                for client in clients:
                    error_code(client.execute('GET', key), b'CLUSTERDOWN')
                continue
            owner = 0 if slot <= 7000 else 1
            value = f'value-{number}'.encode()
            assert clients[owner].execute('SET', key, value) == b'OK'
            assert clients[owner].execute('GET', key) == value
            moved(clients[1 - owner].execute('GET', key), key, servers[owner])
            moved(clients[1 - owner].execute('SET', key, 'wrong'), key, servers[owner])
            assert clients[owner].execute('GET', key) == value


def test_f18_t03():
    with cluster() as (servers, clients, nodes):
        c, remote = clients
        first, second, other = slot_key(0), slot_key(1), slot_key(16383)
        for key in (first, second):
            assert c.execute('SET', key, 'kept') == b'OK'
        for command in [('MGET', first, second), ('DEL', first, second),
                        ('MSET', first, 'bad', second, 'bad')]:
            error_code(c.execute(*command), b'CROSSSLOT')
            assert [c.execute('GET', key) for key in (first, second)] == [b'kept', b'kept']
        owner = c if redis_slot(b'{tag}a') < 8192 else remote
        assert owner.execute('MSET', '{tag}a', 'one', '{tag}b', 'two') == b'OK'
        assert owner.execute('MGET', '{tag}a', '{tag}b') == [b'one', b'two']
        assert c.execute('MULTI') == b'OK'
        for key, value in [(first, 'local-a'), (second, 'local-b')]:
            assert c.execute('SET', key, value) == b'QUEUED'
        assert c.execute('EXEC') == [b'OK', b'OK']
        assert [c.execute('GET', key) for key in (first, second)] == [b'local-a', b'local-b']
        assert remote.execute('SET', other, 'remote-kept') == b'OK'
        assert c.execute('MULTI') == b'OK'
        assert c.execute('SET', first, 'forbidden') == b'QUEUED'
        moved(c.execute('SET', other, 'forbidden'), other, servers[1])
        error_code(c.execute('EXEC'), b'EXECABORT')
        assert c.execute('GET', first) == b'local-a'
        assert remote.execute('GET', other) == b'remote-kept'
        assert c.execute('MULTI') == b'OK'
        error_code(c.execute('MGET', first, second), b'CROSSSLOT')
        error_code(c.execute('EXEC'), b'EXECABORT')


def test_f18_t04():
    with cluster(('0-16383', ''), replica=0) as (servers, clients, nodes):
        primary, replica = clients
        await_link(replica)
        key = b'{replica}value'
        assert primary.execute('SET', key, 'generation-one') == b'OK'
        with servers[1].client() as a, servers[1].client() as b:
            for client in (a, b):
                moved(client.execute('GET', key), key, servers[0])
            assert a.execute('READONLY') == b'OK'
            await_reply(a, ('GET', key), b'generation-one')
            moved(b.execute('GET', key), key, servers[0])
            assert b.execute('READONLY') == b'OK'
            await_reply(b, ('GET', key), b'generation-one')
            assert a.execute('READWRITE') == b'OK'
            moved(a.execute('GET', key), key, servers[0])
            assert primary.execute('SET', key, 'generation-two') == b'OK'
            await_reply(b, ('GET', key), b'generation-two')
            for client in (a, b):
                moved(client.execute('SET', key, 'forbidden'), key, servers[0])
            assert primary.execute('GET', key) == b'generation-two'
            assert b.execute('READWRITE') == b'OK'
            moved(b.execute('GET', key), key, servers[0])


def test_f18_t05():
    with cluster() as (servers, clients, nodes):
        source, target = clients
        tag = slot_key(0, 8191)
        prefix = b'{' + tag + b'}'
        string, items, mapping, expiring = [prefix + suffix for suffix in (b's', b'l', b'h', b'e')]
        keep = slot_key((redis_slot(tag) + 1) % 8192)
        assert source.execute('SET', string, b'\x00migrated\xff') == b'OK'
        # Preserve a payload beyond a single page of collection entries. The
        # separate active-transfer test deletes its payload before completion.
        values = [b'first', b'second', b'third'] + [
            i.to_bytes(4, 'big') + os.urandom(1020) for i in range(1040)]
        assert source.execute('RPUSH', items, *values) == len(values)
        assert source.execute('HSET', mapping, 'a', 'one', 'b', 'two') == 2
        assert source.execute('SET', expiring, 'deadline', 'PX', 120000) == b'OK'
        deadline = source.execute('PEXPIRETIME', expiring)
        assert source.execute('SET', keep, 'unrelated') == b'OK'
        assert source.execute('CLUSTERX', 'MIGRATE', redis_slot(tag), NODE_IDS[1], 'SYNC', 30, timeout=35) == b'OK'
        assert cluster_info(source)['migrating_state'] == 'success'
        moved(source.execute('GET', string), string, servers[1])
        assert target.execute('GET', string) == b'\x00migrated\xff'
        observed = target.execute('LRANGE', items, 0, -1)
        assert isinstance(observed, list) and len(observed) == len(values)
        for position, (actual, expected) in enumerate(zip(observed, values)):
            assert actual == expected, position
        row = target.execute('HGETALL', mapping)
        assert dict(zip(row[::2], row[1::2])) == {b'a': b'one', b'b': b'two'}
        assert target.execute('GET', expiring) == b'deadline'
        assert target.execute('PEXPIRETIME', expiring) == deadline
        assert source.execute('GET', keep) == b'unrelated'
        assert target.execute('SET', string, 'new-owner') == b'OK'
        moved(source.execute('SET', string, 'old-owner'), string, servers[1])
        assert target.execute('GET', string) == b'new-owner'


def test_f18_t06():
    with cluster() as (servers, clients, nodes):
        source, target = clients
        key = slot_key(1)
        assert source.execute('SET', key, 'source-original') == b'OK'
        # The import connection may stage data; other clients still follow ownership.
        assert target.execute('CLUSTER', 'IMPORT', 1, 0) == b'OK'
        assert cluster_info(target)['import_state'] == 'start'
        error_code(target.execute('CLUSTER', 'RESET', 'HARD'))  # empty but active
        assert target.execute('SET', key, 'partial') == b'OK'
        assert target.execute('GET', key) == b'partial'
        with servers[1].client() as observer:
            moved(observer.execute('GET', key), key, servers[0])
        assert target.execute('CLUSTER', 'IMPORT', 1, 2) == b'OK'
        assert cluster_info(target)['import_state'] == 'error'
        assert source.execute('GET', key) == b'source-original'
        with servers[1].client() as observer:
            moved(observer.execute('GET', key), key, servers[0])
        # Make the destination the owner only after failure, exposing any leaked partial data.
        for c in clients:
            assert c.execute('CLUSTERX', 'SETSLOT', 1, 'NODE', NODE_IDS[1], 2) == b'OK'
        assert target.execute('GET', key) is None
        assert target.execute('SET', key, 'fresh') == b'OK'
        assert target.execute('GET', key) == b'fresh'

    with cluster() as (servers, clients, nodes):
        source, target = clients
        # A rate-limited real transfer creates an observable active interval.
        active_key = slot_key(2)
        assert source.execute('CONFIG', 'SET', 'migrate-batch-size-kb', 1) == b'OK'
        assert source.execute('CONFIG', 'SET', 'migrate-batch-rate-limit-mb', 1) == b'OK'
        payload = b'x' * 1024
        assert source.execute('RPUSH', active_key, *([payload] * 4096)) == 4096
        assert source.execute('CLUSTERX', 'MIGRATE', 2, NODE_IDS[1]) == b'OK'
        assert cluster_info(source)['migrating_state'] == 'start'
        # Remove all live source data while its snapshot is still transferring,
        # so the populated-database reset guard cannot mask a missing transfer guard.
        assert source.execute('DEL', active_key) == 1
        assert source.execute('KEYS', '*') == []
        assert cluster_info(source)['migrating_state'] == 'start'
        error_code(source.execute('CLUSTER', 'RESET', 'HARD'))
        wait_until(lambda remaining: cluster_info(source)['migrating_state'] == 'success',
                   timeout=45, description='completed active migration')
        assert target.execute('LLEN', active_key) == 0
        assert target.execute('GET', active_key) is None
        assert target.execute('SET', active_key, 'after-transfer') == b'OK'
        assert target.execute('GET', active_key) == b'after-transfer'
        moved(source.execute('GET', active_key), active_key, servers[1])


def test_f18_t07():
    with cluster() as (servers, clients, nodes):
        c = clients[0]
        key, remote_key = slot_key(0), slot_key(16383)
        assert c.execute('SET', key, 'persistent') == b'OK'
        servers[0].restart()
        with servers[0].client() as restored:
            assert restored.execute('CLUSTERX', 'VERSION') == b'1'
            assert restored.execute('GET', key) == b'persistent'
            moved(restored.execute('GET', remote_key), remote_key, servers[1])
            for invalid_id in ('short', 'n' * 41):
                error_code(restored.execute('CLUSTERX', 'SETNODEID', invalid_id))
            assert restored.execute('CLUSTERX', 'SETNODES', nodes, 3) == b'OK'
            conflict = topology(servers, ('0-9000', '8192-16383'))
            error_code(restored.execute('CLUSTERX', 'SETNODES', conflict, 4))
            invalid = nodes.replace(NODE_IDS[1], 'short')
            error_code(restored.execute('CLUSTERX', 'SETNODES', invalid, 4))
            changed = topology(servers, ('8192-16383', '0-8191'))
            error_code(restored.execute('CLUSTERX', 'SETNODES', changed, 2))
            assert restored.execute('CLUSTERX', 'VERSION') == b'3'
            assert restored.execute('GET', key) == b'persistent'
            assert restored.execute('CLUSTERX', 'SETNODES', changed, 2, 'FORCE') == b'OK'
            assert restored.execute('CLUSTERX', 'VERSION') == b'2'
            moved(restored.execute('GET', key), key, servers[1])
            assert restored.execute('SET', remote_key, 'forced-owner') == b'OK'
            assert restored.execute('GET', remote_key) == b'forced-owner'
            # Explicit force also replaces an equal version.
            assert restored.execute('CLUSTERX', 'SETNODES', nodes, 2, 'FORCE') == b'OK'
            assert restored.execute('GET', key) == b'persistent'


def test_f18_t08():
    with cluster() as (servers, clients, nodes):
        c = clients[0]
        key = slot_key(0)
        assert c.execute('SET', key, 'retained') == b'OK'
        error_code(c.execute('CLUSTER', 'RESET', 'HARD'))
        assert c.execute('GET', key) == b'retained'
        assert c.execute('CLUSTERX', 'VERSION') == b'1'
        assert c.execute('FLUSHALL') == b'OK'
        assert c.execute('CLUSTER', 'RESET', 'HARD') == b'OK'
        error_code(c.execute('CLUSTER', 'NODES'), b'CLUSTERDOWN')
        error_code(c.execute('GET', key), b'CLUSTERDOWN')
        new_id = 'node-' + 'z' * 35
        assert len(new_id) == 40
        assert c.execute('CLUSTERX', 'SETNODEID', new_id) == b'OK'
        assert c.execute('CLUSTERX', 'SETNODES', f'{new_id} 127.0.0.1 {servers[0].port} master - 0-16383', 1) == b'OK'
        assert c.execute('SET', key, 'new-topology') == b'OK'
        assert c.execute('GET', key) == b'new-topology'
        rows = slot_rows(c)
        assert set(rows) == set(range(16384))
        assert all(owner == [b'127.0.0.1', servers[0].port, new_id.encode()] and not replicas
                   for owner, replicas in rows.values())
    with cluster(('0-16383', ''), replica=0) as (servers, clients, nodes):
        await_link(clients[1])
        assert clients[1].execute('ROLE')[0] == b'slave'
        assert clients[1].execute('CLUSTER', 'RESET', 'HARD') == b'OK'
        assert clients[1].execute('ROLE')[0] == b'master'
        assert replication_info(clients[1])['role'] == 'master'
