# feature: F07
"""Fixed-time PromQL observations and native histogram wire fixtures."""
import math
from _helpers import http_request
from F03_helpers import wire_labels, wire_int, wire_double, wire_message


def expression_reply(server, expression, *, at, **params):
    response = http_request(server.url + '/api/v1/query',
                            params=dict(query=expression, time=str(at), **params))
    assert response.status == 200, (expression, response.status, response.text())
    reply = response.json()
    assert reply['status'] == 'success', reply
    return reply


def expression_data(server, expression, *, at, **params):
    data = expression_reply(server, expression, at=at, **params)['data']
    if data['resultType'] == 'scalar':
        data['result'][1] = float(data['result'][1])
    elif data['resultType'] == 'vector':
        for row in data['result']:
            if 'value' in row:
                row['value'][1] = float(row['value'][1])
    elif data['resultType'] == 'matrix':
        for row in data['result']:
            for point in row.get('values', []):
                point[1] = float(point[1])
    return data


def expression_values(server, expression, *, at, **params):
    data = expression_data(server, expression, at=at, **params)
    assert data['resultType'] == 'vector', data
    rows = data['result']
    assert all('value' in row for row in rows), rows
    keys = [tuple(sorted(row['metric'].items())) for row in rows]
    assert len(set(keys)) == len(keys), rows
    return {key: float(row['value'][1]) for key, row in zip(keys, rows)}


def expected_values(*rows):
    return {tuple(sorted(labels.items())): value for labels, value in rows}


def query_failure(server, expression, *, at, execution=False):
    response = http_request(server.url + '/api/v1/query', params={'query': expression, 'time': at})
    assert response.status == (422 if execution else 400), (expression, response.status, response.text())
    reply = response.json()
    assert reply['status'] == 'error', reply
    assert reply['errorType'] == ('execution' if execution else 'bad_data'), reply
    assert isinstance(reply['error'], str) and reply['error'], reply


def range_data(server, expression, *, start, end, step):
    data = server.data('query_range', query=expression, start=str(start), end=str(end), step=str(step))
    assert data['resultType'] == 'matrix', data
    for row in data['result']:
        for point in row.get('values', []):
            point[1] = float(point[1])
    return data['result']


def histogram_wire(timestamp, *, positive=(2, 4), negative=(), zero=0,
                     width=.001, schema=0, offset=0, bounds=(), total=17, gauge=False):
    """Encode a version-2 Remote Write Histogram, using float populations."""
    zigzag = lambda n: 2 * n if n >= 0 else -2 * n - 1
    h = (wire_double(2, sum(positive) + sum(negative) + zero)
         + wire_double(3, total) + wire_int(4, zigzag(schema))
         + wire_double(5, 0 if bounds else width) + wire_double(7, zero)
         + wire_int(14, 3 if gauge else 0) + wire_int(15, timestamp))
    for populations, span_field, counts_field in ((negative, 8, 10), (positive, 11, 13)):
        if populations:
            h += wire_message(span_field, wire_int(1, zigzag(offset)) + wire_int(2, len(populations)))
            h += b''.join(wire_double(counts_field, count) for count in populations)
    h += b''.join(wire_double(16, bound) for bound in bounds)
    return h


def histogram_row(labels, timestamp, **settings):
    """A version-2 row for F00_helpers.post_write, including custom buckets."""
    return labels, (), (histogram_wire(timestamp, **settings),), ()


def histogram_series(labels, timestamp, **settings):
    """Encode an exponential histogram in a version-1 TimeSeries."""
    assert not settings.get('bounds') and settings.get('schema', 0) != -53, settings
    return wire_labels(labels) + wire_message(4, histogram_wire(timestamp, **settings))


def histogram_value(server, expression, *, at):
    data = expression_data(server, expression, at=at)
    assert data['resultType'] == 'vector' and len(data['result']) == 1, data
    row = data['result'][0]
    assert 'histogram' in row, row
    h = row['histogram'][1]
    return row['metric'], (float(h['count']), float(h['sum']),
                         [(int(b[0]), float(b[1]), float(b[2]), float(b[3]))
                          for b in h.get('buckets', [])])


def assert_histogram(actual, count, total, buckets):
    """Check numeric populations and interval endpoints, independent of row order."""
    _, (got_count, got_sum, got_buckets) = actual
    assert math.isclose(got_count, count, rel_tol=1e-9, abs_tol=1e-9), actual
    assert math.isclose(got_sum, total, rel_tol=1e-9, abs_tol=1e-9), actual
    # Boundary inclusion code is part of the API histogram bucket form.
    assert len(got_buckets) == len(buckets), actual
    for got, want in zip(sorted(got_buckets), sorted(buckets)):
        assert got[:3] == want[:3], (got, want)
        assert math.isclose(got[3], want[3], rel_tol=1e-9, abs_tol=1e-9), (got, want)


def assert_annotation(reply, kind):
    assert isinstance(reply.get(kind), list) and reply[kind], reply
    assert all(isinstance(message, str) and message for message in reply[kind]), reply
