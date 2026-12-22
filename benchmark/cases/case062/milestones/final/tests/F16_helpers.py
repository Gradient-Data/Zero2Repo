# feature: F16
"""Public export transport and independent readers for the three dump grammars."""
from contextlib import contextmanager
from decimal import Decimal
import json
from pathlib import Path
import re

import pytest

from _helpers import build_library, compile_bridge, run_bridge, temporary_directory
from F02_helpers import F02_BRIDGE
from F05_helpers import F05_BRIDGE

# Reuse F02's source/token/tree observer, including its traversal bounds.
F16_BRIDGE = ('#define main f16_unused_f02_main\n' + F02_BRIDGE
              + '\n#undef main\n#define main f16_unused_f05_main\n' + F05_BRIDGE
              + '\n#undef main\n') + r'''
static void f16_ranges(const ASTNode *n, unsigned depth) {
    if(!n) { printf("null"); return; }
    if(depth>150) fail("Tree range observation depth exceeded");
    printf("[%u,%u,[",n->tok_idx,n->tok_end);
    unsigned count=0;
    for(const ASTNode *c=n->first_child;c;c=c->next_sibling) {
        if(count++) putchar(',');
        if(count>10000) fail("Tree range observation width exceeded");
        f16_ranges(c,depth+1);
    }
    printf("]]" );
}
static void f16_snapshot(AROResult *r) {
    printf("{\"analysis\":"); result(r);
    printf(",\"typed_tree\":"); f05_visits=0; f05_tree(r,aro_root(r),0);
    printf(",\"ranges\":"); f16_ranges(aro_root(r),0);
    printf(",\"diagnostics\":[");
    uint32_t count=aro_error_count(r);
    if(count>10000) fail("Diagnostic observation bound exceeded");
    for(uint32_t i=0;i<count;i++) {
        if(i) putchar(',');
        const char *m=aro_error_message(r,i);
        printf("{\"message\":"); string(m,m ? strlen(m) : 0);
        printf(",\"line\":%u,\"col\":%u,\"start\":%u,\"end\":%u}",
               aro_error_line(r,i),aro_error_col(r,i),
               aro_error_start_offset(r,i),aro_error_end_offset(r,i));
    }
    printf("]}");
}
int main(int argc, char **argv) {
    if(argc!=3) fail("Expected source and format arguments");
    AROResult *r=aro_analyze(argv[1],"export.swift");
    if(!r) fail("Analysis returned no result");
    void (*streams[])(const AROResult *, FILE *)={aro_dump_json,aro_dump_text,aro_dump_sexpr};
    char *(*strings[])(const AROResult *)={aro_dump_json_string,aro_dump_text_string,aro_dump_sexpr_string};
    const char *names[]={"json","text","sexpr"};
    AROResult *prior=aro_analyze("let priorExport = 101\n","prior.swift");
    if(!prior) fail("Prior analysis returned no result");
    /* Caller ownership lasts until aro_free, across result destruction and
       other export calls. No allocation address or rendering route is fixed. */
    char *held[3]={NULL,NULL,NULL}, *saved[3]={NULL,NULL,NULL};
    int lifetime=!strcmp(argv[2],"all");
    for(int i=0;i<3;i++) {
        char *text=strings[i](prior);
        if(!text) fail("Prior export returned no text");
        if(lifetime) {
            held[i]=text; saved[i]=strdup(text);
            if(!saved[i]) fail("Cannot save caller export");
        } else aro_free(text);
    }
    aro_result_free(prior);
    printf("{\"before\":"); f16_snapshot(r);
    printf(",\"exports\":[");
    unsigned emitted=0;
    for(int i=0;i<3;i++) {
        if(strcmp(argv[2],"all") && strcmp(argv[2],names[i])) continue;
        for(int route=0;route<2;route++) {
            if(emitted++) putchar(',');
            char *buf=NULL; size_t size=0;
            if(route==0) {
                FILE *out=open_memstream(&buf,&size);
                if(!out) fail("Cannot open caller output stream");
                streams[i](r,out);
                if(fclose(out)!=0) fail("Cannot close caller output stream");
            } else {
                buf=strings[i](r);
                if(buf) size=strlen(buf);
            }
            printf("{\"format\":\"%s\",\"route\":\"%s\",\"text\":",names[i],route ? "string" : "stream");
            string(buf,size);
            if(route) aro_free(buf); else free(buf);
            printf(",\"after\":"); f16_snapshot(r); putchar('}');
        }
    }
    if(!emitted) fail("Unknown export format");
    if(lifetime) for(int i=0;i<3;i++) {
        if(memcmp(held[i],saved[i],strlen(saved[i])+1))
            fail("Still-owned export overwritten");
        aro_free(held[i]); free(saved[i]);
    }
    printf("],\"missing\":{");
    for(int i=0;i<3;i++) {
        if(i) putchar(',');
        char *buf=strings[i](NULL);
        printf("\"%s\":",names[i]); string(buf,buf ? strlen(buf) : 0);
        aro_free(buf);
    }
    printf("}}\n");
    aro_result_free(r); return 0;
}
'''


