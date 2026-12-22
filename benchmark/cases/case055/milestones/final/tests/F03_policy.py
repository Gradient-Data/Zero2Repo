# feature: F03
"""Path selection, repository policy and real content conversion."""
import hashlib
import json
from F01_helpers import config_sdk, check_config
from F02_helpers import fixture_repository
from F03_helpers import policy_probe, compile_selection, policy_files, buffer_call, fixture_git
from _helpers import binary_value

OPEN = 'REQUIRE("open",git_repository_open(&repo,path("repo")));\n'


def test_F03_T01(config_sdk, tmp_path):
    scenarios = [
        ([], 2, {'any/path': 1}),
        (['dir'], 6, {'dir': 1, 'dir/sub/file': 1, 'directory/file': 0, 'Dir/file': 0}),
        (['*.c'], 2, {'a.c': 1, 'dir/a.c': 1, 'a.cpp': 0}),
        (['a?.[ch]'], 2, {'ab.c': 1, 'a1.h': 1, 'abc.c': 0, 'ab.x': 0}),
        (['file[0-3]'], 2, {'file0': 1, 'file3': 1, 'file4': 0}),
        ([r'a\*.txt'], 2, {'a*.txt': 1, 'abc.txt': 0}),
        (['!secret/*', '*'], 2, {'secret/key': 0, 'public/key': 1}),
        (['*', '!secret/*'], 2, {'secret/key': 1}),
        (['ReadMe'], 1, {'readme': 1, 'README': 1, 'unrelated': 0}),
        (['ReadMe'], 2, {'readme': 0, 'ReadMe': 1}),
    ]
    for patterns, flags, paths in scenarios:
        body = compile_selection(patterns)
        for i, p in enumerate(paths):
            body += f'scalar("p{i}",git_pathspec_matches_path(ps,{flags},{json.dumps(p)}));\n'
        rows = policy_probe(config_sdk, tmp_path, body)
        check_config(rows, {f'p{i}': v for i, v in enumerate(paths.values())})


