# feature: F06
import time
from contextlib import ExitStack
from urllib.parse import urlsplit, parse_qs

from _helpers import HTTPPeer, PeerResponse, temporary_directory, wait_for
from F01_helpers import ConfigServer, scrape_job, metrics_response, config_file
from F02_helpers import relabel_config, relabel_job, set_label, relabel_tls, hybrid_histogram_response
from F03_helpers import stored_matrix, exemplars_for
from F06_helpers import (PROTO_TYPE, CLASSIC, scrape_health, scrape_headers, accept_preferences,
                         family_response, population_histogram, compressed_response,
                         histogram_observation)


def test_f06_t01():
    with temporary_directory() as root, ExitStack() as stack:
        tls = relabel_tls(root)
        peers, jobs = [], []
        for name, secure, unix in [('http', False, False), ('https', True, False),
                                    ('unix_http', False, True), ('unix_https', True, True)]:
            counter = [0]
            def respond(request, counter=counter):
                counter[0] += 1
                time.sleep(.08)
                return metrics_response(f'collection_probe{{sensor="a"}} {counter[0]}\ncollection_probe{{sensor="b"}} 19\n')
            peer = stack.enter_context(HTTPPeer(respond, ssl_context=tls if secure else None,
                            unix_socket=root / (name + '.sock') if unix else None))
            settings = dict(scheme='https' if secure else 'http', metrics_path='/collect',
                            params={'source': ['one two', 'three']})
            if secure:
                settings['tls_config'] = {'insecure_skip_verify': True}
            if unix:
                job = relabel_job(name, [set_label('__unix_socket__', str(peer.address))], **settings)
            else:
                job = scrape_job(name, peer, **settings)
            peers.append((name, peer)); jobs.append(job)
        with ConfigServer(root / 'server', relabel_config(jobs)) as server:
            for name, peer in peers:
                scrape_health(server, name, True)
                server.expect_value(f'collection_probe{{job="{name}",sensor="b"}}', 19)
                wait_for(lambda: server.vector(f'collection_probe{{job="{name}",sensor="a"}}'),
                         lambda rows: len(rows) == 1 and float(rows[0]['value'][1]) >= 3)
                for metric in ['scrape_samples_scraped', 'scrape_samples_post_metric_relabeling']:
                    server.expect_value(f'{metric}{{job="{name}"}}', 2)
                duration = server.vector(f'scrape_duration_seconds{{job="{name}"}}')
                assert len(duration) == 1 and float(duration[0]['value'][1]) >= .08
                rows = server.data('query', query=f'scrape_series_added{{job="{name}"}}[2m]')['result']
                assert len(rows) == 1
                assert float(rows[0]['values'][0][1]) == 2
                assert float(rows[0]['values'][-1][1]) == 0
                assert len(peer.requests) >= 3
                for request in peer.requests:
                    assert request.method == 'GET'
                    assert urlsplit(request.target).path == '/collect'
                    assert parse_qs(urlsplit(request.target).query)['source'] == ['one two', 'three']


