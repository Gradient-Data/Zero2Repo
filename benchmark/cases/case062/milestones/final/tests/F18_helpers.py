# feature: F18
"""Harvesting transport composed with the existing public vocabulary reader."""
from pathlib import Path

import pytest

from _helpers import build_library, compile_bridge, run_bridge, temporary_directory
from F03_helpers import F03_BRIDGE, f03_surface
from F17_helpers import f17_manifest, f17_modules

F18_BRIDGE = F03_BRIDGE.rsplit('\nint main(', 1)[0] + r'''
static void f18_files(AROProject *p) {
    printf("{\"opened\":true,\"modules\":[");
    size_t count=aro_project_module_count(p);
    if(count>1000) die("Project module observation bound exceeded");
    for(size_t i=0;i<count;i++) {
        if(i) putchar(',');
        printf("{\"name\":"); js(aro_project_module_name(p,i));
        printf(",\"files\":[");
        size_t n=aro_project_module_file_count(p,i);
        if(n>10000) die("Project file observation bound exceeded");
        for(size_t j=0;j<n;j++) {
            if(j) putchar(','); js(aro_project_module_file(p,i,j));
        }
        printf("]}");
    }
    printf("]}");
}
int main(int argc, char **argv) {
    if(argc<4) die("Expected root, initial vocabulary and harvesting operations");
    AROProject *p=aro_project_open(argv[1]);
    AROVocab *v=aro_vocab_parse(argv[2]);
    if(!p || !v) die("Cannot open project or initial vocabulary");
    printf("{\"before_files\":"); f18_files(p);
    printf(",\"snapshots\":["); snapshot(v);
    for(int i=3;i<argc;i++) {
        if(!strcmp(argv[i],"frameworks")) aro_project_harvest_frameworks(p,v);
        else if(!strcmp(argv[i],"packages")) aro_project_harvest_packages(p,v);
        else if(!strcmp(argv[i],"own")) aro_project_harvest_own_headers(p,v);
        else die("Unknown harvesting operation");
        putchar(','); snapshot(v);
    }
    printf("],\"after_files\":"); f18_files(p);
    int own=0;
    for(int i=3;i<argc;i++) if(!strcmp(argv[i],"own")) own=1;
    if(own) {
        AROVocab *fresh=aro_vocab_parse(argv[2]);
        if(!fresh) die("Cannot create second destination vocabulary");
        aro_project_harvest_own_headers(p,fresh);
        printf(",\"fresh_own\":"); snapshot(fresh);
        aro_vocab_free(fresh);
    }
    char *serialized=aro_vocab_serialize(v);
    if(!serialized) die("Vocabulary serialization failed");
    printf(",\"serialized\":"); js(serialized);
    printf("}\n"); aro_free(serialized); aro_vocab_free(v); aro_project_free(p);
    return 0;
}
'''


@pytest.fixture(scope='session')
def f18_probe():
    product = Path.cwd()
    library = build_library(
        ['make', '-j2', 'CFLAGS=-std=c11 -D_GNU_SOURCE -Wall -Wextra -Wpedantic -g -O0', 'debug'],
        library='build/native/libAroFrontend.a', cwd=product,
    )
    with temporary_directory() as directory:
        bridge = compile_bridge(
            F18_BRIDGE, directory, compiler=['cc'], include_dirs=[product / 'include'],
            libraries=[library], ldflags=[str(product / 'tests' / 'stubs.c')],
        )

        def observe(root, operations, *, initial=''):
            return run_bridge(bridge, [str(root), initial, *operations]).json('stdout')

        yield observe


def f18_names(snapshot):
    """Read module/name membership, preserving duplicate detection from F03."""
    return {(module, name) for module, surface in f03_surface(snapshot).items()
            for name in surface['types']}


def f18_assert_files(observed, root, expected):
    """Observe source membership on the very project passed to harvesting."""
    for phase in ('before_files', 'after_files'):
        modules = f17_modules(observed[phase])
        assert set(modules) == set(expected), modules
        for module, files in expected.items():
            actual = modules[module]['files']
            assert all(isinstance(path, str) for path in actual), actual
            assert len(actual) == len(set(actual)), actual
            assert {Path(path).resolve() for path in actual} == {
                (root / path).resolve() for path in files
            }, actual


