# feature: F07
"""Reference, branch, HEAD, reflog and exclusive edit-session acceptance."""
import json
from F01_helpers import config_sdk, check_config
from F02_helpers import fixture_repository
from F04_helpers import object_git, seed_object
from F06_helpers import commit_graph, commit_setup, commit_cleanup, seed_commit
from F07_helpers import (reference_probe, reference_setup, reference_targets,
                         REFERENCE_OPEN, REFERENCE_REOPEN)


def test_F07_T01(config_sdk, tmp_path):
    repo, _, ids = commit_graph(tmp_path)
    object_git(tmp_path, repo, 'update-ref', 'refs/heads/packed', ids[0])
    object_git(tmp_path, repo, 'pack-refs', '--all', '--prune')
    body = reference_setup(ids)
    body += f'MAKE("create_loose","refs/heads/loose","{ids[1]}",0);\n'
    body += 'SYM("alias","refs/aliases/one","refs/heads/loose",0);SYM("chain","refs/aliases/two","refs/aliases/one",0);SYM("dangling","refs/aliases/missing","refs/heads/absent",0);\n'
    body += REFERENCE_REOPEN
    for label, name, resolve in [('packed','refs/heads/packed',0),('loose','refs/heads/loose',0),('symbolic','refs/aliases/two',0),('resolved','refs/aliases/two',1),('missing','refs/aliases/missing',1),('absent','refs/heads/absent',0)]:
        body += f'ref_value("{label}",repo,"{name}",{resolve});\n'
    body += 'ref_list("all",repo,0);'
    rows = reference_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'missing':(-3,None),'absent':(-3,None),'all':(-31,None)})
    reference_targets(rows, dict(packed=ids[0],loose=ids[1],symbolic='refs/aliases/one',resolved=ids[1]))
    assert [rows[k]['type'] for k in ['packed','loose','symbolic','resolved']] == [1,1,2,1]
    assert rows['resolved']['name'] == 'refs/heads/loose'
    assert {r[0] for r in rows['all']['entries']} == {'refs/heads/packed','refs/heads/loose','refs/aliases/one','refs/aliases/two','refs/aliases/missing'}


def test_F07_T02(config_sdk, tmp_path):
    _, _, ids = commit_graph(tmp_path)
    good = ['refs/heads/release-7','refs/tags/v2.4','refs/team/feature_x','CUSTOM_HEAD','ABC','A_B_C']
    bad = ['refs/heads/a..b','refs/heads/a@{b','refs/heads/x.lock','refs/heads/.hidden','refs/heads/a b','refs/heads/a?b','refs/heads/a*b','refs/heads/a\tb','refs/heads/a[b','refs/heads/a\\b','refs/heads/a~b','refs/heads/a^b','refs/heads/a:b','refs/heads/end.','lowercase','_START','END_','A1B']
    body = reference_setup(ids)
    for i, name in enumerate(good + bad):
        body += f'CALL("name{i}",git_reference_create(&r,repo,{json.dumps(name)},&ids[0],0,"name"));DROP_REF();\n'
        if i < len(good):
            body += f'ref_value("read{i}",repo,{json.dumps(name)},0);\n'
    rows = reference_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={f'name{i}':(-12,None) for i in range(len(good),len(good+bad))})
    reference_targets(rows, {f'read{i}':ids[0] for i in range(len(good))})