@contextmanager
def f16_open_probe():
    product = Path.cwd()
    library = build_library(
        ['make', '-j2', 'CFLAGS=-std=c11 -D_GNU_SOURCE -Wall -Wextra -Wpedantic -g -O0', 'debug'],
        library='build/native/libAroFrontend.a', cwd=product,
    )
    with temporary_directory() as directory:
        bridge = compile_bridge(
            F16_BRIDGE, directory, compiler=['cc'], include_dirs=[product / 'include'],
            libraries=[library], cflags=['-std=c11', '-D_GNU_SOURCE'],
            ldflags=[str(product / 'tests' / 'stubs.c')],
        )

        def observe(source, format='all'):
            observed = run_bridge(bridge, [source, format]).json('stdout')
            # F02's JSON transport encodes each byte, not each Unicode code point.
            for exported in observed['exports']:
                if exported['text'] is not None:
                    exported['text'] = exported['text'].encode('latin1').decode('utf-8')
            return observed

        yield observe


@pytest.fixture(scope='session')
def f16_probe():
    with f16_open_probe() as observe:
        yield observe


def f16_node(kind, *children, **payload):
    return {'kind': kind, 'children': list(children), **payload}


def f16_json(text):
    def reject_constant(value):
        raise ValueError(f'Non-JSON constant: {value}')

    def node(value, depth=0):
        assert depth < 150, 'Export exceeded reader depth bound'
        assert isinstance(value, dict) and isinstance(value['kind'], str), value
        # Leaves may omit children; this is the published JSON output shape.
        children = value.get('children', [])
        assert isinstance(children, list), value
        payload = {'value': value['value']} if 'value' in value else {}
        return f16_node(value['kind'], *(node(c, depth + 1) for c in children), **payload)

    return node(json.loads(text, parse_constant=reject_constant))


def f16_text(text):
    """Read two-space indentation and raw parenthesized payloads on one line.

    Unlike JSON/S-expressions, the original text format does not escape raw
    payloads. This reader intentionally accepts only unambiguous single-line
    inputs; it does not infer a grammar for embedded newlines.
    """
    # aro_dump_text: each node record is followed by a newline.
    assert text.endswith('\n'), 'Missing final record newline'
    roots, stack = [], []
    for line in text.splitlines():
        match = re.fullmatch(r'( *)([a-z_]+)(?:\((.*)\))?', line)
        assert match is not None, ('Malformed text node', line)
        spaces, kind, payload = match.groups()
        assert len(spaces) % 2 == 0, ('Invalid indentation', line)
        depth = len(spaces) // 2
        assert depth <= len(stack), ('Skipped tree level', line)
        fields = {}
        if payload is not None:
            if kind == 'integer_literal_expr':
                payload = Decimal(payload)
                assert payload.is_finite() and payload == payload.to_integral_value()
                payload = int(payload)
            elif kind == 'float_literal_expr':
                payload = float(payload)
            elif kind == 'boolean_literal_expr':
                payload = json.loads(payload)
            fields['value'] = payload
        current = f16_node(kind, **fields)
        if depth:
            stack[depth - 1]['children'].append(current)
        else:
            roots.append(current)
        stack[depth:] = [current]
    assert len(roots) == 1, ('Expected one tree', roots)
    return roots[0]


