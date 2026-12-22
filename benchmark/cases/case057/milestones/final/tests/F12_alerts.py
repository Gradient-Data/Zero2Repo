# feature: F12
"""Alert identities, timed states, rendered fields and durable restart progress."""
import time
from _helpers import wait_for
from F01_helpers import ConfigServer
from F03_helpers import StorageServer, send_storage, storage_series
from F09_helpers import rule_state
from F11_helpers import recording_config, recording_history
from F12_helpers import (alert_epoch, alert_rule, alert_state, alert_input,
                         alert_series, first_firing_epoch)
PAIR = 'label_replace(vector(0), "side", "a", "", "") or label_replace(vector(7), "side", "b", "", "")'
GATED = 'vector(1) and on() (alert_gate == 1)'


def test_f12_t01(tmp_path):
    groups = [{'name': 'states', 'rules': [
        {'alert': 'Immediate', 'expr': PAIR},
        {'alert': 'Held', 'expr': GATED, 'for': '6s'}]}]
    with StorageServer(tmp_path, recording_config(tmp_path, groups)) as s:
        r = alert_state(s, 'Immediate', 'firing', 2)
        assert {(a['labels']['side'], float(a['value']), a['state']) for a in r['alerts']} == {('a', 0, 'firing'), ('b', 7, 'firing')}
        alert_series(s, 'Immediate', [('firing', 'a'), ('firing', 'b')])
        assert recording_history(s, 'ALERTS{alertname="Immediate",alertstate="pending"}') == []
        alert_input(s, 1)
        first = alert_state(s, 'Held', 'pending')['alerts'][0]
        alert_series(s, 'Held', [('pending', '')])
        alert_input(s, 0)
        alert_state(s, 'Held', 'inactive', 0)
        alert_series(s, 'Held', [])
        alert_input(s, 1)
        renewed = alert_state(s, 'Held', 'pending')['alerts'][0]
        assert alert_epoch(renewed['activeAt']) > alert_epoch(first['activeAt'])
        # Every evaluation before the full uninterrupted hold must remain pending.
        deadline = time.monotonic() + 20
        while True:
            assert time.monotonic() < deadline, "Held did not fire"
            r = alert_rule(s, 'Held')
            a = r['alerts'][0]
            if r['state'] == 'firing':
                break
            assert r['state'] == 'pending', r
            assert a['activeAt'] == renewed['activeAt']
            time.sleep(.1)
        # State and evaluation metadata need not be published atomically.
        # Inspect the first stored firing sample, with millisecond precision.
        assert first_firing_epoch(s, 'Held') >= alert_epoch(renewed['activeAt']) + 6 - .002
        alert_series(s, 'Held', [('firing', '')])


def test_f12_t02(tmp_path):
    # Begin with valid live state, then grow to a collision/overflow.
    expr = 'label_replace(vector(3), "side", "a", "", "") or (label_replace(vector(5), "side", "b", "", "") and on() (alert_gate == 1))'
    groups = [{'name': 'duplicates', 'rules': [
        {'alert': 'Collision', 'expr': expr, 'labels': {'side': 'same'}},
        {'alert': 'Distinct', 'expr': expr}]},
        {'name': 'limit', 'limit': 1, 'rules': [{'alert': 'Limited', 'expr': expr}, {'alert': 'Peer', 'expr': 'vector(9)'}]}]
    with StorageServer(tmp_path, recording_config(tmp_path, groups)) as s:
        alert_input(s, 0)
        for name in ['Collision', 'Distinct', 'Limited', 'Peer']:
            alert_state(s, name, 'firing')
        alert_series(s, 'Limited', [('firing', 'a')])
        overflow_at = alert_input(s, 1)
        for name in ['Collision', 'Limited']:
            failed = rule_state(s, name, 'err')
            if name == 'Limited':
                assert failed['alerts'] == [], failed
                # Failed evaluations discard output without writing staleness.
                # Inspect actual sample timestamps, not lookback-filled values.
                rows = recording_history(s, 'ALERTS{alertname="Limited"}')
                assert rows and all(t < overflow_at + .5 for row in rows for t, _ in row['values']), rows
                # Previous samples also remain current within lookback: an
                # evaluation error must not introduce a stale transition.
                current = s.vector('timestamp(ALERTS{alertname="Limited"})')
                assert len(current) == 1, current
                assert float(current[0]['value'][1]) == max(
                    t for row in rows for t, _ in row['values']), (current, rows)
        alert_state(s, 'Distinct', 'firing', 2)
        alert_series(s, 'Distinct', [('firing', 'a'), ('firing', 'b')])
        alert_state(s, 'Peer', 'firing')


