# feature: F05
"""Public analysis observations, sharing the existing recursive type reader."""
from pathlib import Path

import pytest

from _helpers import build_library, compile_bridge, run_bridge, temporary_directory
from F04_helpers import F04_BRIDGE

F05_BRIDGE = F04_BRIDGE + r'''
static unsigned f05_visits;
static void f05_token(const AROResult *r, uint32_t index) {
    if(index >= aro_token_count(r)) die("Node token outside token stream");
    const Token *t = aro_tokens(r) + index;
    const Source *s = aro_source(r);
    if((size_t)t->pos + t->len > s->len) die("Token outside source");
    putchar('"');
    for(size_t i=0; i<t->len; i++) printf("\\u%04x", (unsigned char)s->data[t->pos+i]);
    putchar('"');
}
static void f05_tree(const AROResult *r, const ASTNode *n, unsigned depth) {
    if(!n) { printf("null"); return; }
    if(++f05_visits > 10000 || depth > 100) die("Tree observation bound exceeded");
    printf("{\"kind\":"); js(ast_kind_name(n->kind));
    printf(",\"token\":"); f05_token(r,n->tok_idx);
    printf(",\"type\":"); snapshot(n->type,0);
    switch(n->kind) {
    case AST_BINARY_EXPR: case AST_ASSIGN_EXPR: case AST_CAST_EXPR: case AST_UNARY_EXPR:
        printf(",\"op\":"); f05_token(r,n->data.binary.op_tok); break;
    case AST_FUNC_DECL:
        printf(",\"name\":"); f05_token(r,n->data.func.name_tok); break;
    case AST_VAR_DECL: case AST_LET_DECL: case AST_PARAM: case AST_TYPEALIAS_DECL:
    case AST_STRUCT_DECL: case AST_CLASS_DECL: case AST_ENUM_DECL:
    case AST_EXTENSION_DECL: case AST_OPTIONAL_BINDING: case AST_MEMBER_EXPR:
        printf(",\"name\":"); f05_token(r,n->data.var.name_tok); break;
    default: break;
    }
    if(n->kind == AST_CALL_EXPR) {
        printf(",\"callee\":");
        const ASTNode *d=n->data.call.resolved_callee_decl;
        if(!d) printf("null");
        else { printf("{\"kind\":"); js(ast_kind_name(d->kind));
               printf(",\"token\":"); f05_token(r,d->tok_idx); printf("}"); }
    }
    printf(",\"children\":[");
    unsigned count=0;
    for(const ASTNode *c=n->first_child;c;c=c->next_sibling) {
        if(count++) putchar(',');
        f05_tree(r,c,depth+1);
    }
    printf("]}");
}
int main(int argc, char **argv) {
    size_t len=0, cap=4096;
    char *buf=malloc(cap);
    if(!buf) die("Source allocation failed");
    int ch;
    while((ch=getchar())!=EOF) {
        if(len+1==cap) { cap*=2; char *p=realloc(buf,cap); if(!p) die("Source growth failed"); buf=p; }
        buf[len++]=(char)ch;
    }
    if(ferror(stdin)) die("Source read failed");
    buf[len]=0;
    AROResult *r = argc>1 ? aro_analyze_in_module(buf,"scope.swift",(const char *const *)(argv+2),(size_t)(argc-2))
                          : aro_analyze(buf,"scope.swift");
    if(!r) die("Analysis returned no result");
    printf("{\"root\":"); f05_tree(r,aro_root(r),0);
    printf(",\"errors\":[");
    uint32_t count=aro_error_count(r);
    if(count>1000) die("Diagnostic observation bound exceeded");
    for(uint32_t i=0;i<count;i++) {
        if(i) putchar(',');
        printf("{\"message\":"); js(aro_error_message(r,i));
        printf(",\"line\":%u,\"col\":%u,\"start\":%u,\"end\":%u}",
               aro_error_line(r,i),aro_error_col(r,i),
               aro_error_start_offset(r,i),aro_error_end_offset(r,i));
    }
    puts("]}"); aro_result_free(r); free(buf); return 0;
}
'''


@pytest.fixture(scope='session')
def f05_probe():
    product = Path.cwd()
    library = build_library(
        ['make', '-j2', 'CFLAGS=-std=c11 -D_GNU_SOURCE -Wall -Wextra -Wpedantic -g -O0', 'debug'],
        library='build/native/libAroFrontend.a', cwd=product,
    )
    with temporary_directory() as directory:
        bridge = compile_bridge(F05_BRIDGE, directory, compiler=['cc'],
                                include_dirs=[product / 'include'], libraries=[library],
                                ldflags=[str(product / 'tests' / 'stubs.c')])
        def observe(source, external=None):
            args = [] if external is None else ['module', *external]
            return run_bridge(bridge, args, input=source).json('stdout')
        yield observe


def f05_walk(node):
    assert node is not None, 'Missing analysis tree'
    yield node
    for child in node['children']:
        yield from f05_walk(child)


def f05_decl(root, name, kind='var_decl'):
    found = [n for n in f05_walk(root) if n['kind'] == kind and n.get('name') == name]
    assert len(found) == 1, (kind, name, found)
    return found[0]


def f05_clean(observed):
    assert observed['errors'] == [], observed['errors']
    assert observed['root'] is not None
    return observed['root']


def f05_initializer(root, name, expected, kind='var_decl'):
    declaration = f05_decl(root, name, kind)
    assert f05_type_meaning(declaration['type']) == expected, (name, declaration)
    # Public variable child roles: an optional annotation precedes the initializer.
    expressions = [n for n in declaration['children'] if not n['kind'].startswith('type_')]
    assert len(expressions) == 1, declaration
    expression = expressions[0]
    assert f05_type_meaning(expression['type']) == expected, (name, expression)
    return expression


def f05_type_meaning(value):
    """Read component types, omitting labels, generic positions and function effects.

    Those public fields are transported by F04's reader but are not FP-05
    requirements. No expected type or inferred result is constructed here.
    """
    assert value is not None, 'Missing resolved type'
    kind = value[0]
    if kind == 'GENERIC_PARAM':
        return [kind, value[1]]
    if kind in ('OPTIONAL', 'ARRAY', 'SET'):
        return [kind, f05_type_meaning(value[1])]
    if kind == 'DICT':
        return [kind, f05_type_meaning(value[1]), f05_type_meaning(value[2])]
    if kind == 'TUPLE':
        return [kind, [f05_type_meaning(element) for label, element in value[1]]]
    if kind == 'FUNC':
        return [kind, [f05_type_meaning(p) for p in value[1]], f05_type_meaning(value[2])]
    if kind == 'GENERIC_INST':
        return [kind, f05_type_meaning(value[1]), [f05_type_meaning(a) for a in value[2]]]
    return value
