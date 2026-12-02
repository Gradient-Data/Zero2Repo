# feature: F15
"""Stash public operations composed with existing semantic snapshots."""
import json
from F01_helpers import check_config
from F03_helpers import policy_files
from F04_helpers import object_git
from F10_helpers import index_expected, check_index
from F12_helpers import checkout_fixture, checkout_files
from F13_helpers import MERGE_OPEN

_STASH_SUPPORT = r'''
static int stash_entry(size_t index,const char *message,const git_oid *id,void *payload) {
 int *n=payload;if(++*n>100)exit(124);if(*n>1)putchar(',');
 printf("[%lu,",(unsigned long)index);helper_json_string(message);putchar(',');print_oid(id);putchar(']');return 0;
}
static void stash_list(const char *label,git_repository *repo) {
 int n=0;start(label);fputs(",\"items\":[",stdout);
 int rc=git_stash_foreach(repo,stash_entry,&n);fputs("],\"status\":",stdout);helper_capture_status(rc);putchar('}');
}
static void stash_save(const char *label,git_repository *repo,const char *message,unsigned flags,int options) {
 git_signature *sig=NULL;git_oid id;git_stash_save_options o=GIT_STASH_SAVE_OPTIONS_INIT;
 if(git_signature_new(&sig,"Stash Author","stash@example.invalid",1700000200,0)<0)exit(125);
 o.stasher=sig;o.message=message;o.flags=flags;
 int rc=options?git_stash_save_with_opts(&id,repo,&o):git_stash_save(&id,repo,sig,message,flags);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 if(!rc){fputs(",\"oid\":",stdout);print_oid(&id);}putchar('}');git_signature_free(sig);
}
'''


def stash_probe(sdk, root, body):
    # merge_probe already provides index, HEAD and checkout observations.
    from F13_helpers import _MERGE_SUPPORT
    from F05_helpers import _SNAPSHOT_SUPPORT
    from F06_helpers import _COMMIT_SUPPORT
    from F07_helpers import _REFERENCE_SUPPORT
    from F10_helpers import _INDEX_SUPPORT
    from F12_helpers import _CHECKOUT_SUPPORT
    from F04_helpers import object_probe
    return object_probe(sdk, root, MERGE_OPEN + body,
                        _SNAPSHOT_SUPPORT + _COMMIT_SUPPORT + _REFERENCE_SUPPORT +
                        _INDEX_SUPPORT + _CHECKOUT_SUPPORT + _MERGE_SUPPORT + _STASH_SUPPORT)


def stash_check(rows, failures=None):
    expected = dict(failures or {})
    for label, row in rows.items():
        if 'entries' in row:
            expected[label] = (-31, None)
    check_config(rows, failures=expected)


def stash_fixture(root):
    base = {'.gitignore': b'*.ignored\n', 'staged': b'base staged\n',
            'work': b'base work\n', 'untouched': b'leave alone\n'}
    repo, _, _, _ = checkout_fixture(root, base)
    staged = base | {'staged': b'saved staged\n', 'added': b'staged addition\n'}
    policy_files(repo, staged)
    object_git(root, repo, 'add', '.')
    work = staged | {'staged': b'saved unstaged on staged\n', 'work': b'saved work\n'}
    extras = {'loose': b'untracked payload\n', 'cache.ignored': b'ignored payload\n'}
    policy_files(repo, work | extras)
    return repo, base, staged, work, extras


def stash_save_call(flags='0', *, label='save', message='chosen stash', options=False):
    return f'stash_save("{label}",repo,{json.dumps(message)},{flags},{int(options)});'


def stash_restore_call(*, pop=False, reinstate=False, index=0, label='restore'):
    return ('{git_stash_apply_options o=GIT_STASH_APPLY_OPTIONS_INIT;'
            + ('o.flags=GIT_STASH_APPLY_REINSTATE_INDEX;' if reinstate else '')
            + f'CALL("{label}",git_stash_{"pop" if pop else "apply"}(repo,{index},&o));}}')


def stash_clean(root, repo):
    object_git(root, repo, 'reset', '--hard', 'HEAD')
    object_git(root, repo, 'clean', '-fdx')


def stash_assert_state(sdk, root, repo, index, files):
    rows = stash_probe(sdk, root, 'repository_snapshot("state",repo);')
    stash_check(rows)
    check_index(rows, 'state_index', [index_expected(p, b) for p, b in index.items()], ordered=False)
    actual = checkout_files(repo)
    expected = {p: ('file', b, False) for p, b in files.items()}
    assert actual == expected, (actual, expected)


def stash_index_snapshot(sdk, root):
    rows = stash_probe(sdk, root, 'repository_snapshot("state",repo);')
    stash_check(rows)
    return rows['state_index']['entries']
