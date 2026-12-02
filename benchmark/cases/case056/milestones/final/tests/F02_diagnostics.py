# feature: F02
"""Acceptance tests of public CLI diagnostic controls and reporting."""
from pathlib import Path
import re
from _helpers import project, write_files, write_json, source_position, position_offset
from F01_helpers import config_cli, config_report, config_revelations
from F02_helpers import (
    diagnostic_run, diagnostic_at, diagnostic_absent, report_totals,
    STANDARD_FILES, STANDARD_RULES, STRICT_FILES, STRICT_SUPPORT, STRICT_RULES,
    CATEGORY_FILES, human_cli, dependency_sections,
)


def test_independent_located_syntax_and_scope_problems():
    files = {'syntax.py': 'def broken(:\n    pass\n', 'name.py': 'print("😀", unknown_name)\n',
             'local.py': 'def work() -> None:\n    print(value)\n    value = 1\n'}
    with project(files) as root:
        report = diagnostic_run(root)
        diagnostic_at(report, root, 'syntax.py', None, line=0)
        undefined = diagnostic_at(report, root, 'name.py', 'reportUndefinedVariable', line=0)
        unbound = diagnostic_at(report, root, 'local.py', 'reportUnboundVariable', line=1)
        # A valid range on the same line need not locate the problem. Accept
        # any diagnostic span overlapping the affected name, without fixing
        # the implementation's exact highlighting boundaries.
        for diagnostics, name, line, token in [
                (undefined, 'name.py', 0, 'unknown_name'),
                (unbound, 'local.py', 1, 'value')]:
            target = source_position(files[name], token)
            column = target['character']
            assert any((d['range']['start']['line'], d['range']['start']['character'])
                       < (line, column + len(token))
                       and (d['range']['end']['line'], d['range']['end']['character'])
                       > (line, column) for d in diagnostics), report
        assert report['summary']['filesAnalyzed'] == 3, report


def test_checking_modes_and_off_retained_diagnostics():
    files = {name: text for name, (_, text) in CATEGORY_FILES.items()
             if name in ('assignment.py', 'argument.py', 'operator.py', 'override.py', 'annotation.py', 'missing.py')}
    files.update({'name.py': 'print("😀", unknown_name)\n', 'syntax.py': 'def broken(:\n    pass\n',
                  'strict.py': 'def work(value): return value\n'})
    with project(files) as root:
        for mode in (None, 'off', 'basic', 'standard', 'strict'):
            report = diagnostic_run(root, {} if mode is None else {'typeCheckingMode': mode})
            for name in ('assignment.py', 'argument.py', 'operator.py'):
                rule = CATEGORY_FILES[name][0]
                if mode == 'off':
                    diagnostic_absent(report, root, name, rule)
                else:
                    diagnostic_at(report, root, name, rule)
            if mode in ('off', 'basic'):
                diagnostic_absent(report, root, 'override.py', 'reportIncompatibleMethodOverride')
            else:
                diagnostic_at(report, root, 'override.py', 'reportIncompatibleMethodOverride')
            for name, rule in [('name.py', 'reportUndefinedVariable'), ('missing.py', 'reportMissingImports'),
                               ('annotation.py', 'reportInvalidTypeForm')]:
                diagnostic_at(report, root, name, rule, 'warning' if mode == 'off' else 'error')
            diagnostic_at(report, root, 'syntax.py', None)
            if mode == 'strict':
                diagnostic_at(report, root, 'strict.py', 'reportMissingParameterType')
            else:
                diagnostic_absent(report, root, 'strict.py', 'reportMissingParameterType')


def test_standard_additional_categories():
    with project(STANDARD_FILES) as root:
        for mode in ('standard', 'basic'):
            report = diagnostic_run(root, {'typeCheckingMode': mode}, status=1 if mode == 'standard' else 0)
            assert report['summary']['filesAnalyzed'] == len(STANDARD_FILES), report
            for name, rule in STANDARD_RULES.items():
                if mode == 'standard':
                    diagnostic_at(report, root, name, rule)
                else:
                    diagnostic_absent(report, root, name, rule)


def test_strict_additional_categories_and_exemptions():
    with project({**STRICT_FILES, **STRICT_SUPPORT}) as root:
        for mode in ('strict', 'standard'):
            report = diagnostic_run(root, {'typeCheckingMode': mode, 'ignore': ['dynamic.py']}, status=1 if mode == 'strict' else 0)
            for name, rules in STRICT_RULES.items():
                for rule in rules:
                    if mode == 'strict':
                        diagnostic_at(report, root, name, rule)
                    else:
                        diagnostic_absent(report, root, name, rule)
            if mode == 'strict':
                lambda_diagnostics = diagnostic_at(report, root, 'unknown.py', 'reportUnknownLambdaType', line=9)
                for column in (20, 27):
                    assert any(d['range']['start']['character'] <= column < d['range']['end']['character']
                               for d in lambda_diagnostics), report
            diagnostic_absent(report, root, 'unused.py', 'reportUnusedVariable', line=5)
            for line in (3, 5):
                diagnostic_absent(report, root, 'annotation.py', 'reportMissingParameterType', line=line)