def test_f06_t02():
    formats = [('PrometheusText0.0.4', 'text/plain; version=0.0.4', False),
               ('PrometheusText1.0.0', 'text/plain; version=1.0.0', False),
               ('OpenMetricsText0.0.1', 'application/openmetrics-text; version=0.0.1', True),
               ('OpenMetricsText1.0.0', 'application/openmetrics-text; version=1.0.0', True),
               ('PrometheusProto', PROTO_TYPE, False)]
    default = [('application/openmetrics-text', '1.0.0'), ('application/openmetrics-text', '0.0.1'),
               ('text/plain', '1.0.0'), ('text/plain', '0.0.4')]
    with temporary_directory() as root, ExitStack() as stack:
        jobs, peers = [], []
        for i, (protocol, content_type, om) in enumerate(formats):
            response = family_response(value=23 + i) if protocol == 'PrometheusProto' else PeerResponse(
                200, (('Content-Type', content_type),),
                (f'wire_probe {23+i}\n' + ('# EOF\n' if om else '')).encode())
            peer = stack.enter_context(HTTPPeer(lambda r, response=response: response))
            jobs.append(scrape_job(str(i), peer, scrape_protocols=[protocol])); peers.append(peer)
        for name, settings in [('default', {}), ('native', {'scrape_native_histograms': True}),
                               ('order', {'scrape_protocols': ['PrometheusText0.0.4', 'OpenMetricsText1.0.0', 'PrometheusProto']})]:
            peer = stack.enter_context(HTTPPeer(lambda r: metrics_response('wire_probe 41\n')))
            jobs.append(scrape_job(name, peer, **settings)); peers.append(peer)
        with ConfigServer(root, relabel_config(jobs)) as server:
            for i in range(5):
                server.expect_value(f'wire_probe{{job="{i}"}}', 23 + i)
                kind = 'application/vnd.google.protobuf' if i == 4 else ('application/openmetrics-text' if formats[i][2] else 'text/plain')
                version = ('io.prometheus.client.MetricFamily', 'delimited') if i == 4 else formats[i][1].split('version=')[1]
                assert accept_preferences(scrape_headers(peers[i])['accept']) == [(kind, version)]
            for job in ['default', 'native', 'order']:
                server.expect_value(f'wire_probe{{job="{job}"}}', 41)
            assert accept_preferences(scrape_headers(peers[5])['accept']) == default
            assert accept_preferences(scrape_headers(peers[6])['accept']) == [('application/vnd.google.protobuf', ('io.prometheus.client.MetricFamily', 'delimited'))] + default
            assert accept_preferences(scrape_headers(peers[7])['accept']) == [default[3], default[0], ('application/vnd.google.protobuf', ('io.prometheus.client.MetricFamily', 'delimited'))]


def test_f06_t03():
    with temporary_directory() as root, ExitStack() as stack:
        jobs = []
        for declaration in ['supported', 'missing', 'invalid']:
            headers = (('Content-Type', 'text/plain; version=0.0.4'),) if declaration == 'supported' else (() if declaration == 'missing' else (('Content-Type', 'application/unknown'),))
            peer = stack.enter_context(HTTPPeer(lambda r, headers=headers: PeerResponse(200, headers, b'fallback_probe 29\n')))
            for fallback in [False, True]:
                settings = {'fallback_scrape_protocol': 'PrometheusText0.0.4'} if fallback else {}
                jobs.append(scrape_job(declaration + str(fallback), peer, **settings))
        with ConfigServer(root, relabel_config(jobs)) as server:
            for declaration in ['supported', 'missing', 'invalid']:
                for fallback in [False, True]:
                    name = declaration + str(fallback)
                    good = fallback or declaration == 'supported'
                    scrape_health(server, name, good)
                    if good:
                        server.expect_value(f'fallback_probe{{job="{name}"}}', 29)
                    else:
                        assert server.vector(f'fallback_probe{{job="{name}"}}') == []


def test_f06_t04():
    stamp = int(time.time() * 1000) - 10000
    with temporary_directory() as root, HTTPPeer(lambda r: metrics_response(
            f'precedence_probe{{job="exposed",instance="origin",zone="exporter"}} 47 {stamp}\n')) as peer:
        jobs = []
        for name, settings in [('defaults', {}), ('honor', {'honor_labels': True}), ('clock', {'honor_timestamps': False})]:
            job = scrape_job(name, peer, **settings)
            job['static_configs'][0]['labels'] = {'zone': 'target'}
            jobs.append(job)
        start = time.time()
        with ConfigServer(root, relabel_config(jobs)) as server:
            wait_for(lambda: server.vector('precedence_probe'), lambda rows: len(rows) == 3)
            rows = server.vector('precedence_probe')
            for row in rows:
                label = row['metric']
                assert float(row['value'][1]) == 47
                if label['job'] == 'exposed':
                    assert label['instance'] == 'origin' and label['zone'] == 'exporter'
                    assert not any(k.startswith('exported_') for k in label)
                else:
                    assert label['instance'] == urlsplit(peer.url).netloc and label['zone'] == 'target'
                    assert {k: label[k] for k in ['exported_job', 'exported_instance', 'exported_zone']} == {
                        'exported_job': 'exposed', 'exported_instance': 'origin', 'exported_zone': 'exporter'}
                selector = 'precedence_probe{job="' + label['job'] + '"}'
                actual = float(server.vector('timestamp(' + selector + ')')[0]['value'][1])
                if label['job'] == 'clock':
                    assert start <= actual <= time.time()
                else:
                    assert actual == stamp / 1000


