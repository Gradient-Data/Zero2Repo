# feature: F09
"""Revision resolution, walking, graph queries and commit descriptions."""
from F01_helpers import config_sdk, check_config
from F04_helpers import collision_objects, seed_object, object_git
from F09_helpers import (history_fixture, history_standard, history_probe,
                         revision_call, walk_calls, check_walk,
                         describe_oracle, check_description)


def test_F09_T01(config_sdk, tmp_path):
    repo, ids, _ = history_fixture(tmp_path)
    expressions = [ids['m'], ids['m'][:12], 'topic', 'HEAD', 'topic^', 'topic~2',
                   'topic~1^2', 'release-old^{}', 'release-old^{tree}',
                   'topic:focus', 'topic@{0}', 'topic@{1}']
    body = ''.join(revision_call(f'r{i}_{mode}', expr, mode)
                   for i, expr in enumerate(expressions) for mode in (0, 1))
    rows = history_probe(config_sdk, tmp_path, body); check_config(rows)
    for i, expression in enumerate(expressions):
        expected = history_standard(tmp_path, repo, ['rev-parse', '--verify', expression]).stdout.decode().strip()
        for mode in (0, 1):
            assert rows[f'r{i}_{mode}']['oid'] == expected
    assert rows['r2_1']['ref'] == 'refs/heads/topic'
    assert rows['r3_1']['ref'] == 'refs/heads/topic'


def test_F09_T02(config_sdk, tmp_path):
    repo, ids, _ = history_fixture(tmp_path)
    pair = collision_objects()
    for _, data in pair:
        seed_object(tmp_path, repo, 'blob', data)
    body = revision_call('exclude', 'side..topic', 2) + revision_call('symmetric', 'side...topic', 2)
    for label, expression in [('invalid', 'topic^{nonsense}'), ('absent', 'refs/heads/missing'),
                              ('ambiguous', pair[0][0][:4])]:
        body += revision_call(label, expression)
    rows = history_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'invalid': (-12, None), 'absent': (-3, None), 'ambiguous': (-5, None)})
    for label, flags in [('exclude', 2), ('symmetric', 6)]:
        assert rows[label]['from'] == ids['c']
        assert rows[label]['to'] == ids['n']
        assert rows[label]['flags'] == flags


def test_F09_T03(config_sdk, tmp_path):
    repo, ids, _ = history_fixture(tmp_path)
    body = walk_calls('union', ids, ['n', 'c', 'n'])
    body += walk_calls('exclude', ids, ['n'], hides=['b'])
    body += walk_calls('first', ids, ['n'], first=True)
    body += walk_calls('path', ids, ['n'], path='focus')
    body += walk_calls('second_parent_same', ids, ['y'], path='focus')
    body += walk_calls('all_parents_differ', ids, ['x'], path='*')
    rows = history_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={name: (-31, None) for name in ('union', 'exclude', 'first', 'path', 'second_parent_same', 'all_parents_differ')})
    for name, expected in [('union', 'abcdmn'), ('exclude', 'cdmn'), ('first', 'abdmn')]:
        check_walk(rows[name], [ids[n] for n in expected])
    # Independent standard history simplification for this nonambiguous path graph.
    expected = history_standard(tmp_path, repo, ['rev-list', ids['n'], '--', 'focus']).stdout.decode().splitlines()
    check_walk(rows['path'], expected)
    check_walk(rows['second_parent_same'], [ids[n] for n in 'ab'])
    check_walk(rows['all_parents_differ'], [ids[n] for n in 'abcx'])


