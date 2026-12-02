# feature: F13
"""Acceptance of merge analysis, content policies and repository completion."""
from F01_helpers import config_sdk, check_config
from _helpers import binary_value
from F03_helpers import policy_files
from F04_helpers import object_git, object_c_bytes
from F06_helpers import seed_commit
from F10_helpers import index_expected, check_index, STAGE_OPTIONS
from F12_helpers import checkout_files
from F13_helpers import merge_probe, merge_history, MERGE_OPEN, merge_heads, repository_merge, file_merge, check_unresolved_content


def test_F13_T01(config_sdk, tmp_path):
    repo, (a, o, t) = merge_history(tmp_path, {'f': b'base\n'}, {'f': b'ours\n'}, {'f': b'theirs\n'})
    tree = object_git(tmp_path, repo, 'rev-parse', a + '^{tree}').decode().strip()
    unrelated = seed_commit(tmp_path, repo, tree, message=b'unrelated\n')
    for current, incoming, bits in ((o, a, 2), (a, o, 5), (o, t, 1), (o, unrelated, 1), (None, t, 12)):
        if current:
            object_git(tmp_path, repo, 'update-ref', 'HEAD', current)
        else:
            object_git(tmp_path, repo, 'symbolic-ref', 'HEAD', 'refs/heads/unborn')
        for preference, value in (('true', 0), ('false', 1), ('only', 2)):
            object_git(tmp_path, repo, 'config', 'merge.ff', preference)
            body = MERGE_OPEN + merge_heads([incoming]) + r'''
 git_merge_analysis_t analysis;git_merge_preference_t preference;
 CALL("analysis",git_merge_analysis(&analysis,&preference,repo,(const git_annotated_commit **)heads,1));
 merge_success("answer");printf(",\"analysis\":%u,\"preference\":%u}",analysis,preference);
 '''
            if current:
                body += r'''
 git_reference *ref=NULL;REQUIRE("ref",git_reference_lookup(&ref,repo,"HEAD"));
 CALL("for_ref",git_merge_analysis_for_ref(&analysis,&preference,repo,ref,(const git_annotated_commit **)heads,1));
 merge_success("ref_answer");printf(",\"analysis\":%u,\"preference\":%u}",analysis,preference);git_reference_free(ref);
 '''
            rows = merge_probe(config_sdk, tmp_path, body + 'git_annotated_commit_free(heads[0]);')
            check_config(rows)
            for label in ('answer', 'ref_answer') if current else ('answer',):
                assert rows[label]['analysis'] == bits
                assert rows[label]['preference'] == value


BASE = b'header base\n\nanchor 1\nanchor 2\nanchor 3\n\ncenter base\n\nanchor 4\nanchor 5\nanchor 6\n\nfooter base\n'
OURS = BASE.replace(b'header base', b'header ours').replace(b'center base', b'center ours')
THEIRS = BASE.replace(b'footer base', b'footer theirs').replace(b'center base', b'center theirs')


def test_F13_T02(config_sdk, tmp_path):
    compatible = BASE.replace(b'footer base', b'footer theirs')
    ok, data = file_merge(config_sdk, tmp_path, BASE, OURS, compatible)
    assert ok == 1
    assert data == OURS.replace(b'footer base', b'footer theirs')
    ok, data = file_merge(config_sdk, tmp_path, BASE, OURS, THEIRS)
    assert ok == 0
    check_unresolved_content(data, BASE, OURS, THEIRS)


def test_F13_T03(config_sdk, tmp_path):
    long = b''.join(f'unique source line {i}\n'.encode() for i in range(30))
    modified = long.replace(b'line 15\n', b'line fifteen changed\n')
    base = {'old': long, 'conflict': b'base\n', 'left': b'base\n', 'right': b'base\n'}
    ours = base | {'conflict': b'ours\n', 'left': b'left changed\n'}
    del ours['old']; ours['moved'] = long
    theirs = base | {'old': modified, 'conflict': b'theirs\n', 'right': b'right changed\n'}
    repo, ids = merge_history(tmp_path, base, ours, theirs)
    expected = [index_expected('moved', modified), index_expected('left', ours['left']), index_expected('right', theirs['right'])]
    expected += [index_expected('conflict', data, stage=i) for i, data in enumerate((b'base\n', b'ours\n', b'theirs\n'), 1)]
    for kind in ('trees', 'commits'):
        body = MERGE_OPEN + 'git_index *idx=NULL;git_commit *c[3]={0};git_tree *t[3]={0};git_merge_options opts=GIT_MERGE_OPTIONS_INIT;opts.flags|=GIT_MERGE_FIND_RENAMES;'
        for i, oid in enumerate(ids):
            body += f'OID("{oid}");REQUIRE("commit{i}",git_commit_lookup(&c[{i}],repo,&oid));REQUIRE("tree{i}",git_commit_tree(&t[{i}],c[{i}]));'
        call = 'git_merge_trees(&idx,repo,t[0],t[1],t[2],&opts)' if kind == 'trees' else 'git_merge_commits(&idx,repo,c[1],c[2],&opts)'
        rows = merge_probe(config_sdk, tmp_path, body + f'REQUIRE("merge",{call});merge_index_content(repo,idx);git_index_free(idx);for(int i=0;i<3;i++){{git_tree_free(t[i]);git_commit_free(c[i]);}}')
        check_config(rows, failures={'result': (-31, None)})
        check_index(rows, 'result', expected, ordered=False)
        contents = {(p, stage): binary_value(data) for p, stage, data in rows['contents']['files']}
        assert contents == {(e[0], e[3]): data for e, data in zip(expected, [modified, ours['left'], theirs['right'], b'base\n', b'ours\n', b'theirs\n'])}


