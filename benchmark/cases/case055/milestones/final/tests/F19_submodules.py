# feature: F19
"""Acceptance tests for recorded submodules and their checked-out repositories."""
import json
from pathlib import Path
from _helpers import binary_value
from F01_helpers import config_sdk, check_config
from F02_helpers import fixture_repository
from F04_helpers import object_git, object_identity
from F10_helpers import check_index
from F19_helpers import (submodule_probe, submodule_fixture, submodule_index_target, SUB_OPEN)


def test_F19_T01(config_sdk, tmp_path):
    repo, source, ids, _ = submodule_fixture(tmp_path)
    submodule_index_target(tmp_path, repo, ids[1])
    object_git(tmp_path, repo / 'deps/unit', 'checkout', '--detach', ids[2])
    fixture_repository(tmp_path, 'repo/unregistered', commit=True)
    object_git(tmp_path, repo, 'config', '-f', '.gitmodules', 'submodule.second.path', 'deps/second')
    object_git(tmp_path, repo, 'config', '-f', '.gitmodules', 'submodule.second.url', str(source))
    object_git(tmp_path, repo, 'update-index', '--add', '--cacheinfo', '160000,' + ids[3] + ',deps/second')
    rows = submodule_probe(config_sdk, tmp_path, SUB_OPEN.replace('"component"', '"deps/unit"') + '''
sub_value("by_path",sm);git_submodule_free(sm);sm=NULL;
REQUIRE("by_name",git_submodule_lookup(&sm,repo,"component"));sub_value("metadata",sm);
sub_list(repo);git_submodule_free(sm);sm=NULL;
CALL("unregistered",git_submodule_lookup(&sm,repo,"unregistered"));
CALL("absent",git_submodule_lookup(&sm,repo,"absent"));
''')
    check_config(rows, failures={'unregistered': (-4, None), 'absent': (-3, None)})
    assert {k: rows['by_path'][k] for k in ('path', 'head', 'index', 'workdir')} == {
        'path': 'deps/unit', 'head': ids[0], 'index': ids[1], 'workdir': ids[2]}
    for label in ('metadata',):
        assert {k: rows[label][k] for k in ('name', 'path', 'url', 'branch', 'head', 'index', 'workdir', 'location')} == {
            'name': 'component', 'path': 'deps/unit', 'url': str(source), 'branch': 'primary',
            'head': ids[0], 'index': ids[1], 'workdir': ids[2], 'location': 15}
    assert sorted(rows['list']['entries']) == [['component', 'deps/unit'], ['second', 'deps/second']]


def test_F19_T02(config_sdk, tmp_path):
    repo, source, ids, content = submodule_fixture(tmp_path, populated=False)
    # Start from a parent with no declaration or gitlink.
    object_git(tmp_path, repo, 'reset', '--hard', 'HEAD~1')
    (repo / 'occupied').write_bytes(b'keep this index entry\n')
    object_git(tmp_path, repo, 'add', 'occupied')
    rows = submodule_probe(config_sdk, tmp_path, '''
REQUIRE("open",git_repository_open(&repo,path("repo")));
git_submodule *sm=NULL;git_repository *nested=NULL;
REQUIRE("setup",git_submodule_add_setup(&sm,repo,'''+json.dumps(str(source))+''',"deps/unit",1));
REQUIRE("clone",git_submodule_clone(&nested,sm,NULL));git_repository_free(nested);
REQUIRE("finalize",git_submodule_add_finalize(sm));sub_value("added",sm);sub_open("opened",sm);
git_index *idx=NULL;REQUIRE("index",git_repository_index(&idx,repo));index_observation("staged",idx);git_index_free(idx);
git_config *cfg=NULL;REQUIRE("declaration",git_config_open_ondisk(&cfg,path("repo/.gitmodules")));
string_value("decl_path",cfg,"submodule.deps/unit.path");string_value("decl_url",cfg,"submodule.deps/unit.url");git_config_free(cfg);
git_submodule_free(sm);sm=NULL;
CALL("occupied",git_submodule_add_setup(&sm,repo,'''+json.dumps(str(source))+''',"occupied",1));
''')
    check_config({k: v for k, v in rows.items() if k != 'staged'}, failures={'occupied': (-4, None)})
    assert rows['nested_oid']['value'] == ids[-1]
    assert binary_value(rows['nested_content']['bytes']) == content[ids[-1]]
    assert Path(rows['nested_location']['value']).resolve() == repo / 'deps/unit'
    assert rows['decl_path']['value'] == 'deps/unit'
    assert rows['decl_url']['value'] == str(source)
    declaration = (repo / '.gitmodules').read_bytes()
    check_index(rows, 'staged', [['content', object_identity('blob', b'independent fixture content\n'), 0o100644, 0],
                                ['occupied', object_identity('blob', b'keep this index entry\n'), 0o100644, 0],
                                ['.gitmodules', object_identity('blob', declaration), 0o100644, 0],
                                ['deps/unit', ids[-1], 0o160000, 0]])


