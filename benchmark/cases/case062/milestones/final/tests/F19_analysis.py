# feature: F19
"""Project-wide analysis, public surfaces and importer-scoped visibility."""
from F02_helpers import f02_child
from F08_helpers import f08_annotations, f08_assert_named, f08_vocabulary
from F19_helpers import (
    f19_probe, f19_write_project, f19_results, f19_analysis, f19_public_names,
)


def test_selected_module_semantics_and_unreadable_file_continuation(f19_probe, tmp_path):
    """F19.T01: The ordinary project entry actually analyzes the surviving module."""
    left, left_sites = f08_annotations(
        'struct Amber {}\nfunc amberText() -> String { return "ready" }\n'
        'var sibling: Beryl\nlet received = berylFlag()\n', ['MissingAmber'])
    right, right_sites = f08_annotations(
        'struct Beryl {}\nfunc berylFlag() -> Bool { return true }\n'
        'var siblingBack: Amber\nlet receivedBack = amberText()\n', ['MissingBeryl'])
    # Distinct declaration names avoid introducing an unrelated redeclaration.
    right = right.replace('item0', 'item1')
    sources = {'Left.swift': left, 'Right.swift': right,
               'Removed.swift': 'struct ExtraSurface {}\n'}
    for mode in ('plain', 'resolved'):
        for missing in (False, True):
            root = tmp_path / mode / ('missing' if missing else 'readable')
            paths = f19_write_project(root, {'Palette': sources})
            removed = paths['Sources/Palette/Removed.swift']
            observed, stderr = f19_probe(root, mode=mode, remove=removed if missing else '')
            assert observed['invalid'] == [True, True], observed
            result = f19_results(observed, ['Palette'])['Palette']
            readable = {n: s for n, s in sources.items() if not missing or n != 'Removed.swift'}
            roots = f19_analysis(result, root, readable, sites=[
                *[('Left.swift', site) for site in left_sites],
                *[('Right.swift', site) for site in right_sites],
            ])
            for filename, variable, typename, received, scalar in (
                ('Left.swift', 'sibling', 'Beryl', 'received', 'BOOL'),
                ('Right.swift', 'siblingBack', 'Amber', 'receivedBack', 'STRING'),
            ):
                tree = roots[filename]
                declaration = f02_child(tree, 'AST_VAR_DECL', variable)
                assert declaration['type'] == ['NAMED', typename]
                assert f02_child(declaration, 'AST_TYPE_IDENT')['type'] == ['NAMED', typename]
                call_result = f02_child(tree, 'AST_LET_DECL', received)
                assert call_result['type'] == [scalar]
                assert f02_child(call_result, 'AST_CALL_EXPR')['type'] == [scalar]
            if missing:
                # The baseline reports free text, not the planned JSON record.
                # Only the promised channel and offending path are required.
                reports = [line for line in stderr.splitlines() if line.startswith('warning:')]
                assert any(str(removed) in line for line in reports), stderr
                for filename in ('Left.swift', 'Right.swift'):
                    assert not any(str(paths['Sources/Palette/' + filename]) in line for line in reports), stderr
            else:
                assert not any(line.startswith('warning:') and str(removed) in line
                               for line in stderr.splitlines()), stderr
                f02_child(roots['Removed.swift'], 'AST_STRUCT_DECL', 'ExtraSurface')

def test_dependency_publication_import_scope_and_separate_sdk(f19_probe, tmp_path):
    """F19.T02: Publication must yield usable types, without global import leakage."""
    public = ['EngineShape', 'ServiceHandle', 'Signal', 'Drawing', 'Worker', 'Alias', 'SecondShape']
    names = public + ['SDKCanvas', 'UnrelatedRecord']
    source, sites = f08_annotations('import Provider\n', names)
    modules = {
        'Provider': {'Types.swift': 'public struct EngineShape {}\npublic class ServiceHandle {}\n'
                     'public enum Signal { case ready }\npublic protocol Drawing {}\n'
                     'public actor Worker {}\npublic typealias Alias = Int\n',
                     'More.swift': 'public struct SecondShape {}\n'},
        'Client': {'Use.swift': source + 'public struct ClientResult {}\n'},
    }
    initial = f08_vocabulary({'UnrelatedProject': [('S', 'UnrelatedRecord')]})
    sdk = f08_vocabulary({'Platform': [('C', 'SDKCanvas')]})
    for attached in (False, True):
        root = tmp_path / ('sdk' if attached else 'no-sdk')
        f19_write_project(root, modules)
        observed, _ = f19_probe(root, initial=initial, sdk=sdk if attached else '')
        results = f19_results(observed, modules)
        order = [r['name'] for r in observed['results']]
        assert order.index('Provider') < order.index('Client')
        f19_analysis(results['Provider'], root, modules['Provider'])
        assert f19_public_names(results['Provider'], 'Provider') == set(public)
        missing = {'UnrelatedRecord'} if attached else {'SDKCanvas', 'UnrelatedRecord'}
        trees = f19_analysis(results['Client'], root, modules['Client'], sites=[
            ('Use.swift', site) for site, name in sites.items() if name in missing
        ])
        f08_assert_named(trees['Use.swift'], names, indices=range(len(public) + int(attached)))
        assert f19_public_names(results['Client'], 'Provider') == set(public)
        assert f19_public_names(results['Client'], 'Client') == {'ClientResult'}


