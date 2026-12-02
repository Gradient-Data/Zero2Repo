# feature: F01
import json
import signal
import time

from _helpers import HTTPPeer, PeerResponse, temporary_directory, write_file, wait_for, http_request, ManagedProcess
from F01_helpers import (ConfigServer, config_file, scrape_job, metrics_response,
                         rules_file, target_jobs, assert_rule_value, duration_seconds, size_bytes)


def test_f01_t01():
    with temporary_directory() as root, HTTPPeer(
            lambda r: metrics_response('config_probe 17\n') if r.target == '/metrics' else PeerResponse(200)) as peer:
        config_file(root / 'config' / 'includes' / 'discovery.json', [{'targets': [peer.url.split('://')[1]]}])
        write_file(root / 'config' / 'includes' / 'token', 'relative-secret')
        config_file(root / 'config' / 'includes' / 'jobs.json', {'scrape_configs': [
            {'job_name': 'included', 'file_sd_configs': [{'files': ['discovery.json']}],
             'authorization': {'credentials_file': 'token'}}]})
        rules_file(root / 'config' / 'rules' / 'rules.json', 23)
        cfg = {'global': {'scrape_interval': '1s', 'evaluation_interval': '1s'},
               'scrape_configs': [scrape_job('main', peer)],
               'scrape_config_files': ['includes/jobs.json'], 'rule_files': ['rules/*.json'],
               'alerting': {'alertmanagers': [{'static_configs': [{'targets': [peer.url.split('://')[1]]}]}]}}
        with ConfigServer(root, cfg) as server:
            effective = server.accepted()
            assert duration_seconds(effective['global']['scrape_interval']) == 1
            assert effective['scrape_configs'][0]['job_name'] == 'main'
            assert effective['alerting']['alertmanagers'][0]['static_configs'][0]['targets'] == [peer.url.split('://')[1]]
            target_jobs(server, ['main', 'included'])
            server.expect_value('config_probe{job="main"}', 17)
            server.expect_value('config_probe{job="included"}', 17)
            assert_rule_value(server, 23)
            def credential_seen():
                for request in peer.requests:
                    authorization = {k.lower(): v for k, v in request.headers}.get('authorization', '')
                    parts = authorization.split()
                    if len(parts) == 2 and parts[0].lower() == 'bearer' and parts[1] == 'relative-secret':
                        return True
                return False
            wait_for(credential_seen, timeout=15, description='relative included credential file')


def test_f01_t02():
    # All these inputs are promised configuration failures, not different error classes.
    with temporary_directory() as root:
        # FP-01.01: valid configuration starts an operational server before
        # the same entry point is asked to reject invalid inputs.
        with ConfigServer(root / 'working', {'global': {'scrape_interval': '2s'}}) as server:
            assert duration_seconds(server.accepted()['global']['scrape_interval']) == 2
        include_a = root / 'a.json'
        include_b = root / 'b.json'
        include_duplicate = root / 'duplicate.json'
        config_file(include_a, {'scrape_configs': [{'job_name': 'same'}]})
        config_file(include_b, {'scrape_configs': [{'job_name': 'same'}]})
        config_file(include_duplicate, {'scrape_configs': [{'job_name': 'same'}, {'job_name': 'same'}]})
        cases = [
            {'scrape_configs': [{'job_name': 'same'}, {'job_name': 'same'}]},
            {'scrape_configs': [{'job_name': 'same'}], 'scrape_config_files': [str(include_a)]},
            {'scrape_config_files': [str(include_a), str(include_b)]},
            {'scrape_config_files': [str(include_duplicate)]},
            {'unknown_configuration_field': True},
            {'scrape_configs': [{'job_name': 'bad', 'unknown_job_field': True}]},
            {'global': {'scrape_interval': '1s', 'scrape_timeout': '2s'}},
            {'scrape_configs': [{'job_name': 'bad', 'scrape_interval': '1s', 'scrape_timeout': '2s'}]},
            'malformed', 'missing',
        ]
        for index, cfg in enumerate(cases):
            server = ConfigServer(root / str(index), cfg if isinstance(cfg, dict) else {}, flags=['--log.format=json'])
            try:
                # The process may have read a valid file already: stop before changing fixtures.
                server.process.close()
                if cfg == 'malformed':
                    write_file(server.config_path, 'global: [unterminated')
                elif cfg == 'missing':
                    server.config_path.unlink()
                with ManagedProcess(server.args) as process:
                    result = process.wait(timeout=20)
                assert result.returncode in (1, 2), result
                logs = [json.loads(line) for line in result.stderr.splitlines() if line]
                assert any(row.get('level') == 'ERROR' and row.get('err') for row in logs), logs
            finally:
                server.process.close()


