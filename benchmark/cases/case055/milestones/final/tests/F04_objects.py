# feature: F04
"""Acceptance of Git object storage and exchange through public C entries."""
import zlib
from F01_helpers import config_sdk, check_config
from F02_helpers import fixture_repository
from F04_helpers import (object_identity, object_c_bytes, object_git, seed_object,
                         object_manifest, object_probe, read_object_calls,
                         check_object_rows, collision_objects, thin_pack, INDEX_SUPPORT)
from _helpers import binary_value, git_oracle

OPEN = 'REQUIRE("open",git_repository_open(&repo,path("repo")));\nREQUIRE("odb",git_repository_odb(&odb,repo));\n'


def test_F04_T01(config_sdk, tmp_path):
    source = fixture_repository(tmp_path, 'source', bare=True)
    manifest = object_manifest(tmp_path, source)
    repo = fixture_repository(tmp_path, bare=True)
    body = OPEN
    for i, (oid, (kind, data)) in enumerate(manifest.items()):
        body += f'REQUIRE("write{i}",git_odb_write(&oid,odb,{object_c_bytes(data)},{len(data)},{kind}));oid_value("id{i}",&oid);\n'
    body += 'git_odb_free(odb);odb=NULL;git_repository_free(repo);repo=NULL;\n' + OPEN.replace('"open"', '"reopen"').replace('"odb"', '"reodb"')
    rows = object_probe(config_sdk, tmp_path, body + read_object_calls(manifest))
    check_config(rows); check_object_rows(rows, manifest)
    for i, oid in enumerate(manifest):
        assert rows[f'id{i}']['value'] == oid
    pack = object_git(tmp_path, source, 'pack-objects', '--stdout', input='\n'.join(manifest) + '\n')
    packed = fixture_repository(tmp_path, 'packed', bare=True)
    object_git(tmp_path, packed, 'index-pack', '--stdin', input=pack)
    rows = object_probe(config_sdk, tmp_path, OPEN.replace('path("repo")', 'path("packed")') + read_object_calls(manifest))
    check_config(rows); check_object_rows(rows, manifest)


def test_F04_T02(config_sdk, tmp_path):
    for algorithm, enum in [('sha1', 'GIT_OID_SHA1'), ('sha256', 'GIT_OID_SHA256')]:
        root = tmp_path / algorithm; root.mkdir()
        # Initialize through the product, including the implicit default.
        body = r'''
        git_object_id_options hashopts=GIT_OBJECT_ID_OPTIONS_INIT;
        git_repository_init_options opts=GIT_REPOSITORY_INIT_OPTIONS_INIT;
        opts.flags=GIT_REPOSITORY_INIT_BARE|GIT_REPOSITORY_INIT_MKPATH;
        ''' + (f'opts.oid_type={enum};\n' if algorithm == 'sha256' else '') + r'''
        REQUIRE("init",git_repository_init_ext(&repo,path("repo"),&opts));
        start("format");printf(",\"status\":{\"return_code\":0,\"error\":null},\"value\":%d}",git_repository_oid_type(repo));
        REQUIRE("odb",git_repository_odb(&odb,repo));
        '''
        vectors = [('blob', 3, b''), ('blob', 3, b'identity\0binary\xff\n'), ('tree', 2, b''),
                   ('commit', 1, b'tree ' + b'0'*(40 if algorithm == 'sha1' else 64) + b'\nauthor A <a@b> 1 +0000\ncommitter C <c@d> 1 +0000\n\nmessage\n'),
                   ('tag', 4, b'object ' + b'0'*(40 if algorithm == 'sha1' else 64) + b'\ntype commit\ntag named\n\nannotation\n')]
        for i, (kind, code, data) in enumerate(vectors):
            body += f'hashopts.object_type={code};hashopts.oid_type={enum};REQUIRE("hash{i}",git_object_id_from_buffer(&oid,{object_c_bytes(data)},{len(data)},&hashopts));oid_value("hashid{i}",&oid);\n'
            body += f'REQUIRE("write{i}",git_odb_write(&oid,odb,{object_c_bytes(data)},{len(data)},{code}));oid_value("stored{i}",&oid);\n'
            if algorithm == 'sha1':
                body += f'REQUIRE("legacy{i}",git_odb_hash(&oid,{object_c_bytes(data)},{len(data)},{code}));oid_value("legacyid{i}",&oid);\n'
        body += 'git_odb_free(odb);odb=NULL;git_repository_free(repo);repo=NULL;\n' + OPEN.replace('"open"', '"reopen"').replace('"odb"', '"reodb"')
        for i, (kind, _, data) in enumerate(vectors):
            expected = object_identity(kind, data, algorithm)
            body += f'REQUIRE("read_oid{i}",git_oid_from_string(&oid,"{expected}",{enum}));odb_read_value("read{i}",odb,&oid);\n'
        rows = object_probe(config_sdk, root, body); check_config(rows)
        assert rows['format']['value'] == (1 if algorithm == 'sha1' else 2)
        for i, (kind, _, data) in enumerate(vectors):
            expected = object_identity(kind, data, algorithm)
            assert rows[f'hashid{i}']['value'] == expected
            assert rows[f'stored{i}']['value'] == expected
            assert rows[f'read{i}']['kind'] == vectors[i][1]
            assert binary_value(rows[f'read{i}']['data']) == data
            if algorithm == 'sha1':
                assert rows[f'legacyid{i}']['value'] == expected
            # FP-04.01–02: inspect persisted Git objects after the client exits.
            for args, content in [(('cat-file', '-t', expected), kind.encode() + b'\n'),
                                  (('cat-file', kind, expected), data)]:
                observed = git_oracle('git', list(args), root=root, repository=root / 'repo', check=False)
                assert observed.returncode == 0, observed.stderr
                assert observed.stdout == content


