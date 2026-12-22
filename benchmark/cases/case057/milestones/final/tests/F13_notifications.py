# feature: F13
"""End-to-end alert delivery through locally hosted Alertmanager destinations."""
import json
import time
from urllib.parse import urlsplit, parse_qs
from _helpers import HTTPPeer, PeerResponse, wait_for
from F01_helpers import ConfigServer, config_file
from F03_helpers import StorageServer
from F04_helpers import basic_header, certificate_authority, signed_certificate, peer_context
from F05_helpers import DNSPeer, discovery_response
from F12_helpers import alert_epoch, alert_state, alert_input
from F13_helpers import (notification_config, destination, notifications, received,
                         destination_urls, notification_errors, SilentDestination)


def test_f13_t01(tmp_path):
    # Each arm starts fresh; only resend delay differs. Actual notification
    # captures are timed independently of the product's reported metrics.
    for name, flags, delay in [('default', (), 60), ('configured', ('--rules.alert.resend-delay=3s',), 3)]:
        arrivals = []
        def capture(request):
            arrivals.append(time.monotonic())
            return PeerResponse()
        with HTTPPeer(capture) as peer:
            expr = 'vector(7) and on() (alert_gate == 1)'
            cfg = notification_config(tmp_path / name, [destination(peer)], rules=[
                {'alert': 'Delivery', 'expr': expr, 'labels': {'site': 'local'},
                 'annotations': {'summary': 'seven units'}}])
            with StorageServer(tmp_path / name, cfg, flags=(*flags,
                    '--web.external-url=http://origin.example/velm', '--web.route-prefix=/')) as s:
                destination_urls(s, [peer.url + '/api/v2/alerts'])
                alert_input(s, 1)
                local = alert_state(s, 'Delivery', 'firing')['alerts'][0]
                first = received(peer)[0]
                assert first['labels'] == {'alertname': 'Delivery', 'site': 'local'}
                assert first['annotations'] == {'summary': 'seven units'}
                assert abs(alert_epoch(first['startsAt']) - alert_epoch(local['activeAt'])) <= .001
                assert alert_epoch(first['endsAt']) > time.time()
                link = urlsplit(first['generatorURL'])
                assert (link.scheme, link.netloc, link.path) == ('http', 'origin.example', '/velm/graph')
                linked_expression, = parse_qs(link.query)['g0.expr']
                linked = s.vector(linked_expression)
                assert len(linked) == 1 and float(linked[0]['value'][1]) == 7
                repeated = received(peer, count=2, timeout=delay + 20)
                assert arrivals[1] - arrivals[0] >= delay - .8, arrivals
                assert arrivals[1] - arrivals[0] <= delay + 15, arrivals
                assert repeated[1]['labels'] == first['labels']
                assert repeated[1]['startsAt'] == first['startsAt']
                absent_at = alert_input(s, 0)
                resolved = wait_for(lambda: notifications(peer),
                    lambda a: any(alert_epoch(x['endsAt']) <= time.time() for x in a), timeout=20)
                last = [a for a in resolved if alert_epoch(a['endsAt']) <= time.time()][-1]
                assert last['labels'] == first['labels'] and last['annotations'] == first['annotations']
                assert last['startsAt'] == first['startsAt']
                assert absent_at - 1 <= alert_epoch(last['endsAt']) <= time.time()
                assert s.vector(linked_expression) == []


