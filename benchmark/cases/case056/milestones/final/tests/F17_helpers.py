# feature: F17
"""Provision caller-owned default Python packages and read public completeness JSON."""
from contextlib import contextmanager
import os
from _helpers import project, write_files, environment, run_command
from F01_helpers import F01_CLI
from F03_helpers import make_python_environment


@contextmanager
def completeness_environment(packages):
    with project() as root:
        python, site = make_python_environment(root, 'default-python')
        write_files(site, packages)
        env = environment({'PATH': str(python.parent) + os.pathsep + os.environ['PATH'],
                           'PYTHONPATH': None, 'PYTHONHOME': None, 'VIRTUAL_ENV': None})
        yield root, site, env


def completeness_cli(root, env, package, *args, json_output=True):
    return run_command(['node', str(F01_CLI), '--verifytypes', package,
                        *(['--outputjson'] if json_output else []), *map(str, args)],
                       cwd=root, env=env, timeout=90)


def completeness_report(root, env, package, *args, status=0):
    result = completeness_cli(root, env, package, *args)
    assert result.returncode == status, result
    report = result.json()
    assert report['typeCompleteness']['packageName'] == package.split('.')[0], report
    assert report['typeCompleteness']['moduleName'] == package, report
    return report


def completeness_symbols(report, *, exported=True):
    symbols = report['typeCompleteness']['symbols']
    names = [s['name'] for s in symbols]
    assert len(names) == len(set(names)), symbols
    return {s['name']: s for s in symbols if not exported or s['isExported']}


def completeness_classifications(report, expected):
    symbols = completeness_symbols(report, exported=False)
    for name, kind in expected.items():
        symbol = symbols[name]
        assert (symbol['isTypeKnown'], symbol['isTypeAmbiguous']) == {
            'known': (True, False), 'ambiguous': (False, True), 'unknown': (False, False)
        }[kind], symbol
        if kind != 'known':
            assert symbol['diagnostics'], symbol
    return symbols


def completeness_counts(type_completeness):
    """Read only the three exported-count fields stated by the shell."""
    counts = type_completeness['exportedSymbolCounts']
    return {key: counts[key] for key in ('withKnownType', 'withAmbiguousType', 'withUnknownType')}
