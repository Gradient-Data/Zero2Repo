# feature: F14
"""Acceptance of parent-relative replay and persistent/isolated rebases."""
from F01_helpers import config_sdk, check_config
from F03_helpers import policy_files
from F04_helpers import object_git
from F06_helpers import AUTHOR
from F10_helpers import index_expected, check_index
from F12_helpers import checkout_files
from F13_helpers import MERGE_OPEN
from F14_helpers import (replay_fixture, replay_commit, replay_probe, rebase_start,
                         replay_created, REPLAY_FREE)


def _check(rows, failures=None):
    failures = dict(failures or {})
    for label, row in rows.items():
        if 'entries' in row:
            failures[label] = (-31, None)
    check_config(rows, failures=failures)


def _files(rows, label, files):
    check_index(rows, label, [index_expected(p, data) for p, data in files.items()], ordered=False)


def _selected(commit, current):
    return (MERGE_OPEN + 'git_commit *selected=NULL,*current=NULL;git_index *idx=NULL;'
            f'OID("{commit}");REQUIRE("selected",git_commit_lookup(&selected,repo,&oid));'
            f'OID("{current}");REQUIRE("current",git_commit_lookup(&current,repo,&oid));')


def test_F14_T01(config_sdk, tmp_path):
    # Each direction preserves unrelated current content; root replay adds/removes
    # the root delta, rather than replacing the entire current snapshot.
    for kind in ('cherrypick', 'revert'):
        for root_change in (False, True):
            for repository in (False, True):
                root = tmp_path / f'{kind}-{root_change}-{repository}'
                repo, (a, b, c, t), (base, first, second, target) = replay_fixture(root)
                chosen = a if root_change else b
                before = ({'unrelated': b'preserve\n'} if root_change else base | {'unrelated': b'preserve\n'})
                delta = base if root_change else {'f': b'first\n'}
                if kind == 'revert':
                    before |= delta
                    expected = ({'unrelated': b'preserve\n'} if root_change else base | {'unrelated': b'preserve\n'})
                else:
                    expected = before | delta
                current = replay_commit(root, repo, before, [t])
                object_git(root, repo, 'reset', '--hard', current)
                body = _selected(chosen, current)
                if repository:
                    body += f'REQUIRE("apply",git_{kind}(repo,selected,NULL));repository_snapshot("after",repo);merge_state("state",repo);'
                else:
                    body += f'REQUIRE("apply",git_{kind}_commit(&idx,repo,selected,current,0,NULL));index_observation("result",idx);'
                rows = replay_probe(config_sdk, root, body + 'git_index_free(idx);git_commit_free(selected);git_commit_free(current);')
                _check(rows)
                _files(rows, 'after_index' if repository else 'result', expected)
                if repository:
                    assert rows['after_head']['target'] == current
                    assert rows['state']['value'] == (4 if kind == 'cherrypick' else 2)
                    assert checkout_files(repo) == {p: ('file', data, False) for p, data in expected.items()}


def test_F14_T02(config_sdk, tmp_path):
    for kind in ('cherrypick', 'revert'):
        root = tmp_path / kind
        repo, (a, b, c, t), (base, first, second, target) = replay_fixture(root)
        merged = first | {'target': b'onto\n'}
        m = replay_commit(root, repo, merged, [b, t])
        for mainline, parent_files, parent in ((1, first, b), (2, target, t)):
            current_files = (parent_files if kind == 'cherrypick' else merged) | {'extra': b'extra\n'}
            current = replay_commit(root, repo, current_files, [parent if kind == 'cherrypick' else m])
            rows = replay_probe(config_sdk, root, _selected(m, current) + f'REQUIRE("apply",git_{kind}_commit(&idx,repo,selected,current,{mainline},NULL));index_observation("result",idx);git_index_free(idx);git_commit_free(selected);git_commit_free(current);')
            _check(rows)
            _files(rows, 'result', (merged if kind == 'cherrypick' else parent_files) | {'extra': b'extra\n'})
        for chosen, line in ((m, 0), (m, 3), (b, 1)):
            rows = replay_probe(config_sdk, root, _selected(chosen, t) + f'CALL("invalid",git_{kind}_commit(&idx,repo,selected,current,{line},NULL));git_index_free(idx);git_commit_free(selected);git_commit_free(current);')
            _check(rows, {'invalid': (None, None)})