def test_independent_category_severity_mappings():
    files = {name: text for name, (_, text) in CATEGORY_FILES.items()}
    files.update({'stubonly.pyi': 'value: int\n', 'venvs/test/lib/python3.13/site-packages/untyped_f02/__init__.py': 'value = 1\n',
                  'syntax.py': 'def broken(:\n    pass\n'})
    # Four rotations cover every promised severity for every category, with
    # different categories at different severities in each live analysis.
    severities = ('error', 'warning', 'information', 'none')
    with project(files) as root:
        for rotation in range(4):
            levels = {rule: severities[(i + rotation) % 4]
                      for i, (rule, _) in enumerate(CATEGORY_FILES.values())}
            report = diagnostic_run(root, {'typeCheckingMode': 'off', 'venvPath': 'venvs', 'venv': 'test', **levels})
            assert report['summary']['filesAnalyzed'] == len(CATEGORY_FILES) + 1, report
            diagnostic_at(report, root, 'syntax.py', None)
            for name, (rule, _) in CATEGORY_FILES.items():
                if levels[rule] == 'none':
                    diagnostic_absent(report, root, name, rule)
                else:
                    diagnostic_at(report, root, name, rule, levels[rule])


def test_project_and_environment_severity_precedence():
    violation = 'value: int = "bad"\nprint(missing_name)\n'
    with project({'main.py': violation, 'env/main.py': violation, 'syntax.py': 'def broken(:\n    pass\n'}) as root:
        report = diagnostic_run(root, {'include': ['.'], 'typeCheckingMode': 'strict',
            'reportAssignmentType': 'warning', 'reportUndefinedVariable': 'none',
            'executionEnvironments': [{'root': 'env', 'reportAssignmentType': 'information',
                                      'reportUndefinedVariable': 'error'}]})
        diagnostic_at(report, root, 'main.py', 'reportAssignmentType', 'warning')
        diagnostic_absent(report, root, 'main.py', 'reportUndefinedVariable')
        diagnostic_at(report, root, 'env/main.py', 'reportAssignmentType', 'information')
        diagnostic_at(report, root, 'env/main.py', 'reportUndefinedVariable')
        diagnostic_at(report, root, 'syntax.py', None)
        # Explicit project suppression beats even strict defaults.
        report = diagnostic_run(root, {'include': ['.'], 'typeCheckingMode': 'strict',
                                      'reportAssignmentType': 'none'})
        for name in ('main.py', 'env/main.py'):
            diagnostic_absent(report, root, name, 'reportAssignmentType')
            diagnostic_at(report, root, name, 'reportUndefinedVariable')


def test_file_basic_and_standard_reset_project_overrides():
    content = 'value: int = "bad"\ndef work(value): return value\n'
    with project({'inherit.py': content, 'basic.py': '# velnora: basic\n' + content,
                  'standard.py': '# velnora: standard\n' + content,
                  'individual.py': '# velnora: basic, reportAssignmentType=information\n' + content,
                  'overrides.py': '# velnora: standard\n' + STANDARD_FILES['method.py']}) as root:
        report = diagnostic_run(root, {'typeCheckingMode': 'strict', 'reportAssignmentType': 'none',
                                      'reportIncompatibleMethodOverride': 'none'})
        diagnostic_absent(report, root, 'inherit.py', 'reportAssignmentType')
        diagnostic_at(report, root, 'inherit.py', 'reportMissingParameterType')
        for name in ('basic.py', 'standard.py'):
            diagnostic_at(report, root, name, 'reportAssignmentType')
            diagnostic_absent(report, root, name, 'reportMissingParameterType')
        diagnostic_at(report, root, 'individual.py', 'reportAssignmentType', 'information')
        diagnostic_at(report, root, 'overrides.py', 'reportIncompatibleMethodOverride')


