# feature: F02
"""Relabel inspection and scrape fixtures, using the shared public drivers."""
import json
import pathlib
import ssl

from _helpers import run_command, PeerResponse, wait_for
from F01_helpers import config_file


def relabel_steps(server, job, labels):
    wait_for(lambda: server.data('scrape_pools')['scrapePools'],
             lambda pools: job in pools, timeout=20, description=f'scrape pool {job}')
    return server.data('targets/relabel_steps', scrapePool=job,
                       labels=json.dumps(labels))['steps']


def relabel_job(name, rules, *, address='127.0.0.1:1', labels=None, **settings):
    return dict(job_name=name, static_configs=[{'targets': [address], 'labels': labels or {}}],
                relabel_configs=rules, **settings)


def set_label(name, value):
    return {'target_label': name, 'replacement': value}


def relabel_config(jobs):
    return {'global': {'scrape_interval': '1s', 'scrape_timeout': '500ms'},
            'scrape_configs': jobs}


def check_relabel_config(root, rule):
    path = config_file(root / 'check.json', relabel_config([relabel_job('check', [rule])]))
    return run_command([str(pathlib.Path.cwd() / 'velmoratool'), 'check', 'config', str(path)], timeout=20)


def target_for(server, job):
    rows = wait_for(lambda: [t for t in server.targets() if t['scrapePool'] == job],
                    timeout=20, description=f'target for {job}')
    assert len(rows) == 1, rows
    return rows[0]


def relabel_tls(root):
    """Create a local TLS peer certificate; no external authority is needed."""
    cert, key = root / 'cert.pem', root / 'key.pem'
    result = run_command(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                          '-keyout', str(key), '-out', str(cert), '-days', '1',
                          '-subj', '/CN=localhost'], timeout=20)
    assert result.returncode == 0, result.stderr_text()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    return context


def hybrid_histogram_response():
    """A delimited client-model MetricFamily with classic and native parts.

    Fixed wire fixture, independent of the product: two observations at 1,
    represented both by a conventional bucket and a schema-zero native bucket.
    """
    import struct

    def uint(value):
        out = bytearray()
        while value >= 128:
            out.append((value & 127) | 128)
            value >>= 7
        return bytes(out) + bytes([value])

    def integer(field, value):
        return uint(field << 3) + uint(value)

    def message(field, value):
        return uint((field << 3) | 2) + uint(len(value)) + value

    def double(field, value):
        return uint((field << 3) | 1) + struct.pack('<d', value)

    bucket = integer(1, 2) + double(2, 1)
    span = integer(1, 0) + integer(2, 1)
    histogram = (integer(1, 2) + double(2, 2) + message(3, bucket)
                 + integer(5, 0) + double(6, 0) + integer(7, 0)
                 + message(12, span) + integer(13, 4))
    family = message(1, b'relabel_hybrid') + integer(3, 4) + message(4, message(7, histogram))
    body = uint(len(family)) + family
    return PeerResponse(200, (('Content-Type',
        'application/vnd.google.protobuf; proto=io.prometheus.client.MetricFamily; encoding=delimited'),), body)