def test_F09_T04(config_sdk, tmp_path):
    _, ids, specs = history_fixture(tmp_path)
    body = ''.join(walk_calls(label, ids, ['n'], sort=sort)
                   for label, sort in [('time', 2), ('reverse', 6), ('topo', 1), ('combined', 3),
                                       ('reverse_topo', 5), ('reverse_combined', 7)])
    rows = history_probe(config_sdk, tmp_path, body)
    modes = ('time', 'reverse', 'topo', 'combined', 'reverse_topo', 'reverse_combined')
    check_config(rows, failures={name: (-31, None) for name in modes})
    included = [ids[n] for n in 'abcdmn']
    for name in modes:
        check_walk(rows[name], included)
    ordered = [ids[n] for n in sorted('abcdmn', key=lambda n: specs[n][1], reverse=True)]
    assert rows['time']['oids'] == ordered
    assert rows['reverse']['oids'] == ordered[::-1]
    for name in ('topo', 'combined', 'reverse_topo', 'reverse_combined'):
        positions = {oid: i for i, oid in enumerate(rows[name]['oids'])}
        for child in 'abcdmn':
            for parent in specs[child][0]:
                if name.startswith('reverse_'):
                    assert positions[ids[parent]] < positions[ids[child]]
                else:
                    assert positions[ids[child]] < positions[ids[parent]]


def test_F09_T05(config_sdk, tmp_path):
    _, ids, _ = history_fixture(tmp_path)
    body = 'git_oid a,b,tips[2];size_t ahead=0,behind=0;\n'
    for label, a, b, expected in [('strict', 'd', 'b', 1), ('backwards', 'b', 'n', 0),
                                  ('self', 'b', 'b', 0), ('unrelated', 'n', 'u', 0)]:
        body += f'OID("{ids[a]}");a=oid;OID("{ids[b]}");b=oid;CALL("{label}",git_graph_descendant_of(repo,&a,&b));\n'
    body += f'OID("{ids["n"]}");tips[0]=oid;OID("{ids["u"]}");tips[1]=oid;\n'
    for label, name in [('reach_parent', 'c'), ('reach_self', 'n'), ('reach_second', 'u'), ('unreachable', 'x')]:
        body += f'OID("{ids[name]}");CALL("{label}",git_graph_reachable_from_any(repo,&oid,tips,2));\n'
    for label, a, b in [('diverged', 'd', 'c'), ('ancestor', 'n', 'b'), ('equal', 'a', 'a')]:
        body += f'OID("{ids[a]}");a=oid;OID("{ids[b]}");b=oid;REQUIRE("{label}",git_graph_ahead_behind(&ahead,&behind,repo,&a,&b));\n'
        body += f'start("count_{label}");printf(",\\\"ahead\\\":%lu,\\\"behind\\\":%lu}}",(unsigned long)ahead,(unsigned long)behind);\n'
    rows = history_probe(config_sdk, tmp_path, body)
    for label, expected in [('strict', 1), ('backwards', 0), ('self', 0), ('unrelated', 0),
                            ('reach_parent', 1), ('reach_self', 1), ('reach_second', 1), ('unreachable', 0)]:
        assert rows[label]['status']['return_code'] == expected, rows[label]
    for label, expected in [('diverged', (2, 1)), ('ancestor', (4, 0)), ('equal', (0, 0))]:
        assert rows[label]['status']['return_code'] == 0
        assert (rows['count_'+label]['ahead'], rows['count_'+label]['behind']) == expected
    assert rows['open']['status']['return_code'] == 0


def test_F09_T06(config_sdk, tmp_path):
    _, ids, _ = history_fixture(tmp_path)
    body = 'git_oid a,b;\n'
    for label, a, b in [('ordinary', 'n', 'd'), ('multiple', 'x', 'y'), ('none', 'n', 'u')]:
        body += f'OID("{ids[a]}");a=oid;OID("{ids[b]}");b=oid;\n'
        for all_bases in (0, 1):
            body += f'bases_value("{label}{all_bases}",repo,&a,&b,{all_bases});\n'
    rows = history_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'none0': (-3, None), 'none1': (-3, None)})
    assert rows['ordinary0']['oids'] == [ids['d']]
    assert rows['ordinary1']['oids'] == [ids['d']]
    assert len(rows['multiple0']['oids']) == 1 and rows['multiple0']['oids'][0] in [ids['b'], ids['c']]
    assert len(rows['multiple1']['oids']) == 2 and set(rows['multiple1']['oids']) == {ids['b'], ids['c']}


