# feature: F19
"""Local submodule fixtures and public submodule observations."""
from F02_helpers import fixture_repository
from F04_helpers import object_git, object_probe
from F05_helpers import _SNAPSHOT_SUPPORT
from F06_helpers import _COMMIT_SUPPORT
from F07_helpers import _REFERENCE_SUPPORT
from F10_helpers import _INDEX_SUPPORT
from F17_helpers import remote_fixture

_SUBMODULE_SUPPORT = r'''
static void sub_oid(const git_oid *id) {if(id)print_oid(id);else fputs("null",stdout);}
static void sub_value(const char *label,git_submodule *s) {
 unsigned flags=0;int rc=git_submodule_location(&flags,s);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 printf(",\"location\":%u,\"name\":",flags);helper_json_string(git_submodule_name(s));
 fputs(",\"path\":",stdout);helper_json_string(git_submodule_path(s));
 fputs(",\"url\":",stdout);helper_json_string(git_submodule_url(s));
 fputs(",\"branch\":",stdout);helper_json_string(git_submodule_branch(s));
 fputs(",\"head\":",stdout);sub_oid(git_submodule_head_id(s));
 fputs(",\"index\":",stdout);sub_oid(git_submodule_index_id(s));
 fputs(",\"workdir\":",stdout);sub_oid(git_submodule_wd_id(s));putchar('}');
}
static int sub_visit(git_submodule *s,const char *name,void *payload) {
 int *n=payload;if(++*n>100)exit(124);if(*n>1)putchar(',');
 putchar('[');helper_json_string(name);putchar(',');helper_json_string(git_submodule_path(s));putchar(']');return 0;
}
static void sub_list(git_repository *r) {
 int n=0;start("list");fputs(",\"entries\":[",stdout);
 int rc=git_submodule_foreach(r,sub_visit,&n);
 fputs("],\"status\":",stdout);helper_capture_status(rc);putchar('}');
}
static void sub_open(const char *label,git_submodule *s) {
 git_repository *r=NULL;git_reference *h=NULL;int rc=git_submodule_open(&r,s);
 status(label,rc);if(!rc){
 REQUIRE("nested_head",git_repository_head(&h,r));
 oid_value("nested_oid",git_reference_target(h));
 start("nested_location");fputs(",\"status\":{\"return_code\":0,\"error\":null},\"value\":",stdout);
 helper_json_string(git_repository_workdir(r));putchar('}');
 git_object *o=NULL;git_tree *t=NULL;git_tree_entry *e=NULL;
 REQUIRE("nested_commit",git_reference_peel(&o,h,GIT_OBJECT_COMMIT));
 REQUIRE("nested_tree",git_commit_tree(&t,(git_commit *)o));
 REQUIRE("nested_entry",git_tree_entry_bypath(&e,t,"content"));
 blob_value("nested_content",r,git_tree_entry_id(e));
 git_tree_entry_free(e);git_tree_free(t);git_object_free(o);
 }done:git_reference_free(h);git_repository_free(r);
}
static void sub_status(const char *label,git_repository *r,const char *p,git_submodule_ignore_t ignore) {
 unsigned f=0;int rc=git_submodule_status(&f,r,p,ignore);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);printf(",\"flags\":%u}",f);
}
static void sub_resolve(const char *label,git_repository *r,const char *url) {
 git_buf b=GIT_BUF_INIT;int rc=git_submodule_resolve_url(&b,r,url);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 fputs(",\"value\":",stdout);helper_json_string(rc?NULL:b.ptr);putchar('}');git_buf_dispose(&b);
}
'''

SUB_OPEN = '''REQUIRE("open",git_repository_open(&repo,path("repo")));
git_submodule *sm=NULL;REQUIRE("lookup",git_submodule_lookup(&sm,repo,"component"));
'''


def submodule_probe(sdk, root, body):
    return object_probe(sdk, root, body, _SNAPSHOT_SUPPORT + _COMMIT_SUPPORT +
                        _REFERENCE_SUPPORT + _INDEX_SUPPORT + _SUBMODULE_SUPPORT)


def submodule_fixture(root, *, populated=True):
    root.mkdir(parents=True, exist_ok=True)
    source, ids, orphan, content = remote_fixture(root)
    repo = fixture_repository(root, commit=True)
    if populated:
        object_git(root, repo, '-c', 'protocol.file.allow=always', 'submodule', 'add',
                   '--name', 'component', str(source), 'deps/unit')
        object_git(root, repo, 'config', '-f', '.gitmodules', 'submodule.component.branch', 'primary')
        object_git(root, repo / 'deps/unit', 'checkout', '--detach', ids[0])
        object_git(root, repo, 'add', '.gitmodules', 'deps/unit')
        object_git(root, repo, 'commit', '-m', 'record submodule')
    else:
        (repo / '.gitmodules').write_text(
            '[submodule "component"]\n path = deps/unit\n url = ' + str(source) + '\n branch = primary\n')
        object_git(root, repo, 'add', '.gitmodules')
        object_git(root, repo, 'update-index', '--add', '--cacheinfo', '160000,' + ids[0] + ',deps/unit')
        object_git(root, repo, 'commit', '-m', 'record declaration')
    return repo, source, ids, content


def submodule_index_target(root, repo, oid):
    object_git(root, repo, 'update-index', '--cacheinfo', '160000,' + oid + ',deps/unit')
