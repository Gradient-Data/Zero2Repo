# feature: F17
"""Agent collection inspection and mode boundaries."""
import pathlib
import time

from _helpers import (temporary_directory, HTTPPeer, PeerResponse, http_request,
                      wait_for, run_command)
from F01_helpers import config_file, metrics_response, rules_file
from F02_helpers import target_for
from F17_helpers import AgentServer
from F18_helpers import assert_build_version
from F00_remote_helpers import RemotePeer
from F00_helpers import sent_rows,write_destination


def test_f17_t01():
    with temporary_directory() as root, RemotePeer() as destination, HTTPPeer(lambda r: metrics_response(
            'agent_collected{part="a"} 12.5\nagent_collected{part="b"} 71\n'
            'agent_collected{part="c"} -3\n')) as source:
        discovery = config_file(root / 'targets.json', [
            {'targets': [source.url.split('://')[1]], 'labels': {'site': 'north'}}])
        config = {'global': {'scrape_interval': '500ms', 'scrape_timeout': '400ms'},
                  'remote_write': [write_destination(destination)],
                  'scrape_configs': [{'job_name': 'edge', 'file_sd_configs': [
                      {'files': [str(discovery)], 'refresh_interval': '1s'}],
                      'relabel_configs': [{'source_labels': ['site'], 'target_label': 'region'},
                                          {'action': 'labeldrop', 'regex': 'site'}],
                      'metric_relabel_configs': [{'source_labels': ['part'], 'regex': 'b', 'action': 'drop'}]}]}
        began=int(time.time()*1000)
        with AgentServer(root / 'live', config) as agent:
            target = wait_for(lambda: target_for(agent, 'edge'), lambda t: t['health'] == 'up')
            assert target['labels'] == {'instance': source.url.split('://')[1], 'job': 'edge', 'region': 'north'}
            assert target['discoveredLabels']['site'] == 'north'
            assert source.requests
            assert target['scrapeUrl'] == source.url + '/metrics'
            assert not target['lastError']
            assert target['lastScrapeDuration'] >= 0
            # FP17.01: observe actual selected measurements, independently of
            # Agent health/counters. Batching and delivery order are not fixed.
            identity={'instance':source.url.split('://')[1],'job':'edge','region':'north'}
            def delivered(name, value, extra=None, earliest=began):
                wanted=dict(identity,__name__=name,**(extra or {}))
                return [(ts,v) for row in sent_rows(destination,name) if row['labels']==wanted
                        for ts,v in row['samples'] if earliest<=ts<=int(time.time()*1000)+1000 and v==value]
            wait_for(lambda:delivered('agent_collected',12.5,{'part':'a'}),timeout=30)
            wait_for(lambda:delivered('agent_collected',-3,{'part':'c'}),timeout=30)
            wait_for(lambda:delivered('scrape_samples_scraped',3),timeout=30)
            wait_for(lambda:delivered('scrape_samples_post_metric_relabeling',2),timeout=30)
            assert not any(r['labels'].get('part')=='b' for r in sent_rows(destination,'agent_collected'))
            changed=int(time.time()*1000)
            source.responder=lambda r:metrics_response('agent_collected{part="a"} 29.75\nagent_collected{part="b"} 83\nagent_collected{part="c"} -7\n')
            wait_for(lambda:delivered('agent_collected',29.75,{'part':'a'},changed),timeout=30)
            wait_for(lambda:delivered('agent_collected',-7,{'part':'c'},changed),timeout=30)
            assert not any(r['labels'].get('part')=='b' for r in sent_rows(destination,'agent_collected'))
            # Collection failure is observable without querying local samples.
            source.responder = lambda r: PeerResponse(503)
            failed = wait_for(lambda: target_for(agent, 'edge'),
                              lambda row: row['health'] == 'down' and bool(row['lastError']),
                              timeout=10, description='Agent failed scrape inspection')
            assert failed['labels'] == target['labels']
            wait_for(lambda:delivered('up',0,earliest=changed),timeout=30)



