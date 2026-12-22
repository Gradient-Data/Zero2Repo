# feature: F12
"""Acceptance of snapshot checkout, layered status and reset boundaries."""
from F01_helpers import config_sdk, check_config
from F03_helpers import policy_files
from F04_helpers import object_git, seed_object
from F10_helpers import index_conflict, index_expected, check_index
from F12_helpers import (CHECKOUT_OPEN, checkout_probe, checkout_target, checkout_paths,
                         checkout_fixture, checkout_files, status_map)


def test_F12_T01(config_sdk, tmp_path):
    base = {'.gitattributes': b'*.txt text eol=crlf\n', 'data.txt': b'old\n', 'leave': b'untouched\n'}
    target = base | {'data.txt': b'one\ntwo\n', 'run': b'#!/bin/sh\nexit 0\n', 'link': b'data.txt', 'leave': b'not selected\n'}
    for kind in ('tree', 'commit', 'index'):
        root = tmp_path / kind
        repo, old, new, tree = checkout_fixture(root, base, target, {'run': 0o100755, 'link': 0o120000})
        body = CHECKOUT_OPEN + checkout_target(new if kind == 'commit' else tree, kind='commit' if kind == 'commit' else 'tree')
        body += 'opts.checkout_strategy=GIT_CHECKOUT_FORCE;'
        body += checkout_paths(['data.txt', 'run', 'link'])
        if kind == 'commit':
            body += 'opts.disable_filters=1;opts.checkout_strategy|=GIT_CHECKOUT_DONT_UPDATE_INDEX;'
        if kind == 'index':
            body += 'git_index *idx=NULL;REQUIRE("index",git_repository_index(&idx,repo));REQUIRE("seed",git_index_read_tree(idx,(git_tree *)obj));REQUIRE("persist",git_index_write(idx));CALL("checkout",git_checkout_index(repo,idx,&opts));git_index_free(idx);'
        else:
            body += 'CALL("checkout",git_checkout_tree(repo,obj,&opts));'
        body += 'repository_snapshot("after",repo);'
        rows = checkout_probe(config_sdk, root, body)
        check_config(rows, failures={'after_index': (-31, None)})
        files = checkout_files(repo)
        assert files['data.txt'] == ('file', target['data.txt'] if kind == 'commit' else b'one\r\ntwo\r\n', False)
        assert files['run'] == ('file', target['run'], True)
        assert files['link'] == ('link', 'data.txt')
        assert files['leave'] == ('file', base['leave'], False)
        assert rows['after_head']['target'] == old
        expected = base if kind == 'commit' else (target if kind == 'index' else base | {p: target[p] for p in ('data.txt', 'run', 'link')})
        check_index(rows, 'after_index', [index_expected(p, b, {'run': 0o100755, 'link': 0o120000}.get(p, 0o100644)) for p, b in expected.items()])


def test_F12_T02(config_sdk, tmp_path):
    base = {'tracked': b'base\n', 'keep': b'keep base\n'}
    target = base | {'tracked': b'target\n', 'incoming': b'new\n'}
    for scenario in ('tracked', 'untracked', 'nonconflict', 'force', 'dry'):
        root = tmp_path / scenario
        repo, old, new, tree = checkout_fixture(root, base, target)
        policy_files(repo, {'keep': b'local keep\n'})
        if scenario in ('tracked', 'force', 'dry'):
            policy_files(repo, {'tracked': b'local tracked\n'})
        if scenario == 'untracked':
            policy_files(repo, {'incoming': b'precious untracked\n'})
        before = checkout_files(repo)
        body = CHECKOUT_OPEN + checkout_target(tree) + 'repository_snapshot("before",repo);'
        if scenario in ('force', 'dry'):
            body += 'opts.checkout_strategy=GIT_CHECKOUT_FORCE' + ('|GIT_CHECKOUT_DRY_RUN' if scenario == 'dry' else '') + ';'
        body += 'CALL("checkout",git_checkout_tree(repo,obj,&opts));repository_snapshot("after",repo);'
        rows = checkout_probe(config_sdk, root, body)
        failures = {k: (-31, None) for k in ('before_index', 'after_index')}
        if scenario in ('tracked', 'untracked'):
            failures['checkout'] = (-13, 20)
        check_config(rows, failures=failures)
        files = checkout_files(repo)
        assert rows['after_head']['target'] == old
        if scenario == 'dry':
            assert files == before
            assert rows['after_index']['entries'] == rows['before_index']['entries']
        elif scenario in ('tracked', 'untracked'):
            p = 'tracked' if scenario == 'tracked' else 'incoming'
            assert files[p] == before[p]
        else:
            assert files['tracked'] == ('file', b'target\n', False)
            assert files['incoming'] == ('file', b'new\n', False)
        if scenario == 'nonconflict':
            assert files['keep'] == before['keep']


