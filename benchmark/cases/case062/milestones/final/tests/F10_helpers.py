# feature: F10
"""Call declaration identity added to the existing public tree/type transport."""
from pathlib import Path

import pytest

from _helpers import build_library, compile_bridge, run_bridge, temporary_directory
from F05_helpers import F05_BRIDGE, f05_walk, f05_initializer

F10_BRIDGE = F05_BRIDGE.rsplit('\nint main(', 1)[0] + r'''
static unsigned f10_visits;
static void f10_bindings(const AROResult *r, const ASTNode *n, unsigned depth) {
    if(!n) die("Missing tree while observing bindings");
    if(++f10_visits>10000 || depth>100) die("Binding observation bound exceeded");
    if(n->kind==AST_CALL_EXPR) {
        sep();
        const ASTNode *d=n->data.call.resolved_callee_decl;
        if(!d) printf("null");
        else {
            if(d->tok_idx>=aro_token_count(r)) die("Callee token outside stream");
            printf("%u",aro_tokens(r)[d->tok_idx].pos);
        }
    }
    for(const ASTNode *c=n->first_child;c;c=c->next_sibling)
        f10_bindings(r,c,depth+1);
}
int main(int argc,char **argv) {
    if(argc!=2 && argc!=3) die("Expected source and optional vocabulary");
    AROVocab *v=NULL;
    if(argc==3) { v=aro_vocab_parse(argv[2]); if(!v) die("Cannot parse vocabulary"); }
    AROResult *r=v ? aro_analyze_with_vocab(argv[1],"calls.swift",v)
                   : aro_analyze(argv[1],"calls.swift");
    if(!r) die("Analysis returned no result");
    printf("{\"root\":"); f05_tree(r,aro_root(r),0);
    printf(",\"bindings\":["); f10_bindings(r,aro_root(r),0);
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
    puts("]}"); aro_result_free(r); if(v) aro_vocab_free(v); return 0;
}
'''


@pytest.fixture(scope='session')
def f10_probe():
    product = Path.cwd()
    library = build_library(
        ['make', '-j2', 'CFLAGS=-std=c11 -D_GNU_SOURCE -Wall -Wextra -Wpedantic -g -O0', 'debug'],
        library='build/native/libAroFrontend.a', cwd=product,
    )
    with temporary_directory() as directory:
        bridge = compile_bridge(F10_BRIDGE, directory, compiler=['cc'],
                                include_dirs=[product / 'include'], libraries=[library],
                                ldflags=[str(product / 'tests' / 'stubs.c')])
        def observe(source, vocabulary=None):
            args = [source] if vocabulary is None else [source, vocabulary]
            result = run_bridge(bridge, args).json('stdout')
            calls = [n for n in f05_walk(result['root']) if n['kind'] == 'call_expr']
            assert len(calls) == len(result['bindings']), result
            for node, position in zip(calls, result['bindings']):
                node['selected_start'] = position
            return result
        yield observe


def f10_call(root, source, name, expected, signature):
    call = f05_initializer(root, name, expected)
    assert call['kind'] == 'call_expr', call
    assert source.count(signature) == 1, signature
    # Function nodes point at the name token, immediately after 'func '.
    start = source.index(signature) + len('func ')
    if call['selected_start'] is not None:
        assert call['selected_start'] == len(source[:start].encode()), call
    return call
