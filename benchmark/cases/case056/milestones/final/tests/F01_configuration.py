# feature: F01
from _helpers import project, write_files, write_json
from F01_helpers import (config_cli, config_report, config_expect, config_revelations)

INT = 'def value() -> int: return 1\nreveal_type(value())\n'
STR = 'def value() -> str: return "s"\nreveal_type(value())\n'
VERSION = '''import sys
if sys.version_info >= (3, 12):
    def versioned() -> int: return 1
else:
    def versioned() -> str: return "old"
reveal_type(versioned())
'''
PLATFORM = '''import sys
if sys.platform == "win32":
    def variant_1() -> int: return 1
    selected = variant_1
elif sys.platform == "darwin":
    def variant_2() -> str: return "s"
    selected = variant_2
elif sys.platform == "linux":
    def variant_3() -> bytes: return b"s"
    selected = variant_3
elif sys.platform == "ios":
    def variant_4() -> float: return 1.0
    selected = variant_4
elif sys.platform == "android":
    def variant_5() -> complex: return 1j
    selected = variant_5
else:
    def variant_6() -> bool: return True
    selected = variant_6
reveal_type(selected())
'''


def test_explicit_source_stub_and_directory_selection():
    with project({'configured.py': INT, 'chosen.py': VERSION,
                  'stubs.pyi': 'def value() -> str: ...\nreveal_type(value())\n',
                  'folder/a.py': INT, 'folder/b.pyi': STR}) as root:
        write_json(root / 'velnoraconfig.json', {'include': ['configured.py'], 'pythonVersion': '3.11'})
        config_expect(config_report(root), root, {'configured.py': ['int']}, 1)
        for selection, expected in [('chosen.py', {'chosen.py': ['str']}),
                                    ('stubs.pyi', {'stubs.pyi': ['str']}),
                                    ('folder', {'folder/a.py': ['int'], 'folder/b.pyi': ['str']})]:
            config_expect(config_report(root, selection), root, expected, len(expected))
        # Explicit selections are a list: every operand must contribute, even
        # when source files, stubs and directories are mixed.
        config_expect(config_report(root, 'chosen.py', 'stubs.pyi', 'folder'), root,
                      {'chosen.py': ['str'], 'stubs.pyi': ['str'],
                       'folder/a.py': ['int'], 'folder/b.pyi': ['str']}, 4)
        (root / 'velnoraconfig.json').unlink()
        config_expect(config_report(root / 'folder'), root, {'folder/a.py': ['int'], 'folder/b.pyi': ['str']}, 2)


def test_ancestor_json_priority_and_toml_fallback():
    with project({'top.py': INT, 'middle/near.py': STR, 'middle/deep/local.py': INT,
                  'middle/pyproject.toml': '[tool.velnora]\ninclude=["near.py"]\n',
                  'middle/deep/pyproject.toml': '[project]\nname="irrelevant"\n'}) as root:
        write_json(root / 'velnoraconfig.json', {'include': ['top.py']})
        config_expect(config_report(root / 'middle/deep'), root, {'top.py': ['int']}, 1)
        write_json(root / 'middle/velnoraconfig.json', {'include': ['near.py']})
        config_expect(config_report(root / 'middle/deep'), root, {'middle/near.py': ['str']}, 1)
        (root / 'middle/velnoraconfig.json').unlink()
        (root / 'velnoraconfig.json').unlink()
        config_expect(config_report(root / 'middle/deep'), root, {'middle/near.py': ['str']}, 1)


