# feature: F11
"""Assertions over existing public source-analysis observations."""
from F05_helpers import f05_walk, f05_type_meaning


def f11_reported_on(observed, source, line_text):
    """Require an actual diagnostic on the independently identified source line.

    The original has no structured diagnostic category/subject carrier. This
    checks only presence and source attribution, not a category inferred from
    prose; the unimplementable category obligation is recorded in the ledger.
    """
    lines = source.splitlines(keepends=True)
    matches = [i for i, text in enumerate(lines) if text.rstrip('\n') == line_text]
    assert len(matches) == 1, (line_text, source)
    index = matches[0]
    start = len(''.join(lines[:index]).encode())
    end = start + len(lines[index].rstrip('\n').encode())
    errors = observed['errors']
    assert errors, observed
    matching = [error for error in errors if error['line'] == index + 1]
    assert matching, errors
    for error in matching:
        assert isinstance(error['message'], str) and error['message'], error
        assert start <= error['start'] < end, error
        assert error['start'] < error['end'] <= len(source.encode()), error
    return observed['root']


def f11_assignment(root, target, left_type, right_type):
    matches = [node for node in f05_walk(root)
               if node['kind'] == 'assign_expr' and node['children']
               and node['children'][0]['token'] == target]
    assert len(matches) == 1, (target, matches)
    node = matches[0]
    assert len(node['children']) == 2, node
    left, right = node['children']
    assert f05_type_meaning(left['type']) == left_type, left
    assert f05_type_meaning(right['type']) == right_type, right
    return node


def f11_reported_within(observed, source, region):
    """Accept any consistent diagnostic range within the implicated construct."""
    assert source.count(region) == 1, (region, source)
    start = len(source[:source.index(region)].encode())
    end = start + len(region.encode())
    raw = source.encode()
    matching = [e for e in observed['errors'] if start <= e['start'] < end]
    assert matching, observed['errors']
    for error in matching:
        assert isinstance(error['message'], str) and error['message'], error
        assert error['start'] < error['end'] <= len(raw), error
        prefix = raw[:error['start']]
        assert error['line'] == prefix.count(b'\n') + 1, error
        assert error['col'] == len(prefix.rsplit(b'\n', 1)[-1]) + 1, error
    return observed['root']
