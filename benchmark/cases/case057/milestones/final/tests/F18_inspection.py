# feature: F18
"""Acceptance observations for monitoring inspection and the served expression UI."""
import contextlib
import datetime
import re
import time
from urllib.parse import urlencode, urlsplit, parse_qs

from _helpers import HTTPPeer, PeerResponse, http_request, wait_for, write_file
from F01_helpers import ConfigServer, config_file, config_yaml, scrape_job, metrics_response, duration_seconds
from F02_helpers import relabel_config, relabel_job, set_label, relabel_steps, target_for
from F03_helpers import (StorageServer, send_storage, storage_series, import_storage,
                         live_ranges, persisted_ranges)
from F06_helpers import scrape_health
from F11_helpers import recording_config
from F00_helpers import telemetry
from F17_helpers import AgentServer
from F18_helpers import (MonitoringBrowser, NotificationStream, notification_date,
                         log_records, assert_build_version)


def test_targets_and_relabel_inspection(tmp_path):
    with HTTPPeer(lambda r: time.sleep(.08) or metrics_response('inspection_measure 29\n')) as good, HTTPPeer(lambda r: PeerResponse(503)) as bad:
        config = relabel_config([
            relabel_job('live', [set_label('stage', 'one'), set_label('stage', 'two')],
                        address=urlsplit(good.url).netloc, labels={'origin': 'discovered'}),
            scrape_job('failed', bad),
            relabel_job('discard', [set_label('stage', 'one'), {'action': 'drop', 'source_labels': ['stage'], 'regex': 'one'}])])
        with ConfigServer(tmp_path, config) as server:
            lower = time.time() - 2
            up = scrape_health(server, 'live', True)
            down = scrape_health(server, 'failed', False)
            all_targets = wait_for(lambda: server.data('targets'), lambda d: len(d['droppedTargets']) == 1)
            assert {t['scrapePool'] for t in all_targets['activeTargets']} == {'live', 'failed'}
            assert up['discoveredLabels']['origin'] == 'discovered'
            assert 'stage' not in up['discoveredLabels']
            assert up['labels']['stage'] == 'two'
            assert up['scrapeUrl'] == good.url + '/metrics'
            assert down['scrapeUrl'] == bad.url + '/metrics'
            for target in (up, down):
                timestamp = datetime.datetime.fromisoformat(target['lastScrape'].replace('Z', '+00:00')).timestamp()
                assert lower <= timestamp <= time.time()
                assert target['lastScrapeDuration'] >= 0
            assert up['lastScrapeDuration'] >= .05  # Includes the peer's independently imposed 80 ms wait.
            assert up['lastError'] == ''
            assert down['lastError']
            for state, active, dropped in [('active', 2, 0), ('dropped', 0, 1)]:
                rows = server.data('targets', state=state)
                assert len(rows['activeTargets']) == active
                assert len(rows['droppedTargets']) == dropped
            rows = server.data('targets', scrapePool='live')
            assert [t['scrapePool'] for t in rows['activeTargets']] == ['live']
            assert rows['droppedTargets'] == []
            steps = relabel_steps(server, 'live', up['discoveredLabels'])
            assert [s['output']['stage'] for s in steps] == ['one', 'two']
            assert all(s['keep'] for s in steps)
            assert [s['rule']['target_label'] for s in steps] == ['stage', 'stage']
            dropped = all_targets['droppedTargets'][0]
            steps = relabel_steps(server, 'discard', dropped['discoveredLabels'])
            assert steps[0]['output']['stage'] == 'one' and steps[0]['keep'] is True
            assert steps[1]['keep'] is False and steps[1]['rule']['action'] == 'drop'
            with MonitoringBrowser() as browser:
                browser.navigate(server.url + '/targets')
                browser.contains(good.url + '/metrics', bad.url + '/metrics')
                browser.navigate(server.url + '/targets?health=down')
                body = browser.contains(bad.url + '/metrics')
                assert good.url + '/metrics' not in body
                browser.navigate(server.url + '/targets?health=up')
                body = browser.contains(good.url + '/metrics')
                assert bad.url + '/metrics' not in body


