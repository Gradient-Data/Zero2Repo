# feature: F17
"""Offline transport fixtures and observations of public remote APIs."""
import contextlib
import http.server
import json
import os
import signal
import socket
import subprocess
import threading
import time
from _helpers import isolated_environment, run_command
from F02_helpers import fixture_repository
from F04_helpers import object_git, seed_object, object_probe, object_c_bytes
from F05_helpers import snapshot_tree
from F06_helpers import _COMMIT_SUPPORT
from F07_helpers import _REFERENCE_SUPPORT


def _http_request_body(stream, headers):
    """Decode either standard request framing before invoking the CGI backend."""
    def exact(size):
        data = stream.read(size)
        if len(data) != size:
            raise ValueError('truncated HTTP request body')
        return data

    def line():
        data = stream.readline(65537)
        if len(data) > 65536 or not data.endswith(b'\r\n'):
            raise ValueError('invalid HTTP chunk line')
        return data[:-2]

    encoding = headers.get('Transfer-Encoding')
    if encoding is None:
        length = int(headers.get('Content-Length', '0'))
        if length < 0:
            raise ValueError('negative HTTP content length')
        return exact(length)
    if encoding.strip().lower() != 'chunked':
        raise ValueError('unsupported HTTP transfer coding')
    body = bytearray()
    while True:
        size_text = line().split(b';', 1)[0].strip()
        if not size_text or any(c not in b'0123456789abcdefABCDEF' for c in size_text):
            raise ValueError('invalid HTTP chunk size')
        size = int(size_text, 16)
        if size == 0:
            while line():  # Consume optional trailers and their terminating line.
                pass
            return bytes(body)
        body.extend(exact(size))
        if exact(2) != b'\r\n':
            raise ValueError('invalid HTTP chunk terminator')


def remote_fixture(root):
    root.mkdir(parents=True, exist_ok=True)
    source = fixture_repository(root, 'source.git', branch='primary', bare=True)
    ids, content = [], {}
    for i in range(5):
        data = ('remote generation %d\n' % i).encode()
        tree = snapshot_tree(root, source, [('content', seed_object(root, source, 'blob', data), 0o100644)])
        args = ['commit-tree', tree] + (['-p', ids[-1]] if ids else [])
        ids.append(object_git(root, source, *args, input=('generation %d\n' % i).encode()).decode().strip())
        content[ids[-1]] = data
    orphan_data = b'disconnected tagged content\n'
    tree = snapshot_tree(root, source, [('content', seed_object(root, source, 'blob', orphan_data), 0o100644)])
    orphan = object_git(root, source, 'commit-tree', tree, input=b'disconnected\n').decode().strip()
    for name, oid in [('refs/heads/primary', ids[-1]), ('refs/heads/other', ids[1]),
                      ('refs/tags/reachable', ids[2]), ('refs/tags/disconnected', orphan)]:
        object_git(root, source, 'update-ref', name, oid)
    return source, ids, orphan, content


@contextlib.contextmanager
def transport_servers(root, *, chunked=False):
    """Yield native and HTTP base URLs; own and bound every server process."""
    errors = []
    responses = []
    env = os.environ.copy()
    for k, v in isolated_environment(root).items():
        if v is None:
            env.pop(k, None)
        else:
            env[k] = v
    execpath = run_command(['git', '--exec-path'], env=env, check=True).stdout.decode().strip()
    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        def log_message(self, *args):
            pass
        def do_GET(self):
            self.respond()
        def do_POST(self):
            self.respond()
        def respond(self):
            try:
                self.connection.settimeout(20)
                body = _http_request_body(self.rfile, self.headers)
                path, _, query = self.path.partition('?')
                cgi = dict(env, GIT_PROJECT_ROOT=str(root), GIT_HTTP_EXPORT_ALL='1',
                           PATH_INFO=path, QUERY_STRING=query, REQUEST_METHOD=self.command,
                           CONTENT_TYPE=self.headers.get('Content-Type', ''),
                           CONTENT_LENGTH=str(len(body)), REMOTE_ADDR='127.0.0.1')
                result = subprocess.run([execpath + '/git-http-backend'], input=body,
                                        capture_output=True, env=cgi, timeout=20)
                if result.returncode:
                    raise RuntimeError(result.stderr)
                head, payload = result.stdout.split(b'\r\n\r\n', 1)
                responses.append((path, payload))
                headers = [line.decode().split(':', 1) for line in head.split(b'\r\n')]
                status = next((int(v.strip().split()[0]) for k, v in headers if k.lower() == 'status'), 200)
                self.send_response(status)
                for k, v in headers:
                    if k.lower() not in ('status', 'content-length', 'transfer-encoding'):
                        self.send_header(k, v.strip())
                self.send_header('Transfer-Encoding' if chunked else 'Content-Length',
                                 'chunked' if chunked else str(len(payload)))
                self.end_headers()
                if chunked:
                    for offset in range(0, len(payload), 97):
                        part = payload[offset:offset+97]
                        self.wfile.write(('%x\r\n' % len(part)).encode() + part + b'\r\n')
                    self.wfile.write(b'0\r\n\r\n')
                else:
                    self.wfile.write(payload)
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass  # A caller may deliberately cancel an active transfer.
            except Exception as exc:
                errors.append(repr(exc))
                self.close_connection = True
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
    daemon = subprocess.Popen(['git', 'daemon', '--reuseaddr', '--export-all',
                               '--enable=receive-pack', '--listen=127.0.0.1',
                               '--port=' + str(port), '--base-path=' + str(root), str(root)],
                              env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                              start_new_session=True)
    try:
        deadline = time.monotonic() + 5
        while True:
            if daemon.poll() is not None:
                raise RuntimeError(daemon.stderr.read())
            try:
                with socket.create_connection(('127.0.0.1', port), timeout=.2):
                    break
            except OSError:
                if time.monotonic() >= deadline:
                    raise RuntimeError('Git daemon did not become ready')
                time.sleep(.02)
        yield {'git': 'git://127.0.0.1:%d' % port,
               'http': 'http://127.0.0.1:%d' % server.server_port, 'responses': responses}
    finally:
        os.killpg(daemon.pid, signal.SIGTERM) if daemon.poll() is None else None
        try:
            daemon.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(daemon.pid, signal.SIGKILL); daemon.communicate(timeout=5)
        server.shutdown(); server.server_close(); thread.join(timeout=5)
    assert not errors, errors


