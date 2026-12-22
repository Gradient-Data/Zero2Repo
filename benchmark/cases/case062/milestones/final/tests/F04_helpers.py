# feature: F04
"""Caller-owned public type construction and lossless public-result transport."""
from pathlib import Path
import re

import pytest

from _helpers import build_library, c_bytes, compile_bridge, run_bridge, temporary_directory

F04_SCALARS = {
    'VOID': 'Void', 'BOOL': 'Bool', 'INT': 'Int',
    'INT8': 'Int8', 'INT16': 'Int16', 'INT32': 'Int32', 'INT64': 'Int64',
    'UINT': 'UInt', 'UINT8': 'UInt8', 'UINT16': 'UInt16',
    'UINT32': 'UInt32', 'UINT64': 'UInt64', 'FLOAT': 'Float', 'DOUBLE': 'Double',
    'STRING': 'String', 'CHARACTER': 'Character', 'SUBSTRING': 'Substring',
    'DATA': 'Data', 'JSONENCODER': 'JSONEncoder', 'JSONDECODER': 'JSONDecoder',
}


def f04_cstr(value):
    # Each occurrence has distinct caller-owned storage: names are text, not handles.
    return 'NULL' if value is None else '(char[]){' + c_bytes(value)[0] + '}'


class F04Types:
    """Translate explicit test inputs to C aggregates, not product results."""
    def __init__(self):
        self.lines = []
        self.count = 0

    def add(self, spec):
        if spec is None:
            return 'NULL'
        n = f't{self.count}'
        self.count += 1
        kind, *parts = spec
        fields = [f'.kind=TY_{kind}']
        if kind in ('OPTIONAL', 'ARRAY', 'SET', 'METATYPE'):
            fields += [f'.inner={self.add(parts[0])}']
        elif kind == 'NAMED':
            fields += [f'.named.name={f04_cstr(parts[0])}']
        elif kind == 'GENERIC_PARAM':
            fields += [f'.param.name={f04_cstr(parts[0])}', f'.param.index={parts[1]}']
        elif kind == 'ASSOC_REF':
            fields += [f'.assoc_ref.param_name={f04_cstr(parts[0])}',
                       f'.assoc_ref.assoc_name={f04_cstr(parts[1])}']
        elif kind == 'DICT':
            fields += [f'.dict.key={self.add(parts[0])}', f'.dict.value={self.add(parts[1])}']
        elif kind in ('TUPLE', 'FUNC', 'GENERIC_INST', 'PROTOCOL_COMPOSITION'):
            if kind == 'TUPLE':
                values = [value for label, value in parts[0]]
                labels = ','.join(f04_cstr(label) for label, value in parts[0])
                if values:
                    self.lines.append(f'const char *{n}_labels[]={{ {labels} }};')
                fields += [f'.tuple.labels={n + "_labels" if values else "NULL"}']
                field, count_field = 'tuple.elems', 'tuple.elem_count'
            elif kind == 'FUNC':
                values = parts[0]
                fields += [f'.func.ret={self.add(parts[1])}', f'.func.is_async={int(parts[2])}',
                           f'.func.throws={int(parts[3])}']
                field, count_field = 'func.params', 'func.param_count'
            elif kind == 'GENERIC_INST':
                fields += [f'.generic.base={self.add(parts[0])}']
                values = parts[1]
                field, count_field = 'generic.args', 'generic.arg_count'
            else:
                values = parts[0]
                field, count_field = 'composition.protocols', 'composition.protocol_count'
            refs = [self.add(value) for value in values]
            if refs:
                self.lines.append(f'TypeInfo *{n}_items[]={{ {",".join(refs)} }};')
            fields += [f'.{field}={n + "_items" if refs else "NULL"}', f'.{count_field}={len(refs)}']
        elif kind not in F04_SCALARS:
            raise ValueError(f'Unsupported input type: {kind}')
        self.lines.append(f'TypeInfo {n}={{ {",".join(fields)} }};')
        return '&' + n

    def source(self):
        return '\n'.join(self.lines)


