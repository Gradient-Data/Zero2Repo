# feature: F03
"""Public vocabulary transport and independent portable-text reader."""
from contextlib import contextmanager
from pathlib import Path

import pytest

from _helpers import build_library, compile_bridge, run_bridge, temporary_directory

F03_BRIDGE = r'''
#include "aro.h"
#include <stdlib.h>
#include <string.h>
static void die(const char *s) { fprintf(stderr, "%s\n", s); exit(2); }
static void js(const char *s) {
    if (!s) { printf("null"); return; }
    putchar('"');
    for (;*s;s++) printf("\\u%04x", (unsigned char)*s);
    putchar('"');
}
static void vk(AROVocabKind k) {
    switch(k) {
#define K(x) case ARO_VOCAB_##x: js(#x); return
    K(STRUCT); K(CLASS); K(ENUM); K(PROTOCOL); K(ACTOR); K(TYPEALIAS);
#undef K
    default: die("Unknown public type kind");
    }
}
static void mk(AROVocabMemberKind k) {
    switch(k) {
#define K(x) case ARO_VOCAB_MEMBER_##x: js(#x); return
    K(FUNC); K(PROPERTY); K(INIT); K(SUBSCRIPT); K(CASE); K(TYPEALIAS);
#undef K
    default: die("Unknown public member kind");
    }
}
static AROVocabKind input_kind(const char *s) {
#define K(x) if(!strcmp(s,#x)) return ARO_VOCAB_##x
    K(STRUCT); K(CLASS); K(ENUM); K(PROTOCOL); K(ACTOR); K(TYPEALIAS);
#undef K
    die("Unknown probe kind"); return ARO_VOCAB_STRUCT;
}
static void snapshot(AROVocab *v) {
    if(!v) { printf("null"); return; }
    putchar('[');
    size_t nm=aro_vocab_module_count(v);
    if(nm>1000) die("Module observation bound exceeded");
    for(size_t m=0;m<nm;m++) {
        if(m) putchar(',');
        printf("{\"name\":"); js(aro_vocab_module_name(v,m));
        printf(",\"deps\":[");
        size_t nd=aro_vocab_module_dep_count(v,m);
        if(nd>1000) die("Dependency observation bound exceeded");
        for(size_t d=0;d<nd;d++) { if(d) putchar(','); js(aro_vocab_module_dep(v,m,d)); }
        printf("],\"types\":[");
        size_t nt=aro_vocab_type_count(v,m);
        if(nt>1000) die("Type observation bound exceeded");
        for(size_t t=0;t<nt;t++) {
            if(t) putchar(',');
            printf("{\"name\":"); js(aro_vocab_type_name(v,m,t));
            printf(",\"kind\":"); vk(aro_vocab_type_kind(v,m,t));
            printf(",\"conformances\":"); js(aro_vocab_type_conformances(v,m,t));
            printf(",\"members\":[");
            size_t nc=aro_vocab_member_count(v,m,t);
            if(nc>1000) die("Member observation bound exceeded");
            for(size_t c=0;c<nc;c++) {
                if(c) putchar(',');
                putchar('['); mk(aro_vocab_member_kind(v,m,t,c)); putchar(',');
                js(aro_vocab_member_signature(v,m,t,c)); putchar(']');
            }
            printf("]}");
        }
        printf("]}");
    }
    putchar(']');
}
int main(int argc,char **argv) {
    AROVocab *v=aro_vocab_new();
    if(!v) die("Cannot create vocabulary");
    int i=1, emitted=0;
    putchar('[');
    while(i<argc) {
        const char *op=argv[i++];
        if(emitted++) putchar(',');
        if(!strcmp(op,"add") || !strcmp(op,"testable")) {
            if(i+2>argc) die("Missing interface arguments");
            const char *mod=argv[i++], *src=argv[i++];
            size_t n=!strcmp(op,"add") ? aro_vocab_add_interface(v,mod,src)
                        : aro_vocab_add_interface_testable(v,mod,src);
            printf("%zu",n);
        } else if(!strcmp(op,"type")) {
            if(i+3>argc) die("Missing type arguments");
            const char *mod=argv[i++], *name=argv[i++], *kind=argv[i++];
            printf("%d",aro_vocab_add_type(v,mod,name,input_kind(kind)));
        } else if(!strcmp(op,"snapshot")) snapshot(v);
        else if(!strcmp(op,"truncate")) {
            if(i+2>argc) die("Missing truncate arguments");
            const char *mod=argv[i++]; size_t n=strtoul(argv[i++],NULL,10);
            aro_vocab_module_truncate(v,mod,n); snapshot(v);
        } else if(!strcmp(op,"module")) {
            if(i==argc) die("Missing module argument");
            const char *mod=argv[i++]; size_t n=0;
            const char *const *names=aro_vocab_module_types(v,mod,&n);
            if(n>1000) die("Name observation bound exceeded");
            printf("{\"count\":%zu,\"named_count\":%zu,\"names\":",n,aro_vocab_module_type_count(v,mod));
            if(!names) printf("null");
            else { putchar('['); for(size_t j=0;j<n;j++) { if(j) putchar(','); js(names[j]); } putchar(']'); }
            putchar('}');
        } else if(!strcmp(op,"bounds")) {
            size_t nm=aro_vocab_module_count(v);
            printf("{\"module\":"); js(aro_vocab_module_name(v,nm));
            printf(",\"type_module\":"); js(aro_vocab_type_name(v,nm,0));
            printf(",\"type_index\":"); js(aro_vocab_type_name(v,0,aro_vocab_type_count(v,0)));
            putchar('}');
        } else if(!strcmp(op,"serialize")) {
            char *s=aro_vocab_serialize(v); js(s); aro_free(s);
        } else if(!strcmp(op,"parse") || !strcmp(op,"parse_null")) {
            const char *s=NULL;
            if(!strcmp(op,"parse")) { if(i==argc) die("Missing text argument"); s=argv[i++]; }
            AROVocab *next=aro_vocab_parse(s); aro_vocab_free(v); v=next; snapshot(v);
        } else if(!strcmp(op,"roundtrip")) {
            char *s=aro_vocab_serialize(v);
            if(!s) die("Cannot obtain serialized vocabulary");
            AROVocab *next=aro_vocab_parse(s); aro_free(s); aro_vocab_free(v); v=next; snapshot(v);
        } else if(!strcmp(op,"find")) {
            if(i+3>argc) die("Missing lookup arguments");
            const char *type=argv[i++], *member=argv[i++]; int prefer=atoi(argv[i++]);
            AROVocabMemberKind kind;
            const char *sig=aro_vocab_find_member(v,type,member,prefer,&kind);
            printf("{\"signature\":"); js(sig); printf(",\"kind\":");
            if(sig) mk(kind); else printf("null"); putchar('}');
        } else if(!strcmp(op,"closure")) {
            if(i+2>argc) die("Missing closure arguments");
            size_t cap=strtoul(argv[i++],NULL,10), ns=strtoul(argv[i++],NULL,10);
            if(cap>1000 || ns>(size_t)(argc-i)) die("Invalid closure arguments");
            const char **out=cap ? calloc(cap,sizeof(*out)) : NULL;
            if(cap && !out) die("Cannot allocate closure destination");
            size_t n=aro_vocab_import_closure(v,(const char *const *)(argv+i),ns,out,cap); i+=(int)ns;
            printf("{\"total\":%zu,\"slots\":[",n);
            for(size_t j=0;j<cap;j++) { if(j) putchar(','); js(out[j]); }
            printf("]}"); free(out);
        } else die("Unknown probe operation");
    }
    puts("]"); aro_vocab_free(v); return 0;
}
'''


