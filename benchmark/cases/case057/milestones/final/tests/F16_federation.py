# feature: F16
"""Federation selection and real cross-server collection."""
import struct
import time

from _helpers import http_request, temporary_directory, wait_for
from F01_helpers import ConfigServer, exposition_samples
from F03_helpers import StorageServer, send_storage, storage_series
from F06_helpers import scrape_health, PROTO_TYPE, accept_preferences
from F07_helpers import histogram_series, histogram_value, assert_histogram


def test_f16_t01():
    stale = struct.unpack('<d', struct.pack('<Q', 0x7ff0000000000002))[0]
    with temporary_directory() as root:
        for lookback, include_old in [('1m', False), ('10m', True)]:
            with StorageServer(root / lookback, flags=(f'--query.lookback-delta={lookback}',)) as source:
                now = int(time.time() * 1000)
                labels = lambda name, **kw: dict(__name__=name, instance='origin:123', **kw)
                response = send_storage(source,
                    storage_series(labels('fed_current', site='east'), [(now-20000, 3), (now-5000, 19)]),
                    storage_series(labels('fed_current', site='west'), [(now-5000, 29)]),
                    storage_series(labels('fed_other', site='east'), [(now-5000, 41)]),
                    storage_series(labels('fed_excluded', site='north'), [(now-5000, 97)]),
                    storage_series(labels('fed_old', site='east'), [(now-180000, 53)]),
                    storage_series(labels('fed_stale', site='east'), [(now-20000, 7), (now-5000, stale)]))
                assert response.status == 204, (response.status, response.text())
                response = http_request(source.url + '/federate',
                    params=[('match[]', 'fed_current'), ('match[]', '{site="east"}')],
                    headers={'Accept': 'text/plain; version=0.0.4'})
                assert response.status == 200, response.text()
                rows = exposition_samples(response.text())
                actual = rows
                expected = [(labels('fed_current', site='east'), 19),
                            (labels('fed_current', site='west'), 29),
                            (labels('fed_other', site='east'), 41)]
                if include_old:
                    expected.append((labels('fed_old', site='east'), 53))
                key = lambda row: (sorted(row[0].items()), row[1])
                assert sorted(actual, key=key) == sorted(expected, key=key)
                rejected = http_request(source.url + '/federate', params=[('match[]', 'fed_current'),
                                                                          ('match[]', '{broken')])
                assert rejected.status == 400, (rejected.status, rejected.text())
                assert rejected.body, 'Invalid federation request must report an error in its HTTP body'


def test_f16_t02():
    with temporary_directory() as root:
        config = {'global': {'external_labels': {'cluster': 'origin'}}, 'scrape_configs': []}
        with StorageServer(root / 'source', config) as source:
            now = int(time.time() * 1000) - 1000
            common = {'__name__': 'fed_mixed', 'job': 'source_job', 'instance': 'source:123', 'region': 'south'}
            response = send_storage(source,
                storage_series(dict(common, kind='float'), [(now, 37)]),
                histogram_series(dict(common, kind='counter'), now, positive=(2, 4), total=9),
                histogram_series(dict(common, kind='gauge'), now, positive=(3, 5), total=13, gauge=True))
            assert response.status == 204, (response.status, response.text())
            exposition = http_request(source.url + '/federate',
                params=[('match[]', 'fed_mixed')], headers={'Accept': PROTO_TYPE})
            assert exposition.status == 200, exposition.text()
            content_types = exposition.header_values('Content-Type')
            assert len(content_types) == 1, content_types
            assert accept_preferences(content_types[0]) == [
                ('application/vnd.google.protobuf', ('io.prometheus.client.MetricFamily', 'delimited'))]
            assert exposition.body, 'Federation must return the selected samples'
            job = {'job_name': 'consumer_job', 'scrape_interval': '1s', 'scrape_timeout': '1s',
                   'metrics_path': '/federate', 'params': {'match[]': ['fed_mixed']},
                   'honor_labels': True, 'scrape_native_histograms': True,
                   'scrape_protocols': ['PrometheusProto'],
                   'static_configs': [{'targets': [source.url.split('://')[1]]}]}
            with ConfigServer(root / 'consumer', {'scrape_configs': [job]},
                              flags=('--enable-feature=native-histograms',)) as consumer:
                scrape_health(consumer, 'consumer_job', True)
                rows = wait_for(lambda: consumer.vector('fed_mixed'), lambda r: len(r) == 3,
                                timeout=20, description='all mixed federation samples ingested')
                expected_labels = [dict(common, kind=kind, cluster='origin') for kind in ('float', 'counter', 'gauge')]
                assert sorted([r['metric'] for r in rows], key=lambda x: x['kind']) == sorted(expected_labels, key=lambda x: x['kind'])
                floats = [r for r in rows if r['metric']['kind'] == 'float']
                assert len(floats) == 1 and float(floats[0]['value'][1]) == 37
                for kind, count, total, populations in [('counter', 6, 9, (2, 4)), ('gauge', 8, 13, (3, 5))]:
                    actual = histogram_value(consumer, f'fed_mixed{{kind="{kind}"}}', at=time.time())
                    assert_histogram(actual, count, total, [(0, .5, 1, populations[0]), (0, 1, 2, populations[1])])