F04_BRIDGE = r'''
#include "aro.h"
#include <stdlib.h>
#include <string.h>
static void die(const char *s) { fprintf(stderr,"%s\n",s); exit(2); }
static void js(const char *s) {
    if(!s) { printf("null"); return; }
    putchar('"');
    for(;*s;s++) printf("\\u%04x",(unsigned char)*s);
    putchar('"');
}
static int emitted=0;
static void sep(void) { if(emitted++) putchar(','); }
static void number(int v) { sep(); printf("%d",v); }
static void text_result(const char *s) { sep(); js(s); }
static void kind(TypeKind k) {
    switch(k) {
#define K(x) case TY_##x: js(#x); return
    K(VOID); K(BOOL); K(INT); K(INT8); K(INT16); K(INT32); K(INT64);
    K(UINT); K(UINT8); K(UINT16); K(UINT32); K(UINT64); K(FLOAT); K(DOUBLE);
    K(STRING); K(CHARACTER); K(SUBSTRING); K(DATA); K(JSONENCODER); K(JSONDECODER);
    K(OPTIONAL); K(ARRAY); K(SET); K(DICT); K(TUPLE); K(FUNC); K(NAMED);
    K(METATYPE); K(GENERIC_PARAM); K(GENERIC_INST); K(ASSOC_REF); K(PROTOCOL_COMPOSITION);
#undef K
    default: die("Unexpected public type kind");
    }
}
static void snapshot(const TypeInfo *t, unsigned depth) {
    if(!t) { printf("null"); return; }
    if(depth>64) die("Type observation depth exceeded");
    putchar('['); kind(t->kind);
#define CHILD(x) snapshot((x),depth+1)
    switch(t->kind) {
    case TY_OPTIONAL: case TY_ARRAY: case TY_SET: case TY_METATYPE:
        putchar(','); CHILD(t->inner); break;
    case TY_NAMED: putchar(','); js(t->named.name); break;
    case TY_GENERIC_PARAM: putchar(','); js(t->param.name); printf(",%u",t->param.index); break;
    case TY_ASSOC_REF: putchar(','); js(t->assoc_ref.param_name); putchar(','); js(t->assoc_ref.assoc_name); break;
    case TY_DICT: putchar(','); CHILD(t->dict.key); putchar(','); CHILD(t->dict.value); break;
    case TY_TUPLE:
        if(t->tuple.elem_count>256) die("Tuple observation bound exceeded");
        printf(",[");
        for(size_t i=0;i<t->tuple.elem_count;i++) {
            if(i) putchar(','); putchar('[');
            js(t->tuple.labels ? t->tuple.labels[i] : NULL); putchar(',');
            CHILD(t->tuple.elems[i]); putchar(']');
        }
        putchar(']'); break;
    case TY_FUNC:
        if(t->func.param_count>256) die("Function observation bound exceeded");
        printf(",[");
        for(size_t i=0;i<t->func.param_count;i++) { if(i) putchar(','); CHILD(t->func.params[i]); }
        printf("],"); CHILD(t->func.ret); printf(",%d,%d",!!t->func.is_async,!!t->func.throws); break;
    case TY_GENERIC_INST:
        if(t->generic.arg_count>256) die("Generic observation bound exceeded");
        putchar(','); CHILD(t->generic.base); printf(",[");
        for(size_t i=0;i<t->generic.arg_count;i++) { if(i) putchar(','); CHILD(t->generic.args[i]); }
        putchar(']'); break;
    case TY_PROTOCOL_COMPOSITION:
        if(t->composition.protocol_count>256) die("Composition observation bound exceeded");
        printf(",[");
        for(size_t i=0;i<t->composition.protocol_count;i++) { if(i) putchar(','); CHILD(t->composition.protocols[i]); }
        putchar(']'); break;
    default: break;
    }
#undef CHILD
    putchar(']');
}
static void type_result(const TypeInfo *t) { sep(); snapshot(t,0); }
static void description(const TypeInfo *t) {
    char buf[4096]={0}; type_to_string(t,buf,sizeof(buf));
    text_result(buf);
}
static void compare(const TypeInfo *a,const TypeInfo *b) {
    number(!!type_equal(a,b)); number(!!type_equal_deep(a,b));
}
static void relationship(const ConformanceTable *ct,const char *t,const char *p,
                         const void *one,const void *two) {
    number(!!conformance_table_has(ct,t,p));
    const void *condition=conformance_table_get_where(ct,t,p);
    /* Preserve NULL and distinguish both supplied handles from unexpected ones. */
    number(!condition ? 0 : condition==one ? 1 : condition==two ? 2 : 3);
}
'''


@pytest.fixture(scope='session')
def f04_probe():
    product = Path.cwd()
    library = build_library(
        ['make', '-j2', 'CFLAGS=-std=c11 -D_GNU_SOURCE -Wall -Wextra -Wpedantic -g -O0', 'debug'],
        library='build/native/libAroFrontend.a', cwd=product,
    )
    def observe(body):
        with temporary_directory() as directory:
            source = F04_BRIDGE + '\nint main(void) { putchar(\'[\');\n' + body + '\nputs("]"); return 0; }\n'
            bridge = compile_bridge(source, directory, compiler=['cc'],
                                    include_dirs=[product / 'include'], libraries=[library],
                                    ldflags=[str(product / 'tests' / 'stubs.c')])
            return run_bridge(bridge).json('stdout')
    return observe


def f04_description_tokens(text):
    """Read the complete description grammar, ignoring only token spacing.

    Tokens carry names, tuple labels, ordered components, postfix ?, generic
    brackets, metatype/associated suffixes, composition &, and function effects.
    Comparing the complete token sequence to a well-formed expected description
    also checks the syntax, without pinning whitespace or searching free prose.
    """
    assert isinstance(text, str), text
    tokens = []
    pattern = re.compile(r'\s+|->|[A-Za-z_][A-Za-z_0-9]*|[\[\]()<>,:.?&]')
    position = 0
    while position < len(text):
        match = pattern.match(text, position)
        assert match is not None, (position, text)
        token = match.group()
        if not token.isspace():
            tokens.append(token)
        position = match.end()
    return tokens
