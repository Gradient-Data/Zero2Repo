# feature: F03
"""Import resolution and library type information through CLI analysis."""
import os
from _helpers import project, write_files, write_json
from F01_helpers import config_expect
from F02_helpers import diagnostic_at, diagnostic_absent
from F03_helpers import (SITE, VENV, MINIMAL_BUILTINS, import_report, import_types,
                         import_search_paths, import_search_path_entries, make_python_environment)


def test_absolute_search_precedence():
    locations = ['custom/choice.pyi', 'shed/stdlib/choice.pyi', 'choice.pyi',
                 'first/choice.pyi', 'second/choice.pyi', SITE + '/choice.pyi',
                 'shed/stubs/choice/choice.pyi']
    types = ['int', 'str', 'bytes', 'float', 'complex', 'bool', 'object']
    files = {'main.py': 'from choice import value\nreveal_type(value)\n',
             'shed/stdlib/builtins.pyi': MINIMAL_BUILTINS}
    files.update({path: 'value: ' + typ + '\n' for path, typ in zip(locations, types)})
    with project(files) as root:
        settings = {**VENV, 'stubPath': 'custom', 'extraPaths': ['first', 'second'],
                    'typeshedPath': 'shed', 'reportMissingModuleSource': 'none'}
        for path, typ in zip(locations, types):
            import_types(root, settings, [typ])
            (root / path).unlink()


def test_relative_fallback_and_workspace_boundary():
    files = {'outside_f03.py': 'value: complex = 1j\n',
             'work/pkg/__init__.py': '', 'work/pkg/local.py': 'value: str = "s"\n',
             'work/pkg/child/__init__.py': '', 'work/pkg/child/sibling.py': 'value: bytes = b"s"\n',
             'work/pkg/ancestor.py': 'value: float = 1.0\n',
             'work/pkg/child/main.py': 'from ..local import value as relative\nfrom sibling import value as sibling_value\nfrom ancestor import value as ancestor_value\nimport outside_f03\nreveal_type(relative)\nreveal_type(sibling_value)\nreveal_type(ancestor_value)\n'}
    with project(files) as parent:
        root = parent / 'work'
        report = import_types(root, {'include': ['pkg/child/main.py']}, ['str', 'bytes', 'float'],
                              '--pythonpath', root / 'missing-python', status=1, file='pkg/child/main.py')
        diagnostic_at(report, root, 'pkg/child/main.py', 'reportMissingImports', line=3)
        assert len([d for d in report['generalDiagnostics'] if d.get('rule') == 'reportMissingImports']) == 1, report


def test_automatic_src_discovery_control():
    with project({'main.py': 'from discovered import value\nreveal_type(value)\n',
                  'src/discovered.py': 'value: bytes = b"x"\n'}) as root:
        # Omitting the key, rather than setting it true, observes the default.
        write_json(root / 'velnoraconfig.json', {'include': ['main.py']})
        from F01_helpers import config_report
        config_expect(config_report(root), root, {'main.py': ['bytes']})
        report = import_report(root, {'extraPaths': []}, status=1)
        diagnostic_at(report, root, 'main.py', 'reportMissingImports', line=0)
        # A nonempty list also replaces discovery, rather than augmenting src.
        write_files(root, {'manual/marker.pyi': 'value: str\n'})
        report = import_report(root, {'extraPaths': ['manual']}, status=1)
        diagnostic_at(report, root, 'main.py', 'reportMissingImports', line=0)
        import_types(root, {'extraPaths': ['src']}, ['bytes'])
        # A regular package named src does not become a top-level search root.
        write_files(root, {'src/__init__.py': ''})
        write_json(root / 'velnoraconfig.json', {'include': ['main.py']})
        report = config_report(root, status=1)
        diagnostic_at(report, root, 'main.py', 'reportMissingImports', line=0)


def test_pep561_packages_and_partial_fallback():
    files = {'main.py': 'from layered import value\nfrom inline import value as inline_value\nfrom annotated import value as annotated_value\nfrom partial import value as partial_value\nfrom partial.fallback import value as fallback_value\nreveal_type(value)\nreveal_type(inline_value)\nreveal_type(annotated_value)\nreveal_type(partial_value)\nreveal_type(fallback_value)\nwrong: int = inline_value\n',
        SITE + '/layered-stubs/__init__.pyi': 'value: int\n',
        SITE + '/layered/__init__.pyi': 'value: str\n',
        SITE + '/layered/__init__.py': 'value: bytes = b"x"\n',
        SITE + '/inline/__init__.pyi': 'value: bytes\n',
        SITE + '/inline/__init__.py': 'value: int = 1\n',
        SITE + '/annotated/__init__.py': 'value: float = 1.0\n',
        SITE + '/annotated/py.typed': '',
        SITE + '/partial-stubs/__init__.pyi': 'value: complex\n',
        SITE + '/partial-stubs/py.typed': 'partial\n',
        SITE + '/partial/__init__.py': 'value: int = 1\n',
        SITE + '/partial/fallback.py': 'value: str = "x"\n', SITE + '/partial/py.typed': ''}
    with project(files) as root:
        report = import_types(root, {**VENV, 'useLibraryCodeForTypes': False},
                              ['int', 'bytes', 'float', 'complex', 'str'], status=1)
        diagnostic_at(report, root, 'main.py', 'reportAssignmentType', line=10)
        # Removing a typing marker makes annotated implementation exports unknown
        # when source inference is disabled; stubs and partial fallback stay live.
        (root / SITE / 'annotated/py.typed').unlink()
        import_types(root, {**VENV, 'useLibraryCodeForTypes': False},
                     ['int', 'bytes', 'Unknown', 'complex', 'str'], status=1)