def test_F14_T03(config_sdk, tmp_path):
    for kind in ('cherrypick', 'revert'):
        root = tmp_path / kind
        repo, (a, b, c, t), (base, first, second, target) = replay_fixture(root, conflict=True)
        object_git(root, repo, 'reset', '--hard', t)
        rows = replay_probe(config_sdk, root, _selected(b, t) + f'REQUIRE("apply",git_{kind}(repo,selected,NULL));repository_snapshot("after",repo);merge_state("state",repo);CALL("cleanup",git_repository_state_cleanup(repo));merge_state("clean",repo);repository_snapshot("cleaned",repo);git_commit_free(selected);git_commit_free(current);')
        _check(rows)
        expected = [index_expected('keep', b'keep\n')]
        stages = (b'base\n', b'target\n', b'first\n') if kind == 'cherrypick' else (b'first\n', b'target\n', b'base\n')
        expected += [index_expected('f', data, stage=i) for i, data in enumerate(stages, 1)]
        for label in ('after_index', 'cleaned_index'):
            check_index(rows, label, expected, ordered=False)
        assert rows['after_head']['target'] == rows['cleaned_head']['target'] == t
        assert rows['state']['value'] == (4 if kind == 'cherrypick' else 2)
        assert rows['clean']['value'] == 0


def test_F14_T04(config_sdk, tmp_path):
    for boundary in ('explicit', 'no_target', 'no_upstream', 'merge'):
        root = tmp_path / boundary
        repo, ids, manifests = replay_fixture(root)
        a, b, c, t = ids
        if boundary == 'merge':
            # Merge omitted, but both reachable side commits remain selected.
            tip = replay_commit(root, repo, manifests[2] | {'target': b'onto\n'}, [c, t])
            object_git(root, repo, 'update-ref', 'refs/heads/replay', tip)
            ids = (a, b, tip, t)
        body = rebase_start(ids, memory=True, upstream=boundary != 'no_upstream', onto=boundary != 'no_target')
        body += 'replay_operations(r,"ops");replay_next(r,"next");replay_operations(r,"position");' + REPLAY_FREE
        rows = replay_probe(config_sdk, root, body)
        _check(rows)
        ops = rows['ops']['operations']
        assert {oid for typ, oid in ops} == ({b, c, t} if boundary == 'merge' else {b, c})
        assert all(typ == 0 for typ, oid in ops)
        assert [oid for typ, oid in ops].index(b) < [oid for typ, oid in ops].index(c)
        assert rows['next']['oid'] == ops[0][1]
        assert rows['position']['current'] == 0
        # Test omitted target's actual destination as well as selected operations.
        if boundary != 'merge':
            root2 = tmp_path / (boundary + '-parent')
            repo2, ids2, files2 = replay_fixture(root2)
            rows = replay_probe(config_sdk, root2, rebase_start(ids2, memory=True, upstream=boundary != 'no_upstream', onto=boundary != 'no_target') + 'replay_next(r,"next");replay_save(repo,r,"save",NULL,sig,NULL);' + REPLAY_FREE)
            _check(rows)
            expected = files2[1] if boundary == 'no_target' else files2[1] | {'target': b'onto\n'}
            replay_created(rows['save_value'], root2, repo2, expected, ids2[0] if boundary == 'no_target' else ids2[3], 'first message\n')


def test_F14_T05(config_sdk, tmp_path):
    for dirty in ('staged', 'tracked', 'clean'):
        root = tmp_path / dirty
        repo, ids, manifests = replay_fixture(root, conflict=True)
        if dirty != 'clean':
            policy_files(repo, {'keep': b'local\n'})
            if dirty == 'staged':
                object_git(root, repo, 'add', 'keep')
        before = checkout_files(repo)
        body = rebase_start(ids)
        if dirty == 'clean':
            body += 'replay_next(r,"next");replay_index(repo,r,0,"result");replay_save(repo,r,"save",NULL,sig,NULL);'
        body += 'repository_snapshot("after",repo);' + REPLAY_FREE
        rows = replay_probe(config_sdk, root, body)
        _check(rows, {'init': (None, None)} if dirty != 'clean' else {'save': (-10, None)})
        if dirty != 'clean':
            assert checkout_files(repo) == before
            assert rows['after_head']['target'] == ids[2]
            expected = manifests[2] | ({'keep': b'local\n'} if dirty == 'staged' else {})
            _files(rows, 'after_index', expected)
        else:
            check_index(rows, 'result', [index_expected('keep', b'keep\n')] + [index_expected('f', data, stage=i) for i, data in enumerate((b'base\n', b'target\n', b'first\n'), 1)], ordered=False)


def test_F14_T06(config_sdk, tmp_path):
    for scenario in ('normal', 'resolved', 'already'):
        root = tmp_path / scenario
        repo, ids, manifests = replay_fixture(root, conflict=scenario == 'resolved', applied=scenario == 'already')
        body = rebase_start(ids) + 'replay_next(r,"first");'
        if scenario == 'resolved':
            body += 'replay_edit(repo,r,0,"f","resolved\\n",9);'
        body += 'replay_save(repo,r,"save1",NULL,sig,NULL);replay_next(r,"second");replay_save(repo,r,"save2",author,sig,"replacement\\n");replay_next(r,"end");' + REPLAY_FREE
        rows = replay_probe(config_sdk, root, body)
        _check(rows, {'end': (-31, None)} | ({'save1': (-18, None)} if scenario == 'already' else {}))
        expected = manifests[3] | {'f': b'resolved\n' if scenario == 'resolved' else b'first\n'}
        parent = ids[3]
        if scenario != 'already':
            parent = replay_created(rows['save1_value'], root, repo, expected, parent, 'first message\n')
        replay_created(rows['save2_value'], root, repo, expected | {'new': b'second\n'}, parent, 'replacement\n', AUTHOR)
        assert rows['first']['oid'] == ids[1]
        assert rows['second']['oid'] == ids[2]


