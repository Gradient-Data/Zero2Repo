# feature: F01
"""CLI observations for project configuration tests, without product semantics."""
from pathlib import Path
import re
from _helpers import run_command
from F00_revelations import revelation

F01_CLI = Path.cwd() / 'packages/velnora/index.js'


def config_cli(root, *args):
    return run_command(['node', str(F01_CLI), '--outputjson', *map(str, args)], cwd=root, timeout=60)


def config_report(root, *args, status=0):
    result = config_cli(root, *args)
    assert result.returncode == status, result
    report = result.json()
    assert isinstance(report['generalDiagnostics'], list), result
    return report


def config_revelations(report, root):
    found = {}
    for diagnostic in report['generalDiagnostics']:
        if diagnostic['severity'] != 'information':
            continue
        match = revelation(diagnostic)
        if match:
            name = str(Path(diagnostic['file']).relative_to(root))
            found.setdefault(name, []).append((diagnostic['range']['start']['line'], match[1]))
    return {name: [value for _, value in sorted(items)] for name, items in found.items()}


def config_expect(report, root, expected, count=None):
    # Import lazily: the expression fixtures themselves use this CLI helper.
    from F04_helpers import expression_type
    actual = config_revelations(report, root)
    normalize = lambda values: {name: [expression_type(t) for t in types]
                                for name, types in values.items()}
    assert normalize(actual) == normalize(expected), report
    if count is not None:
        assert report['summary']['filesAnalyzed'] == count, report

