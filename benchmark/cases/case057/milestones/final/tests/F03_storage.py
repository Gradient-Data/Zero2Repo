# feature: F03
"""Acceptance observations for durable storage and operator administration."""
import random
import signal
import time

from _helpers import temporary_directory, wait_for
from F01_helpers import config_file
from F03_helpers import (StorageServer, storage_series, send_storage, stored_matrix,
    float_ledger, admin_request, persisted_ranges, import_storage, copy_database,
    exemplars_for, retention_config, wait_inventory, live_ranges,
    allocated_database_bytes, histogram_ledger)


BASE = 1700006400000  # aligned two-hour boundary; fixtures use integer milliseconds.


def test_f03_t01():
    with temporary_directory() as root, StorageServer(root) as server:
        labels = [dict(__name__='storage_float', rack='east', sensor='a'),
                  dict(__name__='storage_float', rack='west', sensor='a'),
                  dict(__name__='storage_float', rack='east', sensor='a', unit='c'),
                  dict(__name__='storage_other', rack='east', sensor='a')]
        inputs = [[(BASE + 123, 1.25), (BASE + 1123, -2.5)],
                  [(BASE + 223, 8)], [(BASE + 323, 13)], [(BASE + 423, 21)]]
        assert send_storage(server, *(storage_series(ls, points) for ls, points in zip(labels, inputs)),
                            storage_series({'__name__': 'storage_hist', 'rack': 'east'},
                                           histograms=[BASE + 523, (BASE + 1523, 4, 1, 2, -3.25)])).status == 204
        assert float_ledger(server, '{__name__=~"storage_float|storage_other"}', BASE, BASE + 2000) == {
            tuple(sorted(ls.items())): points for ls, points in zip(labels, inputs)}
        assert histogram_ledger(server, 'storage_hist', BASE, BASE + 2000) == {
            (('__name__', 'storage_hist'), ('rack', 'east')): [
                (BASE + 523, 6, .75, frozenset({
                    (1, -2, -1, 1), (3, -.001, .001, 2), (0, .5, 1, 3)})),
                (BASE + 1523, 7, -3.25, frozenset({
                    (1, -2, -1, 4), (3, -.001, .001, 1), (0, .5, 1, 2)}))]}



def test_f03_t02():
    for forced in (False, True):
        with temporary_directory() as root:
            with StorageServer(root) as server:
                assert send_storage(server,
                    storage_series({'__name__': 'recovery_float', 'source': 'disk'}, [(BASE + 1, 7), (BASE + 2, -9)]),
                    storage_series({'__name__': 'recovery_hist', 'source': 'disk'}, histograms=[(BASE + 3, 4, 1, 2, -3.25)])).status == 204
                before = stored_matrix(server, '{__name__=~"recovery_.*"}', BASE, BASE + 10)
                assert len(before) == 2
                result = server.process.stop(force=forced, timeout=15)
                assert result.returncode == (-signal.SIGKILL if forced else 0), result
            with StorageServer(root) as recovered:
                assert float_ledger(recovered, 'recovery_float', BASE, BASE + 10) == {
                    (('__name__', 'recovery_float'), ('source', 'disk')): [(BASE + 1, 7), (BASE + 2, -9)]}
                assert histogram_ledger(recovered, 'recovery_hist', BASE, BASE + 10) == {
                    (('__name__', 'recovery_hist'), ('source', 'disk')): [
                        (BASE + 3, 7, -3.25, frozenset({
                            (1, -2, -1, 4), (3, -.001, .001, 1), (0, .5, 1, 2)}))]}


def test_f03_t03():
    with temporary_directory() as root, StorageServer(root) as server:
        labels = {'__name__': 'ordered', 'sensor': 'x'}
        assert send_storage(server, storage_series(labels, [(BASE + 1000, 4)])).status == 204
        assert send_storage(server, storage_series(labels, [(BASE + 1000, 4)])).status == 204
        for timestamp, value in [(BASE + 999, 3), (BASE + 1000, 5)]:
            response = send_storage(server, storage_series(labels, [(timestamp, value)]))
            assert response.status == 400, response.text()
            assert response.body, 'Invalid ingestion must report on the HTTP response channel'
        assert send_storage(server, storage_series(labels, [(BASE + 1001, 6)])).status == 204
        assert float_ledger(server, 'ordered', BASE, BASE + 2000) == {
            tuple(sorted(labels.items())): [(BASE + 1000, 4), (BASE + 1001, 6)]}