def test_F12_T03(config_sdk, tmp_path):
    for strategy in ('GIT_CHECKOUT_RECREATE_MISSING', 'GIT_CHECKOUT_FORCE|GIT_CHECKOUT_UPDATE_ONLY'):
        root = tmp_path / ('recreate' if 'RECREATE' in strategy else 'update')
        base = {'existing': b'old\n', 'missing': b'missing\n', 'deleted': b'keep on update only\n', 'typechange': b'keep regular\n'}
        target = base if 'RECREATE' in strategy else {'existing': b'new\n', 'missing': b'new missing\n', 'added': b'added\n', 'typechange': b'existing'}
        modes = {'typechange': 0o120000} if 'UPDATE_ONLY' in strategy else None
        repo, old, new, tree = checkout_fixture(root, base, target, modes=modes)
        (repo / 'missing').unlink()
        body = CHECKOUT_OPEN + checkout_target(tree) + f'opts.checkout_strategy={strategy};CALL("checkout",git_checkout_tree(repo,obj,&opts));'
        rows = checkout_probe(config_sdk, root, body)
        check_config(rows)
        files = checkout_files(repo)
        if 'RECREATE' in strategy:
            assert files.get('missing') == ('file', b'missing\n', False)
        else:
            assert files == {p: ('file', b, False) for p, b in {'existing': b'new\n', 'deleted': base['deleted'], 'typechange': base['typechange']}.items()}
    for side in ('OURS', 'THEIRS'):
        root = tmp_path / side
        repo, old, new, tree = checkout_fixture(root, {'conflict': b'base\n', 'other': b'other\n'})
        contents = [b'base\n', b'ours\n', b'theirs\n']
        sides = [(seed_object(root, repo, 'blob', b), 0o100644) for b in contents]
        body = CHECKOUT_OPEN + 'git_index *idx=NULL;REQUIRE("index",git_repository_index(&idx,repo));REQUIRE("remove",git_index_remove_bypath(idx,"conflict"));'
        body += index_conflict('stages', 'conflict', sides)
        body += f'REQUIRE("write",git_index_write(idx));opts.checkout_strategy=GIT_CHECKOUT_FORCE|GIT_CHECKOUT_USE_{side};CALL("checkout",git_checkout_index(repo,idx,&opts));index_observation("after",idx);git_index_free(idx);'
        rows = checkout_probe(config_sdk, root, body)
        check_config(rows, failures={'after': (-31, None)})
        assert (repo / 'conflict').read_bytes() == contents[1 if side == 'OURS' else 2]
        assert (repo / 'other').read_bytes() == b'other\n'
        check_index(rows, 'after', [index_expected('other', b'other\n')] + [['conflict', oid, mode, i+1] for i, (oid, mode) in enumerate(sides)])
    for remove in ('UNTRACKED', 'IGNORED'):
        root = tmp_path / remove
        repo, old, new, tree = checkout_fixture(root, {'.gitignore': b'*.cache\n', 'tracked': b'tracked\n'})
        policy_files(repo, {'loose': b'untracked\n', 'temp.cache': b'ignored\n'})
        rows = checkout_probe(config_sdk, root, CHECKOUT_OPEN + f'opts.checkout_strategy=GIT_CHECKOUT_FORCE|GIT_CHECKOUT_REMOVE_{remove};CALL("checkout",git_checkout_head(repo,&opts));repository_snapshot("after",repo);')
        check_config(rows, failures={'after_index': (-31, None)})
        files = checkout_files(repo)
        assert files['tracked'] == ('file', b'tracked\n', False)
        assert ('loose' in files) == (remove != 'UNTRACKED')
        assert ('temp.cache' in files) == (remove != 'IGNORED')
        retained = 'temp.cache' if remove == 'UNTRACKED' else 'loose'
        assert files[retained][1] == (b'ignored\n' if remove == 'UNTRACKED' else b'untracked\n')


