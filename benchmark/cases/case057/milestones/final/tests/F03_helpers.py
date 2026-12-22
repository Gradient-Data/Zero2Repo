# feature: F03
"""Storage protocol fixtures and public database observations."""
import pathlib
import shutil
import struct
import time

from _helpers import http_request, run_command, write_file, wait_for
from F01_helpers import ConfigServer, config_file


def wire_uint(value):
    out = bytearray()
    while value >= 128:
        out.append((value & 127) | 128)
        value >>= 7
    return bytes(out) + bytes([value])


def wire_int(field, value):
    return wire_uint(field << 3) + wire_uint(value)


def wire_message(field, value):
    return wire_uint(field << 3 | 2) + wire_uint(len(value)) + value


def wire_double(field, value):
    return wire_uint(field << 3 | 1) + struct.pack('<d', value)


def wire_labels(labels):
    return b''.join(wire_message(1, wire_message(1, k.encode()) + wire_message(2, v.encode()))
                    for k, v in sorted(labels.items()))


def storage_series(labels, samples=(), histograms=(), exemplars=()):
    result = wire_labels(labels)
    for timestamp, value in samples:
        result += wire_message(2, wire_double(1, value) + wire_int(2, timestamp))
    for item in histograms:
        # Schema-zero Remote Write fixture; tuple entries vary the independently
        # supplied negative, zero and positive populations and observation sum.
        timestamp, negative, zero, positive, total = (
            item if isinstance(item, tuple) else (item, 1, 2, 3, .75))
        histogram = (wire_int(1, negative + zero + positive) + wire_double(3, total) + wire_int(4, 0)
                     + wire_double(5, .001) + wire_int(6, zero)
                     + wire_message(8, wire_int(1, 2) + wire_int(2, 1))
                     + wire_message(9, wire_uint(2 * negative))
                     + wire_message(11, wire_int(1, 0) + wire_int(2, 1))
                     + wire_message(12, wire_uint(2 * positive)) + wire_int(15, timestamp))
        result += wire_message(4, histogram)
    for timestamp, value, exlabels in exemplars:
        result += wire_message(3, wire_labels(exlabels) + wire_double(2, value) + wire_int(3, timestamp))
    return result


def send_storage(server, *series):
    payload = b''.join(wire_message(1, row) for row in series)
    # A raw Snappy block with one literal, using the published wire framing.
    length = len(payload) - 1
    count = max(1, (length.bit_length() + 7) // 8)
    literal = (bytes([length << 2]) if length < 60 else
               bytes([(59 + count) << 2]) + length.to_bytes(count, 'little'))
    return http_request(server.url + '/api/v1/write', method='POST',
                        headers={'Content-Type': 'application/x-protobuf',
                                 'Content-Encoding': 'snappy',
                                 'X-Prometheus-Remote-Write-Version': '0.1.0'},
                        body=wire_uint(len(payload)) + literal + payload)


class StorageServer(ConfigServer):
    def __init__(self, directory, config=None, *, flags=()):
        super().__init__(directory, config or {'scrape_configs': []}, flags=(
            '--web.enable-remote-write-receiver', '--enable-feature=native-histograms',
            '--storage.tsdb.block-reload-interval=5s', *flags))


def stored_matrix(server, selector, start_ms, end_ms):
    duration = end_ms - start_ms + 1
    data = server.data('query', query=f'{selector}[{duration}ms]', time=str(end_ms / 1000))
    assert data['resultType'] == 'matrix', data
    return data['result']


def float_ledger(server, selector, start_ms, end_ms):
    return {tuple(sorted(row['metric'].items())):
            [(round(t * 1000), float(v)) for t, v in row.get('values', [])]
            for row in stored_matrix(server, selector, start_ms, end_ms)}


def admin_request(server, operation, params=(), *, status=204, category=None):
    response = http_request(server.url + '/api/v1/admin/tsdb/' + operation,
                            method='POST', params=params, body=b'')
    assert response.status == status, (response.status, response.text())
    if category is not None:
        envelope = response.json()
        assert envelope['status'] == 'error', envelope
        assert envelope['errorType'] == category, envelope
        assert isinstance(envelope['error'], str) and envelope['error'], envelope
    return response


def persisted_ranges(path):
    result = run_command([str(pathlib.Path.cwd() / 'velmoratool'), 'tsdb', 'list', str(path)])
    assert result.returncode == 0, result.stderr_text()
    lines = result.stdout_text().splitlines()
    assert lines and lines[0].split() == ['BLOCK', 'ULID', 'MIN', 'TIME', 'MAX', 'TIME',
        'DURATION', 'NUM', 'SAMPLES', 'NUM', 'CHUNKS', 'NUM', 'SERIES', 'SIZE'], lines
    rows = []
    for line in lines[1:]:
        fields = line.split()
        assert len(fields) == 8, line
        rows.append(dict(id=fields[0], start=int(fields[1]), end=int(fields[2]),
                         samples=int(fields[4]), size=int(fields[7])))
    return sorted(rows, key=lambda r: r['end'])


def import_storage(root, points):
    """Create persisted data via the public OpenMetrics import command."""
    source = write_file(root / 'source.om', ''.join(
        f'{name}{{group="{group}"}} {value} {timestamp / 1000:.3f}\n'
        for name, group, timestamp, value in points) + '# EOF\n')
    database = root / 'data'
    result = run_command([str(pathlib.Path.cwd() / 'velmoratool'), 'tsdb',
                          'create-blocks-from', 'openmetrics', str(source), str(database)], timeout=60)
    assert result.returncode == 0, result.stderr_text()
    assert persisted_ranges(database), 'Import produced no persisted ranges'
    return database


def copy_database(source, target):
    shutil.copytree(source, target / 'data')


def exemplars_for(server, selector, start_ms, end_ms):
    rows = server.data('query_exemplars', query=selector, start=str(start_ms / 1000), end=str(end_ms / 1000))
    assert rows is None or isinstance(rows, list), rows
    return {tuple(sorted(row['seriesLabels'].items())):
            [(round(e['timestamp'] * 1000), float(e['value']), e['labels']) for e in row['exemplars']]
            for row in (rows or [])}


def retention_config(**policy):
    return {'storage': {'tsdb': {'retention': policy}}, 'scrape_configs': []}


def live_ranges(server):
    """Read the server's synchronized public persisted-range inventory."""
    rows = server.data('status/tsdb/blocks')['blocks']
    assert rows is None or isinstance(rows, list), rows
    return sorted([dict(id=r['ulid'], start=r['minTime'], end=r['maxTime'],
                        samples=r['stats']['numSamples']) for r in (rows or [])],
                  key=lambda r: r['end'])


def wait_inventory(server, predicate):
    return wait_for(lambda: live_ranges(server), predicate, timeout=35,
                    interval=.25, description='retained persisted ranges')


def allocated_database_bytes(database):
    """Measure allocated regular-file bytes without reading storage internals."""
    seen = set()
    total = 0
    for path in database.rglob('*'):
        stat = path.stat()
        identity = stat.st_dev, stat.st_ino
        if path.is_file() and identity not in seen:
            total += stat.st_blocks * 512
            seen.add(identity)
    return total


def histogram_ledger(server, selector, start_ms, end_ms):
    """Read histogram content with numeric normalization and unordered buckets."""
    return {tuple(sorted(row['metric'].items())): [
        (round(t * 1000), float(h['count']), float(h['sum']),
         frozenset((code, float(lower), float(upper), float(count))
                   for code, lower, upper, count in h['buckets']))
        for t, h in row['histograms']]
        for row in stored_matrix(server, selector, start_ms, end_ms)}