def test_f03_t04():
    config = {'storage': {'tsdb': {'out_of_order_time_window': '2s'}}}
    with temporary_directory() as root, StorageServer(root, config) as server:
        a, b = {'__name__': 'late', 'sensor': 'a'}, {'__name__': 'late', 'sensor': 'b'}
        # Both accepted probes below are older than this series' latest sample;
        # the other series sets the stricter, database-wide window boundary.
        assert send_storage(server, storage_series(a, [(BASE, 1), (BASE + 9000, 5)]),
                            storage_series(b, [(BASE + 10000, 9)])).status == 204
        for timestamp, value in [(BASE + 8000, 2), (BASE + 8001, 3)]:
            assert send_storage(server, storage_series(a, [(timestamp, value)])).status == 204
        response = send_storage(server, storage_series(a, [(BASE + 7999, 4)]))
        assert response.status == 400 and response.body, response
        assert float_ledger(server, 'late', BASE, BASE + 11000) == {
            tuple(sorted(a.items())): [(BASE, 1), (BASE + 8000, 2), (BASE + 8001, 3), (BASE + 9000, 5)],
            tuple(sorted(b.items())): [(BASE + 10000, 9)]}


def test_f03_t05():
    # Public import establishes persisted membership before any retention decision.
    # Offsets differ between ranges and the explicit age cuts through a range:
    # sample-based removal would incorrectly split a retained persisted range.
    day = 86400000
    points = [('age_probe', 'all', BASE + d * day + offset, d + offset)
              for d in (0, 1, 14, 15, 16)
              for offset in ((1, 1001, 3600001) if d in (1, 14) else (1, 1001))]
    with temporary_directory() as root:
        source = import_storage(root / 'source', points)
        original = persisted_ranges(source)
        newest = max(r['end'] for r in original)
        for name, policy, age in [('default', None, 15 * day), ('disabled', {'time': '0s'}, 0),
                                  ('explicit', {'time': '49h'}, 49 * 3600000)]:
            target = root / name
            copy_database(source, target)
            expected = [r for r in original if not age or newest - r['end'] < age]
            with StorageServer(target, retention_config(**policy) if policy is not None else None) as server:
                inventory = wait_inventory(server, lambda rows: {r['id'] for r in rows} == {r['id'] for r in expected})
                assert {r['id'] for r in inventory} == {r['id'] for r in expected}
                surviving = [(t, v) for _, _, t, v in points if any(r['start'] <= t < r['end'] for r in expected)]
                assert float_ledger(server, 'age_probe', BASE, BASE + 17 * day) == {
                    (('__name__', 'age_probe'), ('group', 'all')): surviving}