def test_adjacent_stub_over_implementation():
    with project({'main.py': 'from adjacent import value\nreveal_type(value)\nwrong: int = value\n',
                  'adjacent.py': 'value: int = 1\n', 'adjacent.pyi': 'value: str\n'}) as root:
        report = import_types(root, {}, ['str'], status=1)
        diagnostic_at(report, root, 'main.py', 'reportAssignmentType', line=2)
        (root / 'adjacent.pyi').unlink()
        import_types(root, {}, ['int'])


def test_bundled_replacement_and_custom_typeshed():
    with project({'main.py': 'from datetime import date\ndef inspect(value: date) -> None:\n    reveal_type(value)\n'}) as root:
        import_types(root, {}, ['date'], '--pythonpath', root / 'no-python')
        write_files(root, {'shed/stdlib/builtins.pyi': MINIMAL_BUILTINS,
            'shed/stdlib/datetime.pyi': 'class Replacement: ...\ndate = Replacement\n'})
        import_types(root, {'typeshedPath': 'shed'}, ['Replacement'], '--pythonpath', root / 'no-python')
        write_files(root, {'custom/datetime.pyi': 'class Custom: ...\ndate = Custom\n'})
        import_types(root, {'typeshedPath': 'shed', 'stubPath': 'custom'}, ['Custom'], '--pythonpath', root / 'no-python')


def test_library_source_inference_control():
    with project({'main.py': 'from inferred import value\nreveal_type(value())\nwrong: str = value()\n',
                  SITE + '/inferred/__init__.py': 'def value(): return len("sample")\n'}) as root:
        report = import_types(root, VENV, ['int'], status=1)
        diagnostic_at(report, root, 'main.py', 'reportAssignmentType', line=2)
        report = import_types(root, {**VENV, 'useLibraryCodeForTypes': False}, ['Unknown'])
        diagnostic_absent(report, root, 'main.py', 'reportAssignmentType')


def test_environment_selection_and_interpreter_free_imports():
    with project({'main.py': 'from environment_choice import value\nreveal_type(value)\n',
                  SITE + '/environment_choice/__init__.pyi': 'value: str\n'}) as root:
        python, site = make_python_environment(root, 'selected')
        write_files(site, {'environment_choice/__init__.pyi': 'value: bytes\n'})
        import_types(root, VENV, ['str'], '--pythonpath', python)
        import_types(root, {}, ['bytes'], '--pythonpath', python)
        import_types(root, {}, ['bytes'], env={'PATH': str(python.parent) + os.pathsep + os.environ['PATH']})
        write_files(root, {'environment_choice.py': 'value: float = 1.0\n'})
        import_types(root, {}, ['float'], '--pythonpath', root / 'no-python')
        write_files(root, {'stubs/environment_choice.pyi': 'value: complex\n'})
        import_types(root, {'stubPath': 'stubs'}, ['complex'], '--pythonpath', root / 'no-python')


def test_editable_paths_without_executing_imports():
    with project({'main.py': 'from editable import value\nreveal_type(value)\nimport hook_only\n',
                  'editable-source/editable/__init__.py': 'value: int = 1\n',
                  'hook-source/hook_only/__init__.py': 'value: str = "s"\n'}) as root:
        sentinel = root / 'executed'
        write_files(root, {SITE + '/editable.pth': str(root / 'editable-source') + '\n',
            SITE + '/hook.pth': 'import hook_loader\n',
            SITE + '/hook_loader.py': 'import sys\nfrom pathlib import Path\nsys.path.insert(0, ' + repr(str(root / 'hook-source')) + ')\nPath(' + repr(str(sentinel)) + ').write_text("hook ran")\n',
            'editable-source/editable/__init__.py': 'from pathlib import Path\nPath(' + repr(str(sentinel)) + ').write_text("application ran")\nvalue: int = 1\n'})
        report = import_types(root, VENV, ['int'], status=1)
        diagnostic_at(report, root, 'main.py', 'reportMissingImports', line=2)
        assert not sentinel.exists(), 'Static import analysis executed package or import-hook code'