def test_explicit_configuration_and_failures():
    with project({'auto.py': INT, 'other/chosen.py': STR, 'other/directory.py': INT}) as root:
        write_json(root / 'velnoraconfig.json', {'include': ['auto.py']})
        write_json(root / 'other/custom.json', {'include': ['chosen.py']})
        write_json(root / 'other/velnoraconfig.json', {'include': ['directory.py']})
        config_expect(config_report(root), root, {'auto.py': ['int']}, 1)
        for selected, expected in [('other/custom.json', {'other/chosen.py': ['str']}),
                                   ('other', {'other/directory.py': ['int']})]:
            config_expect(config_report(root, '-p', selected), root, expected, 1)
        write_files(root, {'broken.json': '{ "include": [', 'unreadable.json': '{}'})
        (root / 'unreadable.json').chmod(0)
        try:
            for selected in ['broken.json', 'unreadable.json']:
                result = config_cli(root, '-p', selected)
                assert result.returncode == 3, result
                assert result.stderr.strip(), result
        finally:
            (root / 'unreadable.json').chmod(0o600)


def test_multilevel_inheritance_and_relative_paths():
    with project({'base/selected.py': VERSION + 'from choice import item\nreveal_type(item)\n',
                  'base/libs/choice.pyi': 'item: bytes\n', 'leaf/ignored.py': STR,
                  'leaf/libs/choice.pyi': 'item: str\n'}) as root:
        write_json(root / 'base/base.json', {'include': ['selected.py'], 'extraPaths': ['libs'],
                   'pythonVersion': '3.11', 'defineConstant': {'OLD': True}})
        write_json(root / 'mid/middle.json', {'extends': '../base/base.json', 'pythonVersion': '3.12'})
        write_json(root / 'leaf/velnoraconfig.json', {'extends': '../mid/middle.json'})
        config_expect(config_report(root / 'leaf'), root, {'base/selected.py': ['int', 'bytes']}, 1)
        write_files(root, {'leaf/replaced.py': 'from choice import item\nreveal_type(item)\n'})
        write_json(root / 'leaf/velnoraconfig.json', {'extends': '../mid/middle.json',
                   'include': ['replaced.py'], 'extraPaths': ['libs']})
        config_expect(config_report(root / 'leaf'), root, {'leaf/replaced.py': ['str']}, 1)


def test_wildcards_exclusion_and_excluded_imports():
    files = {name: INT for name in ['literal.py', 'src/a1.py', 'src/a22.py', 'src/deep/a2.py',
                                  'src/deep/no.py', 'flat.py', 'nested/flat.py', 'src/omit.py']}
    files['entry.py'] = 'from src.omit import exported\nreveal_type(exported)\n'
    files['src/omit.py'] = 'exported: bytes = b"x"\n' + INT
    files['types/api.pyi'] = STR
    with project(files) as root:
        write_json(root / 'velnoraconfig.json', {'include': ['literal.py', 'src/**/a?.py',
                   '**/flat.py', 'types', 'entry.py', 'src/omit.py'], 'exclude': ['src/deep/*', 'src/omit.py']})
        config_expect(config_report(root), root, {'literal.py': ['int'], 'src/a1.py': ['int'],
                      'flat.py': ['int'], 'nested/flat.py': ['int'], 'types/api.pyi': ['str'],
                      'entry.py': ['bytes']}, 6)


AUTO_DIRS = ['.hidden', '__pycache__', 'node_modules', 'build/__editable__.demo', 'virtual']


def test_default_exclusion_families():
    with project({**{f'{d}/probe.py': STR for d in AUTO_DIRS}, 'keep.py': INT,
                  'user/probe.py': STR, 'virtual/pyvenv.cfg': '', 'virtual/bin/activate': ''}) as root:
        config_expect(config_report(root), root, {'keep.py': ['int'], 'user/probe.py': ['str']}, 2)
        write_json(root / 'velnoraconfig.json', {'exclude': ['user']})
        config_expect(config_report(root), root, {'keep.py': ['int']}, 1)
        write_json(root / 'velnoraconfig.json', {'include': ['keep.py', *AUTO_DIRS], 'exclude': ['user']})
        config_expect(config_report(root), root, {'keep.py': ['int']}, 1)