def test_f06_t05():
    text = 'filter_probe{kind="keep",extra="a"} 7\nfilter_probe{kind="drop",extra="b"} 9\n'
    rules = [{'source_labels': ['kind'], 'regex': 'drop', 'action': 'drop'},
             {'source_labels': ['__name__'], 'regex': 'filter_probe', 'target_label': '__name__', 'replacement': 'filtered_probe'},
             {'action': 'labeldrop', 'regex': 'extra'}]
    with temporary_directory() as root, HTTPPeer(lambda r: metrics_response(text)) as peer:
        jobs = [scrape_job('filtered', peer, metric_relabel_configs=rules, sample_limit=1, label_limit=4),
                scrape_job('sample_fail', peer, sample_limit=1),
                scrape_job('label_fail', peer, label_limit=4),
                scrape_job('disabled', peer, sample_limit=0, label_limit=0),
                scrape_job('default', peer),
                scrape_job('automatic', peer, metric_relabel_configs=[{'action': 'drop', 'source_labels': ['__name__'], 'regex': '.*'}])]
        with ConfigServer(root, relabel_config(jobs)) as server:
            scrape_health(server, 'filtered', True)
            row = server.expect_value('filtered_probe', 7)[0]
            assert row['metric']['kind'] == 'keep' and 'extra' not in row['metric']
            server.expect_value('scrape_samples_scraped{job="filtered"}', 2)
            server.expect_value('scrape_samples_post_metric_relabeling{job="filtered"}', 1)
            for name in ['sample_fail', 'label_fail']:
                scrape_health(server, name, False)
                assert server.vector(f'filter_probe{{job="{name}"}}') == []
            for name in ['disabled', 'default']:
                scrape_health(server, name, True)
                rows = server.vector(f'filter_probe{{job="{name}"}}')
                assert {r['metric']['kind']: float(r['value'][1]) for r in rows} == {'keep': 7, 'drop': 9}
            scrape_health(server, 'automatic', True)
            server.expect_value('scrape_samples_scraped{job="automatic"}', 2)
            server.expect_value('scrape_samples_post_metric_relabeling{job="automatic"}', 0)
            assert server.vector('filter_probe{job="automatic"}') == []


def test_f06_t06():
    with temporary_directory() as root, ExitStack() as stack:
        jobs, outcomes = [], []
        for kind in ['name', 'value', 'body']:
            for over in [False, True]:
                if kind == 'body':
                    text = 'prefix_probe 37\nbyte_probe 31\n' + '# padding\n' * 40
                    response = compressed_response(text, 'gzip')
                    limit = len(text.encode()) + (0 if over else 1)
                    setting = {'body_size_limit': str(limit) + 'B'}
                else:
                    labels = {('é' * (17 if over else 16)) if kind == 'name' else 'tag':
                              ('é' * (17 if over else 16)) if kind == 'value' else 'v'}
                    response = family_response('byte_probe', 31, labels=labels)
                    response = PeerResponse(response.status, response.headers,
                        family_response('prefix_probe', 37).body + response.body)
                    setting = {('label_name_length_limit' if kind == 'name' else 'label_value_length_limit'): 32,
                               'scrape_protocols': ['PrometheusProto']}
                peer = stack.enter_context(HTTPPeer(lambda r, response=response: response))
                name = kind + str(over)
                jobs.append(scrape_job(name, peer, **setting)); outcomes.append((name, not over))
                if over:
                    disabled = dict(setting)
                    disabled['body_size_limit' if kind == 'body' else 'label_name_length_limit' if kind == 'name' else 'label_value_length_limit'] = '0' if kind == 'body' else 0
                    jobs.append(scrape_job(name + 'off', peer, **disabled)); outcomes.append((name + 'off', True))
        with ConfigServer(root, relabel_config(jobs)) as server:
            for name, good in outcomes:
                scrape_health(server, name, good)
                if good:
                    server.expect_value(f'byte_probe{{job="{name}"}}', 31)
                    server.expect_value(f'prefix_probe{{job="{name}"}}', 37)
                else:
                    assert server.vector(f'byte_probe{{job="{name}"}}') == []
                    assert server.vector(f'prefix_probe{{job="{name}"}}') == []


