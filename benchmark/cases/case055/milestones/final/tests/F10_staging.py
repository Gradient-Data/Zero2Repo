# feature: F10
"""Acceptance of staging, conflict records and commits from staged snapshots."""
import time
from F01_helpers import config_sdk, check_config
from F02_helpers import fixture_repository
from F04_helpers import seed_object, object_git, object_identity
from _helpers import binary_value, git_oracle, parse_nul_records
from F05_helpers import snapshot_tree, snapshot_entries
from F10_helpers import (INDEX_OPEN, STAGE_OPTIONS, index_probe, index_buffer,
                         index_conflict, index_expected, check_index)


def test_F10_T01(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    bid = seed_object(tmp_path, repo, 'blob', b'conflict source\n')
    body = INDEX_OPEN + index_buffer('z', 'z-last', b'last\n', 0o100755)
    body += index_buffer('a', 'a-first', b'first\n')
    body += index_conflict('conflict', 'middle', [(bid, 0o100644), None, (bid, 0o100755)])
    body += '''REQUIRE("write",git_index_write(idx));git_index_free(idx);idx=NULL;
    REQUIRE("reopen",git_repository_index(&idx,repo));REQUIRE("read",git_index_read(idx,1));
    index_observation("persisted",idx);git_index_free(idx);idx=NULL;
    REQUIRE("separate",git_index_open(&idx,path("separate-index")));
    ''' + f'{{git_index_entry e={{0}};e.path="only";e.mode=0100755;OID("{bid}");e.id=oid;REQUIRE("independent",git_index_add(idx,&e));}}' + '''REQUIRE("separate_write",git_index_write(idx));
    git_index_free(idx);idx=NULL;REQUIRE("separate_reopen",git_index_open(&idx,path("separate-index")));
    index_observation("separate_entries",idx);git_index_free(idx);idx=NULL;
    REQUIRE("memory",git_index_new(&idx));
    '''
    # Unbacked editing uses existing identities, without requiring an object store.
    body += f'{{git_index_entry e={{0}};e.path="memory";e.mode=0100644;OID("{bid}");e.id=oid;REQUIRE("memory_add",git_index_add(idx,&e));}}'
    body += 'index_observation("memory_entries",idx);CALL("unbacked",git_index_write(idx));git_index_free(idx);'
    rows = index_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={k: (-31, None) for k in ('persisted', 'separate_entries', 'memory_entries')} | {'unbacked': (None, 10)})
    check_index(rows, 'persisted', [index_expected('a-first', b'first\n'), index_expected('z-last', b'last\n', 0o100755), ['middle', bid, 0o100644, 1], ['middle', bid, 0o100755, 3]])
    check_index(rows, 'separate_entries', [['only', bid, 0o100755, 0]])
    check_index(rows, 'memory_entries', [['memory', bid, 0o100644, 0]])
    # Read the persisted Git-index carrier independently, after the client exits.
    expected = [index_expected('a-first', b'first\n'), index_expected('z-last', b'last\n', 0o100755),
                ['middle', bid, 0o100644, 1], ['middle', bid, 0o100755, 3]]
    for index_path, entries in [(repo / '.git' / 'index', expected),
                                (tmp_path / 'separate-index', [['only', bid, 0o100755, 0]])]:
        result = git_oracle('git', ['ls-files', '--stage', '-z'], root=tmp_path,
                            repository=repo, env={'GIT_INDEX_FILE': str(index_path)}, check=False)
        assert result.returncode == 0, result
        observed = []
        for record in parse_nul_records(result.stdout):
            metadata, path = record.split(b'\t', 1)
            mode, oid, stage = metadata.split()
            observed.append([path.decode('utf-8'), oid.decode('ascii'), int(mode, 8), int(stage)])
        assert sorted(observed) == sorted(entries)



