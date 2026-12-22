# feature: F05
"""File bytes, immutable snapshots, traversal and public object peeling."""
import json
from F01_helpers import config_sdk, check_config
from F02_helpers import fixture_repository
from F03_helpers import policy_files
from F04_helpers import object_c_bytes, seed_object, object_identity, object_manifest
from F05_helpers import (snapshot_tree, snapshot_probe, SNAPSHOT_OPEN,
                         snapshot_entries)
from _helpers import binary_value


def test_F05_T01(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    vectors = [b'', b'bytes\0after zero\xff\x80\n', b'first\r\nsecond\r\n']
    policy_files(repo, {'.gitattributes': '*.txt text eol=lf\n*.bin -text\n',
                        'clean.txt': vectors[2], 'raw.bin': vectors[2]})
    body = SNAPSHOT_OPEN
    expected = {}
    for i, data in enumerate(vectors):
        (tmp_path / f'input{i}').write_bytes(data)
        for source, call in [('buffer', f'git_blob_create_from_buffer(&oid,repo,{object_c_bytes(data)},{len(data)})'),
                             ('disk', f'git_blob_create_from_disk(&oid,repo,path("input{i}"))')]:
            label = f'{source}{i}'
            body += f'REQUIRE("create_{label}",{call});blob_value("{label}",repo,&oid);\n'
            expected[label] = data
    for label, path, data in [('clean', 'clean.txt', b'first\nsecond\n'),
                               ('binary', 'raw.bin', vectors[2])]:
        body += f'REQUIRE("create_{label}",git_blob_create_from_workdir(&oid,repo,"{path}"));blob_value("{label}",repo,&oid);\n'
        expected[label] = data
    rows = snapshot_probe(config_sdk, tmp_path, body)
    check_config(rows)
    for label, data in expected.items():
        assert rows[label]['size'] == len(data)
        assert binary_value(rows[label]['bytes']) == data


def test_F05_T02(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path, bare=True)
    a = seed_object(tmp_path, repo, 'blob', b'old bytes')
    b = seed_object(tmp_path, repo, 'blob', b'new bytes')
    subtree = snapshot_tree(tmp_path, repo, [('inside', a, 0o100644)])
    submodule = object_identity('commit', b'not in this repository')
    entries = [('regular', a, 0o100644), ('execute', a, 0o100755),
               ('symlink', b, 0o120000), ('directory', subtree, 0o40000),
               ('submodule', submodule, 0o160000)]
    body = SNAPSHOT_OPEN + 'git_treebuilder *builder=NULL;git_tree *old=NULL,*edited=NULL;git_oid oldid,newid;\nREQUIRE("builder",git_treebuilder_new(&builder,repo,NULL));\n'
    for i, (name, oid, mode) in enumerate(entries):
        body += f'OID("{oid}");REQUIRE("insert{i}",git_treebuilder_insert(NULL,builder,"{name}",&oid,{mode}));\n'
    body += r'''
 REQUIRE("write_old",git_treebuilder_write(&oldid,builder));
 git_treebuilder_free(builder);builder=NULL;
 REQUIRE("old_lookup",git_tree_lookup(&old,repo,&oldid));
 REQUIRE("edit",git_treebuilder_new(&builder,repo,old));
 ''' + f'OID("{b}");' + r'''
 REQUIRE("replace",git_treebuilder_insert(NULL,builder,"regular",&oid,GIT_FILEMODE_BLOB_EXECUTABLE));
 REQUIRE("insert_new",git_treebuilder_insert(NULL,builder,"added",&oid,GIT_FILEMODE_BLOB));
 REQUIRE("remove",git_treebuilder_remove(builder,"symlink"));
 REQUIRE("write_edit",git_treebuilder_write(&newid,builder));
 git_treebuilder_free(builder);git_tree_free(old);old=NULL;
 REQUIRE("reopen_old",git_tree_lookup(&old,repo,&oldid));
 REQUIRE("reopen_edit",git_tree_lookup(&edited,repo,&newid));
 tree_value("original",old);tree_value("edited",edited);
 git_tree_free(old);git_tree_free(edited);
 '''
    rows = snapshot_probe(config_sdk, tmp_path, body); check_config(rows)
    kinds = {0o100644: 3, 0o100755: 3, 0o120000: 3, 0o40000: 2, 0o160000: 1}
    expected = {name: (oid, mode, kinds[mode]) for name, oid, mode in entries}
    assert snapshot_entries(rows['original']) == expected
    expected.update(regular=(b, 0o100755, 3), added=(b, 0o100644, 3))
    del expected['symlink']
    assert snapshot_entries(rows['edited']) == expected


def test_F05_T03(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path, bare=True)
    blob = seed_object(tmp_path, repo, 'blob', b'valid object')
    tree = snapshot_tree(tmp_path, repo, [])
    missing = object_identity('blob', b'never stored')
    body = SNAPSHOT_OPEN + 'git_treebuilder *builder=NULL;git_tree *t=NULL;\nREQUIRE("builder",git_treebuilder_new(&builder,repo,NULL));\n'
    cases = [('valid_blob', blob, 0o100644), ('valid_tree', tree, 0o40000),
             ('missing_blob', missing, 0o100644), ('missing_tree', missing, 0o40000),
             ('blob_as_tree', blob, 0o40000), ('tree_as_blob', tree, 0o100644),
             ('tree_as_executable', tree, 0o100755), ('tree_as_link', tree, 0o120000),
             ('zero', '0'*40, 0o100644), ('zero_submodule', '0'*40, 0o160000),
             ('absent_submodule', missing, 0o160000)]
    bad = {label for label, _, _ in cases} - {'valid_blob', 'valid_tree', 'absent_submodule'}
    for label, oid, mode in cases:
        body += f'OID("{oid}");CALL("{label}",git_treebuilder_insert(NULL,builder,"{label}",&oid,{mode}));\n'
    body += 'REQUIRE("write",git_treebuilder_write(&oid,builder));REQUIRE("lookup",git_tree_lookup(&t,repo,&oid));tree_value("result",t);git_tree_free(t);git_treebuilder_free(builder);\n'
    rows = snapshot_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={label: (-1, 14) for label in bad})
    assert snapshot_entries(rows['result']) == {
        'valid_blob': (blob, 0o100644, 3), 'valid_tree': (tree, 0o40000, 2),
        'absent_submodule': (missing, 0o160000, 1)}


