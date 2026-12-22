# feature: F09
"""Observe materialized vocabulary names through public queries."""
from contextlib import contextmanager
from pathlib import Path

import pytest

from _helpers import build_library, compile_bridge, run_bridge, temporary_directory
from F03_helpers import F03_BRIDGE

# Reuse the existing byte-preserving C string transport and failure reporting.
F09_BRIDGE = F03_BRIDGE.split('\nint main(', 1)[0] + r'''
static void f09_names(const AROVocab *v) {
    size_t modules=aro_vocab_module_count(v), emitted=0;
    if(modules>1000) die("Module observation bound exceeded");
    putchar('[');
    for(size_t m=0;m<modules;m++) {
        size_t count=aro_vocab_type_count(v,m);
        if(count>1000) die("Type observation bound exceeded");
        for(size_t t=0;t<count;t++) {
            const char *name=aro_vocab_type_name(v,m,t);
            if(!name) die("Counted vocabulary entry has no name");
            if(emitted++) putchar(',');
            js(name);
        }
    }
    putchar(']');
}
int main(int argc,char **argv) {
    if(argc!=3) die("Expected vocabulary and later interface inputs");
    AROVocab *v=aro_vocab_parse(argv[1]);
    if(!v) die("Cannot parse vocabulary");
    printf("{\"before\":"); f09_names(v);
    size_t added=aro_vocab_materialize_referenced_types(v);
    printf(",\"added\":%zu,\"after\":",added); f09_names(v);
    added=aro_vocab_materialize_referenced_types(v);
    printf(",\"repeated_added\":%zu,\"repeated\":",added); f09_names(v);
    size_t added_interface=aro_vocab_add_interface(v,"LaterAddition",argv[2]);
    printf(",\"interface_status\":%zu",added_interface);
    added=aro_vocab_materialize_referenced_types(v);
    printf(",\"later_added\":%zu,\"later\":",added); f09_names(v);
    puts("}"); aro_vocab_free(v); return 0;
}
'''


@contextmanager
def f09_open_materializer():
    product = Path.cwd()
    library = build_library(
        ['make', '-j2', 'CFLAGS=-std=c11 -D_GNU_SOURCE -Wall -Wextra -Wpedantic -g -O0', 'debug'],
        library='build/native/libAroFrontend.a', cwd=product,
    )
    with temporary_directory() as directory:
        bridge = compile_bridge(F09_BRIDGE, directory, compiler=['cc'],
                                include_dirs=[product / 'include'], libraries=[library],
                                ldflags=[str(product / 'tests' / 'stubs.c')])
        def observe(vocabulary, later_interface=""):
            result = run_bridge(bridge, [vocabulary, later_interface]).json('stdout')
            # F03's C transport encodes individual bytes as JSON code points.
            # Decode those bytes strictly; never replace malformed UTF-8.
            for phase in ('before', 'after', 'repeated', 'later'):
                result[phase] = [name.encode('latin1').decode('utf-8')
                                 for name in result[phase]]
            return result
        yield observe


@pytest.fixture(scope='session')
def f09_materializer():
    with f09_open_materializer() as observe:
        yield observe