def test_F07_T03(config_sdk, tmp_path):
    _, _, ids = commit_graph(tmp_path)
    body = reference_setup(ids) + f'MAKE("create","refs/heads/a","{ids[0]}",0);MAKE("dest","refs/heads/b","{ids[1]}",0);\n'
    body += r'''
 CALL("collision",git_reference_create(&r,repo,"refs/heads/a",&ids[2],0,"collision"));DROP_REF();
 ref_value("preserved",repo,"refs/heads/a",0);
 REQUIRE("load_stale",git_reference_lookup(&s,repo,"refs/heads/a"));
 REQUIRE("replace",git_reference_create(&r,repo,"refs/heads/a",&ids[1],1,"replace"));DROP_REF();
 CALL("stale_update",git_reference_set_target(&r,s,&ids[2],"stale"));DROP_REF();
 CALL("stale_delete",git_reference_delete(s));git_reference_free(s);s=NULL;
 CALL("bad_expected",git_reference_create_matching(&r,repo,"refs/heads/a",&ids[2],1,&ids[0],"guard"));DROP_REF();
 REQUIRE("expected",git_reference_create_matching(&r,repo,"refs/heads/a",&ids[2],1,&ids[1],"guard"));DROP_REF();
 REQUIRE("lookup",git_reference_lookup(&s,repo,"refs/heads/a"));
 CALL("rename_collision",git_reference_rename(&r,s,"refs/heads/b",0,"rename"));DROP_REF();
 REQUIRE("rename_replace",git_reference_rename(&r,s,"refs/heads/b",1,"rename"));DROP_REF();git_reference_free(s);s=NULL;
 SYM("sym_create","refs/aliases/current","refs/heads/b",0);
 CALL("sym_stale",git_reference_symbolic_create_matching(&r,repo,"refs/aliases/current","refs/heads/other",1,"refs/heads/old","guard"));DROP_REF();
 REQUIRE("sym_match",git_reference_symbolic_create_matching(&r,repo,"refs/aliases/current","refs/heads/new",1,"refs/heads/b","guard"));DROP_REF();
 ''' + REFERENCE_REOPEN + r'''
 ref_value("renamed",repo,"refs/heads/b",0);ref_value("old_name",repo,"refs/heads/a",0);ref_value("sym_target",repo,"refs/aliases/current",0);
 REQUIRE("delete_lookup",git_reference_lookup(&r,repo,"refs/heads/b"));REQUIRE("delete",git_reference_delete(r));DROP_REF();
 ref_value("deleted",repo,"refs/heads/b",0);
 '''
    rows = reference_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={**{k:(-4,None) for k in ['collision','rename_collision']},**{k:(-15,None) for k in ['stale_update','stale_delete','bad_expected','sym_stale']},'old_name':(-3,None),'deleted':(-3,None)})
    reference_targets(rows, dict(preserved=ids[0],renamed=ids[2],sym_target='refs/heads/new'))


def test_F07_T04(config_sdk, tmp_path):
    repo, _, ids = commit_graph(tmp_path)
    # Remote-tracking branches are ordinary references; a remote config provides
    # the public branch API's mapping from its short upstream name.
    object_git(tmp_path, repo, 'config','remote.origin.url','https://example.invalid/repo')
    object_git(tmp_path, repo, 'config','remote.origin.fetch','+refs/heads/*:refs/remotes/origin/*')
    body = reference_setup(ids) + r'''
 git_commit *tip=NULL;REQUIRE("commit",git_commit_lookup(&tip,repo,&ids[1]));
 REQUIRE("branch_create",git_branch_create(&r,repo,"work",tip,0));DROP_REF();
 REQUIRE("other_branch",git_branch_create(&r,repo,"base",tip,0));DROP_REF();
 REQUIRE("tracking",git_reference_create(&r,repo,"refs/remotes/origin/main",&ids[2],0,"tracking"));DROP_REF();
 REQUIRE("head",git_repository_set_head(repo,"refs/heads/work"));
 REQUIRE("branch_lookup",git_branch_lookup(&r,repo,"work",GIT_BRANCH_LOCAL));
 CALL("current_delete",git_branch_delete(r));upstream_value("no_upstream",r);
 CALL("missing_upstream",git_branch_set_upstream(r,"absent"));
 REQUIRE("local_upstream",git_branch_set_upstream(r,"base"));upstream_value("local",r);
 REQUIRE("remote_upstream",git_branch_set_upstream(r,"origin/main"));upstream_value("remote",r);
 REQUIRE("clear",git_branch_set_upstream(r,NULL));upstream_value("cleared",r);DROP_REF();
 REQUIRE("switch",git_repository_set_head(repo,"refs/heads/base"));
 REQUIRE("move_lookup",git_branch_lookup(&r,repo,"work",GIT_BRANCH_LOCAL));
 REQUIRE("move",git_branch_move(&s,r,"renamed",0));DROP_REF();git_reference_free(s);s=NULL;
 git_commit_free(tip);
 ''' + REFERENCE_REOPEN + r'''
 ref_list("branches",repo,1);ref_value("renamed",repo,"refs/heads/renamed",0);
 REQUIRE("remove_lookup",git_branch_lookup(&r,repo,"renamed",GIT_BRANCH_LOCAL));REQUIRE("remove",git_branch_delete(r));DROP_REF();
 ref_value("gone",repo,"refs/heads/renamed",0);
 '''
    rows = reference_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'current_delete':(None,None),'no_upstream':(-3,None),'missing_upstream':(-3,None),'cleared':(-3,None),'branches':(-31,None),'gone':(-3,None)})
    assert rows['local']['name'] == 'refs/heads/base'
    assert rows['remote']['name'] == 'refs/remotes/origin/main'
    reference_targets(rows, dict(local=ids[1],remote=ids[2],renamed=ids[1]))
    assert {tuple(e) for e in rows['branches']['entries']} == {('refs/heads/base',1),('refs/heads/renamed',1),('refs/remotes/origin/main',2)}


