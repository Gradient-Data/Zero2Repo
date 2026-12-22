# feature: F11
"""Public diff/patch observations and independently authored snapshot fixtures."""
import json
from F04_helpers import object_probe, object_c_bytes, seed_object, object_git
from F05_helpers import snapshot_tree, _SNAPSHOT_SUPPORT
from F06_helpers import _COMMIT_SUPPORT
from F10_helpers import _INDEX_SUPPORT
from F02_helpers import fixture_repository
from F01_helpers import check_config

_DIFF_SUPPORT = r'''
static void diff_file_value(const git_diff_file *f) {
 putchar('[');helper_json_string(f->path);putchar(',');print_oid(&f->id);printf(",%u]",f->mode);
}
static void delta_value(const git_diff_delta *d) {
 printf("{\"kind\":%d,\"flags\":%u,\"similarity\":%u,\"old\":",d->status,d->flags,d->similarity);
 diff_file_value(&d->old_file);fputs(",\"new\":",stdout);diff_file_value(&d->new_file);putchar('}');
}
static void patch_value(const char *label,git_patch *p) {
 size_t ctx,add,del;int rc=git_patch_line_stats(&ctx,&add,&del,p);char tag[128];snprintf(tag,sizeof(tag),"%s_stats",label);status(tag,rc);
 start(label);fputs(",\"status\":{\"return_code\":0,\"error\":null},\"delta\":",stdout);delta_value(git_patch_get_delta(p));
 printf(",\"counts\":[%lu,%lu,%lu],\"hunks\":[",(unsigned long)ctx,(unsigned long)add,(unsigned long)del);
 if(git_patch_num_hunks(p)>100)exit(124);
 for(size_t i=0;i<git_patch_num_hunks(p);i++) {
 const git_diff_hunk *h;size_t n;if(git_patch_get_hunk(&h,&n,p,i))exit(125);
 if(n>1000)exit(124);
 if(i)putchar(',');printf("{\"range\":[%d,%d,%d,%d],\"lines\":[",h->old_start,h->old_lines,h->new_start,h->new_lines);
 for(size_t j=0;j<n;j++){const git_diff_line *l;if(git_patch_get_line_in_hunk(&l,p,i,j))exit(125);
 if(j)putchar(',');printf("[%d,%d,%d,",l->origin,l->old_lineno,l->new_lineno);helper_json_bytes(l->content,l->content_len);putchar(']');}
 fputs("]}",stdout);}
 fputs("]}",stdout);
}
static void diff_value(const char *label,git_diff *d) {
 start(label);fputs(",\"status\":{\"return_code\":0,\"error\":null},\"deltas\":[",stdout);
 if(git_diff_num_deltas(d)>100)exit(124);
 for(size_t i=0;i<git_diff_num_deltas(d);i++){if(i)putchar(',');delta_value(git_diff_get_delta(d,i));}fputs("]}",stdout);
}
static int raw_file(const git_diff_delta *d,float progress,void *payload) {
 (void)progress;start((char *)payload);fputs(",\"status\":{\"return_code\":0,\"error\":null},\"delta\":",stdout);delta_value(d);putchar('}');return 0;
}
static int metric_buffer(void **out,const git_diff_file *f,const char *b,size_t n,void *p){(void)f;(void)b;(void)n;(void)p;*out=malloc(1);return *out?0:-1;}
static int metric_file(void **out,const git_diff_file *f,const char *path,void *p){return metric_buffer(out,f,path,0,p);}
static void metric_free(void *s,void *p){(void)p;free(s);}
static int metric_score(int *s,void *a,void *b,void *p){(void)a;(void)b;*s=*(int *)p;return 0;}
static int apply_file(const git_diff_delta *d,void *p){int mode=*(int *)p;return mode==2?-77:(mode==1&&!strcmp(d->new_file.path,"omit"));}
static int apply_hunk(const git_diff_hunk *h,void *p){int mode=*(int *)p;return mode==2?-77:(mode==1&&h->old_start>5);}
'''


def diff_probe(sdk, root, body):
    return object_probe(sdk, root, body, _SNAPSHOT_SUPPORT + _COMMIT_SUPPORT + _INDEX_SUPPORT + _DIFF_SUPPORT)


def diff_fixture(root, old, new):
    """Maps are independent path -> bytes or (bytes, mode) manifests."""
    repo = fixture_repository(root)
    def tree(files):
        entries = []
        for p, value in files.items():
            data, mode = value if isinstance(value, tuple) else (value, 0o100644)
            entries.append((p, seed_object(root, repo, 'blob', data), mode))
        return snapshot_tree(root, repo, entries)
    a, b = tree(old), tree(new)
    object_git(root, repo, 'read-tree', a)
    for p, value in old.items():
        data, mode = value if isinstance(value, tuple) else (value, 0o100644)
        (repo / p).write_bytes(data); (repo / p).chmod(mode & 0o777)
    return repo, a, b


def diff_setup(a, b):
    return f'''REQUIRE("open",git_repository_open(&repo,path("repo")));
 git_tree *a=NULL,*b=NULL;git_diff *d=NULL;git_patch *p=NULL;
 git_diff_options opts=GIT_DIFF_OPTIONS_INIT;
 OID("{a}");REQUIRE("old_tree",git_tree_lookup(&a,repo,&oid));
 OID("{b}");REQUIRE("new_tree",git_tree_lookup(&b,repo,&oid));
'''


DIFF_CLOSE = 'git_patch_free(p);git_diff_free(d);git_tree_free(a);git_tree_free(b);'


def buffer_patch(old, new, options='NULL'):
    return (f'REQUIRE("patch",git_patch_from_buffers(&p,{object_c_bytes(old)},{len(old)},"file",'
            f'{object_c_bytes(new)},{len(new)},"file",{options}));')


def diff_deltas(rows, label):
    ds = rows[label]['deltas']
    keys = [(d['old'][0], d['new'][0]) for d in ds]
    assert len(set(keys)) == len(keys), ds
    return {k: d for k, d in zip(keys, ds)}


def parse_patch(data):
    return f'REQUIRE("parse",git_diff_from_buffer(&d,{object_c_bytes(data)},{len(data)}));'


def exported_patch(rows, label):
    from _helpers import binary_value
    return binary_value(rows[label]['bytes'])


EXPORT = r'''
REQUIRE("export",git_diff_to_buf(&buf,d,GIT_DIFF_FORMAT_PATCH));
start("exported");fputs(",\"status\":{\"return_code\":0,\"error\":null},\"bytes\":",stdout);helper_json_bytes(buf.ptr,buf.size);putchar('}');
'''