def test_f17_t02():
    with temporary_directory() as root, HTTPPeer(lambda r: metrics_response('agent_inspection 8\n')) as source:
        config = {'global': {'scrape_interval': '500ms', 'scrape_timeout': '400ms'},
                  'scrape_configs': [{'job_name': 'inspection', 'static_configs': [
                      {'targets': [source.url.split('://')[1]], 'labels': {'location': 'rack'}}]}]}
        with AgentServer(root / 'inspect', config, flags=['--web.enable-admin-api']) as agent:
            target = wait_for(lambda: target_for(agent, 'inspection'), lambda t: t['health'] == 'up')
            assert target['discoveredLabels']['location'] == 'rack'
            assert target['labels']['location'] == 'rack'
            assert agent.accepted()['scrape_configs'][0]['job_name'] == 'inspection'
            assert agent.data('scrape_pools')['scrapePools'] == ['inspection']
            assert_build_version(agent.data('status/buildinfo')['version'])
            for route in ('/-/healthy', '/-/ready', '/service-discovery'):
                response = http_request(agent.url + route)
                assert response.status == 200, response
            routes = [('GET', 'query'), ('GET', 'query_range'), ('GET', 'query_exemplars'),
                      ('GET', 'labels'), ('GET', 'label/job/values'), ('GET', 'series'),
                      ('GET', 'rules'), ('GET', 'alerts'), ('GET', 'alertmanagers'),
                      ('GET', 'status/tsdb'), ('GET', 'status/tsdb/blocks'),
                      ('POST', 'admin/tsdb/delete_series'), ('POST', 'admin/tsdb/clean_tombstones'),
                      ('POST', 'admin/tsdb/snapshot')]
            for method, route in routes:
                response = http_request(agent.url + '/api/v1/' + route, method=method,
                                        params={'query': 'vector(1)', 'match[]': 'agent_inspection'})
                assert response.status == 422, (route, response)
                result = response.json()
                assert result['status'] == 'error', result
                assert result['errorType'] == 'execution', result
                assert result['error'], result
        rules_file(root / 'rules.yml', 7, record='agent_forbidden_rule')
        incompatible = [
            {'rule_files': [str(root / 'rules.yml')]},
            {'alerting': {'alertmanagers': [{'static_configs': [{'targets': ['127.0.0.1:1']}]}]}},
            {'remote_read': [{'url': 'http://127.0.0.1:1/read'}]},
        ]
        for index, addition in enumerate(incompatible):
            path = config_file(root / f'invalid-{index}.json', dict(config, **addition))
            result = run_command([str(pathlib.Path.cwd() / 'velmora'), '--agent', '--config.file=' + str(path)])
            assert result.returncode == 2, result
            assert result.stderr, result
        # Each distinct server-only choice enumerated in FP-17.02 must refuse
        # independently; combining flags would hide an ignored selection.
        for index, flag in enumerate(('--storage.tsdb.path=' + str(root / 'server-data'),
                                      '--storage.tsdb.retention.time=1d',
                                      '--storage.tsdb.retention.size=1GB',
                                      '--storage.tsdb.block-reload-interval=1m',
                                      '--query.lookback-delta=1m',
                                      '--query.timeout=1m', '--query.max-samples=1000',
                                      '--storage.remote.read-sample-limit=10',
                                      '--web.search.max-limit=10',
                                      '--rules.alert.for-outage-tolerance=1m',
                                      '--rules.alert.for-grace-period=1m',
                                      '--rules.alert.resend-delay=1m',
                                      '--alertmanager.notification-queue-capacity=10')):
            path = config_file(root / f'flags-{index}.json', config)
            result = run_command([str(pathlib.Path.cwd() / 'velmora'), '--agent', '--config.file=' + str(path), flag])
            assert result.returncode == 3, result
            assert result.stderr, result