def f18_app_files():
    return {
        'Package.swift': f17_manifest('DrawingApp', [('target', 'Canvas'), ('target', 'Archive')]),
        'Sources/Canvas/Main.swift': 'struct LocalCanvas {}\n',
        'Sources/Archive/Store.swift': 'struct LocalArchive {}\n',
    }


def f18_framework_files():
    header = '''@interface CanvasView : NSObject
@end
@class CanvasRequest, CanvasReply;
@protocol CanvasDelegate
@end
typedef unsigned long CanvasIndex;
typedef NS_ENUM(NSInteger, CanvasMode) { CanvasModeLight, CanvasModeDark };
typedef NS_CLOSED_ENUM(NSInteger, CanvasState) { CanvasStateReady, CanvasStateDone };
typedef NS_OPTIONS(NSUInteger, CanvasFlags) { CanvasFlagRead = 1, CanvasFlagWrite = 2 };
// @interface LineCommentGhost : NSObject
/* @protocol BlockCommentGhost
   typedef int AliasCommentGhost; */
static const char *description = "@class StringGhost; typedef int StringAliasGhost;";
int marker; /* @class InlineBlockGhost; */
int other; // @class InlineLineGhost;
static const char *escaped = "before \\\" @class EscapedGhost; \\\" after";
'''
    return {
        'Vendor/DrawingBundle.xcframework/ios-arm64/CanvasKit.framework/Headers/API.h': header,
        'Vendor/DrawingBundle.xcframework/ios-simulator/CanvasKit.framework/Headers/API.h': header,
        'Vendor/DrawingBundle.xcframework/ios-arm64/CanvasKit.framework/Headers/More.h':
            '@class CanvasRequest;\n@interface SharedName : NSObject\n@end\n',
        'Vendor/ArchiveKit.xcframework/macos/ArchiveKit.framework/Headers/API.h':
            '@interface ArchiveReader : NSObject\n@end\n@class SharedName;\n',
    }


def f18_dependency_files():
    return {
        'Pods/InkPod/Package.swift': f17_manifest('InkPod', [('target', 'InkPod')]),
        'Pods/InkPod/Sources/InkPod/API.swift':
            'public struct InkStroke {}\nopen class InkBrush {}\ninternal struct InkHidden {}\n',
        'Pods/InkPod/Interfaces/API.swiftinterface': 'public protocol InkRenderable {}\n/*\npublic struct CommentGhost {}\n*/\nlet text = """\npublic class StringGhost {}\n"""\n',
        'Pods/InkPod/Headers/API.h': '@interface InkHandle : NSObject\n@end\n',
        'Pods/ClayPod/API.swift': 'public struct ClayShape {}\n',
        'Carthage/Checkouts/PaperDep/Package.swift':
            f17_manifest('PaperDep', [('target', 'PaperDep')]),
        'Carthage/Checkouts/PaperDep/Sources/PaperDep/API.swift':
            'public enum PaperSize { case small, large }\nprivate class PaperHidden {}\n',
        'Carthage/Checkouts/PaperDep/Interfaces/API.swiftinterface':
            'public struct PaperTexture {}\n',
        'Carthage/Checkouts/PaperDep/Headers/API.h': '@class PaperHandle;\n',
        'Carthage/Build/iOS/FrameKit.framework/Headers/API.h':
            '@protocol FrameDelegate\n@end\n',
        'Carthage/Build/iOS/FrameKit.framework/Modules/FrameKit.swiftmodule/arm64.swiftinterface':
            'public class FrameRenderer {}\npublic struct FrameBounds {}\ninternal struct FrameHidden {}\n',
        'Carthage/Build/Mac/MacOnly.framework/Headers/API.h': '@class DesktopView;\n',
        'Carthage/Build/Mac/FrameKit.framework/Modules/FrameKit.swiftmodule/x86_64.swiftinterface':
            'public class FrameRenderer {}\npublic struct FrameBounds {}\n',
    }


def f18_own_files():
    return {
        'Sources/Canvas/Interop/API.h':
            '@interface NativeCanvas : NSObject\n@end\n@class NativeBrush;\n',
        'Sources/Canvas/Other.h': '@class NativeCanvas;\n',
        'Sources/Archive/Interop/API.h':
            '@protocol NativeArchive\n@end\ntypedef unsigned long NativeKey;\n',
    }
