# feature: F17
"""Acceptance tests for remote synchronization and cloning."""
import json
import hashlib
import socket
from F01_helpers import config_sdk, check_config
from F02_helpers import fixture_repository
from F04_helpers import object_git, seed_object
from F05_helpers import snapshot_tree
from _helpers import binary_value
from F17_helpers import (remote_fixture, transport_servers, remote_probe, open_remote,
                         fetch_call, push_call, content_calls, served_pack)


def test_F17_T01(config_sdk, tmp_path):
    source, ids, _, _ = remote_fixture(tmp_path)
    fixture_repository(tmp_path)
    body = open_remote(source) + fetch_call() + '''
    REQUIRE("pushurl",git_remote_set_pushurl(repo,"origin","file:///alternate.git"));
    REQUIRE("pushmap",git_remote_add_push(repo,"origin","refs/heads/local:refs/heads/published"));
    DROP_REMOTE();git_repository_free(repo);repo=NULL;
    REQUIRE("reopen",git_repository_open(&repo,path("repo")));
    REQUIRE("lookup",git_remote_lookup(&remote,repo,"origin"));remote_value("persisted",remote);DROP_REMOTE();
    CALL("duplicate",git_remote_create(&remote,repo,"origin","file:///replacement.git"));DROP_REMOTE();
    CALL("malformed",git_remote_create(&remote,repo,"bad name","file:///replacement.git"));DROP_REMOTE();
    REQUIRE("preserved",git_remote_lookup(&remote,repo,"origin"));remote_value("unchanged",remote);DROP_REMOTE();
    REQUIRE("temporary",git_remote_create_anonymous(&remote,repo,"file:///temporary.git"));remote_value("temp",remote);DROP_REMOTE();
    remote_list_value("before",repo);
    {git_strarray problems={0};REQUIRE("rename",git_remote_rename(&problems,repo,"origin","renamed"));git_strarray_dispose(&problems);}
    REQUIRE("renamed_lookup",git_remote_lookup(&remote,repo,"renamed"));remote_value("renamed",remote);DROP_REMOTE();
    ref_value("moved",repo,"refs/remotes/renamed/primary",1);ref_value("moved_other",repo,"refs/remotes/renamed/other",1);
    ref_value("old",repo,"refs/remotes/origin/primary",1);
    CALL("delete",git_remote_delete(repo,"renamed"));remote_list_value("after",repo);
    ref_value("deleted",repo,"refs/remotes/renamed/primary",1);ref_value("deleted_other",repo,"refs/remotes/renamed/other",1);
    CALL("gone",git_remote_lookup(&remote,repo,"renamed"));
    '''
    rows = remote_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'duplicate': (-4, None), 'malformed': (None, None),
                                'old': (-3, None), 'deleted': (-3, None), 'deleted_other': (-3, None), 'gone': (-3, None)})
    expected = [['refs/heads/*', 'refs/remotes/origin/*', 1, 0],
                ['refs/heads/local', 'refs/heads/published', 0, 1]]
    for key in ['persisted', 'unchanged']:
        assert rows[key]['url'] == str(source)
        assert rows[key]['pushurl'] == 'file:///alternate.git'
        assert sorted(rows[key]['specs']) == sorted(expected)
    assert rows['temp']['name'] is None
    assert rows['before']['names'] == ['origin']
    assert rows['renamed']['name'] == 'renamed'
    assert rows['renamed']['url'] == str(source)
    expected[0][1] = 'refs/remotes/renamed/*'
    assert sorted(rows['renamed']['specs']) == sorted(expected)
    assert rows['moved']['target'] == ids[-1] and rows['moved_other']['target'] == ids[1]
    assert rows['renamed']['pushurl'] == 'file:///alternate.git'
    assert rows['after']['names'] == []