def test_F19_T03(config_sdk, tmp_path):
    repo, source, ids, content = submodule_fixture(tmp_path)
    object_git(tmp_path, repo, 'config', '--remove-section', 'submodule.component')
    rows = submodule_probe(config_sdk, tmp_path, SUB_OPEN + '''
REQUIRE("init",git_submodule_init(sm,0));
git_config *cfg=NULL;REQUIRE("config",git_repository_config(&cfg,repo));
string_value("initialized_url",cfg,"submodule.component.url");git_config_free(cfg);
REQUIRE("set_url",git_submodule_set_url(repo,"component","https://example.invalid/new/unit.git"));
REQUIRE("reload",git_submodule_reload(sm,1));REQUIRE("sync",git_submodule_sync(sm));
REQUIRE("config_again",git_repository_config(&cfg,repo));string_value("synced_url",cfg,"submodule.component.url");git_config_free(cfg);
git_repository *nested=NULL;REQUIRE("nested",git_submodule_open(&nested,sm));git_remote *remote=NULL;
REQUIRE("remote",git_remote_lookup(&remote,nested,"origin"));
start("nested_url");fputs(",\\\"status\\\":{\\\"return_code\\\":0,\\\"error\\\":null},\\\"value\\\":",stdout);helper_json_string(git_remote_url(remote));putchar('}');
git_remote_free(remote);git_repository_free(nested);git_submodule_free(sm);
''')
    check_config(rows, values={'initialized_url': str(source), 'synced_url': 'https://example.invalid/new/unit.git',
                               'nested_url': 'https://example.invalid/new/unit.git'})
    # Fresh repositories differ only in which default location is available.
    for mode in ('upstream', 'primary', 'workdir'):
        root = tmp_path / mode
        root.mkdir()
        parent = fixture_repository(root, commit=True)
        if mode != 'workdir':
            object_git(root, parent, 'remote', 'add', 'origin', 'https://primary.invalid/group/parent.git')
        if mode == 'upstream':
            object_git(root, parent, 'remote', 'add', 'selected', 'https://chosen.invalid/team/parent.git')
            tip = object_git(root, parent, 'rev-parse', 'HEAD').decode().strip()
            object_git(root, parent, 'update-ref', 'refs/remotes/selected/topic', tip)
            object_git(root, parent, 'config', 'branch.topic.remote', 'selected')
            object_git(root, parent, 'config', 'branch.topic.merge', 'refs/heads/topic')
        rows = submodule_probe(config_sdk, root, '''REQUIRE("open",git_repository_open(&repo,path("repo")));
sub_resolve("child",repo,"./unit.git");sub_resolve("sibling",repo,"../unit.git");''')
        base = 'https://chosen.invalid/team/parent.git' if mode == 'upstream' else 'https://primary.invalid/group/parent.git'
        if mode == 'workdir':
            base = str(parent)
        check_config(rows, values={'child': base + '/unit.git', 'sibling': base.rsplit('/', 1)[0] + '/unit.git'})


def test_F19_T04(config_sdk, tmp_path):
    for state in ('initialized', 'declaration', 'empty'):
        root = tmp_path / state
        repo, source, ids, content = submodule_fixture(root, populated=state == 'initialized')
        if state == 'empty':
            (repo / 'deps/unit').mkdir(parents=True)
        rows = submodule_probe(config_sdk, root, SUB_OPEN + 'sub_open("opened",sm);git_submodule_free(sm);')
        check_config(rows, failures={} if state == 'initialized' else {'opened': (-3, None)})
        if state == 'initialized':
            assert rows['nested_oid']['value'] == ids[0]
            assert binary_value(rows['nested_content']['bytes']) == content[ids[0]]
            assert Path(rows['nested_location']['value']).resolve() == repo / 'deps/unit'


