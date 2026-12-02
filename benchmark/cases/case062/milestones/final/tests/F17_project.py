# feature: F17
"""Project discovery, source membership and dependency order acceptance tests."""
from _helpers import write_files
from F17_helpers import (
    f17_probe, f17_manifest, f17_modules, f17_membership, f17_graph, f17_xcode_files,
)


def test_xcode_synchronized_and_explicit_source_membership(f17_probe, tmp_path):
    """F17.T01: Observe both metadata representations in the same project."""
    files = f17_xcode_files()
    # Imports in Xcode-target sources form the same graph as SwiftPM sources.
    files['Synced/Nested/Color.swift'] = 'import Library\nimport UIKit\nstruct Color {}\n'
    files['Listed/First.swift'] = 'import CoreGraphics\nstruct First {}\n'
    write_files(tmp_path, files)
    observed = f17_probe(tmp_path)
    f17_membership(observed, tmp_path, {
        'Canvas': ('xcode-target', 'Synced', ['Synced/View.swift', 'Synced/Nested/Color.swift']),
        # Explicit source lists need not share a directory; the root is the project root.
        'Library': ('xcode-target', '.', ['Listed/First.swift', 'Listed/Nested/Second.swift']),
    })
    assert f17_graph(observed) == {'Canvas': {'Library'}, 'Library': set()}
    assert sorted(observed['external']) == ['CoreGraphics', 'UIKit']


def test_swiftpm_explicit_target_kinds_and_source_roots(f17_probe, tmp_path):
    """F17.T02: Source-bearing ordinary/executable/test targets, not arbitrary dirs."""
    write_files(tmp_path, {
        'Package.swift': f17_manifest('Atlas', [
            ('target', 'Geometry'), ('executableTarget', 'Render'),
            ('testTarget', 'GeometryTests'), ('target', 'Empty'),
        ]),
        'Sources/Geometry/Point.swift': 'struct Point {}\n',
        'Sources/Geometry/Shapes/Line.swift': 'struct Line {}\n',
        'Sources/Render/main.swift': 'import Geometry\n',
        'Tests/GeometryTests/Checks.swift': 'import Geometry\n',
        'Sources/Empty/README.txt': 'No Swift source.\n',
        'Sources/Unlisted/Unused.swift': 'struct Unused {}\n',
        'Loose.swift': 'struct Loose {}\n',
    })
    f17_membership(f17_probe(tmp_path), tmp_path, {
        'Geometry': ('spm-target', 'Sources/Geometry', [
            'Sources/Geometry/Point.swift', 'Sources/Geometry/Shapes/Line.swift']),
        'Render': ('spm-executable', 'Sources/Render', ['Sources/Render/main.swift']),
        'GeometryTests': ('spm-test', 'Tests/GeometryTests', ['Tests/GeometryTests/Checks.swift']),
    })

