# feature: F18
"""Acceptance of local Git bundles through ordinary remote operations."""
import json
import os
from F01_helpers import config_sdk, check_config
from F04_helpers import check_object_rows, object_git
from F17_helpers import remote_probe, open_remote, fetch_call
from F18_helpers import (bundle_fixture, write_bundle, bundle_destination, bundle_reads,
                         BUNDLE_SPEC, BUNDLE_REFS, cancellation_probe)


CONNECT = 'CALL("connect",git_remote_connect(remote,GIT_DIRECTION_FETCH,NULL,NULL,NULL));'


def test_F18_T01(config_sdk, tmp_path):
    for i, (algorithm, version, declaration, name) in enumerate([
            ('sha1', 2, False, 'noextension'), ('sha1', 3, False, 'arbitrary.txt'),
            ('sha1', 3, True, 'declared.data'), ('sha256', 3, True, 'sha256.txt')]):
        root = tmp_path / str(i)
        f = bundle_fixture(root, algorithm)
        bundle_destination(root, f)
        path = write_bundle(root, f, name, version, declaration)
        body = open_remote(path) + CONNECT + 'advertisement("refs",remote);'
        if version == 2:
            body += fetch_call(specs=BUNDLE_SPEC, tags='GIT_REMOTE_DOWNLOAD_TAGS_NONE')
            body += 'ref_value("selected",repo,"refs/remotes/origin/chosen",1);' + bundle_reads(f)
        rows = remote_probe(config_sdk, root, body)
        check_config(rows)
        assert rows['format']['value'] == (1 if algorithm == 'sha1' else 2)
        assert {n: oid for n, oid, _ in rows['refs']['heads']} == dict(f['refs'])
        if version == 2:
            assert rows['selected']['target'] == f['tip']
            check_object_rows(rows, f['packed'])


def test_F18_T02(config_sdk, tmp_path):
    for recorded_head in (True, False):
        root = tmp_path / str(recorded_head)
        f = bundle_fixture(root)
        refs = f['refs'] if recorded_head else f['refs'][:-1]
        path = write_bundle(root, f, refs=refs)
        expected = {(n, oid, None) for n, oid in refs}
        for disconnected in (False, True):
            name = 'dest' + str(disconnected)
            bundle_destination(root, f, name)
            body = open_remote(path, repo=name) + CONNECT
            if disconnected:
                body += 'CALL("disconnect",git_remote_disconnect(remote));'
            rows = remote_probe(config_sdk, root, body + 'advertisement("refs",remote);')
            check_config(rows)
            heads = rows['refs']['heads']
            assert len(heads) == len(expected)
            assert {tuple(h) for h in heads} == expected
            if recorded_head:
                assert heads[0] == ['HEAD', f['tip'], None]


def test_F18_T03(config_sdk, tmp_path):
    for algorithm, incremental in [('sha256', False), ('sha1', True)]:
        root = tmp_path / algorithm
        f = bundle_fixture(root, algorithm, incremental)
        bundle_destination(root, f, objects=f['base_manifest'] if incremental else None)
        specs = list(BUNDLE_SPEC)
        if incremental:
            f['refs'].insert(0, ('refs/heads/base', f['base']))
            specs.insert(0, 'refs/heads/base:refs/remotes/origin/base')
        path = write_bundle(root, f)
        rows = remote_probe(config_sdk, root, open_remote(path) +
                            fetch_call(specs=specs, tags='GIT_REMOTE_DOWNLOAD_TAGS_NONE') +
                            BUNDLE_REFS + ('ref_value("base",repo,"refs/remotes/origin/base",1);' if incremental else '') + bundle_reads(f))
        check_config(rows, failures={'unselected': (-3, None)})
        assert rows['selected']['target'] == f['tip']
        if incremental:
            assert rows['base']['target'] == f['base']
        check_object_rows(rows, f['packed'])


def test_F18_T04(config_sdk, tmp_path):
    for mode in ['missing', 'truncated', 'invalid']:
        root = tmp_path / mode
        f = bundle_fixture(root, incremental=mode == 'missing')
        repo = bundle_destination(root, f, objects={f['other']: f['packed'][f['other']]})
        object_git(root, repo, 'update-ref', 'refs/remotes/origin/chosen', f['other'])
        pack = f['pack'][:30] if mode == 'truncated' else b'not a pack' if mode == 'invalid' else None
        path = write_bundle(root, f, pack=pack)
        rows = remote_probe(config_sdk, root, open_remote(path) + fetch_call(specs=BUNDLE_SPEC) + BUNDLE_REFS)
        check_config(rows, failures={'fetch': (None, None), 'unselected': (-3, None)})
        assert rows['selected']['target'] == f['other']
        if mode == 'missing':
            assert rows['fetch']['status']['error']['klass'] == 9  # GIT_ERROR_ODB
            assert f['base'] in rows['fetch']['status']['error']['message'].lower()


def test_F18_T05(config_sdk, tmp_path):
    for mode in ['missing', 'damaged']:
        root = tmp_path / mode
        f = bundle_fixture(root, incremental=True)
        # Only the selected commit is present: its parent prerequisite is absent.
        bundle_destination(root, f, objects={f['tip']: f['packed'][f['tip']]})
        path = write_bundle(root, f, pack=b'broken unused pack' if mode == 'damaged' else None)
        rows = remote_probe(config_sdk, root, open_remote(path) +
                            fetch_call(specs=BUNDLE_SPEC, tags='GIT_REMOTE_DOWNLOAD_TAGS_NONE') + BUNDLE_REFS)
        check_config(rows, failures={'unselected': (-3, None)})
        assert rows['selected']['target'] == f['tip']