def test_F03_T02(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    policy_files(repo, {'src/Upper.C': 'tree\n', 'src/tree.c': 'tree\n', 'other': 'untouched\n'})
    fixture_git(tmp_path, repo, 'add', '.')
    fixture_git(tmp_path, repo, 'commit', '-m', 'tree fixture')
    (repo / 'src/tree.c').unlink()
    policy_files(repo, {'src/index.c': 'staged\n', 'src/work.c': 'untracked\n', 'src/Upper.C': 'modified\n'})
    fixture_git(tmp_path, repo, 'add', 'src/index.c', 'src/tree.c')
    body = OPEN + compile_selection(['src/*']) + r'''
    REQUIRE("index",git_repository_index(&idx,repo));
    REQUIRE("tree",git_revparse_single((git_object **)&tree,repo,"HEAD^{tree}"));
    REQUIRE("diff",git_diff_tree_to_index(&diff,repo,tree,idx,NULL));
    int rc=git_pathspec_match_index(&m,idx,0,ps); selection("index_paths",rc,m,0);m=NULL;
    rc=git_pathspec_match_tree(&m,tree,0,ps);selection("tree_paths",rc,m,0);m=NULL;
    rc=git_pathspec_match_workdir(&m,repo,0,ps);selection("work_paths",rc,m,0);m=NULL;
    rc=git_pathspec_match_diff(&m,diff,0,ps);selection("diff_paths",rc,m,1);m=NULL;
    git_pathspec_free(ps);ps=NULL;
    ''' + compile_selection(['SRC/upper.c']).replace('"compile"', '"compile_case"') + r'''
    rc=git_pathspec_match_tree(&m,tree,GIT_PATHSPEC_IGNORE_CASE,ps);selection("tree_fold",rc,m,0);m=NULL;
    rc=git_pathspec_match_tree(&m,tree,GIT_PATHSPEC_USE_CASE,ps);selection("tree_case",rc,m,0);m=NULL;
    rc=git_pathspec_match_workdir(&m,repo,GIT_PATHSPEC_IGNORE_CASE,ps);selection("work_fold",rc,m,0);m=NULL;
    rc=git_pathspec_match_workdir(&m,repo,GIT_PATHSPEC_USE_CASE,ps);selection("work_case",rc,m,0);m=NULL;
    REQUIRE("sensitive",git_index_set_caps(idx,git_index_caps(idx)&~GIT_INDEX_CAPABILITY_IGNORE_CASE));
    rc=git_pathspec_match_index(&m,idx,0,ps);selection("index_case",rc,m,0);m=NULL;
    rc=git_pathspec_match_index(&m,idx,GIT_PATHSPEC_IGNORE_CASE,ps);selection("index_override_fold",rc,m,0);m=NULL;
    REQUIRE("folded",git_index_set_caps(idx,git_index_caps(idx)|GIT_INDEX_CAPABILITY_IGNORE_CASE));
    rc=git_pathspec_match_index(&m,idx,0,ps);selection("index_fold",rc,m,0);m=NULL;
    rc=git_pathspec_match_index(&m,idx,GIT_PATHSPEC_USE_CASE,ps);selection("index_override_case",rc,m,0);m=NULL;
    '''
    rows = policy_probe(config_sdk, tmp_path, body)
    check_config(rows)
    expected = {'index_paths': ['src/Upper.C', 'src/index.c'], 'tree_paths': ['src/Upper.C', 'src/tree.c'],
                'work_paths': ['src/Upper.C', 'src/index.c', 'src/work.c'], 'diff_paths': ['src/index.c', 'src/tree.c'],
                'tree_fold': ['src/Upper.C'], 'tree_case': [], 'work_fold': ['src/Upper.C'], 'work_case': [],
                'index_case': [], 'index_fold': ['src/Upper.C'],
                'index_override_fold': ['src/Upper.C'], 'index_override_case': []}
    for label, paths in expected.items():
        assert sorted(rows[label]['paths']) == sorted(paths), rows[label]


def test_F03_T03(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    policy_files(repo, {'kept.tmp': 'tracked', 'visible': 'live'})
    fixture_git(tmp_path, repo, 'add', 'kept.tmp')
    policy_files(repo, {'.gitignore': '*.tmp\n', 'hidden.tmp': 'ignored'})
    fixture_repository(tmp_path, 'bare', bare=True)
    body = OPEN + compile_selection(['*.tmp', 'visible', 'missing/*', 'absent']) + r'''
    int rc=git_pathspec_match_workdir(&m,repo,GIT_PATHSPEC_FIND_FAILURES,ps);
    selection("selected",rc,m,0);m=NULL;git_pathspec_free(ps);ps=NULL;
    ''' + compile_selection(['not-present']).replace('"compile"','"compile_empty"') + r'''
    rc=git_pathspec_match_workdir(&m,repo,0,ps);selection("empty",rc,m,0);m=NULL;
    rc=git_pathspec_match_workdir(&m,repo,GIT_PATHSPEC_NO_MATCH_ERROR,ps);selection("notfound",rc,m,0);m=NULL;
    git_repository_free(repo);repo=NULL; REQUIRE("bare_open",git_repository_open(&repo,path("bare")));
    rc=git_pathspec_match_workdir(&m,repo,0,ps);selection("bare",rc,m,0);m=NULL;
    '''
    rows = policy_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'notfound': (-3, None), 'bare': (-8, 6)})
    assert set(rows['selected']['paths']) == {'kept.tmp', 'visible'}
    assert set(rows['selected']['failed']) == {'missing/*', 'absent'}
    assert rows['empty']['paths'] == []


