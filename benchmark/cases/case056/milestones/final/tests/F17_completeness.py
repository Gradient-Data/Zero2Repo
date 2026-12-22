# feature: F17
from pathlib import Path
import pytest
from _helpers import write_files, write_json, position_offset, source_position
from F03_helpers import make_python_environment
from F17_helpers import (completeness_environment, completeness_cli, completeness_report,
                         completeness_symbols, completeness_classifications, completeness_counts)


def test_default_environment_discovery_and_rejection():
    with completeness_environment({'discover/py.typed': '',
            'discover/__init__.py': 'installed: int = 1\n',
            'unmarked/__init__.py': 'value: int = 1\n'}) as (root, site, env):
        selected, selected_site = make_python_environment(root, 'selected-python')
        write_files(selected_site, {'discover/py.typed': '', 'discover/__init__.py': 'def wrong(x): ...\n'})
        write_files(root, {'alternate/discover/py.typed': '',
                           'alternate/discover/__init__.py': 'def wrong(x): ...\n'})
        write_json(root / 'velnoraconfig.json', {'extraPaths': ['alternate'],
            'exclude': ['**'], 'typeCheckingMode': 'off'})
        for args in [(), ('--pythonpath', str(selected))]:
            report = completeness_report(root, env, 'discover', *args)
            t = report['typeCompleteness']
            assert Path(t['packageRootDirectory']) == site / 'discover'
            assert Path(t['moduleRootDirectory']) == site / 'discover'
            assert Path(t['pyTypedPath']) == site / 'discover/py.typed'
            assert {m['name'] for m in t['modules']} == {'discover'}
            assert set(completeness_symbols(report)) == {'discover.installed'}
            completeness_classifications(report, {'discover.installed': 'known'})
        for package in ['missing_f17_package', 'unmarked']:
            report = completeness_report(root, env, package, status=1)
            assert report['generalDiagnostics'], report
            assert report['typeCompleteness']['completenessScore'] == 0


def test_public_surface_and_reexport_routes():
    files = {'surface/py.typed': '', 'surface/__init__.py': '''import depplain
import depalias as depalias
from depplain import plain
from depalias import repeated as repeated
from . import relative
from . import implicit
from .implicit import hidden
from depwild import *
from deplisted import listed
__all__ = ['listed', '_secret', 'depalias', 'repeated', 'relative', 'implicit', 'wild', '__special__', 'outer']
_secret: int = 1
__special__: int = 2
def outer(x: int) -> int:
    local: Missing
    def nested(y): return y
    return x
''', 'surface/relative.py': 'value: int = 1\n',
        'surface/implicit.py': 'hidden: int = 1\n',
        'surface/_hidden.py': 'bad: Missing\n',
        'surface/_private/__init__.py': '', 'surface/_private/child.py': 'bad: Missing\n'}
    for package, symbol in [('depplain', 'plain'), ('depalias', 'repeated'),
                            ('depwild', 'wild'), ('deplisted', 'listed')]:
        files[package + '/py.typed'] = ''
        files[package + '/__init__.py'] = symbol + ': int = 1\n'
    with completeness_environment(files) as (root, site, env):
        report = completeness_report(root, env, 'surface')
        assert {m['name'] for m in report['typeCompleteness']['modules']} == {
            'surface', 'surface.relative', 'surface.implicit'}
        symbols = completeness_symbols(report)
        assert set(symbols) == {'surface.depalias', 'surface.repeated', 'surface.relative',
            'surface.implicit', 'surface.wild', 'surface.listed', 'surface.__special__',
            'surface.outer', 'surface.relative.value', 'surface.implicit.hidden'}
        assert all(s['isTypeKnown'] for s in symbols.values()), symbols
        # Without an export list, the other public re-export routes must still
        # work. Listing those names above cannot be their only evidence.
        initializer = site / 'surface/__init__.py'
        initializer.write_text(''.join(line for line in files['surface/__init__.py'].splitlines(keepends=True)
                                       if not line.startswith('__all__ =')))
        implicit_report = completeness_report(root, env, 'surface')
        implicit_symbols = completeness_symbols(implicit_report)
        assert set(implicit_symbols) == set(symbols) - {'surface.listed'}, implicit_report
        assert all(s['isTypeKnown'] for s in implicit_symbols.values()), implicit_report


