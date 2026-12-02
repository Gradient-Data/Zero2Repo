# feature: F03
"""Import fixtures and observations through the public CLI."""
import sys
from pathlib import Path
from _helpers import write_files, write_json, run_command
from F01_helpers import F01_CLI, config_report, config_expect
from F02_helpers import human_cli

SITE = 'venvs/test/lib/python3.13/site-packages'
VENV = {'venvPath': 'venvs', 'venv': 'test'}
MINIMAL_BUILTINS = '\n'.join('class ' + name + '(object): ...' for name in
    ('type', 'int', 'str', 'bytes', 'float', 'complex', 'bool', 'tuple', 'list', 'dict', 'set'))
MINIMAL_BUILTINS = 'class object: ...\n' + MINIMAL_BUILTINS + '\n'


def import_report(root, settings=None, *args, status=0, env=None):
    write_json(root / 'velnoraconfig.json', {'include': ['main.py'], 'pythonVersion': '3.13',
        'extraPaths': [], **(settings or {})})
    if env is None:
        return config_report(root, *args, status=status)
    result = run_command(['node', str(F01_CLI), '--outputjson', *map(str, args)], cwd=root, env=env, timeout=60)
    assert result.returncode == status, result
    return result.json()


def import_types(root, settings, expected, *args, status=0, env=None, file='main.py'):
    report = import_report(root, settings, *args, status=status, env=env)
    config_expect(report, root, {file: expected})
    return report


def import_search_path_entries(root, settings):
    # Search paths is a labeled block of four-space-indented absolute paths.
    # Filter only to the caller's fixture subtree, leaving bundled paths free.
    import_report(root, settings)
    result = human_cli(root, '--verbose')
    assert result.returncode == 0, result
    blocks = []
    active = False
    for line in result.stdout.splitlines():
        if line == '  Search paths:':
            blocks.append([])
            active = True
        elif active and line.startswith('    '):
            value = line[4:]
            if value.startswith(str(root / 'paths') + '/') or value == str(root / 'paths'):
                blocks[-1].append(value)
        else:
            active = False
    assert len(blocks) == 1, result
    return blocks[0]


def import_search_paths(root, settings, expected):
    entries = import_search_path_entries(root, settings)
    assert entries == [str(root / name) for name in expected], entries


def make_python_environment(root, name):
    target = root / name
    result = run_command([sys.executable, '-m', 'venv', '--without-pip', str(target)], timeout=60)
    assert result.returncode == 0, result
    python = target / 'bin/python'
    result = run_command([str(python), '-c', 'import sysconfig; print(sysconfig.get_path("purelib"))'])
    assert result.returncode == 0, result
    site = Path(result.stdout.strip())
    assert site.is_dir(), result
    return python, site