_REMOTE_SUPPORT = r'''
static void remote_value(const char *label,git_remote *r) {
 start(label);fputs(",\"status\":{\"return_code\":0,\"error\":null},\"name\":",stdout);
 helper_json_string(git_remote_name(r));fputs(",\"url\":",stdout);helper_json_string(git_remote_url(r));
 fputs(",\"pushurl\":",stdout);helper_json_string(git_remote_pushurl(r));fputs(",\"specs\":[",stdout);
 for(size_t i=0;i<git_remote_refspec_count(r);i++){if(i)putchar(',');const git_refspec *s=git_remote_get_refspec(r,i);
 putchar('[');helper_json_string(git_refspec_src(s));putchar(',');helper_json_string(git_refspec_dst(s));printf(",%d,%d]",git_refspec_force(s),git_refspec_direction(s));}
 fputs("]}",stdout);
}
static void remote_list_value(const char *label,git_repository *repo) {
 git_strarray a={0};int rc=git_remote_list(&a,repo);start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 fputs(",\"names\":[",stdout);if(!rc)for(size_t i=0;i<a.count;i++){if(i)putchar(',');helper_json_string(a.strings[i]);}
 fputs("]}",stdout);git_strarray_dispose(&a);
}
static void advertisement(const char *label,git_remote *r) {
 const git_remote_head **heads=NULL;size_t n=0;int rc=git_remote_ls(&heads,&n,r);
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);fputs(",\"heads\":[",stdout);
 if(!rc)for(size_t i=0;i<n;i++){if(i)putchar(',');putchar('[');helper_json_string(heads[i]->name);putchar(',');print_oid(&heads[i]->oid);putchar(',');helper_json_string(heads[i]->symref_target);putchar(']');}
 fputs("]}",stdout);
 git_oid_t type;rc=git_remote_oid_type(&type,r);start("format");fputs(",\"status\":",stdout);helper_capture_status(rc);printf(",\"value\":%d}",type);
}
static void default_value(const char *label,git_remote *r) {
 git_buf b=GIT_BUF_INIT;int rc=git_remote_default_branch(&b,r);start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);
 if(!rc){fputs(",\"value\":",stdout);helper_json_string(b.ptr);}putchar('}');git_buf_dispose(&b);
}
static int progress_calls=0,cancel_transfer=0;
static git_indexer_progress latest;
static int transfer_cb(const git_indexer_progress *p,void *data){latest=*p;progress_calls++;return cancel_transfer?-7:0;}
static int changes=0,pushes=0;
static int change_cb(const char *name,const git_oid *a,const git_oid *b,git_refspec *s,void *data){
 char label[80];snprintf(label,sizeof(label),"change%d",changes++);start(label);fputs(",\"status\":{\"return_code\":0,\"error\":null},\"name\":",stdout);
 helper_json_string(name);fputs(",\"old\":",stdout);print_oid(a);fputs(",\"new\":",stdout);print_oid(b);putchar('}');return 0;
}
static int push_cb(const char *name,const char *message,void *data){
 char label[80];snprintf(label,sizeof(label),"push%d",pushes++);start(label);fputs(",\"status\":{\"return_code\":0,\"error\":null},\"name\":",stdout);
 helper_json_string(name);fputs(",\"rejection\":",stdout);helper_json_string(message);putchar('}');return 0;
}
static void transfer_stats(const char *label,git_remote *r){
 const git_indexer_progress *s=git_remote_stats(r);start(label);fputs(",\"status\":{\"return_code\":0,\"error\":null}",stdout);
 printf(",\"calls\":%d,\"objects\":%u,\"total\":%u,\"bytes\":%zu,\"last_objects\":%u,\"last_bytes\":%zu}",progress_calls,s->received_objects,s->total_objects,s->received_bytes,latest.received_objects,latest.received_bytes);
}
static void transfer_history_value(const char *label,git_repository *repo,const char *ref){
 git_revwalk *w=NULL;git_oid id;int rc=git_revwalk_new(&w,repo);if(!rc)rc=git_revwalk_push_ref(w,ref);
 start(label);fputs(",\"ids\":[",stdout);int n=0;
 if(!rc)while((rc=git_revwalk_next(&id,w))==0){if(n++)putchar(',');if(n>100)exit(124);print_oid(&id);}
 fputs("],\"status\":",stdout);helper_capture_status(rc);printf(",\"shallow\":%d}",git_repository_is_shallow(repo));git_revwalk_free(w);
}
static void commit_content(const char *label,git_repository *repo,const char *id){
 git_oid oid;git_commit *c=NULL;git_tree *t=NULL;git_tree_entry *e=NULL;git_blob *b=NULL;
 int rc=git_oid_from_string(&oid,id,GIT_OID_SHA1);if(!rc)rc=git_commit_lookup(&c,repo,&oid);
 if(!rc)rc=git_commit_tree(&t,c);if(!rc)rc=git_tree_entry_bypath(&e,t,"content");if(!rc)rc=git_blob_lookup(&b,repo,git_tree_entry_id(e));
 start(label);fputs(",\"status\":",stdout);helper_capture_status(rc);if(!rc){fputs(",\"data\":",stdout);helper_json_bytes(git_blob_rawcontent(b),git_blob_rawsize(b));}putchar('}');
 git_blob_free(b);git_tree_entry_free(e);git_tree_free(t);git_commit_free(c);
}
#define DROP_REMOTE() do{git_remote_free(remote);remote=NULL;}while(0)
'''


