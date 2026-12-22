# feature: F09
"""History fixtures and public observations; Git supplies standard oracles."""
import json
import re
from F02_helpers import fixture_repository
from F04_helpers import object_git, seed_object, object_probe
from F05_helpers import snapshot_tree
from F06_helpers import _COMMIT_SUPPORT
from F07_helpers import REFERENCE_OPEN
from _helpers import git_oracle


def history_fixture(root):
    repo = fixture_repository(root, bare=True)
    old = seed_object(root, repo, 'blob', b'old\n')
    new = seed_object(root, repo, 'blob', b'changed\n')
    other = seed_object(root, repo, 'blob', b'other\n')
    trees = [snapshot_tree(root, repo, entries) for entries in [
        [('focus', old, 0o100644)], [('focus', new, 0o100644)],
        [('focus', old, 0o100644), ('other', other, 0o100644)],
        [('focus', new, 0o100644), ('other', other, 0o100644)]]]
    specs = {'a': ([], 100, 0), 'b': (['a'], 600, 1), 'c': (['a'], 900, 2),
             'd': (['b'], 200, 1), 'm': (['d', 'c'], 300, 3),
             'n': (['m'], 700, 3), 'u': ([], 800, 0),
             'x': (['b', 'c'], 1000, 3), 'y': (['c', 'b'], 1100, 3)}
    ids = {}
    for name, (parents, timestamp, tree) in specs.items():
        data = (f'tree {trees[tree]}\n' + ''.join(f'parent {ids[p]}\n' for p in parents) +
                f'author History <h@example.invalid> {1700000000+timestamp} +0000\n'
                f'committer History <h@example.invalid> {1700000000+timestamp} +0000\n\n{name}\n').encode()
        ids[name] = seed_object(root, repo, 'commit', data)
    object_git(root, repo, 'update-ref', '--create-reflog', 'refs/heads/topic', ids['b'])
    object_git(root, repo, 'update-ref', '--create-reflog', 'refs/heads/topic', ids['n'])
    object_git(root, repo, 'update-ref', 'refs/heads/side', ids['c'])
    object_git(root, repo, 'tag', '-a', 'release-old', ids['a'], '-m', 'old')
    object_git(root, repo, 'tag', '-a', 'release-side', ids['c'], '-m', 'side')
    object_git(root, repo, 'tag', 'light', ids['n'])
    return repo, ids, specs


def history_standard(root, repo, args, *, check=True):
    return git_oracle('git', args, root=root, repository=repo, check=check)


_HISTORY_SUPPORT = r'''
static void revision_value(const char *label,git_repository *repo,const char *expr,int mode) {
 git_object *o=NULL;git_reference *ref=NULL;git_revspec range={0};int rc;
 if(mode==2)rc=git_revparse(&range,repo,expr);
 else if(mode==1)rc=git_revparse_ext(&o,&ref,repo,expr);
 else rc=git_revparse_single(&o,repo,expr);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 if(!rc){if(mode==2){printf(",\"flags\":%u,\"from\":",range.flags);print_oid(git_object_id(range.from));
 fputs(",\"to\":",stdout);print_oid(git_object_id(range.to));}
 else {fputs(",\"oid\":",stdout);print_oid(git_object_id(o));printf(",\"kind\":%d,\"ref\":",git_object_type(o));helper_json_string(ref?git_reference_name(ref):NULL);}}
 putchar('}');git_object_free(o);git_reference_free(ref);git_object_free(range.from);git_object_free(range.to);
}
static void walk_value(const char *label,git_revwalk *w) {
 git_oid id;int rc,n=0;start(label);fputs(",\"oids\":[",stdout);
 while((rc=git_revwalk_next(&id,w))==0){if(n++)putchar(',');if(n>100)exit(124);print_oid(&id);}
 fputs("],\"status\":",stdout);helper_capture_status(rc);putchar('}');
}
static void bases_value(const char *label,git_repository *repo,git_oid *a,git_oid *b,int all) {
 git_oid id;git_oidarray out={0};int rc=all?git_merge_bases(&out,repo,a,b):git_merge_base(&id,repo,a,b);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);fputs(",\"oids\":[",stdout);
 if(!rc){if(all){for(size_t i=0;i<out.count;i++){if(i)putchar(',');print_oid(&out.ids[i]);}}else print_oid(&id);}
 fputs("]}",stdout);git_oidarray_dispose(&out);
}
static void describe_value(const char *label,git_repository *repo,const char *id,git_describe_options *opts,unsigned int minimum) {
 git_object *o=NULL;git_describe_result *result=NULL;git_buf out=GIT_BUF_INIT;git_oid oid;
 git_describe_format_options fmt=GIT_DESCRIBE_FORMAT_OPTIONS_INIT;
 if(minimum)fmt.abbreviated_size=minimum;
 require_oid(&oid,id,GIT_OID_SHA1);int rc=git_object_lookup(&o,repo,&oid,GIT_OBJECT_COMMIT);
 if(rc)exit(125);
 rc=git_describe_commit(&result,o,opts);start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 if(!rc){rc=git_describe_format(&out,result,&fmt);fputs(",\"format_status\":",stdout);helper_capture_status(rc);
 if(!rc){fputs(",\"text\":",stdout);helper_json_bytes(out.ptr,out.size);}}
 putchar('}');git_buf_dispose(&out);git_describe_result_free(result);git_object_free(o);
}
'''