def test_f13_t02(tmp_path):
    with HTTPPeer(lambda r: PeerResponse()) as old, HTTPPeer(lambda r: PeerResponse()) as new, DNSPeer() as dns:
        for source in ['static', 'file', 'http', 'dns']:
            root = tmp_path / source
            state = [[{'targets': [old.url.split('://')[1]]}]]
            with HTTPPeer(lambda r: discovery_response(state[0])) as discovery:
                path = config_file(root / 'destinations.json', state[0])
                dns.records[('alerts.test.', 33)] = [('localhost.', old.address[1])]
                options = {
                    'static': {'static_configs': state[0]},
                    'file': {'file_sd_configs': [{'files': [str(path)], 'refresh_interval': '1s'}]},
                    'http': {'http_sd_configs': [{'url': discovery.url, 'refresh_interval': '1s'}]},
                    'dns': {'dns_sd_configs': [{'names': ['alerts.test.'], 'type': 'SRV', 'refresh_interval': '1s'}]}}
                before_old, before_new = len(old.requests), len(new.requests)
                cfg = notification_config(root, [options[source]])
                with ConfigServer(root, cfg, flags=('--rules.alert.resend-delay=1s',)) as s:
                    old_host = 'localhost:' + str(old.address[1]) if source == 'dns' else old.url.split('://')[1]
                    new_host = 'localhost:' + str(new.address[1]) if source == 'dns' else new.url.split('://')[1]
                    destination_urls(s, ['http://' + old_host + '/api/v2/alerts'])
                    wait_for(lambda: len(old.requests), lambda n: n > before_old, timeout=20)
                    assert notifications(old)
                    state[0] = [{'targets': [new.url.split('://')[1]]}]
                    if source == 'static':
                        cfg['alerting']['alertmanagers'][0]['static_configs'] = state[0]
                        config_file(s.config_path, cfg)
                        s.reload()
                    elif source == 'file':
                        config_file(path, state[0])
                    elif source == 'dns':
                        dns.records[('alerts.test.', 33)] = [('localhost.', new.address[1])]
                    destination_urls(s, ['http://' + new_host + '/api/v2/alerts'])
                    wait_for(lambda: len(new.requests), lambda n: n > before_new, timeout=20)
                    assert notifications(new)
                    # FP-13.01/02: a newly created alert after destination
                    # replacement must reach the retained destination only;
                    # prior queued alerts cannot establish this distinction.
                    config_file(root / 'rules.json', {'groups':[{'name':'notifications','rules':[
                        {'alert':'Delivery','expr':'vector(7)'},
                        {'alert':'FreshSource','expr':'vector(11)'}]}]})
                    s.reload()
                    destination_urls(s, ['http://' + new_host + '/api/v2/alerts'])
                    fresh = received(new, 'FreshSource', count=2)
                    assert all(a['labels'] == {'alertname':'FreshSource'} for a in fresh)
                    assert notifications(old, 'FreshSource') == []
                    if source == 'http':
                        assert discovery.requests
                    if source == 'dns':
                        assert len(dns.lookups('alerts.test.', 33)) >= 2


def test_f13_t03(tmp_path):
    with HTTPPeer(lambda r: PeerResponse()) as kept, HTTPPeer(lambda r: PeerResponse()) as dropped, HTTPPeer(lambda r: PeerResponse()) as redirected:
        rules = [{'alert': name, 'expr': 'vector(4)', 'labels': {'site': 'rule'},
                  'annotations': {'summary': name}} for name in ['Deliver', 'Suppress']]
        cfg = notification_config(tmp_path, [
            destination(kept),
            destination(dropped, relabel_configs=[{'action': 'drop', 'source_labels': ['__address__'], 'regex': '.+'}]),
            destination(dropped, relabel_configs=[{'target_label': '__address__', 'replacement': redirected.url.split('://')[1]}])],
            rules=rules, alert_relabel_configs=[
                {'source_labels': ['alertname'], 'regex': 'Suppress', 'action': 'drop'},
                {'source_labels': ['alertname'], 'target_label': 'routed', 'replacement': '${1}-out'},
                {'target_label': 'site', 'replacement': 'delivery'}])
        cfg['global']['external_labels'] = {'site': 'external', 'region': 'west'}
        with ConfigServer(tmp_path, cfg, flags=('--rules.alert.resend-delay=1s',)) as s:
            destination_urls(s, [kept.url + '/api/v2/alerts', redirected.url + '/api/v2/alerts'], [dropped.url + '/api/v2/alerts'])
            for peer in [kept, redirected]:
                alert = received(peer, 'Deliver', count=3)[0]
                assert alert['labels'] == {'alertname': 'Deliver', 'site': 'delivery', 'region': 'west', 'routed': 'Deliver-out'}
                assert notifications(peer, 'Suppress') == []
            assert dropped.requests == ()
            for name in ['Deliver', 'Suppress']:
                local = alert_state(s, name, 'firing')['alerts'][0]
                assert local['labels'] == {'alertname': name, 'site': 'rule'}
                assert local['annotations'] == {'summary': name}
            # Remove transformations to prove existing alert label precedence
            # over the supplemented external label on the actual delivery path.
            cfg['alerting']['alert_relabel_configs'] = []
            config_file(s.config_path, cfg)
            s.reload()
            a = received(kept, 'Suppress')[0]
            assert a['labels'] == {'alertname': 'Suppress', 'site': 'rule', 'region': 'west'}


