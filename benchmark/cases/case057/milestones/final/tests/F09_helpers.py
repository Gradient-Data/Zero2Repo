# feature: F09
"""Query envelopes, search streams, and independently seeded query workloads."""
from _helpers import http_request, parse_ndjson, wait_for
from F03_helpers import send_storage, storage_series


def api_reply(server, route, params=(), *, status=200, error=None):
    response = http_request(server.url + '/api/v1/' + route, params=params, timeout=15)
    assert response.status == status, (route, params, response.status, response.text())
    reply = response.json()
    assert reply['status'] == ('error' if error else 'success'), reply
    if error:
        assert reply['errorType'] == error, reply
        assert isinstance(reply['error'], str) and reply['error'], reply
    return reply


def duration_failure(server, params):
    response = http_request(server.url + '/api/v1/query', params=params, timeout=15)
    reply = response.json()
    assert (response.status, reply.get('errorType')) in {(503, 'timeout'), (422, 'execution')}, (response.status, reply)
    assert reply['status'] == 'error', reply
    assert isinstance(reply['error'], str) and reply['error'], reply
    return reply


def search_reply(server, route='metric_names', params=()):
    response = http_request(server.url + '/api/v1/search/' + route, params=params)
    assert response.status == 200, (response.status, response.text())
    records = parse_ndjson(response.body)
    assert records, records
    trailer = records[-1]
    assert trailer['status'] == 'success', records
    assert type(trailer['has_more']) is bool, trailer
    rows, warnings = [], []
    for batch in records[:-1]:
        rows.extend(batch['results'])
        warnings.extend(batch.get('warnings', []))
    warnings.extend(trailer.get('warnings', []))
    return rows, trailer['has_more'], warnings


def seed_query_data(server, end):
    """Four regular float series: sixty-one samples apiece, ten seconds apart."""
    labels = [{'__name__': 'api_load', 'zone': zone, 'scope': 'query'}
              for zone in ['zeta', 'Alpha', 'abacus', 'a_b_c']]
    rows = [storage_series(label, [((end - 600 + i * 10) * 1000, n + i)
                                  for i in range(61)]) for n, label in enumerate(labels)]
    response = send_storage(server, *rows)
    assert response.status == 204, response.text()
    return labels


def rule_state(server, name, health):
    def read():
        rules = [r for g in server.data('rules')['groups'] for r in g['rules'] if r['name'] == name]
        assert len(rules) == 1, rules
        return rules[0]
    row = wait_for(read, lambda r: r['health'] == health and
                   (bool(r.get('lastError')) if health == 'err' else not r.get('lastError')),
                   timeout=20, description=f'{name} rule {health}')
    return row


class DelayedReadPeer:
    """Local Remote Read server with a controlled response delay.

    Client disconnects after cancellation are expected fixture outcomes. Other
    handler errors are retained and raised on exit. Responses use an empty
    QueryResult in the public protobuf/Snappy response format.
    """
    def __init__(self, delay=.2):
        import http.server
        import threading
        import time
        from F04_helpers import snappy_literal
        self.requests = []
        self.errors = []
        owner = self
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_POST(self):
                try:
                    body = self.rfile.read(int(self.headers['Content-Length']))
                    owner.requests.append(body)
                    time.sleep(delay)
                    payload = snappy_literal(b'\x0a\x00')
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/x-protobuf')
                    self.send_header('Content-Encoding', 'snappy')
                    self.send_header('Content-Length', str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                except (BrokenPipeError, ConnectionResetError):
                    # The product canceled its delayed request at its deadline.
                    pass
                except Exception as exc:
                    owner.errors.append(exc)
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval':.01})
        self.thread.start()
        self.url = 'http://127.0.0.1:' + str(self.server.server_port)
    def __enter__(self):
        return self
    def __exit__(self, *exc):
        self.server.shutdown()
        self.thread.join(5)
        self.server.server_close()
        assert not self.thread.is_alive()
        assert not self.errors, self.errors


def delayed_read_config(peer, **global_settings):
    return {'global':global_settings, 'scrape_configs':[],
            'remote_read':[{'url':peer.url+'/read','read_recent':True}]}


from F01_helpers import ConfigServer, config_file


class QueryAgentServer(ConfigServer):
    """Agent-mode public endpoint driver, without server-only storage flags."""
    def __init__(self, directory):
        import pathlib
        from _helpers import ManagedProcess
        from F04_helpers import free_address
        self.directory = pathlib.Path(directory)
        self.config_path = config_file(self.directory/'config.json',{'scrape_configs':[]})
        address = free_address()
        self.url = 'http://' + address
        self.args = [str(pathlib.Path.cwd()/'velmora'), '--agent', '--enable-feature=query-cost',
                     '--config.file='+str(self.config_path), '--web.listen-address='+address,
                     '--storage.agent.path='+str(self.directory/'data')]
        self.process = ManagedProcess(self.args)
