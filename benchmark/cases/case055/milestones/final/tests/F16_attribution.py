# feature: F16
"""Acceptance tests for historical attribution and canonical identities."""
from F01_helpers import config_sdk, check_config
from F02_helpers import fixture_repository
from F04_helpers import object_git, object_c_bytes
from _helpers import binary_value
from F16_helpers import (attribution_fixture, attribution_commit, attribution_probe,
                         attribution_call, mapping_parse, mapping_resolve)


def test_F16_T01(config_sdk, tmp_path):
    repo, records, contents = attribution_fixture(tmp_path)
    rows = attribution_probe(config_sdk, tmp_path, attribution_call('head', defaults=True))
    check_config(rows)
    # The rename and insertion change final positions without changing origins.
    expected = [('b', 1, 'tracked.txt'), ('a', 1, 'tracked.txt'),
                ('c', 3, 'tracked.txt'), ('b', 4, 'tracked.txt'), ('a', 4, 'tracked.txt')]
    assert len(rows['head']['lines']) == len(contents[2].splitlines())
    for line, (name, number, path) in zip(rows['head']['lines'], expected):
        oid, author, committer, _ = records[name]
        assert line == dict(final=oid, origin=oid, path=path, line=number,
                            boundary=int(name == 'a'), author=author, committer=committer,
                            origin_author=author, origin_committer=committer)


def test_F16_T02(config_sdk, tmp_path):
    repo, records, _ = attribution_fixture(tmp_path)
    ids = {k: v[0] for k, v in records.items()}
    body = attribution_call('bounded', minimum=2, maximum=4)
    body += attribution_call('newest', path='tracked.txt', newest=ids['b'])
    body += attribution_call('oldest', oldest=ids['b'])
    body += attribution_call('space', flags='GIT_BLAME_IGNORE_WHITESPACE')
    body += ('{git_blame *b=NULL;git_blame_options o=GIT_BLAME_OPTIONS_INIT;'
             f'require_oid(&o.newest_commit,"{ids["a"]}",GIT_OID_SHA1);'
             'CALL("absent",git_blame_file(&b,repo,"renamed.txt",&o));git_blame_free(b);}')
    rows = attribution_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'absent': (-3, None)})
    assert [x['final'] if x else None for x in rows['bounded']['lines']] == [None, ids['a'], ids['c'], ids['b'], None]
    assert [x['final'] for x in rows['newest']['lines']] == [ids[x] for x in ['b', 'a', 'a', 'b', 'a']]
    assert [x['final'] for x in rows['oldest']['lines']] == [ids[x] for x in ['b', 'b', 'c', 'b', 'b']]
    assert [x['boundary'] for x in rows['oldest']['lines']] == [1, 1, 0, 1, 1]
    assert [x['final'] for x in rows['space']['lines']] == [ids[x] for x in ['b', 'a', 'a', 'b', 'a']]
    # Merge content is unambiguous: one edit from each parent, on separate lines.
    base = {'merge.txt': b'root first sentence\nroot second sentence\nroot third sentence\n'}
    a = attribution_commit(tmp_path, repo, 'root', base)[0]
    left = {'merge.txt': base['merge.txt'].replace(b'root first', b'left first')}
    right = {'merge.txt': base['merge.txt'].replace(b'root second', b'right second')}
    l = attribution_commit(tmp_path, repo, 'left', left, [a])[0]
    r = attribution_commit(tmp_path, repo, 'right', right, [a])[0]
    merged = {'merge.txt': left['merge.txt'].replace(b'root second', b'right second')}
    m = attribution_commit(tmp_path, repo, 'merge', merged, [l, r])[0]
    rows = attribution_probe(config_sdk, tmp_path,
        attribution_call('all', path='merge.txt', newest=m, count=3) +
        attribution_call('first', path='merge.txt', newest=m, flags='GIT_BLAME_FIRST_PARENT', count=3))
    check_config(rows)
    assert [x['final'] for x in rows['all']['lines']] == [l, r, a]
    assert [x['final'] for x in rows['first']['lines']] == [l, m, a]