def test_discovery_exclusions_symlinks_empty_and_query_absence(f17_probe, tmp_path):
    """F17.T03: Positive source baseline plus excluded trees and absence carriers."""
    files = {
        'Package.swift': f17_manifest('Garden', [('target', 'Plants')]),
        'Sources/Plants/Leaf.swift': 'struct Leaf {}\n',
        'Sources/Plants/Nested/Stem.swift': 'struct Stem {}\n',
        'Local/Package.swift': f17_manifest('LocalPackage', [('target', 'LocalModule')]),
        'Local/Sources/LocalModule/Code.swift': 'struct LocalType {}\n',
    }
    # The finite exclusion rule applies to both project and source discovery.
    for index, excluded in enumerate(('.build', 'build', 'DerivedData', '.git', 'Pods', 'Carthage')):
        files[f'{excluded}/Dependency/Package.swift'] = f17_manifest(
            f'Ignored{index}', [('target', f'Ignored{index}')])
        files[f'{excluded}/Dependency/Sources/Ignored{index}/File.swift'] = 'struct Foreign {}\n'
        files[f'Sources/Plants/{excluded}/Hidden.swift'] = 'struct Hidden {}\n'
    write_files(tmp_path, files)
    (tmp_path / 'Alias').symlink_to(tmp_path / 'Sources', target_is_directory=True)
    (tmp_path / 'Sources/Plants/Nested/Again').symlink_to(
        tmp_path / 'Sources/Plants', target_is_directory=True)
    observed = f17_probe(tmp_path)
    modules = f17_membership(observed, tmp_path, {
        'Plants': ('spm-target', 'Sources/Plants', [
            'Sources/Plants/Leaf.swift', 'Sources/Plants/Nested/Stem.swift']),
        'LocalModule': ('spm-target', 'Local/Sources/LocalModule', ['Local/Sources/LocalModule/Code.swift']),
    })
    assert modules['Plants']['outside_file'] is None
    assert modules['Plants']['outside_dep'] == observed['size_max']
    empty = tmp_path / 'unrecognized'
    write_files(empty, {'Loose.swift': 'struct NotATarget {}\n'})
    empty_observed = f17_probe(empty)
    assert f17_modules(empty_observed) == {}
    for result in (observed, empty_observed):
        assert result['outside_external'] is None
        for outside in result['outside_modules']:
            assert outside == {
                'name': None, 'kind': None, 'dir': None, 'file_count': 0,
                'dep_count': 0, 'file': None, 'dep': result['size_max'],
            }


def test_actual_imports_determine_internal_and_external_graph(f17_probe, tmp_path):
    """F17.T04: Imports, not manifest dependencies or source substrings, make edges."""
    targets = ['Client', 'Shapes', 'Palette', 'TextOnly']
    write_files(tmp_path, {
        'Package.swift': f17_manifest('Graph', [('target', n) for n in targets] + [('testTarget', 'GraphTests')]),
        'Sources/Client/Use.swift': '''import struct Shapes.Point
@testable import Palette
@_exported import Foundation
import class ExternalKit.Service
import Foundation
// import TextOnly
/* import CommentGhost */
let words = "import StringGhost"
let more = """
import MultilineGhost
"""
''',
        'Sources/Client/Extra.swift': 'import func ExtraKit.draw\nimport enum EnumKit.State\nimport protocol ProtocolKit.P\nimport typealias AliasKit.Name\nimport var VariableKit.value\nimport let ConstantKit.fixed\nimport Foundation\n@testable import Palette\n',
        'Sources/Shapes/Point.swift': 'struct Point {}\n',
        'Sources/Palette/Color.swift': 'import Shapes\nimport Foundation\nstruct Color {}\n',
        'Sources/TextOnly/Other.swift': 'struct Other {}\n',
        'Tests/GraphTests/Checks.swift': 'import Shapes\nimport TestingKit\n',
    })
    observed = f17_probe(tmp_path)
    assert f17_graph(observed) == {
        'Client': {'Shapes', 'Palette'}, 'Shapes': set(),
        'Palette': {'Shapes'}, 'TextOnly': set(), 'GraphTests': {'Shapes'},
    }
    assert set(observed['external']) == {'TestingKit', 'Foundation', 'ExternalKit', 'ExtraKit', 'EnumKit', 'ProtocolKit', 'AliasKit', 'VariableKit', 'ConstantKit'}
    assert len(observed['external']) == len(set(observed['external']))


