# feature: F16
"""Inventory records and labeled statistics from the CLI."""
import re
from F01_helpers import f01_run, f01_success


def f16_inventory(ws, journal, command, *options, counts=False):
    text = f01_success(f01_run(ws, [command, *options,
                                    *(['--count'] if counts else [])], journal))
    assert not text or text.endswith('\n'), repr(text)
    records = {}
    for line in text.splitlines():
        if counts:
            match = re.fullmatch(r'([0-9]+) (.+)', line)
            assert match is not None, repr(text)
            count, name = int(match[1]), match[2]
        else:
            assert line, repr(text)
            name, count = line, None
        assert name not in records, repr(text)
        records[name] = count
    return records


def f16_stats(text):
    """Read only named fields; ignore source paths and per-day rate prose."""
    patterns = {
        'range': r'Time period: ([0-9]{4}-[0-9]{2}-[0-9]{2}) to ([0-9]{4}-[0-9]{2}-[0-9]{2}) \(([0-9]+) days\)',
        'accounts': r'  Unique accounts: +([0-9]+)',
        'postings': r'  Number of postings: +([0-9]+)(?: .*?)?',
        'uncleared': r'  Uncleared postings: +([0-9]+)',
        'since': r'  Days since last post: +(-?[0-9]+)',
        'seven': r'  Posts in last 7 days: +([0-9]+)',
        'thirty': r'  Posts in last 30 days: +([0-9]+)',
        'month': r'  Posts seen this month: +([0-9]+)',
    }
    result = {}
    for name, pattern in patterns.items():
        matches = [m for line in text.splitlines()
                   if (m := re.fullmatch(pattern, line)) is not None]
        assert len(matches) == 1, (name, text)
        if name == 'range':
            result[name] = matches[0].groups()[:2]
            result['days'] = int(matches[0][3])
        else:
            result[name] = int(matches[0][1])
    return result
