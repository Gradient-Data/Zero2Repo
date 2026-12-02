# feature: F20
"""Linked-tree fixtures and public worktree observations."""
from F02_helpers import fixture_repository
from F04_helpers import object_git

_WORKTREE_SUPPORT = r'''
#include <unistd.h>
static void wt_value(const char *label,git_worktree *wt) {
 start(label);fputs(",\"name\":",stdout);helper_json_string(git_worktree_name(wt));
 fputs(",\"path\":",stdout);helper_json_string(git_worktree_path(wt));putchar('}');
}
static void wt_list(const char *label,git_repository *repo) {
 git_strarray a={0};int rc=git_worktree_list(&a,repo);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);fputs(",\"names\":[",stdout);
 if(!rc)for(size_t i=0;i<a.count;i++){if(i)putchar(',');helper_json_string(a.strings[i]);}
 fputs("]}",stdout);git_strarray_dispose(&a);
}
static void wt_locked(const char *label,git_worktree *wt) {
 git_buf b=GIT_BUF_INIT;int rc=git_worktree_is_locked(&b,wt);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 fputs(",\"reason\":",stdout);helper_json_bytes(b.ptr,b.size);putchar('}');git_buf_dispose(&b);
}
'''

WT_OPEN = '''REQUIRE("open",git_repository_open(&repo,path("repo")));
git_worktree *wt=NULL,*other=NULL;git_repository *linked=NULL;
git_reference *r=NULL,*s=NULL;git_worktree_add_options add=GIT_WORKTREE_ADD_OPTIONS_INIT;
git_worktree_prune_options prune=GIT_WORKTREE_PRUNE_OPTIONS_INIT;
'''
WT_ADD = '''REQUIRE("add",git_worktree_add(&wt,repo,"linked",path("linked"),NULL));
REQUIRE("linked_open",git_repository_open_from_worktree(&linked,wt));
'''


def worktree_probe(sdk, root, body):
    # checkout_probe already supplies index, reference and HEAD-log readers.
    from F04_helpers import object_probe
    from F05_helpers import _SNAPSHOT_SUPPORT
    from F06_helpers import _COMMIT_SUPPORT
    from F07_helpers import _REFERENCE_SUPPORT
    from F10_helpers import _INDEX_SUPPORT
    return object_probe(sdk, root, body, _SNAPSHOT_SUPPORT + _COMMIT_SUPPORT + _REFERENCE_SUPPORT + _INDEX_SUPPORT + _WORKTREE_SUPPORT)


def worktree_fixture(root):
    repo = fixture_repository(root, commit=True)
    first = object_git(root, repo, 'rev-parse', 'HEAD').decode().strip()
    (repo / 'content').write_bytes(b'selected branch payload\n')
    object_git(root, repo, 'commit', '-am', 'second')
    second = object_git(root, repo, 'rev-parse', 'HEAD').decode().strip()
    object_git(root, repo, 'branch', 'available', first)
    object_git(root, repo, 'branch', 'spare', first)
    return repo, first, second


def worktree_codes(rows, **expected):
    for label, code in expected.items():
        assert rows[label]['status']['return_code'] == code, rows[label]