def test_F17_T02(config_sdk, tmp_path):
    body = ''
    cases = [('+refs/heads/*:refs/remotes/up/*', 1, 'refs/heads/team/topic', 'refs/remotes/up/team/topic', 1),
             ('refs/heads/selected:refs/heads/published', 0, 'refs/heads/selected', 'refs/heads/published', 0)]
    for i, (spec, fetch, src, dst, force) in enumerate(cases):
        body += '''{git_refspec *s=NULL;git_buf b=GIT_BUF_INIT;
        REQUIRE("parse%d",git_refspec_parse(&s,%s,%d));
        start("spec%d");fputs(",\\"status\\":{\\"return_code\\":0,\\"error\\":null},\\"src\\":",stdout);helper_json_string(git_refspec_src(s));
        fputs(",\\"dst\\":",stdout);helper_json_string(git_refspec_dst(s));
        printf(",\\"force\\":%%d,\\"direction\\":%%d,\\"src_match\\":%%d,\\"dst_match\\":%%d,\\"miss\\":%%d}",git_refspec_force(s),git_refspec_direction(s),git_refspec_src_matches(s,%s),git_refspec_dst_matches(s,%s),git_refspec_src_matches(s,"refs/tags/unrelated"));
        REQUIRE("forward%d",git_refspec_transform(&b,s,%s));start("mapped%d");fputs(",\\"status\\":{\\"return_code\\":0,\\"error\\":null},\\"value\\":",stdout);helper_json_string(b.ptr);putchar('}');git_buf_dispose(&b);
        REQUIRE("reverse%d",git_refspec_rtransform(&b,s,%s));start("reversed%d");fputs(",\\"status\\":{\\"return_code\\":0,\\"error\\":null},\\"value\\":",stdout);helper_json_string(b.ptr);putchar('}');git_buf_dispose(&b);git_refspec_free(s);}
        ''' % (i, json.dumps(spec), fetch, i, json.dumps(src), json.dumps(dst), i, json.dumps(src), i, i, json.dumps(dst), i)
    rows = remote_probe(config_sdk, tmp_path, body)
    check_config(rows)
    for i, (spec, fetch, src, dst, force) in enumerate(cases):
        row = rows['spec%d' % i]
        a, b = spec.lstrip('+').split(':')
        assert (row['src'], row['dst'], row['force'], row['direction']) == (a, b, force, 0 if fetch else 1)
        assert (row['src_match'], row['dst_match'], row['miss']) == (1, 1, 0)
        assert rows['mapped%d' % i]['value'] == dst
        assert rows['reversed%d' % i]['value'] == src


def test_F17_T03(config_sdk, tmp_path):
    source, ids, _, content = remote_fixture(tmp_path)
    repo = fixture_repository(tmp_path)
    body = 'REQUIRE("open",git_repository_open(&repo,path("repo")));REQUIRE("remote",git_remote_create_anonymous(&remote,repo,' + json.dumps(str(source)) + '));' + fetch_call(specs=['refs/heads/primary'], tags='GIT_REMOTE_DOWNLOAD_TAGS_NONE')
    body += content_calls(ids) + 'ref_list("refs",repo,0);'
    body += '''{git_refspec *s=NULL;git_buf b=GIT_BUF_INIT;
    CALL("wildcards",git_refspec_parse(&s,"refs/heads/*:refs/remotes/fixed",1));git_refspec_free(s);s=NULL;
    CALL("bad_destination",git_refspec_parse(&s,"refs/heads/primary:refs/heads/bad..name",1));git_refspec_free(s);s=NULL;
    REQUIRE("valid",git_refspec_parse(&s,"refs/heads/*:refs/remotes/o/*",1));
    CALL("nonmatching",git_refspec_transform(&b,s,"refs/tags/unrelated"));git_buf_dispose(&b);git_refspec_free(s);}
    '''
    rows = remote_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'refs': (-31, None), 'wildcards': (None, None),
                                'bad_destination': (None, None), 'nonmatching': (None, None)})
    assert rows['refs']['entries'] == []
    for i, oid in enumerate(ids):
        assert binary_value(rows['content%d' % i]['data']) == content[oid]
    # An omitted push source must perform a real deletion at the receiver.
    rows = remote_probe(config_sdk, tmp_path, open_remote(source, name='delete') + push_call([':refs/heads/other']))
    check_config(rows)
    assert rows['push0']['name'] == 'refs/heads/other' and rows['push0']['rejection'] is None
    assert object_git(tmp_path, source, 'for-each-ref', '--format=%(refname)', 'refs/heads/other') == b''