def test_F10_T02(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    for p, data in {'tracked.hide': b'new tracked\n', 'explicit.hide': b'explicit\n', 'ignored.hide': b'ignored\n', 'plain': b'plain\n', '.gitignore': b'*.hide\n'}.items():
        (repo / p).write_bytes(data)
    body = INDEX_OPEN + index_buffer('old', 'tracked.hide', b'old\n')
    # A nonempty selection must update both matching paths and leave other files out.
    body += '{char *p[]={"plain","tracked.*"};git_strarray selected={p,2};REQUIRE("selected_add",git_index_add_all(idx,&selected,0,NULL,NULL));index_observation("selected_entries",idx);}'
    # Restore the tracked baseline so the unrestricted call still has work to do.
    body += index_buffer('restore_old', 'tracked.hide', b'old\n')
    body += 'REQUIRE("bulk",git_index_add_all(idx,NULL,0,NULL,NULL));index_observation("bulk_entries",idx);'
    body += 'REQUIRE("explicit",git_index_add_bypath(idx,"explicit.hide"));'
    body += index_buffer('buffer', 'plain', b'replacement\x00bytes')
    body += 'OID("' + object_identity("blob", b"replacement\x00bytes") + '");blob_value("buffer_bytes",repo,&oid);'
    body += 'index_observation("replaced",idx);REQUIRE("force",git_index_add_all(idx,NULL,GIT_INDEX_ADD_FORCE,NULL,NULL));'
    body += 'REQUIRE("remove",git_index_remove_bypath(idx,"plain"));index_observation("forced",idx);'
    body += 'FILE *protected_file=fopen(path("repo/unreadable"),"wb");if(!protected_file)exit(120);fputs("protected",protected_file);fclose(protected_file);chmod(path("repo/unreadable"),0);CALL("missing",git_index_add_bypath(idx,"not-present"));CALL("unreadable",git_index_add_bypath(idx,"unreadable"));git_index_free(idx);'
    rows = index_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={k: (-31, None) for k in ('selected_entries', 'bulk_entries', 'replaced', 'forced')} | {'missing': (None, 2), 'unreadable': (None, 2)})
    assert binary_value(rows['buffer_bytes']['bytes']) == b'replacement\x00bytes'
    base = [index_expected('.gitignore', b'*.hide\n'), index_expected('plain', b'plain\n'), index_expected('tracked.hide', b'new tracked\n')]
    check_index(rows, 'selected_entries', base[1:])
    check_index(rows, 'bulk_entries', base)
    check_index(rows, 'replaced', [base[0], base[2], index_expected('explicit.hide', b'explicit\n'), index_expected('plain', b'replacement\x00bytes')])
    check_index(rows, 'forced', [base[0], base[2], index_expected('explicit.hide', b'explicit\n'), index_expected('ignored.hide', b'ignored\n')])


def test_F10_T03(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    for p in ('keep', 'refresh', 'untracked'):
        (repo / p).write_bytes(b'new ' + p.encode())
    setup = INDEX_OPEN + ''.join(index_buffer('seed_'+p, p, b'old '+p.encode()) for p in ('keep', 'refresh', 'deleted'))
    body = setup + '''int mode=1;REQUIRE("update",git_index_update_all(idx,NULL,select_update,&mode));
    index_observation("updated",idx);mode=2;CALL("stop",git_index_update_all(idx,NULL,select_update,&mode));git_index_free(idx);'''
    rows = index_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'updated': (-31, None), 'stop': (-77, None)})
    check_index(rows, 'updated', [index_expected('keep', b'old keep'), index_expected('refresh', b'new refresh')])
    # A fresh identical baseline proves that the omitted path really is refreshable.
    rows = index_probe(config_sdk, tmp_path, setup + 'REQUIRE("update",git_index_update_all(idx,NULL,NULL,NULL));index_observation("all",idx);git_index_free(idx);')
    check_config(rows, failures={'all': (-31, None)})
    check_index(rows, 'all', [index_expected('keep', b'new keep'), index_expected('refresh', b'new refresh')])
    # Selection must govern refreshes and deletions independently of the callback.
    rows = index_probe(config_sdk, tmp_path, setup + '{char *p[]={"ref*","deleted"};git_strarray selected={p,2};REQUIRE("selected_update",git_index_update_all(idx,&selected,NULL,NULL));index_observation("selected",idx);git_index_free(idx);}')
    check_config(rows, failures={'selected': (-31, None)})
    check_index(rows, 'selected', [index_expected('keep', b'old keep'), index_expected('refresh', b'new refresh')])


def test_F10_T04(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    data = [('run', b'executable\n', 0o100755), ('text', b'plain\n', 0o100644)]
    entries = [(p, seed_object(tmp_path, repo, 'blob', b), m) for p, b, m in data]
    tree = snapshot_tree(tmp_path, repo, entries)
    body = INDEX_OPEN + index_buffer('stale', 'stale', b'remove me')
    body += f'git_tree *t=NULL,*out=NULL;OID("{tree}");REQUIRE("tree",git_tree_lookup(&t,repo,&oid));'
    body += 'REQUIRE("read_tree",git_index_read_tree(idx,t));index_observation("read",idx);REQUIRE("write_tree",git_index_write_tree(&oid,idx));REQUIRE("lookup",git_tree_lookup(&out,repo,&oid));tree_value("written",out);'
    body += index_conflict('conflict', 'text', [(entries[1][1], 0o100644)]*3)
    body += 'CALL("unmerged",git_index_write_tree(&oid,idx));git_tree_free(t);git_tree_free(out);git_index_free(idx);'
    rows = index_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'read': (-31, None), 'unmerged': (-10, None)})
    check_index(rows, 'read', [index_expected(p, b, m) for p, b, m in data])
    assert snapshot_entries(rows['written']) == {p: (oid, mode, 3) for p, oid, mode in entries}


