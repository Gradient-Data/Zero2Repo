# feature: F15
"""Acceptance of saved local state, restoration and preservation on refusal."""
from F01_helpers import config_sdk
from F02_helpers import fixture_repository
from F03_helpers import policy_files
from F04_helpers import object_git
from F12_helpers import checkout_files
from F15_helpers import (stash_probe, stash_check, stash_fixture, stash_save_call,
                         stash_restore_call, stash_clean, stash_assert_state,
                         stash_index_snapshot)


def test_F15_T01(config_sdk, tmp_path):
    for name, flags, selected in (
        ('default', '0', ()),
        ('untracked', 'GIT_STASH_INCLUDE_UNTRACKED', ('loose',)),
        ('all', 'GIT_STASH_INCLUDE_UNTRACKED|GIT_STASH_INCLUDE_IGNORED', ('loose', 'cache.ignored')),
    ):
        root = tmp_path / name
        repo, base, staged, work, extras = stash_fixture(root)
        rows = stash_probe(config_sdk, root, stash_save_call(flags, options=name == 'all'))
        stash_check(rows)
        stash_assert_state(config_sdk, root, repo, base,
                           base | {p: b for p, b in extras.items() if p not in selected})
        stash_clean(root, repo)
        rows = stash_probe(config_sdk, root, stash_restore_call(reinstate=True))
        stash_check(rows)
        stash_assert_state(config_sdk, root, repo, staged, work | {p: extras[p] for p in selected})


def test_F15_T02(config_sdk, tmp_path):
    for name, flags, keep_all in (
        ('index', 'GIT_STASH_KEEP_INDEX|GIT_STASH_INCLUDE_UNTRACKED|GIT_STASH_INCLUDE_IGNORED', False),
        ('all', 'GIT_STASH_KEEP_ALL|GIT_STASH_KEEP_INDEX|GIT_STASH_INCLUDE_UNTRACKED|GIT_STASH_INCLUDE_IGNORED', True),
    ):
        root = tmp_path / name
        repo, base, staged, work, extras = stash_fixture(root)
        rows = stash_probe(config_sdk, root, stash_save_call(flags, options=True))
        stash_check(rows)
        stash_assert_state(config_sdk, root, repo, staged, work | extras if keep_all else staged)
        stash_clean(root, repo)
        rows = stash_probe(config_sdk, root, stash_restore_call(reinstate=True))
        stash_check(rows)
        stash_assert_state(config_sdk, root, repo, staged, work | extras)


def test_F15_T03(config_sdk, tmp_path):
    root = tmp_path / 'list'
    repo, base, staged, work, extras = stash_fixture(root)
    saved = []
    for n in range(3):
        policy_files(repo, {'work': f'change {n}\n'.encode()})
        rows = stash_probe(config_sdk, root, stash_save_call(label='save', message=f'marker-{n}'))
        stash_check(rows)
        saved.insert(0, rows['save']['oid'])
    rows = stash_probe(config_sdk, root, 'stash_list("before",repo);CALL("drop",git_stash_drop(repo,1));stash_list("after",repo);' +
                       stash_save_call(label='empty') +
                       'CALL("missing_drop",git_stash_drop(repo,9));' +
                       stash_restore_call(index=9, label='missing_apply') +
                       stash_restore_call(pop=True, index=9, label='missing_pop'))
    stash_check(rows, {p: (-3, None) for p in ('empty', 'missing_drop', 'missing_apply', 'missing_pop')})
    for label, ids, markers in [('before', saved, [2, 1, 0]), ('after', [saved[0], saved[2]], [2, 0])]:
        assert [e[0] for e in rows[label]['items']] == list(range(len(ids)))
        assert [e[2] for e in rows[label]['items']] == ids
        for entry, marker in zip(rows[label]['items'], markers):
            assert f'marker-{marker}' in entry[1]
    # Restoring an older surviving entry must use its content and staged state.
    stash_clean(root, repo)
    rows = stash_probe(config_sdk, root, stash_restore_call(index=1, reinstate=True) + 'stash_list("remaining",repo);')
    stash_check(rows)
    assert [e[2] for e in rows['remaining']['items']] == [saved[0], saved[2]]
    stash_assert_state(config_sdk, root, repo, staged, work | {'work': b'change 0\n'})
    # Default selection ignores remaining untracked and ignored content.
    for name, bare, code in [('unborn', False, -9), ('bare', True, -8)]:
        root = tmp_path / name
        root.mkdir()
        fixture_repository(root, bare=bare)
        rows = stash_probe(config_sdk, root, stash_save_call())
        stash_check(rows, {'save': (code, None)})


