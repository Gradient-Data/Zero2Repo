# feature: F20
"""Acceptance tests for linked working trees through the public C API."""
from pathlib import Path
from _helpers import binary_value
from F01_helpers import config_sdk
from F04_helpers import object_identity
from F10_helpers import index_buffer, check_index
from F20_helpers import (worktree_fixture, worktree_probe, worktree_codes, WT_OPEN, WT_ADD)


def test_F20_T01(config_sdk, tmp_path):
    repo, first, second = worktree_fixture(tmp_path)
    (tmp_path / 'occupied').mkdir()
    (tmp_path / 'occupied/keep').write_bytes(b'preserve')
    rows = worktree_probe(config_sdk, tmp_path, WT_OPEN + '''
REQUIRE("branch",git_branch_lookup(&r,repo,"available",GIT_BRANCH_LOCAL));add.ref=r;
REQUIRE("selected_add",git_worktree_add(&wt,repo,"selected",path("selected"),&add));
wt_value("selected",wt);REQUIRE("selected_open",git_repository_open_from_worktree(&linked,wt));
ref_value("selected_head",linked,"HEAD",1);git_repository_free(linked);linked=NULL;
REQUIRE("new_add",git_worktree_add(&other,repo,"fresh",path("fresh"),NULL));
REQUIRE("new_open",git_repository_open(&linked,path("fresh")));
ref_value("new_head",linked,"HEAD",0);ref_value("new_tip",linked,"HEAD",1);
git_worktree_free(other);other=NULL;
REQUIRE("from_repository",git_worktree_open_from_repository(&other,linked));wt_value("from_repo",other);
git_worktree_free(other);other=NULL;
REQUIRE("lookup",git_worktree_lookup(&other,repo,"selected"));wt_value("looked_up",other);
git_worktree_free(other);other=NULL;
CALL("missing",git_worktree_lookup(&other,repo,"missing"));
CALL("duplicate",git_worktree_add(&other,repo,"selected",path("duplicate"),NULL));
CALL("occupied",git_worktree_add(&other,repo,"occupied",path("occupied"),NULL));
wt_list("list",repo);
''')
    worktree_codes(rows, selected_add=0, selected_open=0, new_add=0, new_open=0,
                   from_repository=0, lookup=0, missing=-3, duplicate=-4, occupied=-4)
    assert set(rows['list']['names']) == {'selected', 'fresh'}
    assert rows['list']['status']['return_code'] == 0
    assert rows['selected_head']['target'] == first
    assert rows['new_tip']['target'] == second
    assert rows['new_head']['target'] == 'refs/heads/fresh'
    for label, name in [('selected', 'selected'), ('looked_up', 'selected'), ('from_repo', 'fresh')]:
        assert rows[label]['name'] == name
        assert Path(rows[label]['path']).resolve() == tmp_path / name
    assert (tmp_path / 'selected/content').read_bytes() == b'independent fixture content\n'
    assert (tmp_path / 'fresh/content').read_bytes() == b'selected branch payload\n'
    assert (tmp_path / 'occupied/keep').read_bytes() == b'preserve'


def test_F20_T02(config_sdk, tmp_path):
    repo, first, second = worktree_fixture(tmp_path)
    payload = b'linked-only staged bytes\x00\xff'
    rows = worktree_probe(config_sdk, tmp_path, WT_OPEN + WT_ADD + '''
log_value("main_before",repo,"HEAD");log_value("linked_before",linked,"HEAD");
git_index *idx=NULL;REQUIRE("index",git_repository_index(&idx,linked));
''' + index_buffer('stage', 'only-linked', payload) + '''
REQUIRE("write_index",git_index_write(idx));git_index_free(idx);idx=NULL;
REQUIRE("main_index",git_repository_index(&idx,repo));index_observation("main_stage",idx);git_index_free(idx);idx=NULL;
REQUIRE("shared_blob",git_blob_create_from_buffer(&oid,linked,"shared bytes",12));
REQUIRE("main_odb",git_repository_odb(&odb,repo));odb_read_value("shared_content",odb,&oid);
''' + f'''
OID("{second}");REQUIRE("update",git_reference_create(&r,repo,"refs/heads/available",&oid,1,"shared move"));
ref_value("shared_ref",linked,"refs/heads/available",1);
REQUIRE("switch",git_repository_set_head(linked,"refs/heads/spare"));
REQUIRE("linked_index",git_repository_index(&idx,linked));index_observation("retained_stage",idx);git_index_free(idx);
ref_value("main_head",repo,"HEAD",0);ref_value("linked_head",linked,"HEAD",0);
log_value("main_after",repo,"HEAD");log_value("linked_after",linked,"HEAD");
git_checkout_options checkout=GIT_CHECKOUT_OPTIONS_INIT;checkout.checkout_strategy=GIT_CHECKOUT_FORCE;
REQUIRE("checkout_local",git_checkout_head(linked,&checkout));
''')
    worktree_codes(rows, add=0, linked_open=0, write_index=0, update=0, switch=0)
    assert binary_value(rows['shared_content']['data']) == b'shared bytes'
    assert rows['shared_ref']['target'] == second
    assert rows['main_head']['target'] == 'refs/heads/topic'
    assert rows['linked_head']['target'] == 'refs/heads/spare'
    base = ['content', object_identity('blob', b'selected branch payload\n'), 0o100644, 0]
    check_index(rows, 'main_stage', [base], ordered=False)
    check_index(rows, 'retained_stage', [base, ['only-linked', object_identity('blob', payload), 0o100644, 0]], ordered=False)
    for name in ('main_before', 'main_after', 'linked_before', 'linked_after'):
        assert rows[name]['status']['return_code'] == 0
    assert rows['main_after']['entries'] == rows['main_before']['entries']
    assert len(rows['linked_after']['entries']) == len(rows['linked_before']['entries']) + 1
    assert rows['linked_after']['entries'][0][:2] == [second, first]
    assert (repo / 'content').read_bytes() == b'selected branch payload\n'
    assert rows['checkout_local']['status']['return_code'] == 0
    assert (tmp_path / 'linked/content').read_bytes() == b'independent fixture content\n'