def test_F17_T04(config_sdk, tmp_path):
    source, ids, orphan, _ = remote_fixture(tmp_path)
    for chunked in (False, True):
        with transport_servers(tmp_path, chunked=chunked) as urls:
            locations = [str(source), urls['git'] + '/source.git', urls['http'] + '/source.git'] if not chunked else [urls['http'] + '/source.git']
            for i, url in enumerate(locations):
                name = 'dest%d%d' % (chunked, i)
                fixture_repository(tmp_path, name)
                rows = remote_probe(config_sdk, tmp_path, open_remote(url, repo=name) + '''
                REQUIRE("connect",git_remote_connect(remote,GIT_DIRECTION_FETCH,NULL,NULL,NULL));
                advertisement("advertisement",remote);CALL("disconnect",git_remote_disconnect(remote));''')
                check_config(rows)
                ads = {name: (oid, sym) for name, oid, sym in rows['advertisement']['heads']}
                assert ads['HEAD'] == (ids[-1], 'refs/heads/primary')
                for name, oid in [('refs/heads/primary', ids[-1]), ('refs/heads/other', ids[1]),
                                  ('refs/tags/reachable', ids[2]), ('refs/tags/disconnected', orphan)]:
                    assert ads[name][0] == oid
                assert rows['format']['value'] == 1  # public GIT_OID_SHA1


def test_F17_T05(config_sdk, tmp_path):
    source, ids, orphan, _ = remote_fixture(tmp_path)
    fixture_repository(tmp_path)
    def observe():
        return remote_probe(config_sdk, tmp_path, open_remote(source) + '''
        REQUIRE("connect",git_remote_connect(remote,GIT_DIRECTION_FETCH,NULL,NULL,NULL));
        advertisement("advertisement",remote);default_value("default",remote);''')
    rows = observe(); check_config(rows)
    assert rows['default']['value'] == 'refs/heads/primary'
    # New handles use temporary remotes so each independent advertisement can be read.
    object_git(tmp_path, tmp_path / 'repo', 'remote', 'remove', 'origin')
    object_git(tmp_path, source, 'update-ref', '--no-deref', 'HEAD', ids[-1])
    object_git(tmp_path, source, 'update-ref', 'refs/heads/zpreferred', ids[-1])
    object_git(tmp_path, tmp_path / 'repo', 'config', 'init.defaultBranch', 'zpreferred')
    rows = observe(); check_config(rows)
    assert rows['default']['value'] == 'refs/heads/zpreferred'
    object_git(tmp_path, tmp_path / 'repo', 'remote', 'remove', 'origin')
    object_git(tmp_path, tmp_path / 'repo', 'config', 'init.defaultBranch', 'absent')
    rows = observe(); check_config(rows)
    candidates = [n for n, oid, _ in rows['advertisement']['heads'] if n.startswith('refs/heads/') and oid == ids[-1]]
    assert rows['default']['value'] == candidates[0]
    for head in [orphan, None]:
        object_git(tmp_path, tmp_path / 'repo', 'remote', 'remove', 'origin')
        if head:
            object_git(tmp_path, source, 'update-ref', '--no-deref', 'HEAD', head)
        else:
            # An unborn symbolic HEAD leaves advertised branches without HEAD.
            object_git(tmp_path, source, 'symbolic-ref', 'HEAD', 'refs/heads/unborn')
        rows = observe(); check_config(rows, failures={'default': (-3, None)})