def test_glob_components_recursion_and_ascii_order():
    files = {'main.py': 'from chosen import value\nreveal_type(value)\n'}
    # Create in deliberately different order from the promised ASCII order.
    dirs = ['paths/libs/z/src', 'paths/libs/a/src', 'paths/libs/B/src',
            'paths/pkg10/x', 'paths/pkg2/x', 'paths/pkg1/x',
            'paths/tree/site-packages', 'paths/tree/a/b/site-packages']
    files.update({d + '/chosen.pyi': 'value: ' + ('bytes' if '/B/' in d else 'str') + '\n' for d in dirs})
    with project(files) as root:
        settings = {'extraPaths': ['paths/libs/*/src', 'paths/pkg?/x', 'paths/tree/**/site-packages']}
        import_types(root, settings, ['bytes'])
        import_search_paths(root, settings, ['paths/libs/B/src', 'paths/libs/a/src', 'paths/libs/z/src',
            'paths/pkg1/x', 'paths/pkg2/x', 'paths/tree/a/b/site-packages', 'paths/tree/site-packages'])


def test_glob_duplicate_ownership_and_ignored_entries():
    with project({'main.py': 'from chosen import value\nreveal_type(value)\n',
                  'paths/a/chosen.pyi': 'value: int\n', 'paths/b/chosen.pyi': 'value: str\n',
                  'paths/c/chosen.pyi': 'value: bytes\n', 'paths/file': 'not a directory'}) as root:
        settings = {'extraPaths': [' ', '', 'paths/*', 'paths/b', 'paths/a*', 'paths/b',
                                    'paths/c*', 'paths/missing*']}
        import_types(root, settings, ['int'])
        import_search_paths(root, settings, ['paths/a', 'paths/c', 'paths/b'])
        settings = {'extraPaths': ['paths/b', 'paths/*', 'paths/b']}
        import_types(root, settings, ['str'])
        import_search_paths(root, settings, ['paths/b', 'paths/a', 'paths/c'])


def test_symlink_spellings_and_cycle_termination():
    with project({'main.py': 'from chosen import value\nreveal_type(value)\n',
                  'paths/real/pkg/chosen.pyi': 'value: bytes\n'}) as root:
        (root / 'paths/alias1').symlink_to('real', target_is_directory=True)
        (root / 'paths/alias2').symlink_to('real', target_is_directory=True)
        (root / 'paths/real/pkg/loop').symlink_to('..', target_is_directory=True)
        settings = {'extraPaths': ['paths/alias?/*', 'paths/real/**']}
        import_types(root, settings, ['bytes'])
        # Only the two alias spellings are pinned; cycle guard traversal output
        # is incidental, but the bounded CLI call must finish and resolve types.
        entries = import_search_path_entries(root, settings)
        for alias in ('alias1', 'alias2'):
            assert entries.count(str(root / 'paths' / alias / 'pkg')) == 1, entries


def test_package_forms_aliases_wildcards_and_reexports():
    with project({'main.py': 'import regular.sub\nimport regular.sub as alias\nfrom ns import leaf\nfrom exports import *\nfrom public import exported\nreveal_type(regular.sub.value)\nreveal_type(alias.value)\nreveal_type(leaf.value)\nreveal_type(visible)\nreveal_type(exported)\nprint(hidden)\n',
                  'regular/__init__.py': '', 'regular/sub.py': 'value: int = 1\n',
                  'ns/leaf.py': 'value: bytes = b"x"\n',
                  'exports.py': '__all__ = ["visible"]\ndef source() -> str: return "s"\nvisible: str = source()\nhidden: float = 1.0\n',
                  'public/__init__.pyi': 'from .detail import exported as exported\n',
                  'public/detail.pyi': 'exported: complex\n'}) as root:
        report = import_types(root, {}, ['int', 'int', 'bytes', 'str', 'complex'], status=1)
        diagnostic_at(report, root, 'main.py', 'reportUndefinedVariable', line=10)
        diagnostic_absent(report, root, 'main.py', 'reportMissingImports')


def test_distinct_import_diagnostics_and_mode_defaults():
    with project({'main.py': 'import missing_f03\nimport stub_only\nimport untyped_f03\nreveal_type(stub_only.value)\n',
                  SITE + '/stub_only.pyi': 'value: int\n',
                  SITE + '/untyped_f03/__init__.py': 'value = 1\n'}) as root:
        for mode in ('off', 'basic', 'standard', 'strict'):
            report = import_types(root, {**VENV, 'typeCheckingMode': mode}, ['int'], status=0 if mode == 'off' else 1)
            diagnostic_at(report, root, 'main.py', 'reportMissingImports',
                          'warning' if mode == 'off' else 'error', line=0)
            diagnostic_at(report, root, 'main.py', 'reportMissingModuleSource', 'warning', line=1)
            if mode == 'strict':
                diagnostic_at(report, root, 'main.py', 'reportMissingTypeStubs', line=2)
            else:
                diagnostic_absent(report, root, 'main.py', 'reportMissingTypeStubs')