def test_f01_t03():
    with temporary_directory() as root, HTTPPeer(lambda r: metrics_response(
            'config_probe{very_long_label_name="abcdefghijklmnopqrstuvwxyz0123456789"} 17\n'
            'config_second 19\n')) as peer:
        # Defaults and zero values are separate observations inside the planned identity.
        for index, globals_ in enumerate(({}, {'scrape_interval': '0s', 'scrape_timeout': '0s', 'evaluation_interval': '0s'},
                                            {'scrape_interval': '3s', 'scrape_timeout': '0s'},
                                            {'scrape_interval': '3s'})):
            cfg = {'global': globals_, 'scrape_configs': [scrape_job('defaults', peer)]}
            with ConfigServer(root / f'default-{index}', cfg) as server:
                global_ = server.accepted()['global']
                interval, timeout = (3, 3) if index >= 2 else (60, 10)
                assert duration_seconds(global_['scrape_interval']) == interval
                assert duration_seconds(global_['scrape_timeout']) == timeout
                assert duration_seconds(global_['evaluation_interval']) == 60
                target = target_jobs(server, ['defaults'])[0]
                assert tuple(duration_seconds(target[k]) for k in ('scrapeInterval', 'scrapeTimeout')) == (interval, timeout)

        cfg = {'global': {'scrape_interval': '4s', 'scrape_timeout': '3s', 'evaluation_interval': '2s'},
               'scrape_configs': [scrape_job('inherited', peer),
                                  scrape_job('zero', peer, scrape_interval='0s', scrape_timeout='0s'),
                                  scrape_job('short', peer, scrape_interval='1s'),
                                  scrape_job('explicit', peer, scrape_interval='2s', scrape_timeout='500ms')]}
        with ConfigServer(root / 'inherit', cfg) as server:
            assert duration_seconds(server.accepted()['global']['evaluation_interval']) == 2
            timing = {t['labels']['job']: tuple(duration_seconds(t[k]) for k in ('scrapeInterval', 'scrapeTimeout'))
                      for t in target_jobs(server, ['inherited', 'zero', 'short', 'explicit'])}
            assert timing == {'inherited': (4, 3), 'zero': (4, 3),
                              'short': (1, 1), 'explicit': (2, .5)}

        # Isolate each limit: an omitted and a zero job inherit, an explicit larger
        # limit succeeds on the identical payload, then global zero disables it.
        limits = [('sample_limit', 1, 10), ('label_limit', 3, 20),
                  ('label_name_length_limit', 12, 128), ('label_value_length_limit', 20, 128),
                  ('body_size_limit', '64B', '4KB'), ('target_limit', 1, 10)]
        for index, (key, small, large) in enumerate(limits):
            jobs = [scrape_job('omitted', peer), scrape_job('zero', peer, **{key: 0}),
                    scrape_job('override', peer, **{key: large})]
            if key == 'target_limit':
                for job in jobs:
                    job['static_configs'][0]['targets'].append(peer.url.split('://')[1].replace('127.0.0.1', 'localhost'))
            cfg = {'global': {'scrape_interval': '1s', key: small}, 'scrape_configs': jobs}
            with ConfigServer(root / f'limit-{index}', cfg) as server:
                effective = {j['job_name']: j for j in server.accepted()['scrape_configs']}
                convert = size_bytes if key == 'body_size_limit' else lambda v: v
                assert convert(effective['omitted'][key]) == convert(effective['zero'][key]) == convert(small)
                assert convert(effective['override'][key]) == convert(large)
                for job in ('omitted', 'zero'):
                    wait_for(lambda: server.vector(f'up{{job="{job}"}}'),
                             lambda rows: len(rows) == (2 if key == 'target_limit' else 1)
                             and all(float(r['value'][1]) == 0 for r in rows), timeout=20)
                wait_for(lambda: server.vector('up{job="override"}'),
                         lambda rows: len(rows) == (2 if key == 'target_limit' else 1)
                         and all(float(r['value'][1]) == 1 for r in rows), timeout=20)
                cfg['global'][key] = 0
                config_file(server.config_path, cfg)
                server.reload()
                wait_for(lambda: server.vector('up'),
                         lambda rows: len(rows) == (6 if key == 'target_limit' else 3)
                         and all(float(r['value'][1]) == 1 for r in rows), timeout=20)


