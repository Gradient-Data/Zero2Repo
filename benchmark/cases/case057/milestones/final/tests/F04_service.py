# feature: F04
"""Acceptance observations of routing, lifecycle, and connection security."""
import json
import pathlib
import signal
import socket
import ssl
import time
import urllib.error
import urllib.parse

import pytest

from _helpers import (HTTPPeer, PeerResponse, http_request, run_command,
                      temporary_directory, wait_for, write_file)
from F01_helpers import (ConfigServer, config_file, metrics_response, scrape_job,
                         exposition_samples)
from F02_helpers import target_for
from F03_helpers import (StorageServer, send_storage, storage_series, float_ledger)
from F04_helpers import (AccessServer, basic_header, certificate_authority,
                         signed_certificate, client_context, peer_context,
                         free_address)


def test_f04_t01():
    with temporary_directory() as root, HTTPPeer(lambda r: PeerResponse(200, body=b'[]')) as peer:
        rules = config_file(root / 'rules.json', {'groups': [{'name': 'links', 'rules': [{'alert': 'LinkProbe', 'expr': 'vector(1)'}]}]})
        config = {'global': {'evaluation_interval': '1s'}, 'rule_files': [str(rules)],
                  'alerting': {'alertmanagers': [{'static_configs': [{'targets': [peer.url.split('://')[1]]}]}]}}
        addresses = [free_address(), free_address()]
        external = 'https://public.example.invalid/monitor'
        with AccessServer(root, config, addresses=addresses, prefix='/inside',
                          flags=('--web.external-url=' + external,
                                 '--rules.alert.resend-delay=1s')) as server:
            for address in addresses:
                origin = 'http://' + address
                for route in ('/inside/query', '/inside/metrics', '/inside/-/healthy'):
                    response = http_request(origin + route)
                    assert response.status == 200, response
                    if route.endswith('/metrics'):
                        assert ({'__name__': 'velmora_ready'}, 1.0) in exposition_samples(response.text())
                result = http_request(origin + '/inside/api/v1/query', params={'query': 'vector(17)'}).json()
                assert result['status'] == 'success', result
                assert float(result['data']['result'][0]['value'][1]) == 17
                assert http_request(origin + '/api/v1/query', params={'query': 'vector(17)'}).status == 404
            # Discovery can finish after the first rule evaluation. A short,
            # explicit resend delay keeps link observation independent of that race.
            alerts = wait_for(lambda: [a for r in peer.requests if r.target == '/api/v2/alerts'
                                       for a in json.loads(r.body)], timeout=20)
            assert all(a['generatorURL'].startswith(external + '/') for a in alerts), alerts
            assert all(urllib.parse.parse_qs(urllib.parse.urlsplit(a['generatorURL']).query)['g0.expr']
                       == ['vector(1)'] for a in alerts), alerts


def test_f04_t02():
    with temporary_directory() as root:
        server = AccessServer(root)
        with server.process:
            deadline = time.monotonic() + 30
            def operational():
                assert server.process.returncode is None, server.process.output()
                # Start observing before waiting for readiness. A fast startup
                # need not expose an intermediate HTTP state at all.
                try:
                    remaining = deadline - time.monotonic()
                    assert remaining > 0, server.process.output()
                    readiness = server.request('/-/ready', timeout=min(1, remaining))
                except (urllib.error.URLError, TimeoutError):
                    return False
                assert readiness.status in (200, 503), readiness
                remaining = deadline - time.monotonic()
                assert remaining > 0, server.process.output()
                try:
                    health = server.request('/-/healthy', timeout=min(1, remaining))
                except (urllib.error.URLError, TimeoutError):
                    return False
                assert health.status == 200
                if readiness.status == 503:
                    return False
                # A readiness success must be backed by a computed result.
                assert float(server.data('query', query='vector(23)')['result'][0]['value'][1]) == 23
                return True
            try:
                wait_for(operational, timeout=max(.001, deadline - time.monotonic()),
                         description='operational readiness')
            except BaseException as error:
                error.add_note(f'Operational readiness output: {server.process.output()!r}')
                raise
            assert server.request('/-/healthy').status == 200
            assert server.request('/-/ready').status == 200
            assert float(server.data('query', query='vector(23)')['result'][0]['value'][1]) == 23
            server.process.send_signal(signal.SIGTERM)
            assert server.process.wait(timeout=20).returncode == 0
            with pytest.raises(urllib.error.URLError):
                server.request('/-/ready', timeout=1)


