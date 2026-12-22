# feature: F07
"""Public whole-module observations, reusing source/tree and type readers."""
from contextlib import contextmanager
from pathlib import Path

import pytest

from _helpers import build_library, compile_bridge, run_bridge, temporary_directory
from F02_helpers import F02_BRIDGE
from F04_helpers import F04_BRIDGE

F07_BRIDGE = (
    '#define main f07_unused_f02_main\n' + F02_BRIDGE + '\n#undef main\n'
    + F04_BRIDGE + r'''
static unsigned f07_type_visits;
static void f07_types(const ASTNode *n, unsigned depth) {
    if(!n) { printf("null"); return; }
    if(++f07_type_visits>10000 || depth>150) fail("Type tree observation bound exceeded");
    printf("{\"type\":"); snapshot(n->type,0);
    printf(",\"children\":[");
    size_t count=0;
    for(const ASTNode *c=n->first_child;c;c=c->next_sibling) {
        if(count++) putchar(',');
        f07_types(c,depth+1);
    }
    printf("]}");
}
static void f07_file(const AROModule *m, size_t i) {
    const Source *s=aro_module_file_source(m,i);
    const Token *ts=aro_module_file_tokens(m,i);
    const ASTNode *root=aro_module_file_root(m,i);
    size_t count=aro_module_file_token_count(m,i);
    if(count>10000) fail("File token observation bound exceeded");
    printf("{\"name\":"); js(aro_module_file_name(m,i));
    printf(",\"source\":");
    if(s) {
        printf("{\"data\":"); string(s->data,s->len);
        printf(",\"len\":%zu,\"filename\":",s->len); js(s->filename); putchar('}');
    } else printf("null");
    printf(",\"token_count\":%zu,\"tokens\":",count); tokens(ts,count);
    printf(",\"root\":");
    if(root && (!s || !ts)) fail("File tree has no source or tokens");
    visits=0; tree(root,s,ts,count,0);
    printf(",\"types\":"); f07_type_visits=0; f07_types(root,0);
    putchar('}');
}
static void f07_module(const AROModule *m) {
    size_t count=aro_module_file_count(m);
    if(count>100) fail("Module file observation bound exceeded");
    printf("{\"file_count\":%zu,\"files\":[",count);
    for(size_t i=0;i<count;i++) { if(i) putchar(','); f07_file(m,i); }
    printf("],\"entry\":%zu,\"size_max\":%zu,\"errors\":[",
           aro_module_entry_file_index(m),SIZE_MAX);
    uint32_t errors=aro_module_error_count(m);
    if(errors>1000) fail("Diagnostic observation bound exceeded");
    for(uint32_t i=0;i<errors;i++) {
        if(i) putchar(',');
        printf("{\"message\":"); js(aro_module_error_message(m,i));
        printf(",\"file\":"); js(aro_module_error_file(m,i));
        printf(",\"line\":%u,\"col\":%u,\"length\":%u}",
               aro_module_error_line(m,i),aro_module_error_col(m,i),
               aro_module_error_length(m,i));
    }
    printf("]}");
}
static void f07_expression(const ASTNode *node,const Token *ts,const char *input) {
    Source source={.data=input,.len=strlen(input),.filename="expression.swift"};
    size_t count=0;
    if(ts) {
        while(count<=source.len+1 && ts[count].type!=TOK_EOF) count++;
        if(count>source.len+1) fail("Expression stream has no bounded EOF");
        count++;
    }
    if(node && !ts) fail("Expression tree has no token stream");
    printf("{\"tokens\":"); tokens(ts,count);
    printf(",\"root\":"); visits=0; tree(node,&source,ts,count,0); putchar('}');
}
int main(int argc,char **argv) {
    if(argc<2) fail("Missing module probe mode");
    AROModule *m=aro_module_new();
    if(!m) fail("Cannot allocate module");
    if(!strcmp(argv[1],"expressions")) {
        int added=aro_module_add_file(m,"struct Owner {}\n","owner.swift");
        int analyzed=aro_module_analyze(m);
        const ASTNode **nodes=calloc((size_t)argc,sizeof(*nodes));
        const Token **streams=calloc((size_t)argc,sizeof(*streams));
        if(!nodes || !streams) fail("Cannot allocate expression observations");
        printf("{\"added\":%d,\"analyzed\":%d,\"immediate\":[",added,analyzed);
        for(int i=2;i<argc;i++) {
            nodes[i]=aro_module_parse_expression(m,argv[i],&streams[i]);
            if(i>2) putchar(',');
            f07_expression(nodes[i],streams[i],argv[i]);
        }
        printf("],\"retained\":[");
        for(int i=2;i<argc;i++) {
            if(i>2) putchar(',');
            f07_expression(nodes[i],streams[i],argv[i]);
        }
        const ASTNode *plain=aro_module_parse_expression(m,"53",NULL);
        printf("],\"without_tokens\":");
        if(plain && plain->kind==AST_INTEGER_LITERAL) printf("%" PRId64,plain->data.integer.ival);
        else printf("null");
        puts("}"); free(nodes); free(streams); aro_module_free(m); return 0;
    }
    if((argc-2)%2) fail("Expected filename/source pairs");
    int lifecycle=!strcmp(argv[1],"lifecycle");
    AROVocab *vocab=NULL,*sdk=NULL;
    printf("{");
    if(lifecycle) {
        vocab=aro_vocab_new(); sdk=aro_vocab_new();
        if(!vocab || !sdk) fail("Cannot allocate vocabulary inputs");
        printf("\"missing_source\":%d,",aro_module_add_file(m,NULL,"absent.swift"));
        printf("\"missing_bytes\":%d,",aro_module_add_file_bytes(m,NULL,0,"absent-bytes.swift"));
        printf("\"empty_count\":%zu,",aro_module_file_count(m));
        printf("\"empty_status\":%d,",aro_module_analyze(m));
        printf("\"vocab_before\":%d,",aro_module_set_vocabulary(m,vocab));
        printf("\"sdk_before\":%d,",aro_module_set_sdk_vocabulary(m,sdk));
    }
    printf("\"add_status\":[");
    for(int i=2;i<argc;i+=2) {
        size_t len=strlen(argv[i+1])/2,namelen=strlen(argv[i]);
        int counted=((i-2)/2)%2;
        size_t allocation=len+(counted ? 0 : 1);
        char *code=malloc(allocation ? allocation : 1);
        char *name=malloc(namelen+1);
        if(!code || !name) fail("Cannot allocate caller input");
        for(size_t j=0;j<len;j++) {
            unsigned value;
            if(sscanf(argv[i+1]+2*j,"%2x",&value)!=1) fail("Invalid source transport");
            code[j]=(char)value;
        }
        memcpy(name,argv[i],namelen+1);
        if(!counted) code[len]=0;
        int status=counted ? aro_module_add_file_bytes(m,code,len,name)
                           : aro_module_add_file(m,code,name);
        if(i>2) putchar(','); printf("%d",status);
        /* Mutate both caller buffers before analysis and subsequent queries. */
        memset(code,'x',len); memset(name,'z',namelen); free(code); free(name);
    }
    printf("],\"status\":%d,\"module\":",aro_module_analyze(m));
    f07_module(m);
    if(lifecycle) {
        printf(",\"add_after\":%d",aro_module_add_file(m,"struct Late {}","late.swift"));
        const char bytes[]={'l','e','t',' ','x','=','1'};
        printf(",\"bytes_after\":%d",aro_module_add_file_bytes(m,bytes,sizeof(bytes),"late-bytes.swift"));
        printf(",\"vocab_after\":%d",aro_module_set_vocabulary(m,sdk));
        printf(",\"sdk_after\":%d",aro_module_set_sdk_vocabulary(m,vocab));
        printf(",\"repeat_status\":%d,\"after\":",aro_module_analyze(m));
        f07_module(m);
        printf(",\"out_of_range\":[");
        f07_file(m,aro_module_file_count(m)); putchar(','); f07_file(m,SIZE_MAX);
        putchar(']');
    }
    puts("}"); aro_module_free(m); aro_vocab_free(vocab); aro_vocab_free(sdk); return 0;
}
''')