def test_F15_T04(config_sdk, tmp_path):
    for reinstate in (False, True):
        root = tmp_path / str(reinstate)
        repo, base, staged, work, extras = stash_fixture(root)
        # Use existing tracked paths to keep the optional-index comparison
        # independent of the unstated staging policy for newly added files.
        object_git(root, repo, 'reset', 'HEAD', '--', 'added')
        (repo / 'added').unlink()
        staged.pop('added')
        work.pop('added')
        rows = stash_probe(config_sdk, root, stash_save_call('GIT_STASH_INCLUDE_UNTRACKED'))
        stash_check(rows)
        identity = rows['save']['oid']
        stash_clean(root, repo)
        rows = stash_probe(config_sdk, root, stash_restore_call(reinstate=reinstate) + 'stash_list("list",repo);')
        stash_check(rows)
        assert [e[2] for e in rows['list']['items']] == [identity]
        # Without reinstatement the saved staged changes become working changes.
        stash_assert_state(config_sdk, root, repo, staged if reinstate else base, work | {'loose': extras['loose']})
        stash_clean(root, repo)
        rows = stash_probe(config_sdk, root, stash_restore_call(pop=True, reinstate=reinstate) + 'stash_list("list",repo);')
        stash_check(rows)
        assert rows['list']['items'] == []
        stash_assert_state(config_sdk, root, repo, staged if reinstate else base, work | {'loose': extras['loose']})


def test_F15_T05(config_sdk, tmp_path):
    for pop in (False, True):
        root = tmp_path / str(pop)
        repo, base, staged, work, extras = stash_fixture(root)
        rows = stash_probe(config_sdk, root, stash_save_call('GIT_STASH_INCLUDE_UNTRACKED|GIT_STASH_INCLUDE_IGNORED'))
        stash_check(rows)
        identity = rows['save']['oid']
        stash_clean(root, repo)
        policy_files(repo, {'work': b'incompatible local work\n'})
        before = checkout_files(repo)
        index = stash_index_snapshot(config_sdk, root)
        rows = stash_probe(config_sdk, root, stash_restore_call(pop=pop) + 'stash_list("list",repo);')
        stash_check(rows, {'restore': (-13, None)})
        assert [e[2] for e in rows['list']['items']] == [identity]
        assert stash_index_snapshot(config_sdk, root) == index
        after = checkout_files(repo)
        assert {p: after[p] for p in base} == {p: before[p] for p in base}


def test_F15_T06(config_sdk, tmp_path):
    repo, base, staged, work, extras = stash_fixture(tmp_path)
    rows = stash_probe(config_sdk, tmp_path, stash_save_call('GIT_STASH_INCLUDE_UNTRACKED|GIT_STASH_INCLUDE_IGNORED'))
    stash_check(rows)
    identity = rows['save']['oid']
    stash_clean(tmp_path, repo)
    policy_files(repo, {'staged': b'incompatible staged snapshot\n', 'local': b'local untracked\n'})
    object_git(tmp_path, repo, 'add', 'staged')
    object_git(tmp_path, repo, 'commit', '-m', 'incompatible clean index baseline')
    before = checkout_files(repo)
    index = stash_index_snapshot(config_sdk, tmp_path)
    rows = stash_probe(config_sdk, tmp_path, stash_restore_call(reinstate=True) + 'stash_list("list",repo);')
    stash_check(rows, {'restore': (-13, None)})
    assert checkout_files(repo) == before
    assert stash_index_snapshot(config_sdk, tmp_path) == index
    assert [e[2] for e in rows['list']['items']] == [identity]