def test_F10_T05(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    (repo / 'full').write_bytes(b'resolved\n')
    sides = [(seed_object(tmp_path, repo, 'blob', b), m) for b, m in [(b'base', 0o100644), (b'ours', 0o100755), (b'theirs', 0o100644)]]
    body = INDEX_OPEN + index_conflict('full_add', 'full', sides) + index_conflict('partial_add', 'partial', [None, sides[1], sides[2]])
    body += 'conflict_value("full",idx,"full");conflict_value("partial",idx,"partial");conflicts_value("enumerated",idx);'
    body += 'REQUIRE("remove",git_index_conflict_remove(idx,"partial"));CALL("partial_missing",git_index_conflict_get(NULL,NULL,NULL,idx,"partial"));'
    body += 'REQUIRE("resolve",git_index_add_bypath(idx,"full"));index_observation("resolved",idx);conflict_value("full_missing",idx,"full");git_index_free(idx);'
    # conflict_get requires real side out-pointers even on the absent path.
    body = body.replace('CALL("partial_missing",git_index_conflict_get(NULL,NULL,NULL,idx,"partial"));', 'conflict_value("partial_missing",idx,"partial");')
    rows = index_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'enumerated': (-31, None), 'resolved': (-31, None), 'partial_missing': (-3, None), 'full_missing': (-3, None)})
    full = [['full', oid, mode, i+1] for i, (oid, mode) in enumerate(sides)]
    partial = [None] + [['partial', oid, mode, i+2] for i, (oid, mode) in enumerate(sides[1:])]
    assert rows['full']['sides'] == full
    assert rows['partial']['sides'] == partial
    assert sorted(rows['enumerated']['conflicts'], key=lambda x: str(x)) == sorted([full, partial], key=lambda x: str(x))
    check_index(rows, 'resolved', [index_expected('full', b'resolved\n')])