def test_F04_T03(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path, bare=True)
    manifest = object_manifest(tmp_path, repo)
    collision = collision_objects()
    for _, data in collision:
        seed_object(tmp_path, repo, 'blob', data)
    body = OPEN
    for i, (oid, (kind, _)) in enumerate(manifest.items()):
        body += f'OID("{oid}");lookup_value("full{i}",repo,&oid,0,{kind});lookup_value("prefix{i}",repo,&oid,4,GIT_OBJECT_ANY);\n'
    bid = next(iter(manifest)); ambiguous = collision[0][0]
    body += f'OID("{bid}");lookup_value("wrong",repo,&oid,0,GIT_OBJECT_TREE);\n'
    body += 'OID("' + object_identity('blob', b'absent object fixture') + '");lookup_value("missing",repo,&oid,0,GIT_OBJECT_ANY);\n'
    body += f'OID("{ambiguous}");lookup_value("ambiguous",repo,&oid,4,GIT_OBJECT_ANY);lookup_value("short",repo,&oid,3,GIT_OBJECT_ANY);\n'
    rows = object_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'wrong': (-3, None), 'missing': (-3, None), 'ambiguous': (-5, None), 'short': (None, None)})
    for i, (oid, (kind, _)) in enumerate(manifest.items()):
        for prefix in ['full', 'prefix']:
            assert rows[f'{prefix}{i}']['oid'] == oid
            assert rows[f'{prefix}{i}']['kind'] == kind


def test_F04_T04(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path, bare=True)
    collision = collision_objects()
    for _, data in collision:
        seed_object(tmp_path, repo, 'blob', data)
    body = OPEN + 'git_config *cfg=NULL;REQUIRE("config",git_repository_config(&cfg,repo));\n'
    for i, (oid, _) in enumerate(collision):
        body += f'OID("{oid}");REQUIRE("lookup{i}",git_object_lookup(&obj,repo,&oid,GIT_OBJECT_ANY));\n'
        for label, length in [('default', None), ('configured', 4), ('full', 40)]:
            if length is not None:
                body += f'REQUIRE("cfg{label}{i}",git_config_set_int32(cfg,"core.abbrev",{length}));\n'
            elif i:
                body += f'REQUIRE("cfgdefault{i}",git_config_set_int32(cfg,"core.abbrev",7));\n'
            body += f'REQUIRE("short{label}{i}",git_object_short_id(&buf,obj));start("{label}{i}");fputs(",\\\"status\\\":{{\\\"return_code\\\":0,\\\"error\\\":null}},\\\"value\\\":",stdout);helper_json_string(buf.ptr);putchar(\'}}\');git_buf_dispose(&buf);\n'
        body += f'oid_value("formatted{i}",git_object_id(obj));git_object_free(obj);obj=NULL;\n'
    body += 'git_config_free(cfg);\n'
    rows = object_probe(config_sdk, tmp_path, body); check_config(rows)
    ids = [oid for oid, _ in collision]
    for i, oid in enumerate(ids):
        for label, minimum in [('default', 7), ('configured', 4), ('full', 40)]:
            value = rows[f'{label}{i}']['value']
            expected_length = next(n for n in range(minimum, 41)
                                   if sum(other.startswith(oid[:n]) for other in ids) == 1)
            assert len(value) == expected_length
            assert oid.startswith(value)
            assert sum(other.startswith(value) for other in ids) == 1
        assert rows[f'formatted{i}']['value'] == oid


