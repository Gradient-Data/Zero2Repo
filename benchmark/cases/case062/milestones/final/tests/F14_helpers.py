# feature: F14
"""Wrapper metadata added to the existing public tree and type transport."""
from contextlib import contextmanager
from pathlib import Path

import pytest

from _helpers import build_library, compile_bridge, run_bridge, temporary_directory
from F05_helpers import F05_BRIDGE

F14_BRIDGE = '#define main f14_unused_main\n' + F05_BRIDGE + r'''
#undef main
static unsigned f14_visits;
static void f14_metadata(const AROResult *r, const ASTNode *n, unsigned depth) {
    if(!n) die("Missing tree while observing wrapper metadata");
    if(++f14_visits>10000 || depth>100) die("Metadata observation bound exceeded");
    if(n->kind==AST_VAR_DECL || n->kind==AST_LET_DECL) {
        sep();
        printf("{\"name\":"); f05_token(r,n->data.var.name_tok);
        printf(",\"has_wrapper\":%u,\"wrapper\":",!!n->data.var.has_wrapper);
        if(n->data.var.has_wrapper) f05_token(r,n->data.var.wrapper_type_tok);
        else printf("null");
        putchar('}');
    }
    for(const ASTNode *c=n->first_child;c;c=c->next_sibling)
        f14_metadata(r,c,depth+1);
}
int main(int argc, char **argv) {
    if(argc!=2) die("Expected source argument");
    AROResult *r=aro_analyze(argv[1],"wrappers.swift");
    if(!r) die("Analysis returned no result");
    printf("{\"root\":"); f05_tree(r,aro_root(r),0);
    printf(",\"metadata\":["); f14_metadata(r,aro_root(r),0);
    printf("],\"errors\":[");
    uint32_t count=aro_error_count(r);
    if(count>1000) die("Diagnostic observation bound exceeded");
    for(uint32_t i=0;i<count;i++) {
        if(i) putchar(',');
        printf("{\"message\":"); js(aro_error_message(r,i));
        printf(",\"line\":%u,\"col\":%u,\"start\":%u,\"end\":%u}",
               aro_error_line(r,i),aro_error_col(r,i),
               aro_error_start_offset(r,i),aro_error_end_offset(r,i));
    }
    puts("]}"); aro_result_free(r); return 0;
}
'''


@contextmanager
def f14_open_probe():
    product = Path.cwd()
    library = build_library(
        ['make', '-j2', 'CFLAGS=-std=c11 -D_GNU_SOURCE -Wall -Wextra -Wpedantic -g -O0', 'debug'],
        library='build/native/libAroFrontend.a', cwd=product,
    )
    with temporary_directory() as directory:
        bridge = compile_bridge(F14_BRIDGE, directory, compiler=['cc'],
                                include_dirs=[product / 'include'], libraries=[library],
                                ldflags=[str(product / 'tests' / 'stubs.c')])
        def observe(source):
            return run_bridge(bridge, [source]).json('stdout')
        yield observe


@pytest.fixture(scope='session')
def f14_probe():
    with f14_open_probe() as observe:
        yield observe


def f14_wrapper(observed, name):
    matches = [entry for entry in observed['metadata'] if entry['name'] == name]
    assert len(matches) == 1, (name, matches)
    return matches[0]