def test_F10_T06(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    (repo / 'file').write_bytes(b'working copy differs\n')
    tree = snapshot_tree(tmp_path, repo, [('file', seed_object(tmp_path, repo, 'blob', b'staged\n'), 0o100755)])
    rows = index_probe(config_sdk, tmp_path, INDEX_OPEN + STAGE_OPTIONS + index_buffer('add', 'file', b'staged\n', 0o100755) + '''REQUIRE("persist",git_index_write(idx));
    staged_value("create",repo,"root staged",&opts);ref_value("head",repo,"HEAD",1);git_index_free(idx);git_signature_free(a);git_signature_free(c);''')
    check_config(rows)
    assert rows['commit']['raw'] == 'root staged'
    root = rows['commit']['oid']
    assert rows['commit']['parents'] == []
    assert rows['commit']['tree'] == tree
    assert rows['head']['target'] == root
    assert rows['head']['name'] == 'refs/heads/topic'
    assert rows['commit']['author'] == ['Chosen Author', 'a@example.invalid', 1700030000, 60]
    assert rows['commit']['committer'] == ['Chosen Committer', 'c@example.invalid', 1700040000, -60]
    parent = root
    branch_target = root
    for detached in (False, True):
        if detached:
            object_git(tmp_path, repo, 'checkout', '--detach', parent)
        content = b'detached next\n' if detached else b'attached next\n'
        second_tree = snapshot_tree(tmp_path, repo, [('file', seed_object(tmp_path, repo, 'blob', content), 0o100644)])
        rows = index_probe(config_sdk, tmp_path, INDEX_OPEN + STAGE_OPTIONS + index_buffer('add', 'file', content) + '''REQUIRE("persist",git_index_write(idx));
        staged_value("create",repo,"next staged",&opts);ref_value("head",repo,"HEAD",1);ref_value("branch",repo,"refs/heads/topic",1);git_index_free(idx);git_signature_free(a);git_signature_free(c);''')
        check_config(rows)
        assert rows['commit']['raw'] == 'next staged'
        assert rows['commit']['parents'] == [parent]
        assert rows['commit']['tree'] == second_tree
        assert rows['head']['target'] == rows['commit']['oid']
        assert rows['head']['name'] == ('HEAD' if detached else 'refs/heads/topic')
        if not detached:
            branch_target = rows['commit']['oid']
        assert rows['branch']['target'] == branch_target
        parent = rows['commit']['oid']


def test_F10_T07(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    object_git(tmp_path, repo, 'config', 'user.name', 'Default Person')
    object_git(tmp_path, repo, 'config', 'user.email', 'default@example.invalid')
    for omitted in ('author', 'committer', 'both'):
        options = ('opts.author=NULL;' if omitted in ('author', 'both') else '') + ('opts.committer=NULL;' if omitted in ('committer', 'both') else '')
        start = int(time.time())
        rows = index_probe(config_sdk, tmp_path, INDEX_OPEN + STAGE_OPTIONS + index_buffer('add', 'file', omitted.encode()) + 'REQUIRE("persist",git_index_write(idx));' + options + 'staged_value("create",repo,"defaults",&opts);git_index_free(idx);git_signature_free(a);git_signature_free(c);')
        end = int(time.time())
        check_config(rows)
        for field, explicit in [('author', ['Chosen Author', 'a@example.invalid', 1700030000, 60]), ('committer', ['Chosen Committer', 'c@example.invalid', 1700040000, -60])]:
            sig = rows['commit'][field]
            if omitted in (field, 'both'):
                assert sig[:2] == ['Default Person', 'default@example.invalid']
                assert start <= sig[2] <= end
            else:
                assert sig == explicit
    for missing in ('email', 'name'):
        object_git(tmp_path, repo, 'config', '--unset', 'user.' + missing)
        for omitted in ('author', 'committer'):
            rows = index_probe(config_sdk, tmp_path, INDEX_OPEN + STAGE_OPTIONS + index_buffer('add', 'file', b'missing identity') + 'REQUIRE("persist",git_index_write(idx));opts.' + omitted + '=NULL;staged_value("missing",repo,"missing",&opts);git_index_free(idx);git_signature_free(a);git_signature_free(c);')
            check_config(rows, failures={'missing': (-1, 7)})
        object_git(tmp_path, repo, 'config', 'user.' + missing, 'default@example.invalid' if missing == 'email' else 'Default Person')


def test_F10_T08(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    rows = index_probe(config_sdk, tmp_path, INDEX_OPEN + STAGE_OPTIONS + 'staged_value("empty",repo,"empty",&opts);git_index_free(idx);git_signature_free(a);git_signature_free(c);')
    check_config(rows, failures={'empty': (-38, None)})
    rows = index_probe(config_sdk, tmp_path, INDEX_OPEN + STAGE_OPTIONS + 'opts.allow_empty_commit=1;staged_value("allowed",repo,"allowed empty",&opts);ref_value("head",repo,"HEAD",1);git_index_free(idx);git_signature_free(a);git_signature_free(c);')
    check_config(rows)
    empty_tree = snapshot_tree(tmp_path, repo, [])
    parent = rows['commit']['oid']
    assert rows['commit']['tree'] == empty_tree and rows['commit']['parents'] == []
    assert rows['head']['target'] == parent
    rows = index_probe(config_sdk, tmp_path, INDEX_OPEN + STAGE_OPTIONS + 'staged_value("unchanged",repo,"unchanged",&opts);ref_value("head",repo,"HEAD",1);git_index_free(idx);git_signature_free(a);git_signature_free(c);')
    check_config(rows, failures={'unchanged': (-38, None)})
    assert rows['head']['target'] == parent
    rows = index_probe(config_sdk, tmp_path, INDEX_OPEN + STAGE_OPTIONS + 'opts.allow_empty_commit=1;staged_value("allowed",repo,"allowed again",&opts);ref_value("head",repo,"HEAD",1);git_index_free(idx);git_signature_free(a);git_signature_free(c);')
    check_config(rows)
    assert rows['commit']['tree'] == empty_tree and rows['commit']['parents'] == [parent]
    assert rows['head']['target'] == rows['commit']['oid']
    parent = rows['commit']['oid']
    bid = seed_object(tmp_path, repo, 'blob', b'unresolved')
    rows = index_probe(config_sdk, tmp_path, INDEX_OPEN + STAGE_OPTIONS + index_conflict('conflict', 'conflict', [(bid, 0o100644)]*3) + 'REQUIRE("persist",git_index_write(idx));opts.allow_empty_commit=1;staged_value("unmerged",repo,"conflict",&opts);ref_value("head",repo,"HEAD",1);git_index_free(idx);git_signature_free(a);git_signature_free(c);')
    check_config(rows, failures={'unmerged': (None, 10)})
    assert rows['head']['target'] == parent
