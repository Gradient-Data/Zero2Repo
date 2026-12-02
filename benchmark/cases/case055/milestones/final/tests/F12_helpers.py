# feature: F12
"""Checkout/status drivers and semantic repository snapshots."""
import json
import os
from pathlib import Path
from F02_helpers import fixture_repository
from F03_helpers import policy_files
from F04_helpers import object_probe, object_git, seed_object
from F05_helpers import _SNAPSHOT_SUPPORT, snapshot_tree
from F06_helpers import _COMMIT_SUPPORT
from F07_helpers import _REFERENCE_SUPPORT
from F10_helpers import _INDEX_SUPPORT

_CHECKOUT_SUPPORT = r'''
static void status_delta(const git_diff_delta *d) {
 if(!d){fputs("null",stdout);return;}
 printf("[%d,",d->status);helper_json_string(d->old_file.path);putchar(',');helper_json_string(d->new_file.path);putchar(']');
}
static void status_list_value(const char *label,git_repository *repo,int show,unsigned flags,const char *pattern) {
 git_status_options o=GIT_STATUS_OPTIONS_INIT;git_status_list *s=NULL;char *p=(char *)pattern;
 o.show=show;o.flags=flags;if(pattern){o.pathspec.strings=&p;o.pathspec.count=1;}
 int rc=git_status_list_new(&s,repo,show<0?NULL:&o);start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 fputs(",\"entries\":[",stdout);
 if(!rc)for(size_t i=0;i<git_status_list_entrycount(s);i++){
 const git_status_entry *e=git_status_byindex(s,i);if(i)putchar(',');printf("[%u,",e->status);
 status_delta(e->head_to_index);putchar(',');status_delta(e->index_to_workdir);putchar(']');}
 fputs("]}",stdout);git_status_list_free(s);
}
static void status_file_value(const char *label,git_repository *repo,const char *p) {
 unsigned flags=0;int rc=git_status_file(&flags,repo,p);start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);printf(",\"flags\":%u}",flags);
}
static void repository_snapshot(const char *label,git_repository *repo) {
 char key[100];git_index *i=NULL;
 snprintf(key,sizeof(key),"%s_head",label);ref_value(key,repo,"HEAD",1);
 snprintf(key,sizeof(key),"%s_index_open",label);int rc=git_repository_index(&i,repo);status(key,rc);
 if(!rc){snprintf(key,sizeof(key),"%s_index",label);index_observation(key,i);}git_index_free(i);
}
'''

CHECKOUT_OPEN = '''REQUIRE("open",git_repository_open(&repo,path("repo")));
git_checkout_options opts=GIT_CHECKOUT_OPTIONS_INIT;
'''


def checkout_probe(sdk, root, body):
    return object_probe(sdk, root, body, _SNAPSHOT_SUPPORT + _COMMIT_SUPPORT + _REFERENCE_SUPPORT + _INDEX_SUPPORT + _CHECKOUT_SUPPORT)


def checkout_target(oid, *, kind='tree'):
    return f'OID("{oid}");REQUIRE("target",git_object_lookup(&obj,repo,&oid,GIT_OBJECT_{kind.upper()}));\n'


def checkout_paths(paths):
    return '{static char *selected[]={' + ','.join(json.dumps(p) for p in paths) + '};opts.paths.strings=selected;opts.paths.count=' + str(len(paths)) + ';}\n'


def checkout_fixture(root, base, target=None, modes=None):
    root.mkdir(parents=True, exist_ok=True)
    repo = fixture_repository(root)
    policy_files(repo, base)
    object_git(root, repo, 'add', '.')
    object_git(root, repo, 'commit', '-m', 'baseline')
    old = object_git(root, repo, 'rev-parse', 'HEAD').decode().strip()
    if target is None:
        tree = object_git(root, repo, 'rev-parse', 'HEAD^{tree}').decode().strip()
    else:
        entries = [(p, seed_object(root, repo, 'blob', data), (modes or {}).get(p, 0o100644)) for p, data in target.items()]
        tree = snapshot_tree(root, repo, entries)
    new = object_git(root, repo, 'commit-tree', tree, '-p', old, input=b'target\n').decode().strip()
    return repo, old, new, tree


def checkout_files(repo):
    """Record bytes, link targets and executable bits, excluding repository metadata."""
    result = {}
    for base, dirs, names in os.walk(repo):
        if base == str(repo) and '.git' in dirs:
            dirs.remove('.git')
        for name in names:
            p = Path(base) / name
            key = p.relative_to(repo).as_posix()
            result[key] = ('link', os.readlink(p)) if p.is_symlink() else ('file', p.read_bytes(), bool(p.stat().st_mode & 0o111))
    return result


def status_map(row):
    assert row['status']['return_code'] == 0, row
    result = {}
    for flags, staged, unstaged in row['entries']:
        delta = unstaged or staged
        assert delta is not None, row
        name = delta[2]
        assert name not in result, row
        result[name] = (flags, staged, unstaged)
    return result