def remote_probe(sdk, root, body):
    body = 'git_remote *remote=NULL;git_config *cfg=NULL;\n' + body + '\nDROP_REMOTE();git_config_free(cfg);'
    return object_probe(sdk, root, body, _COMMIT_SUPPORT + _REFERENCE_SUPPORT + _REMOTE_SUPPORT)


def open_remote(url, *, name='origin', repo='repo'):
    return ('REQUIRE("open",git_repository_open(&repo,path(' + json.dumps(repo) + ')));'
            'REQUIRE("remote",git_remote_create(&remote,repo,' + json.dumps(name) + ',' + json.dumps(str(url)) + '));')


def fetch_call(label='fetch', specs=None, *, tags=None, prune=False, depth=None, callbacks=False):
    code = '{git_fetch_options o=GIT_FETCH_OPTIONS_INIT;'
    if specs is not None:
        code += 'char *items[]={' + ','.join(json.dumps(s) for s in specs) + '};git_strarray a={items,' + str(len(specs)) + '};'
    if tags:
        code += 'o.download_tags=' + tags + ';'
    if prune:
        code += 'o.prune=GIT_FETCH_PRUNE;'
    if depth is not None:
        code += 'o.depth=' + str(depth) + ';'
    if callbacks:
        code += 'o.callbacks.transfer_progress=transfer_cb;o.callbacks.update_refs=change_cb;'
    return code + 'CALL(' + json.dumps(label) + ',git_remote_fetch(remote,' + ('&a' if specs is not None else 'NULL') + ',&o,NULL));}'


def push_call(specs, label='push'):
    return ('{git_push_options o=GIT_PUSH_OPTIONS_INIT;o.callbacks.push_update_reference=push_cb;'
            'char *items[]={' + ','.join(json.dumps(s) for s in specs) + '};git_strarray a={items,' + str(len(specs)) + '};'
            'CALL(' + json.dumps(label) + ',git_remote_push(remote,&a,&o));}')


def content_calls(ids):
    return ''.join('commit_content("content%d",repo,%s);' % (i, json.dumps(oid)) for i, oid in enumerate(ids))


def served_pack(responses):
    """Read raw or sideband-framed pack bytes from the independent HTTP fixture.

    A client may negotiate in one request or several and need not select
    sideband multiplexing. These transport choices do not affect the verdict.
    """
    streams = [payload for path, payload in responses if path.endswith('/git-upload-pack')]
    assert streams, responses
    parts = []
    for stream in streams:
        offset = 0
        while offset < len(stream):
            if stream[offset:offset + 4] == b'PACK':
                parts.append(stream[offset:])
                break
            size = int(stream[offset:offset + 4], 16)
            offset += 4
            if size == 0:
                continue
            assert size >= 4 and offset + size - 4 <= len(stream)
            payload = stream[offset:offset + size - 4]
            offset += size - 4
            if payload[:1] == b'\x01':
                parts.append(payload[1:])
            elif payload[:1] != b'\x02':
                assert payload.startswith((b'NAK', b'ACK')), payload
    pack = b''.join(parts)
    assert pack.startswith(b'PACK'), pack[:20]
    return pack
