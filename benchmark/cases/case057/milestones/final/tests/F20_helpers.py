# feature: F20
"""TSDB command output readers; all malformed observations fail explicitly."""
import json
import re
from decimal import Decimal
from F19_helpers import operator
from _helpers import write_file


def tsdb_import(root, text, *, flags=(), status=0):
    source = write_file(root / 'input.om', text)
    database = root / 'data'
    result = operator('tsdb', 'create-blocks-from', 'openmetrics', *flags,
                      source, database, status=status, timeout=60)
    if status:
        assert result.stderr.strip(), result
    return database


def tsdb_label_set(raw):
    labels, pos = {}, 0
    while pos < len(raw):
        match = re.compile(r'\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*').match(raw, pos)
        assert match, raw[pos:]
        name = match[1]
        value, end = json.JSONDecoder().raw_decode(raw, match.end())
        assert isinstance(value, str) and name not in labels, raw
        labels[name] = value
        pos = end
        while pos < len(raw) and raw[pos].isspace():
            pos += 1
        if pos < len(raw):
            assert raw[pos] == ',', raw
            pos += 1
    return tuple(sorted(labels.items()))


def tsdb_dump_records(text):
    """Read label-set, value (float or histogram), and integer-ms records."""
    records = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        match = re.fullmatch(r'\{((?:[^"{}]|"(?:[^"\\]|\\.)*")*)\}\s+(.+)\s+(-?\d+)', line)
        assert match, line
        raw, value, timestamp = match.groups()
        if value.startswith('{'):
            hist = re.fullmatch(r'\{count:\s*([^,]+),\s*sum:\s*([^,}]+)(.*)\}', value)
            assert hist, value
            buckets, pos = [], 0
            tail = hist[3]
            pattern = re.compile(r',\s*([\[(])([^,]+),([^\])]+)([\])]):([^,}]+)')
            for bucket in pattern.finditer(tail):
                assert bucket.start() == pos, tail
                buckets.append((bucket[1], float(bucket[2]), float(bucket[3]), bucket[4], float(bucket[5])))
                pos = bucket.end()
            assert pos == len(tail), tail
            value = dict(count=float(hist[1]), sum=float(hist[2]), buckets=set(buckets))
        else:
            value = float(value)
        records.append((tsdb_label_set(raw), int(timestamp), value))
    return records


def tsdb_openmetrics_records(text):
    records = []
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    assert lines and lines[-1] == '# EOF', text
    for line in lines:
        if line.startswith('#'):
            continue
        match = re.fullmatch(r'([a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{(.*)\})?\s+(\S+)\s+(\S+)', line)
        assert match, line
        name, raw, value, timestamp = match.groups()
        labels = dict(tsdb_label_set(raw or ''))
        labels['__name__'] = name
        records.append((tuple(sorted(labels.items())), int(Decimal(timestamp) * 1000), float(value)))
    return records


def tsdb_analysis(text):
    """Read the Contract's scalar labels and section headings in any order."""
    scalars, tables, current = {}, {}, None
    titles = {'Highest cardinality labels', 'Highest cardinality metric names',
              'Most common label pairs', 'Label pairs most involved in churning'}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        key, sep, value = line.partition(': ')
        if sep and key in ('Total Series', 'Label names'):
            scalars[key] = value
            current = None
        elif line.endswith(':'):
            current = line[:-1] if line[:-1] in titles else None
            if current is not None:
                tables[current] = {}
        elif current is not None:
            value, key = line.split(maxsplit=1)
            assert key not in tables[current], line
            tables[current][key] = int(value)
    return scalars, tables