def test_disable_defaults_preserves_user_exclusions():
    with project({**{f'{d}/probe.py': STR for d in AUTO_DIRS}, 'keep.py': INT,
                  'user/probe.py': STR, 'virtual/pyvenv.cfg': '', 'virtual/bin/activate': ''}) as root:
        settings = {'exclude': ['user']}
        write_json(root / 'velnoraconfig.json', settings)
        config_expect(config_report(root), root, {'keep.py': ['int']}, 1)
        write_json(root / 'velnoraconfig.json', dict(settings, useDefaultExcludes=False))
        config_expect(config_report(root), root, {'keep.py': ['int'], **{f'{d}/probe.py': ['str'] for d in AUTO_DIRS}}, 6)


def test_first_execution_environment_and_project_fallback():
    source = VERSION + PLATFORM + 'from choice import item\nreveal_type(item)\nx: int = "bad"\n'
    with project({'zone/deep/a.py': source, 'outside.py': source,
                  'envlibs/choice.pyi': 'item: bytes\n', 'projectlibs/choice.pyi': 'item: float\n',
                  'projectlibs/project_only.pyi': 'item: int\n'}) as root:
        write_json(root / 'velnoraconfig.json', {'include': ['zone', 'outside.py'],
                   'pythonVersion': '3.12', 'pythonPlatform': 'Linux', 'extraPaths': ['projectlibs'],
                   'reportAssignmentType': 'warning', 'executionEnvironments': [
                       {'root': 'zone', 'pythonVersion': '3.11', 'pythonPlatform': 'Windows',
                        'extraPaths': ['envlibs'], 'reportAssignmentType': 'information'},
                       {'root': 'zone/deep', 'pythonVersion': '3.12', 'pythonPlatform': 'Darwin'}]})
        report = config_report(root)
        config_expect(report, root, {'zone/deep/a.py': ['str', 'int', 'bytes'], 'outside.py': ['int', 'bytes', 'float']}, 2)
        severities = {(d['file'].endswith('/zone/deep/a.py'), d['severity'])
                      for d in report['generalDiagnostics'] if d.get('rule') == 'reportAssignmentType'}
        assert severities == {(True, 'information'), (False, 'warning')}, report
        write_files(root, {'zone/deep/a.py': source + 'import project_only\n'})
        report = config_report(root, status=1)
        assert any(d.get('rule') == 'reportMissingImports' and d['file'].endswith('/zone/deep/a.py')
                   for d in report['generalDiagnostics']), report


def test_cross_root_imports_keep_own_environment():
    with project({'caller/main.py': 'from library.api import selected\nreveal_type(selected())\n',
                  'library/api.py': VERSION.replace('reveal_type(versioned())\n', '').replace('versioned', 'selected')}) as root:
        write_json(root / 'velnoraconfig.json', {'include': ['caller'], 'extraPaths': ['.'],
                   'executionEnvironments': [{'root': 'caller', 'pythonVersion': '3.11', 'extraPaths': ['.']},
                                            {'root': 'library', 'pythonVersion': '3.12'}]})
        config_expect(config_report(root), root, {'caller/main.py': ['int']}, 1)
        write_json(root / 'velnoraconfig.json', {'include': ['caller'], 'extraPaths': ['.'],
                   'executionEnvironments': [{'root': 'caller', 'pythonVersion': '3.12', 'extraPaths': ['.']},
                                            {'root': 'library', 'pythonVersion': '3.11'}]})
        config_expect(config_report(root), root, {'caller/main.py': ['str']}, 1)


