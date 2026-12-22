# feature: F07
"""Public reference observations; fixture identities come from F06."""
from F04_helpers import object_probe
from F06_helpers import _COMMIT_SUPPORT

REFERENCE_OPEN = 'REQUIRE("open",git_repository_open(&repo,path("repo")));\n'
REFERENCE_REOPEN = 'git_repository_free(repo);repo=NULL;REQUIRE("reopen",git_repository_open(&repo,path("repo")));\n'

_REFERENCE_SUPPORT = r'''
static void ref_value(const char *label,git_repository *repo,const char *name,int resolve) {
 git_reference *r=NULL,*out=NULL;int rc=git_reference_lookup(&r,repo,name);
 if(!rc && resolve){rc=git_reference_resolve(&out,r);git_reference_free(r);r=out;}
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 if(!rc){printf(",\"type\":%d,\"name\":",git_reference_type(r));helper_json_string(git_reference_name(r));
 fputs(",\"target\":",stdout);if(git_reference_type(r)==GIT_REFERENCE_DIRECT)print_oid(git_reference_target(r));else helper_json_string(git_reference_symbolic_target(r));}
 putchar('}');git_reference_free(r);
}
static void ref_list(const char *label,git_repository *repo,int branches) {
 git_reference_iterator *it=NULL;git_branch_iterator *bi=NULL;git_reference *r=NULL;
 git_branch_t kind;int rc=branches?git_branch_iterator_new(&bi,repo,GIT_BRANCH_ALL):git_reference_iterator_new(&it,repo);
 start(label);fputs(",\"entries\":[",stdout);int n=0;
 if(!rc)while((rc=branches?git_branch_next(&r,&kind,bi):git_reference_next(&r,it))==0){
 if(n++)putchar(',');if(n>100)exit(124);putchar('[');helper_json_string(git_reference_name(r));
 if(branches)printf(",%d",kind);putchar(']');git_reference_free(r);r=NULL;}
 fputs("],\"status\":",stdout);helper_capture_status(rc);putchar('}');
 git_reference_free(r);git_reference_iterator_free(it);git_branch_iterator_free(bi);
}
static void head_value(const char *label,git_repository *repo) {
 start(label);fputs(",\"status\":{\"return_code\":0,\"error\":null}",stdout);
 printf(",\"unborn\":%d,\"detached\":%d}",git_repository_head_unborn(repo),git_repository_head_detached(repo));
}
static void upstream_value(const char *label,git_reference *r) {
 git_reference *u=NULL;int rc=git_branch_upstream(&u,r);start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 if(!rc){fputs(",\"name\":",stdout);helper_json_string(git_reference_name(u));fputs(",\"target\":",stdout);print_oid(git_reference_target(u));}
 putchar('}');git_reference_free(u);
}
static void log_value(const char *label,git_repository *repo,const char *name) {
 git_reflog *log=NULL;int rc=git_reflog_read(&log,repo,name);start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 if(!rc){fputs(",\"entries\":[",stdout);for(size_t i=0;i<git_reflog_entrycount(log);i++){
 const git_reflog_entry *e=git_reflog_entry_byindex(log,i);if(i)putchar(',');putchar('[');
 print_oid(git_reflog_entry_id_old(e));putchar(',');print_oid(git_reflog_entry_id_new(e));putchar(',');
 print_signature(git_reflog_entry_committer(e));putchar(',');helper_json_string(git_reflog_entry_message(e));putchar(']');}putchar(']');}
 putchar('}');git_reflog_free(log);
}
#define DROP_REF() do {git_reference_free(r);r=NULL;}while(0)
#define MAKE(label,name,id,force) do {OID(id);REQUIRE(label,git_reference_create(&r,repo,name,&oid,force,"edit"));DROP_REF();}while(0)
#define SYM(label,name,target,force) do {REQUIRE(label,git_reference_symbolic_create(&r,repo,name,target,force,"edit"));DROP_REF();}while(0)
'''


def reference_probe(sdk, root, body):
    return object_probe(sdk, root, body, _COMMIT_SUPPORT + _REFERENCE_SUPPORT)


def reference_setup(ids):
    text = REFERENCE_OPEN + 'git_reference *r=NULL,*s=NULL;git_oid ids[%d];\n' % len(ids)
    for i, oid in enumerate(ids):
        text += f'OID("{oid}");ids[{i}]=oid;\n'
    return text


def reference_targets(rows, expected):
    for label, target in expected.items():
        assert rows[label]['target'] == target, rows[label]