def test_configuration_runtime_and_features(tmp_path):
    with HTTPPeer(lambda r: metrics_response('state_probe 3\n')) as peer:
        config = relabel_config([scrape_job('ordinary-config', peer, basic_auth={'username': 'reader', 'password': 'inspection-private-password'})])
        for enabled in (False, True):
            flags = ('--query.timeout=23s',) + (('--web.enable-admin-api', '--enable-feature=promql-experimental-functions') if enabled else ())
            before = time.time()
            with ConfigServer(tmp_path / str(enabled), config, flags=flags) as server:
                accepted = server.data('status/config')['yaml']
                job = config_yaml(accepted)['scrape_configs'][0]
                assert job['job_name'] == 'ordinary-config'
                assert job['basic_auth']['username'] == 'reader'
                assert 'inspection-private-password' not in accepted
                assert job['basic_auth']['password'] != 'inspection-private-password'
                settings = server.data('status/flags')
                assert duration_seconds(settings['query.timeout']) == 23
                assert settings['web.enable-admin-api'] == str(enabled).lower()
                build = server.data('status/buildinfo')
                assert_build_version(build['version'])
                runtime = server.runtime()
                started = datetime.datetime.fromisoformat(runtime['startTime'].replace('Z', '+00:00')).timestamp()
                assert before - 1 <= started <= time.time()
                assert runtime['reloadConfigSuccess'] is True
                previous_reload = datetime.datetime.fromisoformat(runtime['lastConfigTime'].replace('Z', '+00:00'))
                write_file(server.config_path, 'global: [invalid')
                server.reload(success=False)
                assert server.accepted()['scrape_configs'][0]['job_name'] == 'ordinary-config'
                reloaded = dict(config, scrape_configs=[dict(config['scrape_configs'][0], job_name='reloaded-config')])
                config_file(server.config_path, reloaded)
                server.reload()
                assert server.accepted()['scrape_configs'][0]['job_name'] == 'reloaded-config'
                assert datetime.datetime.fromisoformat(server.runtime()['lastConfigTime'].replace('Z', '+00:00')) >= previous_reload
                features = server.data('features')
                assert features['api']['admin'] is enabled
                assert features['velmora']['agent_mode'] is False
                assert features['velmora']['server_mode'] is True
                assert features['promql_functions']['sort_by_label'] is enabled


def test_storage_statistics_inventory_and_recovery(tmp_path):
    now = int(time.time() * 1000)
    historical = [(name, group, now - 4 * 3600000 + offset, value)
                  for name, group, value in [('inventory_a', 'east', 7), ('inventory_a', 'west', 11), ('inventory_b', 'east', 19)]
                  for offset in (0, 1000)]
    import_storage(tmp_path, historical)
    inventory = persisted_ranges(tmp_path / 'data')
    with StorageServer(tmp_path) as server:
        blocks = live_ranges(server)
        assert [(r['start'], r['end'], r['samples']) for r in blocks] == [(r['start'], r['end'], r['samples']) for r in inventory]
        assert sum(r['samples'] for r in blocks) == len(historical)
        stats = server.data('status/tsdb/blocks')['blocks']
        for block in stats:
            expected_series = {(name, group) for name, group, timestamp, value in historical
                               if block['minTime'] <= timestamp < block['maxTime']}
            assert block['stats']['numSeries'] == len(expected_series)
    # Isolate exact live cardinalities from the implementation's historical partition.
    head_root=tmp_path/'head-only'
    with StorageServer(head_root) as server:
        rows = [storage_series({'__name__': name, 'zone': zone}, [(now, value)])
                for name, zone, value in [('head_a', 'east', 2), ('head_a', 'west', 4), ('head_b', 'east', 6)]]
        assert send_storage(server, *rows).status == 204
        state = server.data('status/tsdb')
        assert state['headStats']['numSeries'] == 3
        assert {r['name']: r['value'] for r in state['seriesCountByMetricName']} == {'head_a': 2, 'head_b': 1}
        assert {r['name']: r['value'] for r in state['labelValueCountByLabelName']} == {'__name__': 2, 'zone': 2}
        assert {r['name']: r['value'] for r in state['seriesCountByLabelValuePair']} == {'__name__=head_a': 2, '__name__=head_b': 1, 'zone=east': 2, 'zone=west': 1}
        assert server.process.stop(force=True).returncode == -9
    with StorageServer(head_root) as server:
        replay = server.data('status/walreplay')
        assert replay['min'] <= replay['current']
        assert replay['current'] == replay['max']
        assert server.data('status/tsdb')['headStats']['numSeries'] == 3
        server.expect_value('head_a{zone="west"}', 4)


