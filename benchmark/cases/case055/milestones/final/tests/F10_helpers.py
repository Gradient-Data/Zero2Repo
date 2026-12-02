# feature: F10
"""Semantic index and conflict observations using the installed public SDK."""
import json
from F04_helpers import object_probe, object_c_bytes, object_identity
from F05_helpers import _SNAPSHOT_SUPPORT
from F06_helpers import _COMMIT_SUPPORT
from F07_helpers import _REFERENCE_SUPPORT

_INDEX_SUPPORT = r'''
#include <sys/stat.h>
static void index_entry_value(const git_index_entry *e) {
 if(!e){fputs("null",stdout);return;}
 putchar('[');helper_json_string(e->path);putchar(',');print_oid(&e->id);
 printf(",%u,%d]",e->mode,git_index_entry_stage(e));
}
static void index_observation(const char *label,git_index *idx) {
 git_index_iterator *it=NULL;const git_index_entry *e=NULL;int rc,n=0;
 char tag[128];snprintf(tag,sizeof(tag),"%s_iterator",label);
 rc=git_index_iterator_new(&it,idx);status(tag,rc);
 start(label);fputs(",\"entries\":[",stdout);
 if(!rc)while((rc=git_index_iterator_next(&e,it))==0){
 if(n++)putchar(',');if(n>100)exit(124);index_entry_value(e);}
 fputs("],\"status\":",stdout);helper_capture_status(rc);putchar('}');git_index_iterator_free(it);
}
static void conflict_value(const char *label,git_index *idx,const char *p) {
 const git_index_entry *a=NULL,*o=NULL,*t=NULL;int rc=git_index_conflict_get(&a,&o,&t,idx,p);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 if(!rc){fputs(",\"sides\":[",stdout);index_entry_value(a);putchar(',');index_entry_value(o);putchar(',');index_entry_value(t);putchar(']');}putchar('}');
}
static void conflicts_value(const char *label,git_index *idx) {
 git_index_conflict_iterator *it=NULL;const git_index_entry *a,*o,*t;int rc,n=0;
 rc=git_index_conflict_iterator_new(&it,idx);status("conflict_iterator",rc);
 start(label);fputs(",\"conflicts\":[",stdout);
 if(!rc)while((rc=git_index_conflict_next(&a,&o,&t,it))==0){
 if(n++)putchar(',');if(n>100)exit(124);putchar('[');index_entry_value(a);putchar(',');index_entry_value(o);putchar(',');index_entry_value(t);putchar(']');}
 fputs("],\"status\":",stdout);helper_capture_status(rc);putchar('}');git_index_conflict_iterator_free(it);
}
static int select_update(const char *p,const char *matched,void *payload) {
 (void)matched;int mode=*(int *)payload;
 return mode==2 ? -77 : (mode==1 && !strcmp(p,"keep") ? 1 : 0);
}
static void staged_value(const char *label,git_repository *repo,const char *msg,git_commit_create_options *opts) {
 git_oid id;git_commit *c=NULL;int rc=git_commit_create_from_stage(&id,repo,msg,opts);status(label,rc);
 if(!rc){rc=git_commit_lookup(&c,repo,&id);status("commit_lookup",rc);if(!rc)commit_value("commit",c);git_commit_free(c);}
}
'''

INDEX_OPEN = r'''
REQUIRE("open",git_repository_open(&repo,path("repo")));
git_index *idx=NULL;REQUIRE("index",git_repository_index(&idx,repo));
'''
STAGE_OPTIONS = r'''
git_signature *a=NULL,*c=NULL;git_commit_create_options opts=GIT_COMMIT_CREATE_OPTIONS_INIT;
REQUIRE("author",git_signature_new(&a,"Chosen Author","a@example.invalid",1700030000,60));
REQUIRE("committer",git_signature_new(&c,"Chosen Committer","c@example.invalid",1700040000,-60));
opts.author=a;opts.committer=c;
'''


def index_probe(sdk, root, body):
    return object_probe(sdk, root, body, _SNAPSHOT_SUPPORT + _COMMIT_SUPPORT + _REFERENCE_SUPPORT + _INDEX_SUPPORT)


def index_buffer(label, path, data, mode=0o100644):
    return ('{git_index_entry e={0};e.path=' + json.dumps(path) + f';e.mode={mode};'
            f'REQUIRE("{label}",git_index_add_from_buffer(idx,&e,{object_c_bytes(data)},{len(data)}));}}\n')


def index_conflict(label, path, sides):
    text = '{git_index_entry sides[3]={{0}};\n'
    for i, side in enumerate(sides):
        if side is not None:
            oid, mode = side
            text += f'sides[{i}].path={json.dumps(path)};sides[{i}].mode={mode};OID("{oid}");sides[{i}].id=oid;\n'
    args = ','.join(f'&sides[{i}]' if side is not None else 'NULL' for i, side in enumerate(sides))
    return text + f'REQUIRE("{label}",git_index_conflict_add(idx,{args}));}}\n'


def index_expected(path, data, mode=0o100644, stage=0):
    return [path, object_identity('blob', data), mode, stage]


def check_index(rows, label, expected, *, ordered=True):
    assert rows[label]['status']['return_code'] == -31, rows[label]
    got = rows[label]['entries']
    assert sorted(got) == sorted(expected), rows[label]
    if ordered:
        assert [e[0] for e in got] == sorted(e[0] for e in got), rows[label]