def test_known_partial_unknown_and_visible_overrides():
    source = '''from typing import TypeAlias
value: int = 1
unknown: Missing
partial: list
Alias: TypeAlias = list[int]
BadAlias: TypeAlias = list
def good(x: int) -> str: return str(x)
def missing_input(x) -> int: return 1
def missing_result(x: int): return x
def partial_func(x: list) -> None: pass
class Good:
    field: int
    def method(self, x: int) -> int: return x
class Bad:
    def method(self, x): return x
class Raw(dict): pass
class Specialized(dict[str, int]): pass
class _Base:
    def method(self, x): return x
class NotOverridden(_Base): pass
class Override(_Base):
    def method(self, x: int) -> int: return x
class _TypedBase:
    height: float
class AmbiguousOverride(_TypedBase):
    height = 1
'''
    with completeness_environment({'classify/py.typed': '', 'classify/__init__.py': source}) as (root, site, env):
        report = completeness_report(root, env, 'classify', status=1)
        kinds = {'value': 'known', 'unknown': 'unknown', 'partial': 'unknown',
            'Alias': 'known', 'BadAlias': 'unknown', 'good': 'known',
            'missing_input': 'unknown', 'missing_result': 'unknown', 'partial_func': 'unknown',
            'Good': 'known', 'Good.field': 'known', 'Good.method': 'known',
            'Bad': 'unknown', 'Bad.method': 'unknown', 'Raw': 'unknown',
            'Specialized': 'known', 'Override.method': 'known',
            'AmbiguousOverride.height': 'ambiguous'}
        symbols = completeness_symbols(report, exported=False)
        # Class errors can be attached to their deficient visible members.
        for name, kind in kinds.items():
            if name == 'Bad':
                assert not symbols['classify.Bad']['isTypeKnown']
            else:
                completeness_classifications(report, {'classify.' + name: kind})
        assert not symbols['classify.NotOverridden']['isTypeKnown'], symbols['classify.NotOverridden']
        assert any(d['severity'] == 'error' and d['message'].strip()
                   for name, symbol in symbols.items()
                   if name in {'classify.NotOverridden', 'classify._Base'}
                   or name.startswith(('classify.NotOverridden.', 'classify._Base.'))
                   for d in symbol['diagnostics']), report
        for name in ['missing_input', 'missing_result', 'partial_func', 'Bad.method']:
            diagnostics = symbols['classify.' + name]['diagnostics']
            assert diagnostics
            assert all(Path(d['file']) == site / 'classify/__init__.py' for d in diagnostics)
            marker = 'class Bad:\n    def method' if name == 'Bad.method' else 'def ' + name + '('
            line = source[:source.index(marker)].count('\n') + (1 if name == 'Bad.method' else 0)
            assert all(d['range']['start']['line'] == line for d in diagnostics), diagnostics


def test_obvious_types_and_metadata_exemptions():
    module_metadata = ['__all__', '__author__', '__copyright__', '__email__', '__license__', '__title__', '__uri__', '__version__']
    class_metadata = ['__class__', '__dict__', '__doc__', '__module__', '__qualname__', '__slots__', '__all__', '__weakref__']
    source = '''from enum import Enum
number = 1
word = 'ok'
flag = True
value: int = 1
copied = value
mutable = [1]
''' + ''.join(name + ' = []\n' for name in module_metadata) + '''class Thing:
''' + ''.join('    ' + name + ' = []\n' for name in class_metadata) + '''    value: int
    def __init__(self, value: int): self.value = value
    def read(self) -> int: return self.value
    @classmethod
    def make(cls) -> int: return 1
class Color(Enum):
    RED = 1
'''
    with completeness_environment({'obvious/py.typed': '', 'obvious/__init__.py': source}) as (root, site, env):
        report = completeness_report(root, env, 'obvious', status=1)
        known = ['number', 'word', 'flag', 'value', 'copied', 'Thing', 'Thing.value',
                 'Thing.__init__', 'Thing.read', 'Thing.make', 'Color', 'Color.RED']
        completeness_classifications(report, {'obvious.' + name: 'known' for name in known})
        completeness_classifications(report, {'obvious.mutable': 'ambiguous'})
        symbols = completeness_symbols(report)
        assert set(symbols) == {'obvious.' + name for name in known + ['mutable']}
        # Each metadata assignment is deliberately a collection that would be ambiguous
        # as an ordinary variable; the owning module/class must still be complete.
        assert completeness_counts(report['typeCompleteness']) == {
            'withKnownType': len(known), 'withAmbiguousType': 1, 'withUnknownType': 0}