def test_F05_T04(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path, bare=True)
    blob = seed_object(tmp_path, repo, 'blob', b'child content')
    invalid = ['', 'part/child', '.', '..', '.git']
    valid = ['ordinary', '.gitignore', '.github', 'three...dots', 'space name']
    body = SNAPSHOT_OPEN + 'git_treebuilder *builder=NULL;git_tree *t=NULL;\nREQUIRE("builder",git_treebuilder_new(&builder,repo,NULL));\n' + f'OID("{blob}");\n'
    for i, name in enumerate(invalid + valid):
        body += f'CALL("name{i}",git_treebuilder_insert(NULL,builder,{json.dumps(name)},&oid,GIT_FILEMODE_BLOB));\n'
    body += 'REQUIRE("write",git_treebuilder_write(&oid,builder));REQUIRE("lookup",git_tree_lookup(&t,repo,&oid));tree_value("result",t);git_tree_free(t);git_treebuilder_free(builder);\n'
    rows = snapshot_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={f'name{i}': (-1, 14) for i in range(len(invalid))})
    assert snapshot_entries(rows['result']) == {name: (blob, 0o100644, 3) for name in valid}


def test_F05_T05(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path, bare=True)
    blob = seed_object(tmp_path, repo, 'blob', b'leaf bytes')
    deep = snapshot_tree(tmp_path, repo, [('leaf', blob, 0o100755)])
    branch = snapshot_tree(tmp_path, repo, [('deep', deep, 0o40000), ('file', blob, 0o100644)])
    tid = snapshot_tree(tmp_path, repo, [('branch', branch, 0o40000), ('outside', blob, 0o100644)])
    expected = {'branch': (branch, 0o40000, 2), 'outside': (blob, 0o100644, 3),
                'branch/deep': (deep, 0o40000, 2), 'branch/file': (blob, 0o100644, 3),
                'branch/deep/leaf': (blob, 0o100755, 3)}
    body = SNAPSHOT_OPEN + f'git_tree *t=NULL;OID("{tid}");REQUIRE("lookup",git_tree_lookup(&t,repo,&oid));\n'
    body += r'''
 tree_value("children",t);
 const git_tree_entry *e=git_tree_entry_byname(t,"outside");
 start("named");fputs(",\"entry\":",stdout);if(e)entry_data(e);else fputs("null",stdout);putchar('}');
 descendant("direct",t,"outside");descendant("nested",t,"branch/deep/leaf");
 descendant("missing",t,"branch/deep/absent");
 walk_value("pre",t,GIT_TREEWALK_PRE,NULL,0);walk_value("post",t,GIT_TREEWALK_POST,NULL,0);
 walk_value("skip",t,GIT_TREEWALK_PRE,"deep",0);walk_value("stop",t,GIT_TREEWALK_PRE,NULL,1);
 git_tree_free(t);
 '''
    rows = snapshot_probe(config_sdk, tmp_path, body)
    check_config({k: v for k, v in rows.items() if k != 'named'}, failures={'missing': (-3, None), 'stop': (-77, None)})
    assert snapshot_entries(rows['children']) == {p: v for p, v in expected.items() if '/' not in p}
    assert rows['named']['entry'] == ['outside', blob, 0o100644, 3]
    assert rows['direct']['entry'] == rows['named']['entry']
    assert rows['nested']['entry'] == ['leaf', blob, 0o100755, 3]
    for mode in ['pre', 'post', 'skip']:
        visits = rows[mode]['visits']
        paths = [prefix + e[0] for prefix, e in visits]
        actual = {prefix + e[0]: tuple(e[1:]) for prefix, e in visits}
        wanted = {p: v for p, v in expected.items() if mode != 'skip' or p != 'branch/deep/leaf'}
        assert actual == wanted
        assert len(paths) == len(wanted)
        for p in paths:
            if '/' in p:
                parent = p.rsplit('/', 1)[0]
                if mode == 'post':
                    assert paths.index(p) < paths.index(parent)
                else:
                    assert paths.index(parent) < paths.index(p)
    visits = rows['stop']['visits']
    assert len(visits) == 1
    prefix, e = visits[0]
    assert tuple(e[1:]) == expected[prefix + e[0]]


