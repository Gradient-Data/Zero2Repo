# feature: F20
"""Named catalog fields and JSON diagnostics through existing public transports."""
import json
import sys
from pathlib import Path
from _helpers import run_process
from F01_helpers import sql_ok


def catalog_records(connection, sql):
    result = sql_ok(connection, sql)
    names = [column.name for column in result.columns]
    assert len(names) == len(set(names)), names
    return [dict(zip(names, row)) for row in result.rows]


def diagnostic_plan(connection, sql, *, analyze=False):
    rows = catalog_records(connection, 'EXPLAIN (' + ('ANALYZE, ' if analyze else '') + 'FORMAT JSON) ' + sql)
    key = 'analyzed_plan' if analyze else 'physical_plan'
    selected = [row['explain_value'] for row in rows if row['explain_key'] == key]
    assert len(selected) == 1, rows
    document = json.loads(selected[0])
    return document


def diagnostic_nodes(roots, *, analyze=False):
    # No particular tree layout or child ordering is assumed.
    assert isinstance(roots, list), roots
    pending = list(roots)
    nodes = []
    while pending:
        node = pending.pop()
        assert isinstance(node, dict), node
        children = node.get('children', []) if analyze else node.get('children')
        assert isinstance(children, list), node
        if analyze:
            assert 'type' in node and isinstance(node['type'], str), node
            count = node.get('intermediate_rows')
            # JSON numeric spellings such as 7 and 7.0 carry the same integer count.
            assert type(count) in (int, float) and count >= 0 and count % 1 == 0, node
        else:
            assert 'name' in node and isinstance(node['name'], str) and 'extra_info' in node and isinstance(node['extra_info'], dict), node
        nodes.append(node)
        pending.extend(children)
    return nodes


def run_diagnostic_native(scenario):
    result = run_process([sys.executable, str(Path(__file__).resolve()), scenario], timeout=60)
    assert result.returncode == 0, (result.returncode, result.stdout, result.stderr)


if __name__ == '__main__':
    import F20_diagnostics
    getattr(F20_diagnostics, sys.argv[1])()