def test_exported_symbol_score_and_success_threshold():
    files = {'scores/py.typed': '', 'scores/__init__.py': '''a: int = 1
b = [1]
def bad(x): return x
class Box:
    value: int
    def read(self) -> int: return self.value
''', 'empty/py.typed': '', 'empty/__init__.py': '_private: int = 1\n',
        'complete/py.typed': '', 'complete/__init__.py': 'a: int = 1\nb: list[int] = [1]\n'}
    with completeness_environment(files) as (root, site, env):
        report = completeness_report(root, env, 'scores', status=1)
        expected = {'scores.a': 'known', 'scores.b': 'ambiguous', 'scores.bad': 'unknown',
                    'scores.Box': 'known', 'scores.Box.value': 'known', 'scores.Box.read': 'known'}
        assert set(completeness_symbols(report)) == set(expected)
        completeness_classifications(report, expected)
        t = report['typeCompleteness']
        assert completeness_counts(t) == {'withKnownType': 4, 'withAmbiguousType': 1, 'withUnknownType': 1}
        assert t['completenessScore'] == pytest.approx(4 / 6)
        empty = completeness_report(root, env, 'empty', status=1)['typeCompleteness']
        assert completeness_counts(empty) == dict.fromkeys(completeness_counts(t), 0)
        assert empty['completenessScore'] == 0
        full = completeness_report(root, env, 'complete')['typeCompleteness']
        assert completeness_counts(full) == {'withKnownType': 2, 'withAmbiguousType': 0, 'withUnknownType': 0}
        assert full['completenessScore'] == 1


def test_documentation_defaults_and_expanded_report():
    source = '''def undocumented(x: int = ...) -> int: ...
def missing_doc_only(x: int = 3) -> int: ...
def missing_default_only(x: int = ...) -> int:
    """Has documentation."""
    ...
def documented(x: int = 3) -> int:
    """Has documentation."""
    ...
class Bare: ...
class Documented:
    """Has documentation."""
'''
    with completeness_environment({'docreport/py.typed': '', 'docreport/__init__.pyi': source}) as (root, site, env):
        report = completeness_report(root, env, 'docreport')
        t = report['typeCompleteness']
        assert (t['missingFunctionDocStringCount'], t['missingClassDocStringCount'], t['missingDefaultParamCount']) == (2, 1, 2)
        assert t['completenessScore'] == 1
        symbols = completeness_symbols(report)
        assert set(symbols) == {'docreport.' + n for n in ['undocumented', 'missing_doc_only', 'missing_default_only', 'documented', 'Bare', 'Documented']}
        assert all(s['isTypeKnown'] for s in symbols.values())
        for name in ['undocumented', 'missing_doc_only', 'missing_default_only', 'Bare']:
            diagnostics = symbols['docreport.' + name]['diagnostics']
            assert diagnostics
            marker = ('class ' if name == 'Bare' else 'def ') + name
            point = source_position(source, marker, offset=len('class ' if name == 'Bare' else 'def '))
            target = position_offset(source, point)
            for diagnostic in diagnostics:
                assert diagnostic['severity'] in {'error', 'warning', 'information'}, diagnostic
                assert isinstance(diagnostic['message'], str) and diagnostic['message'].strip(), diagnostic
                assert Path(diagnostic['file']) == site / 'docreport/__init__.pyi', diagnostic
                span = diagnostic['range']
                start = position_offset(source, span['start'])
                end = position_offset(source, span['end'])
                assert start <= target < end, diagnostic
        for name in ['documented', 'Documented']:
            assert symbols['docreport.' + name]['diagnostics'] == []
        result = completeness_cli(root, env, 'docreport', '--verbose', json_output=False)
        assert result.returncode == 0, result
        lines = result.stdout.splitlines()
        assert 'Exported symbols: 6' in lines
        assert 'Other referenced symbols: 0' in lines
        assert 'Symbols used in public interface:' in lines
        assert '  Functions without docstring: 2' in lines
        assert '  Functions without default param: 2' in lines
        assert '  Classes without docstring: 1' in lines
        assert 'Type completeness score: 100%' in lines
        for name in symbols:
            assert '   ' + name in lines

        repairs = [
            ('missing_doc_only', 'def missing_doc_only(x: int = 3) -> int: ...',
             'def missing_doc_only(x: int = 3) -> int:\n    """Has documentation."""\n    ...', (1, 1, 2)),
            ('missing_default_only', 'def missing_default_only(x: int = ...)',
             'def missing_default_only(x: int = 3)', (2, 1, 1)),
            ('Bare', 'class Bare: ...', 'class Bare:\n    """Has documentation."""', (2, 0, 2)),
            ('undocumented', 'def undocumented(x: int = ...) -> int: ...',
             'def undocumented(x: int = 3) -> int:\n    """Has documentation."""\n    ...', (1, 1, 1)),
        ]
        deficient = {'undocumented', 'missing_doc_only', 'missing_default_only', 'Bare'}
        for repaired_name, before, after, counts in repairs:
            (site / 'docreport/__init__.pyi').write_text(source.replace(before, after))
            repaired = completeness_report(root, env, 'docreport')
            details = repaired['typeCompleteness']
            assert (details['missingFunctionDocStringCount'], details['missingClassDocStringCount'],
                    details['missingDefaultParamCount']) == counts, repaired
            assert details['completenessScore'] == 1, repaired
            repaired_symbols = completeness_symbols(repaired)
            assert set(repaired_symbols) == set(symbols), repaired
            assert all(symbol['isTypeKnown'] for symbol in repaired_symbols.values()), repaired
            for name in symbols:
                remains = name.removeprefix('docreport.') in deficient - {repaired_name}
                assert bool(repaired_symbols[name]['diagnostics']) == remains, repaired