def test_strict_overlays_and_individual_file_controls():
    content = 'import stubonly\ndef work(value): return value\ngood = 1  # velnora: ignore\n'
    with project({'plain.py': content, 'file.py': '# velnora: strict\n' + content,
                  'path.py': content, 'last.py': '# velnora: strict, reportMissingParameterType=none, reportMissingModuleSource=error\n' + content,
                  'stubonly.pyi': 'value: int\n'}) as root:
        for missing in ('none', 'information', 'warning', 'error'):
            report = diagnostic_run(root, {'typeCheckingMode': 'off', 'strict': ['path.py'],
                'reportMissingModuleSource': missing, 'reportMissingParameterType': 'warning',
                'reportUndefinedVariable': 'error', 'reportUnnecessaryTypeIgnoreComment': 'warning'})
            diagnostic_at(report, root, 'plain.py', 'reportMissingParameterType', 'warning')
            for name in ('file.py', 'path.py'):
                diagnostic_at(report, root, name, 'reportMissingParameterType')
            diagnostic_absent(report, root, 'last.py', 'reportMissingParameterType')
            for name in ('plain.py', 'file.py', 'path.py'):
                if missing == 'none':
                    diagnostic_absent(report, root, name, 'reportMissingModuleSource')
                else:
                    diagnostic_at(report, root, name, 'reportMissingModuleSource', missing)
            diagnostic_at(report, root, 'last.py', 'reportMissingModuleSource')
            for name in ('plain.py', 'file.py', 'path.py', 'last.py'):
                diagnostic_at(report, root, name, 'reportUnnecessaryTypeIgnoreComment', 'warning')


def test_line_suppression_scope_and_type_ignore_switch():
    content = 'value: int = "bad"; print(missing_name)'
    files = {name: content + suffix + '\n' + content + '\n' for name, suffix in [
        ('live.py', ''), ('all.py', '  # velnora: ignore'),
        ('category.py', '  # velnora: ignore[reportAssignmentType]'),
        ('type.py', '  # type: ignore')]}
    with project(files) as root:
        for enabled in (None, True, False):
            settings = {} if enabled is None else {'enableTypeIgnoreComments': enabled}
            report = diagnostic_run(root, settings)
            for rule in ('reportAssignmentType', 'reportUndefinedVariable'):
                diagnostic_at(report, root, 'live.py', rule, line=0)
                for name in files:
                    diagnostic_at(report, root, name, rule, line=1)
                diagnostic_absent(report, root, 'all.py', rule, line=0)
                if enabled is not False:
                    diagnostic_absent(report, root, 'type.py', rule, line=0)
                else:
                    diagnostic_at(report, root, 'type.py', rule, line=0)
            diagnostic_absent(report, root, 'category.py', 'reportAssignmentType', line=0)
            diagnostic_at(report, root, 'category.py', 'reportUndefinedVariable', line=0)


def test_unnecessary_suppression_and_ignored_type_information():
    files = {'suppression.py': 'good = 1  # velnora: ignore\nother = 2  # type: ignore\nvalue: int = "bad"  # velnora: ignore[reportAssignmentType]\n',
             'ignored.py': 'def exported() -> str: return "ok"\nvalue: int = "bad"\n',
             'main.py': 'from ignored import exported\nreveal_type(exported())\nvalue: int = exported()\n'}
    with project(files) as root:
        baseline = diagnostic_run(root)
        diagnostic_at(baseline, root, 'ignored.py', 'reportAssignmentType')
        diagnostic_absent(baseline, root, 'suppression.py', 'reportUnnecessaryTypeIgnoreComment')
        report = diagnostic_run(root, {'ignore': ['ignored.py'], 'reportUnnecessaryTypeIgnoreComment': 'warning'})
        for line in (0, 1):
            diagnostic_at(report, root, 'suppression.py', 'reportUnnecessaryTypeIgnoreComment', 'warning', line=line)
        diagnostic_absent(report, root, 'suppression.py', 'reportUnnecessaryTypeIgnoreComment', line=2)
        assert not [d for d in report['generalDiagnostics'] if Path(d['file']) == root / 'ignored.py'], report
        assert config_revelations(report, root) == {'main.py': ['str']}, report
        diagnostic_at(report, root, 'main.py', 'reportAssignmentType')
        assert report['summary']['filesAnalyzed'] == 3, report


def test_analysis_totals_and_warning_exit_policy():
    with project({'main.py': 'value: int = "bad"\n', 'other.py': 'value = 1\n'}) as root:
        clean = diagnostic_run(root, {'reportAssignmentType': 'none'}, status=0)
        report_totals(clean, 2, 0, 0, 0)
        warning = diagnostic_run(root, {'reportAssignmentType': 'warning'}, status=0)
        report_totals(warning, 2, 0, 1, 0)
        warning_failure = config_report(root, '--warnings', status=1)
        report_totals(warning_failure, 2, 0, 1, 0)
        error = diagnostic_run(root, {'reportAssignmentType': 'error'})
        report_totals(error, 2, 1, 0, 0)