def test_compile_order_respects_dependencies_cycles_and_capacity(f17_probe, tmp_path):
    """F17.T05: Full orders obey edges, cycles retain membership, caps limit writes."""
    scenarios = [
        {'App': {'Facade', 'Storage'}, 'Facade': {'Kernel'}, 'Storage': {'Kernel'}, 'Kernel': set()},
        {'App': {'Facade'}, 'Facade': {'Kernel', 'Storage'}, 'Storage': set(), 'Kernel': set()},
        {'App': {'Facade'}, 'Facade': {'Kernel'}, 'Kernel': {'App'}, 'Utility': set()},
    ]
    for scenario, graph in enumerate(scenarios):
        root = tmp_path / str(scenario)
        files = {'Package.swift': f17_manifest('Ordering', [('target', n) for n in graph])}
        for name, deps in graph.items():
            files[f'Sources/{name}/Code.swift'] = ''.join(f'import {d}\n' for d in sorted(deps)) + 'struct Item {}\n'
        write_files(root, files)
        observed = f17_probe(root, [0, 1, len(graph) - 1, len(graph), len(graph) + 2])
        assert f17_graph(observed) == graph
        modules = f17_modules(observed)
        by_index = {m['index']: name for name, m in modules.items()}
        for order in observed['orders']:
            cap, written = order['cap'], order['written']
            # Partial destinations are promised an upper bound, not a specific subset.
            assert 0 <= written <= min(cap, len(graph)), order
            assert order['guard'] == observed['size_max'], order
            indices = order['slots'][:written]
            assert len(set(indices)) == written, order
            assert all(i in by_index for i in indices), order
            # The return value must count the actual writes, including partial output.
            assert all(i == observed['size_max'] for i in order['slots'][written:]), order
            if cap >= len(graph):
                assert written == len(graph), order
                names = [by_index[i] for i in indices]
                assert set(names) == set(graph)
                if scenario < 2:
                    positions = {name: i for i, name in enumerate(names)}
                    for name, deps in graph.items():
                        assert all(positions[d] < positions[name] for d in deps), names


def test_executable_entry_and_recursive_relative_local_packages(f17_probe, tmp_path):
    """F17.T06: Local packages outside the opened root, including a shared dependency."""
    files = {
        'App/Package.swift': f17_manifest('ClientPackage', [
            ('target', 'LocalLib'), ('executableTarget', 'Launcher'), ('testTarget', 'LocalTests'),
        ], ['../Side', '../Shared', 'Core', ('Independent', '../Unique'), '../Side/../Shared']),
        'App/Sources/LocalLib/main.swift': 'struct Lib {}\n',
        'App/Sources/Launcher/Entry.swift': 'import SideLib\n',
        'App/Tests/LocalTests/Test.swift': 'import LocalLib\n',
        'Side/Package.swift': f17_manifest('SidePackage', [('target', 'SideLib')], ['../Shared', 'Core']),
        'Side/Sources/SideLib/Side.swift': 'import SharedLib\n',
        'Shared/Package.swift': f17_manifest('SharedPackage', [('target', 'SharedLib')], ['../App']),
        'Shared/Sources/SharedLib/Shared.swift': 'struct Shared {}\n',
    }
    for folder, module in [('App/Core', 'AppCore'), ('Side/Core', 'SideCore'),
                           ('Unique', 'Independent'), ('App/Nested', 'NestedPackage')]:
        files[f'{folder}/Package.swift'] = f17_manifest(module, [('target', module)])
        files[f'{folder}/Sources/{module}/Code.swift'] = 'struct Item {}\n'
    files.update({f'App/Native/{path}': content for path, content in f17_xcode_files().items()})
    write_files(tmp_path, files)
    expected = {
        'Canvas': ('xcode-target', 'App/Native/Synced', [
            'App/Native/Synced/View.swift', 'App/Native/Synced/Nested/Color.swift']),
        'Library': ('xcode-target', 'App/Native', [
            'App/Native/Listed/First.swift', 'App/Native/Listed/Nested/Second.swift']),
        'LocalLib': ('spm-target', 'App/Sources/LocalLib', ['App/Sources/LocalLib/main.swift']),
        'Launcher': ('spm-executable', 'App/Sources/Launcher', ['App/Sources/Launcher/Entry.swift']),
        'LocalTests': ('spm-test', 'App/Tests/LocalTests', ['App/Tests/LocalTests/Test.swift']),
        'SideLib': ('spm-target', 'Side/Sources/SideLib', ['Side/Sources/SideLib/Side.swift']),
        'SharedLib': ('spm-target', 'Shared/Sources/SharedLib', ['Shared/Sources/SharedLib/Shared.swift']),
    }
    for folder, module in [('App/Core', 'AppCore'), ('Side/Core', 'SideCore'),
                           ('Unique', 'Independent'), ('App/Nested', 'NestedPackage')]:
        expected[module] = ('spm-target', f'{folder}/Sources/{module}', [f'{folder}/Sources/{module}/Code.swift'])
    observed = f17_probe(tmp_path / 'App')
    modules = f17_membership(observed, tmp_path, expected)
    assert observed['entry'] == modules['Launcher']['index']
    graph = {name: set() for name in expected}
    graph.update({'Launcher': {'SideLib'}, 'LocalTests': {'LocalLib'}, 'SideLib': {'SharedLib'}})
    assert f17_graph(observed) == graph
    # A separate pure library/test project prevents absence passing via failed discovery.
    library = tmp_path / 'Libraries'
    write_files(library, {
        'Package.swift': f17_manifest('Tools', [('target', 'Toolbox'), ('testTarget', 'ToolTests')]),
        'Sources/Toolbox/Tool.swift': 'struct Tool {}\n',
        'Tests/ToolTests/Test.swift': 'import Toolbox\n',
    })
    result = f17_probe(library)
    f17_membership(result, library, {
        'Toolbox': ('spm-target', 'Sources/Toolbox', ['Sources/Toolbox/Tool.swift']),
        'ToolTests': ('spm-test', 'Tests/ToolTests', ['Tests/ToolTests/Test.swift']),
    })
    assert result['entry'] == result['size_max']