def test_F07_T05(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path, bare=False)
    # Seed distinct tracked snapshots so an accidental checkout is observable.
    from F05_helpers import snapshot_tree
    first = seed_object(tmp_path, repo, 'blob', b'first tracked snapshot\n')
    second = seed_object(tmp_path, repo, 'blob', b'second tracked snapshot\n')
    tree = snapshot_tree(tmp_path, repo, [('tracked', first, 0o100644)])
    other_tree = snapshot_tree(tmp_path, repo, [('tracked', second, 0o100644)])
    a = seed_commit(tmp_path, repo, tree)
    b = seed_commit(tmp_path, repo, other_tree, [a], b'next\n')
    object_git(tmp_path, repo, 'read-tree', a)
    (repo / 'tracked').write_bytes(b'first tracked snapshot\n')
    content = b'local unstaged content\x00retained\n'
    (repo / 'local').write_bytes(content)
    body = reference_setup([a,b]) + r'''
 head_value("unborn",repo);ref_value("unborn_head",repo,"HEAD",0);
 REQUIRE("branch_a",git_reference_create(&r,repo,"refs/heads/a",&ids[0],0,"create"));DROP_REF();
 REQUIRE("branch_b",git_reference_create(&r,repo,"refs/heads/b",&ids[1],0,"create"));DROP_REF();
 REQUIRE("attach",git_repository_set_head(repo,"refs/heads/a"));head_value("attached",repo);ref_value("attached_id",repo,"HEAD",1);
 REQUIRE("attach_b",git_repository_set_head(repo,"refs/heads/b"));ref_value("switched",repo,"HEAD",1);
 '''
    rows = reference_probe(config_sdk, tmp_path, body)
    check_config(rows)
    assert (repo / 'tracked').read_bytes() == b'first tracked snapshot\n'
    detach_body = reference_setup([a,b]) + '''
 REQUIRE("detach",git_repository_set_head_detached(repo,&ids[1]));head_value("detached",repo);ref_value("detached_id",repo,"HEAD",0);
 '''
    detached = reference_probe(config_sdk, tmp_path, detach_body)
    check_config(detached)
    assert (repo / 'tracked').read_bytes() == b'first tracked snapshot\n'
    unborn_body = reference_setup([a,b]) + 'REQUIRE("unborn_select",git_repository_set_head(repo,"refs/heads/future"));' + REFERENCE_REOPEN + 'head_value("future",repo);ref_value("future_name",repo,"HEAD",0);ref_value("future_id",repo,"HEAD",1);'
    future = reference_probe(config_sdk, tmp_path, unborn_body)
    check_config(future, failures={'future_id':(-3,None)})
    rows.update(detached); rows.update(future)
    for label, pair in [('unborn',(1,0)),('attached',(0,0)),('detached',(0,1)),('future',(1,0))]:
        assert (rows[label]['unborn'],rows[label]['detached']) == pair
    reference_targets(rows, dict(unborn_head='refs/heads/topic',attached_id=a,switched=b,detached_id=b,future_name='refs/heads/future'))
    assert (repo / 'tracked').read_bytes() == b'first tracked snapshot\n'
    assert (repo / 'local').read_bytes() == content
    assert {p.name for p in repo.iterdir()} == {'.git','local','tracked'}