def test_F16_T03(config_sdk, tmp_path):
    repo, records, contents = attribution_fixture(tmp_path)
    modified = contents[2].replace(b'anchor sentence\n', b'new replacement\n').replace(b'revised sentence\n', b'') + b'new appended\n'
    body = ('git_blame *base=NULL,*edited=NULL;REQUIRE("base",git_blame_file(&base,repo,"renamed.txt",NULL));'
            f'REQUIRE("buffer",git_blame_buffer(&edited,base,{object_c_bytes(modified)},{len(modified)}));'
            'blame_lines("edited",edited,5);blame_lines("base_again",base,5);'
            'git_blame_free(edited);git_blame_free(base);')
    rows = attribution_probe(config_sdk, tmp_path, body)
    check_config(rows)
    ids = {k: v[0] for k, v in records.items()}
    assert [x['final'] for x in rows['edited']['lines']] == [ids['b'], '0'*40, ids['c'], ids['a'], '0'*40]
    assert [x['final'] for x in rows['base_again']['lines']] == [ids[x] for x in ['b', 'a', 'c', 'b', 'a']]
    for edited, original in [(0, 0), (2, 2), (3, 4)]:
        assert rows['edited']['lines'][edited] == rows['base_again']['lines'][original]


def test_F16_T04(config_sdk, tmp_path):
    fixture_repository(tmp_path)
    text = ('Generic <generic@real.invalid> <shared@old.invalid>\n'
            'Specific <specific@real.invalid> Alias <shared@old.invalid>\n'
            'Name Only <name@old.invalid>\n'
            '<email@real.invalid> <email@old.invalid>\n'
            'Earlier <earlier@real.invalid> <dup@old.invalid>\n'
            'Later <later@real.invalid> <dup@old.invalid>\n')
    cases = {
        'specific': ('Alias', 'shared@old.invalid', ['Specific', 'specific@real.invalid']),
        'generic': ('Other', 'shared@old.invalid', ['Generic', 'generic@real.invalid']),
        'name_case': ('alias', 'shared@old.invalid', ['Generic', 'generic@real.invalid']),
        'email_case': ('Alias', 'Shared@old.invalid', ['Alias', 'Shared@old.invalid']),
        'name_only': ('Before', 'name@old.invalid', ['Name Only', 'name@old.invalid']),
        'email_only': ('Before', 'email@old.invalid', ['Before', 'email@real.invalid']),
        'missing': ('Unknown', 'unknown@old.invalid', ['Unknown', 'unknown@old.invalid']),
        'duplicate': ('Before', 'dup@old.invalid', ['Later', 'later@real.invalid'])}
    body = mapping_parse(text)
    # Adding a generic entry later must not override a more specific key.
    body += 'REQUIRE("add_generic",git_mailmap_add_entry(mm,"New Generic","new@real.invalid",NULL,"shared@old.invalid"));'
    cases['generic'] = ('Other', 'shared@old.invalid', ['New Generic', 'new@real.invalid'])
    cases['name_case'] = ('alias', 'shared@old.invalid', ['New Generic', 'new@real.invalid'])
    body += ''.join(mapping_resolve(label, n, e) for label, (n, e, _) in cases.items())
    body += ('REQUIRE("replace_specific",git_mailmap_add_entry(mm,NULL,"replacement@real.invalid","Alias","shared@old.invalid"));' +
             mapping_resolve('specific_replaced', 'Alias', 'shared@old.invalid') + 'git_mailmap_free(mm);')
    rows = attribution_probe(config_sdk, tmp_path, body)
    check_config(rows)
    for label, (_, _, expected) in cases.items():
        assert rows[label]['identity'] == expected
    assert rows['specific_replaced']['identity'] == ['Alias', 'replacement@real.invalid']


