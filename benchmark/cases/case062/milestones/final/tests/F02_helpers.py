# feature: F02
"""Read public source, token and AST fields without reconstructing syntax."""
from contextlib import contextmanager
from pathlib import Path

import pytest

from _helpers import build_library, compile_bridge, run_bridge, temporary_directory

F02_BRIDGE = r'''
#include "aro.h"
#include <stdlib.h>
#include <string.h>
#include <inttypes.h>

static void fail(const char *why) { fprintf(stderr, "%s\n", why); exit(2); }
static void string(const char *s, size_t n) {
    if (!s) { printf("null"); return; }
    putchar('"');
    for (size_t i=0; i<n; ++i) printf("\\u%04x", (unsigned char)s[i]);
    putchar('"');
}
static void lexeme(const Source *s, const Token *ts, size_t count, uint32_t i) {
    if (i >= count) fail("AST token index outside observed token array");
    const Token *t = ts+i;
    if ((size_t)t->pos+t->len > s->len) fail("Token outside source");
    string(s->data+t->pos, t->len);
}
static void tokens(const Token *ts, size_t count) {
    if (!ts) { printf("null"); return; }
    putchar('[');
    for (size_t i=0; i<count; ++i) {
        if (i) putchar(',');
        const Token *t=ts+i;
        printf("{\"type\":");
        switch(t->type) {
#define T(k) case k: printf("\"" #k "\""); break
        T(TOK_IDENTIFIER); T(TOK_KEYWORD); T(TOK_INTEGER_LIT); T(TOK_FLOAT_LIT);
        T(TOK_STRING_LIT); T(TOK_OPERATOR); T(TOK_PUNCT); T(TOK_COMMENT);
        T(TOK_WHITESPACE); T(TOK_NEWLINE); T(TOK_EOF);
#undef T
        default: printf("%d", t->type);
        }
        printf(",\"pos\":%u,\"len\":%u,\"line\":%u,\"col\":%u}",
               t->pos,t->len,t->line,t->col);
    }
    putchar(']');
}
static unsigned visits;
static void tree(const ASTNode *n, const Source *s, const Token *ts, size_t count, unsigned depth) {
    if (!n) { printf("null"); return; }
    if (++visits > 10000 || depth > 150) fail("AST traversal exceeded observation bound");
    printf("{\"kind\":");
    switch(n->kind) {
#define K(k) case k: printf("\"" #k "\""); break
    K(AST_SOURCE_FILE);
    K(AST_FUNC_DECL);
    K(AST_VAR_DECL);
    K(AST_LET_DECL);
    K(AST_CLASS_DECL);
    K(AST_STRUCT_DECL);
    K(AST_ENUM_DECL);
    K(AST_PROTOCOL_DECL);
    K(AST_EXTENSION_DECL);
    K(AST_IMPORT_DECL);
    K(AST_TYPEALIAS_DECL);
    K(AST_INIT_DECL);
    K(AST_DEINIT_DECL);
    K(AST_ACTOR_DECL);
    K(AST_PARAM);
    K(AST_ATTRIBUTE);
    K(AST_GENERIC_PARAM);
    K(AST_WHERE_CLAUSE);
    K(AST_PROTOCOL_REQ);
    K(AST_CONFORMANCE);
    K(AST_ENUM_CASE_DECL);
    K(AST_ENUM_ELEMENT_DECL);
    K(AST_SUBSCRIPT_DECL);
    K(AST_RETURN_STMT);
    K(AST_THROW_STMT);
    K(AST_IF_STMT);
    K(AST_GUARD_STMT);
    K(AST_FOR_STMT);
    K(AST_WHILE_STMT);
    K(AST_REPEAT_STMT);
    K(AST_DO_STMT);
    K(AST_SWITCH_STMT);
    K(AST_CASE_CLAUSE);
    K(AST_BREAK_STMT);
    K(AST_CONTINUE_STMT);
    K(AST_FALLTHROUGH_STMT);
    K(AST_DEFER_STMT);
    K(AST_EXPR_STMT);
    K(AST_BLOCK);
    K(AST_IDENT_EXPR);
    K(AST_INTEGER_LITERAL);
    K(AST_FLOAT_LITERAL);
    K(AST_STRING_LITERAL);
    K(AST_BOOL_LITERAL);
    K(AST_NIL_LITERAL);
    K(AST_CALL_EXPR);
    K(AST_MEMBER_EXPR);
    K(AST_SUBSCRIPT_EXPR);
    K(AST_BINARY_EXPR);
    K(AST_UNARY_EXPR);
    K(AST_ASSIGN_EXPR);
    K(AST_PAREN_EXPR);
    K(AST_ARRAY_LITERAL);
    K(AST_DICT_LITERAL);
    K(AST_TUPLE_EXPR);
    K(AST_CLOSURE_EXPR);
    K(AST_CLOSURE_CAPTURE);
    K(AST_TRY_EXPR);
    K(AST_AWAIT_EXPR);
    K(AST_CAST_EXPR);
    K(AST_OPTIONAL_CHAIN);
    K(AST_FORCE_UNWRAP);
    K(AST_TERNARY_EXPR);
    K(AST_CATCH_CLAUSE); K(AST_OPTIONAL_BINDING);
    K(AST_KEY_PATH_EXPR);
    K(AST_TYPE_IDENT);
    K(AST_PATTERN_ENUM);
    K(AST_PATTERN_TUPLE);
    K(AST_PATTERN_TYPE);
    K(AST_PATTERN_WILDCARD);
    K(AST_PATTERN_VALUE_BINDING);
#undef K
    default: printf("%d", n->kind);
    }
    printf(",\"token\":"); lexeme(s,ts,count,n->tok_idx);
    printf(",\"public\":%d,\"final\":%d,\"static\":%d,\"weak_capture\":%d",
           !!(n->modifiers & MOD_PUBLIC), !!(n->modifiers & MOD_FINAL),
           !!(n->modifiers & MOD_STATIC), !!(n->modifiers & MOD_CAPTURE_WEAK));
    printf(",\"open\":%d", !!(n->modifiers & MOD_OPEN));
    printf(",\"override\":%d", !!(n->modifiers & MOD_OVERRIDE));
    printf(",\"lazy\":%d", !!(n->modifiers & MOD_LAZY));
    printf(",\"mutating\":%d", !!(n->modifiers & MOD_MUTATING));
    printf(",\"private\":%d", !!(n->modifiers & MOD_PRIVATE));
    printf(",\"fileprivate\":%d", !!(n->modifiers & MOD_FILEPRIVATE));
    printf(",\"internal\":%d", !!(n->modifiers & MOD_INTERNAL));
    printf(",\"package\":%d", !!(n->modifiers & MOD_PACKAGE));
    /* This public modifier bit is context-dependent on binding-pattern nodes. */
    if (n->kind==AST_PATTERN_VALUE_BINDING)
        printf(",\"optional_binding\":%d", !!(n->modifiers & (1u << 18)));
    if (n->arg_label_tok) {
        printf(",\"label\":"); lexeme(s,ts,count,n->arg_label_tok);
    }
    switch (n->kind) {
    case AST_FUNC_DECL:
        printf(",\"name\":"); lexeme(s,ts,count,n->data.func.name_tok); break;
    case AST_VAR_DECL: case AST_LET_DECL: case AST_CLASS_DECL: case AST_STRUCT_DECL:
    case AST_ENUM_DECL: case AST_PROTOCOL_DECL: case AST_ACTOR_DECL:
    case AST_EXTENSION_DECL: case AST_TYPEALIAS_DECL: case AST_PARAM:
    case AST_MEMBER_EXPR: case AST_PATTERN_ENUM:
    case AST_PATTERN_VALUE_BINDING: case AST_KEY_PATH_EXPR:
    case AST_ENUM_ELEMENT_DECL: case AST_OPTIONAL_BINDING:
        printf(",\"name\":"); lexeme(s,ts,count,n->data.var.name_tok); break;
    case AST_BINARY_EXPR: case AST_ASSIGN_EXPR: case AST_CAST_EXPR: case AST_UNARY_EXPR:
        printf(",\"op\":"); lexeme(s,ts,count,n->data.binary.op_tok); break;
    case AST_INTEGER_LITERAL: printf(",\"value\":%" PRId64,n->data.integer.ival); break;
    case AST_FLOAT_LITERAL: printf(",\"value\":%.17g",n->data.flt.fval); break;
    case AST_BOOL_LITERAL: printf(",\"value\":%u",!!n->data.boolean.bval); break;
    case AST_CASE_CLAUSE: printf(",\"default\":%u",!!n->data.cas.is_default); break;
    default: break;
    }
    if (n->kind==AST_CASE_CLAUSE) {
        printf(",\"has_guard\":%u,\"where_expr\":",!!n->data.cas.has_guard);
        tree(n->data.cas.where_expr,s,ts,count,depth+1);
    }
    if (n->kind==AST_VAR_DECL || n->kind==AST_LET_DECL) {
        printf(",\"computed\":%u,\"getter\":%u,\"setter\":%u,\"will_set\":%u,\"did_set\":%u",
               !!n->data.var.is_computed,!!n->data.var.has_getter,!!n->data.var.has_setter,
               !!n->data.var.has_will_set,!!n->data.var.has_did_set);
#define BODY(key,field) printf(",\"" key "\":"); tree(n->data.var.field,s,ts,count,depth+1)
        BODY("getter_body",getter_body); BODY("setter_body",setter_body);
        BODY("will_set_body",will_set_body); BODY("did_set_body",did_set_body);
#undef BODY
    }
    printf(",\"children\":[");
    size_t j=0;
    for (const ASTNode *c=n->first_child;c;c=c->next_sibling) {
        if (j++) putchar(',');
        tree(c,s,ts,count,depth+1);
    }
    printf("]}");
}
static void result(AROResult *r) {
    if (!r) { printf("null"); return; }
    const Source *s=aro_source(r);
    if (!s) fail("Successful analysis has no source");
    printf("{\"source\":"); string(s->data,s->len);
    printf(",\"length\":%zu,\"filename\":",s->len); string(s->filename,strlen(s->filename));
    printf(",\"tokens\":"); tokens(aro_tokens(r),aro_token_count(r));
    printf(",\"root\":"); visits=0; tree(aro_root(r),s,aro_tokens(r),aro_token_count(r),0);
    putchar('}');
}
int main(int argc,char **argv) {
    if (argc<2) fail("Missing probe mode");
    size_t len=0,cap=4096;
    char *buf=malloc(cap);
    if (!buf) fail("Cannot allocate source");
    int ch;
    while ((ch=getchar())!=EOF) {
        if (len+1==cap) { cap*=2; char *p=realloc(buf,cap); if (!p) fail("Cannot grow source"); buf=p; }
        buf[len++]=(char)ch;
    }
    if (ferror(stdin)) fail("Cannot read source");
    buf[len]=0;
    char filename[]="sources/owned-input.swift";
    if (!strcmp(argv[1],"refusal")) {
        AROResult *a=aro_analyze(NULL,filename);
        AROResult *b=aro_analyze_bytes(NULL,0,filename);
        AROResult *c=aro_analyze_bytes(buf,(size_t)UINT32_MAX+1,filename);
        printf("{\"missing_text\":%d,\"missing_bytes\":%d,\"oversize\":%d}",a==NULL,b==NULL,c==NULL);
        aro_result_free(a); aro_result_free(b); aro_result_free(c);
    } else if (!strcmp(argv[1],"expressions")) {
        AROResult *owner=aro_analyze(buf,filename);
        if (!owner) fail("Expression owner analysis failed");
        const ASTNode **nodes=calloc((size_t)argc,sizeof(*nodes));
        const Token **streams=calloc((size_t)argc,sizeof(*streams));
        if (!nodes || !streams) fail("Cannot allocate observations");
        for(int i=2;i<argc;i++) nodes[i]=aro_parse_expression(owner,argv[i],&streams[i]);
        const ASTNode *without_tokens=aro_parse_expression(owner,"43",NULL);
        printf("{\"without_tokens\":");
        if(without_tokens && without_tokens->kind==AST_INTEGER_LITERAL)
            printf("%" PRId64,without_tokens->data.integer.ival);
        else printf("null");
        printf(",\"missing_owner\":%d,\"missing_expression\":%d,\"expressions\":[",
            aro_parse_expression(NULL,"1",NULL)==NULL,aro_parse_expression(owner,NULL,NULL)==NULL);
        for(int i=2;i<argc;i++) {
            if(i>2) putchar(',');
            Source s={.data=argv[i],.len=strlen(argv[i]),.filename="expression.swift"};
            size_t count=0;
            if(streams[i]) {
                while(count<=s.len+1 && streams[i][count].type!=TOK_EOF) count++;
                if(count>s.len+1) fail("Expression tokens have no bounded EOF");
                count++;
            }
            printf("{\"tokens\":"); tokens(streams[i],count);
            printf(",\"root\":"); visits=0; tree(nodes[i],&s,streams[i],count,0); putchar('}');
        }
        printf("]}"); free(nodes); free(streams); aro_result_free(owner);
    } else {
        AROResult *r;
        if (!strcmp(argv[1],"bytes")) {
            char *exact=malloc(len ? len : 1);
            if(!exact) fail("Cannot allocate counted source");
            memcpy(exact,buf,len);
            size_t supplied=argc==3 ? (size_t)strtoull(argv[2],NULL,10) : len;
            if(supplied>len) fail("Counted probe length exceeds input");
            r=aro_analyze_bytes(exact,supplied,filename);
            memset(exact,'x',len); free(exact);
        } else r=aro_analyze(buf,filename);
        if (!strcmp(argv[1],"owned")) { memset(buf,'x',len); memset(filename,'z',sizeof(filename)-1); }
        result(r); aro_result_free(r);
    }
    free(buf); putchar('\n'); return 0;
}
'''


