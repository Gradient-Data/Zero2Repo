# feature: F18
"""Independent bundle fixtures and ordinary public remote observations."""
import hashlib
import json
import struct
import zlib
from F02_helpers import fixture_repository
from F04_helpers import object_identity, object_git
from F17_helpers import remote_probe, open_remote, fetch_call


def bundle_seed_object(root, repo, kind, data, algorithm):
    # F04's seed_object is intentionally SHA-1-only; retain its shared Git
    # fixture driver while supplying the format-aware independent oracle.
    oid = object_git(root, repo, 'hash-object', '-w', '--stdin', '-t', kind, input=data).decode().strip()
    assert oid == object_identity(kind, data, algorithm)
    return oid


def bundle_fixture(root, algorithm='sha1', incremental=False):
    root.mkdir(parents=True, exist_ok=True)
    source = fixture_repository(root, 'source', bare=True, extra=('--object-format=' + algorithm,))
    manifest = {}
    def add(kind, data):
        oid = object_identity(kind, data, algorithm)
        assert bundle_seed_object(root, source, kind, data, algorithm) == oid
        manifest[oid] = ({'blob': 3, 'tree': 2, 'commit': 1}[kind], data)
        return oid
    def commit(text, parent=None):
        bid = add('blob', text)
        tid = add('tree', b'100644 content\0' + bytes.fromhex(bid))
        return add('commit', (f'tree {tid}\n' + (f'parent {parent}\n' if parent else '') +
            'author Bundle Author <a@example.invalid> 1700000000 +0000\n'
            'committer Bundle Author <a@example.invalid> 1700000000 +0000\n\n').encode() + text.hex().encode() + b'\n')
    base = commit(b'base content\n')
    base_manifest = dict(manifest)
    tip = commit(b'updated binary content\x00\xff\n', base)
    other = commit(b'disconnected content\n')
    packed = {k: v for k, v in manifest.items() if not incremental or k not in base_manifest}
    pack = b'PACK' + struct.pack('>II', 2, len(packed))
    for kind, data in packed.values():
        n = len(data); header = bytearray([(kind << 4) | (n & 15)]); n >>= 4
        while n:
            header[-1] |= 128; header.append(n & 127); n >>= 7
        pack += header + zlib.compress(data)
    pack += hashlib.new(algorithm, pack).digest()
    refs = [('refs/heads/zeta', other), ('refs/heads/main', tip), ('HEAD', tip)]
    return dict(source=source, algorithm=algorithm, base=base, base_manifest=base_manifest,
                tip=tip, other=other, packed=packed, refs=refs, pack=pack,
                prerequisites=[base] if incremental else [])


def write_bundle(root, fixture, name='source.data', version=3, declaration=True,
                 refs=None, capabilities=(), pack=None, prerequisites=None):
    f = fixture
    header = f'# v{version} git bundle\n'
    if declaration:
        header += '@object-format=' + f['algorithm'] + '\n'
    header += ''.join('@' + c + '\n' for c in capabilities)
    header += ''.join('-' + oid + ' prerequisite\n' for oid in
                      (f['prerequisites'] if prerequisites is None else prerequisites))
    header += ''.join(oid + ' ' + ref + '\n' for ref, oid in (f['refs'] if refs is None else refs)) + '\n'
    path = root / name
    path.write_bytes(header.encode() + (f['pack'] if pack is None else pack))
    return path


def bundle_destination(root, f, name='repo', objects=None):
    repo = fixture_repository(root, name, bare=True, extra=('--object-format=' + f['algorithm'],))
    for oid, (kind, data) in (objects or {}).items():
        assert bundle_seed_object(root, repo, {1: 'commit', 2: 'tree', 3: 'blob'}[kind], data, f['algorithm']) == oid
    return repo


BUNDLE_SPEC = ['+refs/heads/main:refs/remotes/origin/chosen']
BUNDLE_REFS = ('ref_value("selected",repo,"refs/remotes/origin/chosen",1);'
               'ref_value("unselected",repo,"refs/remotes/origin/zeta",1);')


def bundle_reads(f, prefix='read'):
    return 'REQUIRE("odb",git_repository_odb(&odb,repo));' + ''.join(
        'require_oid(&oid,%s,git_repository_oid_type(repo));odb_read_value(%s,odb,&oid);' %
        (json.dumps(oid), json.dumps(prefix + str(i))) for i, oid in enumerate(f['packed']))


_BUNDLE_CANCEL = r'''
static git_remote *bundle_stop_remote;
static int bundle_cancel_mode;
static int bundle_progress(const git_indexer_progress *p,void *payload) {
 if(bundle_cancel_mode==2){int rc=git_remote_stop(bundle_stop_remote);if(rc)return rc;}
 return bundle_cancel_mode==1?GIT_EUSER:0;
}
'''


def cancellation_probe(sdk, root, body):
    # remote_probe owns all shared support; append only this feature's callback.
    from F04_helpers import object_probe
    from F06_helpers import _COMMIT_SUPPORT
    from F07_helpers import _REFERENCE_SUPPORT
    from F17_helpers import _REMOTE_SUPPORT
    return object_probe(sdk, root, 'git_remote *remote=NULL;' + body + '\nDROP_REMOTE();',
                        _COMMIT_SUPPORT + _REFERENCE_SUPPORT + _REMOTE_SUPPORT + _BUNDLE_CANCEL)