def test_F16_T05(config_sdk, tmp_path):
    root = tmp_path / 'working'
    repo = fixture_repository(root)
    def entry(real, key):
        return f'{real} <{real}@real.invalid> <{key}@old.invalid>\n'
    work = entry('Work', 'work') + entry('Work', 'collision') + entry('Work', 'pair')
    blob = entry('Blob', 'blob') + entry('Blob', 'collision') + entry('Blob', 'pair')
    external = entry('File', 'file') + entry('File', 'collision')
    (repo / '.mailmap').write_text(work)
    commit = attribution_commit(root, repo, 'maps', {'.mailmap': blob.encode()})[0]
    object_git(root, repo, 'update-ref', 'refs/heads/topic', commit)
    (root / 'external.map').write_text(external)
    object_git(root, repo, 'config', 'mailmap.blob', 'HEAD:.mailmap')
    object_git(root, repo, 'config', 'mailmap.file', str(root / 'external.map'))
    body = 'git_mailmap *mm=NULL;REQUIRE("load",git_mailmap_from_repository(&mm,repo));'
    body += ''.join(mapping_resolve(key, 'Alias', key+'@old.invalid') for key in ['work', 'blob', 'file', 'collision', 'pair'])
    rows = attribution_probe(config_sdk, root, body + 'git_mailmap_free(mm);')
    check_config(rows)
    for key, real in [('work', 'Work'), ('blob', 'Blob'), ('file', 'File'), ('collision', 'File'), ('pair', 'Blob')]:
        assert rows[key]['identity'] == [real, real+'@real.invalid']
    root = tmp_path / 'bare'
    repo = fixture_repository(root, bare=True)
    commit = attribution_commit(root, repo, 'baremap', {'.mailmap': entry('Bare', 'bare').encode()})[0]
    object_git(root, repo, 'update-ref', 'refs/heads/topic', commit)
    rows = attribution_probe(config_sdk, root,
        'git_mailmap *mm=NULL;REQUIRE("load",git_mailmap_from_repository(&mm,repo));' +
        mapping_resolve('bare', 'Alias', 'bare@old.invalid') + 'git_mailmap_free(mm);')
    check_config(rows)
    assert rows['bare']['identity'] == ['Bare', 'Bare@real.invalid']


def test_F16_T06(config_sdk, tmp_path):
    repo, records, _ = attribution_fixture(tmp_path)
    text = ('Canonical Author <canonical@author.invalid> <a@author.invalid>\n'
            'Canonical Committer <canonical@committer.invalid> <b@committer.invalid>\n')
    (repo / '.mailmap').write_text(text)
    body = 'git_mailmap *mm=NULL;REQUIRE("load",git_mailmap_from_repository(&mm,repo));git_commit *c=NULL;'
    body += attribution_call('unmapped', defaults=True) + attribution_call('mapped', flags='GIT_BLAME_USE_MAILMAP')
    for name in ['a', 'b', 'c']:
        body += (f'OID("{records[name][0]}");REQUIRE("lookup_{name}",git_commit_lookup(&c,repo,&oid));'
                 f'commit_value("raw_before_{name}",c);mapped_commit("author_{name}",c,mm,0);'
                 f'mapped_commit("committer_{name}",c,mm,1);commit_value("raw_after_{name}",c);'
                 'git_commit_free(c);c=NULL;REQUIRE("odb_'+name+'",git_repository_odb(&odb,repo));'
                 f'odb_read_value("stored_{name}",odb,&oid);git_odb_free(odb);odb=NULL;')
    body += 'git_mailmap_free(mm);'
    rows = attribution_probe(config_sdk, tmp_path, body)
    check_config(rows)
    for name in ['a', 'b', 'c']:
        oid, author, committer, raw = records[name]
        mapped_author = ['Canonical Author', 'canonical@author.invalid', *author[2:]] if name == 'a' else author
        mapped_committer = ['Canonical Committer', 'canonical@committer.invalid', *committer[2:]] if name == 'b' else committer
        assert rows['author_'+name]['signature'] == mapped_author
        assert rows['committer_'+name]['signature'] == mapped_committer
        for phase in ['before', 'after']:
            row = rows[f'raw_{phase}_{name}']
            assert row['oid'] == oid and row['author'] == author and row['committer'] == committer
        assert binary_value(rows['stored_'+name]['data']) == raw
        for line in rows['mapped']['lines']:
            if line['final'] == oid:
                assert line['author'] == line['origin_author'] == mapped_author
                assert line['committer'] == line['origin_committer'] == mapped_committer
    assert [x['final'] for x in rows['mapped']['lines']] == [records[x][0] for x in ['b', 'a', 'c', 'b', 'a']]
    for raw_line, mapped_line in zip(rows['unmapped']['lines'], rows['mapped']['lines']):
        assert {k: v for k, v in raw_line.items() if 'author' not in k and 'committer' not in k} == {k: v for k, v in mapped_line.items() if 'author' not in k and 'committer' not in k}
