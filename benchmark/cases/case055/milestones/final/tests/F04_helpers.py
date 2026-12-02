# feature: F04
"""Object fixtures and public-API observations; no product transform as oracle."""
import hashlib
import json
import struct
import secrets
import zlib
from F01_helpers import _CONFIG_SUPPORT
from _helpers import run_probe, isolated_environment, git_fixture, binary_value


def object_identity(kind, data, algorithm='sha1'):
    # Independent published Git framing plus FIPS hash, not a library round trip.
    return hashlib.new(algorithm, kind.encode() + b' ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def object_c_bytes(data):
    return '"' + ''.join('\\%03o' % b for b in data) + '"'


def object_git(root, repo, *args, input=None):
    return git_fixture('git', list(args), root=root, repository=repo, input=input).stdout


def seed_object(root, repo, kind, data):
    oid = object_git(root, repo, 'hash-object', '-w', '--stdin', '-t', kind, input=data).decode().strip()
    assert oid == object_identity(kind, data)
    return oid


def object_manifest(root, repo):
    # Generate before storing: every short-prefix success below must remain
    # unambiguous, including when the deliberate collision pair is added.
    reserved = collision_objects()[0][0][:4]
    for _ in range(64):
        blob = b'object payload\x00with binary\xff\n' + secrets.token_bytes(8193 + secrets.randbelow(4096))
        bid = object_identity('blob', blob)
        tree = b'100644 payload\0' + bytes.fromhex(bid)
        tid = object_identity('tree', tree)
        commit = (f'tree {tid}\nauthor Object Author <a@example.invalid> 1700000000 +0000\n'
                  'committer Object Committer <c@example.invalid> 1700000000 +0000\n\nrecord\n').encode()
        cid = object_identity('commit', commit)
        tag = (f'object {cid}\ntype commit\ntag release\ntagger Tag Author <t@example.invalid> 1700000001 +0000\n\nannotated\n').encode()
        aid = object_identity('tag', tag)
        manifest = {bid: (3, blob), tid: (2, tree), cid: (1, commit), aid: (4, tag)}
        prefixes = {oid[:4] for oid in manifest}
        if len(manifest) == len(prefixes) == 4 and reserved not in prefixes:
            break
    else:
        raise AssertionError('bounded independent unique-prefix fixture failed')
    for oid, (kind, data) in manifest.items():
        assert seed_object(root, repo, {1: 'commit', 2: 'tree', 3: 'blob', 4: 'tag'}[kind], data) == oid
    return manifest


_OBJECT_SUPPORT = r'''
static void oid_value(const char *label, const git_oid *oid) {
    char text[GIT_OID_MAX_HEXSIZE+1]; git_oid_tostr(text,sizeof(text),oid);
    start(label); fputs(",\"status\":{\"return_code\":0,\"error\":null},\"value\":",stdout);
    helper_json_string(text); putchar('}');
}
static void odb_read_value(const char *label, git_odb *odb, const git_oid *oid) {
    git_odb_object *o=NULL; int rc=git_odb_read(&o,odb,oid);
    start(label); fputs(",\"status\":",stdout); helper_capture_status(rc);
    if (!rc) {printf(",\"kind\":%d,\"data\":",git_odb_object_type(o));
        helper_json_bytes(git_odb_object_data(o),git_odb_object_size(o));}
    putchar('}'); git_odb_object_free(o);
}
static void lookup_value(const char *label, git_repository *repo, const git_oid *oid, size_t n, git_object_t kind) {
    git_object *o=NULL;
    int rc=n ? git_object_lookup_prefix(&o,repo,oid,n,kind) : git_object_lookup(&o,repo,oid,kind);
    start(label); fputs(",\"status\":",stdout);helper_capture_status(rc);
    if(!rc) {char text[GIT_OID_MAX_HEXSIZE+1];git_oid_tostr(text,sizeof(text),git_object_id(o));
        fputs(",\"oid\":",stdout);helper_json_string(text);printf(",\"kind\":%d",git_object_type(o));}
    putchar('}');git_object_free(o);
}
static void require_oid(git_oid *out,const char *text,git_oid_t type) {
 int rc=git_oid_from_string(out,text,type);
 if(rc!=0){fprintf(stderr,"identity setup failed with status %d\n",rc);exit(125);}
}
#define OID(text) require_oid(&oid,(text),GIT_OID_SHA1)
#define REQUIRE(label, expr) do {int rr=(expr);status(label,rr);if(rr<0) goto done;}while(0)
'''


def object_probe(sdk, root_path, body, support='', *, threads=False):
    source = _CONFIG_SUPPORT + _OBJECT_SUPPORT + support + r'''
int probe_main(int argc,char **argv) {
    git_repository *repo=NULL;git_odb *odb=NULL;git_oid oid;
    git_object *obj=NULL;git_buf buf=GIT_BUF_INIT;
    root=argv[1];putchar('[');
''' + body + r'''
done:
    git_buf_dispose(&buf);git_object_free(obj);git_odb_free(odb);git_repository_free(repo);
    putchar(']');return 0;
}
'''
    rows = run_probe(sdk, source, [str(root_path)], env=isolated_environment(root_path),
                     ldflags=('-pthread',) if threads else ()).data
    assert len({r['label'] for r in rows}) == len(rows), rows
    return {r['label']: r for r in rows}


def read_object_calls(manifest, prefix='read'):
    return ''.join(f'OID("{oid}");odb_read_value("{prefix}{i}",odb,&oid);\n'
                   for i, oid in enumerate(manifest))


def check_object_rows(rows, manifest, prefix='read'):
    for i, (kind, data) in enumerate(manifest.values()):
        assert rows[f'{prefix}{i}']['kind'] == kind
        assert binary_value(rows[f'{prefix}{i}']['data']) == data


def collision_objects():
    seen = {}
    for i in range(20000):
        data = f'prefix collision candidate {i}\n'.encode()
        oid = object_identity('blob', data)
        if oid[:4] in seen:
            other = seen[oid[:4]]
            return [other, (oid, data)]
        seen[oid[:4]] = (oid, data)
    raise AssertionError('bounded independent collision fixture failed')


def thin_pack(base, result, base_oid):
    # A small independent Git REF_DELTA pack fixture. Delta inserts the entire
    # target, so it requires the base but does not rely on compressor heuristics.
    def varint(n):
        out = bytearray()
        while n >= 128:
            out.append((n & 127) | 128); n >>= 7
        out.append(n)
        return bytes(out)
    delta = varint(len(base)) + varint(len(result))
    for offset in range(0, len(result), 127):
        part = result[offset:offset+127]; delta += bytes([len(part)]) + part
    n = len(delta); header = bytearray([(7 << 4) | (n & 15)]); n >>= 4
    while n:
        header[-1] |= 128; header.append(n & 127); n >>= 7
    pack = b'PACK' + struct.pack('>II', 2, 1) + header + bytes.fromhex(base_oid) + zlib.compress(delta)
    return pack + hashlib.sha1(pack).digest()


INDEX_SUPPORT = r'''
static void ingest(const char *label,const char *pack_path,const char *out_path,git_odb *bases) {
    FILE *f=fopen(pack_path,"rb"); if(!f) exit(120);
    fseek(f,0,SEEK_END);long n=ftell(f);rewind(f);char *data=malloc(n);
    if(fread(data,1,n,f)!=(size_t)n)exit(120);fclose(f);
    git_indexer *idx=NULL;git_indexer_progress stats={0};
    git_indexer_options opts=GIT_INDEXER_OPTIONS_INIT;opts.odb=bases;
    int rc=git_indexer_new(&idx,out_path,&opts);
    if(!rc) rc=git_indexer_append(idx,data,n,&stats);
    if(!rc) rc=git_indexer_commit(idx,&stats);
    status(label,rc);git_indexer_free(idx);free(data);
}
'''
