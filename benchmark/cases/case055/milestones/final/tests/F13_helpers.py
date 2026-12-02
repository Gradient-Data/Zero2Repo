# feature: F13
"""Merge fixtures and observations, composed from prior feature helpers."""
from F02_helpers import fixture_repository
from F04_helpers import object_probe, object_git, seed_object, object_c_bytes
from F01_helpers import check_config
from _helpers import binary_value
from F05_helpers import snapshot_tree, _SNAPSHOT_SUPPORT
from F06_helpers import seed_commit, _COMMIT_SUPPORT
from F07_helpers import _REFERENCE_SUPPORT
from F10_helpers import _INDEX_SUPPORT
from F12_helpers import _CHECKOUT_SUPPORT

_MERGE_SUPPORT = r'''
static void merge_success(const char *label) {
 start(label);fputs(",\"status\":{\"return_code\":0,\"error\":null}",stdout);
}

static void merge_index_content(git_repository *repo,git_index *idx) {
 index_observation("result",idx);
 merge_success("contents");fputs(",\"files\":[",stdout);
 for(size_t i=0;i<git_index_entrycount(idx);i++){
 const git_index_entry *e=git_index_get_byindex(idx,i);git_blob *b=NULL;
 if(i)putchar(',');if(git_blob_lookup(&b,repo,&e->id)<0)exit(125);
 putchar('[');helper_json_string(e->path);printf(",%d,",git_index_entry_stage(e));
 helper_json_bytes(git_blob_rawcontent(b),git_blob_rawsize(b));putchar(']');git_blob_free(b);}
 fputs("]}",stdout);
}
static void merge_state(const char *label,git_repository *repo) {
 merge_success(label);printf(",\"value\":%d}",git_repository_state(repo));
}
'''


def merge_probe(sdk, root, body):
    return object_probe(sdk, root, body, _SNAPSHOT_SUPPORT + _COMMIT_SUPPORT + _REFERENCE_SUPPORT + _INDEX_SUPPORT + _CHECKOUT_SUPPORT + _MERGE_SUPPORT)


def merge_history(root, base, ours, theirs, extra=None):
    root.mkdir(parents=True, exist_ok=True)
    repo = fixture_repository(root)
    def commit(files, parents, message):
        tree = snapshot_tree(root, repo, [(p, seed_object(root, repo, 'blob', data), 0o100644) for p, data in files.items()])
        return seed_commit(root, repo, tree, parents, message)
    a = commit(base, [], b'base\n')
    o = commit(ours, [a], b'ours\n')
    t = commit(theirs, [a], b'theirs\n')
    ids = [a, o, t]
    if extra is not None:
        ids.append(commit(extra, [a], b'extra\n'))
    object_git(root, repo, 'update-ref', 'HEAD', o)
    object_git(root, repo, 'reset', '--hard', o)
    return repo, ids


MERGE_OPEN = 'REQUIRE("open",git_repository_open(&repo,path("repo")));\n'


def merge_heads(ids):
    text = f'git_annotated_commit *heads[{len(ids)}]={{0}};\n'
    for i, oid in enumerate(ids):
        text += f'OID("{oid}");REQUIRE("head{i}",git_annotated_commit_lookup(&heads[{i}],repo,&oid));\n'
    return text


def repository_merge(ids, suffix=''):
    return (MERGE_OPEN + merge_heads(ids) +
            f'CALL("merge",git_merge(repo,(const git_annotated_commit **)heads,{len(ids)},NULL,NULL));'
            'repository_snapshot("after",repo);merge_state("state",repo);' + suffix +
            ''.join(f'git_annotated_commit_free(heads[{i}]);' for i in range(len(ids))))


def file_merge(sdk, root, base, ours, theirs, favor=None):
    body = 'git_merge_file_input a=GIT_MERGE_FILE_INPUT_INIT,o=GIT_MERGE_FILE_INPUT_INIT,t=GIT_MERGE_FILE_INPUT_INIT;git_merge_file_result r={0};git_merge_file_options opts=GIT_MERGE_FILE_OPTIONS_INIT;'
    for name, data in (('a', base), ('o', ours), ('t', theirs)):
        body += f'{name}.ptr={object_c_bytes(data)};{name}.size={len(data)};'
    if favor is not None:
        body += f'opts.favor={favor};'
    body += 'CALL("merge_file",git_merge_file(&r,&a,&o,&t,' + ('&opts' if favor is not None else 'NULL') + r'''));merge_success("file");printf(",\"automergeable\":%u,\"data\":",r.automergeable);helper_json_bytes(r.ptr,r.len);putchar(125);git_merge_file_result_free(&r);'''
    rows = merge_probe(sdk, root, body)
    check_config(rows)
    return rows['file']['automergeable'], binary_value(rows['file']['data'])




def check_unresolved_content(data, base, ours, theirs):
    """Retain compatible context once; leave conflict presentation unpinned."""
    prefix = ours.split(b'center ours\n', 1)[0]
    suffix = theirs.split(b'center theirs\n', 1)[1]
    assert prefix in data and suffix in data
    before = data.index(prefix) + len(prefix)
    after = data.index(suffix)
    assert before <= after
    region = data[before:after].splitlines(keepends=True)
    assert b'center ours\n' in region and b'center theirs\n' in region
    lines = data.splitlines(keepends=True)
    for line in (prefix + suffix).splitlines(keepends=True):
        if line.strip():
            assert lines.count(line) == 1, data
    assert b'header base\n' not in lines and b'footer base\n' not in lines
