# feature: F15
import time
from _helpers import temporary_directory, ManagedProcess
from F01_helpers import ConfigServer
from F15_helpers import (OTLPServer, otlp_attributes, otlp_resource, post_otlp,
                         otlp_point, otlp_metric, otlp_float, otlp_histogram,
                         otlp_rejected_start)


def test_f15_t01():
    t = int(time.time() * 1000) - 10000
    p = lambda **v: otlp_point(t, attributes={'region': 'west'}, **v)
    metrics = [
        otlp_metric('room_temperature', 'gauge', [p(asDouble=21.75)]),
        otlp_metric('completed', 'sum', [p(asInt='19')]),
        otlp_metric('balance', 'sum', [p(asDouble=-4.5)], monotonic=False),
        otlp_metric('sizes', 'histogram', [p(count='6', sum=16.5,
                    explicitBounds=[1, 4], bucketCounts=['1', '3', '2'])]),
        otlp_metric('powers', 'exponentialHistogram', [p(count='6', sum=5.5, scale=0,
                    zeroCount='1',
                    positive={'offset': 0, 'bucketCounts': ['2', '1']},
                    negative={'offset': 0, 'bucketCounts': ['2']})]),
        otlp_metric('latencies', 'summary', [p(count='8', sum=30,
                    quantileValues=[{'quantile': .5, 'value': 3}, {'quantile': .9, 'value': 8}])])]
    with temporary_directory() as root, OTLPServer(root, {'translation_strategy': 'NoTranslation'}) as s:
        response = post_otlp(s, otlp_resource(metrics))
        assert response.status == 200, response
        expected = {'room_temperature': 21.75, 'completed': 19, 'balance': -4.5,
                    'sizes_count': 6, 'sizes_sum': 16.5,
                    'latencies_count': 8, 'latencies_sum': 30}
        for name, value in expected.items():
            assert otlp_float(s, name, t, t) == [({'__name__': name, 'region': 'west'}, [(t, value)])]
        assert {labels['le']: points for labels, points in otlp_float(s, 'sizes_bucket', t, t, numeric_labels=('le',))} == {
            1: [(t, 1)], 4: [(t, 4)], float('inf'): [(t, 6)]}
        assert {labels['quantile']: points for labels, points in otlp_float(s, 'latencies', t, t, numeric_labels=('quantile',))} == {
            0.5: [(t, 3)], 0.9: [(t, 8)]}
        [(stamp, h)] = otlp_histogram(s, 'powers', t, t, labels={'region': 'west'})
        assert stamp == t
        assert float(h['count']) == 6 and float(h['sum']) == 5.5
        buckets = [(float(lo), float(hi), float(n)) for _, lo, hi, n in h['buckets']]
        zero = [(lo, hi, n) for lo, hi, n in buckets if lo <= 0 <= hi]
        assert len(zero) == 1 and zero[0][2] == 1
        assert {b for b in buckets if b not in zero} == {(-2, -1, 2), (1, 2, 2), (2, 4, 1)}


def test_f15_t02():
    t = int(time.time() * 1000) - 1000
    resource = otlp_resource([otlp_metric('receiver_probe', 'gauge', [otlp_point(t, asDouble=37)])])
    with temporary_directory() as root:
        with ConfigServer(root / 'disabled', {'scrape_configs': []}) as s:
            response = post_otlp(s, resource)
            assert response.status == 404 and response.body
            assert otlp_float(s, 'receiver_probe', t, t) == []
        with OTLPServer(root / 'enabled') as s:
            response = post_otlp(s, resource)
            assert response.status == 200, response
            assert otlp_float(s, 'receiver_probe', t, t) == [({'__name__': 'receiver_probe'}, [(t, 37)])]
            response = post_otlp(s, raw=b'{"resourceMetrics": [broken')
            assert response.status == 400 and response.body
            assert otlp_float(s, 'receiver_probe', t, t) == [({'__name__': 'receiver_probe'}, [(t, 37)])]