def test_F17_T06(config_sdk, tmp_path):
    source, ids, _, content = remote_fixture(tmp_path)
    for supplied in (False, True):
        name = 'selected' if supplied else 'configured'
        fixture_repository(tmp_path, name)
        body = open_remote(source, repo=name)
        body += fetch_call(specs=['refs/heads/other:refs/remotes/custom/chosen'] if supplied else None)
        target = 'refs/remotes/custom/chosen' if supplied else 'refs/remotes/origin/primary'
        selected = ids[:2] if supplied else ids
        body += 'ref_value("selected",repo,%s,1);' % json.dumps(target)
        body += 'ref_value("unrequested",repo,%s,1);' % json.dumps('refs/remotes/origin/primary' if supplied else 'refs/remotes/custom/chosen')
        body += content_calls(selected)
        rows = remote_probe(config_sdk, tmp_path, body)
        check_config(rows, failures={'unrequested': (-3, None)})
        assert rows['selected']['target'] == selected[-1]
        for i, oid in enumerate(selected):
            assert binary_value(rows['content%d' % i]['data']) == content[oid]


def test_F17_T07(config_sdk, tmp_path):
    source, ids, orphan, _ = remote_fixture(tmp_path)
    with transport_servers(tmp_path) as urls:
        for mode, tags, extra in [('default', None, []), ('all', 'GIT_REMOTE_DOWNLOAD_TAGS_ALL', []),
                                  ('selected', 'GIT_REMOTE_DOWNLOAD_TAGS_NONE', ['refs/tags/disconnected:refs/tags/chosen'])]:
            fixture_repository(tmp_path, mode)
            body = open_remote(urls['git'] + '/source.git', repo=mode) + fetch_call(specs=['refs/heads/primary:refs/remotes/origin/primary'] + extra, tags=tags)
            for label, name in [('reachable', 'reachable'), ('disconnected', 'disconnected'), ('chosen', 'chosen')]:
                body += 'ref_value(%s,repo,%s,1);' % (json.dumps(label), json.dumps('refs/tags/' + name))
            expected = {'default': {'reachable': ids[2]}, 'all': {'reachable': ids[2], 'disconnected': orphan},
                        'selected': {'chosen': orphan}}[mode]
            body += content_calls(expected.values())
            rows = remote_probe(config_sdk, tmp_path, body)
            check_config(rows, failures={k: (-3, None) for k in ['reachable', 'disconnected', 'chosen'] if k not in expected})
            for k, oid in expected.items():
                assert rows[k]['target'] == oid
    for name in ['keep', 'prune']:
        fixture_repository(tmp_path, name)
        rows = remote_probe(config_sdk, tmp_path, open_remote(source, repo=name) + fetch_call() + 'ref_value("live",repo,"refs/remotes/origin/other",1);')
        check_config(rows); assert rows['live']['target'] == ids[1]
        object_git(tmp_path, tmp_path / name, 'update-ref', 'refs/remotes/manual/keep', ids[0])
    object_git(tmp_path, source, 'update-ref', '-d', 'refs/heads/other')
    for name in ['keep', 'prune']:
        body = 'REQUIRE("open",git_repository_open(&repo,path(%s)));REQUIRE("remote",git_remote_lookup(&remote,repo,"origin"));' % json.dumps(name)
        body += fetch_call(prune=name == 'prune') + 'ref_value("stale",repo,"refs/remotes/origin/other",1);ref_value("current",repo,"refs/remotes/origin/primary",1);'
        body += 'ref_value("unmapped",repo,"refs/remotes/manual/keep",1);'
        rows = remote_probe(config_sdk, tmp_path, body)
        assert rows['unmapped']['target'] == ids[0]
        check_config(rows, failures={'stale': (-3, None)} if name == 'prune' else {})
        if name == 'keep':
            assert rows['stale']['target'] == ids[1]
        assert rows['current']['target'] == ids[-1]


