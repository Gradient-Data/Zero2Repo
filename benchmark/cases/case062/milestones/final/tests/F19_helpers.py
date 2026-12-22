# feature: F19
"""Project analysis transport using the existing module and vocabulary readers."""
from pathlib import Path

import pytest

from _helpers import build_library, compile_bridge, run_bridge, temporary_directory, write_files
from F03_helpers import F03_BRIDGE, f03_surface
from F07_helpers import F07_BRIDGE, f07_assert_file, f07_typed_root
from F08_helpers import f08_assert_diagnostics
from F17_helpers import f17_manifest

F19_BRIDGE = (
    F07_BRIDGE.rsplit('\nint main(', 1)[0]
    + '\n#define js f19_vocab_js\n#define snapshot f19_vocab_snapshot\n#define die f19_vocab_die\n'
    + F03_BRIDGE.split('\nint main(', 1)[0]
    + '\n#undef js\n#undef snapshot\n#undef die\n'
    + r'''
#include <unistd.h>
static size_t f19_index(const AROProject *p, const char *name) {
    size_t n=aro_project_module_count(p);
    for(size_t i=0;i<n;i++) {
        const char *found=aro_project_module_name(p,i);
        if(found && !strcmp(found,name)) return i;
    }
    fail("Requested module was not discovered"); return SIZE_MAX;
}
int main(int argc, char **argv) {
    if(argc<6) fail("Expected root, mode, shared vocabulary, SDK and removed path");
    AROProject *p=aro_project_open(argv[1]);
    AROVocab *v=aro_vocab_parse(argv[3]);
    AROVocab *sdk=aro_vocab_parse(argv[4]);
    if(!p || !v || !sdk) fail("Cannot open project or vocabulary inputs");
    size_t n=aro_project_module_count(p);
    if(n>100) fail("Project observation bound exceeded");
    int resolved=!strcmp(argv[2],"resolved");
    if(*argv[4]) aro_project_set_sdk_vocabulary(p,sdk);
    /* Remove only a caller-owned fixture confirmed in the discovered file list. */
    if(*argv[5]) {
        int found=0;
        for(size_t i=0;i<n;i++) {
            size_t nf=aro_project_module_file_count(p,i);
            if(nf>1000) fail("Project file observation bound exceeded");
            for(size_t j=0;j<nf;j++) {
                const char *path=aro_project_module_file(p,i,j);
                if(path && !strcmp(path,argv[5])) found=1;
            }
        }
        if(!found) fail("File to remove was not discovered");
        if(unlink(argv[5])) { perror("Cannot remove fixture file"); return 2; }
    }
    size_t order[100];
    size_t count;
    if(argc>6) {
        count=(size_t)(argc-6);
        if(count>100) fail("Too many requested analyses");
        for(size_t j=0;j<count;j++) order[j]=f19_index(p,argv[j+6]);
    } else {
        count=aro_project_compile_order(p,order,100);
        if(count>n) fail("Invalid compile order count");
    }
    printf("{\"discovered\":%zu,\"invalid\":[",n);
    size_t invalid[2]={n,SIZE_MAX};
    for(size_t k=0;k<2;k++) {
        AROModule *m=resolved ? aro_project_analyze_module_resolved(p,invalid[k],v)
                              : aro_project_analyze_module(p,invalid[k]);
        if(k) putchar(','); printf("%s",m ? "false" : "true");
        aro_module_free(m);
    }
    printf("],\"results\":[");
    for(size_t j=0;j<count;j++) {
        if(order[j]>=n) fail("Invalid compile order entry");
        AROModule *m=resolved ? aro_project_analyze_module_resolved(p,order[j],v)
                              : aro_project_analyze_module(p,order[j]);
        if(j) putchar(',');
        printf("{\"name\":"); js(aro_project_module_name(p,order[j]));
        printf(",\"module\":");
        if(m) f07_module(m); else printf("null");
        printf(",\"surface\":"); f19_vocab_snapshot(v); putchar('}');
        aro_module_free(m);
    }
    puts("]}"); aro_project_free(p); aro_vocab_free(v); aro_vocab_free(sdk);
    return 0;
}
''')


@pytest.fixture(scope='session')
def f19_probe():
    product = Path.cwd()
    library = build_library(
        ['make', '-j2', 'CFLAGS=-std=c11 -D_GNU_SOURCE -Wall -Wextra -Wpedantic -g -O0', 'debug'],
        library='build/native/libAroFrontend.a', cwd=product,
    )
    with temporary_directory() as directory:
        bridge = compile_bridge(
            F19_BRIDGE, directory, compiler=['cc'], include_dirs=[product / 'include'],
            libraries=[library], ldflags=[str(product / 'tests' / 'stubs.c')],
        )

        def observe(root, *, mode='resolved', initial='', sdk='', remove='', sequence=()):
            result = run_bridge(bridge, [str(root), mode, initial, sdk, str(remove), *sequence])
            return result.json('stdout'), result.text('stderr')

        yield observe


def f19_write_project(root, modules):
    """Create real source-bearing SwiftPM targets from caller-provided source."""
    files = {'Package.swift': f17_manifest('ProjectAnalysis', [('target', n) for n in modules])}
    files.update({f'Sources/{name}/{filename}': source
                  for name, sources in modules.items() for filename, source in sources.items()})
    return write_files(root, files)


def f19_results(observed, names):
    assert observed['discovered'] == len(names), observed
    results = observed['results']
    assert len(results) == len(names), observed
    assert {r['name'] for r in results} == set(names), observed
    return {r['name']: r for r in results}


def f19_analysis(result, root, sources, *, sites=()):
    """Check file identity, actual analyzed trees and exact diagnostic locations."""
    module = result['module']
    assert module is not None, result
    assert module['file_count'] == len(sources), module
    files = module['files']
    assert len(files) == len(sources), module
    expected = {str(root / 'Sources' / result['name'] / name): text for name, text in sources.items()}
    assert {f['name'] for f in files} == set(expected), module
    typed = {}
    for file in files:
        f07_assert_file(file, file['name'], expected[file['name']])
        typed[Path(file['name']).name] = f07_typed_root(file)
    f08_assert_diagnostics(module['errors'], [
        (str(root / 'Sources' / result['name'] / filename), site) for filename, site in sites
    ], 'module')
    return typed


def f19_public_names(result, module):
    surface = f03_surface(result['surface'])
    assert module in surface, surface
    return set(surface[module]['types'])