def test_F12_T04(config_sdk, tmp_path):
    for protect in (False, True):
        root = tmp_path / str(protect)
        base = {'.gitignore': b'collision\n', 'tracked': b'baseline\n'}
        repo, old, new, tree = checkout_fixture(root, base, base | {'collision': b'target\n'})
        (repo / 'collision').write_bytes(b'ignored local\n')
        body = CHECKOUT_OPEN + checkout_target(tree)
        if protect:
            body += 'opts.checkout_strategy=GIT_CHECKOUT_DONT_OVERWRITE_IGNORED;'
        rows = checkout_probe(config_sdk, root, body + 'CALL("checkout",git_checkout_tree(repo,obj,&opts));')
        check_config(rows, failures={'checkout': (-13, 20)} if protect else {})
        assert (repo / 'collision').read_bytes() == (b'ignored local\n' if protect else b'target\n')


def test_F12_T05(config_sdk, tmp_path):
    base = {p: (p + ' original content\n').encode() for p in ('both', 'sdel', 'wdel', 'stype', 'wtype', 'srename', 'wrename', 'conflict', 'clean')}
    base['.gitignore'] = b'*.cache\n'
    repo, old, new, tree = checkout_fixture(tmp_path, base)
    policy_files(repo, {'both': b'staged\n', 'sadd': b'added\n'})
    (repo / 'sdel').unlink()
    (repo / 'stype').unlink(); (repo / 'stype').symlink_to('clean')
    (repo / 'srename').rename(repo / 'srenamed')
    object_git(tmp_path, repo, 'add', '-A')
    policy_files(repo, {'both': b'unstaged\n', 'untracked': b'new\n', 'temp.cache': b'ignored\n'})
    (repo / 'wdel').unlink()
    (repo / 'wtype').unlink(); (repo / 'wtype').symlink_to('clean')
    (repo / 'wrename').rename(repo / 'wrenamed')
    sides = [(seed_object(tmp_path, repo, 'blob', b), 0o100644) for b in (base['conflict'], b'ours', b'theirs')]
    body = CHECKOUT_OPEN + 'git_index *idx=NULL;REQUIRE("index",git_repository_index(&idx,repo));REQUIRE("remove",git_index_remove_bypath(idx,"conflict"));'
    body += index_conflict('conflict', 'conflict', sides) + 'REQUIRE("write",git_index_write(idx));git_index_free(idx);'
    flags = 'GIT_STATUS_OPT_DEFAULTS|GIT_STATUS_OPT_RENAMES_HEAD_TO_INDEX|GIT_STATUS_OPT_RENAMES_INDEX_TO_WORKDIR'
    for label, show, extra, pattern in [('both', 0, '', 'NULL'), ('staged', 1, '', 'NULL'), ('working', 2, '', 'NULL'), ('selected', 0, '', '"both"'), ('unchanged', 0, '|GIT_STATUS_OPT_INCLUDE_UNMODIFIED', 'NULL')]:
        body += f'status_list_value("{label}",repo,{show},{flags}{extra},{pattern});'
    body += 'status_list_value("defaults",repo,-1,0,NULL);'
    body += 'status_file_value("single_both",repo,"both");status_file_value("single_untracked",repo,"untracked");'
    rows = checkout_probe(config_sdk, tmp_path, body)
    check_config(rows)
    expected = {'both': 2|256, 'sadd': 1, 'sdel': 4, 'wdel': 512, 'stype': 16, 'wtype': 1024, 'srenamed': 8, 'wrenamed': 2048, 'conflict': 32768, 'untracked': 128, 'temp.cache': 16384}
    assert rows['single_both']['flags'] == expected['both']
    assert rows['single_untracked']['flags'] == expected['untracked']
    defaults = status_map(rows['defaults'])
    assert defaults['untracked'][0] == 128
    assert defaults['temp.cache'][0] == 16384
    both = status_map(rows['both'])
    assert {p: v[0] for p, v in both.items()} == expected
    assert both['both'][1] == [3, 'both', 'both']
    assert both['both'][2] == [3, 'both', 'both']
    assert both['srenamed'][1] == [4, 'srename', 'srenamed']
    assert both['wrenamed'][2] == [4, 'wrename', 'wrenamed']
    for label, mask in [('staged', 31), ('working', 128|256|512|1024|2048|16384)]:
        got = status_map(rows[label])
        exp = {p: f & mask for p, f in expected.items() if f & mask}
        # Unresolved paths are reported in either comparison.
        exp['conflict'] = 32768
        assert {p: v[0] for p, v in got.items()} == exp
    assert status_map(rows['selected']) == {'both': both['both']}
    unchanged = status_map(rows['unchanged'])
    assert {p: v[0] for p, v in unchanged.items()} == expected | {'clean': 0, '.gitignore': 0}