def test_F03_T04(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    policy_files(repo, {'tracked.log': 'tracked'})
    fixture_git(tmp_path, repo, 'add', 'tracked.log')
    user = tmp_path / 'user-ignore'
    user.write_text('*.log\n*.user\nlocal.txt\n')
    fixture_git(tmp_path, repo, 'config', 'core.excludesFile', str(user))
    policy_files(repo, {'.git/info/exclude': '!local*.txt\n*.local\n!directory.txt\n',
                        '.gitignore': '*.log\n!keep.log\n!*.local\ndirectory.txt\n*.flip\n!*.flip\n*.flip\n/root-only\nbuild/\npart?.[ch]\n',
                        'deep/.gitignore': '!deep*.log\n', 'present.log': 'exists', 'build/a': 'exists'})
    expected = {'tracked.log': 1, 'present.log': 1, 'absent.log': 1, 'keep.log': 0,
                'x.user': 1, 'local.txt': 0, 'x.local': 0, 'directory.txt': 1,
                'deep/deep.log': 0, 'deep/other.log': 1, 'a.flip': 1, 'root-only': 1,
                'deep/root-only': 0, 'build/a': 1, 'part1.c': 1, 'part12.c': 0, 'plain': 0}
    body = OPEN + ''.join(f'ignored("p{i}",repo,{json.dumps(p)});\n' for i,p in enumerate(expected))
    rows = policy_probe(config_sdk, tmp_path, body)
    check_config(rows, {f'p{i}': v for i,v in enumerate(expected.values())})


def test_F03_T05(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    policy_files(repo, {'.gitignore': '*.log\n'})
    rows = policy_probe(config_sdk, tmp_path, OPEN + r'''
    ignored("before_log",repo,"a.log");ignored("before_tmp",repo,"a.tmp");
    CALL("add",git_ignore_add_rule(repo,"!*.log\n*.tmp\n"));
    ignored("during_log",repo,"a.log");ignored("during_tmp",repo,"a.tmp");
    CALL("clear",git_ignore_clear_internal_rules(repo));
    ignored("after_log",repo,"a.log");ignored("after_tmp",repo,"a.tmp");
    ''')
    check_config(rows, {'before_log': 1, 'before_tmp': 0, 'during_log': 0, 'during_tmp': 1, 'after_log': 1, 'after_tmp': 0})


def test_F03_T06(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    user = tmp_path / 'user-attrs'; user.write_text('*.dat source=user useronly=present\n*.base source=user\n')
    system = tmp_path / 'system'; system.mkdir(); (system / 'gitattributes').write_text('*.dat source=system systemonly=present\n*.base source=system\n*.sys source=system\n')
    fixture_git(tmp_path, repo, 'config', 'core.attributesFile', str(user))
    policy_files(repo, {'.gitattributes': '*.dat enabled -disabled missing=old !missing valued=first valued=last source=root\nsub?.dat wildcard=hit\n',
                        'deep/.gitattributes': '*.dat source=deep\n', '.git/info/attributes': 'deep/*.dat source=info\n'})
    body = 'CALL("system",git_libnex2_opts(GIT_OPT_SET_SEARCH_PATH,GIT_CONFIG_LEVEL_SYSTEM,path("system")));\n' + OPEN
    for i,p in enumerate(['root.dat', 'deep/file.dat', 'sub1.dat', 'sub12.dat']):
        body += f'attributes("all{i}",repo,{json.dumps(p)});\n'
    for name in ['enabled', 'disabled', 'missing', 'valued', 'never']:
        body += f'attribute("{name}",repo,"root.dat","{name}",0);\n'
    body += 'attribute("user_source",repo,"file.base","source",0); attribute("system_source",repo,"file.sys","source",0);'
    rows = policy_probe(config_sdk, tmp_path, body, env={'GIT_ATTR_NOSYSTEM': None}); check_config(rows)
    assert rows['user_source']['attribute'] == ['source', 3, 'user']
    assert rows['system_source']['attribute'] == ['source', 3, 'system']
    # Public git_attr_value_t, never the private sentinel pointers.
    expected = {'enabled': [1, None], 'disabled': [2, None], 'missing': [0, None], 'valued': [3, 'last'], 'never': [0, None]}
    for name, value in expected.items():
        assert rows[name]['attribute'] == [name, *value]
    for label, source in [('all0','root'), ('all1','info'), ('all2','root')]:
        attrs = {a[0]: a[1:] for a in rows[label]['attributes']}
        assert attrs['source'] == [3, source]
        assert attrs['useronly'] == [3, 'present']
        assert attrs['systemonly'] == [3, 'present']
        for name in ('enabled', 'disabled', 'valued'):
            assert attrs[name] == expected[name]
    assert ['wildcard', 3, 'hit'] in rows['all2']['attributes']
    assert not any(a[0] == 'wildcard' for a in rows['all3']['attributes'])
    # Remove the info override so the deeper directory's own precedence is visible.
    (repo / '.git/info/attributes').unlink()
    rows = policy_probe(config_sdk, tmp_path, OPEN + 'attribute("deep",repo,"deep/file.dat","source",0);')
    check_config(rows); assert rows['deep']['attribute'] == ['source', 3, 'deep']


def test_F03_T07(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    policy_files(repo, {'.gitattributes': '*.dat origin=index\n'})
    fixture_git(tmp_path, repo, 'add', '.gitattributes')
    for stage in ('both', 'index-only', 'work-only'):
        if stage == 'both':
            policy_files(repo, {'.gitattributes': '*.dat origin=work\n'})
        elif stage == 'index-only':
            (repo / '.gitattributes').unlink()
        else:
            fixture_git(tmp_path, repo, 'rm', '--cached', '.gitattributes')
            policy_files(repo, {'.gitattributes': '*.dat origin=work\n'})
        body = OPEN + ''.join(f'attribute("v{i}",repo,"file.dat","origin",{i});\n' for i in range(3))
        rows = policy_probe(config_sdk, tmp_path, body); check_config(rows)
        values = {'both': ['work','index','index'], 'index-only': ['index']*3, 'work-only': ['work','work',None]}[stage]
        for i,v in enumerate(values):
            assert rows[f'v{i}']['attribute'] == ['origin', 0 if v is None else 3, v]


def test_F03_T08(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    policy_files(repo, {'.gitattributes': '*.lf text eol=lf\n*.crlf text eol=crlf\n*.bin -text\n'})
    scenarios = [('empty', 'empty.lf', b'', 1, b''),
                 ('clean', 'a.lf', b'first\r\nsecond\r\n', 1, b'first\nsecond\n'),
                 ('lf', 'a.lf', b'first\nsecond\n', 0, b'first\nsecond\n'),
                 ('crlf', 'a.crlf', b'first\nsecond\n', 0, b'first\r\nsecond\r\n'),
                 ('binary', 'a.bin', b'\0first\r\nsecond\n', 1, b'\0first\r\nsecond\n'),
                 ('none', 'a.raw', b'\0first\r\nsecond\n', 1, b'\0first\r\nsecond\n')]
    body = OPEN + ''.join(buffer_call(label,p,data,mode) for label,p,data,mode,_ in scenarios)
    rows = policy_probe(config_sdk, tmp_path, body); check_config(rows)
    for label,_,_,_,expected in scenarios:
        assert binary_value(rows[label]['bytes']) == expected


def test_F03_T09(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    policy_files(repo, {'.gitattributes': '*.id ident -text\n'})
    original = b'head $Id$ tail\n'
    oid = hashlib.sha1(b'blob ' + str(len(original)).encode() + b'\0' + original).hexdigest()
    fixture_git(tmp_path, repo, 'hash-object', '-w', '--stdin', input=original)
    expanded = original.replace(b'$Id$', b'$Id: ' + oid.encode() + b' $')
    body = OPEN + f'git_oid oid; REQUIRE("oid",git_oid_fromstr(&oid,"{oid}")); REQUIRE("blob",git_blob_lookup(&blob,repo,&oid));\n'
    body += buffer_call('export', 'a.id', original, 0, blob='blob')
    body += buffer_call('import', 'a.id', expanded, 1)
    body += buffer_call('plain', 'a.raw', original, 0, blob='blob')
    rows = policy_probe(config_sdk, tmp_path, body); check_config(rows)
    for label, expected in [('export',expanded), ('import',original), ('plain',original)]:
        assert binary_value(rows[label]['bytes']) == expected


def test_F03_T10(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    policy_files(repo, {'.gitattributes': '*.custom flip=yes -text\n'})
    body = OPEN + r'''
    git_filter f=GIT_FILTER_INIT; f.attributes="flip=yes";f.apply=custom_apply;
    REQUIRE("register",git_filter_register("caller",&f,GIT_FILTER_DRIVER_PRIORITY));
    '''
    body += buffer_call('selected', 'a.custom', b'AbC', 1)
    body += buffer_call('unselected', 'a.raw', b'AbC', 1)
    body += buffer_call('refused', 'a.custom', b'!stop', 1)
    body += 'CALL("unregister",git_filter_unregister("caller"));'
    rows = policy_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'refused': (-1, 24)})
    assert binary_value(rows['selected']['bytes']) == b'aBc'
    assert binary_value(rows['unselected']['bytes']) == b'AbC'


def test_F03_T11(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path)
    policy_files(repo, {'.gitattributes': '*.txt text eol=crlf\n'})
    fixture_git(tmp_path, repo, 'config', 'core.safecrlf', 'true')
    body = OPEN
    body += buffer_call('reversible', 'a.txt', b'a\r\nb\r\n')
    body += buffer_call('unsafe', 'a.txt', b'a\r\nb\n')
    body += buffer_call('allowed', 'a.txt', b'a\r\nb\n', flags=1)
    rows = policy_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'unsafe': (-1, 24)})
    assert binary_value(rows['reversible']['bytes']) == b'a\nb\n'
    assert binary_value(rows['allowed']['bytes']) == b'a\nb\n'
