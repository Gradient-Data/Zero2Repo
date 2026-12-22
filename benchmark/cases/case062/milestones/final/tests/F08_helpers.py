# feature: F08
"""Import vocabulary analysis using the existing public tree/type readers."""
from contextlib import contextmanager
from pathlib import Path

import pytest

from _helpers import build_library, compile_bridge, run_bridge, temporary_directory
from F02_helpers import f02_child
from F06_helpers import f06_annotation_source
from F07_helpers import F07_BRIDGE, f07_typed_root, f07_ordered_files

# Keep the exported observation routines, replacing only the probe driver.
F08_BRIDGE = F07_BRIDGE.rsplit('\nint main(', 1)[0] + r'''
static void f08_result(const AROResult *r) {
    if(!r) fail("Analysis returned no result");
    printf("{\"root\":"); visits=0;
    tree(aro_root(r),aro_source(r),aro_tokens(r),aro_token_count(r),0);
    printf(",\"types\":"); f07_type_visits=0; f07_types(aro_root(r),0);
    printf(",\"errors\":[");
    uint32_t count=aro_error_count(r);
    if(count>1000) fail("Diagnostic observation bound exceeded");
    for(uint32_t i=0;i<count;i++) {
        if(i) putchar(',');
        printf("{\"message\":"); js(aro_error_message(r,i));
        printf(",\"line\":%u,\"col\":%u,\"start\":%u,\"end\":%u}",
               aro_error_line(r,i),aro_error_col(r,i),
               aro_error_start_offset(r,i),aro_error_end_offset(r,i));
    }
    printf("]}");
}
int main(int argc,char **argv) {
    if(argc<6 || (argc-4)%2) fail("Expected mode, vocabularies and filename/source pairs");
    AROVocab *v=aro_vocab_parse(argv[2]);
    AROVocab *sdk=aro_vocab_parse(argv[3]);
    if(!v || !sdk) fail("Cannot read vocabulary inputs");
    if(!strcmp(argv[1],"sequence")) {
        printf("{\"results\":[");
        for(int i=4;i<argc;i+=2) {
            if(i>4) putchar(',');
            AROResult *r=aro_analyze_with_vocab(argv[i+1],argv[i],v);
            f08_result(r); aro_result_free(r);
        }
        printf("]}");
    } else if(!strcmp(argv[1],"single")) {
        if(argc!=6) fail("Single-file mode requires one file");
        AROResult *r=aro_analyze_with_vocab(argv[5],argv[4],v);
        f08_result(r); aro_result_free(r);
    } else if(!strcmp(argv[1],"module") || !strcmp(argv[1],"module-late-sdk")) {
        AROModule *m=aro_module_new();
        if(!m) fail("Cannot allocate module");
        printf("{\"vocabulary_status\":%d",aro_module_set_vocabulary(m,v));
        if(*argv[3] && !strcmp(argv[1],"module")) printf(",\"sdk_status\":%d",aro_module_set_sdk_vocabulary(m,sdk));
        printf(",\"add_status\":[");
        for(int i=4;i<argc;i+=2) {
            if(i>4) putchar(',');
            printf("%d",aro_module_add_file(m,argv[i+1],argv[i]));
        }
        printf("]");
        if(*argv[3] && !strcmp(argv[1],"module-late-sdk"))
            printf(",\"sdk_status\":%d",aro_module_set_sdk_vocabulary(m,sdk));
        printf(",\"status\":%d,\"module\":",aro_module_analyze(m));
        f07_module(m); putchar('}'); aro_module_free(m);
    } else fail("Unknown analysis mode");
    putchar('\n'); aro_vocab_free(v); aro_vocab_free(sdk); return 0;
}
'''


@contextmanager
def f08_open_probe():
    product = Path.cwd()
    library = build_library(
        ['make', '-j2', 'CFLAGS=-std=c11 -D_GNU_SOURCE -Wall -Wextra -Wpedantic -g -O0', 'debug'],
        library='build/native/libAroFrontend.a', cwd=product,
    )
    with temporary_directory() as directory:
        bridge = compile_bridge(F08_BRIDGE, directory, compiler=['cc'],
                                include_dirs=[product / 'include'], libraries=[library],
                                ldflags=[str(product / 'tests' / 'stubs.c')])
        def observe(mode, files, vocabulary, *, sdk=''):
            args = [mode, vocabulary, sdk, *(part for file in files for part in file)]
            return run_bridge(bridge, args).json('stdout')
        yield observe


@pytest.fixture(scope='session')
def f08_probe():
    with f08_open_probe() as observe:
        yield observe


def f08_vocabulary(modules):
    """Serialize caller-authored type records in the public portable syntax."""
    return 'arovocab 1\n' + ''.join(
        f'module {module} {len(types)}\n' + ''.join(f'{kind} {name}\n' for kind, name in types)
        for module, types in modules.items()
    )


def f08_annotations(prefix, names):
    source, sites = f06_annotation_source(names)
    line_offset = prefix.count('\n')
    byte_offset = len(prefix.encode())
    return prefix + source, {
        (line + line_offset, col, start + byte_offset, end + byte_offset): name
        for (line, col, start, end), name in sites.items()
    }


def f08_observe(f08_probe, mode, files, vocabulary, *, sdk='', diagnosed=False):
    observed = f08_probe(mode, files, vocabulary, sdk=sdk)
    if mode == 'single':
        assert len(files) == 1
        return [f07_typed_root(observed)], observed['errors']
    assert observed['vocabulary_status'] == 0
    if sdk:
        assert observed['sdk_status'] == 0
    assert observed['add_status'] == [0] * len(files)
    assert observed['status'] == (1 if diagnosed else 0), observed
    module = observed['module']
    assert module['file_count'] == len(files)
    roots = []
    for (filename, source), file in zip(files, f07_ordered_files(module, files)):
        assert file['name'] == filename
        roots.append(f07_typed_root(file))
    return roots, module['errors']


def f08_assert_named(root, names, indices=None):
    if indices is None:
        indices = range(len(names))
    for index in indices:
        name = names[index]
        declaration = f02_child(root, 'AST_VAR_DECL', f'item{index}')
        annotation = f02_child(declaration, 'AST_TYPE_IDENT')
        assert annotation['token'] == name
        assert annotation['type'] == ['NAMED', name]
        assert declaration['type'] == ['NAMED', name]


def f08_assert_diagnostics(errors, expected, mode):
    """Match public ranges, never infer a diagnostic category from prose."""
    assert len(errors) == len(expected), errors
    remaining = list(expected)
    for diagnostic in errors:
        matches = []
        for index, (filename, (line, col, start, end)) in enumerate(remaining):
            if diagnostic['line'] != line or (mode != 'single' and diagnostic['file'] != filename):
                continue
            left = diagnostic['col']
            length = diagnostic['end'] - diagnostic['start'] if mode == 'single' else diagnostic['length']
            if 1 <= left < left + length <= col + end - start and left + length > col:
                if mode == 'single':
                    assert diagnostic['start'] == start - col + left, diagnostic
                matches.append(index)
        assert len(matches) == 1, (diagnostic, remaining)
        remaining.pop(matches[0])
        assert isinstance(diagnostic['message'], str) and diagnostic['message'], diagnostic
    assert not remaining