def test_F17_T08(config_sdk, tmp_path):
    source, ids, _, _ = remote_fixture(tmp_path)
    with transport_servers(tmp_path) as urls:
        for protocol in ['git', 'http']:
            fixture_repository(tmp_path, protocol)
            body = open_remote(urls[protocol] + '/source.git', repo=protocol)
            spec = ['refs/heads/primary:refs/remotes/origin/primary']
            for label, depth in [('two', 2), ('four', 4), ('complete', 'GIT_FETCH_DEPTH_UNSHALLOW')]:
                body += fetch_call(label, spec, depth=depth, tags='GIT_REMOTE_DOWNLOAD_TAGS_NONE')
                body += 'transfer_history_value(%s,repo,"refs/remotes/origin/primary");' % json.dumps(label + '_history')
            rows = remote_probe(config_sdk, tmp_path, body)
            check_config(rows, failures={k + '_history': (-31, None) for k in ['two', 'four', 'complete']})
            for label, count in [('two', 2), ('four', 4), ('complete', 5)]:
                row = rows[label + '_history']
                assert set(row['ids']) == set(ids[-count:])
                assert row['shallow'] == int(count < 5)
            name = protocol + '_full'; fixture_repository(tmp_path, name)
            rows = remote_probe(config_sdk, tmp_path, open_remote(urls[protocol] + '/source.git', repo=name) + fetch_call(specs=spec) + 'transfer_history_value("history",repo,"refs/remotes/origin/primary");')
            check_config(rows, failures={'history': (-31, None)})
            assert set(rows['history']['ids']) == set(ids) and rows['history']['shallow'] == 0


def test_F17_T09(config_sdk, tmp_path):
    source, ids, _, content = remote_fixture(tmp_path)
    receiver = fixture_repository(tmp_path, 'receiver.git', bare=True)
    def pushed(spec, label='push'):
        body = 'REQUIRE("open",git_repository_open(&repo,path("source.git")));REQUIRE("remote",git_remote_create_anonymous(&remote,repo,%s));' % json.dumps(str(receiver))
        return remote_probe(config_sdk, tmp_path, body + push_call([spec], label))
    for oid in [ids[0], ids[-1]]:
        rows = pushed(oid + ':refs/heads/published');check_config(rows)
        assert rows['push0']['rejection'] is None and rows['push0']['name'] == 'refs/heads/published'
        assert object_git(tmp_path, receiver, 'rev-parse', 'refs/heads/published').decode().strip() == oid
        assert object_git(tmp_path, receiver, 'cat-file', '-t', oid) == b'commit\n'
    rows = pushed(ids[1] + ':refs/heads/published')
    # The refusal fails the whole call with the non-fast-forward status, or arrives as this destination's rejection.
    check_config({k: r for k, r in rows.items() if k != 'push'})
    reports = [r for k, r in rows.items() if k.startswith('push') and 'rejection' in r]
    if rows['push']['status']['return_code'] == 0:
        assert len(reports) == 1 and reports[0]['name'] == 'refs/heads/published', rows
        assert reports[0]['rejection'] is not None, rows
    else:
        assert rows['push']['status']['return_code'] == -11, rows
        assert rows['push']['status']['error'] is not None, rows
    assert object_git(tmp_path, receiver, 'rev-parse', 'refs/heads/published').decode().strip() == ids[-1]
    rows = pushed('+' + ids[1] + ':refs/heads/published');check_config(rows)
    assert object_git(tmp_path, receiver, 'rev-parse', 'refs/heads/published').decode().strip() == ids[1]
    rows = pushed(':refs/heads/published');check_config(rows)
    assert object_git(tmp_path, receiver, 'for-each-ref', '--format=%(refname)', 'refs/heads/published') == b''
    nonbare = fixture_repository(tmp_path, 'nonbare')
    body = 'REQUIRE("open",git_repository_open(&repo,path("source.git")));REQUIRE("remote",git_remote_create_anonymous(&remote,repo,%s));' % json.dumps(str(nonbare))
    rows = remote_probe(config_sdk, tmp_path, body + push_call(['refs/heads/primary:refs/heads/new']))
    check_config(rows, failures={'push': (None, None)})
    assert object_git(tmp_path, nonbare, 'for-each-ref', '--format=%(refname)', 'refs/heads/new') == b''
    network = fixture_repository(tmp_path, 'network.git', bare=True)
    hook = network / 'hooks/update'; hook.parent.mkdir(exist_ok=True); hook.write_text('#!/bin/sh\ncase "$1" in refs/heads/rejected) exit 1;; *) exit 0;; esac\n');hook.chmod(0o755)
    with transport_servers(tmp_path) as urls:
        body = 'REQUIRE("open",git_repository_open(&repo,path("source.git")));REQUIRE("remote",git_remote_create_anonymous(&remote,repo,%s));' % json.dumps(urls['git'] + '/network.git')
        rows = remote_probe(config_sdk, tmp_path, body + push_call(['refs/heads/primary:refs/heads/accepted', 'refs/heads/other:refs/heads/rejected']))
    check_config({k: r for k, r in rows.items() if k != 'push'})
    assert rows['push']['status']['return_code'] <= 0
    if rows['push']['status']['return_code'] < 0:
        assert rows['push']['status']['error'] is not None
    reports = [r for k, r in rows.items() if k.startswith('push') and 'rejection' in r]
    assert len(reports) == 2
    outcomes = {r['name']: r['rejection'] for k, r in rows.items() if k.startswith('push') and 'rejection' in r}
    assert set(outcomes) == {'refs/heads/accepted', 'refs/heads/rejected'}
    assert outcomes['refs/heads/accepted'] is None and outcomes['refs/heads/rejected'] is not None
    assert object_git(tmp_path, network, 'rev-parse', 'refs/heads/accepted').decode().strip() == ids[-1]
    assert object_git(tmp_path, network, 'for-each-ref', '--format=%(refname)', 'refs/heads/rejected') == b''


    for oid in ids:
        assert object_git(tmp_path, network, 'show', oid + ':content') == content[oid]