def test_f15_t03():
    t = int(time.time() * 1000) - 1000
    metrics = [otlp_metric('work.balance', 'sum', [otlp_point(t, asDouble=-6.25)], monotonic=False, unit='s'),
               otlp_metric('work.duration', 'sum', [otlp_point(t, asDouble=12.5)], unit='s'),
               otlp_metric('distribution', 'histogram', [otlp_point(t, count='4', sum=9,
                           explicitBounds=[1, 3], bucketCounts=['1', '2', '1'])]),
               otlp_metric('cache.utilization', 'gauge', [otlp_point(t, asDouble=.375)], unit='1'),
               otlp_metric('worker.温度.level', 'gauge', [otlp_point(t, asDouble=27)]),
               otlp_metric('sampled', 'summary', [otlp_point(t, count='5', sum=13,
                   quantileValues=[{'quantile': .75, 'value': 4}])])]
    strategies = [(None, 'work_duration_seconds_total'),
                  ('UnderscoreEscapingWithSuffixes', 'work_duration_seconds_total'),
                  ('NoUTF8EscapingWithSuffixes', 'work.duration_seconds_total'),
                  ('UnderscoreEscapingWithoutSuffixes', 'work_duration'),
                  ('NoTranslation', 'work.duration')]
    with temporary_directory() as root:
        for i, (strategy, expected) in enumerate(strategies):
            settings = {} if strategy is None else {'translation_strategy': strategy}
            with OTLPServer(root / str(i), settings) as s:
                assert post_otlp(s, otlp_resource(metrics)).status == 200
                assert otlp_float(s, expected, t, t) == [({'__name__': expected}, [(t, 12.5)])]
                preserving = strategy in ('NoUTF8EscapingWithSuffixes', 'NoTranslation')
                suffixes = strategy in (None, 'UnderscoreEscapingWithSuffixes', 'NoUTF8EscapingWithSuffixes')
                ratio = ('cache.utilization' if preserving else 'cache_utilization') + ('_ratio' if suffixes else '')
                unicode_name = 'worker.温度.level' if preserving else 'worker_level'
                for name, value in [(ratio, .375), (unicode_name, 27), ('sampled_count', 5), ('sampled_sum', 13)]:
                    assert otlp_float(s, name, t, t) == [({'__name__': name}, [(t, value)])]
                assert otlp_float(s, 'sampled', t, t, numeric_labels=('quantile',)) == [
                    ({'__name__': 'sampled', 'quantile': 0.75}, [(t, 4)])]
                balance = expected.replace('duration', 'balance').removesuffix('_total')
                assert otlp_float(s, balance, t, t) == [({'__name__': balance}, [(t, -6.25)])]
                assert {l['le']: p for l, p in otlp_float(s, 'distribution_bucket', t, t, numeric_labels=('le',))} == {
                    1: [(t, 1)], 3: [(t, 3)], float('inf'): [(t, 4)]}
        with OTLPServer(root / 'native', {'convert_histograms_to_nhcb': True}) as s:
            assert post_otlp(s, otlp_resource(metrics)).status == 200
            [(stamp, h)] = otlp_histogram(s, 'distribution', t, t)
            assert stamp == t and float(h['count']) == 4 and float(h['sum']) == 9
            assert {(float(lo), float(hi), float(n)) for _, lo, hi, n in h['buckets']} == {
                (float('-inf'), 1, 1), (1, 3, 2), (3, float('inf'), 1)}
        for i, strategy in enumerate(['unknown', 'NoTranslation', 'NoUTF8EscapingWithSuffixes']):
            s = OTLPServer(root / ('bad' + str(i)), {'translation_strategy': strategy},
                           global_config={'metric_name_validation_scheme': 'legacy'})
            otlp_rejected_start(s)


def test_f15_t04():
    t = int(time.time() * 1000) - 1000
    scope = {'scope': {'name': 'sensor-sdk', 'version': '2.3',
                       'attributes': otlp_attributes({'team': 'telemetry'})},
             'schemaUrl': 'https://example.org/schema'}
    identities = [({'service.name': 'api'}, {'job': 'api'}),
                  ({'service.name': 'api', 'service.namespace': 'prod', 'service.instance.id': 'node7'},
                   {'job': 'prod/api', 'instance': 'node7'}),
                  ({'service.namespace': 'orphan', 'service.instance.id': 'node8'}, {'instance': 'node8'})]
    policies = [({}, {}), ({'promote_resource_attributes': ['zone']}, {'zone': 'east'}),
                ({'promote_all_resource_attributes': True, 'ignore_resource_attributes': ['secret', 'service.name',
                    'service.namespace', 'service.instance.id']}, {'zone': 'east'}),
                ({'promote_scope_metadata': True}, {'otel_scope_name': 'sensor-sdk',
                    'otel_scope_version': '2.3', 'otel_scope_schema_url': 'https://example.org/schema',
                    'otel_scope_team': 'telemetry'})]
    with temporary_directory() as root:
        for i, (policy, promoted) in enumerate(policies):
            with OTLPServer(root / str(i), policy) as s:
                resources = []
                for j, (attrs, _) in enumerate(identities):
                    metric = otlp_metric('identity_probe', 'gauge', [otlp_point(t, attributes={'case': str(j)}, asDouble=j + 2)])
                    resources.append(otlp_resource([metric], dict(attrs, zone='east', secret='hidden'), scope))
                assert post_otlp(s, *resources).status == 200
                actual = {tuple(sorted(l.items())): p for l, p in otlp_float(s, 'identity_probe', t, t)}
                expected = {tuple(sorted(dict(__name__='identity_probe', case=str(j), **identity, **promoted).items())):
                            [(t, j + 2)] for j, (_, identity) in enumerate(identities)}
                assert actual == expected
        with OTLPServer(root / 'separate', {'promote_resource_attributes': ['zone']}) as s:
            metric = otlp_metric('partitioned', 'gauge', [otlp_point(t, asDouble=9)])
            assert post_otlp(s, otlp_resource([metric], {'zone': 'east'}),
                             otlp_resource([metric], {'zone': 'west'})).status == 200
            assert {tuple(sorted(l.items())): p for l, p in otlp_float(s, 'partitioned', t, t)} == {
                (('__name__', 'partitioned'), ('zone', zone)): [(t, 9)] for zone in ('east', 'west')}