def test_F04_T05(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path, bare=True)
    alt = fixture_repository(tmp_path, 'alternate', bare=True)
    manifest = object_manifest(tmp_path, alt)
    fresh = b'fresh primary content\0not in the alternate'
    oid = object_identity('blob', fresh)
    body = OPEN + 'REQUIRE("alternate",git_odb_add_disk_alternate(odb,path("alternate/objects")));\n'
    body += read_object_calls(manifest)
    body += f'REQUIRE("write",git_odb_write(&oid,odb,{object_c_bytes(fresh)},{len(fresh)},GIT_OBJECT_BLOB));oid_value("fresh",&oid);odb_read_value("new",odb,&oid);\n'
    rows = object_probe(config_sdk, tmp_path, body); check_config(rows); check_object_rows(rows, manifest)
    assert rows['fresh']['value'] == oid
    assert binary_value(rows['new']['data']) == fresh
    # Query each independent store, not a guessed loose-file path or a ban on caching.
    rows = object_probe(config_sdk, tmp_path, OPEN + f'OID("{oid}");odb_read_value("primary",odb,&oid);git_odb *alt=NULL;REQUIRE("altopen",git_odb_open(&alt,path("alternate/objects")));odb_read_value("absent",alt,&oid);git_odb_free(alt);')
    check_config(rows, failures={'absent': (-3, None)})
    assert binary_value(rows['primary']['data']) == fresh


def test_F04_T06(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path, bare=True)
    good = b'valid independently stored object'
    goodid = seed_object(tmp_path, repo, 'blob', good)
    badid = object_identity('blob', b'damaged compressed payload')
    mismatch = object_identity('blob', b'claimed identity')
    for oid, content in [(badid, b'not zlib data'), (mismatch, zlib.compress(b'blob 16\0different bytes!'))]:
        p = repo / 'objects' / oid[:2] / oid[2:]; p.parent.mkdir(exist_ok=True); p.write_bytes(content)
    body = OPEN
    for label, oid in [('good', goodid), ('missing', object_identity('blob', b'absent object fixture')), ('undecodable', badid), ('integrity', mismatch)]:
        body += f'OID("{oid}");odb_read_value("{label}",odb,&oid);\n'
    rows = object_probe(config_sdk, tmp_path, body)
    check_config(rows, failures={'missing': (-3, None), 'undecodable': (None, None), 'integrity': (None, None)})
    assert binary_value(rows['good']['data']) == good
    for label in ['undecodable', 'integrity']:
        assert rows[label]['status']['return_code'] != -3
        assert rows[label]['status']['error'] is not None


def test_F04_T07(config_sdk, tmp_path):
    repo = fixture_repository(tmp_path, bare=True)
    manifest = object_manifest(tmp_path, repo)
    unselected = seed_object(tmp_path, repo, 'blob', b'unselected sentinel')
    body = OPEN + 'git_packbuilder *pb=NULL;REQUIRE("builder",git_packbuilder_new(&pb,repo));\n'
    for i, oid in enumerate(manifest):
        body += f'OID("{oid}");REQUIRE("insert{i}",git_packbuilder_insert(pb,&oid,NULL));\n'
    body += r'''
    REQUIRE("export",git_packbuilder_write_buf(&buf,pb));
    start("pack");fputs(",\"status\":{\"return_code\":0,\"error\":null},\"data\":",stdout);helper_json_bytes(buf.ptr,buf.size);putchar('}');
    git_packbuilder_free(pb);
    '''
    rows = object_probe(config_sdk, tmp_path, body); check_config(rows)
    pack = binary_value(rows['pack']['data'])
    verifier = fixture_repository(tmp_path, 'verifier', bare=True)
    object_git(tmp_path, verifier, 'index-pack', '--stdin', input=pack)
    for oid, (_, data) in manifest.items():
        assert object_git(tmp_path, verifier, 'cat-file', {1:'commit',2:'tree',3:'blob',4:'tag'}[manifest[oid][0]], oid) == data
    # Index enumeration is a structured set, independent of pack ordering/deltas.
    idx = next((verifier / 'objects/pack').glob('*.idx'))
    listed = object_git(tmp_path, verifier, 'show-index', input=idx.read_bytes())
    assert {line.split()[1].decode() for line in listed.splitlines()} == set(manifest)
    assert unselected not in manifest
    foreign = object_git(tmp_path, repo, 'pack-objects', '--stdout', input='\n'.join(manifest)+'\n')
    (tmp_path / 'foreign.pack').write_bytes(foreign)
    dest = fixture_repository(tmp_path, 'dest', bare=True)
    rows = object_probe(config_sdk, tmp_path, 'ingest("import",path("foreign.pack"),"' + str(dest / 'objects/pack') + '",NULL);\n' + OPEN.replace('path("repo")', 'path("dest")') + read_object_calls(manifest), INDEX_SUPPORT)
    check_config(rows); check_object_rows(rows, manifest)


