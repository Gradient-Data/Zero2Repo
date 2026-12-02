# feature: F00
"""Shared wire fixtures and response readers used by retained feature tests.

These support routines carry no independently collected feature tests.
"""
import struct
import time
import socket
import threading
import http.server
import uuid
from _helpers import http_request, wait_for, PeerResponse, PeerRequest
from F01_helpers import protobuf_fields, snappy_block, exposition_samples
from F03_helpers import (wire_uint, wire_int, wire_message, wire_double, wire_labels,
                         send_storage, storage_series)
from F04_helpers import snappy_literal

V1 = 'prometheus.WriteRequest'
V2 = 'io.prometheus.write.v2.Request'
BOTH = tuple('--web.remote-write-receiver.accepted-protobuf-messages=' + v for v in (V1, V2))


def fields(data):
    result = {}
    for n, w, v in protobuf_fields(data):
        result.setdefault(n, []).append(v)
    return result


def one(data, number, default=0):
    return fields(data).get(number, [default])[0]


def zigzag(n):
    return (n << 1) ^ (n >> 63)


def histogram_wire(timestamp, *, count=3, total=4.5, buckets=(1, 2), schema=0,
                   zero=0, custom=(), floating=False):
    result = ((wire_double(2, count) if floating else wire_int(1, count)) +
              wire_double(3, total) + wire_int(4, zigzag(schema)) +
              (wire_double(7, zero) if floating else wire_int(6, zero)) +
              wire_message(11, wire_int(1, 0) + wire_int(2, len(buckets))))
    previous = 0
    for b in buckets:
        result += wire_double(13, b) if floating else wire_int(12, zigzag(b - previous))
        previous = b
    result += b''.join(wire_double(16, v) for v in custom)
    return result + wire_int(15, timestamp)


def write_body(rows, version=V1):
    """Rows: (ordered label pairs, float points, histogram messages, exemplars)."""
    symbols = [b'']
    def ref(value):
        value = value.encode() if isinstance(value, str) else value
        if value not in symbols:
            symbols.append(value)
        return symbols.index(value)
    series = []
    for labels, samples, histograms, exemplars in rows:
        if isinstance(labels, dict):
            labels = sorted(labels.items())
        if version == V1:
            ts = b''.join(wire_message(1, wire_message(1, k.encode() if isinstance(k, str) else k) +
                         wire_message(2, v.encode() if isinstance(v, str) else v)) for k, v in labels)
        else:
            ts = wire_message(1, b''.join(wire_uint(ref(v)) for pair in labels for v in pair))
        ts += b''.join(wire_message(2, wire_double(1, v) + wire_int(2, t)) for t, v in samples)
        ts += b''.join(wire_message(4 if version == V1 else 3, h) for h in histograms)
        for t, v, ls in exemplars:
            ex = (wire_labels(ls) if version == V1 else wire_message(1, b''.join(
                wire_uint(ref(x)) for pair in sorted(ls.items()) for x in pair)))
            ts += wire_message(3 if version == V1 else 4, ex + wire_double(2, v) + wire_int(3, t))
        series.append(ts)
    if version == V1:
        return b''.join(wire_message(1, s) for s in series)
    return b''.join(wire_message(4, s) for s in symbols) + b''.join(wire_message(5, s) for s in series)


def post_write(server, rows, version=V1):
    return http_request(server.url + '/api/v1/write', method='POST', body=snappy_literal(write_body(rows, version)),
        headers={'Content-Type': 'application/x-protobuf;proto=' + version, 'Content-Encoding': 'snappy',
                 'X-Prometheus-Remote-Write-Version': '0.1.0' if version == V1 else '2.0.0'})


def uints(data):
    result, value, shift = [], 0, 0
    for b in data:
        value |= (b & 127) << shift
        if b < 128:
            result.append(value)
            value, shift = 0, 0
        else:
            shift += 7
    assert shift == 0
    return result


def decoded_labels(data):
    pairs=[(one(pair,1,b'').decode(),one(pair,2,b'').decode()) for pair in fields(data).get(1,[])]
    assert len({k for k,v in pairs})==len(pairs), 'Duplicate output label names'
    return dict(pairs)


