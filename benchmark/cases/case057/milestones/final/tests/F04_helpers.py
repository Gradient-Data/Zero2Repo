# feature: F04
"""Local security fixtures and public service drivers."""
import base64
import pathlib
import socket
import ssl

from _helpers import ManagedProcess, http_request, run_command, write_file
from F01_helpers import ConfigServer, config_file


def free_address():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return '127.0.0.1:' + str(sock.getsockname()[1])


def basic_header(user, password):
    return 'Basic ' + base64.b64encode(f'{user}:{password}'.encode()).decode()


class AccessServer(ConfigServer):
    """Reuse configuration observations with explicit web transport and routing."""
    def __init__(self, directory, config=None, *, flags=(), prefix='', web=None,
                 headers=None, context=None, lifecycle=False, addresses=None):
        self.directory = pathlib.Path(directory)
        self.config_path = config_file(self.directory / 'config' / 'main.json',
                                       config or {'scrape_configs': []})
        self.addresses = addresses or [free_address()]
        self.context, self.headers = context, headers or {}
        self.url = ('https' if context else 'http') + '://' + self.addresses[0] + prefix
        self.args = [str(pathlib.Path.cwd() / 'velmora'),
                     '--config.file=' + str(self.config_path),
                     '--storage.tsdb.path=' + str(self.directory / 'data')]
        self.args += ['--web.listen-address=' + address for address in self.addresses]
        if prefix:
            self.args.append('--web.route-prefix=' + prefix)
        if lifecycle:
            self.args.append('--web.enable-lifecycle')
        if web is not None:
            path = config_file(self.directory / 'web.json', web)
            self.args.append('--web.config.file=' + str(path))
        self.args.extend(flags)
        self.process = ManagedProcess(self.args)

    def request(self, path, **kwargs):
        return http_request(self.url + path, ssl_context=self.context,
                            headers=self.headers, **kwargs)

    def _readiness_request(self, *, timeout):
        return self.request('/-/ready', timeout=timeout)

    def data(self, route, **params):
        response = self.request('/api/v1/' + route, params=params)
        assert response.status == 200, response
        value = response.json()
        assert value['status'] == 'success', value
        return value['data']


def certificate_authority(root, name):
    root.mkdir(parents=True, exist_ok=True)
    key, cert = root / (name + '.key'), root / (name + '.pem')
    result = run_command(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                          '-keyout', str(key), '-out', str(cert), '-days', '2',
                          '-subj', '/CN=' + name, '-addext', 'basicConstraints=critical,CA:TRUE',
                          '-addext', 'keyUsage=critical,keyCertSign,cRLSign'], timeout=20)
    assert result.returncode == 0, result.stderr_text()
    return cert, key


def signed_certificate(root, name, ca, *, server=False):
    cert, key, csr = (root / (name + suffix) for suffix in ('.pem', '.key', '.csr'))
    result = run_command(['openssl', 'req', '-newkey', 'rsa:2048', '-nodes',
                          '-keyout', str(key), '-out', str(csr), '-subj', '/CN=' + name])
    assert result.returncode == 0, result.stderr_text()
    extensions = write_file(root / (name + '.ext'),
        'subjectAltName=DNS:' + name + ('\n' if not server else ',IP:127.0.0.1\n') +
        'extendedKeyUsage=' + ('serverAuth' if server else 'clientAuth') + '\n' +
        'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\n')
    result = run_command(['openssl', 'x509', '-req', '-in', str(csr), '-CA', str(ca[0]),
                          '-CAkey', str(ca[1]), '-CAcreateserial', '-out', str(cert),
                          '-days', '2', '-extfile', str(extensions)])
    assert result.returncode == 0, result.stderr_text()
    return cert, key


def client_context(ca, identity=None):
    context = ssl.create_default_context(cafile=str(ca))
    if identity:
        context.load_cert_chain(*map(str, identity))
    return context


def peer_context(identity, ca=None):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(*map(str, identity))
    if ca:
        context.load_verify_locations(cafile=str(ca))
        context.verify_mode = ssl.CERT_REQUIRED
    return context


def snappy_literal(payload):
    from F03_helpers import wire_uint
    length = len(payload) - 1
    count = max(1, (length.bit_length() + 7) // 8)
    tag = bytes([length << 2]) if length < 60 else bytes([(59 + count) << 2]) + length.to_bytes(count, 'little')
    return wire_uint(len(payload)) + tag + payload


def outbound_config(root, origin, auth, *, transport=None):
    """Bind the same public HTTP options through all retained connection paths."""
    settings = dict(auth, **(transport or {}))
    settings['http_headers'] = {'X-Connection-Probe': {'values': ['bound-setting']}}
    rule = config_file(root / 'alert.json', {'groups': [{'name': 'outbound', 'interval': '1s',
        'rules': [{'alert': 'ConnectionProbe', 'expr': 'vector(1)'}]}]})
    return {'global': {'scrape_interval': '1s', 'scrape_timeout': '800ms', 'evaluation_interval': '1s'},
        'rule_files': [str(rule)],
        'scrape_configs': [dict(job_name='direct', metrics_path='/metrics',
            static_configs=[{'targets': [origin.split('://')[1]]}], scheme=origin.split('://')[0], **settings),
            dict(job_name='discovered', http_sd_configs=[dict(url=origin + '/discovery',
                 refresh_interval='1s', **settings)], **settings)],
        'alerting': {'alertmanagers': [dict(scheme=origin.split('://')[0],
            static_configs=[{'targets': [origin.split('://')[1]]}], **settings)]}}