def test_f04_t03():
    with temporary_directory() as root:
        with AccessServer(root / 'disabled') as server:
            for route in ('/-/reload', '/-/quit'):
                assert server.request(route, method='POST', body=b'').status == 403
                assert server.request('/-/ready').status == 200
                assert float(server.data('query', query='vector(31)')['result'][0]['value'][1]) == 31
        for control in ('http', 'signal'):
            directory = root / control
            timestamp = int(time.time()) * 1000
            with StorageServer(directory) as server:
                assert send_storage(server, storage_series({'__name__': 'lifecycle_saved'},
                                                           [(timestamp, 47)])).status == 204
                before = float_ledger(server, 'lifecycle_saved', timestamp, timestamp)
                assert list(before.values()) == [[(timestamp, 47)]]
                config_file(server.config_path, {'global': {'external_labels': {'change': control}}})
                server.reload()
                assert server.accepted()['global']['external_labels']['change'] == control
                if control == 'http':
                    response = http_request(server.url + '/-/quit', method='POST', body=b'')
                    assert response.status == 200
                else:
                    server.process.send_signal(signal.SIGTERM)
                assert server.process.wait(timeout=20).returncode == 0
                with pytest.raises(urllib.error.URLError):
                    http_request(server.url + '/api/v1/query', params={'query': 'lifecycle_saved'}, timeout=1)
            with StorageServer(directory) as restarted:
                assert float_ledger(restarted, 'lifecycle_saved', timestamp, timestamp) == before


def test_f04_t04():
    # Independent bcrypt fixture (password below), generated with OS crypt.
    with temporary_directory() as root:
        password = 'shore-otter-491'
        hashed = '$2b$05$abcdefghijklmnopqrstuunjcaU6gY9.Y3kiPmF3WGUdG7NhZfSZm'
        with AccessServer(root / 'locked', web={'basic_auth_users': {'operator': hashed}},
                          headers={'Authorization': basic_header('operator', password)}) as server:
            for route in ('/query', '/api/v1/query?query=vector(13)', '/metrics'):
                assert server.request(route).status == 200
                for credential in (None, basic_header('unknown', password), basic_header('operator', 'wrong')):
                    response = http_request(server.url + route,
                        headers={} if credential is None else {'Authorization': credential})
                    assert response.status == 401
                    assert response.header_values('WWW-Authenticate')
            assert float(server.data('query', query='vector(13)')['result'][0]['value'][1]) == 13
        with AccessServer(root / 'open', web={'basic_auth_users': {}}) as server:
            assert float(server.data('query', query='vector(19)')['result'][0]['value'][1]) == 19
            assert server.request('/query').status == 200


def test_f04_t05():
    with temporary_directory() as root:
        ca = certificate_authority(root, 'trusted')
        other_ca = certificate_authority(root, 'other')
        identity = signed_certificate(root, 'localhost', ca, server=True)
        allowed = signed_certificate(root, 'allowed.local', ca)
        denied = signed_certificate(root, 'denied.local', ca)
        untrusted = signed_certificate(root, 'allowed.other', other_ca)
        tls = {'cert_file': str(identity[0]), 'key_file': str(identity[1]),
               'client_auth_type': 'RequireAndVerifyClientCert', 'client_ca_file': str(ca[0])}
        for restricted in (False, True):
            settings = dict(tls)
            if restricted:
                settings['client_allowed_sans'] = ['allowed.local']
            with AccessServer(root / str(restricted), web={'tls_server_config': settings},
                              context=client_context(ca[0], allowed)) as server:
                assert float(server.data('query', query='vector(37)')['result'][0]['value'][1]) == 37
                host, port = server.addresses[0].split(':')
                with socket.create_connection((host, int(port)), timeout=3) as raw:
                    with server.context.wrap_socket(raw, server_hostname='localhost') as conn:
                        expected = ssl.PEM_cert_to_DER_cert(identity[0].read_text())
                        assert conn.getpeercert(binary_form=True) == expected
                failures = [None, untrusted] + ([denied] if restricted else [])
                for client in failures:
                    with pytest.raises((urllib.error.URLError, ssl.SSLError, ConnectionError)):
                        http_request(server.url + '/api/v1/query', params={'query': 'vector(37)'},
                                     ssl_context=client_context(ca[0], client), timeout=3)
                if not restricted:
                    assert http_request(server.url + '/-/ready',
                                        ssl_context=client_context(ca[0], denied)).status == 200