@contextmanager
def f02_open_probe():
    product = Path.cwd()
    library = build_library(
        ["make", "-j2", "CFLAGS=-std=c11 -D_GNU_SOURCE -Wall -Wextra -Wpedantic -g -O0", "debug"],
        library="build/native/libAroFrontend.a", cwd=product,
    )
    with temporary_directory() as directory:
        # The original Make test/vocab-tool/project-tool targets link this same
        # host SDK table provider. It supplies no parser or analysis behavior.
        bridge = compile_bridge(F02_BRIDGE, directory, compiler=["cc"],
                                include_dirs=[product / "include"], libraries=[library],
                                ldflags=[str(product / "tests" / "stubs.c")])
        def observe(source="", mode="text", expressions=(), length=None):
            args = [mode, *expressions]
            if length is not None:
                args.append(str(length))
            return run_bridge(bridge, args, input=source).json("stdout")
        yield observe


@pytest.fixture(scope="session")
def f02_probe():
    with f02_open_probe() as observe:
        yield observe


def f02_children(node, kind):
    assert node is not None, "Missing AST node"
    return [child for child in node["children"] if child["kind"] == kind]


def f02_child(node, kind, name=None):
    matches = [child for child in f02_children(node, kind)
               if name is None or child.get("name") == name]
    assert len(matches) == 1, (kind, name, node)
    return matches[0]