def test_f06_t07():
    # Cause classification is a plan handoff: lastError is free prose, with no
    # stable category field. Exercise every failure and both live controls.
    state = [metrics_response('failure_probe 53\n')]
    with temporary_directory() as root, HTTPPeer(lambda r: state[0]) as peer:
        config = relabel_config([scrape_job('failure', peer)])
        with ConfigServer(root, config) as server:
            server.expect_value('failure_probe', 53)
            for bad in [PeerResponse(503), metrics_response('failure_probe{broken 2\n')]:
                state[0] = bad
                scrape_health(server, 'failure', False)
                state[0] = metrics_response('failure_probe 59\n')
                server.expect_value('failure_probe', 59)
                scrape_health(server, 'failure', True)
            # Delay only before the headers. No peer write is attempted after
            # the timeout, so a deliberate transport failure is not swallowed.
            import socket
            import threading
            with socket.socket() as listener:
                listener.bind(('127.0.0.1', 0)); listener.listen(); listener.settimeout(10)
                received, failures = [], []
                def stall():
                    try:
                        conn, _ = listener.accept()
                        with conn:
                            conn.settimeout(2)
                            received.append(conn.recv(4096))
                            time.sleep(1)
                    except BaseException as error:
                        failures.append(error)
                thread = threading.Thread(target=stall); thread.start()
                config['scrape_configs'][0]['static_configs'][0]['targets'] = [f'127.0.0.1:{listener.getsockname()[1]}']
                config_file(server.config_path, config); server.reload()
                scrape_health(server, 'failure', False)
                thread.join(12)
                assert not thread.is_alive() and not failures, failures
                assert len(received) == 1 and received[0].startswith(b'GET /metrics ')
            # The exact same now-closed endpoint establishes connection refusal.
            config_file(server.config_path, config); server.reload()
            before = server.targets()[0]['lastScrape']
            wait_for(server.targets, lambda ts: ts[0]['lastScrape'] != before)
            scrape_health(server, 'failure', False)
            config['scrape_configs'][0]['static_configs'][0]['targets'] = [urlsplit(peer.url).netloc]
            state[0] = metrics_response('failure_probe 61\n')
            config_file(server.config_path, config); server.reload()
            server.expect_value('failure_probe', 61)
            scrape_health(server, 'failure', True)