def test_F20_T03(config_sdk, tmp_path):
    worktree_fixture(tmp_path)
    rows = worktree_probe(config_sdk, tmp_path, WT_OPEN + WT_ADD + '''
REQUIRE("occupied_ref",git_branch_lookup(&r,repo,"linked",GIT_BRANCH_LOCAL));
status("occupied_query",git_branch_is_checked_out(r));add.ref=r;
CALL("reuse",git_worktree_add(&other,repo,"reuse",path("reuse"),&add));
CALL("main_switch",git_repository_set_head(repo,"refs/heads/linked"));
CALL("linked_switch",git_repository_set_head(linked,"refs/heads/topic"));
ref_value("main_refused_head",repo,"HEAD",0);ref_value("linked_refused_head",linked,"HEAD",0);
CALL("delete_linked",git_branch_delete(r));
REQUIRE("rename",git_branch_move(&s,r,"renamed",0));
ref_value("renamed_head",linked,"HEAD",0);status("renamed_query",git_branch_is_checked_out(s));
git_reference_free(r);r=NULL;
REQUIRE("main_ref",git_branch_lookup(&r,linked,"topic",GIT_BRANCH_LOCAL));CALL("delete_main",git_branch_delete(r));
REQUIRE("free_switch",git_repository_set_head(repo,"refs/heads/available"));
git_reference_free(r);r=NULL;
REQUIRE("free_lookup",git_branch_lookup(&r,repo,"spare",GIT_BRANCH_LOCAL));CALL("free_delete",git_branch_delete(r));
ref_value("main_preserved",repo,"HEAD",0);
''')
    worktree_codes(rows, add=0, occupied_query=1, renamed_query=1, rename=0, free_switch=0, free_delete=0)
    for label in ('reuse', 'main_switch', 'linked_switch', 'delete_linked', 'delete_main'):
        assert rows[label]['status']['return_code'] < 0, rows[label]
        assert rows[label]['status']['error'] is not None
    assert rows['main_refused_head']['target'] == 'refs/heads/topic'
    assert rows['linked_refused_head']['target'] == 'refs/heads/linked'
    assert rows['renamed_head']['target'] == 'refs/heads/renamed'
    assert rows['main_preserved']['target'] == 'refs/heads/available'