def test_minimum_severity_filtering():
    with project({'error.py': 'value: int = "bad"\n', 'warning.py': 'print(missing_name)\n',
                  'information.py': 'def work() -> int: return "bad"\n'}) as root:
        report = diagnostic_run(root, {'reportUndefinedVariable': 'warning', 'reportReturnType': 'information'})
        report_totals(report, 3, 1, 1, 1)
        diagnostic_at(report, root, 'error.py', 'reportAssignmentType')
        diagnostic_at(report, root, 'warning.py', 'reportUndefinedVariable', 'warning')
        diagnostic_at(report, root, 'information.py', 'reportReturnType', 'information')
        report = config_report(root, '--level', 'warning', status=1)
        assert [report['summary'][k] for k in ('filesAnalyzed', 'errorCount', 'warningCount', 'informationCount')] == [3, 1, 1, 1], report
        assert sorted(d['severity'] for d in report['generalDiagnostics']) == ['error', 'warning'], report
        diagnostic_at(report, root, 'error.py', 'reportAssignmentType')
        diagnostic_at(report, root, 'warning.py', 'reportUndefinedVariable', 'warning')
        report = config_report(root, '--level', 'error', status=1)
        assert [report['summary'][k] for k in ('filesAnalyzed', 'errorCount', 'warningCount', 'informationCount')] == [3, 1, 1, 1], report
        assert [d['severity'] for d in report['generalDiagnostics']] == ['error'], report
        diagnostic_at(report, root, 'error.py', 'reportAssignmentType')


def test_human_json_reports_and_failure_classes():
    with project({'main.py': 'value: int = "bad"\n', 'warning.py': 'print(missing_name)\n',
                  'information.py': 'def work() -> int: return "bad"\n', 'bad.json': '{ malformed'}) as root:
        report = diagnostic_run(root, {'reportUndefinedVariable': 'warning', 'reportReturnType': 'information'})
        diagnostic_at(report, root, 'main.py', 'reportAssignmentType', line=0)
        result = human_cli(root)
        assert result.returncode == 1, result
        # Human shell: absolute file headings, indented location/severity/message
        # rows, trailing rule marker, and labeled summary; prose is free.
        heading = None
        rows = []
        for line in result.stdout.splitlines():
            if line in {str(root / name) for name in ('main.py', 'warning.py', 'information.py')}:
                heading = line
            match = re.fullmatch(r'  (.+):(\d+):(\d+) - (error|warning|information): (.+)', line)
            if match:
                path, row, column, severity, message = match.groups()
                assert path == heading, result
                position = {'line': int(row) - 1, 'character': int(column) - 1}
                position_offset(Path(path).read_text(), position)
                rows.append([Path(path).name, position, severity, message])
            elif line.startswith('  ') and rows:
                rows[-1][3] += '\n' + line.strip()
        assert len(rows) == 3, result
        for name, severity, rule in [('main.py', 'error', 'reportAssignmentType'),
                                     ('warning.py', 'warning', 'reportUndefinedVariable'),
                                     ('information.py', 'information', 'reportReturnType')]:
            diagnostic_at(report, root, name, rule, severity)
            matches = [item for item in rows if item[0] == name and item[2] == severity]
            assert len(matches) == 1, result
            _, position, _, message = matches[0]
            assert position['line'] == 0, result
            assert message.endswith('(' + rule + ')') and message[:-(len(rule) + 2)].strip(), result
        assert re.search(r'^1 error, 1 warning, 1 information$', result.stdout, re.M), result
        for args, status in [(('--not-a-real-option',), 4), (('-p', 'bad.json'), 3)]:
            failure = config_cli(root, *args)
            assert failure.returncode == status, failure
            assert failure.stderr.strip(), failure


def test_dependency_edges_and_verbose_search_locations():
    with project({'main.py': 'import middle\nvalue = middle.value\n',
                  'middle.py': 'import leaf\nvalue = leaf.value\n', 'leaf.py': 'value = 7\n',
                  'isolated.py': 'value = 9\n', 'extra/remote.pyi': 'value: str\n'}) as root:
        write_json(root / 'velnoraconfig.json', {'include': ['*.py'], 'extraPaths': ['extra']})
        result = human_cli(root, '--dependencies', '--verbose')
        assert result.returncode == 0, result
        sections = dependency_sections(result.stdout)
        for module in ('main.py', 'middle.py', 'leaf.py', 'isolated.py'):
            assert module in sections, result
        local = {root / name for name in ('main.py', 'middle.py', 'leaf.py', 'isolated.py')}
        expected = {'main.py': {root / 'middle.py'}, 'middle.py': {root / 'leaf.py'},
                    'leaf.py': set(), 'isolated.py': set()}
        for module, imports in expected.items():
            assert set(sections[module]['Imports']) & local == imports, result
            inverse = {root / name for name, targets in expected.items() if root / module in targets}
            assert set(sections[module]['Imported by']) & local == inverse, result
        search_blocks = re.findall(r'^  Search paths:\n((?:    .+\n)+)', result.stdout, re.M)
        assert search_blocks, result
        paths = {line.strip() for block in search_blocks for line in block.splitlines()}
        assert str(root) in paths and str(root / 'extra') in paths, result