def f16_sexpr(text):
    """Parse (kind [JSON scalar] child...) with arbitrary inter-token space."""
    decoder = json.JSONDecoder()
    position = 0

    def space():
        nonlocal position
        start = position
        while position < len(text) and text[position].isspace():
            position += 1
        return position > start

    def node(depth=0):
        nonlocal position
        assert depth < 150, 'Export exceeded reader depth bound'
        space()
        assert text[position:position + 1] == '(', ('Expected node', position)
        position += 1
        space()
        match = re.match(r'[a-z_]+', text[position:])
        assert match is not None, ('Missing node kind', position)
        kind = match.group()
        position += len(kind)
        separated = space()
        fields = {}
        if position < len(text) and text[position] not in '()':
            assert separated, ('Missing payload separator', position)
            fields['value'], position = decoder.raw_decode(text, position)
            separated = space()
        children = []
        while text[position:position + 1] == '(':
            # aro_dump_sexpr requires inter-token whitespace, without fixing
            # its quantity or whether it contains line breaks.
            assert separated, ('Missing child separator', position)
            children.append(node(depth + 1))
            separated = space()
        assert text[position:position + 1] == ')', ('Missing node close', position)
        position += 1
        return f16_node(kind, *children, **fields)

    root = node()
    space()
    assert position == len(text), ('Trailing data', text[position:])
    return root


F16_READERS = {'json': f16_json, 'text': f16_text, 'sexpr': f16_sexpr}