def test_reexport_chains_exclude_ordinary_and_textual_imports(f19_probe, tmp_path):
    """F19.T03: Downstream resolution follows explicit re-export chains only."""
    names = ['BaseToken', 'SecondToken', 'ThirdToken', 'MiddleToken', 'TopToken', 'LocalToken',
             'OrdinaryToken', 'CommentToken', 'StringToken']
    source, sites = f08_annotations('import Umbrella\nimport Standard\n', names)
    modules = {
        'Core': {'Code.swift': 'public struct BaseToken {}\n'},
        'Second': {'Code.swift': 'public struct SecondToken {}\n'},
        'Third': {'Code.swift': 'public struct ThirdToken {}\n'},
        # Two re-exports share one file and a third sits in another file, so
        # honouring only the first re-export, or only one file, is caught.
        'Facade': {'Code.swift': '@_exported import Core\n@_exported import Second\npublic struct MiddleToken {}\n',
                   'Extra.swift': '@_exported import Third\n'},
        'Umbrella': {'Code.swift': '@_exported import Facade\npublic struct TopToken {}\n'},
        'Ordinary': {'Code.swift': 'public struct OrdinaryToken {}\n'},
        'CommentKit': {'Code.swift': 'public struct CommentToken {}\n'},
        'StringKit': {'Code.swift': 'public struct StringToken {}\n'},
        'Standard': {'Code.swift': 'import Ordinary\nimport CommentKit\nimport StringKit\n'
                     '// @_exported import CommentKit\n'
                     'let text = "@_exported import StringKit"\npublic struct LocalToken {}\n'},
        'Client': {'Code.swift': source},
    }
    f19_write_project(tmp_path, modules)
    observed, _ = f19_probe(tmp_path)
    results = f19_results(observed, modules)
    for name, files in modules.items():
        if name != 'Client':
            f19_analysis(results[name], tmp_path, files)
    trees = f19_analysis(results['Client'], tmp_path, modules['Client'], sites=[
        ('Code.swift', site) for site, name in sites.items() if name in names[6:]
    ])
    f08_assert_named(trees['Code.swift'], names, indices=range(6))
    # Check actual downstream types, not how the vocabulary stores re-exports.


def test_testable_internal_visibility_is_removed_before_ordinary_import(f19_probe, tmp_path):
    """F19.T04: Every imported module/file contributes only importer-local internals."""
    public = ['PublicShape', 'OpenHandle', 'OtherPublic']
    internal = ['InternalShape', 'DefaultShape', 'LaterInternal', 'OtherInternal']
    hidden = ['PrivateShape', 'FileShape']
    names = public + internal + hidden
    ordinary, ordinary_sites = f08_annotations('import Library\nimport Other\n', names)
    # Each file uses its own import. Reading testable imports from only one
    # file still fails, without assuming imports propagate between files.
    library_names = [name for name in names if name not in ('OtherPublic', 'OtherInternal')]
    other_names = ['OtherPublic', 'OtherInternal']
    testable, testable_sites = f08_annotations('@testable import Library\n', library_names)
    other_source, _ = f08_annotations('@testable import Other\n', other_names)
    # Declarations share module scope even when their imports are file-scoped.
    other_source = other_source.replace('item0', 'otherItem0').replace('item1', 'otherItem1')
    modules = {
        'Library': {'Types.swift': 'public struct PublicShape {}\nopen class OpenHandle {}\n'
                    'internal struct InternalShape {}\nstruct DefaultShape {}\n'
                    'private struct PrivateShape {}\nfileprivate class FileShape {}\n',
                    'More.swift': 'internal struct LaterInternal {}\n'},
        'Other': {'Types.swift': 'public struct OtherPublic {}\ninternal struct OtherInternal {}\n'},
        'OrdinaryClient': {'Use.swift': ordinary},
        'TestingClient': {'Also.swift': other_source, 'Use.swift': testable},
    }
    f19_write_project(tmp_path, modules)
    sequence = ['Library', 'Other', 'OrdinaryClient', 'TestingClient', 'OrdinaryClient']
    observed, _ = f19_probe(tmp_path, sequence=sequence)
    assert observed['discovered'] == len(modules), observed
    assert [r['name'] for r in observed['results']] == sequence, observed
    for result in observed['results']:
        name = result['name']
        assert f19_public_names(result, 'Library') == {'PublicShape', 'OpenHandle'}
        if name in ('Library', 'Other'):
            f19_analysis(result, tmp_path, modules[name])
            continue
        assert f19_public_names(result, 'Other') == {'OtherPublic'}
        testing = name == 'TestingClient'
        locations = testable_sites if testing else ordinary_sites
        missing = set(hidden) if testing else set(internal + hidden)
        trees = f19_analysis(result, tmp_path, modules[name], sites=[
            ('Use.swift', site) for site, typename in locations.items() if typename in missing
        ])
        if testing:
            f08_assert_named(trees['Use.swift'], library_names,
                             indices=[i for i, typename in enumerate(library_names) if typename not in missing])
            for index, typename in enumerate(other_names):
                declaration = f02_child(trees['Also.swift'], 'AST_VAR_DECL', f'otherItem{index}')
                assert declaration['type'] == ['NAMED', typename]
                annotation = f02_child(declaration, 'AST_TYPE_IDENT')
                assert annotation['token'] == typename
                assert annotation['type'] == ['NAMED', typename]
        else:
            f08_assert_named(trees['Use.swift'], names, indices=range(len(public)))
