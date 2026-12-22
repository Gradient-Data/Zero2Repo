# feature: F17
"""Filesystem fixtures and transport for public project discovery queries."""
from pathlib import Path

import pytest

from _helpers import build_library, compile_bridge, run_bridge, temporary_directory, write_files
from F02_helpers import F02_BRIDGE

# Reuse the existing JSON string encoder and error reporting, not product logic.
F17_BRIDGE = '#define main f17_unused_main\n' + F02_BRIDGE + r'''
#undef main
static void f17_text(const char *s) { string(s, s ? strlen(s) : 0); }
static size_t f17_bound(size_t n) {
    if(n>10000) fail("Project observation bound exceeded");
    return n;
}
static void f17_absent(AROProject *p, size_t i, size_t j, size_t k) {
    printf("{\"name\":"); f17_text(aro_project_module_name(p,i));
    printf(",\"kind\":"); f17_text(aro_project_module_kind(p,i));
    printf(",\"dir\":"); f17_text(aro_project_module_dir(p,i));
    printf(",\"file_count\":%zu,\"dep_count\":%zu,\"file\":",
        aro_project_module_file_count(p,i),aro_project_module_dep_count(p,i));
    f17_text(aro_project_module_file(p,i,j));
    printf(",\"dep\":%zu}",aro_project_module_dep(p,i,k));
}
int main(int argc, char **argv) {
    if(argc<2) fail("Expected project directory");
    AROProject *p=aro_project_open(argv[1]);
    printf("{\"opened\":%s,\"size_max\":%zu", p ? "true" : "false", SIZE_MAX);
    if(!p) { printf("}\n"); return 0; }
    size_t count=f17_bound(aro_project_module_count(p));
    printf(",\"modules\":[");
    for(size_t i=0;i<count;i++) {
        if(i) putchar(',');
        printf("{\"index\":%zu,\"name\":",i); f17_text(aro_project_module_name(p,i));
        printf(",\"kind\":"); f17_text(aro_project_module_kind(p,i));
        printf(",\"dir\":"); f17_text(aro_project_module_dir(p,i));
        printf(",\"files\":[");
        size_t nf=f17_bound(aro_project_module_file_count(p,i));
        for(size_t j=0;j<nf;j++) {
            if(j) putchar(','); f17_text(aro_project_module_file(p,i,j));
        }
        printf("],\"deps\":[");
        size_t nd=f17_bound(aro_project_module_dep_count(p,i));
        for(size_t k=0;k<nd;k++) {
            if(k) putchar(','); printf("%zu",aro_project_module_dep(p,i,k));
        }
        printf("],\"outside_file\":"); f17_text(aro_project_module_file(p,i,nf));
        printf(",\"outside_dep\":%zu}",aro_project_module_dep(p,i,nd));
    }
    printf("],\"external\":[");
    size_t ne=f17_bound(aro_project_external_import_count(p));
    for(size_t k=0;k<ne;k++) {
        if(k) putchar(','); f17_text(aro_project_external_import(p,k));
    }
    printf("],\"outside_external\":"); f17_text(aro_project_external_import(p,ne));
    printf(",\"outside_modules\":["); f17_absent(p,count,0,0);
    putchar(','); f17_absent(p,SIZE_MAX,SIZE_MAX,SIZE_MAX);
    printf("],\"entry\":%zu,\"orders\":[",aro_project_entry_module(p));
    for(int a=2;a<argc;a++) {
        if(a>2) putchar(',');
        size_t cap=f17_bound(strtoul(argv[a],NULL,10));
        size_t *out=malloc((cap+1)*sizeof *out);
        if(!out) fail("Cannot allocate order destination");
        for(size_t k=0;k<=cap;k++) out[k]=SIZE_MAX;
        size_t written=aro_project_compile_order(p,out,cap);
        printf("{\"cap\":%zu,\"written\":%zu,\"slots\":[",cap,written);
        for(size_t k=0;k<cap;k++) { if(k) putchar(','); printf("%zu",out[k]); }
        printf("],\"guard\":%zu}",out[cap]); free(out);
    }
    printf("]}\n"); aro_project_free(p); return 0;
}
'''


@pytest.fixture(scope='session')
def f17_probe():
    product = Path.cwd()
    library = build_library(
        ['make', '-j2', 'CFLAGS=-std=c11 -D_GNU_SOURCE -Wall -Wextra -Wpedantic -g -O0', 'debug'],
        library='build/native/libAroFrontend.a', cwd=product,
    )
    with temporary_directory() as directory:
        bridge = compile_bridge(
            F17_BRIDGE, directory, compiler=['cc'], include_dirs=[product / 'include'],
            libraries=[library], cflags=['-std=c11', '-D_GNU_SOURCE'],
            ldflags=[str(product / 'tests' / 'stubs.c')],
        )

        def observe(root, capacities=()):
            return run_bridge(bridge, [str(root), *map(str, capacities)]).json('stdout')

        yield observe