def f16_examples():
    """Explicit source/output examples observed on the original implementation.

    Contents exercise names, full-width integers, bounded float error, and
    both wide and deeply nested trees without adding collected test cases.
    """
    for name, count, scale, factor, active, title, values in [
        ('Parcel', 4294967319, 1.23456789, 3, False, 'cargo', (9, 4)),
        ('Crate', 61, 0.000123456789, 7, True, 'box (north)', (12, 5)),
    ]:
        source = f'''struct {name} {{
 let count = {count}
 var scale: Double = {scale}
 func adjust(_ amount: Int) -> Int {{
  return amount * {factor} + count
 }}
}}
let zero = 0.0
let active = {str(active).lower()}
let title = "{title}"
var series = [{values[0]}, {values[1]}]
'''
        n = f16_node
        expected = n('source_file',
            n('struct_decl', n('brace_stmt',
                n('var_decl', n('integer_literal_expr', value=count), value='count'),
                n('var_decl', n('type_ident', value='Double'),
                  n('float_literal_expr', value=scale), value='scale'),
                n('func_decl',
                  n('parameter', n('type_ident', value='Int'), value='amount'),
                  n('type_ident', value='Int'),
                  n('brace_stmt', n('return_stmt',
                    n('binary_expr',
                      n('binary_expr', n('unresolved_decl_ref_expr', value='amount'),
                        n('integer_literal_expr', value=factor), value='*'),
                      n('unresolved_decl_ref_expr', value='count'), value='+'))),
                  value='adjust')), value=name),
            n('var_decl', n('float_literal_expr', value=0.0), value='zero'),
            n('var_decl', n('boolean_literal_expr', value=active), value='active'),
            n('var_decl', n('string_literal_expr', value=f'"{title}"'), value='title'),
            n('var_decl', n('array_expr', *(n('integer_literal_expr', value=v)
                                          for v in values)), value='series'))
        yield source, expected

    n = f16_node
    nested = n('integer_literal_expr', value=19)
    expression = '19'
    for value in range(2, 15):
        expression = f'{value} + ({expression})'
        nested = n('binary_expr', n('integer_literal_expr', value=value),
                   n('paren_expr', nested), value='+')
    source = ('class Shipment { let delta = -7; let action = { return 11 } }\n'
              'let wide = [' + ', '.join(str(v) for v in range(11, 22)) + ']\n'
              'let deep = ' + expression + '\n'
              'enum Mode { case on, off }\n'
              'protocol Shape {}\n'
              'func tally(_ start: Int) -> Int {\n var total = start\n total = total * 3\n total -= 5\n return total\n}\n')
    ref = lambda name: n('unresolved_decl_ref_expr', value=name)
    expected = n('source_file',
        n('class_decl', n('brace_stmt',
          n('var_decl', n('prefix_unary_expr', n('integer_literal_expr', value=7), value='-'), value='delta'),
          n('var_decl', n('closure_expr', n('return_stmt', n('integer_literal_expr', value=11))), value='action')),
          value='Shipment'),
        n('var_decl', n('array_expr', *(n('integer_literal_expr', value=v) for v in range(11, 22))), value='wide'),
        n('var_decl', nested, value='deep'),
        # Enumeration, element and protocol names and assignment operators are
        # declared names and operators the tree represents (FP-16.01).
        n('enum_decl', n('brace_stmt', n('enum_case_decl',
          n('enum_element_decl', value='on'), n('enum_element_decl', value='off'))),
          value='Mode'),
        n('protocol_decl', value='Shape'),
        n('func_decl',
          n('parameter', n('type_ident', value='Int'), value='start'),
          n('type_ident', value='Int'),
          n('brace_stmt',
            n('var_decl', ref('start'), value='total'),
            n('expr_stmt', n('assign_expr', ref('total'),
              n('binary_expr', ref('total'), n('integer_literal_expr', value=3), value='*'),
              value='=')),
            n('expr_stmt', n('assign_expr', ref('total'), n('integer_literal_expr', value=5),
              value='-=')),
            n('return_stmt', ref('total'))),
          value='tally'))
    yield source, expected


def f16_escaped_example():
    # Actual control characters, UTF-8 and Swift escape sequences all belong to
    # the source lexeme; export does not evaluate a Swift string's contents.
    literal = '"""\n雪 café \\"quote\\" \\\\ tab\t cr\r back\b form\f low\x01\n"""'
    return ('let label = ' + literal + '\n',
            f16_node('source_file', f16_node('var_decl',
                f16_node('string_literal_expr', value=literal), value='label')))


def f16_exports(observed, format):
    exports = observed['exports']
    assert [(e['format'], e['route']) for e in exports] == [
        (format, 'stream'), (format, 'string')]
    for exported in exports:
        assert isinstance(exported['text'], str), exported
        yield F16_READERS[format](exported['text'])


def f16_assert_content(actual, expected):
    """Check scalars as well as ordered structure, without pinning formatting."""
    assert actual['kind'] == expected['kind'], (actual, expected)
    if 'value' in expected:
        assert 'value' in actual, ('Missing payload', expected, actual)
        value = expected['value']
        if isinstance(value, bool):
            assert type(actual['value']) is bool, actual
        elif isinstance(value, (int, float)):
            assert type(actual['value']) in (int, float), actual
        else:
            assert isinstance(actual['value'], str), actual
        if isinstance(value, float):
            assert abs(actual['value'] - value) <= 1e-5 * abs(value), (actual, expected)
        else:
            assert actual['value'] == value, (actual, expected)
    assert len(actual['children']) == len(expected['children']), (actual, expected)
    for child, wanted in zip(actual['children'], expected['children']):
        f16_assert_content(child, wanted)


def f16_shape(tree):
    """Read only kind labels and child roles for the preservation relation."""
    return tree['kind'], [f16_shape(child) for child in tree['children']]