def test_F17_T10(config_sdk, tmp_path):
    source, ids, orphan, content = remote_fixture(tmp_path)
    with transport_servers(tmp_path) as urls:
        clone_url = urls['git'] + '/source.git'
        for name, bare, branch, disabled in [('ordinary', False, None, False), ('bare', True, None, False),
                                             ('selected', False, 'other', False), ('nocheckout', False, None, True)]:
            body = '{git_clone_options o=GIT_CLONE_OPTIONS_INIT;'
            body += 'o.bare=%d;' % bare
            if branch:
                body += 'o.checkout_branch=' + json.dumps(branch) + ';'
            if disabled:
                body += 'o.checkout_opts.checkout_strategy=GIT_CHECKOUT_NONE;'
            body += 'REQUIRE("clone",git_clone(&repo,%s,path(%s),&o));}' % (json.dumps(clone_url), json.dumps(name))
            body += 'git_repository_free(repo);repo=NULL;REQUIRE("reopen",git_repository_open(&repo,path(%s)));' % json.dumps(name)
            body += '''REQUIRE("remote",git_remote_lookup(&remote,repo,"origin"));remote_value("configuration",remote);
            start("state");printf(",\\"status\\":{\\"return_code\\":0,\\"error\\":null},\\"bare\\":%d}",git_repository_is_bare(repo));
            ref_value("head",repo,"HEAD",0);ref_value("tip",repo,"HEAD",1);
            ref_value("reachable",repo,"refs/tags/reachable",1);ref_value("disconnected",repo,"refs/tags/disconnected",1);
            '''
            if not bare:
                body += '{git_reference *r=NULL;REQUIRE("branch",git_repository_head(&r,repo));upstream_value("upstream",r);git_reference_free(r);}'
            body += content_calls([ids[-1], orphan]) + 'transfer_history_value("history",repo,"HEAD");'
            rows = remote_probe(config_sdk, tmp_path, body);check_config(rows, failures={'history': (-31, None)})
            assert set(rows['history']['ids']) == set(ids[:2] if branch else ids)
            assert rows['history']['shallow'] == 0
            assert rows['state']['bare'] == int(bare)
            selected = 'other' if branch else 'primary'; tip = ids[1] if branch else ids[-1]
            assert rows['head']['target'] == 'refs/heads/' + selected
            assert rows['tip']['target'] == tip
            assert rows['reachable']['target'] == ids[2] and rows['disconnected']['target'] == orphan
            assert rows['configuration']['url'] == clone_url
            if not bare:
                assert rows['upstream']['name'] == 'refs/remotes/origin/' + selected
                assert rows['upstream']['target'] == tip
            assert binary_value(rows['content0']['data']) == content[ids[-1]]
            assert binary_value(rows['content1']['data']) == b'disconnected tagged content\n'
            if not bare and not disabled:
                assert (tmp_path / name / 'content').read_bytes() == content[tip]
            if disabled:
                assert not (tmp_path / name / 'content').exists()