def f02_expr_tree(node):
    """A compact read of arithmetic operand roles; no parsing or evaluation."""
    kind = node["kind"]
    if kind in ("AST_BINARY_EXPR", "AST_ASSIGN_EXPR"):
        assert len(node["children"]) == 2, node
        return (kind, node["op"], *(f02_expr_tree(c) for c in node["children"]))
    if kind == "AST_PAREN_EXPR":
        assert len(node["children"]) == 1, node
        return (kind, f02_expr_tree(node["children"][0]))
    if kind == "AST_INTEGER_LITERAL":
        return node["value"]
    if kind == "AST_IDENT_EXPR":
        return node["token"]
    raise AssertionError(("Unexpected arithmetic node", node))


def f02_node(kind, *children, **fields):
    """Expected public fields and ordered child roles, supplied by the test."""
    return {"kind": "AST_" + kind, "children": list(children), **fields}


def f02_assert_tree(actual, expected):
    """Assert only named fields, but all supplied ordered child roles."""
    assert actual is not None, ("Missing node", expected)
    for key, value in expected.items():
        if key != "children":
            assert actual[key] == value, (key, value, actual)
    assert len(actual["children"]) == len(expected["children"]), (expected, actual)
    for child, wanted in zip(actual["children"], expected["children"]):
        f02_assert_tree(child, wanted)


def f02_significant_tokens(tokens, source):
    """Validate optional analysis trivia, retaining the real array for ASTs.

    aro_tokens specifies a borrowed array, without selecting lexer trivia mode.
    These ownership/counting fixtures contain only spaces and line feeds.
    """
    data = source.encode("utf-8")
    end = 0
    significant = []
    for token in tokens:
        start, size = token["pos"], token["len"]
        assert end <= start <= start + size <= len(data), token
        end = start + size
        if token["type"] in {"TOK_WHITESPACE", "TOK_NEWLINE", "TOK_COMMENT"}:
            assert size > 0, token
            spelling = data[start:end]
            if token["type"] == "TOK_WHITESPACE":
                assert all(c in b" \t" for c in spelling), token
            else:
                assert token["type"] == "TOK_NEWLINE" and spelling == b"\n", token
            assert token["line"] == data[:start].count(b"\n") + 1, token
            assert token["col"] == start - data.rfind(b"\n", 0, start), token
        else:
            significant.append(token)
    return significant