def test_F18_T06(config_sdk, tmp_path):
    for algorithm, other in [('sha1', 'sha256'), ('sha256', 'sha1')]:
        root = tmp_path / algorithm
        f = bundle_fixture(root, algorithm)
        foreign = dict(f, algorithm=other)
        bundle_destination(root, foreign)
        path = write_bundle(root, f)
        rows = remote_probe(config_sdk, root, open_remote(path) + fetch_call(specs=BUNDLE_SPEC) + BUNDLE_REFS)
        check_config(rows, failures={'fetch': (-1, 12), 'selected': (-3, None), 'unselected': (-3, None)})
        # The same source is usable in its matching format.
        bundle_destination(root, f, 'matching')
        rows = remote_probe(config_sdk, root, open_remote(path, repo='matching') +
                            fetch_call(specs=BUNDLE_SPEC) + BUNDLE_REFS)
        check_config(rows, failures={'unselected': (-3, None)})
        assert rows['selected']['target'] == f['tip']


def test_F18_T07(config_sdk, tmp_path):
    for mode in ['depth', 'unshallow', 'shallow']:
        root = tmp_path / mode
        f = bundle_fixture(root)
        repo = bundle_destination(root, f, objects=f['base_manifest'])
        object_git(root, repo, 'update-ref', 'refs/remotes/origin/chosen', f['base'])
        boundary = repo / 'shallow'
        if mode == 'shallow':
            boundary.write_text(f['base'] + '\n')
        path = write_bundle(root, f)
        rows = remote_probe(config_sdk, root, open_remote(path) +
                            fetch_call(specs=BUNDLE_SPEC, depth={'depth': 1, 'unshallow': 'GIT_FETCH_DEPTH_UNSHALLOW'}.get(mode)) +
                            BUNDLE_REFS)
        check_config(rows, failures={'fetch': (-39, 12), 'unselected': (-3, None)})
        assert rows['selected']['target'] == f['base']
        if mode == 'shallow':
            assert boundary.read_text().splitlines() == [f['base']]
        else:
            assert not boundary.exists()


def test_F18_T08(config_sdk, tmp_path):
    f = bundle_fixture(tmp_path)
    for i, (kind, caps, data) in enumerate([
            ('push', (), None), ('filter', ('filter=blob:none',), None),
            ('unknown', ('unrecognized',), None),
            ('malformed', (), b'# v2 git bundle\ninvalid reference\n\n'),
            ('ordinary', (), b'ordinary file\n')]):
        path = write_bundle(tmp_path, f, 'input%d' % i, capabilities=caps)
        if data is not None:
            path.write_bytes(data)
        name = 'dest%d' % i
        bundle_destination(tmp_path, f, name)
        call = CONNECT.replace('GIT_DIRECTION_FETCH', 'GIT_DIRECTION_PUSH') if kind == 'push' else CONNECT
        rows = remote_probe(config_sdk, tmp_path, open_remote(path, repo=name) + call)
        check_config(rows, failures={'connect': (-39, None) if data is None else (-1, 12)})


def test_F18_T09(config_sdk, tmp_path):
    assert os.geteuid() != 0, 'unreadable-source test requires the judge non-root user'
    f = bundle_fixture(tmp_path)
    path = write_bundle(tmp_path, f)
    for name in ['readable', 'denied']:
        bundle_destination(tmp_path, f, name)
    rows = remote_probe(config_sdk, tmp_path, open_remote(path, repo='readable') + CONNECT)
    check_config(rows)
    path.chmod(0)
    try:
        assert not os.access(path, os.R_OK), 'fixture permissions must deny reading'
        rows = remote_probe(config_sdk, tmp_path, open_remote(path, repo='denied') + CONNECT)
        check_config(rows, failures={'connect': (None, 2)})  # GIT_ERROR_OS
    finally:
        path.chmod(0o600)


def test_F18_T10(config_sdk, tmp_path):
    for mode in (1, 2, 3):
        root = tmp_path / str(mode)
        f = bundle_fixture(root)
        repo = bundle_destination(root, f, objects=f['base_manifest'])
        object_git(root, repo, 'update-ref', 'refs/remotes/origin/chosen', f['base'])
        path = write_bundle(root, f)
        body = open_remote(path) + 'bundle_stop_remote=remote;bundle_cancel_mode=%d;' % mode
        if mode == 3:
            body += CONNECT + 'REQUIRE("stop",git_remote_stop(remote));'
        body += '''{git_fetch_options o=GIT_FETCH_OPTIONS_INIT;
        o.callbacks.transfer_progress=bundle_progress;
        char *s="+refs/heads/main:refs/remotes/origin/chosen";git_strarray a={&s,1};
        CALL("cancelled",git_remote_fetch(remote,&a,&o,NULL));}
        ref_value("preserved",repo,"refs/remotes/origin/chosen",1);
        bundle_cancel_mode=0;'''
        body += fetch_call('retry', BUNDLE_SPEC) + BUNDLE_REFS + bundle_reads(f)
        rows = cancellation_probe(config_sdk, root, body)
        check_config(rows, failures={'cancelled': (-7, None), 'unselected': (-3, None)})
        assert rows['preserved']['target'] == f['base']
        assert rows['selected']['target'] == f['tip']
        check_object_rows(rows, f['packed'])
