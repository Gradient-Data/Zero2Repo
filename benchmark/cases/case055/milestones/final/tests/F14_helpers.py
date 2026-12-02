# feature: F14
"""Public replay drivers, built on earlier fixture and observation helpers."""
import json
from F02_helpers import fixture_repository
from F04_helpers import object_git, seed_object, object_c_bytes
from F05_helpers import snapshot_tree
from F06_helpers import seed_commit, COMMITTER, AUTHOR
from F13_helpers import MERGE_OPEN


def replay_tree(root, repo, files):
    return snapshot_tree(root, repo, [(p, seed_object(root, repo, 'blob', data), 0o100644) for p, data in files.items()])


def replay_commit(root, repo, files, parents=(), message=b'operation\n'):
    return seed_commit(root, repo, replay_tree(root, repo, files), parents, message)


def replay_fixture(root, conflict=False, applied=False):
    root.mkdir(parents=True, exist_ok=True)
    repo = fixture_repository(root)
    base = {'f': b'base\n', 'keep': b'keep\n'}
    first = base | {'f': b'first\n'}
    second = first | {'new': b'second\n'}
    target = base | ({'f': b'target\n'} if conflict else {'target': b'onto\n'})
    if applied:
        target = first | {'target': b'onto\n'}
    a = replay_commit(root, repo, base, message=b'root\n')
    b = replay_commit(root, repo, first, [a], b'first message\n')
    c = replay_commit(root, repo, second, [b], b'second message\n')
    t = replay_commit(root, repo, target, [a], b'target message\n')
    object_git(root, repo, 'update-ref', 'refs/heads/replay', c)
    object_git(root, repo, 'symbolic-ref', 'HEAD', 'refs/heads/replay')
    object_git(root, repo, 'reset', '--hard', c)
    return repo, (a, b, c, t), (base, first, second, target)


_REPLAY_SUPPORT = r'''
static void replay_operations(git_rebase *r,const char *label) {
 size_t n=git_rebase_operation_entrycount(r);if(n>100)exit(124);
 merge_success(label);printf(",\"current\":%zu,\"operations\":[",git_rebase_operation_current(r));
 for(size_t i=0;i<n;i++){
 git_rebase_operation *op=git_rebase_operation_byindex(r,i);if(!op)exit(125);
 if(i)putchar(',');printf("[%d,",op->type);print_oid(&op->id);putchar(']');}fputs("]}",stdout);
}
static void replay_next(git_rebase *r,const char *label) {
 git_rebase_operation *op=NULL;int rc=git_rebase_next(&op,r);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 if(!rc){printf(",\"type\":%d,\"oid\":",op->type);print_oid(&op->id);}putchar('}');
}
static void replay_save(git_repository *repo,git_rebase *r,const char *label,git_signature *a,git_signature *c,const char *message) {
 git_oid id;git_commit *commit=NULL;char key[100];int rc=git_rebase_commit(&id,r,a,c,NULL,message);
 status(label,rc);if(!rc){if(git_commit_lookup(&commit,repo,&id)<0)exit(125);
 snprintf(key,sizeof(key),"%s_value",label);commit_value(key,commit);git_commit_free(commit);}
}
static void replay_index(git_repository *repo,git_rebase *r,int memory,const char *label) {
 git_index *idx=NULL;int rc=memory?git_rebase_inmemory_index(&idx,r):git_repository_index(&idx,repo);
 if(rc<0)exit(125);index_observation(label,idx);git_index_free(idx);
}
static void replay_edit(git_repository *repo,git_rebase *r,int memory,const char *name,const char *data,size_t size) {
 git_index *idx=NULL;git_oid id;git_index_entry e={0};
 if((memory?git_rebase_inmemory_index(&idx,r):git_repository_index(&idx,repo))<0)exit(125);
 if(git_blob_create_from_buffer(&id,repo,data,size)<0)exit(125);
 if(git_index_has_conflicts(idx) && git_index_conflict_cleanup(idx)<0)exit(125);
 e.path=name;e.mode=GIT_FILEMODE_BLOB;e.id=id;if(git_index_add(idx,&e)<0)exit(125);
 if(!memory){if(git_index_write(idx)<0)exit(125);char p[4096];snprintf(p,sizeof(p),"%s%s",git_repository_workdir(repo),name);
 FILE *f=fopen(p,"wb");if(!f)exit(125);if(fwrite(data,1,size,f)!=size)exit(125);fclose(f);}
 git_index_free(idx);
}
'''


def replay_probe(sdk, root, body):
    from F04_helpers import object_probe
    from F05_helpers import _SNAPSHOT_SUPPORT
    from F06_helpers import _COMMIT_SUPPORT
    from F07_helpers import _REFERENCE_SUPPORT
    from F10_helpers import _INDEX_SUPPORT
    from F12_helpers import _CHECKOUT_SUPPORT
    from F13_helpers import _MERGE_SUPPORT
    return object_probe(sdk, root, body, _SNAPSHOT_SUPPORT + _COMMIT_SUPPORT + _REFERENCE_SUPPORT + _INDEX_SUPPORT + _CHECKOUT_SUPPORT + _MERGE_SUPPORT + _REPLAY_SUPPORT)


def rebase_start(ids, memory=False, upstream=True, onto=True):
    a, b, c, t = ids
    text = MERGE_OPEN + 'git_rebase *r=NULL;git_rebase_options opts=GIT_REBASE_OPTIONS_INIT;git_annotated_commit *branch=NULL,*up=NULL,*target=NULL;git_signature *sig=NULL,*author=NULL;'
    for name, value in [('up', a), ('target', t)]:
        text += f'OID("{value}");REQUIRE("{name}",git_annotated_commit_lookup(&{name},repo,&oid));'
    # Use a reference-backed branch so finish can update it.
    text += 'git_reference *br=NULL;REQUIRE("branch_ref",git_reference_lookup(&br,repo,"refs/heads/replay"));REQUIRE("named_branch",git_annotated_commit_from_ref(&branch,repo,br));git_reference_free(br);'
    for name, sig in [('sig', COMMITTER), ('author', AUTHOR)]:
        text += f'REQUIRE("{name}",git_signature_new(&{name},{json.dumps(sig[0])},{json.dumps(sig[1])},{sig[2]},{sig[3]}));'
    text += f'opts.inmemory={int(memory)};CALL("init",git_rebase_init(&r,repo,branch,{"up" if upstream else "NULL"},{"target" if onto else "NULL"},&opts));'
    return text


REPLAY_FREE = 'git_rebase_free(r);git_annotated_commit_free(branch);git_annotated_commit_free(up);git_annotated_commit_free(target);git_signature_free(sig);git_signature_free(author);'


def replay_created(row, root, repo, files, parent, message, author=None):
    assert row['tree'] == replay_tree(root, repo, files), row
    assert row['parents'] == [parent], row
    assert row['committer'] == COMMITTER, row
    assert row['author'] == (author or ['Fixture', 'fixture@example.invalid', 1700000000, 0]), row
    assert row['raw'] == message, row
    return row['oid']
