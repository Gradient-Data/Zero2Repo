# feature: F12
"""Generic constraint fields added to the existing public analysis transport."""
from contextlib import contextmanager
from pathlib import Path

import pytest

from _helpers import build_library, compile_bridge, run_bridge, temporary_directory
from F05_helpers import F05_BRIDGE, f05_walk

F12_EXTRA = r'''
static unsigned f12_visits;
static void f12_fields(const AROResult *r, const ASTNode *n, unsigned depth) {
    if(!n || ++f12_visits>10000 || depth>100) die("Generic observation bound exceeded");
    sep(); printf("{\"constraints\":[");
    const TypeInfo *t=n->type;
    if(t && t->kind==TY_GENERIC_PARAM) {
        if(t->param.constraint_count>256) die("Constraint observation bound exceeded");
        if(t->param.constraint_count && !t->param.constraints) die("Missing constraints");
        for(uint32_t i=0;i<t->param.constraint_count;i++) {
            if(i) putchar(',');
            const TypeConstraint *c=&t->param.constraints[i];
            printf("{\"kind\":");
            switch(c->kind) {
#define C(x) case TC_##x: js(#x); break
                C(CONFORMANCE); C(SUPERCLASS); C(SAME_TYPE);
                C(SUPPRESSED); C(SAME_TYPE_ASSOC);
#undef C
                default: die("Unknown constraint kind");
            }
            if(c->kind==TC_CONFORMANCE) {
                printf(",\"protocol\":"); js(c->protocol_name);
            } else if(c->kind==TC_SUPERCLASS || c->kind==TC_SAME_TYPE) {
                printf(",\"rhs\":"); snapshot(c->rhs_type,0);
            }
            putchar('}');
        }
    }
    putchar(']');
    if(n->kind==AST_PROTOCOL_DECL || n->kind==AST_PROTOCOL_REQ) {
        printf(",\"name\":"); f05_token(r,n->kind==AST_PROTOCOL_REQ ? n->tok_idx : n->data.var.name_tok);
    }
    if(n->kind==AST_PROTOCOL_REQ)
        printf(",\"associated\":%d",!!(n->modifiers & MOD_PROTOCOL_ASSOC_TYPE));
    if(n->kind==AST_BINARY_EXPR) {
        printf(",\"op\":");
        if(n->data.binary.op_tok) f05_token(r,n->data.binary.op_tok);
        else printf("null");
    }
    putchar('}');
    for(const ASTNode *c=n->first_child;c;c=c->next_sibling) f12_fields(r,c,depth+1);
}
'''
_f12_prefix, _f12_main = F05_BRIDGE.split('\nint main(', 1)
_f12_hook = '    printf(",\\\"errors\\\":[");'
assert _f12_main.count(_f12_hook) == 1
F12_BRIDGE = _f12_prefix + F12_EXTRA + '\nint main(' + _f12_main.replace(
    _f12_hook,
    '    printf(",\\\"generic_fields\\\":["); f12_fields(r,aro_root(r),0); putchar(\']\');\n' + _f12_hook,
)


@contextmanager
def f12_open_probe():
    product = Path.cwd()
    library = build_library(
        ['make', '-j2', 'CFLAGS=-std=c11 -D_GNU_SOURCE -Wall -Wextra -Wpedantic -g -O0', 'debug'],
        library='build/native/libAroFrontend.a', cwd=product,
    )
    with temporary_directory() as directory:
        bridge = compile_bridge(F12_BRIDGE, directory, compiler=['cc'],
                                include_dirs=[product / 'include'], libraries=[library],
                                ldflags=[str(product / 'tests' / 'stubs.c')])
        def observe(source):
            result = run_bridge(bridge, input=source).json('stdout')
            nodes = list(f05_walk(result['root']))
            fields = result.pop('generic_fields')
            assert len(nodes) == len(fields), result
            for node, extra in zip(nodes, fields):
                node.update(extra)
            return result
        yield observe


@pytest.fixture(scope='session')
def f12_probe():
    with f12_open_probe() as observe:
        yield observe


def f12_child(parent, kind, name=None):
    matches = [n for n in parent['children'] if n['kind'] == kind
               and (name is None or n.get('name', n['token']) == name)]
    assert len(matches) == 1, (kind, name, parent)
    return matches[0]


def f12_constraints(node):
    """Read active public fields without imposing constraint storage order."""
    result = set()
    for constraint in node['constraints']:
        kind = constraint['kind']
        if kind == 'CONFORMANCE':
            result.add((kind, constraint['protocol']))
        elif kind in ('SUPERCLASS', 'SAME_TYPE'):
            rhs = constraint['rhs']
            assert rhs is not None, constraint
            result.add((kind, tuple(rhs)))
        else:
            raise AssertionError(f'Unexpected constraint in this declaration: {constraint}')
    return result