def test_f13_t04(tmp_path):
    ca = certificate_authority(tmp_path, 'trusted')
    other = certificate_authority(tmp_path, 'untrusted')
    identity = signed_certificate(tmp_path, 'receiver', ca, server=True)
    def authenticated(request):
        if {k.lower(): v for k, v in request.headers}.get('authorization') != basic_header('sender', 'secret'):
            return PeerResponse(401)
        if request.target != '/tenant/alerts/api/v2/alerts':
            return PeerResponse(404)
        return PeerResponse()
    with HTTPPeer(authenticated, ssl_context=peer_context(identity)) as secure, HTTPPeer(lambda r: PeerResponse(503)) as failing, HTTPPeer(lambda r: PeerResponse()) as healthy:
        cfg = notification_config(tmp_path, [destination(healthy), destination(failing),
            destination(secure, path_prefix='/tenant/alerts', basic_auth={'username': 'sender', 'password': 'secret'},
                        tls_config={'ca_file': str(ca[0])})])
        with ConfigServer(tmp_path, cfg, flags=('--rules.alert.resend-delay=1s',)) as s:
            received(secure, count=2)
            received(healthy, count=2)
            received(failing)
            assert all(r.target == '/tenant/alerts/api/v2/alerts' for r in secure.requests)
            assert all({k.lower(): v for k, v in r.headers}['authorization'] == basic_header('sender', 'secret') for r in secure.requests)
            failure_url = failing.url + '/api/v2/alerts'
            wait_for(lambda: notification_errors(s), lambda e: e.get(failure_url, 0) > 0)
            # The same healthy destination continues while TLS validation fails.
            cfg['alerting']['alertmanagers'][2]['tls_config']['ca_file'] = str(other[0])
            config_file(s.config_path, cfg)
            s.reload()
            wait_for(lambda: notification_errors(s), lambda e: e.get(secure.url + '/tenant/alerts/api/v2/alerts', 0) > 0)
            n = len(healthy.requests)
            wait_for(lambda: len(healthy.requests), lambda v: v > n, timeout=20)
            config_file(tmp_path / 'rules.json', {'groups':[{'name':'notifications','rules':[
                {'alert':'Delivery','expr':'vector(7)'},
                {'alert':'UntrustedDelivery','expr':'vector(11)'}]}]})
            s.reload()
            received(healthy, 'UntrustedDelivery', count=2)
            assert notifications(secure, 'UntrustedDelivery') == []
            # A bad credential is independently rejected by the actual peer.
            cfg['alerting']['alertmanagers'][2]['tls_config']['ca_file'] = str(ca[0])
            cfg['alerting']['alertmanagers'][2]['basic_auth']['password'] = 'wrong'
            baseline = notification_errors(s).get(secure.url + '/tenant/alerts/api/v2/alerts', 0)
            config_file(s.config_path, cfg)
            s.reload()
            wait_for(lambda: secure.requests, lambda rs: any({k.lower(): v for k, v in r.headers}.get('authorization') == basic_header('sender', 'wrong') for r in rs))
            wait_for(lambda: notification_errors(s), lambda e: e.get(secure.url + '/tenant/alerts/api/v2/alerts', 0) > baseline)


def test_f13_t05(tmp_path):
    for name, options, seconds in [('default', {}, 10), ('configured', {'timeout': '2s'}, 2)]:
        with SilentDestination() as silent, HTTPPeer(lambda r: PeerResponse()) as healthy:
            cfg = notification_config(tmp_path / name, [destination(silent, **options), destination(healthy)])
            with ConfigServer(tmp_path / name, cfg, flags=('--rules.alert.resend-delay=1s',)) as s:
                received(healthy)
                starts = wait_for(lambda: list(silent.starts))
                url = silent.url + '/api/v2/alerts'
                # FP-13.03 measures timeout from request start. Observe the
                # failed delivery, allowing connection cleanup to be deferred.
                wait_for(lambda: notification_errors(s),
                    lambda e: e.get(url, 0) > 0,
                    timeout=max(.1, seconds + 3 - (time.monotonic() - starts[0])))
                elapsed = time.monotonic() - starts[0]
                assert seconds - .4 <= elapsed <= seconds + 3, elapsed
                count = len(healthy.requests)
                wait_for(lambda: len(healthy.requests), lambda n: n > count)