def test_F07_T06(config_sdk, tmp_path):
    _, tree, ids = commit_graph(tmp_path)
    body = commit_setup(tree, [ids[0],ids[2]]) + 'git_reference *r=NULL,*s=NULL;git_oid saved;\n'
    body += r'''
 REQUIRE("initial",git_commit_create(&oid,repo,"refs/heads/advance",author,committer,NULL,"initial",tree,0,NULL));
 REQUIRE("initial_lookup",git_commit_lookup(&created,repo,&oid));commit_value("initial_value",created);ref_value("initial_ref",repo,"refs/heads/advance",0);git_commit_free(created);created=NULL;
 ''' + f'MAKE("second_tip","refs/heads/advance","{ids[2]}",1);\n' + r'''
 CALL("second_parent_tip",git_commit_create(&oid,repo,"refs/heads/advance",author,committer,NULL,"wrong first parent",tree,2,(const git_commit **)parents));
 ref_value("second_preserved",repo,"refs/heads/advance",0);
 ''' + f'MAKE("reset","refs/heads/advance","{ids[0]}",1);\n' + r'''
 REQUIRE("advance",git_commit_create(&oid,repo,"refs/heads/advance",author,committer,NULL,"extended",tree,2,(const git_commit **)parents));saved=oid;
 REQUIRE("lookup_created",git_commit_lookup(&created,repo,&oid));commit_value("extended",created);
 CALL("changed_tip",git_commit_create(&oid,repo,"refs/heads/advance",author,committer,NULL,"stale",tree,1,(const git_commit **)parents));
 ref_value("after_stale",repo,"refs/heads/advance",0);
 REQUIRE("amend",git_commit_amend(&oid,created,"refs/heads/advance",NULL,NULL,NULL,"amended",NULL));saved=oid;ref_value("amended_ref",repo,"refs/heads/advance",0);
 git_commit_free(created);created=NULL;REQUIRE("amended_lookup",git_commit_lookup(&created,repo,&saved));commit_value("amended",created);
 ''' + f'MAKE("move_tip","refs/heads/advance","{ids[1]}",1);\n' + r'''
 CALL("amend_changed",git_commit_amend(&oid,created,"refs/heads/advance",NULL,NULL,NULL,"stale amend",NULL));
 git_commit_free(created);created=NULL;
 ''' + REFERENCE_REOPEN + 'ref_value("final",repo,"refs/heads/advance",0);' + commit_cleanup(2)
    rows = reference_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'changed_tip':(-15,None),'second_parent_tip':(-15,None),'amend_changed':(None,None)})
    assert rows['initial_value']['parents'] == []
    assert rows['extended']['parents'] == [ids[0],ids[2]]
    assert rows['amended']['parents'] == [ids[0],ids[2]]
    assert rows['amended']['raw'] == 'amended'
    reference_targets(rows, dict(initial_ref=rows['initial_value']['oid'],second_preserved=ids[2],after_stale=rows['extended']['oid'],amended_ref=rows['amended']['oid'],final=ids[1]))
    assert rows['amended']['tree'] == tree