def test_F09_T07(config_sdk, tmp_path):
    repo, ids, _ = history_fixture(tmp_path)
    # Multiple eligible names and a merge exercise tag selection and distance.
    for i in range(12):
        object_git(tmp_path, repo, 'tag', '-a', f'archive-{i:02d}', ids['b'], '-m', 'archive')
    body = ''.join(f'describe_value("{name}",repo,"{ids[name]}",NULL,0);\n' for name in ('a', 'c', 'n'))
    rows = history_probe(config_sdk, tmp_path, body)
    objects = object_git(tmp_path, repo, 'cat-file', '--batch-all-objects', '--batch-check=%(objectname)').decode().splitlines()
    for name in ('a', 'c', 'n'):
        outcomes = describe_oracle(tmp_path, repo, ids[name])
        check_description(rows[name], outcomes, ids[name], all_objects=objects)
    assert rows['open']['status']['return_code'] == 0
    tree = object_git(tmp_path, repo, 'rev-parse', ids['u'] + '^{tree}').decode().strip()
    tips = []
    for n in range(11):
        tip = ids['u']
        for i in range(max(1, n - 7)):
            when = 1700002500 - 100 * n + i
            data = (f'tree {tree}\nparent {tip}\nauthor A <a@b> {when} +0000\n'
                    f'committer A <a@b> {when} +0000\n\n{n}.{i}').encode()
            tip = seed_object(tmp_path, repo, 'commit', data)
        object_git(tmp_path, repo, 'tag', '-a', f'budget-{n}', tip, '-m', 'candidate')
        tips.append(tip)
    from F06_helpers import seed_commit
    target = seed_commit(tmp_path, repo, tree, tips)
    # Fixture control: only the documented ten-candidate budget gives its choice.
    controls = [object_git(tmp_path, repo, 'describe', f'--candidates={cap}', target) for cap in (9, 10, 11)]
    assert len(set(controls)) == 3
    rows = history_probe(config_sdk, tmp_path, f'describe_value("budget",repo,"{target}",NULL,0);')
    assert rows['open']['status']['return_code'] == 0
    objects = object_git(tmp_path, repo, 'cat-file', '--batch-all-objects', '--batch-check=%(objectname)').decode().splitlines()
    check_description(rows['budget'], describe_oracle(tmp_path, repo, target), target, all_objects=objects)


def test_F09_T08(config_sdk, tmp_path):
    repo, ids, _ = history_fixture(tmp_path)
    scenarios = [
        ('tags', 'n', 'opts.describe_strategy=GIT_DESCRIBE_TAGS;', ['--tags'], 7),
        ('all', 'n', 'opts.describe_strategy=GIT_DESCRIBE_ALL;', ['--all'], 7),
        ('pattern', 'c', 'opts.pattern="release-old";', ['--match=release-old'], 7),
        ('first', 'n', 'opts.only_follow_first_parent=1;', ['--first-parent'], 7),
        ('missing', 'u', '', [], 7),
        ('fallback', 'u', 'opts.show_commit_oid_as_fallback=1;', [], 12)]
    body = ''
    for label, name, options, _, minimum in scenarios:
        body += '{git_describe_options opts=GIT_DESCRIBE_OPTIONS_INIT;'+options
        body += f'describe_value("{label}",repo,"{ids[name]}",&opts,{minimum});}}\n'
    rows = history_probe(config_sdk, tmp_path, body)
    assert rows['open']['status']['return_code'] == 0
    objects = object_git(tmp_path, repo, 'cat-file', '--batch-all-objects', '--batch-check=%(objectname)').decode().splitlines()
    for label, name, _, args, minimum in scenarios:
        outcomes = {('fallback',)} if label == 'fallback' else describe_oracle(tmp_path, repo, ids[name], args)
        check_description(rows[label], outcomes, ids[name], minimum, objects)