def decoded_series(data, symbols=None):
    f = fields(data)
    if symbols is None:
        labels = decoded_labels(data)
    else:
        refs = []
        for value in f.get(1, []):
            refs.extend(uints(value) if isinstance(value, bytes) else [value])
        assert len(refs) % 2 == 0
        pairs=[(symbols[k],symbols[v]) for k,v in zip(refs[::2],refs[1::2])]
        assert len({k for k,v in pairs})==len(pairs), 'Duplicate output label names'
        labels=dict(pairs)
    exemplars = []
    for ex in f.get(3 if symbols is None else 4, []):
        if symbols is None:
            exlabels = decoded_labels(ex)
        else:
            refs = [ref for block in fields(ex).get(1, [])
                    for ref in (uints(block) if isinstance(block, bytes) else [block])]
            assert len(refs) % 2 == 0
            exlabels = {symbols[k]: symbols[v] for k, v in zip(refs[::2], refs[1::2])}
        exemplars.append((one(ex, 3), struct.unpack('<d', one(ex, 2, b'\0'*8))[0], exlabels))
    decoded_metadata = [dict(type=one(m,1), help=symbols[one(m,3)], unit=symbols[one(m,4)])
                        for m in f.get(5, [])] if symbols is not None else []
    return dict(labels=labels, decoded_metadata=decoded_metadata, exemplar_points=exemplars, samples=[(one(s, 2), struct.unpack('<d', one(s, 1, b'\0'*8))[0])
                for s in f.get(2, [])], histograms=f.get(4 if symbols is None else 3, []),
                exemplars=f.get(3 if symbols is None else 4, []), metadata=f.get(5, []))


def decoded_write(request):
    headers = {k.lower(): v for k, v in request.headers}
    assert headers['content-encoding'] == 'snappy'
    # An age-filtered batch can be a complete, zero-length request.
    # This explicit empty payload has no series; nonempty payloads decode strictly.
    f = fields(snappy_block(request.body) if request.body else b'')
    version = V2 if V2 in headers.get('content-type', '') else V1
    from email.message import Message
    media = Message()
    media['Content-Type'] = headers.get('content-type', '')
    assert media.get_content_type() == 'application/x-protobuf'
    assert media.get_param('proto') in ((None, V1) if version == V1 else (V2,))
    assert headers.get('x-prometheus-remote-write-version') == ('2.0.0' if version == V2 else '0.1.0')
    symbols = [s.decode() for s in f.get(4, [])] if version == V2 else None
    return version, [decoded_series(s, symbols) for s in f.get(5 if symbols is not None else 1, [])], f.get(3, [])


def sent_rows(peer, name=None):
    rows = [row for r in peer.requests for row in decoded_write(r)[1]]
    return [r for r in rows if name is None or r['labels'].get('__name__') == name]


def delivery(peer, name, predicate=lambda rows: bool(rows), timeout=35):
    return wait_for(lambda: sent_rows(peer, name), predicate, timeout=timeout, interval=.1,
                    description='decoded remote delivery for ' + name)


def delivery_ready(server, peers, *, labels=({},), timeout=20):
    """Prove each destination can deliver before timestamping one-shot evidence.

    Probe identity is private to this invocation. Only decoded, submitted float
    points count; ingestion refusals and parser/peer errors propagate. Return a
    current timestamp strictly later than every probe, for assertion data.
    """
    name = 'remote_delivery_probe_' + uuid.uuid4().hex
    last = -1
    submitted = set()
    def missing():
        nonlocal last
        pending = [i for i, peer in enumerate(peers) if not any(
            point in submitted for row in sent_rows(peer, name) for point in row['samples'])]
        if not pending:
            return pending
        stamp = int(time.time() * 1000)
        if stamp > last:
            response = send_storage(server, *(storage_series(dict(ls, __name__=name),
                [(stamp, 1)]) for ls in labels))
            assert response.status == 204, (response.status, response.text())
            submitted.add((stamp, 1))
            last = stamp
        return pending
    wait_for(missing, lambda pending: not pending, timeout=timeout, interval=.1,
             description='remote delivery readiness (missing destination indices; '
                         'assertion payload behavior unobserved)')
    return wait_for(lambda: int(time.time() * 1000), lambda stamp: stamp > last,
                    timeout=1, description='assertion timestamp after delivery probes')


def write_destination(peer, **settings):
    return dict(url=peer.url + '/write', queue_config={'batch_send_deadline': '100ms',
                'min_backoff': '50ms', 'max_backoff': '200ms', 'min_shards': 1, 'max_shards': 1}, **settings)


def telemetry(server, name, **labels):
    response = http_request(server.url + '/metrics')
    assert response.status == 200
    return sum(v for ls, v in exposition_samples(response.text()) if ls['__name__'] == name and
               all(ls.get(k) == val for k, val in labels.items()))


def read_query(start, end, matchers):
    return wire_int(1, start) + wire_int(2, end) + b''.join(wire_message(3,
        wire_int(1, kind) + wire_message(2, name.encode()) + wire_message(3, value.encode()))
        for kind, name, value in matchers)


def post_read(server, queries, streamed=False):
    payload = b''.join(wire_message(1, q) for q in queries)
    if streamed:
        payload += wire_int(2, 1)
    return http_request(server.url + '/api/v1/read', method='POST', body=snappy_literal(payload),
        headers={'Content-Type': 'application/x-protobuf', 'Content-Encoding': 'snappy',
                 'X-Prometheus-Remote-Read-Version': '0.1.0'})