def test_F07_T07(config_sdk, tmp_path):
    repo, _, ids = commit_graph(tmp_path)
    object_git(tmp_path, repo, "config", "core.logallrefupdates", "true")
    object_git(tmp_path, repo, "config", "user.name", "Fixture Actor")
    object_git(tmp_path, repo, "config", "user.email", "actor@example.invalid")
    body = reference_setup(ids) + r'''
 git_reflog *log=NULL;git_signature *actor=NULL;
 REQUIRE("actor",git_signature_new(&actor,"History Actor","history@example.invalid",1700087654,120));
 REQUIRE("create",git_reference_create(&r,repo,"refs/history/audit",&ids[0],0,"initial"));DROP_REF();
 CALL("disabled",git_reference_has_log(repo,"refs/history/audit"));
 REQUIRE("enable",git_reference_ensure_log(repo,"refs/history/audit"));
 CALL("enabled",git_reference_has_log(repo,"refs/history/audit"));
 REQUIRE("update1",git_reference_create(&r,repo,"refs/history/audit",&ids[1],1,"first transition"));DROP_REF();
 REQUIRE("update2",git_reference_create(&r,repo,"refs/history/audit",&ids[2],1,"second transition"));DROP_REF();
 ''' + REFERENCE_REOPEN + r'''
 log_value("automatic",repo,"refs/history/audit");
 REQUIRE("read",git_reflog_read(&log,repo,"refs/history/audit"));
 REQUIRE("append",git_reflog_append(log,&ids[3],actor,"manual history"));
 REQUIRE("write",git_reflog_write(log));git_reflog_free(log);log=NULL;
 ''' + REFERENCE_REOPEN.replace('"reopen"','"reopen_log"') + r'''
 log_value("persisted",repo,"refs/history/audit");
 REQUIRE("reread",git_reflog_read(&log,repo,"refs/history/audit"));
 REQUIRE("drop",git_reflog_drop(log,1,1));REQUIRE("write_drop",git_reflog_write(log));git_reflog_free(log);log=NULL;
 ''' + REFERENCE_REOPEN.replace('"reopen"','"reopen_drop"') + r'''
 log_value("reconnected",repo,"refs/history/audit");git_signature_free(actor);
 '''
    names = ('HEAD', 'refs/heads/default-history', 'refs/remotes/origin/default-history', 'refs/notes/default-history')
    for i, name in enumerate(names):
        body += f'MAKE("default_create{i}","{name}","{ids[0]}",1);MAKE("default_update{i}","{name}","{ids[1]}",1);'
    rows = reference_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'enabled':(1,None)})
    # FP-07.06: observe each automatic namespace in a fresh API client.
    reopened = reference_probe(config_sdk, tmp_path, REFERENCE_OPEN + ''.join(
        f'log_value("default_log{i}",repo,"{name}");' for i, name in enumerate(names)))
    check_config(reopened)
    for i in range(len(names)):
        history = reopened[f'default_log{i}']['entries']
        assert len(history) == 2
        assert [(e[0], e[1], e[3]) for e in history] == [('0' * 40, ids[0], 'edit'), (ids[0], ids[1], 'edit')][::-1]
        assert all(e[2][:2] == ['Fixture Actor', 'actor@example.invalid'] for e in history)

    automatic = rows['automatic']['entries']
    assert [(e[0],e[1],e[3]) for e in automatic] == [(ids[1],ids[2],'second transition'),(ids[0],ids[1],'first transition')]
    # Default reference-update actors come from fixture repository configuration.
    # The exact wall-clock time of automatic entries is not pinned.
    for e in automatic:
        assert e[2][:2] == ['Fixture Actor','actor@example.invalid']
        assert isinstance(e[2][2],int)
    explicit = [ids[2],ids[3],['History Actor','history@example.invalid',1700087654,120],'manual history']
    assert rows['persisted']['entries'] == [explicit] + automatic
    reconnected = list(explicit); reconnected[0] = ids[1]
    assert rows['reconnected']['entries'] == [reconnected,automatic[1]]