def test_f12_t03(tmp_path):
    rules = [{'alert': name, 'expr': GATED, 'for': '2s', **extra}
             for name, extra in [('Default', {}), ('Zero', {'keep_firing_for': '0s'}), ('Continued', {'keep_firing_for': '6s'})]]
    rules.append({'record': 'continuation_state',
                  'expr': 'count(ALERTS{alertname="Continued",alertstate="firing"}) or vector(0)'})
    with StorageServer(tmp_path, recording_config(tmp_path, [{'name': 'continuation', 'interval': '400ms', 'rules': rules}])) as s:
        alert_input(s, 1)
        for name in ['Default', 'Zero', 'Continued']:
            alert_state(s, name, 'firing')
        identity = alert_rule(s, 'Continued')['alerts'][0]['activeAt']
        alert_input(s, 0)
        for name in ['Default', 'Zero']:
            alert_state(s, name, 'inactive', 0)
            alert_series(s, name, [])
        alert_state(s, 'Continued', 'firing')
        alert_series(s, 'Continued', [('firing', '')])
        # Renewal cancels the first absence; a later absence gets a full window.
        renewed_at = alert_input(s, 1)
        live = wait_for(lambda: alert_rule(s, 'Continued'),
                        lambda r: alert_epoch(r['lastEvaluation']) >= renewed_at + 4,
                        timeout=30, description='evaluation after renewed condition')
        assert live['state'] == 'firing' and live['alerts'][0]['activeAt'] == identity
        absent_at = alert_input(s, 0)
        held = wait_for(lambda: alert_rule(s, 'Continued'),
                        lambda r: alert_epoch(r['lastEvaluation']) >= absent_at + 4,
                        timeout=30, description='evaluation during continuation')
        assert held['state'] == 'firing' and held['alerts'][0]['activeAt'] == identity
        alert_state(s, 'Continued', 'inactive', 0)
        alert_series(s, 'Continued', [])
        # The later recording rule observes the preceding alert's synthetic
        # state at the same evaluation instant, independent of API metadata.
        history = wait_for(lambda: recording_history(s, 'continuation_state'),
                           lambda rows: any(t >= absent_at and float(v) == 0
                                            for row in rows for t, v in row['values']))
        resolved_at = min(t for row in history for t, v in row['values']
                          if t >= absent_at and float(v) == 0)
        # Stored instants have millisecond precision; the rule duration is
        # still checked at the actual transition, without an interval margin.
        assert resolved_at >= int(absent_at * 1000) / 1000 + 6 - .002


def test_f12_t04(tmp_path):
    expr = 'label_replace(label_replace(vector(time()), "tier", "expression", "", ""), "__name__", "source_metric", "", "")'
    rules = [{'alert': 'Rendered', 'expr': expr, 'for': '3s', 'labels': {
        'tier': 'rule', 'context': '{{$externalLabels.site}}/{{$externalURL}}',
        'from_label': '{{$labels.tier}}'}, 'annotations': {
        'value': '{{printf "%.3f" $value}}',
        'clock': '{{query "vector(time() + 11)" | first | value | printf "%.3f"}}'}}]
    config = recording_config(tmp_path, [{'name': 'render', 'labels': {'tier': 'group', 'owner': 'group'}, 'rules': rules}], external_labels={'site': 'west'})
    with ConfigServer(tmp_path, config, flags=('--web.external-url=https://alerts.example/view', '--web.route-prefix=/')) as s:
        first = alert_state(s, 'Rendered', 'pending')['alerts'][0]
        assert first['labels'] == {'alertname': 'Rendered', 'tier': 'rule', 'owner': 'group', 'context': 'west/https://alerts.example/view', 'from_label': 'expression'}
        assert abs(float(first['annotations']['value']) - float(first['value'])) < .002
        assert abs(float(first['annotations']['clock']) - float(first['value']) - 11) < .002
        # PromQL time values use millisecond timestamps; activeAt retains sub-ms precision.
        assert -.002 <= float(first['value']) - alert_epoch(first['activeAt']) < 3
        rows = alert_series(s, 'Rendered', [('pending', '')])
        assert rows[0]['metric'] == dict(first['labels'], __name__='ALERTS', alertstate='pending')
        later = alert_state(s, 'Rendered', 'firing')['alerts'][0]
        assert later['activeAt'] == first['activeAt'] and later['labels'] == first['labels']
        assert float(later['value']) > float(first['value'])
        assert abs(float(later['annotations']['clock']) - float(later['value']) - 11) < .002
        assert abs(float(later['annotations']['value']) - float(later['value'])) < .002
        alert_series(s, 'Rendered', [('firing', '')])
        alerts = s.data('alerts')['alerts']
        assert len(alerts) == 1 and alerts[0]['labels'] == first['labels']