def test_f15_t05():
    with temporary_directory() as root:
        for i, policy in enumerate([{'promote_resource_attributes': ['zone']},
                                   {'promote_all_resource_attributes': True}]):
            with OTLPServer(root / str(i), policy) as s:
                assert s.accepted()['otlp'][next(iter(policy))] == next(iter(policy.values()))
        s = OTLPServer(root / 'conflict', {'promote_resource_attributes': ['zone'],
                                         'promote_all_resource_attributes': True})
        otlp_rejected_start(s)
        s = OTLPServer(root / 'delta-conflict', flags=[
            '--enable-feature=otlp-deltatocumulative,otlp-native-delta-ingestion'])
        otlp_rejected_start(s, feature_conflict=True)


def test_f15_t06():
    t = int(time.time() * 1000) - 20000
    with temporary_directory() as root:
        for mode in ('default', 'otlp-native-delta-ingestion', 'otlp-deltatocumulative'):
            flags = [] if mode == 'default' else ['--enable-feature=' + mode]
            s = OTLPServer(root / mode, {'translation_strategy': 'NoTranslation'}, flags=flags)
            with s:
                for i, value in enumerate([3, 5]):
                    stamp = t + i * 1000
                    metrics = [otlp_metric('delta_sum', 'sum', [otlp_point(stamp, start=stamp-1000, asDouble=value)], temporality=1),
                               otlp_metric('delta_hist', 'histogram', [otlp_point(stamp, start=stamp-1000,
                                   count=str(value), sum=value * 2, explicitBounds=[2],
                                   bucketCounts=[str(value - 1), '1'])], temporality=1)]
                    response = post_otlp(s, otlp_resource(metrics))
                    assert response.status == (500 if mode == 'default' else 200), response
                    if mode == 'default':
                        assert response.body
                    assert post_otlp(s, otlp_resource([otlp_metric('live_control', 'gauge', [
                        otlp_point(stamp, asDouble=17+i)])])).status == 200
                assert otlp_float(s, 'live_control', t, t+1000) == [({'__name__': 'live_control'}, [(t, 17), (t+1000, 18)])]
                if mode == 'default':
                    assert otlp_float(s, 'delta_sum', t, t+1000) == []
                    assert otlp_float(s, 'delta_hist_count', t, t+1000) == []
                    continue
                values = [3, 5] if mode == 'otlp-native-delta-ingestion' else [3, 8]
                assert otlp_float(s, 'delta_sum', t, t+1000) == [({'__name__': 'delta_sum'}, list(zip([t, t+1000], values)))]
                assert otlp_float(s, 'delta_hist_count', t, t+1000) == [({'__name__': 'delta_hist_count'}, list(zip([t, t+1000], values)))]
                assert otlp_float(s, 'delta_hist_sum', t, t+1000) == [({'__name__': 'delta_hist_sum'}, [(t, values[0]*2), (t+1000, values[1]*2)])]
                buckets = {l['le']: p for l, p in otlp_float(s, 'delta_hist_bucket', t, t+1000, numeric_labels=('le',))}
                assert buckets == {2: [(t, 2), (t+1000, 4 if mode == 'otlp-native-delta-ingestion' else 6)],
                                   float('inf'): list(zip([t, t+1000], values))}
            if mode == 'otlp-deltatocumulative':
                with ManagedProcess(s.args) as process:
                    # Reuse the readiness path and data directory, with fresh conversion state.
                    s.process = process
                    s.__enter__()
                    stamp = t + 2000
                    assert post_otlp(s, otlp_resource([otlp_metric('delta_sum', 'sum', [
                        otlp_point(stamp, start=stamp-1000, asDouble=7)], temporality=1),
                        otlp_metric('delta_hist', 'histogram', [otlp_point(stamp, start=stamp-1000,
                            count='2', sum=3, explicitBounds=[2], bucketCounts=['1', '1'])], temporality=1)])).status == 200
                    assert otlp_float(s, 'delta_sum', t, stamp) == [({'__name__': 'delta_sum'}, [(t, 3), (t+1000, 8), (stamp, 7)])]
                    assert otlp_float(s, 'delta_hist_count', t, stamp) == [({'__name__': 'delta_hist_count'}, [(t, 3), (t+1000, 8), (stamp, 2)])]
                    assert otlp_float(s, 'delta_hist_sum', t, stamp) == [({'__name__': 'delta_hist_sum'}, [(t, 6), (t+1000, 16), (stamp, 3)])]