def test_f06_t08():
    stamp = int(time.time() * 1000)
    state = [metrics_response(f'vanish_probe 13\nexplicit_probe 17 {stamp}\n')]
    with temporary_directory() as root, HTTPPeer(lambda r: state[0]) as peer:
        jobs = [scrape_job('default', peer), scrape_job('tracked', peer, track_timestamps_staleness=True)]
        config = relabel_config(jobs)
        with ConfigServer(root, config) as server:
            for job in ['default', 'tracked']:
                server.expect_value(f'vanish_probe{{job="{job}"}}', 13)
                server.expect_value(f'explicit_probe{{job="{job}"}}', 17)
            state[0] = metrics_response('alive_probe 19\n')
            for job in ['default', 'tracked']:
                server.expect_value(f'alive_probe{{job="{job}"}}', 19)
                scrape_health(server, job, True)
            wait_for(lambda: server.vector('vanish_probe'), lambda rows: rows == [])
            wait_for(lambda: server.vector('explicit_probe{job="tracked"}'), lambda rows: rows == [])
            server.expect_value('explicit_probe{job="default"}', 17)
            for job in config['scrape_configs']:
                job['static_configs'] = []
            config_file(server.config_path, config); server.reload()
            wait_for(server.targets, lambda rows: rows == [])
            wait_for(lambda: server.vector('alive_probe'), lambda rows: rows == [], timeout=25)
            for metric, value in [('vanish_probe', 13), ('explicit_probe', 17), ('alive_probe', 19)]:
                rows = stored_matrix(server, metric, stamp - 2000, int(time.time() * 1000))
                assert len(rows) == 2 and all(any(float(v) == value for _, v in r['values']) for r in rows)


def test_f06_t09():
    with temporary_directory() as root, HTTPPeer(lambda r: hybrid_histogram_response()) as peer:
        for global_setting in [None, True, False]:
            jobs, outcomes = [], []
            cases = [('inherited', None, None), ('job_on', True, None), ('job_off', False, None),
                     ('target_on', False, True), ('target_off', True, False)]
            for name, job_setting, target_setting in cases:
                settings = {'scrape_protocols': ['PrometheusProto']}
                if job_setting is not None:
                    settings['scrape_native_histograms'] = job_setting
                rules = [] if target_setting is None else [set_label('__scrape_native_histograms__', str(target_setting).lower())]
                jobs.append(relabel_job(name, rules, address=urlsplit(peer.url).netloc, **settings))
                enabled = target_setting if target_setting is not None else job_setting if job_setting is not None else bool(global_setting)
                outcomes.append((name, enabled))
            config = relabel_config(jobs)
            if global_setting is not None:
                config['global']['scrape_native_histograms'] = global_setting
            with ConfigServer(root / str(global_setting), config) as server:
                for name, enabled in outcomes:
                    scrape_health(server, name, True)
                    if enabled:
                        h = histogram_observation(server, f'relabel_hybrid{{job="{name}"}}', 2, 2)
                        assert len(h['buckets']) == 1
                        assert float(h['buckets'][0][2]) == 1 and float(h['buckets'][0][3]) == 2
                        assert server.vector(f'relabel_hybrid_count{{job="{name}"}}') == []
                    else:
                        server.expect_value(f'relabel_hybrid_count{{job="{name}"}}', 2)
                        assert server.vector(f'relabel_hybrid{{job="{name}"}}') == []


def test_f06_t10():
    with temporary_directory() as root, HTTPPeer(lambda r: metrics_response(CLASSIC)) as classic, \
            HTTPPeer(lambda r: hybrid_histogram_response()) as hybrid:
        jobs = [scrape_job('default', classic),
                scrape_job('converted', classic, convert_classic_histograms_to_nhcb=True),
                scrape_job('both', classic, convert_classic_histograms_to_nhcb=True, always_scrape_classic_histograms=True),
                scrape_job('native', hybrid, scrape_native_histograms=True, convert_classic_histograms_to_nhcb=True, scrape_protocols=['PrometheusProto']),
                scrape_job('native_both', hybrid, scrape_native_histograms=True, convert_classic_histograms_to_nhcb=True, always_scrape_classic_histograms=True, scrape_protocols=['PrometheusProto'])]
        with ConfigServer(root, relabel_config(jobs)) as server:
            for job in ['default', 'converted', 'both', 'native', 'native_both']:
                scrape_health(server, job, True)
            for job in ['converted', 'both']:
                h = histogram_observation(server, f'scrape_hist{{job="{job}"}}', 6, 12)
                assert [(float(b[1]), float(b[2]), float(b[3])) for b in h['buckets']] == [
                    (float('-inf'), 1, 2), (1, 3, 3), (3, float('inf'), 1)]
            for job in ['default', 'both']:
                server.expect_value(f'scrape_hist_count{{job="{job}"}}', 6)
                server.expect_value(f'scrape_hist_sum{{job="{job}"}}', 12)
                assert {float(r['metric']['le']): float(r['value'][1]) for r in server.vector(f'scrape_hist_bucket{{job="{job}"}}')} == {1: 2, 3: 5, float('inf'): 6}
            assert server.vector('scrape_hist{job="default"}') == []
            assert server.vector('scrape_hist_count{job="converted"}') == []
            for job in ['native', 'native_both']:
                h = histogram_observation(server, f'relabel_hybrid{{job="{job}"}}', 2, 2)
                # Native interval is (.5, 1]; converting the classic part would
                # produce (-Inf, 1], so populations alone cannot show priority.
                assert [(float(b[1]), float(b[2]), float(b[3])) for b in h['buckets']] == [(.5, 1, 2)]
            assert server.vector('relabel_hybrid_count{job="native"}') == []
            server.expect_value('relabel_hybrid_count{job="native_both"}', 2)