def test_F13_T04(config_sdk, tmp_path):
    for favor in (None, 0, 1, 2, 3):
        ok, data = file_merge(config_sdk, tmp_path, BASE, OURS, THEIRS, favor)
        assert ok == (0 if favor in (None, 0) else 1)
        assert b'header ours\n' in data.splitlines(keepends=True)
        assert b'footer theirs\n' in data.splitlines(keepends=True)
        if favor in (None, 0):
            check_unresolved_content(data, BASE, OURS, THEIRS)
        elif favor in (1, 2):
            center = b'center ours' if favor == 1 else b'center theirs'
            assert data == BASE.replace(b'header base', b'header ours').replace(b'footer base', b'footer theirs').replace(b'center base', center)
        else:
            assert data in {BASE.replace(b'header base', b'header ours').replace(b'footer base', b'footer theirs').replace(b'center base\n', alternatives) for alternatives in (b'center ours\ncenter theirs\n', b'center theirs\ncenter ours\n')}


    # File policies must also reach merges that return an index, including their
    # resolved blob bytes. Standalone file-policy checks cannot establish this.
    for kind in ('trees', 'commits'):
        root = tmp_path / kind
        repo, ids = merge_history(root, {'f': BASE}, {'f': OURS}, {'f': THEIRS})
        for favor in (1, 2, 3):
            body = MERGE_OPEN + 'git_index *idx=NULL;git_commit *c[3]={0};git_tree *t[3]={0};git_merge_options opts=GIT_MERGE_OPTIONS_INIT;'
            for i, oid in enumerate(ids):
                body += f'OID("{oid}");REQUIRE("commit{i}",git_commit_lookup(&c[{i}],repo,&oid));REQUIRE("tree{i}",git_commit_tree(&t[{i}],c[{i}]));'
            body += f'opts.file_favor={favor};'
            call = 'git_merge_trees(&idx,repo,t[0],t[1],t[2],&opts)' if kind == 'trees' else 'git_merge_commits(&idx,repo,c[1],c[2],&opts)'
            rows = merge_probe(config_sdk, root, body + f'REQUIRE("merge",{call});merge_index_content(repo,idx);git_index_free(idx);for(int i=0;i<3;i++){{git_tree_free(t[i]);git_commit_free(c[i]);}}')
            check_config(rows, failures={'result': (-31, None)})
            merged = BASE.replace(b'header base', b'header ours').replace(b'footer base', b'footer theirs')
            centers = [b'center ours\n'] if favor == 1 else [b'center theirs\n'] if favor == 2 else [b'center ours\ncenter theirs\n', b'center theirs\ncenter ours\n']
            allowed = {merged.replace(b'center base\n', center) for center in centers}
            files = rows['contents']['files']
            assert len(files) == 1 and files[0][:2] == ['f', 0], files
            content = binary_value(files[0][2])
            assert content in allowed
            check_index(rows, 'result', [index_expected('f', content)])


def test_F13_T05(config_sdk, tmp_path):
    for conflict in (False, True):
        root = tmp_path / str(conflict)
        base = {'f': b'base\n', 'g': b'g\n'}
        repo, ids = merge_history(root, base, base | {'f': b'ours\n'}, base | ({'f': b'theirs\n'} if conflict else {'g': b'changed\n'}))
        body = MERGE_OPEN + 'git_commit *o=NULL,*t=NULL;git_index *idx=NULL;git_merge_options opts=GIT_MERGE_OPTIONS_INIT;opts.flags|=GIT_MERGE_FAIL_ON_CONFLICT;'
        for name, oid in zip(('o', 't'), ids[1:]):
            body += f'OID("{oid}");REQUIRE("{name}",git_commit_lookup(&{name},repo,&oid));'
        body += r'CALL("merge",git_merge_commits(&idx,repo,o,t,&opts));if(idx)merge_index_content(repo,idx);merge_success("index_returned");printf(",\"value\":%d}",idx!=NULL);git_index_free(idx);git_commit_free(o);git_commit_free(t);'
        rows = merge_probe(config_sdk, root, body)
        check_config(rows, failures={'merge': (-24, 22)} if conflict else {'result': (-31, None)})
        assert rows['index_returned']['value'] == (0 if conflict else 1)
        if not conflict:
            check_index(rows, 'result', [index_expected('f', b'ours\n'), index_expected('g', b'changed\n')])