def test_F19_T05(config_sdk, tmp_path):
    # A newly declared module clones, but checks out the index target rather than remote HEAD.
    repo, source, ids, content = submodule_fixture(tmp_path / 'clone', populated=False)
    (repo / 'deps/unit').mkdir(parents=True)
    rows = submodule_probe(config_sdk, tmp_path / 'clone', SUB_OPEN + '''
git_submodule_update_options o=GIT_SUBMODULE_UPDATE_OPTIONS_INIT;
REQUIRE("update",git_submodule_update(sm,1,&o));sub_open("opened",sm);git_submodule_free(sm);''')
    check_config(rows)
    assert rows['nested_oid']['value'] == ids[0]
    assert binary_value(rows['nested_content']['bytes']) == content[ids[0]]
    assert (repo / 'deps/unit/content').read_bytes() == content[ids[0]]
    # Publish a new target only after cloning so it really is missing locally.
    for fetch in (False, True):
        root = tmp_path / str(fetch)
        repo, source, ids, content = submodule_fixture(root)
        (repo / 'newfile').write_text('parent index remains distinct\n')
        # Create a new source commit using Git's public plumbing, never the operation under test.
        tree = object_git(root, source, 'rev-parse', ids[-1] + '^{tree}').decode().strip()
        target = object_git(root, source, 'commit-tree', tree, '-p', ids[-1], input=b'new target after clone\n').decode().strip()
        object_git(root, source, 'update-ref', 'refs/heads/primary', target)
        submodule_index_target(root, repo, target)
        rows = submodule_probe(config_sdk, root, SUB_OPEN + '''
git_submodule_update_options o=GIT_SUBMODULE_UPDATE_OPTIONS_INIT;o.allow_fetch='''+str(int(fetch))+''';
CALL("update",git_submodule_update(sm,0,&o));sub_open("opened",sm);git_submodule_free(sm);''')
        check_config(rows, failures={} if fetch else {'update': (-3, None)})
        assert rows['nested_oid']['value'] == (target if fetch else ids[0])
        assert binary_value(rows['nested_content']['bytes']) == content[ids[-1] if fetch else ids[0]]
        assert (repo / 'deps/unit/content').read_bytes() == content[ids[-1] if fetch else ids[0]]
        assert object_git(root, repo / 'deps/unit', 'show', ':content') == content[ids[-1] if fetch else ids[0]]


def test_F19_T06(config_sdk, tmp_path):
    # Isolate each dirtiness class; combine only commit movement with content
    # to show that ignoring content does not hide commit movement.
    for state in ('clean', 'index_commit', 'workdir_commit', 'staged', 'tracked', 'untracked', 'combined', 'uninitialized', 'missing', 'no_declaration', 'added', 'deleted'):
        root = tmp_path / state
        repo, source, ids, content = submodule_fixture(root, populated=state not in ('uninitialized', 'missing'))
        nested = repo / 'deps/unit'
        changes = 0
        presence = 7 if state in ('uninitialized', 'missing') else 15
        if state in ('index_commit', 'combined'):
            submodule_index_target(root, repo, ids[1]); changes |= 64 | 1024
        if state == 'workdir_commit':
            object_git(root, nested, 'checkout', '--detach', ids[1]); changes |= 1024
        if state in ('staged', 'tracked', 'combined'):
            (nested / 'content').write_bytes(b'edited nested content\n')
            if state == 'staged':
                object_git(root, nested, 'add', 'content'); changes |= 2048
            else:
                changes |= 4096
        if state in ('untracked', 'combined'):
            (nested / 'loose').write_bytes(b'untracked\n'); changes |= 8192
        if state == 'uninitialized':
            nested.mkdir(parents=True)
            changes |= 128
        if state == 'missing':
            changes |= 512
        if state == 'no_declaration':
            (repo / '.gitmodules').write_text('')
            presence = 11
        if state == 'added':
            object_git(root, repo, 'reset', '--soft', 'HEAD~1'); presence = 14; changes = 16
        if state == 'deleted':
            object_git(root, repo, 'update-index', '--force-remove', 'deps/unit'); presence = 13; changes = 32 | 256
        selected = 'deps/unit' if state == 'no_declaration' else 'component'
        body = 'REQUIRE("open",git_repository_open(&repo,path("repo")));'
        for label, ignore in [('none', 'NONE'), ('untracked', 'UNTRACKED'), ('dirty', 'DIRTY'), ('all', 'ALL')]:
            body += 'sub_status(' + json.dumps(label) + ',repo,' + json.dumps(selected) + ',GIT_SUBMODULE_IGNORE_' + ignore + ');'
        rows = submodule_probe(config_sdk, root, body)
        check_config(rows)
        assert rows['none']['flags'] == presence | changes, (state, rows)
        assert rows['untracked']['flags'] == presence | (changes & ~8192), (state, rows)
        assert rows['dirty']['flags'] == presence | (changes & ~(2048 | 4096 | 8192)), (state, rows)
        assert rows['all']['flags'] == presence, (state, rows)