def test_f01_t04():
    with temporary_directory() as root, HTTPPeer(lambda r: metrics_response('config_probe 17\n')) as peer:
        rules_file(root / 'config' / 'one.json', 23)
        cfg = {'global': {'scrape_interval': '1s'}, 'rule_files': ['one.json'],
               'scrape_configs': [scrape_job('before', peer)]}
        with ConfigServer(root, cfg) as server:
            initial_start = server.runtime()['startTime']
            server.expect_value('config_probe{job="before"}', 17)
            assert_rule_value(server, 23)
            for name, value, method in [('http', 37, 'http'), ('signal', 41, 'signal')]:
                rules_file(root / 'config' / f'{name}.json', value)
                cfg['rule_files'] = [f'{name}.json']
                cfg['scrape_configs'] = [scrape_job(name, peer)]
                config_file(server.config_path, cfg)
                if method == 'http':
                    server.reload()
                else:
                    # Runtime reload timestamps have only whole-second precision.
                    # Observe the applied configuration below, even when both
                    # reloads complete within the same second.
                    server.process.send_signal(signal.SIGHUP)
                target_jobs(server, [name])
                server.expect_value(f'config_probe{{job="{name}"}}', 17)
                assert_rule_value(server, value)
                runtime = server.runtime()
                assert runtime['reloadConfigSuccess'] is True
                assert runtime['startTime'] == initial_start
            accepted = server.accepted()
            invalid = ['global: [unterminated', {'unknown_configuration_field': True},
                       {'scrape_configs': [{'job_name': 'bad'}, {'job_name': 'bad'}]},
                       {'global': {'scrape_interval': '1s', 'scrape_timeout': '2s'}}]
            for index, update in enumerate(invalid):
                if isinstance(update, str):
                    write_file(server.config_path, update)
                else:
                    config_file(server.config_path, update)
                server.reload(success=False)
                current = server.accepted()
                assert current['global']['scrape_interval'] == accepted['global']['scrape_interval']
                assert current['rule_files'] == accepted['rule_files']
                assert [j['job_name'] for j in current['scrape_configs']] == ['signal']
                target_jobs(server, ['signal'])
                assert_rule_value(server, 41)
                fresh = 53 + index
                peer.responder = lambda r, value=fresh: metrics_response(f'config_probe {value}\n')
                server.expect_value('config_probe{job="signal"}', fresh)
            # Fresh payload proves the preserved job still collects after all failures.
            peer.responder = lambda r: metrics_response('config_probe 53\n')
            server.expect_value('config_probe{job="signal"}', 53)