def test_f06_t11():
    stamp = int(time.time() * 1000)
    text = ('# HELP metadata_seconds Time spent processing\n# TYPE metadata_seconds counter\n'
            '# UNIT metadata_seconds seconds\n'
            f'metadata_seconds_total{{route="queue"}} 71 # {{trace_id="trace-246",span_id="span-98"}} 2.5 {stamp/1000}\n# EOF\n')
    response = PeerResponse(200, (('Content-Type', 'application/openmetrics-text; version=1.0.0'),), text.encode())
    with temporary_directory() as root, HTTPPeer(lambda r: response) as peer:
        with ConfigServer(root, relabel_config([scrape_job('metadata', peer)]),
                          flags=['--enable-feature=exemplar-storage']) as server:
            server.expect_value('metadata_seconds_total{route="queue"}', 71)
            wait_for(lambda: peer.requests, lambda rows: len(rows) >= 2)
            metadata = wait_for(lambda: server.data('metadata', metric='metadata_seconds'), lambda data: bool(data.get('metadata_seconds')))
            assert metadata['metadata_seconds'] == [{'type': 'counter', 'help': 'Time spent processing', 'unit': 'seconds'}]
            target_metadata = server.data('targets/metadata', metric='metadata_seconds')
            assert len(target_metadata) == 1
            assert {k: target_metadata[0][k] for k in ['type', 'help', 'unit']} == {
                'type': 'counter', 'help': 'Time spent processing', 'unit': 'seconds'}
            data = wait_for(lambda: exemplars_for(server, 'metadata_seconds_total', stamp - 1000, stamp + 1000))
            assert len(data) == 1
            label, examples = next(iter(data.items()))
            assert dict(label)['route'] == 'queue' and dict(label)['__name__'] == 'metadata_seconds_total'
            assert examples == [(stamp, 2.5, {'trace_id': 'trace-246', 'span_id': 'span-98'})]
            server.expect_value('metadata_seconds_total{route="queue"}', 71)


def test_f06_t12():
    # Protobuf conveys names without quoting/escaping ambiguities of text.
    cases = [('温度.室内', {'位置.名': 'north'}, False),
             ('valid:metric_9', {'label_9': 'north'}, True),
             ('9starts_bad', {'label': 'north'}, False),
             ('metric.dot', {'label': 'north'}, False),
             ('valid_metric', {'bad:label': 'north'}, False),
             ('valid_metric', {'9label': 'north'}, False),
             ('valid_metric', {'标签': 'north'}, False),
             ('', {'label': 'north'}, False),
             ('valid_metric', {'': 'north'}, False)]
    with temporary_directory() as root, ExitStack() as stack:
        jobs, expected = [], []
        for i, (metric, labels, legacy_valid) in enumerate(cases):
            response = family_response(metric, 79 + i, labels=labels)
            peer = stack.enter_context(HTTPPeer(lambda r, response=response: response))
            for legacy in [False, True]:
                name = str(i) + str(legacy)
                settings = {'scrape_protocols': ['PrometheusProto']}
                if legacy:
                    settings['metric_name_validation_scheme'] = 'legacy'
                jobs.append(scrape_job(name, peer, **settings))
                expected.append((name, metric, labels, 79 + i, bool(metric) and all(labels) and (not legacy or legacy_valid)))
        with ConfigServer(root, relabel_config(jobs)) as server:
            for name, metric, labels, value, good in expected:
                scrape_health(server, name, good)
                selector = '{__name__="' + metric + '",job="' + name + '"}'
                if good:
                    row = server.expect_value(selector, value)[0]
                    assert all(row['metric'][k] == v for k, v in labels.items())
                else:
                    assert server.vector(selector) == []