def ordinary_rows(response):
    assert response.status == 200, (response.status, response.text())
    from email.message import Message
    media = Message()
    media['Content-Type'] = response.header_values('Content-Type')[0]
    assert media.get_content_type() == 'application/x-protobuf'
    assert response.header_values('Content-Encoding') == ('snappy',)
    return [[decoded_series(s) for s in fields(q).get(1, [])]
            for q in fields(snappy_block(response.body)).get(1, [])]


def remote_response(*series):
    return PeerResponse(200, (('Content-Type', 'application/x-protobuf'), ('Content-Encoding', 'snappy')),
                        snappy_literal(wire_message(1, b''.join(wire_message(1, s) for s in series))))


def captured_queries(peer):
    for request in peer.requests:
        assert request.method == 'POST' and request.target == '/read'
        headers = {k.lower():v for k,v in request.headers}
        assert headers.get('content-encoding') == 'snappy'
        assert headers.get('x-prometheus-remote-read-version') == '0.1.0'
    return [fields(q) for r in peer.requests for q in fields(snappy_block(r.body)).get(1, [])]


def query_matchers(query):
    return {(one(m, 1), one(m, 2, b'').decode(), one(m, 3, b'').decode()) for m in query.get(3, [])}


class CancellationPeer:
    """Hold responses until the caller cancels; externally record socket EOF times."""
    def __init__(self, *, hold_metric=None):
        self.started, self.closed, self.errors = [], [], []
        self._requests = []
        self.stop = threading.Event()
        owner = self
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_POST(self):
                try:
                    length = int(self.headers['Content-Length'])
                    body = self.rfile.read(length)
                    assert len(body) == length, 'Incomplete cancellation-peer body'
                    request = PeerRequest('POST', self.path, tuple(self.headers.items()), body)
                    owner._requests.append(request)
                    if hold_metric is not None and not any(row['labels'].get('__name__') == hold_metric
                                                            for row in decoded_write(request)[1]):
                        self.send_response(204)
                        self.send_header('Content-Length', '0')
                        self.end_headers()
                        return
                    began = time.monotonic()
                    owner.started.append(began)
                    self.connection.settimeout(.1)
                    while not owner.stop.is_set():
                        try:
                            data = self.connection.recv(1)
                        except socket.timeout:
                            continue
                        if not data:
                            owner.closed.append(time.monotonic() - began)
                            return
                        raise AssertionError('Unexpected data after request body')
                except Exception as exc:
                    owner.errors.append(exc)
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': .05})
        self.thread.start()
        self.url = 'http://127.0.0.1:' + str(self.server.server_port)
    @property
    def requests(self):
        assert not self.errors, self.errors
        return list(self._requests)
    def __enter__(self):
        return self
    def __exit__(self, *exc):
        self.stop.set()
        self.server.shutdown()
        self.thread.join(3)
        self.server.server_close()
        assert not self.errors, self.errors