def test_F04_T08(config_sdk, tmp_path):
    base = b'base object data\n'; target = b'target delta content\0new bytes\n'
    baseid = object_identity('blob', base); targetid = object_identity('blob', target)
    pack = thin_pack(base, target, baseid)
    # Verify the independently encoded fixture with Git before grading ingestion.
    verify = fixture_repository(tmp_path, 'verify', bare=True)
    seed_object(tmp_path, verify, 'blob', base)
    object_git(tmp_path, verify, 'index-pack', '--stdin', '--fix-thin', input=pack)
    assert object_git(tmp_path, verify, 'cat-file', 'blob', targetid) == target
    for label, data, hasbase in [('available', pack, True), ('missing', pack, False), ('truncated', pack[:-12], True), ('corrupt', pack[:-1]+bytes([pack[-1]^1]), True)]:
        repo = fixture_repository(tmp_path, label, bare=True)
        if hasbase:
            seed_object(tmp_path, repo, 'blob', base)
        filename = tmp_path / (label+'.pack'); filename.write_bytes(data)
        body = OPEN.replace('path("repo")', f'path("{label}")')
        body += f'ingest("ingest",path("{label}.pack"),"{repo / "objects/pack"}",odb);\n'
        if label == 'available':
            body += f'REQUIRE("refresh",git_odb_refresh(odb));OID("{targetid}");odb_read_value("target",odb,&oid);\n'
        rows = object_probe(config_sdk, tmp_path, body, INDEX_SUPPORT)
        check_config(rows, failures={} if label == 'available' else {'ingest': (None, None)})
        if label == 'available':
            assert rows['target']['kind'] == 3
            assert binary_value(rows['target']['data']) == target
        else:
            assert rows['ingest']['status']['error'] is not None


def test_F04_T09(config_sdk, tmp_path):
    supplied = b'100644 extension-entry\0' + bytes.fromhex(object_identity('blob', b'child'))
    written = b'new data to extension\xff\0'
    sid = object_identity('tree', supplied); wid = object_identity('blob', written)
    support = r'''
#include <nex2/sys/odb_backend.h>
static git_oid supplied_id;
static unsigned char received[512];static size_t received_len;static git_object_t received_kind;static git_oid received_id;
static int custom_read(void **out,size_t *len,git_object_t *kind,git_odb_backend *b,const git_oid *id) {
    const char bytes[]=SUPPLIED;
    if(!git_oid_equal(id,&supplied_id))return GIT_ENOTFOUND;
    *len=sizeof(bytes)-1;*kind=GIT_OBJECT_TREE;
    *out=git_odb_backend_data_alloc(b,*len);memcpy(*out,bytes,*len);return 0;
}
static int custom_write(git_odb_backend *b,const git_oid *id,const void *data,size_t len,git_object_t kind) {
    if(len>sizeof(received))return -1;memcpy(received,data,len);received_len=len;received_kind=kind;return git_oid_cpy(&received_id,id);
}
static void custom_free(git_odb_backend *b){free(b);}
'''.replace('SUPPLIED', object_c_bytes(supplied))
    body = f'''
    git_odb_backend *backend=calloc(1,sizeof(*backend));
    REQUIRE("backend_init",git_odb_init_backend(backend,GIT_ODB_BACKEND_VERSION));
    backend->read=custom_read;backend->write=custom_write;backend->free=custom_free;
    REQUIRE("new",git_odb_new(&odb));REQUIRE("add",git_odb_add_backend(odb,backend,100));
    OID("{sid}");REQUIRE("copy_supplied",git_oid_cpy(&supplied_id,&oid));odb_read_value("supplied",odb,&oid);
    REQUIRE("write",git_odb_write(&oid,odb,{object_c_bytes(written)},{len(written)},GIT_OBJECT_BLOB));
    oid_value("written_id",&oid);oid_value("received_id",&received_id);
    start("received");printf(",\\\"status\\\":{{\\\"return_code\\\":0,\\\"error\\\":null}},\\\"kind\\\":%d,\\\"data\\\":",received_kind);
    helper_json_bytes(received,received_len);putchar('}}');
    '''
    rows = object_probe(config_sdk, tmp_path, body, support); check_config(rows)
    assert rows['supplied']['kind'] == 2
    assert binary_value(rows['supplied']['data']) == supplied
    assert rows['written_id']['value'] == wid
    assert rows['received_id']['value'] == wid
    assert rows['received']['kind'] == 3
    assert binary_value(rows['received']['data']) == written