def test_F12_T06(config_sdk, tmp_path):
    repo, old, new, tree = checkout_fixture(tmp_path, {'dir/one': b'one\n', 'dir/two': b'two\n'})
    body = CHECKOUT_OPEN + 'status_file_value("present",repo,"dir/one");status_file_value("missing",repo,"absent");status_file_value("ambiguous",repo,"dir");CALL("checkout",git_checkout_head(repo,NULL));'
    rows = checkout_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'missing': (-3, None), 'ambiguous': (-5, None)})
    assert rows['present']['flags'] == 0
    bare_root = tmp_path / 'bare'; bare_root.mkdir()
    object_git(tmp_path, repo, 'clone', '--bare', str(repo), str(bare_root / 'repo'))
    rows = checkout_probe(config_sdk, bare_root, CHECKOUT_OPEN + 'status_list_value("status",repo,GIT_STATUS_SHOW_INDEX_AND_WORKDIR,GIT_STATUS_OPT_DEFAULTS,NULL);CALL("checkout",git_checkout_head(repo,NULL));')
    check_config(rows, failures={'status': (-8, None), 'checkout': (-8, None)})


def test_F12_T07(config_sdk, tmp_path):
    base = {'.gitignore': b'*.cache\n', 'tracked': b'base\n', 'deleted': b'base deletion\n'}
    target = {'.gitignore': base['.gitignore'], 'tracked': b'target\n', 'added': b'target addition\n'}
    for mode in ('SOFT', 'MIXED', 'HARD'):
        root = tmp_path / mode
        repo, old, new, tree = checkout_fixture(root, base, target)
        policy_files(repo, {'tracked': b'staged\n', 'stageonly': b'staged addition\n'})
        object_git(root, repo, 'add', '.')
        policy_files(repo, {'tracked': b'working\n', 'loose': b'loose\n', 'temp.cache': b'ignored\n'})
        before = checkout_files(repo)
        body = CHECKOUT_OPEN + checkout_target(new, kind='commit') + 'repository_snapshot("before",repo);'
        body += f'CALL("reset",git_reset(repo,obj,GIT_RESET_{mode},NULL));repository_snapshot("after",repo);'
        rows = checkout_probe(config_sdk, root, body)
        check_config(rows, failures={p+'_index': (-31, None) for p in ('before', 'after')})
        assert rows['after_head']['target'] == new
        if mode == 'SOFT':
            assert rows['after_index']['entries'] == rows['before_index']['entries']
        else:
            check_index(rows, 'after_index', [index_expected(p, b) for p, b in target.items()])
        if mode != 'HARD':
            assert checkout_files(repo) == before
        else:
            assert checkout_files(repo) == {p: ('file', b, False) for p, b in (target | {'loose': b'loose\n', 'temp.cache': b'ignored\n'}).items()}


def test_F12_T08(config_sdk, tmp_path):
    base = {'selected': b'base\n', 'other': b'other\n', 'remove': b'remove\n'}
    target = {'selected': b'target\n', 'other': b'target other\n', 'new': b'new\n'}
    for targetless in (False, True):
        root = tmp_path / str(targetless)
        repo, old, new, tree = checkout_fixture(root, base, target)
        policy_files(repo, {'selected': b'staged\n', 'other': b'staged other\n'})
        object_git(root, repo, 'add', '.')
        policy_files(repo, {'selected': b'working\n'})
        before = checkout_files(repo)
        body = CHECKOUT_OPEN + ('' if targetless else checkout_target(new, kind='commit'))
        body += 'char *paths[]={"selected","remove","new"};git_strarray selected={paths,3};CALL("reset",git_reset_default(repo,obj,&selected));repository_snapshot("after",repo);'
        rows = checkout_probe(config_sdk, root, body)
        check_config(rows, failures={'after_index': (-31, None)})
        assert rows['after_head']['target'] == old
        assert checkout_files(repo) == before
        expected = {'other': b'staged other\n'} | ({} if targetless else {'selected': b'target\n', 'new': b'new\n'})
        check_index(rows, 'after_index', [index_expected(p, b) for p, b in expected.items()])