def test_python_version_explicit_inferred_and_fallback():
    import sys
    with project({'main.py': VERSION + 'type Alias = int\n' + VERSION.replace('versioned', 'fallback').replace('(3, 12)', '(3, 14)')}) as root:
        write_json(root / 'velnoraconfig.json', {'include': ['main.py']})
        old = config_report(root, '--pythonversion', '3.11', status=1)
        config_expect(old, root, {'main.py': ['str', 'str']}, 1)
        assert any(d['severity'] == 'error' and d['range']['start']['line'] == 6 for d in old['generalDiagnostics']), old
        config_expect(config_report(root, '--pythonversion', '3.12'), root, {'main.py': ['int', 'str']}, 1)
        config_expect(config_report(root, '--pythonpath', root / 'no-interpreter'), root, {'main.py': ['int', 'int']}, 1)
        inferred = config_report(root, '--pythonpath', sys.executable, status=1 if sys.version_info[:2] < (3, 12) else 0)
        config_expect(inferred, root, {'main.py': ['str' if sys.version_info[:2] < (3, 12) else 'int', 'str' if sys.version_info[:2] < (3, 14) else 'int']}, 1)


def test_all_platform_targets_and_host_default():
    with project({'main.py': PLATFORM}) as root:
        write_json(root / 'velnoraconfig.json', {'include': ['main.py']})
        for platform, expected in [('Windows', 'int'), ('Darwin', 'str'), ('Linux', 'bytes'),
                                   ('iOS', 'float'), ('Android', 'complex')]:
            config_expect(config_report(root, '--pythonplatform', platform), root, {'main.py': [expected]}, 1)
        config_expect(config_report(root), root, {'main.py': ['bytes']}, 1)
        write_json(root / 'velnoraconfig.json', {'include': ['main.py'], 'pythonPlatform': 'All'})
        report = config_report(root)
        types = config_revelations(report, root)['main.py']
        from F04_helpers import expression_type
        assert len(types) == 1 and expression_type(types[0]) == expression_type('int | str | bytes | float | complex | bool'), report


def test_boolean_string_and_qualified_constants():
    source = '''import flags; from flags import ENABLED, MODE
if ENABLED:
    def enabled() -> int: return 1
else:
    def enabled() -> str: return "s"
if MODE == "fast":
    def mode() -> bytes: return b"s"
else:
    def mode() -> float: return 1.0
if flags.QUALIFIED:
    def qualified() -> bool: return True
else:
    def qualified() -> complex: return 1j
if ENABLED:
    import absent_when_enabled
else:
    import absent_when_disabled
reveal_type(enabled())
reveal_type(mode())
reveal_type(qualified())
'''
    with project({'main.py': source, 'flags.pyi': 'QUALIFIED: bool\nENABLED: bool\nMODE: str\n'}) as root:
        for constants, expected, import_line in [({'ENABLED': True, 'MODE': 'fast', 'QUALIFIED': True}, ['int', 'bytes', 'bool'], 14),
                                                  ({'ENABLED': False, 'MODE': 'slow', 'QUALIFIED': False}, ['str', 'float', 'complex'], 16)]:
            write_json(root / 'velnoraconfig.json', {'include': ['main.py'], 'defineConstant': constants})
            report = config_report(root, status=1)
            config_expect(report, root, {'main.py': expected}, 1)
            assert {d['range']['start']['line'] for d in report['generalDiagnostics']
                    if d.get('rule') == 'reportMissingImports'} == {import_line}, report


def test_json_comments_trailing_commas_and_toml():
    with project({'main.py': VERSION, 'ignored.py': STR,
                  'velnoraconfig.json': '// comment\n{ "include": ["main.py",], "pythonVersion": "3.11", }\n'}) as root:
        config_expect(config_report(root), root, {'main.py': ['str']}, 1)
        (root / 'velnoraconfig.json').unlink()
        write_files(root, {'pyproject.toml': '[tool.velnora]\ninclude=["main.py"]\npythonVersion="3.12"\n'})
        config_expect(config_report(root), root, {'main.py': ['int']}, 1)
        for filename, text in [('bad.json', '{ broken'), ('bad.toml', '[tool.velnora\n')]:
            write_files(root, {filename: text})
            result = config_cli(root, '-p', filename)
            assert result.returncode == 3, result
            assert result.stderr.strip(), result