def test_external_ignore_preserves_local_deficiencies():
    files = {'depbroken/py.typed': '', 'depbroken/__init__.py': 'class Remote:\n    def call(self, x): return x\n',
        'external/py.typed': '', 'external/__init__.py': 'from depbroken import Remote as Remote\n'}
    with completeness_environment(files) as (root, site, env):
        def expected_external(report, *, known, local):
            exported = completeness_symbols(report)
            expected = {'external.Remote': 'known' if known else 'unknown'}
            if local:
                expected['external.own'] = 'unknown'
            if 'external.Remote.call' in exported:
                expected['external.Remote.call'] = 'known' if known else 'unknown'
            assert set(exported) == set(expected), report
            completeness_classifications(report, expected)
            assert report['typeCompleteness']['completenessScore'] == pytest.approx(
                sum(kind == 'known' for kind in expected.values()) / len(expected)), report
        for local in [False, True]:
            write_files(site, {'external/__init__.py': 'from depbroken import Remote as Remote\n' +
                              ('def own(x): return x\n' if local else '')})
            normal = completeness_report(root, env, 'external', status=1)
            ignored = completeness_report(root, env, 'external', '--ignoreexternal', status=1 if local else 0)
            assert normal['typeCompleteness']['ignoreUnknownTypesFromImports'] is False
            assert ignored['typeCompleteness']['ignoreUnknownTypesFromImports'] is True
            assert not completeness_symbols(normal)['external.Remote']['isTypeKnown']
            related = [symbol for name, symbol in completeness_symbols(normal, exported=False).items()
                       if name in {'external.Remote', 'depbroken.Remote'}
                       or name.startswith(('external.Remote.', 'depbroken.Remote.'))]
            origin = site / 'depbroken/__init__.py'
            source = files['depbroken/__init__.py']
            def origin_deficiency(diagnostic):
                if diagnostic['severity'] != 'error' or not diagnostic['message'].strip():
                    return False
                if not diagnostic.get('file'):
                    return True  # Association with the selected class/member is itself a carrier.
                if Path(diagnostic['file']) != origin:
                    return False
                span = diagnostic['range']
                start = position_offset(source, span['start'])
                end = position_offset(source, span['end'])
                return start < len(source) and end > source.index('class Remote')
            assert any(origin_deficiency(d) for symbol in related for d in symbol['diagnostics']), normal
            completeness_classifications(ignored, {'external.Remote': 'known'})
            expected_external(ignored, known=True, local=local)
            expected_external(normal, known=False, local=local)
            if local:
                for report in [normal, ignored]:
                    completeness_classifications(report, {'external.own': 'unknown'})
                    assert all(Path(d['file']) == site / 'external/__init__.py'
                               for d in completeness_symbols(report)['external.own']['diagnostics']), report
                    assert any(d['severity'] == 'error' and d['message'].strip()
                        and Path(d['file']) == site / 'external/__init__.py'
                        for d in completeness_symbols(report)['external.own']['diagnostics']), report

        write_files(site, {'depbroken/__init__.py': 'class Remote:\n    def call(self, x: int) -> int: return x\n'})
        repaired = completeness_report(root, env, 'external', status=1)
        completeness_classifications(repaired, {'external.Remote': 'known', 'external.own': 'unknown'})
        expected_external(repaired, known=True, local=True)
        assert any(d['severity'] == 'error' and d['message'].strip()
                   and Path(d['file']) == site / 'external/__init__.py'
                   for d in completeness_symbols(repaired)['external.own']['diagnostics']), repaired