def f17_manifest(name, targets=(), dependencies=()):
    """Write a small literal SwiftPM manifest; no expected result is inferred.

    A dependency is a relative path, or a (package-name, path) pair written in
    the labelled .package(name:path:) spelling.
    """
    deps = ', '.join(f'.package(name: "{d[0]}", path: "{d[1]}")' if isinstance(d, tuple)
                     else f'.package(path: "{d}")' for d in dependencies)
    declarations = ', '.join(f'.{kind}(name: "{target}")' for kind, target in targets)
    return ('import PackageDescription\n'
            f'let package = Package(name: "{name}", dependencies: [{deps}], '
            f'targets: [{declarations}])\n')


def f17_modules(observed):
    assert observed['opened'] is True, observed
    modules = observed['modules']
    names = [m['name'] for m in modules]
    assert all(isinstance(n, str) for n in names), modules
    assert len(set(names)) == len(names), modules
    return dict(zip(names, modules))


def f17_membership(observed, root, expected):
    """Compare independently supplied names, kinds, roots and file memberships."""
    modules = f17_modules(observed)
    assert set(modules) == set(expected), modules
    for name, (kind, directory, files) in expected.items():
        actual = modules[name]
        assert actual['kind'] == kind, actual
        assert Path(actual['dir']).is_absolute(), actual
        assert Path(actual['dir']).resolve() == (root / directory).resolve(), actual
        paths = actual['files']
        assert all(isinstance(p, str) and Path(p).is_absolute() for p in paths), actual
        resolved = [Path(p).resolve() for p in paths]
        assert len(resolved) == len(set(resolved)), actual
        assert set(resolved) == {(root / p).resolve() for p in files}, actual
    return modules


def f17_graph(observed):
    modules = f17_modules(observed)
    by_index = {m['index']: name for name, m in modules.items()}
    graph = {}
    for name, module in modules.items():
        assert all(i in by_index for i in module['deps']), module
        graph[name] = {by_index[i] for i in module['deps']}
    return graph


def f17_xcode_files():
    """Two targets with disjoint membership, plus an unbuilt file reference."""
    pbx = '''{
 objects = {
 A00000000000000000000001 = {isa = PBXFileSystemSynchronizedRootGroup; path = Synced; sourceTree = "<group>"; };
 A00000000000000000000002 = {isa = PBXNativeTarget; name = Canvas; fileSystemSynchronizedGroups = ( A00000000000000000000001, ); };
 B00000000000000000000001 = {isa = PBXFileReference; path = First.swift; sourceTree = "<group>"; };
 B00000000000000000000002 = {isa = PBXFileReference; path = Second.swift; sourceTree = "<group>"; };
 B00000000000000000000003 = {isa = PBXFileReference; path = Unbuilt.swift; sourceTree = "<group>"; };
 C00000000000000000000001 = {isa = PBXGroup; path = Listed; sourceTree = "<group>"; children = ( B00000000000000000000001, C00000000000000000000002, B00000000000000000000003, ); };
 C00000000000000000000002 = {isa = PBXGroup; path = Nested; sourceTree = "<group>"; children = ( B00000000000000000000002, ); };
 E00000000000000000000002 = {isa = PBXSourcesBuildPhase; files = (); };
 F00000000000000000000002 = {isa = PBXNativeTarget; name = EmptyNative; buildPhases = ( E00000000000000000000002, ); };
 D00000000000000000000001 = {isa = PBXBuildFile; fileRef = B00000000000000000000001; };
 D00000000000000000000002 = {isa = PBXBuildFile; fileRef = B00000000000000000000002; };
 E00000000000000000000001 = {isa = PBXSourcesBuildPhase; files = ( D00000000000000000000001, D00000000000000000000002, ); };
 F00000000000000000000001 = {isa = PBXNativeTarget; name = Library; buildPhases = ( E00000000000000000000001, ); };
 };
}
'''
    return {
        'Drawing.xcodeproj/project.pbxproj': pbx,
        'Synced/View.swift': 'struct View {}\n',
        'Synced/Nested/Color.swift': 'struct Color {}\n',
        'Synced/readme.txt': 'Not a source file.\n',
        'Listed/First.swift': 'struct First {}\n',
        'Listed/Nested/Second.swift': 'struct Second {}\n',
        'Listed/Unbuilt.swift': 'struct Unbuilt {}\n',
        'Outside/Other.swift': 'struct Other {}\n',
    }