def test_f01_t05():
    with temporary_directory() as root, HTTPPeer(lambda r: metrics_response('config_probe 17\n')) as peer:
        included = root / 'config' / 'jobs.json'
        rules = root / 'config' / 'rules.json'
        jobs = {'scrape_configs': [scrape_job('included', peer)]}
        config_file(included, jobs)
        rules_file(rules, 23)
        cfg = {'global': {'scrape_interval': '1s'}, 'scrape_config_files': ['jobs.json'], 'rule_files': ['rules.json']}
        with ConfigServer(root, cfg) as server:
            server.expect_value('config_probe{job="included"}', 17)
            assert_rule_value(server, 23)
            for index, broken in enumerate(({'scrape_configs': [{'job_name': 'x'}, {'job_name': 'x'}]},
                           {'scrape_configs': [{'job_name': 'x', 'scrape_interval': '1s', 'scrape_timeout': '2s'}]})):
                config_file(included, broken)
                server.reload(success=False)
                target_jobs(server, ['included'])
                fresh = 59 + index
                peer.responder = lambda r, value=fresh: metrics_response(f'config_probe {value}\n')
                server.expect_value('config_probe{job="included"}', fresh)
            config_file(included, jobs)
            server.reload()
            last_sample = float(server.vector('timestamp(config_record)')[0]['value'][1])
            config_file(rules, {'groups': [{'name': 'broken', 'rules': [{'record': 'config_record', 'expr': '('}]}]})
            server.reload(success=False)
            assert_rule_value(server, 23)
            # Read the stored sample's timestamp, not the query evaluation time:
            # a cached pre-reload result cannot demonstrate continued evaluation.
            wait_for(lambda: server.vector('timestamp(config_record)'),
                     lambda rows: len(rows) == 1 and float(rows[0]['value'][1]) > last_sample,
                     timeout=15, description='preserved rule continues evaluating')
            rules_file(rules, 67)
            server.reload()
            assert_rule_value(server, 67)


def test_f01_t06():
    with temporary_directory() as root, HTTPPeer(lambda r: metrics_response('config_probe 17\n')) as peer:
        cfg = {'global': {'scrape_interval': '1s'}, 'scrape_configs': [scrape_job('before', peer)],
               'scrape_config_files': ['jobs.json'], 'rule_files': ['rules.json']}
        # Identical input changes in disabled and enabled arms, with fresh state.
        for enabled in (False, True):
            directory = root / str(enabled)
            config_file(directory / 'config' / 'jobs.json', {'scrape_configs': [scrape_job('included', peer)]})
            rules_file(directory / 'config' / 'rules.json', 23)
            flags = ['--config.auto-reload-interval=100ms']
            if enabled:
                flags.append('--config.auto-reload')
            with ConfigServer(directory, cfg, flags=flags) as server:
                effective = server.data('status/flags')
                assert effective['config.auto-reload'] == str(enabled).lower()
                if enabled:
                    assert duration_seconds(effective['config.auto-reload-interval']) == 1
                server.expect_value('config_probe{job="before"}', 17)
                server.expect_value('config_probe{job="included"}', 17)
                assert_rule_value(server, 23)
                last = server.runtime()['lastConfigTime']
                updated = dict(cfg, scrape_configs=[scrape_job('after', peer)])
                config_file(server.config_path, updated)
                config_file(directory / 'config' / 'jobs.json', {'scrape_configs': [scrape_job('newincluded', peer)]})
                rules_file(directory / 'config' / 'rules.json', 71)
                if enabled:
                    target_jobs(server, ['after', 'newincluded'])
                    server.expect_value('config_probe{job="after"}', 17)
                    server.expect_value('config_probe{job="newincluded"}', 17)
                    assert_rule_value(server, 71)
                    assert server.runtime()['reloadConfigSuccess'] is True
                    # Separate file-only edits show that each file type independently
                    # triggers reload, in addition to the equivalent contrast above.
                    config_file(server.config_path, dict(cfg, scrape_configs=[scrape_job('mainonly', peer)]))
                    target_jobs(server, ['mainonly', 'newincluded'])
                    server.expect_value('config_probe{job="mainonly"}', 17)
                    config_file(directory / 'config' / 'jobs.json', {'scrape_configs': [scrape_job('includeonly', peer)]})
                    target_jobs(server, ['mainonly', 'includeonly'])
                    server.expect_value('config_probe{job="includeonly"}', 17)
                    rules_file(directory / 'config' / 'rules.json', 73)
                    assert_rule_value(server, 73)
                    # Four sequentially observed changes cannot all be applied at
                    # the requested subsecond interval. Across four checks the
                    # first phase is unknown, leaving three full one-second
                    # intervals; allow a full second of observation reserve.
                    began = time.monotonic()
                    for index in range(4):
                        phase = f'phase_{index}'
                        config_file(server.config_path, dict(cfg, scrape_configs=[scrape_job(phase, peer)]))
                        target_jobs(server, [phase, 'includeonly'])
                    assert time.monotonic() - began >= 2
                else:
                    # Several opportunities for the requested short interval; accepted state
                    # remains positively observable and operational throughout.
                    deadline = time.monotonic() + 3
                    while time.monotonic() < deadline:
                        assert {t['labels']['job'] for t in server.targets()} == {'before', 'included'}
                        assert server.runtime()['lastConfigTime'] == last
                        assert_rule_value(server, 23)
                        time.sleep(.1)
                    server.reload()
                    target_jobs(server, ['after', 'newincluded'])
                    assert_rule_value(server, 71)
        directory = root / 'default'
        config_file(directory / 'config' / 'jobs.json', {'scrape_configs': []})
        rules_file(directory / 'config' / 'rules.json', 23)
        began = time.monotonic()
        with ConfigServer(directory, cfg, flags=['--config.auto-reload']) as server:
            assert duration_seconds(server.data('status/flags')['config.auto-reload-interval']) == 30
            server.expect_value('config_probe{job="before"}', 17)
            config_file(server.config_path, dict(cfg, scrape_configs=[scrape_job('default_after', peer)]))
            wait_for(server.targets, lambda ts: {t['labels']['job'] for t in ts} == {'default_after'}, timeout=45)
            server.expect_value('config_probe{job="default_after"}', 17)
            # The first check's phase is unspecified. A second observed update
            # supplies one full default period regardless of the initial phase.
            config_file(server.config_path, dict(cfg, scrape_configs=[scrape_job('default_again', peer)]))
            wait_for(server.targets, lambda ts: {t['labels']['job'] for t in ts} == {'default_again'}, timeout=45)
            assert time.monotonic() - began >= 29
            server.expect_value('config_probe{job="default_again"}', 17)
            assert server.runtime()['reloadConfigSuccess'] is True