def test_F07_T08(config_sdk, tmp_path):
    _, _, ids = commit_graph(tmp_path)
    body = reference_setup(ids) + f'MAKE("a","refs/heads/a","{ids[0]}",0);MAKE("b","refs/heads/b","{ids[1]}",0);\n'
    body += r'''
 git_transaction *tx=NULL,*other=NULL;git_signature *actor=NULL;
 REQUIRE("actor",git_signature_new(&actor,"Editor","edit@example.invalid",1700000000,0));
 REQUIRE("new",git_transaction_new(&tx,repo));
 CALL("unlocked_set",git_transaction_set_target(tx,"refs/heads/a",&ids[2],actor,"edit"));
 CALL("unlocked_symbolic",git_transaction_set_symbolic_target(tx,"refs/aliases/new","refs/heads/a",actor,"edit"));
 CALL("unlocked_remove",git_transaction_remove(tx,"refs/heads/b"));
 REQUIRE("lock_a",git_transaction_lock_ref(tx,"refs/heads/a"));
 REQUIRE("other",git_transaction_new(&other,repo));CALL("competing_lock",git_transaction_lock_ref(other,"refs/heads/a"));
 CALL("competing_write",git_reference_create(&r,repo,"refs/heads/a",&ids[3],1,"competing"));DROP_REF();
 REQUIRE("queue_a",git_transaction_set_target(tx,"refs/heads/a",&ids[2],actor,"edit"));
 ref_value("before_commit",repo,"refs/heads/a",0);
 REQUIRE("lock_b",git_transaction_lock_ref(tx,"refs/heads/b"));REQUIRE("remove_b",git_transaction_remove(tx,"refs/heads/b"));
 REQUIRE("lock_sym",git_transaction_lock_ref(tx,"refs/aliases/new"));
 REQUIRE("queue_sym",git_transaction_set_symbolic_target(tx,"refs/aliases/new","refs/heads/a",actor,"edit"));
 REQUIRE("commit",git_transaction_commit(tx));git_transaction_free(tx);tx=NULL;git_transaction_free(other);other=NULL;
 ''' + REFERENCE_REOPEN + r'''
 ref_value("committed",repo,"refs/heads/a",0);ref_value("removed",repo,"refs/heads/b",0);ref_value("symbolic",repo,"refs/aliases/new",0);
 REQUIRE("abandon_new",git_transaction_new(&tx,repo));REQUIRE("abandon_lock",git_transaction_lock_ref(tx,"refs/heads/a"));
 REQUIRE("abandon_queue",git_transaction_set_target(tx,"refs/heads/a",&ids[3],actor,"abandon"));
 REQUIRE("abandon_sym_lock",git_transaction_lock_ref(tx,"refs/aliases/new"));REQUIRE("abandon_remove",git_transaction_remove(tx,"refs/aliases/new"));
 git_transaction_free(tx);tx=NULL;
 ''' + REFERENCE_REOPEN.replace('"reopen"','"reopen_abandoned"') + r'''
 ref_value("abandoned",repo,"refs/heads/a",0);ref_value("kept",repo,"refs/aliases/new",0);
 REQUIRE("released",git_transaction_new(&other,repo));REQUIRE("relock",git_transaction_lock_ref(other,"refs/heads/a"));
 git_transaction_free(other);git_signature_free(actor);
 '''
    rows = reference_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={**{k:(None,None) for k in ['unlocked_set','unlocked_symbolic','unlocked_remove']},'removed':(-3,None),'competing_lock':(-14,None),'competing_write':(-14,None)})
    reference_targets(rows,dict(before_commit=ids[0],committed=ids[2],symbolic='refs/heads/a',abandoned=ids[2],kept='refs/heads/a'))