def test_f03_t06():
    points = [('size_probe', 'all', BASE + d * 86400000 + j * 1000, j * 1.125 + d)
              for d in range(4) for j in range(300)]
    with temporary_directory() as root:
        source = import_storage(root / 'source', points)
        ranges = persisted_ranges(source)
        # Byte budget below the newest range's independently inventoried bytes;
        # recent WAL/chunk storage also counts and can only increase pressure.
        budget = max(1, ranges[-1]['size'] // 2)
        for name, policy in [('size', {'size': f'{budget}B'}),
                              ('both', {'time': '1d', 'size': f'{budget}B'}),
                              ('age-first', {'time': '1d', 'size': '1TB'})]:
            target = root / name
            copy_database(source, target)
            with StorageServer(target, retention_config(time='0s', size='0B')) as server:
                assert {r['id'] for r in live_ranges(server)} == {r['id'] for r in ranges}
                assert sum(len(p) for p in float_ledger(server, 'size_probe', BASE, BASE + 4 * 86400000).values()) == len(points)
                config_file(server.config_path, retention_config(**policy))
                server.reload()
                expected = ([r for r in ranges if ranges[-1]['end'] - r['end'] < 86400000]
                            if name == 'age-first' else [])
                wait_inventory(server, lambda rows: {r['id'] for r in rows} == {r['id'] for r in expected})
                surviving = [(t, v) for _, _, t, v in points
                             if any(r['start'] <= t < r['end'] for r in expected)]
                assert float_ledger(server, 'size_probe', BASE, BASE + 4 * 86400000) == (
                    {(('__name__', 'size_probe'), ('group', 'all')): surviving} if surviving else {})


        # Recent storage must count even when the persisted ranges alone fit.
        target = root / 'recent-accounting'
        copy_database(source, target)
        budget = sum(r['size'] for r in ranges) + 1
        with StorageServer(target, retention_config(time='0s', size='0B')) as server:
            latest = max(t for _, _, t, _ in points) + 1000
            recent_points = [(latest + j, float((j * 7919) % 104729)) for j in range(20000)]
            assert send_storage(server, storage_series({'__name__': 'size_recent'}, recent_points)).status == 204
            # Independent directory measurement supplies the fixture reserve;
            # no product-reported retention counters establish the effect.
            measured = sum(p.stat().st_size for p in (target / 'data').rglob('*') if p.is_file())
            assert measured > budget, (measured, budget)
            config_file(server.config_path, retention_config(time='0s', size=f'{budget}B'))
            server.reload()
            # Inventory and query probes can overlap an ongoing removal. Retry
            # transient partial inventories until both public observations agree.
            retained, actual = wait_for(
                lambda: (live_ranges(server),
                         float_ledger(server, 'size_probe', BASE, BASE + 4 * 86400000)),
                lambda observation: len(observation[0]) < len(ranges)
                and (not observation[0] or [r['id'] for r in observation[0]] == [r['id'] for r in ranges[-len(observation[0]):]])
                and observation[1] == ({(('__name__', 'size_probe'), ('group', 'all')):
                    [(t, v) for _, _, t, v in points
                     if any(r['start'] <= t < r['end'] for r in observation[0])]}
                    if observation[0] else {}),
                timeout=35, interval=.25, description='consistent oldest-first retention')
            assert len(retained) < len(ranges)
            assert float_ledger(server, 'size_recent', latest, latest + 20000) == {
                (('__name__', 'size_recent'),): recent_points}


def test_f03_t07():
    with temporary_directory() as root:
        with StorageServer(root / 'disabled') as server:
            for operation in ('snapshot', 'delete_series', 'clean_tombstones'):
                admin_request(server, operation, status=500, category='unavailable')
        target = root / 'enabled'
        import_storage(target, [('snapshot_probe', 'persisted', BASE + 1, 12)])
        inventory = persisted_ranges(target / 'data')
        assert any(r['start'] <= BASE + 1 < r['end'] for r in inventory)
        recent = BASE + 86400000 + 1
        with StorageServer(target, retention_config(time='0s'), flags=['--web.enable-admin-api']) as server:
            assert send_storage(server, storage_series({'__name__': 'snapshot_probe', 'group': 'recent'}, [(recent, 37)])).status == 204
            for skip in (None, True, False):
                # Inventory directly establishes which accepted points are persisted.
                ranges = live_ranges(server)
                captured = {('persisted', BASE + 1, 12)}
                if not skip or any(r['start'] <= recent < r['end'] for r in ranges):
                    captured.add(('recent', recent, 37))
                response = admin_request(server, 'snapshot', ([] if skip is None else [('skip_head', str(skip).lower())]), status=200)
                envelope = response.json()
                assert envelope['status'] == 'success'
                name = envelope['data']['name']
                assert isinstance(name, str) and name and '/' not in name
                restore = root / ('restored-' + str(skip))
                copy_database(target / 'data' / 'snapshots' / name, restore)
                with StorageServer(restore, retention_config(time='0s')) as restored:
                    assert float_ledger(restored, 'snapshot_probe', BASE, recent + 1) == {
                        (('__name__', 'snapshot_probe'), ('group', group)): [(t, v)] for group, t, v in captured}


def test_f03_t08():
    with temporary_directory() as root, StorageServer(root, flags=['--web.enable-admin-api']) as server:
        names = ('a', 'b', 'left', 'right', 'whole', 'keep')
        labels = {name: {'__name__': 'deletion_probe', 'group': name} for name in names}
        points = [(BASE + j * 1000, float(j)) for j in range(5)]
        assert send_storage(server, *(storage_series(ls, points) for ls in labels.values())).status == 204
        admin_request(server, 'delete_series', [('match[]', 'deletion_probe{group="a"}'),
            ('match[]', 'deletion_probe{group="b"}'), ('start', (BASE + 1000) / 1000), ('end', (BASE + 3000) / 1000)])
        admin_request(server, 'delete_series', [('match[]', 'deletion_probe{group="left"}'), ('end', (BASE + 2000) / 1000)])
        admin_request(server, 'delete_series', [('match[]', 'deletion_probe{group="right"}'), ('start', (BASE + 2000) / 1000)])
        admin_request(server, 'delete_series', [('match[]', 'deletion_probe{group="whole"}')])
        expected = {'a': [points[0], points[4]], 'b': [points[0], points[4]],
                    'left': points[3:], 'right': points[:2], 'keep': points}
        assert float_ledger(server, 'deletion_probe', BASE, BASE + 5000) == {
            tuple(sorted(labels[k].items())): v for k, v in expected.items()}


def test_f03_t09():
    # High-entropy values give the deleted data a substantial physical footprint.
    # The retained-only control measures overhead in this implementation, rather
    # than assuming any particular file layout, allocation size or compression.
    rng = random.Random(972410)
    bulk = {str(i): [(BASE + j * 1000, rng.uniform(-1e6, 1e6))
                     for j in range(256)] for i in range(1024)}
    keep = [('cleanup_probe', 'keep', BASE + 1, 8)]
    with temporary_directory() as root:
        control = root / 'retained-only'
        import_storage(control, keep)
        with StorageServer(control, retention_config(time='0s')) as retained:
            assert float_ledger(retained, 'cleanup_probe', BASE, BASE + 10) == {
                (('__name__', 'cleanup_probe'), ('group', 'keep')): [(BASE + 1, 8)]}
            retained_bytes = allocated_database_bytes(control / 'data')

        populated = root / 'populated'
        import_storage(populated, keep + [('cleanup_probe', 'delete', BASE + 1, 5)] + [
            ('cleanup_bulk', group, timestamp, value)
            for group, points in bulk.items() for timestamp, value in points])
        with StorageServer(populated, retention_config(time='0s'), flags=['--web.enable-admin-api']) as server:
            before = float_ledger(server, 'cleanup_probe', BASE, BASE + 10)
            assert len(before) == 2
            assert float_ledger(server, 'cleanup_bulk', BASE, BASE + 256000) == {
                (('__name__', 'cleanup_bulk'), ('group', group)): points
                for group, points in bulk.items()}
            initial_bytes = allocated_database_bytes(populated / 'data')
            assert retained_bytes <= initial_bytes / 4, (retained_bytes, initial_bytes)
            for params in ([], [('match[]', '{broken')]):
                admin_request(server, 'delete_series', params, status=400, category='bad_data')
                assert float_ledger(server, 'cleanup_probe', BASE, BASE + 10) == before
            admin_request(server, 'delete_series', [('match[]', 'cleanup_probe{group="delete"}'),
                                                    ('match[]', 'cleanup_bulk')])
            assert float_ledger(server, 'cleanup_bulk', BASE, BASE + 256000) == {}
            admin_request(server, 'clean_tombstones')
            # Original baseline probe: 2,379,776 allocated bytes before deletion
            # and 49,152 after cleanup (2.1% retained), well below this 50% bound.
            released_bytes = wait_for(
                lambda: allocated_database_bytes(populated / 'data'),
                lambda size: size <= initial_bytes / 2,
                timeout=15, interval=.1, retry_exceptions=(FileNotFoundError,),
                description='filesystem allocation released by cleanup')
            print('cleanup allocation:', dict(retained_only=retained_bytes,
                  before=initial_bytes, after=released_bytes))
            assert float_ledger(server, 'cleanup_probe', BASE, BASE + 10) == {
                (('__name__', 'cleanup_probe'), ('group', 'keep')): [(BASE + 1, 8)]}


def test_f03_t10():
    timestamp = int(time.time() * 1000) - 300000
    with temporary_directory() as root:
        labels = {'__name__': 'exemplar_probe', 'sensor': 'a'}
        exemplar = (timestamp, 7.5, {'trace_id': 'first'})
        with StorageServer(root / 'disabled') as server:
            assert send_storage(server, storage_series(labels, [(timestamp, 2)], exemplars=[exemplar])).status == 204
            assert float_ledger(server, 'exemplar_probe', timestamp, timestamp) == {tuple(sorted(labels.items())): [(timestamp, 2)]}
            assert exemplars_for(server, 'exemplar_probe', timestamp, timestamp + 10) == {}
        config = {'storage': {'exemplars': {'max_exemplars': 3}}}
        with StorageServer(root / 'small', config, flags=['--enable-feature=exemplar-storage']) as server:
            other = dict(labels, sensor='b')
            # Acceptance order differs from global timestamp order, while each
            # series remains timestamp-ordered: eviction is global acceptance.
            events = [(timestamp + offset, float(j), {'trace_id': str(j)})
                      for j, offset in enumerate((0, 5, 2, 7, 4))]
            for j, event in enumerate(events):
                assert send_storage(server, storage_series(labels if j % 2 == 0 else other,
                    [(event[0], j + 10)], exemplars=[event])).status == 204
            assert exemplars_for(server, 'exemplar_probe', timestamp, timestamp + 10) == {
                tuple(sorted(labels.items())): [events[2], events[4]],
                tuple(sorted(other.items())): [events[3]]}
            assert exemplars_for(server, 'exemplar_probe{sensor="a"}', timestamp + 3, timestamp + 4) == {
                tuple(sorted(labels.items())): [events[4]]}
        with StorageServer(root / 'default', flags=['--enable-feature=exemplar-storage']) as server:
            events = [(timestamp + j, float(j), {'id': str(j)}) for j in range(100001)]
            assert send_storage(server, storage_series(labels, [(timestamp, 1)], exemplars=events)).status == 204
            actual = exemplars_for(server, 'exemplar_probe', timestamp, timestamp + 100001)
            assert actual == {tuple(sorted(labels.items())): events[1:]}


def test_f03_t11():
    # OpenMetrics 1.0.0: sum of Unicode code points of ALL label names/values <=128.
    # Each fixture isolates the limit: Unicode beats byte counting; two individually
    # short labels beat a per-label checker. The metric must survive refusal.
    timestamp = int(time.time() * 1000) - 10000
    with temporary_directory() as root, StorageServer(root, flags=['--enable-feature=exemplar-storage']) as server:
        exlabels = [{'a': '界' * 127}, {'a': '界' * 128},
                    {'a': 'x' * 63, 'b': 'y' * 63}, {'a': 'x' * 64, 'b': 'y' * 63}]
        expected = {}
        measurements = {}
        for j, supplied in enumerate(exlabels):
            labels = {'__name__': 'length_probe', 'case': str(j)}
            event = (timestamp + j, j + .5, supplied)
            assert send_storage(server, storage_series(labels, [(timestamp + j, j + 1)], exemplars=[event])).status == 204
            measurements[tuple(sorted(labels.items()))] = [(timestamp + j, j + 1)]
            if j in (0, 2):
                expected[tuple(sorted(labels.items()))] = [event]
        assert exemplars_for(server, 'length_probe', timestamp, timestamp + 10) == expected
        assert float_ledger(server, 'length_probe', timestamp, timestamp + 10) == measurements


def test_f03_t12():
    with temporary_directory() as root:
        points = [('percentage_probe', 'all', BASE + d * 86400000 + 1, d + 1) for d in range(3)]
        source = import_storage(root / 'source', points)
        inventory = persisted_ranges(source)
        # Omitted percentage defaults to disabled, so the explicit byte budget
        # must govern rather than an accidentally enabled proportional policy.
        default = root / 'default-percentage'
        copy_database(source, default)
        with StorageServer(default, retention_config(time='0s', size='1B')) as server:
            wait_inventory(server, lambda rows: not rows)
            assert float_ledger(server, 'percentage_probe', BASE, BASE + 3 * 86400000) == {}
        for percentage in (0, 100):
            target = root / str(percentage)
            copy_database(source, target)
            policy = {'time': '0s', 'percentage': percentage}
            if percentage:
                policy['size'] = '1B'  # Percentage takes priority over this inadequate budget.
            with StorageServer(target, retention_config(**policy), flags=['--storage.tsdb.retention.time=1ms']) as server:
                assert {r['id'] for r in live_ranges(server)} == {r['id'] for r in inventory}
                assert sum(len(p) for p in float_ledger(server, 'percentage_probe', BASE, BASE + 3 * 86400000).values()) == len(points)
                for invalid in (-.01, 100.01):
                    config_file(server.config_path, retention_config(percentage=invalid))
                    server.reload(success=False)
                assert {r['id'] for r in live_ranges(server)} == {r['id'] for r in inventory}
                import os
                stat = os.statvfs(target / 'data')
                capacity = stat.f_blocks * stat.f_frsize
                assert capacity > sum(r['size'] for r in inventory)
                # Pick a positive percentage with a budget below every persisted
                # range, using the filesystem measurement, not product telemetry.
                small = min(r['size'] for r in inventory) / capacity * 100 / 4
                config_file(server.config_path, retention_config(time='0s', size='1TB', percentage=small))
                server.reload()
                wait_inventory(server, lambda rows: not rows)
                assert float_ledger(server, 'percentage_probe', BASE, BASE + 3 * 86400000) == {}