def test_f04_t06():
    from F04_helpers import outbound_config
    for mode in ('basic_auth', 'authorization', 'oauth2'):
        with temporary_directory() as root:
            token_requests = []
            def token(request):
                token_requests.append(request)
                return PeerResponse(200, (('Content-Type', 'application/json'),),
                    b'{"access_token":"local-access-token","token_type":"Bearer","expires_in":3600}')
            with HTTPPeer(token) as issuer:
                if mode == 'basic_auth':
                    auth = {mode: {'username': 'outbound', 'password': 'peer-secret'}}
                    expected = basic_header('outbound', 'peer-secret')
                elif mode == 'authorization':
                    auth = {mode: {'type': 'Bearer', 'credentials': 'configured-credential'}}
                    expected = 'Bearer configured-credential'
                else:
                    auth = {mode: {'client_id': 'local-client', 'client_secret': 'client-secret',
                                   'token_url': issuer.url + '/token', 'scopes': ['observe']}}
                    expected = 'Bearer local-access-token'
                accepted = []
                def respond(request):
                    headers = {k.lower(): v for k, v in request.headers}
                    if headers.get('authorization') != expected:
                        return PeerResponse(401)
                    assert headers.get('x-connection-probe') == 'bound-setting', headers
                    path = urllib.parse.urlsplit(request.target).path
                    accepted.append((path, request))
                    if path == '/discovery':
                        return PeerResponse(200, (('Content-Type', 'application/json'),),
                            json.dumps([{'targets': [peer.url.split('://')[1]],
                                         'labels': {'via': 'discovery'}}]).encode())
                    if path == '/metrics':
                        return metrics_response('connection_sample 43\n')
                    if path == '/api/v2/alerts':
                        return PeerResponse(200, (('Content-Type', 'application/json'),), b'[]')
                    return PeerResponse(404)
                with HTTPPeer(respond) as peer:
                    config = outbound_config(root, peer.url, auth)
                    # Discovery can become ready after the first rule evaluation.
                    # Exercise authentication independently of the default resend wait.
                    with ConfigServer(root / 'server', config,
                                      flags=('--rules.alert.resend-delay=1s',)) as server:
                        server.expect_value('connection_sample{job="direct"}', 43)
                        server.expect_value('connection_sample{job="discovered",via="discovery"}', 43)
                        wait_for(lambda: {p for p, _ in accepted},
                                 lambda paths: {'/metrics', '/discovery', '/api/v2/alerts'} <= paths,
                                 timeout=25, description='all authenticated outbound paths')
                        alerts = [json.loads(r.body) for p, r in accepted if p == '/api/v2/alerts']
                        assert any(a['labels'].get('alertname') == 'ConnectionProbe' for batch in alerts for a in batch)
                    if mode == 'oauth2':
                        assert token_requests
                        for request in token_requests:
                            form = urllib.parse.parse_qs(request.body.decode())
                            assert form['grant_type'] == ['client_credentials']
                            assert form['scope'] == ['observe']
                            headers = {k.lower(): v for k, v in request.headers}
                            # RFC 6749 permits either client-password authentication form.
                            assert (headers.get('authorization') == basic_header('local-client', 'client-secret')
                                    or (form.get('client_id') == ['local-client'] and form.get('client_secret') == ['client-secret']))