def test_F13_T06(config_sdk, tmp_path):
    for conflict in (False, True):
        root = tmp_path / str(conflict)
        base = {'f': b'base\n', 'g': b'g\n'}
        repo, (a, o, t) = merge_history(root, base, base | {'f': b'ours\n'}, base | ({'f': b'theirs\n'} if conflict else {'g': b'changed\n'}))
        rows = merge_probe(config_sdk, root, repository_merge([t], 'CALL("cleanup",git_repository_state_cleanup(repo));merge_state("clean",repo);'))
        check_config(rows, failures={'after_index': (-31, None)})
        assert rows['after_head']['target'] == o
        assert rows['state']['value'] == 1
        assert rows['clean']['value'] == 0
        files = checkout_files(repo)
        if conflict:
            check_index(rows, 'after_index', [index_expected('g', b'g\n')] + [index_expected('f', data, stage=i) for i, data in enumerate((b'base\n', b'ours\n', b'theirs\n'), 1)])
            for line in (b'ours\n', b'theirs\n'):
                assert line in files['f'][1].splitlines(keepends=True)
        else:
            check_index(rows, 'after_index', [index_expected('f', b'ours\n'), index_expected('g', b'changed\n')])
            assert files == {'f': ('file', b'ours\n', False), 'g': ('file', b'changed\n', False)}


def test_F13_T07(config_sdk, tmp_path):
    base = {'a': b'a\n', 'b': b'b\n', 'c': b'c\n'}
    for multiple in (False, True):
        root = tmp_path / str(multiple)
        repo, ids = merge_history(root, base, base | {'a': b'ours\n'}, base | {'b': b'incoming\n'}, base | {'c': b'extra\n'})
        incoming = ids[2:] if multiple else ids[2:3]
        suffix = STAGE_OPTIONS + 'staged_value("complete",repo,"merge completed",&opts);repository_snapshot("completed",repo);git_signature_free(a);git_signature_free(c);'
        rows = merge_probe(config_sdk, root, repository_merge(incoming, suffix))
        check_config(rows, failures={'after_index': (-31, None), 'completed_index': (-31, None)})
        assert rows['after_head']['target'] == ids[1]
        assert rows['commit']['parents'] == [ids[1], *incoming]
        assert rows['completed_head']['target'] == rows['commit']['oid']
        expected = base | {'a': b'ours\n', 'b': b'incoming\n'} | ({'c': b'extra\n'} if multiple else {})
        check_index(rows, 'completed_index', [index_expected(p, data) for p, data in expected.items()])


def test_F13_T08(config_sdk, tmp_path):
    base = {'f': b'base\n', 'keep': b'keep\n'}
    target = base | {'f': b'incoming\n', 'new': b'added\n'}
    for scenario in ('clean', 'staged_different', 'working', 'untracked', 'staged_same', 'unaffected'):
        root = tmp_path / scenario
        repo, (a, o, t) = merge_history(root, base, base, target)
        if scenario.startswith('staged'):
            policy_files(repo, {'f': b'incoming\n' if scenario == 'staged_same' else b'local\n'})
            object_git(root, repo, 'add', 'f')
        elif scenario == 'working':
            policy_files(repo, {'f': b'local\n'})
        elif scenario == 'untracked':
            policy_files(repo, {'new': b'precious\n'})
        elif scenario == 'unaffected':
            policy_files(repo, {'keep': b'local keep\n'})
        before = checkout_files(repo)
        rows = merge_probe(config_sdk, root, repository_merge([t]))
        refused = scenario in ('staged_different', 'working', 'untracked')
        check_config(rows, failures={'after_index': (-31, None)} | ({'merge': (-13, 22)} if refused else {}))
        assert rows['after_head']['target'] == o
        if refused:
            assert checkout_files(repo) == before
            expected = base | ({'f': b'local\n'} if scenario == 'staged_different' else {})
        else:
            expected = target
            files = checkout_files(repo)
            for p in ('f', 'new'):
                assert files[p] == ('file', target[p], False)
            assert files['keep'] == ('file', b'local keep\n' if scenario == 'unaffected' else b'keep\n', False)
        check_index(rows, 'after_index', [index_expected(p, data) for p, data in expected.items()])
