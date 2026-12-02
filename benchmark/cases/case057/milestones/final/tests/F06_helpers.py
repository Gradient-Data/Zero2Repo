# feature: F06
"""Scrape fixtures and observations through the monitoring server's HTTP shell."""
import ctypes
import ctypes.util
import gzip
from email.message import Message

from _helpers import PeerResponse, wait_for
from F01_helpers import metrics_response
from F02_helpers import target_for
from F03_helpers import wire_uint, wire_int, wire_message, wire_double

PROTO_TYPE = 'application/vnd.google.protobuf; proto=io.prometheus.client.MetricFamily; encoding=delimited'
CLASSIC = ('# HELP scrape_hist Request duration\n# TYPE scrape_hist histogram\n'
           'scrape_hist_bucket{le="1"} 2\nscrape_hist_bucket{le="3"} 5\n'
           'scrape_hist_bucket{le="+Inf"} 6\nscrape_hist_sum 12\nscrape_hist_count 6\n')


def scrape_health(server, job, healthy):
    row = wait_for(lambda: target_for(server, job),
                   lambda t: t['health'] == ('up' if healthy else 'down') and
                   (not t['lastError'] if healthy else bool(t['lastError'])),
                   timeout=20, description=f'{job} scrape health {healthy}')
    server.expect_value(f'up{{job="{job}"}}', int(healthy))
    return row


def scrape_headers(peer):
    request = wait_for(lambda: peer.requests)[-1]
    return {k.lower(): v for k, v in request.headers}


def accept_preferences(value):
    """Parse media ranges, including the protobuf message and framing parameters."""
    entries = []
    for piece in value.split(','):
        msg = Message()
        msg['Content-Type'] = piece.strip()
        identity = ((msg.get_param('proto'), msg.get_param('encoding'))
                    if msg.get_content_type() == 'application/vnd.google.protobuf'
                    else msg.get_param('version'))
        entries.append((msg.get_content_type(), identity,
                        float(msg.get_param('q') or 1)))
    return [(kind, version) for kind, version, _ in sorted(entries, key=lambda x: -x[2])
            if kind != '*/*']


def family_response(name='wire_probe', value=23, *, labels=None, histogram=None):
    metric = b''
    for key, val in (labels or {}).items():
        metric += wire_message(1, wire_message(1, key.encode()) + wire_message(2, val.encode()))
    metric += wire_message(7, histogram) if histogram is not None else wire_message(2, wire_double(1, value))
    family = wire_message(1, name.encode()) + wire_int(3, 4 if histogram is not None else 1) + wire_message(4, metric)
    return PeerResponse(200, (('Content-Type', PROTO_TYPE),), wire_uint(len(family)) + family)


def population_histogram(*, negative=True, irreducible=False):
    # Independent client-model wire fixture. Each sign has four unit-population
    # buckets. A wide index gap makes the second fixture irreducible at schema -4.
    span = wire_int(1, 0) + wire_int(2, 4)
    if irreducible:
        spans = wire_message(12, wire_int(1, 0) + wire_int(2, 1)) + wire_message(12, wire_int(1, 200) + wire_int(2, 1))
        return wire_int(1, 2) + wire_double(2, 1e30) + wire_int(5, 0) + spans + wire_int(13, 2) + wire_int(13, 0)
    h = wire_int(1, 8 if negative else 4) + wire_double(2, 0 if negative else 8) + wire_int(5, 6)
    h += wire_message(12, span) + wire_int(13, 2) + wire_int(13, 0) * 3
    if negative:
        h += wire_message(9, span) + wire_int(10, 2) + wire_int(10, 0) * 3
    return h


def compressed_response(text, encoding):
    body = text.encode()
    if encoding == 'gzip':
        body = gzip.compress(body)
    elif encoding == 'zstd':
        lib = ctypes.CDLL(ctypes.util.find_library('zstd') or 'libzstd.so.1')
        lib.ZSTD_compressBound.argtypes = [ctypes.c_size_t]
        lib.ZSTD_compressBound.restype = ctypes.c_size_t
        lib.ZSTD_compress.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
        lib.ZSTD_compress.restype = ctypes.c_size_t
        lib.ZSTD_isError.argtypes = [ctypes.c_size_t]
        capacity = lib.ZSTD_compressBound(len(body))
        output = ctypes.create_string_buffer(capacity)
        size = lib.ZSTD_compress(output, capacity, body, len(body), 1)
        assert not lib.ZSTD_isError(size)
        body = output.raw[:size]
    else:
        assert encoding == 'identity'
    headers = (('Content-Type', 'text/plain; version=0.0.4'),)
    if encoding != 'identity':
        headers += (('Content-Encoding', encoding),)
    return PeerResponse(200, headers, body)


def histogram_observation(server, selector, count, total):
    row = wait_for(lambda: server.vector(selector), lambda rows: len(rows) == 1 and 'histogram' in rows[0])[0]
    histogram = row['histogram'][1]
    assert float(histogram['count']) == count, histogram
    assert float(histogram['sum']) == total, histogram
    assert sum(float(b[3]) for b in histogram['buckets']) == count, histogram
    return histogram
