# feature: F18
"""Observable vendored and Objective-C type harvesting acceptance tests."""
from _helpers import write_files
from F08_helpers import (
    f08_probe, f08_vocabulary, f08_annotations, f08_observe, f08_assert_named,
)
from F18_helpers import (
    f18_probe, f18_names, f18_assert_files, f18_app_files,
    f18_framework_files, f18_dependency_files, f18_own_files,
)


def test_framework_header_declarations_and_module_ownership(f18_probe, tmp_path):
    """F18.T01: Each promised declaration contributes its name, not comment text."""
    write_files(tmp_path, {**f18_app_files(), **f18_framework_files()})
    observed = f18_probe(tmp_path, ['frameworks'])
    assert f18_names(observed['snapshots'][0]) == set()
    expected = {('CanvasKit', name) for name in (
        'CanvasView', 'CanvasRequest', 'CanvasReply', 'CanvasDelegate',
        'CanvasIndex', 'CanvasMode', 'CanvasState', 'CanvasFlags', 'SharedName',
    )} | {('ArchiveKit', 'ArchiveReader'), ('ArchiveKit', 'SharedName')}
    assert f18_names(observed['snapshots'][1]) == expected


def test_vendored_source_interfaces_headers_and_app_membership(f18_probe, tmp_path):
    """F18.T02: All dependency origins publish real names without becoming app modules."""
    write_files(tmp_path, {**f18_app_files(), **f18_dependency_files()})
    observed = f18_probe(tmp_path, ['packages'])
    expected = {
        ('InkPod', 'InkStroke'), ('InkPod', 'InkBrush'),
        ('InkPod', 'InkRenderable'), ('InkPod', 'InkHandle'),
        ('PaperDep', 'PaperSize'), ('PaperDep', 'PaperTexture'), ('PaperDep', 'PaperHandle'),
        ('ClayPod', 'ClayShape'), ('MacOnly', 'DesktopView'),
        ('FrameKit', 'FrameDelegate'), ('FrameKit', 'FrameRenderer'), ('FrameKit', 'FrameBounds'),
    }
    assert f18_names(observed['snapshots'][1]) == expected
    f18_assert_files(observed, tmp_path, {
        'Canvas': ['Sources/Canvas/Main.swift'], 'Archive': ['Sources/Archive/Store.swift'],
    })


def test_own_headers_analysis_repetition_and_missing_directories(f18_probe, f08_probe, tmp_path):
    """F18.T03: Usable names, independent module ownership and idempotent accumulation."""
    root = tmp_path / 'complete'
    write_files(root, {
        **f18_app_files(), **f18_framework_files(), **f18_dependency_files(), **f18_own_files(),
        # A synchronized Xcode target's own header belongs to that target.
        'Native/Sketch.xcodeproj/project.pbxproj': (
            '{\n objects = {\n'
            ' A00000000000000000000001 = {isa = PBXFileSystemSynchronizedRootGroup; path = Board; sourceTree = "<group>"; };\n'
            ' A00000000000000000000002 = {isa = PBXNativeTarget; name = Sketch; fileSystemSynchronizedGroups = ( A00000000000000000000001, ); };\n'
            ' };\n}\n'),
        'Native/Board/Board.swift': 'struct Board {}\n',
        'Native/Board/Bridge/Interop.h': '@interface XcodeNative : NSObject\n@end\n',
    })
    # A pre-existing destination entry must survive every harvesting path.
    initial = f08_vocabulary({'Existing': [('S', 'PreservedType')], 'Canvas': [('S', 'ExistingCanvas')]})
    observed = f18_probe(root, ['frameworks', 'packages', 'own'] * 2, initial=initial)
    states = [f18_names(state) for state in observed['snapshots']]
    own = {('Canvas', 'NativeCanvas'), ('Canvas', 'NativeBrush'),
           ('Archive', 'NativeArchive'), ('Archive', 'NativeKey')}
    xcode_own = {('Sketch', 'XcodeNative')}
    assert states[0] == {('Existing', 'PreservedType'), ('Canvas', 'ExistingCanvas')}
    assert f18_names(observed['fresh_own']) == states[0] | own | xcode_own
    assert states[3] == states[2] | own | xcode_own
    assert states[3] > states[2] > states[1] > states[0]
    assert states[4] == states[5] == states[6] == states[3]
    for state in states:
        assert ('Existing', 'PreservedType') in state

    names = ['NativeCanvas', 'NativeBrush', 'NativeArchive', 'NativeKey']
    source, _ = f08_annotations('import Canvas\nimport Archive\n', names)
    roots, errors = f08_observe(
        f08_probe, 'module', [('consumer.swift', source)], observed['serialized'],
    )
    assert errors == []
    f08_assert_named(roots[0], names)

    missing = tmp_path / 'no_headers_or_dependencies'
    write_files(missing, f18_app_files())
    # A framework bundle without its Headers directory is also a valid absence.
    (missing / 'Vendor/Absent.xcframework/ios/Absent.framework').mkdir(parents=True)
    empty = f18_probe(missing, ['frameworks', 'packages', 'own'], initial=initial)
    f18_assert_files(empty, missing, {
        'Canvas': ['Sources/Canvas/Main.swift'], 'Archive': ['Sources/Archive/Store.swift'],
    })
    assert all(f18_names(state) == {('Existing', 'PreservedType'), ('Canvas', 'ExistingCanvas')}
               for state in empty['snapshots'])