def test_F17_T11(config_sdk, tmp_path):
    source, ids, _, content = remote_fixture(tmp_path)
    occupied = tmp_path / 'occupied';occupied.mkdir();(occupied / 'sentinel').write_bytes(b'preserve me\n')
    empty = tmp_path / 'empty';empty.mkdir()
    body = 'REQUIRE("baseline",git_clone(&repo,%s,path("empty"),NULL));git_repository_free(repo);repo=NULL;' % json.dumps(str(source))
    body += 'CALL("occupied",git_clone(&repo,%s,path("occupied"),NULL));git_repository_free(repo);repo=NULL;' % json.dumps(str(source))
    body += '{git_clone_options o=GIT_CLONE_OPTIONS_INIT;o.checkout_branch="absent";CALL("missing",git_clone(&repo,%s,path("missing"),&o));}' % json.dumps(str(source))
    rows = remote_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'occupied': (-4, None), 'missing': (-3, None)})
    assert (empty / 'content').read_bytes() == content[ids[-1]]
    assert {p.name: p.read_bytes() for p in occupied.iterdir()} == {'sentinel': b'preserve me\n'}


def test_F17_T12(config_sdk, tmp_path):
    source, ids, _, content = remote_fixture(tmp_path)
    fixture_repository(tmp_path)
    with transport_servers(tmp_path, chunked=True) as urls:
        body = open_remote(urls['http'] + '/source.git')
        body += fetch_call(specs=['refs/heads/primary:refs/remotes/origin/primary'], tags='GIT_REMOTE_DOWNLOAD_TAGS_NONE', callbacks=True)
        body += 'transfer_stats("stats",remote);ref_value("tip",repo,"refs/remotes/origin/primary",1);' + content_calls(ids)
        rows = remote_probe(config_sdk, tmp_path, body)
        pack = served_pack(urls['responses'])
        wire_bytes = sum(len(v) for p, v in urls['responses'] if p.endswith('/git-upload-pack'))
    check_config(rows)
    stats = rows['stats']
    # The independent selected graph has one distinct commit/tree/blob per generation.
    count = int(object_git(tmp_path, source, 'rev-list', '--objects', 'refs/heads/primary', '--no-object-names').count(b'\n'))
    pack_objects = int.from_bytes(pack[8:12], 'big')
    assert pack_objects >= count
    assert stats['objects'] == stats['total'] == pack_objects
    assert stats['calls'] > 0 and stats['bytes'] > 0
    assert 0 <= stats['last_objects'] <= stats['objects']
    assert 0 <= stats['last_bytes'] <= stats['bytes']
    # Observe the bytes sent by the independent server, regardless of local storage.
    assert len(pack) <= stats['bytes'] <= wire_bytes
    changes = [r for k, r in rows.items() if k.startswith('change')]
    assert {(r['name'], r['old'], r['new']) for r in changes} == {('refs/remotes/origin/primary', '0' * 40, ids[-1])}
    assert rows['tip']['target'] == ids[-1]
    for i, oid in enumerate(ids):
        assert binary_value(rows['content%d' % i]['data']) == content[oid]


    large = b''.join(hashlib.sha256(str(i).encode()).digest() for i in range(2048))
    tree = snapshot_tree(tmp_path, source, [('content', seed_object(tmp_path, source, 'blob', large), 0o100644)])
    newer = object_git(tmp_path, source, 'commit-tree', tree, '-p', ids[-1], input=b'new tip\n').decode().strip()
    object_git(tmp_path, source, 'update-ref', 'refs/heads/primary', newer)
    with transport_servers(tmp_path) as urls:
        # Reuse the established tracking state with a newly opened remote.
        object_git(tmp_path, tmp_path / 'repo', 'remote', 'set-url', 'origin', urls['http'] + '/source.git')
        body = 'REQUIRE("open",git_repository_open(&repo,path("repo")));REQUIRE("remote",git_remote_lookup(&remote,repo,"origin"));'
        body += fetch_call(specs=['refs/heads/primary:refs/remotes/origin/primary'], tags='GIT_REMOTE_DOWNLOAD_TAGS_NONE', callbacks=True)
        body += content_calls([newer]) + 'ref_value("updated",repo,"refs/remotes/origin/primary",1);transfer_stats("stats",remote);'
        rows = remote_probe(config_sdk, tmp_path, body)
        second_pack = served_pack(urls['responses'])
        second_wire = sum(len(v) for p, v in urls['responses'] if p.endswith('/git-upload-pack'))
    check_config(rows)
    assert len(second_pack) <= rows['stats']['bytes'] <= second_wire
    second_objects = int.from_bytes(second_pack[8:12], 'big')
    assert second_objects >= 3
    assert rows['stats']['objects'] == rows['stats']['total'] == second_objects
    assert 0 <= rows['stats']['last_objects'] <= second_objects
    assert 0 <= rows['stats']['last_bytes'] <= rows['stats']['bytes']
    changes = [r for k, r in rows.items() if k.startswith('change')]
    assert {(r['name'], r['old'], r['new']) for r in changes} == {('refs/remotes/origin/primary', ids[-1], newer)}
    assert rows['updated']['target'] == newer
    assert binary_value(rows['content0']['data']) == large


