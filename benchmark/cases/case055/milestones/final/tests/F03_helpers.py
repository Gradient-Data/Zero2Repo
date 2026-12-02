# feature: F03
"""Public path-policy observations, serialized without interpreting failures."""
import json
from F01_helpers import _CONFIG_SUPPORT, configuration_environment
from _helpers import run_probe, git_fixture

_POLICY_SUPPORT = r'''
#include <nex2/sys/filter.h>
static void scalar(const char *label, int value) {
 start(label); printf(",\"status\":{\"return_code\":0,\"error\":null},\"value\":%d}", value);
}
static void selection(const char *label, int rc, git_pathspec_match_list *m, int diff) {
 size_t i; start(label); fputs(",\"status\":", stdout); helper_capture_status(rc);
 fputs(",\"paths\":[", stdout);
 if (!rc) for(i=0;i<git_pathspec_match_list_entrycount(m);i++) {
  if(i) putchar(',');
  helper_json_string(diff ? git_pathspec_match_list_diff_entry(m,i)->new_file.path : git_pathspec_match_list_entry(m,i));
 }
 fputs("],\"failed\":[",stdout);
 if (!rc) for(i=0;i<git_pathspec_match_list_failed_entrycount(m);i++) {
  if(i) putchar(','); helper_json_string(git_pathspec_match_list_failed_entry(m,i));
 }
 fputs("]}",stdout); git_pathspec_match_list_free(m);
}
static void ignored(const char *label, git_repository *repo, const char *p) {
 int value=-1,rc=git_ignore_path_is_ignored(&value,repo,p);
 start(label); fputs(",\"status\":",stdout); helper_capture_status(rc); printf(",\"value\":%d}",value);
}
static void attr_data(const char *name, const char *v) {
 putchar('['); helper_json_string(name); printf(",%d,",(int)git_attr_value(v));
 if (GIT_ATTR_HAS_VALUE(v)) helper_json_string(v); else fputs("null",stdout); putchar(']');
}
static void attribute(const char *label, git_repository *repo, const char *p, const char *name, unsigned flags) {
 const char *v=NULL; int rc=git_attr_get(&v,repo,flags,p,name);
 start(label); fputs(",\"status\":",stdout); helper_capture_status(rc); fputs(",\"attribute\":",stdout);
 if(!rc) attr_data(name,v); else fputs("null",stdout); putchar('}');
}
static int attr_cb(const char *name,const char *v,void *payload) {
 int *n=payload; if((*n)++) putchar(','); attr_data(name,v); return 0;
}
static void attributes(const char *label,git_repository *repo,const char *p) {
 int n=0,rc; start(label); fputs(",\"attributes\":[",stdout);
 rc=git_attr_foreach(repo,0,p,attr_cb,&n); fputs("],\"status\":",stdout); helper_capture_status(rc); putchar('}');
}
static void convert(const char *label,git_repository *repo,git_blob *blob,const char *p,int mode,unsigned flags,const char *data,size_t len) {
 git_filter_list *fl=NULL; git_buf out=GIT_BUF_INIT;
 int rc=git_filter_list_load(&fl,repo,blob,p,mode,flags|GIT_FILTER_NO_SYSTEM_ATTRIBUTES);
 char loadlabel[256]; snprintf(loadlabel,sizeof(loadlabel),"%s_load",label); status(loadlabel,rc);
 if(!rc) {
  rc=blob && mode==GIT_FILTER_TO_WORKTREE ? git_filter_list_apply_to_blob(&out,fl,blob) : git_filter_list_apply_to_buffer(&out,fl,data,len);
  start(label); fputs(",\"status\":",stdout); helper_capture_status(rc); fputs(",\"bytes\":",stdout);
  helper_json_bytes(out.ptr,out.size); putchar('}');
 }
 git_buf_dispose(&out); git_filter_list_free(fl);
}
static int custom_apply(git_filter *self,void **payload,git_buf *to,const git_buf *from,const git_filter_source *src) {
 size_t i; (void)self;(void)payload;(void)src;
 if(from->size && from->ptr[0]=='!') {if(git_error_set_str(GIT_ERROR_FILTER,"caller refusal")!=0){fputs("error setup failed\n",stderr);exit(125);}return -1;}
 if(git_buf_grow(to,from->size+1)<0) return -1;
 for(i=0;i<from->size;i++) to->ptr[i]=from->ptr[i]^0x20;
 to->ptr[from->size]=0; to->size=from->size; return 0;
}
'''


def policy_probe(sdk, root, body, *, env=None):
    source = _CONFIG_SUPPORT + _POLICY_SUPPORT + r'''
int probe_main(int argc,char **argv) {
 git_repository *repo=NULL; git_index *idx=NULL; git_tree *tree=NULL; git_diff *diff=NULL; git_blob *blob=NULL;
 git_pathspec *ps=NULL; git_pathspec_match_list *m=NULL;
 root=argv[1]; putchar('[');
#define REQUIRE(label,expr) do {int r_=(expr);status(label,r_);if(r_<0) goto done;} while(0)
''' + body + r'''
done:
 git_pathspec_free(ps); git_diff_free(diff); git_tree_free(tree); git_index_free(idx); git_blob_free(blob); git_repository_free(repo);
 putchar(']');return 0;
}
'''
    rows = run_probe(sdk, source, [str(root)], env={**configuration_environment(root), **(env or {})}).data
    assert len({r['label'] for r in rows}) == len(rows), rows
    return {r['label']: r for r in rows}


def compile_selection(patterns):
    if patterns:
        return '{char *patterns[]={' + ','.join(json.dumps(p) for p in patterns) + '}; git_strarray a={patterns,' + str(len(patterns)) + '}; REQUIRE("compile",git_pathspec_new(&ps,&a));}\n'
    return '{git_strarray a={NULL,0}; REQUIRE("compile",git_pathspec_new(&ps,&a));}\n'


def policy_files(repo, files):
    for name, content in files.items():
        p = repo / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content.encode() if isinstance(content, str) else content)


def buffer_call(label, path, data, mode=1, flags=0, blob='NULL'):
    # Explicit byte arrays keep NULs and lengths intact in the public buffer API.
    array = ','.join(str(b) for b in data) or '0'
    return '{const unsigned char data[]={' + array + '}; convert(' + ','.join([json.dumps(label),'repo',blob,json.dumps(path),str(mode),str(flags),'(const char *)data',str(len(data))]) + ');}\n'

def fixture_git(root, repo, *args, input=None):
    return git_fixture('git', list(args), root=root, repository=repo, input=input)