def test_f06_t13():
    with temporary_directory() as root, ExitStack() as stack:
        jobs, expected = [], []
        for kind, h, count, total in [('combined', population_histogram(), 8, 0),
                                      ('irreducible', population_histogram(irreducible=True), 2, 1e30)]:
            peer = stack.enter_context(HTTPPeer(lambda r, h=h: family_response('limit_hist', histogram=h)))
            for name, limit in [('default', None), ('disabled', 0), ('bounded', 4 if kind == 'combined' else 1)]:
                settings = {'scrape_native_histograms': True, 'scrape_protocols': ['PrometheusProto']}
                if limit is not None:
                    settings['native_histogram_bucket_limit'] = limit
                job = kind + name
                jobs.append(scrape_job(job, peer, **settings))
                expected.append((job, limit, count, total, kind != 'irreducible' or limit != 1))
        with ConfigServer(root, relabel_config(jobs)) as server:
            for job, limit, count, total, good in expected:
                scrape_health(server, job, good)
                selector = f'limit_hist{{job="{job}"}}'
                if good:
                    h = histogram_observation(server, selector, count, total)
                    if job.startswith('combined'):
                        assert sum(float(b[3]) for b in h['buckets'] if float(b[2]) <= 0) == 4
                        assert sum(float(b[3]) for b in h['buckets'] if float(b[1]) >= 0) == 4
                        assert (len(h['buckets']) <= limit) if limit else (len(h['buckets']) == 8)
                else:
                    assert server.vector(selector) == []


def test_f06_t14():
    with temporary_directory() as root, ExitStack() as stack:
        text = 'compression_probe{zone="west"} 83\n'
        peers = {encoding: stack.enter_context(HTTPPeer(lambda r, encoding=encoding: compressed_response(text, encoding)))
                 for encoding in ['identity', 'gzip', 'zstd']}
        for zstd in [False, True]:
            jobs = [scrape_job(encoding, peer) for encoding, peer in peers.items()]
            jobs.append(scrape_job('no_negotiation', peers['identity'], enable_compression=False))
            flags = ['--enable-feature=zstd-scrape'] if zstd else []
            with ConfigServer(root / str(zstd), relabel_config(jobs), flags=flags) as server:
                for encoding in ['identity', 'gzip', 'zstd']:
                    good = encoding != 'zstd' or zstd
                    scrape_health(server, encoding, good)
                    if good:
                        row = server.expect_value(f'compression_probe{{job="{encoding}"}}', 83)[0]
                        assert row['metric']['zone'] == 'west'
                    else:
                        assert server.vector('compression_probe{job="zstd"}') == []
                    if encoding != 'identity':
                        assert {token.strip().lower() for token in scrape_headers(peers[encoding])['accept-encoding'].split(',')} == ({'gzip', 'zstd'} if zstd else {'gzip'})
                server.expect_value('compression_probe{job="no_negotiation"}', 83)
                headers = [{k.lower(): v for k, v in r.headers} for r in peers['identity'].requests]
                assert any(h['accept-encoding'].strip().lower() == 'identity' for h in headers)
                assert any({token.strip().lower() for token in h['accept-encoding'].split(',')} == ({'gzip', 'zstd'} if zstd else {'gzip'}) for h in headers)
