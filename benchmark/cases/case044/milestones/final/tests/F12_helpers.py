# feature: F12
"""Time-series public reply readers and independent arithmetic oracles."""
import statistics
import time

import pytest

from F05_helpers import hash_pairs
from _helpers import wait_until


def ts_point(reply):
    assert isinstance(reply, list) and len(reply) == 2, reply
    timestamp, value = reply
    assert isinstance(timestamp, int), reply
    return timestamp, float(value)


def ts_latest(reply):
    assert isinstance(reply, list) and len(reply) == 1, reply
    return ts_point(reply[0])


def ts_samples(reply):
    assert isinstance(reply, list), reply
    return [ts_point(point) for point in reply]


def ts_info(c, key):
    return hash_pairs(c.execute('TS.INFO', key))


def ts_seed(c, key, points, *options):
    assert c.execute('TS.CREATE', key, *options) == b'OK'
    for timestamp, value in points:
        assert c.execute('TS.ADD', key, timestamp, value) == timestamp


def ts_assert_samples(reply, expected):
    actual = ts_samples(reply)
    assert [t for t, v in actual] == [t for t, v in expected], actual
    assert [v for t, v in actual] == pytest.approx([v for t, v in expected], rel=1e-12, abs=1e-12)


def ts_multi(reply):
    assert isinstance(reply, list), reply
    result = {}
    for row in reply:
        assert isinstance(row, list) and len(row) == 3, row
        key, labels, samples = row
        assert isinstance(key, bytes) and key not in result, row
        assert isinstance(labels, list) and all(isinstance(p, list) and len(p) == 2 for p in labels), row
        assert len(dict(labels)) == len(labels), row
        result[key] = (dict(labels), samples)
    return result


def ts_arithmetic(kind, values):
    # Python's statistics module is independent of the product implementation.
    operations = {
        'avg': statistics.mean, 'sum': sum, 'min': min, 'max': max,
        'range': lambda v: max(v) - min(v), 'count': len,
        'first': lambda v: v[0], 'last': lambda v: v[-1],
        'std.p': statistics.pstdev, 'std.s': statistics.stdev,
        'var.p': statistics.pvariance, 'var.s': statistics.variance,
    }
    return operations[kind](values)


def ts_current(c, *command):
    before = time.time_ns() // 1_000_000
    timestamp = c.execute(*command)
    after = time.time_ns() // 1_000_000
    assert isinstance(timestamp, int) and before <= timestamp <= after, timestamp
    return timestamp


def ts_cluster(c, server):
    node = 'a' * 40
    assert c.execute('CLUSTERX', 'SETNODEID', node) == b'OK'
    assert c.execute('CLUSTERX', 'SETNODES',
                     f'{node} 127.0.0.1 {server.port} master - 0-16383', 1) == b'OK'


def ts_wait_samples(c, key, expected):
    def probe(remaining):
        return ts_samples(c.execute('TS.RANGE', key, '-', '+', timeout=remaining)) == expected
    wait_until(probe, timeout=5, description='completed aggregation-rule bucket')
    ts_assert_samples(c.execute('TS.RANGE', key, '-', '+'), expected)