def test_f01_t07():
    from F01_helpers import exposition_samples

    def respond(request):
        if request.target == '/metrics':
            return metrics_response('config_probe{owner="series-owner"} 17\n')
        return PeerResponse(200)

    with temporary_directory() as root, HTTPPeer(respond) as peer:
        rules_file(root / 'config' / 'rules.json', 23, alert=True)
        external = {'site': '${F01_SITE}', 'owner': 'external-owner',
                    'missing': '${F01_UNDEFINED}', 'escaped': '$$F01_SITE',
                    'joined': 'zone-$F01_SITE', 'empty_expansion': 'pre-${F01_UNDEFINED}-post'}
        cfg = {'global': {'scrape_interval': '1s', 'evaluation_interval': '1s', 'external_labels': external},
               'scrape_configs': [scrape_job('labels', peer)], 'rule_files': ['rules.json'],
               'alerting': {'alertmanagers': [{'static_configs': [{'targets': [peer.url.split('://')[1]]}]}]}}
        # External-label delivery must not depend on initial destination discovery
        # preceding the first firing evaluation and its default resend wait.
        with ConfigServer(root, cfg, env={'F01_SITE': 'east', 'F01_UNDEFINED': None},
                          flags=('--rules.alert.resend-delay=1s',)) as server:
            server.expect_value('config_probe', 17)
            expected = {'site': 'east', 'owner': 'series-owner', 'missing': '',
                        'escaped': '$F01_SITE', 'joined': 'zone-east', 'empty_expansion': 'pre--post'}
            response = http_request(server.url + '/federate', params={'match[]': 'config_probe'},
                                    headers={'Accept': 'text/plain; version=0.0.4'})
            assert response.status == 200
            samples = [(labels, value) for labels, value in exposition_samples(response.text())
                       if labels['__name__'] == 'config_probe']
            assert len(samples) == 1 and samples[0][1] == 17
            for key, value in expected.items():
                assert samples[0][0].get(key, '') == value

            def alerts():
                return [alert for r in peer.requests if r.target == '/api/v2/alerts'
                        for alert in json.loads(r.body) if alert['labels'].get('alertname') == 'ConfigAlert']
            delivered = wait_for(alerts, timeout=50, description='Alertmanager delivery')
            for alert in delivered:
                for key, value in dict(expected, owner='alert-owner').items():
                    assert alert['labels'].get(key, '') == value