def test_conventional_layout_precedence_and_last_resort(f17_probe, tmp_path):
    """F17.T07: Flat, subdirectory, tests and package-named legacy layouts."""
    scenarios = [
        ('FlatPackage', [('target', 'Absent')], {
            'Sources/Top.swift': 'struct Top {}\n',
            'Sources/Child/Nested.swift': 'struct Nested {}\n',
            'Tests/Checks/Check.swift': 'import FlatPackage\n',
            'FlatPackage/Ignored.swift': 'struct Ignored {}\n',
        }, {
            'FlatPackage': ('spm-target', 'Sources', ['Sources/Top.swift', 'Sources/Child/Nested.swift']),
            'Checks': ('spm-test', 'Tests/Checks', ['Tests/Checks/Check.swift']),
        }),
        ('SplitPackage', [], {
            'Sources/East/E.swift': 'struct East {}\n',
            'Sources/West/Nested/W.swift': 'struct West {}\n',
            'Sources/Empty/README.txt': 'Not source.\n',
            'Tests/WestChecks/W.swift': 'import West\n',
            'SplitPackage/Ignored.swift': 'struct Ignored {}\n',
        }, {
            'East': ('spm-target', 'Sources/East', ['Sources/East/E.swift']),
            'West': ('spm-target', 'Sources/West', ['Sources/West/Nested/W.swift']),
            'WestChecks': ('spm-test', 'Tests/WestChecks', ['Tests/WestChecks/W.swift']),
        }),
        ('LegacyPackage', [], {
            'LegacyPackage/Old.swift': 'struct Old {}\n',
            'LegacyPackage/Nested/More.swift': 'struct More {}\n',
            'Unrelated/Other.swift': 'struct Other {}\n',
        }, {
            'LegacyPackage': ('spm-target', 'LegacyPackage', [
                'LegacyPackage/Old.swift', 'LegacyPackage/Nested/More.swift']),
        }),
    ]
    for package, targets, sources, expected in scenarios:
        root = tmp_path / package
        write_files(root, {'Package.swift': f17_manifest(package, targets), **sources,
                           **{f'Native/{p}': v for p, v in f17_xcode_files().items()}})
        expected = {**expected,
            'Canvas': ('xcode-target', 'Native/Synced', ['Native/Synced/View.swift', 'Native/Synced/Nested/Color.swift']),
            'Library': ('xcode-target', 'Native', ['Native/Listed/First.swift', 'Native/Listed/Nested/Second.swift'])}
        f17_membership(f17_probe(root), root, expected)