def history_probe(sdk, root, body):
    return object_probe(sdk, root, REFERENCE_OPEN + body, _COMMIT_SUPPORT + _HISTORY_SUPPORT)


def revision_call(label, expression, mode=0):
    return f'revision_value({json.dumps(label)},repo,{json.dumps(expression)},{mode});\n'


def walk_calls(label, ids, starts, *, hides=(), sort=0, first=False, path=None):
    text = '{git_revwalk *w=NULL;git_pathspec *ps=NULL;\n'
    text += f'REQUIRE("new_{label}",git_revwalk_new(&w,repo));REQUIRE("sort_{label}",git_revwalk_sorting(w,{sort}));\n'
    if first:
        text += f'REQUIRE("first_{label}",git_revwalk_simplify_first_parent(w));\n'
    if path:
        text += f'char *paths[]={{{json.dumps(path)}}};git_strarray paths_array={{paths,1}};\n'
        text += f'REQUIRE("pathnew_{label}",git_pathspec_new(&ps,&paths_array));REQUIRE("path_{label}",git_revwalk_pathspec(w,ps));\n'
    for i, name in enumerate(starts):
        text += f'OID("{ids[name]}");REQUIRE("push_{label}{i}",git_revwalk_push(w,&oid));\n'
    for i, name in enumerate(hides):
        text += f'OID("{ids[name]}");REQUIRE("hide_{label}{i}",git_revwalk_hide(w,&oid));\n'
    text += f'walk_value("{label}",w);git_revwalk_free(w);git_pathspec_free(ps);}}\n'
    return text


def check_walk(row, expected):
    assert row['status']['return_code'] == -31, row  # GIT_ITEROVER
    assert len(row['oids']) == len(expected) and set(row['oids']) == set(expected), row


def describe_oracle(root, repo, target, args=()):
    """Standard default search outcomes; None denotes absence of an eligible name."""
    outcomes = set()
    for budget in (10,):
        result = history_standard(root, repo, ['describe', f'--candidates={budget}', *args, target], check=False)
        if result.returncode == 0:
            value = result.stdout.decode().strip()
            match = re.fullmatch(r'(.+)-(\d+)-g([0-9a-f]+)', value)
            outcomes.add((match[1], int(match[2])) if match else (value, None))
        else:
            assert result.returncode == 128, result
            outcomes.add(None)
    return outcomes


def check_description(row, outcomes, oid, minimum=7, all_objects=()):
    from _helpers import binary_value
    if row['status']['return_code'] != 0:
        assert row['status']['return_code'] == -3 and None in outcomes, row
        return
    assert row['format_status']['return_code'] == 0, row
    value = binary_value(row['text']).decode('ascii')
    match = re.fullmatch(r'(.+)-(\d+)-g([0-9a-f]+)', value)
    if match:
        assert (match[1], int(match[2])) in outcomes, (value, outcomes)
        abbreviation = match[3]
    elif (value, None) in outcomes:
        return
    else:
        assert ('fallback',) in outcomes, (value, outcomes)
        abbreviation = value
    assert minimum <= len(abbreviation) <= len(oid) and oid.startswith(abbreviation), value
    assert all(not other.startswith(abbreviation) for other in all_objects if other != oid), value