def test_browser_queries_graphs_and_exploration(tmp_path):
    with StorageServer(tmp_path) as server, MonitoringBrowser() as browser:
        now = int(time.time() * 1000)
        assert send_storage(server, storage_series({'__name__': 'browser_temperature', 'station': 'ridge'}, [(now-125000,37.25),(now-65000,91.5),(now-5000,37.25)]),
                            storage_series({'__name__': 'browser_histogram', 'station': 'ridge'}, histograms=[now])).status == 204
        browser.navigate(server.url + '/query')
        browser.expression('browser_temperature')
        browser.contains('station', 'ridge')
        browser.table_value(37.25)
        browser.expression('browser_histogram')
        browser.contains('station', 'ridge')
        # Histogram values must be rendered, not merely their series labels.
        summary = browser.contains('Count:', 'Sum:')
        assert float(re.search(r'Count:\s*(\S+)', summary)[1]) == 6
        assert float(re.search(r'Sum:\s*(\S+)', summary)[1]) == .75
        end = datetime.datetime.fromtimestamp(now / 1000, datetime.timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
        browser.navigate(server.url + '/query?' + urlencode({'g0.expr': 'browser_temperature', 'g0.tab': 'graph', 'g0.range_input': '2m', 'g0.end_input': end, 'g0.res_type': 'custom', 'g0.res_step': '15'}))
        browser.contains('Graph')
        def range_requests():
            browser.text()
            return [r for r in browser.requests if urlsplit(r['url']).path == '/api/v1/query_range' and parse_qs(urlsplit(r['url']).query).get('query') == ['browser_temperature']]
        request = wait_for(range_requests, timeout=20)[-1]
        params = parse_qs(urlsplit(request['url']).query)
        assert float(params['end'][0]) - float(params['start'][0]) == 120
        try: step=float(params['step'][0])
        except ValueError: step=duration_seconds(params['step'][0])
        assert step == 15
        assert float(params['end'][0]) == now // 1000
        browser.graph_value(37.25)
        browser.graph_value(91.5)
        browser.click('Table')
        browser.expression('sum(')
        browser.contains('Error executing query')
        warning=f'sum({{__name__=~"browser_histogram|browser_temperature"}} @ {now/1000}) or vector(19)'
        reply=http_request(server.url+'/api/v1/query',params={'query':warning}).json()
        assert reply['status']=='success' and reply.get('warnings'),reply
        # The visible result and warning are verified through the browser.
        browser.expression(warning)
        browser.contains('Query warning')
        browser.table_value(19)
        browser.click('Show query options')
        browser.click('Explore metrics')
        wait_for(lambda:browser.evaluate('[...document.querySelectorAll("tr")].filter(r=>r.querySelector(\'[title="Explore metric"]\')).map(r=>r.innerText)'),lambda rows:all(any(name in r for r in rows) for name in ('browser_temperature','browser_histogram')),timeout=20)
        assert browser.evaluate('''(() => {const row=[...document.querySelectorAll('tr')].find(r=>r.innerText.includes('browser_temperature')); if(!row)return false; row.querySelector('[title="Explore metric"]').click(); return true;})()''')
        wait_for(lambda: browser.evaluate('document.querySelector("dialog[open],[role=dialog]")?.innerText || ""'), lambda t: 'station' in t and 'ridge' in t, timeout=15)


def test_browser_operator_views_and_agent(tmp_path):
    with HTTPPeer(lambda r: metrics_response('view_measure 1\n')) as peer, HTTPPeer(lambda r: PeerResponse(200, (('Content-Type', 'application/json'),), b'{}')) as am:
        config = recording_config(tmp_path, [{'name': 'view-rules', 'rules': [
            {'record': 'view_record', 'expr': 'vector(17)'},
            {'record': 'view_broken', 'expr': 'vector(1) + on() group_left() (vector(1) or label_replace(vector(2), "x", "two", "", ""))'},
            {'alert': 'ViewFiring', 'expr': 'vector(1)'},
            {'alert': 'ViewPending', 'expr': 'vector(1)', 'for': '1h'}]}])
        config.update(scrape_configs=[scrape_job('view-source', peer)], alerting={'alertmanagers': [{'static_configs': [{'targets': [urlsplit(am.url).netloc]}]}]})
        with ConfigServer(tmp_path / 'server', config, flags=('--query.timeout=23s',)) as server, MonitoringBrowser() as browser:
            server.expect_value('view_record', 17)
            for route, content in [('targets', ['view-source', urlsplit(peer.url).netloc]),
                                   ('service-discovery', ['view-source']),
                                   ('rules', ['view_record', 'ViewFiring', 'ViewPending']),
                                   ('alerts', ['ViewFiring', 'ViewPending', 'Firing', 'Pending']),
                                   ('alertmanager-discovery', [urlsplit(am.url).netloc]),
                                   ('config', ['view-source', 'scrape_configs']),
                                   ('flags', ['query.timeout']), ('status', ['Runtime'])]:
                browser.navigate(server.url + '/' + route)
                browser.contains(*content)
                if route == 'flags':
                    rows = browser.evaluate('[...document.querySelectorAll("tr")].map(r=>[...r.querySelectorAll("td")].map(c=>c.textContent.trim()))')
                    values = [r[1] for r in rows if len(r) == 2 and r[0] == '--query.timeout']
                    assert len(values) == 1
                    assert duration_seconds(values[0]) == 23
                if route == 'rules':
                    for name, health in [('view_record', 'ok'), ('view_broken', 'err')]:
                        wait_for(lambda: browser.evaluate('[...document.querySelectorAll("button[aria-expanded]")].filter(e=>e.textContent.includes(' + repr(name) + ')).map(e=>e.textContent.toLowerCase())'),
                                 lambda rows: len(rows) == 1 and health in rows[0], timeout=15)
                if route == 'alerts':
                    for name, state in [('ViewFiring', 'firing'), ('ViewPending', 'pending')]:
                        assert browser.evaluate('[...document.querySelectorAll("button[aria-expanded]")].find(e=>e.textContent.includes(' + repr(name) + ')).click() === undefined')
                        rows = wait_for(lambda: browser.evaluate('[...document.querySelectorAll("tbody tr")].map(r=>[...r.querySelectorAll(":scope > td")].map(c=>c.textContent.trim()))'),
                                        lambda rows: any(len(r) >= 2 and name in r[0] for r in rows))
                        assert [r[1].lower() for r in rows if len(r) >= 2 and name in r[0]] == [state]
        with AgentServer(tmp_path / 'agent', relabel_config([scrape_job('agent-view-source', peer)])) as agent, MonitoringBrowser() as browser:
            wait_for(lambda: target_for(agent, 'agent-view-source'), lambda t: t['health'] == 'up')
            browser.navigate(agent.url + '/agent')
            browser.contains('Agent')
            links = browser.evaluate('[...document.querySelectorAll("a")].map(e=>new URL(e.href).pathname)')
            assert '/query' not in links
            assert browser.evaluate('document.querySelector("[role=textbox][contenteditable=true]") === null')
            browser.navigate(agent.url + '/targets')
            browser.contains('agent-view-source', urlsplit(peer.url).netloc)
            browser.navigate(agent.url + '/status')
            browser.contains('Runtime')


def test_telemetry_tracks_real_activity(tmp_path):
    with HTTPPeer(lambda r: metrics_response('telemetry_measure 5\n')) as source, HTTPPeer(lambda r: PeerResponse(503)) as discovery:
        discovery.responder = lambda r: PeerResponse(200, (('Content-Type', 'application/json'),), ('[{"targets":["' + urlsplit(source.url).netloc + '"]}]').encode())
        rules = tmp_path / 'telemetry-rules.json'
        config_file(rules, {'groups': [{'name': 'activity', 'interval': '300ms', 'rules': [{'record': 'activity_record', 'expr': 'vector(5)'}]}]})
        config = {'global': {'scrape_interval': '300ms', 'scrape_timeout': '200ms'}, 'rule_files': [str(rules)],
                  'scrape_configs': [{'job_name': 'observed', 'http_sd_configs': [{'url': discovery.url, 'refresh_interval': '300ms'}]}]}
        with ConfigServer(tmp_path / 'server', config) as server:
            server.expect_value('up{job="observed"}', 1)
            server.expect_value('activity_record', 5)
            assert telemetry(server, 'velmora_sd_http_failures_total') == 0
            assert telemetry(server, 'velmora_rule_evaluation_failures_total') == 0
            baseline = telemetry(server, 'velmora_rule_evaluations_total')
            config_file(rules, {'groups': [{'name': 'activity', 'interval': '300ms', 'rules': [
                {'record': 'activity_record', 'expr': 'vector(1) / on() group_left() (label_replace(vector(1), "x", "a", "", "") or label_replace(vector(1), "x", "b", "", ""))'}]}]})
            server.reload()
            server.expect_value('up{job="observed"}',1)
            wait_for(lambda:telemetry(server,'velmora_rule_evaluation_failures_total'),lambda n:n>0,timeout=20)
            baseline=telemetry(server,'velmora_rule_evaluations_total')
            failures=telemetry(server,'velmora_rule_evaluation_failures_total')
            discovery_failures=telemetry(server,'velmora_sd_http_failures_total')
            source.responder=lambda r:PeerResponse(503)
            server.expect_value('up{job="observed"}', 0)
            discovery.responder=lambda r:PeerResponse(503)
            wait_for(lambda: telemetry(server, 'velmora_sd_http_failures_total'), lambda n: n > discovery_failures, timeout=20)
            assert target_for(server,'observed')['labels']['job']=='observed'
            wait_for(lambda: telemetry(server, 'velmora_rule_evaluation_failures_total'), lambda n: n > failures, timeout=20)
            assert telemetry(server, 'velmora_rule_evaluations_total') > baseline


def test_query_and_scrape_failure_log_rotation(tmp_path):
    query_log, scrape_log = tmp_path / 'queries.jsonl', tmp_path / 'scrapes.jsonl'
    with HTTPPeer(lambda r: metrics_response('logging_measure 2\n')) as source:
        config = relabel_config([scrape_job('logged-target', source)])
        config['global'].update(query_log_file=str(query_log), scrape_failure_log_file=str(scrape_log))
        with ConfigServer(tmp_path / 'server', config) as server:
            server.expect_value('up{job="logged-target"}', 1)
            server.expect_value('vector(73)', 73)
            wait_for(lambda: log_records(query_log), lambda rows: any(r.get('params', {}).get('query') == 'vector(73)' for r in rows))
            source.responder = lambda r: PeerResponse(503)
            scrape_health(server, 'logged-target', False)
            rows = wait_for(lambda: log_records(scrape_log), bool)
            assert all(r['level'] == 'ERROR' and r['job_name'] == 'logged-target' and r['target'] == source.url + '/metrics' for r in rows)
            rotated_query, rotated_scrape = tmp_path / 'old-queries', tmp_path / 'old-scrapes'
            query_log.rename(rotated_query)
            scrape_log.rename(rotated_scrape)
            server.reload()
            server.expect_value('vector(89)', 89)
            wait_for(lambda: log_records(query_log), lambda rows: any(r.get('params', {}).get('query') == 'vector(89)' for r in rows))
            rows = wait_for(lambda: log_records(scrape_log), bool)
            assert all(r['level'] == 'ERROR' and r['job_name'] == 'logged-target' and r['target'] == source.url + '/metrics' for r in rows)
            assert not any(r.get('params', {}).get('query') == 'vector(89)' for r in log_records(rotated_query))
            # After reload has completed, further failed scrapes must reach only
            # the configured path, not a stale handle to the renamed file.
            old_rows = log_records(rotated_scrape)
            new_count = len(rows)
            wait_for(lambda: log_records(scrape_log), lambda records: len(records) > new_count)
            assert log_records(rotated_scrape) == old_rows


def test_status_notifications_live_and_capacity(tmp_path):
    config = {'scrape_configs': []}
    for explicit_limit in (2, None):
        flags = () if explicit_limit is None else (f'--web.max-notifications-subscribers={explicit_limit}',)
        with ConfigServer(tmp_path / str(explicit_limit), config, flags=flags) as server, contextlib.ExitStack() as stack:
            assert server.data('notifications') == []
            stream = stack.enter_context(NotificationStream(server))
            assert stream.status == 200
            before = time.time()
            write_file(server.config_path, 'global: [invalid')
            server.reload(success=False)
            activated = stream.event()
            assert activated['active'] is True and activated['text']
            assert before - 1 <= notification_date(activated) <= time.time()
            listed = server.data('notifications')
            assert len(listed) == 1 and listed[0] == activated
            second = stack.enter_context(NotificationStream(server))
            assert second.status == 200
            assert second.event() == activated
            followers = [stream, second]
            for _ in range((explicit_limit or 16) - 2):
                follower = stack.enter_context(NotificationStream(server))
                assert follower.status == 200
                assert follower.event() == activated
                followers.append(follower)
            with NotificationStream(server) as refused:
                assert refused.status == 204
            followers[-1].close()
            def acquire():
                candidate = NotificationStream(server)
                if candidate.status == 204:
                    candidate.close()
                    return None
                return candidate
            replacement = wait_for(acquire, timeout=10, description='freed notification subscriber slot')
            stack.callback(replacement.close)
            assert replacement.status == 200 and replacement.event() == activated
            config_file(server.config_path, config)
            server.reload()
            removed = stream.event()
            assert removed['active'] is False
            # Every live subscriber must receive removal, including one that
            # obtained its active notification from the initial snapshot.
            for follower in followers[1:-1] + [replacement]:
                assert follower.event() == removed
            assert removed['text'] == activated['text']
            assert notification_date(removed) == notification_date(activated)
            assert server.data('notifications') == []
