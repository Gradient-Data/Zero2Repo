# feature: F05
"""Snapshot fixtures and observations through public blob/tree/object APIs."""
from F04_helpers import seed_object, object_probe


def snapshot_tree(root, repo, entries):
    """Seed an independent Git tree from (name, oid, mode) fixture facts."""
    data = b''.join(f'{mode:o} {name}'.encode() + b'\0' + bytes.fromhex(oid)
                    for name, oid, mode in sorted(entries, key=lambda e: e[0] + ('/' if e[2] == 0o40000 else '')))
    return seed_object(root, repo, 'tree', data)


_SNAPSHOT_SUPPORT = r'''
static void blob_value(const char *label,git_repository *repo,const git_oid *oid) {
 git_blob *b=NULL;int rc=git_blob_lookup(&b,repo,oid);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 if(!rc) {printf(",\"size\":%" PRIu64 ",\"bytes\":",(uint64_t)git_blob_rawsize(b));
 helper_json_bytes(git_blob_rawcontent(b),(size_t)git_blob_rawsize(b));}
 putchar('}');git_blob_free(b);
}
static void entry_data(const git_tree_entry *e) {
 char id[GIT_OID_MAX_HEXSIZE+1];git_oid_tostr(id,sizeof(id),git_tree_entry_id(e));
 putchar('[');helper_json_string(git_tree_entry_name(e));putchar(',');helper_json_string(id);
 printf(",%u,%d]",(unsigned)git_tree_entry_filemode(e),git_tree_entry_type(e));
}
static void tree_value(const char *label,git_tree *t) {
 size_t i,n=git_tree_entrycount(t);start(label);fputs(",\"status\":{\"return_code\":0,\"error\":null},\"entries\":[",stdout);
 for(i=0;i<n;i++) {if(i)putchar(',');entry_data(git_tree_entry_byindex(t,i));}
 fputs("]}",stdout);
}
static void descendant(const char *label,git_tree *t,const char *p) {
 git_tree_entry *e=NULL;int rc=git_tree_entry_bypath(&e,t,p);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 if(!rc){fputs(",\"entry\":",stdout);entry_data(e);}putchar('}');git_tree_entry_free(e);
}
typedef struct {int count;const char *skip;int stop;} visit_state;
static int visit_entry(const char *p,const git_tree_entry *e,void *payload) {
 visit_state *s=payload;if(s->count++>100)exit(124);if(s->count>1)putchar(',');
 putchar('[');helper_json_string(p);putchar(',');entry_data(e);putchar(']');
 if(s->stop)return -77;
 if(s->skip && !strcmp(git_tree_entry_name(e),s->skip))return 1;
 return 0;
}
static void walk_value(const char *label,git_tree *t,git_treewalk_mode mode,const char *skip,int stop) {
 visit_state s={0,skip,stop};start(label);fputs(",\"visits\":[",stdout);
 int rc=git_tree_walk(t,mode,visit_entry,&s);
 fputs("],\"status\":",stdout);helper_capture_status(rc);putchar('}');
}
static void peel_value(const char *label,git_object *o,git_object_t kind) {
 git_object *p=NULL;int rc=git_object_peel(&p,o,kind);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 if(!rc){char id[GIT_OID_MAX_HEXSIZE+1];git_oid_tostr(id,sizeof(id),git_object_id(p));
 fputs(",\"oid\":",stdout);helper_json_string(id);printf(",\"kind\":%d",git_object_type(p));}
 putchar('}');git_object_free(p);
}
'''


def snapshot_probe(sdk, root, body):
    return object_probe(sdk, root, body, _SNAPSHOT_SUPPORT)


SNAPSHOT_OPEN = 'REQUIRE("open",git_repository_open(&repo,path("repo")));\n'


def snapshot_entries(row):
    entries = row['entries']
    assert len({e[0] for e in entries}) == len(entries), row
    return {name: (oid, mode, kind) for name, oid, mode, kind in entries}