@contextmanager
def f07_open_probe():
    product = Path.cwd()
    library = build_library(
        ['make', '-j2', 'CFLAGS=-std=c11 -D_GNU_SOURCE -Wall -Wextra -Wpedantic -g -O0', 'debug'],
        library='build/native/libAroFrontend.a', cwd=product,
    )
    with temporary_directory() as directory:
        bridge = compile_bridge(F07_BRIDGE, directory, compiler=['cc'],
                                include_dirs=[product / 'include'], libraries=[library],
                                ldflags=[str(product / 'tests' / 'stubs.c')])

        def observe(files=(), *, mode='module', expressions=()):
            args = [mode]
            if mode == 'expressions':
                args.extend(expressions)
            else:
                for filename, source in files:
                    args.extend((filename, source.encode().hex()))
            return run_bridge(bridge, args).json('stdout')

        yield observe


@pytest.fixture(scope='session')
def f07_probe():
    with f07_open_probe() as observe:
        yield observe


def f07_typed_root(file):
    """Join two direct observations of the same public child links."""
    def join(node, types):
        assert node is not None and types is not None, file
        assert len(node['children']) == len(types['children']), file
        return {**node, 'type': types['type'],
                'children': [join(n, t) for n, t in zip(node['children'], types['children'])]}
    return join(file['root'], file['types'])


def f07_assert_file(file, filename, source):
    """Check per-file identity and accessible syntax, without pinning trivia."""
    assert file['name'] == filename
    assert file['source'] == {'data': source, 'len': len(source.encode()), 'filename': filename}
    assert file['root'] is not None and file['root']['kind'] == 'AST_SOURCE_FILE'
    assert file['tokens'] is not None
    assert file['token_count'] == len(file['tokens']) > 1
    assert file['tokens'][-1]['type'] == 'TOK_EOF'
    for token in file['tokens']:
        assert 0 <= token['pos'] <= token['pos'] + token['len'] <= len(source.encode())


def f07_ordered_files(module, inputs):
    """Match supplied identities to consistent public file queries."""
    assert module['file_count'] == len(inputs) == len(module['files'])
    by_name = {file['name']: file for file in module['files']}
    assert len(by_name) == len(inputs)
    assert set(by_name) == {name for name, _ in inputs}
    return [by_name[name] for name, _ in inputs]
