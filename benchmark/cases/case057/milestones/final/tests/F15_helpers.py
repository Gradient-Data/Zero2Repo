# feature: F15
"""Independent OTLP/HTTP JSON input fixtures and public observations."""
import json
from _helpers import http_request, ManagedProcess
from F01_helpers import ConfigServer
from F03_helpers import stored_matrix


class OTLPServer(ConfigServer):
    def __init__(self, directory, otlp=None, *, flags=(), global_config=None):
        config = {'scrape_configs': [], 'otlp': otlp or {}}
        if global_config:
            config['global'] = global_config
        super().__init__(directory, config, flags=(
            '--web.enable-otlp-receiver', '--enable-feature=native-histograms', *flags))


def otlp_attributes(values):
    return [{'key': k, 'value': {'stringValue': v}} for k, v in values.items()]


def otlp_resource(metrics, resource=None, scope=None):
    scoped = {'metrics': metrics}
    if scope:
        scoped.update(scope)
    return {'resource': {'attributes': otlp_attributes(resource or {})},
            'scopeMetrics': [scoped]}


def post_otlp(server, *resources, raw=None):
    return http_request(server.url + '/api/v1/otlp/v1/metrics', method='POST',
                        headers={'Content-Type': 'application/json'},
                        body=raw if raw is not None else json.dumps({'resourceMetrics': resources}).encode())


def otlp_point(timestamp, *, start=None, attributes=None, **values):
    return dict(timeUnixNano=str(timestamp * 1000000),
                startTimeUnixNano=str((start if start is not None else timestamp - 1000) * 1000000),
                attributes=otlp_attributes(attributes or {}), **values)


def otlp_metric(name, kind, points, *, temporality=2, monotonic=True, unit=None):
    data = {'dataPoints': points}
    if kind in ('sum', 'histogram', 'exponentialHistogram'):
        data['aggregationTemporality'] = temporality
    if kind == 'sum':
        data['isMonotonic'] = monotonic
    result = {'name': name, kind: data}
    if unit:
        result['unit'] = unit
    return result


def otlp_float(server, name, start, end, *, numeric_labels=()):
    rows = stored_matrix(server, '{__name__=' + json.dumps(name) + '}', start, end)
    result = []
    identities = set()
    for row in rows:
        labels = dict(row['metric'])
        for label in numeric_labels:
            raw = labels[label]
            labels[label] = float(raw)
            if labels[label] == float('inf'):
                assert raw == '+Inf', row
        identity = tuple(sorted(labels.items()))
        assert identity not in identities, rows
        identities.add(identity)
        result.append((labels, [(round(t * 1000), float(v)) for t, v in row.get('values', [])]))
    return result


def otlp_histogram(server, name, start, end, *, labels=None):
    rows = stored_matrix(server, '{__name__=' + json.dumps(name) + '}', start, end)
    assert len(rows) == 1, rows
    if labels is not None:
        assert rows[0]['metric'] == dict(__name__=name, **labels), rows
    assert not rows[0].get('values'), rows
    return [(round(t * 1000), h) for t, h in rows[0]['histograms']]


def otlp_rejected_start(server, *, feature_conflict=False):
    """Re-run the same public startup with JSON diagnostics and capture refusal."""
    server.process.close()
    with ManagedProcess([*server.args, '--log.format=json']) as process:
        result = process.wait(timeout=20)
    assert result.returncode in (1, 2), result
    if feature_conflict:
        assert any(line.startswith('Error parsing feature list:') for line in result.stderr_text().splitlines()), result
        return
    records = [json.loads(line) for line in result.stderr.splitlines() if line]
    assert any(r.get('level') == 'ERROR' for r in records), records