@contextmanager
def f03_open_probe():
    product = Path.cwd()
    library = build_library(
        ["make", "-j2", "CFLAGS=-std=c11 -D_GNU_SOURCE -Wall -Wextra -Wpedantic -g -O0", "debug"],
        library="build/native/libAroFrontend.a", cwd=product,
    )
    with temporary_directory() as directory:
        bridge = compile_bridge(F03_BRIDGE, directory, compiler=["cc"],
                                include_dirs=[product / "include"], libraries=[library],
                                ldflags=[str(product / "tests" / "stubs.c")])
        def observe(*operations):
            arguments = [str(value) for operation in operations for value in operation]
            return run_bridge(bridge, arguments).json("stdout")
        yield observe


@pytest.fixture(scope="session")
def f03_probe():
    with f03_open_probe() as observe:
        yield observe


def f03_surface(snapshot):
    """Normalize unordered public records, rejecting duplicates before mapping."""
    assert snapshot is not None, "Vocabulary was refused"
    result = {}
    for module in snapshot:
        name = module["name"]
        assert name is not None and name not in result, module
        deps = module["deps"]
        assert None not in deps and len(deps) == len(set(deps)), module
        types = {}
        for entry in module["types"]:
            type_name = entry["name"]
            assert type_name is not None and type_name not in types, entry
            confs = [] if entry["conformances"] is None else entry["conformances"].split()
            assert len(confs) == len(set(confs)), entry
            members = [tuple(member) for member in entry["members"]]
            assert all(sig is not None for _, sig in members), entry
            assert len(members) == len(set(members)), entry
            types[type_name] = (entry["kind"], frozenset(confs), frozenset(members))
        result[name] = {"deps": frozenset(deps), "types": types}
    return result


def f03_read_portable(text):
    """Parse the documented line grammar, independently of product loading.

    Counts, record ownership and kind tags are checked, but section/type/member
    order is not compared. Signatures are payloads, not parsed Swift programs.
    """
    assert isinstance(text, str), "Serialization returned NULL"
    lines = text.splitlines()
    assert lines and lines[0] in {"arovocab 1", "arovocab 2", "arovocab 3"}
    type_kinds = {"S": "STRUCT", "C": "CLASS", "E": "ENUM",
                  "P": "PROTOCOL", "A": "ACTOR", "T": "TYPEALIAS"}
    member_kinds = {"f": "FUNC", "p": "PROPERTY", "i": "INIT",
                    "s": "SUBSCRIPT", "c": "CASE", "t": "TYPEALIAS"}
    modules = []
    module = entry = None
    declared_counts = []
    for line in lines[1:]:
        if not line:
            continue
        if line.startswith("module "):
            label, name, count = line.split()
            module = {"name": name, "deps": [], "types": []}
            modules.append(module)
            declared_counts.append(int(count))
            entry = None
        elif line.startswith("import "):
            assert module is not None, line
            label, name = line.split()
            module["deps"].append(name)
        elif line.startswith("\t"):
            assert entry is not None and len(line) >= 4 and line[2] == " ", line
            entry["members"].append([member_kinds[line[1]], line[3:]])
        else:
            assert module is not None and len(line) >= 3 and line[1] == " ", line
            name, separator, confs = line[2:].partition(" : ")
            assert name and not any(c.isspace() for c in name), line
            entry = {"name": name, "kind": type_kinds[line[0]],
                     "conformances": confs if separator else None, "members": []}
            module["types"].append(entry)
    assert [len(m["types"]) for m in modules] == declared_counts
    return f03_surface(modules)