def test_F17_T13(config_sdk, tmp_path):
    source, ids, _, _ = remote_fixture(tmp_path)
    with transport_servers(tmp_path) as urls:
        for cancel in (False, True):
            name = 'cancelled' if cancel else 'baseline';fixture_repository(tmp_path, name)
            body = open_remote(urls['git'] + '/source.git', repo=name) + 'cancel_transfer=%d;' % cancel
            body += fetch_call(specs=['refs/heads/primary:refs/remotes/origin/primary'], callbacks=True)
            rows = remote_probe(config_sdk, tmp_path, body)
            check_config(rows, failures={'fetch': (-7, None)} if cancel else {})
            if not cancel:
                assert any(r.get('new') == ids[-1] for r in rows.values())
    fixture_repository(tmp_path, 'access')
    rows = remote_probe(config_sdk, tmp_path, open_remote(tmp_path / 'absent.git', repo='access') + fetch_call())
    check_config(rows, failures={'fetch': (None, None)})
    assert rows['fetch']['status']['error'] is not None
    # Reserve, but do not listen on, a loopback port so connection refusal is deterministic.
    with socket.socket() as closed:
        closed.bind(('127.0.0.1', 0));port = closed.getsockname()[1]
        fixture_repository(tmp_path, 'connection')
        rows = remote_probe(config_sdk, tmp_path, open_remote('git://127.0.0.1:%d/source.git' % port, repo='connection') + fetch_call())
    check_config(rows, failures={'fetch': (None, None)})
    assert rows['fetch']['status']['error'] is not None