class Bits:
    def __init__(self, data):
        self.data, self.pos = data, 0
    def read(self, n):
        assert self.pos + n <= len(self.data) * 8, 'Truncated chunk'
        value = 0
        for _ in range(n):
            value = value * 2 + ((self.data[self.pos // 8] >> (7 - self.pos % 8)) & 1)
            self.pos += 1
        return value
    def floating(self):
        return struct.unpack('>d', self.read(64).to_bytes(8, 'big'))[0]
    def varbit(self, signed=False):
        prefix = 0
        while prefix < 8 and self.read(1):
            prefix += 1
        width = [0, 3, 6, 9, 12, 18, 25, 56, 64][prefix]
        value = self.read(width)
        if signed and width and (value > (1 << (width - 1)) or (width == 64 and value >= 1 << 63)):
            value -= 1 << width
        return value
    def varint(self):
        value = 0
        for shift in range(0, 70, 7):
            b = self.read(8)
            value |= (b & 127) << shift
            if b < 128:
                return value
        raise AssertionError('Oversized chunk varint')


def singleton_chunk(kind, data):
    """Decode chunks for fixtures containing exactly one measurement per identity."""
    assert int.from_bytes(data[:2], 'big') == 1, 'Fixture has one sample per series'
    if kind == 1:
        b = Bits(data[2:])
        timestamp = b.varint()
        timestamp = (timestamp >> 1) ^ -(timestamp & 1)
        return timestamp, b.floating()
    assert kind in (2, 3), ('Unexpected native chunk encoding', kind)
    b = Bits(data[3:])
    zero = b.read(8)
    threshold = b.floating() if zero == 255 else (0 if zero == 0 else 2.0 ** (zero - 244))
    schema = b.varbit(True)
    spans = []
    for _ in range(2):
        spans.append([(b.varbit(), b.varbit(True)) for _ in range(b.varbit())])
    assert schema != -53, 'Fixture uses exponential buckets'
    timestamp = b.varbit(True)
    count, zcount = (b.varbit(), b.varbit()) if kind == 2 else (b.floating(), b.floating())
    total = b.floating()
    populations = []
    for side in spans:
        current, values = 0, []
        for _ in range(sum(length for length, offset in side)):
            if kind == 2:
                current += b.varbit(True)
                values.append(current)
            else:
                values.append(b.floating())
        indices, index = [], 0
        for length,offset in side:
            index += offset
            indices.extend(range(index,index+length))
            index += length
        populations.append(dict(zip(indices,values)))
    return timestamp, dict(count=count, total=total, zero=zcount, schema=schema,
                           threshold=threshold, positive=populations[0], negative=populations[1])


def chunk_points(kind, data):
    """Flatten legal XOR chunk splits; native fixture identities each have one point."""
    if kind != 1:
        return [singleton_chunk(kind, data)]
    count = int.from_bytes(data[:2], 'big')
    if not count:
        return []
    b = Bits(data[2:])
    z = b.varint()
    timestamp = (z >> 1) ^ -(z & 1)
    value = b.read(64)
    points = [(timestamp, struct.unpack('>d', value.to_bytes(8, 'big'))[0])]
    delta = leading = trailing = 0
    for i in range(1, count):
        if i == 1:
            delta = b.varint()
        else:
            prefix = 0
            while prefix < 4 and b.read(1):
                prefix += 1
            width = [0, 14, 17, 20, 64][prefix]
            dod = b.read(width)
            if width and (dod > 1 << (width - 1) or (width == 64 and dod >= 1 << 63)):
                dod -= 1 << width
            delta += dod
        timestamp += delta
        if b.read(1):
            if b.read(1):
                leading = b.read(5)
                significant = b.read(6) or 64
                trailing = 64 - leading - significant
            value ^= b.read(64 - leading - trailing) << trailing
        points.append((timestamp, struct.unpack('>d', value.to_bytes(8, 'big'))[0]))
    return points


def streamed_rows(response):
    assert response.status == 200, (response.status, response.body)
    from email.message import Message
    media = Message()
    media['Content-Type'] = response.header_values('Content-Type')[0]
    assert media.get_content_type() == 'application/x-streamed-protobuf'
    assert media.get_param('proto') == 'prometheus.ChunkedReadResponse'
    body, pos, rows = response.body, 0, []
    while pos < len(body):
        size, shift = 0, 0
        while True:
            byte = body[pos]
            pos += 1
            size |= (byte & 127) << shift
            if byte < 128:
                break
            shift += 7
            assert shift < 64
        checksum = int.from_bytes(body[pos:pos + 4], 'big')
        pos += 4
        frame = body[pos:pos + size]
        assert len(frame) == size
        pos += size
        # Standard CRC32C, independent of the product's implementation.
        crc = 0xffffffff
        for byte in frame:
            crc ^= byte
            for _ in range(8):
                crc = (crc >> 1) ^ (0x82f63b78 if crc & 1 else 0)
        assert checksum == crc ^ 0xffffffff
        f = fields(frame)
        index = f.get(2, [0])[0]
        for series in f.get(1, []):
            for chunk in fields(series).get(2, []):
                cf = fields(chunk)
                for timestamp, value in chunk_points(cf[3][0], cf[4][0]):
                    rows.append((index, decoded_labels(series), timestamp, value))
    return rows


def histogram_content(data):
    """Read semantic histogram populations, accepting integer or float wire counts."""
    f = fields(data)
    def population(integer, floating):
        return f[integer][0] if integer in f else struct.unpack('<d', f.get(floating, [b'\0' * 8])[0])[0]
    def side(span_field, delta_field, float_field):
        if float_field in f:
            values = [v for block in f[float_field] for v in struct.unpack('<' + 'd' * (len(block) // 8), block)]
        else:
            deltas = [v for block in f.get(delta_field, []) for v in (uints(block) if isinstance(block, bytes) else [block])]
            values, current = [], 0
            for delta in deltas:
                current += (delta >> 1) ^ -(delta & 1)
                values.append(current)
        indices, index = [], 0
        for span in f.get(span_field, []):
            offset = one(span, 1)
            index += (offset >> 1) ^ -(offset & 1)
            length = one(span, 2)
            indices.extend(range(index, index + length))
            index += length
        assert len(indices) == len(values)
        return dict(zip(indices, values))
    schema=one(data,4)
    return dict(timestamp=one(data, 15), schema=(schema>>1)^-(schema&1),
                threshold=struct.unpack('<d',one(data,5,b'\0'*8))[0],
                count=population(1, 2), zero=population(6, 7),
                total=struct.unpack('<d', one(data, 3, b'\0' * 8))[0],
                positive=side(11, 12, 13), negative=side(8, 9, 10))