def test_F14_T07(config_sdk, tmp_path):
    for finish in (False, True):
        root = tmp_path / str(finish)
        repo, ids, manifests = replay_fixture(root)
        before = checkout_files(repo)
        body = rebase_start(ids) + 'replay_next(r,"first");replay_save(repo,r,"save1",NULL,sig,NULL);git_rebase_free(r);r=NULL;'
        # Close/reopen both the rebase and repository to require persisted progress.
        body += 'git_repository_free(repo);repo=NULL;REQUIRE("reopen_repo",git_repository_open(&repo,path("repo")));REQUIRE("reopen",git_rebase_open(&r,repo,NULL));replay_operations(r,"resumed");merge_state("active_state",repo);replay_next(r,"second");replay_save(repo,r,"save2",NULL,sig,NULL);replay_next(r,"end");'
        body += ('CALL("finish",git_rebase_finish(r,sig));' if finish else 'CALL("abort",git_rebase_abort(r));')
        body += 'repository_snapshot("after",repo);ref_value("branch_after",repo,"refs/heads/replay",1);ref_value("head_association",repo,"HEAD",0);merge_state("state",repo);' + REPLAY_FREE
        rows = replay_probe(config_sdk, root, body)
        _check(rows, {'end': (-31, None)})
        expected = manifests[1] | {'target': b'onto\n'}
        first = replay_created(rows['save1_value'], root, repo, expected, ids[3], 'first message\n')
        second = replay_created(rows['save2_value'], root, repo, expected | {'new': b'second\n'}, first, 'second message\n')
        assert rows['head_association']['type'] == 2
        assert rows['head_association']['target'] == 'refs/heads/replay'
        assert rows['active_state']['value'] == 9
        assert rows['resumed']['current'] == 0
        assert rows['second']['oid'] == ids[2]
        assert rows['state']['value'] == 0
        final_files = expected | {'new': b'second\n'} if finish else manifests[2]
        _files(rows, 'after_index', final_files)
        assert rows['after_head']['target'] == rows['branch_after']['target'] == (second if finish else ids[2])
        assert checkout_files(repo) == ({p: ('file', data, False) for p, data in final_files.items()} if finish else before)


def test_F14_T08(config_sdk, tmp_path):
    repo, ids, manifests = replay_fixture(tmp_path, conflict=True)
    policy_files(repo, {'keep': b'local staged\n'})
    object_git(tmp_path, repo, 'add', 'keep')
    policy_files(repo, {'keep': b'local work\n'})
    before = checkout_files(repo)
    body = rebase_start(ids, memory=True) + 'repository_snapshot("before",repo);ref_value("before_association",repo,"HEAD",0);merge_state("before_state",repo);replay_next(r,"first");replay_index(repo,r,1,"conflicted");replay_edit(repo,r,1,"f","isolated resolution\\n",20);replay_save(repo,r,"save1",NULL,sig,NULL);replay_next(r,"second");replay_save(repo,r,"save2",NULL,sig,NULL);replay_next(r,"end");CALL("finish",git_rebase_finish(r,sig));repository_snapshot("after",repo);ref_value("after_association",repo,"HEAD",0);merge_state("after_state",repo);' + REPLAY_FREE
    rows = replay_probe(config_sdk, tmp_path, body)
    _check(rows, {'end': (-31, None)})
    check_index(rows, 'conflicted', [index_expected('keep', b'keep\n')] + [index_expected('f', data, stage=i) for i, data in enumerate((b'base\n', b'target\n', b'first\n'), 1)], ordered=False)
    expected = manifests[3] | {'f': b'isolated resolution\n'}
    first = replay_created(rows['save1_value'], tmp_path, repo, expected, ids[3], 'first message\n')
    replay_created(rows['save2_value'], tmp_path, repo, expected | {'new': b'second\n'}, first, 'second message\n')
    for label in ('before', 'after'):
        assert rows[label + '_association']['type'] == 2
        assert rows[label + '_association']['target'] == 'refs/heads/replay'
        assert rows[label + '_head']['target'] == ids[2]
        _files(rows, label + '_index', manifests[2] | {'keep': b'local staged\n'})
        assert rows[label + '_state']['value'] == 0
    assert checkout_files(repo) == before