def test_F04_T10(config_sdk, tmp_path):
    fixture_repository(tmp_path, bare=True)
    support = r'''
#include <pthread.h>
#define WORKERS 4
#define WRITES 24
static git_odb *shared;
static pthread_mutex_t gate=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t wake=PTHREAD_COND_INITIALIZER;
static int ready=0, released=0;
static git_oid ids[WORKERS][WRITES];
static int write_rc[WORKERS][WRITES],read_rc[WORKERS][WRITES];
static git_odb_object *immediate[WORKERS][WRITES];
static void *worker(void *arg) {
    size_t t=(size_t)arg;
    pthread_mutex_lock(&gate);ready++;pthread_cond_broadcast(&wake);
    while(!released)pthread_cond_wait(&wake,&gate);
    pthread_mutex_unlock(&gate);
    for(int i=0;i<WRITES;i++) {
        unsigned char bytes[96];for(int k=0;k<96;k++)bytes[k]=(unsigned char)(t*41+i*13+k);
        write_rc[t][i]=git_odb_write(&ids[t][i],shared,bytes,sizeof(bytes),GIT_OBJECT_BLOB);
        read_rc[t][i]=write_rc[t][i] ? write_rc[t][i] : git_odb_read(&immediate[t][i],shared,&ids[t][i]);
    }
    return NULL;
}
'''
    body = OPEN + r'''
    shared=odb;pthread_t workers[WORKERS];
    for(size_t t=0;t<WORKERS;t++)if(pthread_create(&workers[t],NULL,worker,(void *)t))exit(125);
    pthread_mutex_lock(&gate);
    while(ready<WORKERS)pthread_cond_wait(&wake,&gate);
    released=1;pthread_cond_broadcast(&wake);pthread_mutex_unlock(&gate);
    for(size_t t=0;t<WORKERS;t++)if(pthread_join(workers[t],NULL))exit(125);
    for(int t=0;t<WORKERS;t++)for(int i=0;i<WRITES;i++) {
        char label[80];snprintf(label,sizeof(label),"worker%d_%d",t,i);start(label);
        printf(",\"write_rc\":%d,\"read_rc\":",write_rc[t][i]);
        if(write_rc[t][i])fputs("null",stdout);else printf("%d",read_rc[t][i]);
        git_odb_object *o=immediate[t][i];
        if(o) {printf(",\"kind\":%d,\"data\":",git_odb_object_type(o));helper_json_bytes(git_odb_object_data(o),git_odb_object_size(o));}
        putchar('}');git_odb_object_free(o);
        snprintf(label,sizeof(label),"identity%d_%d",t,i);oid_value(label,&ids[t][i]);
        snprintf(label,sizeof(label),"read%d_%d",t,i);odb_read_value(label,odb,&ids[t][i]);
    }
    '''
    rows = object_probe(config_sdk, tmp_path, body, support, threads=True)
    check_config({key: row for key, row in rows.items() if not key.startswith("worker")})
    for t in range(4):
        for i in range(24):
            content = bytes((t*41+i*13+k) % 256 for k in range(96))
            worker = rows[f'worker{t}_{i}']
            assert worker['write_rc'] == 0, worker
            assert worker['read_rc'] == 0, worker
            assert worker['kind'] == 3
            assert binary_value(worker['data']) == content
            assert rows[f'identity{t}_{i}']['value'] == object_identity('blob', content)
            assert rows[f'read{t}_{i}']['kind'] == 3
            assert binary_value(rows[f'read{t}_{i}']['data']) == content