def test_f12_t05(tmp_path):
    groups = [{'name': 'restart', 'rules': [
        {'alert': 'Pending', 'expr': 'vector(1)', 'for': '24s'},
        {'alert': 'Fired', 'expr': 'vector(2)', 'for': '8s'}]}]
    config = recording_config(tmp_path, groups)
    flags = ('--rules.alert.for-grace-period=1s', '--rules.alert.for-outage-tolerance=1m')
    with ConfigServer(tmp_path, config, flags=flags) as s:
        pending = alert_state(s, 'Pending', 'pending')['alerts'][0]
        alert_state(s, 'Fired', 'firing')
        fired = alert_rule(s, 'Fired')['alerts'][0]
        wait_for(lambda: alert_epoch(alert_rule(s, 'Pending')['lastEvaluation']) - alert_epoch(pending['activeAt']), lambda age: age >= 7, timeout=20)
        history = s.vector('ALERTS_FOR_STATE{alertname="Pending"}')
        assert len(history) == 1
        # timestamp() reads the actual last stored evaluation, not query lookback time.
        down = float(s.vector('timestamp(ALERTS_FOR_STATE{alertname="Pending"})')[0]['value'][1])
        progress = down - float(history[0]['value'][1])
    time.sleep(8)
    restart = time.time()
    with ConfigServer(tmp_path, config, flags=flags) as s:
        # FP-12.05 resumes an already firing identity at an active evaluation;
        # a fresh eight-second pending cycle cannot satisfy this observation.
        f = wait_for(lambda: alert_rule(s, 'Fired'),
                     lambda r: r['state'] == 'firing' and len(r['alerts']) == 1,
                     timeout=3, description='resumed firing without a fresh hold')['alerts'][0]
        assert f['labels'] == fired['labels'] and float(f['value']) == 2
        assert alert_epoch(f['activeAt']) <= time.time()
        alert_series(s, 'Fired', [('firing', '')])
        wait_for(lambda: alert_rule(s, 'Pending')['alerts'][0], lambda a: alert_epoch(a['activeAt']) < restart - 3, timeout=15)
        p = alert_state(s, 'Pending', 'pending')['alerts'][0]
        age = time.time() - alert_epoch(p['activeAt'])
        assert progress - 2 <= age <= progress + 4
        assert alert_epoch(p['activeAt']) > alert_epoch(pending['activeAt']) + 2
        alert_state(s, 'Pending', 'firing')


def test_f12_t06(tmp_path):
    # Retained synthetic history is ingested through the public receiver, then
    # read by a new process. Fixed historical ages exercise hour/minute defaults
    # without a wall-clock wait or changes to the product's clock.
    scenarios = [
        ('default_recent', 3500, 900, 1200, (), 600),
        ('default_old', 3700, 900, 1200, (), None),
        ('configured_old', 20, 900, 1200, ('--rules.alert.for-outage-tolerance=10s', '--rules.alert.for-grace-period=1s'), None),
        ('remaining', 3, 7, 20, ('--rules.alert.for-grace-period=4s',), 13),
        ('grace', 3, 18, 20, ('--rules.alert.for-grace-period=6s',), 6),
        ('short', 3, 2, 4, ('--rules.alert.for-grace-period=8s',), None),
        ('identity', 3, 900, 1200, ('--rules.alert.for-grace-period=1s',), None),
        ('missing', 3, 900, 1200, ('--rules.alert.for-grace-period=1s',), None)]
    for name, outage, progress, hold, flags, remaining in scenarios:
        root = tmp_path / name
        now = int(time.time())
        labels = {'__name__': 'ALERTS_FOR_STATE', 'alertname': 'Recover', 'identity': 'old' if name == 'identity' else 'stable'}
        with StorageServer(root) as seed:
            if name != 'missing':
                response = send_storage(seed, storage_series(labels, [((now-outage)*1000, now-outage-progress)]))
                assert response.status == 204, response.text()
        config = recording_config(root, [{'name': 'recover', 'rules': [{'alert': 'Recover', 'expr': 'vector(1)', 'for': f'{hold}s', 'labels': {'identity': 'stable'}}]}])
        started = time.time()
        with ConfigServer(root, config, flags=flags) as s:
            # Observe the promised recovered outcome, allowing asynchronous
            # restoration after an initial successful pending evaluation.
            evaluations = set()
            def restored_state():
                r = alert_rule(s, 'Recover')
                if r['state'] != 'pending' or len(r['alerts']) != 1:
                    return None
                evaluations.add(r['lastEvaluation'])
                active = alert_epoch(r['alerts'][0]['activeAt'])
                if remaining is None:
                    return r if len(evaluations) >= 4 else None
                due = active + hold
                return r if started + remaining - 1 <= due <= alert_epoch(r['lastEvaluation']) + remaining + 1 else None
            r = wait_for(restored_state, timeout=15, description=f'{name}: restored pending outcome')
            assert r['state'] == 'pending', (name, r)
            active = alert_epoch(r['alerts'][0]['activeAt'])
            if remaining is None:
                assert started - 1 <= active <= alert_epoch(r['lastEvaluation']), (name, active, started)
            else:
                due = active + hold
                assert started + remaining - 1 <= due <= alert_epoch(r['lastEvaluation']) + remaining + 1, (name, due-started)
            if name in ('remaining', 'grace', 'short'):
                firing = alert_state(s, 'Recover', 'firing')
                assert alert_epoch(firing['alerts'][0]['activeAt']) == active
                assert first_firing_epoch(s, 'Recover') >= active + hold - .002