def test_F20_T04(config_sdk, tmp_path):
    worktree_fixture(tmp_path)
    rows = worktree_probe(config_sdk, tmp_path, WT_OPEN + WT_ADD + '''
REQUIRE("peer_add",git_worktree_add(&other,repo,"peer",path("peer"),NULL));
wt_locked("initial",wt);REQUIRE("lock",git_worktree_lock(wt,"portable storage offline"));
wt_locked("peer_initial",other);REQUIRE("peer_lock",git_worktree_lock(other,"peer maintenance"));
wt_locked("peer_reason",other);
git_worktree_free(wt);wt=NULL;REQUIRE("reload",git_worktree_lookup(&wt,repo,"linked"));
wt_locked("reason",wt);REQUIRE("unlock",git_worktree_unlock(wt));wt_locked("unlocked",wt);
wt_locked("peer_after_unlock",other);
REQUIRE("anonymous",git_worktree_lock(wt,NULL));wt_locked("no_reason",wt);
REQUIRE("unlock_again",git_worktree_unlock(wt));wt_locked("final",wt);
wt_locked("peer_after_anonymous",other);
REQUIRE("peer_unlock",git_worktree_unlock(other));wt_locked("peer_final",other);
''')
    worktree_codes(rows, add=0, peer_add=0, initial=0, lock=0, peer_initial=0, peer_lock=0, reload=0, unlock=0, unlocked=0, anonymous=0, unlock_again=0, final=0, peer_unlock=0, peer_final=0)
    for label in ('reason', 'no_reason', 'peer_reason', 'peer_after_unlock', 'peer_after_anonymous'):
        assert rows[label]['status']['return_code'] > 0
    assert binary_value(rows['reason']['reason']) == b'portable storage offline'
    assert binary_value(rows['no_reason']['reason']) == b''
    for label in ('peer_reason', 'peer_after_unlock', 'peer_after_anonymous'):
        assert binary_value(rows[label]['reason']) == b'peer maintenance'


def test_F20_T05(config_sdk, tmp_path):
    for remove in (False, True):
        root = tmp_path / str(remove); root.mkdir()
        worktree_fixture(root)
        rows = worktree_probe(config_sdk, root, WT_OPEN + WT_ADD + '''
CALL("valid_eligible",git_worktree_is_prunable(wt,&prune));CALL("valid_refused",git_worktree_prune(wt,&prune));
REQUIRE("lock",git_worktree_lock(wt,"protect"));prune.flags=GIT_WORKTREE_PRUNE_VALID;
CALL("locked_eligible",git_worktree_is_prunable(wt,&prune));CALL("locked_refused",git_worktree_prune(wt,&prune));
prune.flags=GIT_WORKTREE_PRUNE_LOCKED;
CALL("still_valid",git_worktree_is_prunable(wt,&prune));
wt_list("protected",repo);
prune.flags=GIT_WORKTREE_PRUNE_VALID|GIT_WORKTREE_PRUNE_LOCKED;
''' + ('prune.flags|=GIT_WORKTREE_PRUNE_WORKING_TREE;\n' if remove else '') + '''
CALL("eligible",git_worktree_is_prunable(wt,&prune));CALL("prune",git_worktree_prune(wt,&prune));wt_list("after",repo);
''')
        worktree_codes(rows, add=0, valid_eligible=0, locked_eligible=0, still_valid=0, eligible=1, prune=0)
        for label in ('valid_refused', 'locked_refused'):
            assert rows[label]['status']['return_code'] < 0
            assert rows[label]['status']['error'] is not None
        assert rows['protected']['status']['return_code'] == 0
        assert rows['protected']['names'] == ['linked']
        assert rows['after']['status']['return_code'] == 0
        assert rows['after']['names'] == []
        assert (root / 'linked').exists() == (not remove)
        if not remove:
            assert (root / 'linked/content').read_bytes() == b'selected branch payload\n'


def test_F20_T06(config_sdk, tmp_path):
    for side in ('working', 'repository'):
        root = tmp_path / side; root.mkdir()
        worktree_fixture(root)
        damage = ('char oldwork[8192];snprintf(oldwork,sizeof(oldwork),"%s",path("linked"));if(rename(oldwork,path("moved-worktree")))exit(120);' if side == 'working' else
                  'char oldpath[8192];snprintf(oldpath,sizeof(oldpath),"%s",git_repository_path(linked));if(rename(oldpath,path("moved-admin")))exit(120);')
        rows = worktree_probe(config_sdk, root, WT_OPEN + WT_ADD + '''
CALL("valid",git_worktree_validate(wt));
''' + damage + '''
CALL("broken",git_worktree_validate(wt));
''' + ('if(rename(path("moved-admin"),oldpath))exit(120);char oldwork[8192];snprintf(oldwork,sizeof(oldwork),"%s",path("linked"));if(rename(oldwork,path("moved-worktree")))exit(120);' if side == 'repository' else '') + '''
wt_list("before_prune",repo);
CALL("eligible",git_worktree_is_prunable(wt,&prune));
CALL("prune",git_worktree_prune(wt,&prune));wt_list("after",repo);
''')
        worktree_codes(rows, add=0, valid=0)
        assert rows['before_prune']['status']['return_code'] == 0
        assert rows['before_prune']['names'] == ['linked']
        assert rows['broken']['status']['return_code'] < 0
        assert rows['broken']['status']['error'] is not None
        worktree_codes(rows, eligible=1, prune=0)
        assert rows['after']['status']['return_code'] == 0
        assert rows['after']['names'] == []