def test_F05_T06(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path, bare=True)
    manifest = object_manifest(tmp_path, repo)
    blob, tree, commit, tag = manifest
    outer = seed_object(tmp_path, repo, 'tag',
                        f'object {tag}\ntype tag\ntag outer\ntagger Fixture <fixture@example.invalid> 1700000000 +0000\n\nnested tag\n'.encode())
    blobtag = seed_object(tmp_path, repo, 'tag',
                          f'object {blob}\ntype blob\ntag blob-tag\ntagger Fixture <fixture@example.invalid> 1700000000 +0000\n\nblob annotation\n'.encode())
    treetag = seed_object(tmp_path, repo, 'tag',
                          f'object {tree}\ntype tree\ntag tree-tag\ntagger Fixture <fixture@example.invalid> 1700000000 +0000\n\ntree annotation\n'.encode())
    cases = [(outer, 1, commit), (outer, 2, tree), (tag, 1, commit), (tag, 2, tree),
             (commit, 2, tree), (blobtag, 3, blob), (treetag, 2, tree),
             (tree, 2, tree), (blob, 3, blob), (commit, 1, commit),
             (blob, 2, None), (tree, 3, None), (commit, 3, None),
             (outer, 3, None), (blobtag, 1, None)]
    body = SNAPSHOT_OPEN
    for i, (source, kind, _) in enumerate(cases):
        body += f'OID("{source}");REQUIRE("lookup{i}",git_object_lookup(&obj,repo,&oid,GIT_OBJECT_ANY));peel_value("peel{i}",obj,{kind});git_object_free(obj);obj=NULL;\n'
    rows = snapshot_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={f'peel{i}': (-19 if source in (outer, blobtag) else -12, 11)
                                for i, (source, _, target) in enumerate(cases) if target is None})
    for i, (_, kind, target) in enumerate(cases):
        if target is not None:
            assert rows[f'peel{i}']['oid'] == target
            assert rows[f'peel{i}']['kind'] == kind
