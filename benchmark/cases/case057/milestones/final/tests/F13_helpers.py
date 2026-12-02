# feature: F13
"""Notification observations and a destination that never sends a response."""
import json
import socketserver
import threading
import time
from _helpers import http_request, wait_for
from F01_helpers import exposition_samples
from F11_helpers import recording_config


def notification_config(root, destinations, *, rules=None, **settings):
    config = recording_config(root, [{'name': 'notifications', 'rules': rules or [
        {'alert': 'Delivery', 'expr': 'vector(7)', 'annotations': {'summary': 'delivery description'}}]}])
    config['alerting'] = dict(alertmanagers=destinations, **settings)
    return config


def destination(peer, **settings):
    return dict(static_configs=[{'targets': [peer.url.split('://')[1]]}],
                scheme=peer.url.split('://')[0], **settings)


def notifications(peer, name='Delivery'):
    result = []
    for request in peer.requests:
        assert request.method == 'POST', request
        alerts = json.loads(request.body)
        assert isinstance(alerts, list), alerts
        result.extend(a for a in alerts if a['labels']['alertname'] == name)
    return result


def received(peer, name='Delivery', count=1, timeout=20):
    return wait_for(lambda: notifications(peer, name), lambda a: len(a) >= count,
                    timeout=timeout, description=f'{name} notifications >= {count}')


def destination_urls(server, active, dropped=()):
    return wait_for(lambda: server.data('alertmanagers'),
        lambda d: {a['url'] for a in d['activeAlertmanagers']} == set(active)
                  and {a['url'] for a in d['droppedAlertmanagers']} == set(dropped),
        timeout=25, description='active/dropped Alertmanager URLs')


def notification_errors(server):
    response = http_request(server.url + '/metrics')
    assert response.status == 200, response
    return {labels['alertmanager']: value for labels, value in exposition_samples(response.text())
            if labels['__name__'] == 'velmora_notifications_errors_total'}


class SilentDestination:
    """Read a complete request, then externally time client disconnection."""
    def __init__(self):
        self.starts, self.elapsed, self.errors = [], [], []
        owner = self
        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                self.connection.settimeout(25)
                try:
                    start = time.monotonic()
                    line = self.rfile.readline()
                    assert line.startswith(b'POST '), line
                    length = None
                    while True:
                        line = self.rfile.readline()
                        if line == b'\r\n':
                            break
                        assert line, 'truncated headers'
                        key, value = line.split(b':', 1)
                        if key.lower() == b'content-length':
                            length = int(value)
                    assert length is not None
                    assert len(self.rfile.read(length)) == length
                    owner.starts.append(start)
                    assert self.rfile.read(1) == b'', 'unexpected additional request data'
                    owner.elapsed.append(time.monotonic() - start)
                except BaseException as exc:
                    owner.errors.append(exc)
        class Server(socketserver.ThreadingTCPServer):
            daemon_threads = True
        self.server = Server(('127.0.0.1', 0), Handler)
        self.url = 'http://127.0.0.1:' + str(self.server.server_address[1])
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': .05}, daemon=True)
        self.thread.start()

    def durations(self):
        assert not self.errors, self.errors
        return list(self.elapsed)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.thread.join(2)
        self.server.server_close()
        assert not self.errors, self.errors