def test_f04_t07():
    with temporary_directory() as root:
        ca = certificate_authority(root, 'outbound-ca')
        other = certificate_authority(root, 'untrusted-ca')
        identity = signed_certificate(root, 'localhost', ca, server=True)
        client = signed_certificate(root, 'collector.local', ca)
        wrong_client = signed_certificate(root, 'stranger.local', other)
        tls = {'ca_file': str(ca[0]), 'server_name': 'localhost',
               'cert_file': str(client[0]), 'key_file': str(client[1])}
        with HTTPPeer(lambda r: metrics_response('transport_sample 61\n'),
                      ssl_context=peer_context(identity, ca[0])) as peer:
            for name, settings, success in (
                ('trusted', tls, True),
                ('unknown-authority', dict(tls, ca_file=str(other[0])), False),
                ('wrong-name', dict(tls, server_name='not-the-server.invalid'), False),
                ('missing-client', {'ca_file': str(ca[0]), 'server_name': 'localhost'}, False),
                ('untrusted-client', dict(tls, cert_file=str(wrong_client[0]), key_file=str(wrong_client[1])), False)):
                job = scrape_job('transport', peer, scheme='https', scrape_interval='1s',
                                 scrape_timeout='800ms', tls_config=settings)
                with ConfigServer(root / name, {'scrape_configs': [job]}) as server:
                    if success:
                        server.expect_value('transport_sample', 61)
                        server.expect_value('up{job="transport"}', 1)
                    else:
                        server.expect_value('up{job="transport"}', 0)
                        target = wait_for(lambda: target_for(server, 'transport'),
                            lambda t: t['health'] == 'down' and bool(t['lastError']), timeout=15)
                        assert target['lastError']
                        assert server.vector('transport_sample') == []
        # Proxy observations are actual absolute-form requests to a separately
        # configured listener; the origin is deliberately unresolvable offline.
        from F04_helpers import outbound_config
        paths = []
        def proxy(request):
            parsed = urllib.parse.urlsplit(request.target)
            assert parsed.scheme == 'http' and parsed.netloc == 'unreachable.invalid:8123', request.target
            headers = {k.lower(): v for k, v in request.headers}
            assert headers['x-connection-probe'] == 'bound-setting'
            paths.append(parsed.path)
            if parsed.path == '/metrics':
                return metrics_response('proxy_sample 67\n')
            if parsed.path == '/discovery':
                return PeerResponse(200, (('Content-Type', 'application/json'),),
                    b'[{"targets":["unreachable.invalid:8123"]}]')
            return PeerResponse(200)
        with HTTPPeer(proxy) as peer:
            config = outbound_config(root, 'http://unreachable.invalid:8123', {}, transport={'proxy_url': peer.url})
            # Destination discovery can finish after the first alert evaluation.
            # Select a short resend delay for observing proxy routing.
            with ConfigServer(root / 'proxied', config,
                              flags=('--rules.alert.resend-delay=1s',)) as server:
                server.expect_value('proxy_sample{job="direct"}', 67)
                server.expect_value('proxy_sample{job="discovered"}', 67)
                wait_for(lambda: set(paths), lambda p: {'/metrics', '/discovery', '/api/v2/alerts'} <= p,
                         timeout=25, description='all connection paths through proxy')
        for name in ('authentication', 'token'):
            with HTTPPeer(lambda r: PeerResponse(401)) as denied:
                with HTTPPeer(lambda r: metrics_response('must_not_arrive 73\n')) as source:
                    auth = ({'authorization': {'credentials': 'bad-token'}} if name == 'authentication' else
                            {'oauth2': {'client_id': 'client', 'client_secret': 'secret', 'token_url': denied.url}})
                    target_peer = denied if name == 'authentication' else source
                    job = scrape_job('denied', target_peer, scrape_interval='1s', scrape_timeout='800ms', **auth)
                    with ConfigServer(root / name, {'scrape_configs': [job]}) as server:
                        server.expect_value('up{job="denied"}', 0)
                        wait_for(lambda: target_for(server, 'denied'),
                                 lambda t: t['health'] == 'down' and bool(t['lastError']), timeout=15)
                        assert denied.requests, 'Refusal must come from an attempted peer request'
                        assert server.vector('must_not_arrive') == []


def test_f04_t08():
    from F04_helpers import outbound_config
    with temporary_directory() as root:
        choices = [{'basic_auth': {'username': 'operator', 'password': 'password'}},
                   {'authorization': {'credentials': 'token'}},
                   {'oauth2': {'client_id': 'id', 'client_secret': 'secret',
                               'token_url': 'http://127.0.0.1:1/token'}}]
        for index, auth in enumerate(choices + [dict(choices[0], **choices[1]),
                dict(choices[0], **choices[2]), dict(choices[1], **choices[2])]):
            # Each connection path is checked independently so one conflicting
            # selection cannot hide that another path accepts invalid settings.
            full = outbound_config(root, 'http://127.0.0.1:1', auth)
            for path in ('scrape_configs', 'http_sd_configs', 'alerting'):
                if path == 'scrape_configs':
                    config = {'scrape_configs': [full[path][0]]}
                elif path == 'http_sd_configs':
                    config = {'scrape_configs': [{'job_name': 'discovery', path: full['scrape_configs'][1][path]}]}
                else:
                    config = {path: full[path]}
                filename = config_file(root / (path + '.json'), config)
                result = run_command([str(pathlib.Path.cwd() / 'velmoratool'), 'check', 'config', str(filename)])
                if index < 3:
                    assert result.returncode == 0, result.stderr_text()
                else:
                    assert result.returncode == 1, result
                    assert str(filename) in result.stdout_text() + result.stderr_text()
                    assert result.stderr, 'Invalid configuration must have a diagnostic carrier'
