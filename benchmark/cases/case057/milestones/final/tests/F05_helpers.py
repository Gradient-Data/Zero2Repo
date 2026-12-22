# feature: F05
"""Local discovery services and observations through public server entries."""
import json
import socket
import struct
import threading
import time

from _helpers import PeerResponse, http_request, wait_for
from F01_helpers import exposition_samples
from F02_helpers import relabel_config


def discovery_response(groups):
    return PeerResponse(200, (('Content-Type', 'application/json'),), json.dumps(groups).encode())


def discovery_group(address, member, **labels):
    return {'targets': [address], 'labels': dict(member=member, **labels)}


def discovery_config(job):
    return relabel_config([dict(job_name='discovery', **job)])


def members(server, expected, *, timeout=20):
    return wait_for(server.targets,
        lambda rows: {t['labels']['member'] for t in rows} == set(expected),
        timeout=timeout, description=f'discovery membership {expected}')


def scraped_members(server, expected):
    rows = wait_for(lambda: server.vector('discovery_probe'),
        lambda rows: {r['metric']['member'] for r in rows} == set(expected),
        timeout=20, description=f'scraped members {expected}')
    assert all(float(r['value'][1]) == 37 for r in rows), rows
    return rows


def discovery_failures(server):
    response = http_request(server.url + '/metrics')
    assert response.status == 200, response
    values = [value for labels, value in exposition_samples(response.text())
              if labels['__name__'] == 'velmora_sd_http_failures_total']
    assert len(values) == 1, values
    return values[0]


class DNSPeer:
    """An authoritative loopback UDP fixture reached through /etc/resolv.conf.

    The case image supplies nameserver 127.0.0.1 and permits unprivileged port
    53 binding. No product resolver substitution or external network is used.
    """
    def __init__(self):
        self.records = {}
        self.requests = []
        self.errors = []
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(('127.0.0.1', 53))
        self.sock.settimeout(.1)
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    @staticmethod
    def name(value):
        return b''.join(bytes([len(p)]) + p.encode() for p in value.rstrip('.').split('.')) + b'\0'

    def serve(self):
        while not self.stop.is_set():
            try:
                packet, address = self.sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                if self.stop.is_set():
                    return
                raise
            try:
                pos, parts = 12, []
                while packet[pos]:
                    length = packet[pos]
                    parts.append(packet[pos+1:pos+1+length].decode())
                    pos += length + 1
                pos += 1
                kind, _ = struct.unpack('!HH', packet[pos:pos+4])
                end = pos + 4
                query = '.'.join(parts) + '.'
                self.requests.append((time.monotonic(), query, kind))
                records = self.records.get((query, kind), [])
                answers = []
                for value in records:
                    if kind == 1:
                        body = socket.inet_pton(socket.AF_INET, value)
                    elif kind == 28:
                        body = socket.inet_pton(socket.AF_INET6, value)
                    elif kind == 33:
                        host, port = value
                        body = struct.pack('!HHH', 0, 0, port) + self.name(host)
                    elif kind == 15:
                        body = struct.pack('!H', 0) + self.name(value)
                    else:
                        body = self.name(value)
                    answers.append(b'\xc0\x0c' + struct.pack('!HHIH', kind, 1, 0, len(body)) + body)
                header = packet[:2] + struct.pack('!HHHHH', 0x8180, 1, len(answers), 0, 0)
                self.sock.sendto(header + packet[12:end] + b''.join(answers), address)
            except BaseException as exc:
                self.errors.append(exc)

    def lookups(self, name, kind):
        assert not self.errors, self.errors
        return [t for t, n, k in self.requests if n == name and k == kind]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join(2)
        self.sock.close()
        assert not self.thread.is_alive()
        assert not self.errors, self.errors


class IPv6DiscoveryPeer:
    """IPv6 loopback metrics endpoint for the AAAA discovery arm."""
    def __init__(self):
        from http.server import HTTPServer, BaseHTTPRequestHandler
        self.errors = []
        owner = self
        class Server(HTTPServer):
            address_family = socket.AF_INET6
            def handle_error(self, request, client_address):
                import sys
                owner.errors.append(sys.exc_info()[1])
        class Handler(BaseHTTPRequestHandler):
            def setup(self):
                self.request.settimeout(5)
                super().setup()

            def log_message(self, *args):
                pass
            def do_GET(self):
                body = b'discovery_probe 37\n'
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain; version=0.0.4')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        self.server = Server(('::1', 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={'poll_interval': .05}, daemon=True)
        self.thread.start()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.thread.join(2)
        self.server.server_close()
        assert not self.thread.is_alive()
        assert not self.errors, self.errors
