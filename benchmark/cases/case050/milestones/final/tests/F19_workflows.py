# feature: F19
import os
import json
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from F19_helpers import rejected, workflow
from _helpers import run_process


def test_named_workflow_and_invalid_workflows(tmp_path):
    source = '''
import "tool/file"
command: run: file.Create & {filename: "result", contents: "selected"}
command: other: file.Create & {filename: "other", contents: "wrong"}
command: empty: {value: 1}
command: unknown: {$id: "example.invalid/task"}
'''
    result = workflow(tmp_path, source)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "result").read_text() == "selected"
    assert not (tmp_path / "other").exists()
    for name in ("missing", "empty", "unknown"):
        rejected(workflow(tmp_path, source, name))


def test_dependencies_and_failures(tmp_path):
    source = '''
import "tool/file"
command: run: {
  first: file.Create & {filename: "ordered", contents: "first"}
  second: file.Append & {$after: first, filename: "ordered", contents: ":second"}
  read: file.Read & {$after: second, filename: "ordered", contents: string}
  final: file.Create & {filename: "copy", contents: read.contents}
}
command: fail: {
  bad: file.Read & {filename: "absent", contents: string}
  later: file.Create & {filename: "never", contents: bad.contents}
}
command: unresolved: file.Create & {filename: string, contents: "x"}
command: cycle: {
  independent: file.Create & {filename: "independent", contents: "ready"}
  a: file.Create & {$after: [independent, b], filename: "a", contents: "a"}
  b: file.Create & {$after: a, filename: "b", contents: "b"}
}
'''
    result = workflow(tmp_path, source)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "ordered").read_text() == "first:second"
    assert (tmp_path / "copy").read_text() == "first:second"
    result = workflow(tmp_path, source, "fail")
    rejected(result)
    assert b"command.fail.bad" in result.stderr
    assert not (tmp_path / "never").exists()
    for name in ("unresolved", "cycle"):
        rejected(workflow(tmp_path, source, name))


def test_process_inputs_and_completion(tmp_path):
    (tmp_path / "sub").mkdir()
    source = r'''
import (
 "tool/exec"
 "tool/file"
)
command: run: {
  proc: exec.Run & {
    cmd: ["/bin/sh", "-c", "printf '%s|%s|' \"$1\" \"$TOKEN\"; cat; pwd > location; printf err >&2", "sh", "argument"]
    dir: "sub"
    env: TOKEN: "environment"
    stdin: "input"
    stdout: string
    stderr: string
  }
  output: file.Create & {filename: "output", contents: "\(proc.stdout)|\(proc.stderr)|\(proc.success)"}
  failed: exec.Run & {cmd: ["/bin/sh", "-c", "exit 7"], mustSucceed: false}
  status: file.Create & {filename: "status", contents: "\(failed.success)"}
}
command: badexit: exec.Run & {cmd: ["/bin/sh", "-c", "exit 7"]}
command: missing: exec.Run & {cmd: ["/no-such-executable"]}
'''
    result = workflow(tmp_path, source)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "output").read_text() == "argument|environment|input|err|true"
    assert (tmp_path / "sub/location").read_text().strip() == str(tmp_path / "sub")
    assert (tmp_path / "status").read_text() == "false"
    for name in ("badexit", "missing"):
        rejected(workflow(tmp_path, source, name))


def test_file_operations(tmp_path):
    source = '''
import (
 "encoding/json"
 "tool/file"
)
command: run: {
  dir: file.Mkdir & {path: "tree/nested", createParents: true}
  create: file.Create & {$after: dir, filename: "tree/nested/a.txt", contents: "alpha"}
  append: file.Append & {$after: create, filename: "tree/nested/a.txt", contents: " beta"}
  other: file.Create & {$after: dir, filename: "tree/nested/b.txt", contents: "bravo"}
  log: file.Create & {$after: dir, filename: "tree/nested/c.log", contents: "charlie"}
  link: file.Symlink & {$after: append, filename: "link", target: "tree/nested/a.txt"}
  glob: file.Glob & {$after: [append, other, log], glob: "tree/nested/*.txt"}
  list: file.Create & {filename: "listing", contents: json.Marshal(glob.files)}
  temp: file.MkdirTemp & {dir: "base", pattern: "scratch-*"}
  tempPath: file.Create & {filename: "temp-path", contents: temp.path}
}
command: remove: file.RemoveAll & {path: "tree"}
command: absent: file.Read & {filename: "missing", contents: string}
command: inaccessible: file.Read & {filename: "private/secret", contents: string}
command: incompatible: file.Mkdir & {path: "listing"}
'''
    (tmp_path / "base").mkdir()
    result = workflow(tmp_path, source)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "tree/nested/a.txt").read_text() == "alpha beta"
    assert (tmp_path / "tree/nested/b.txt").read_text() == "bravo"
    assert (tmp_path / "tree/nested/c.log").read_text() == "charlie"
    assert os.readlink(tmp_path / "link") == "tree/nested/a.txt"
    # Matching order is not promised; the match set is.
    assert sorted(json.loads((tmp_path / "listing").read_text())) == ["tree/nested/a.txt", "tree/nested/b.txt"]
    temp = (tmp_path / (tmp_path / "temp-path").read_text()).resolve()
    assert temp.is_dir() and temp.parent == (tmp_path / "base").resolve(), temp
    for name in ("absent", "incompatible"):
        rejected(workflow(tmp_path, source, name))
    private = tmp_path / "private"
    private.mkdir()
    (private / "secret").write_text("hidden")
    private.chmod(0)
    try:
        rejected(workflow(tmp_path, source, "inaccessible"))
    finally:
        private.chmod(0o700)
    result = workflow(tmp_path, source, "remove")
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "tree").exists()


def test_http_requests_and_redirects(tmp_path):
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            received.append((self.path, {"example": self.headers.get("X-Example"), "other": self.headers.get("X-Other"), "length": int(self.headers.get("Content-Length", "0")), "tokens": [v.strip() for line in self.headers.get_all("X-Token", []) for v in line.split(",")]}, self.rfile.read(int(self.headers.get("Content-Length", "0")))))
            self.send_response(201)
            self.send_header("x-REPLY", "answer")
            self.send_header("X-reply", "another")
            self.end_headers()
            self.wfile.write(b"response body")

        def do_GET(self):
            received.append((self.path, None, b""))
            if self.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", "/target")
                self.end_headers()
            else:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"redirected")

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}"
        source = '''
import (
 "encoding/json"
 "tool/http"
 "tool/file"
)
command: run: {
  request: http.Do & {method: "POST", url: URL + "/submit", timeout: "10s", request: {header: {"X-Example": "sent", "X-Other": "also", "X-Token": ["first", "second", "third"]}, body: "café🙂 payload"}, response: body: string}
  result: file.Create & {filename: "response", contents: json.Marshal({status: request.response.status, code: request.response.statusCode, header: request.response.header["X-Reply"], body: request.response.body})}
  follow: http.Do & {method: "GET", url: URL + "/redirect", response: body: string}
  followed: file.Create & {filename: "follow", contents: follow.response.body}
  stop: http.Do & {method: "GET", url: URL + "/redirect", followRedirects: false}
  stopped: file.Create & {filename: "stop", contents: "\\(stop.response.statusCode)"}
}
''' + "\nURL: " + json.dumps(url) + "\n"
        result = workflow(tmp_path, source)
        assert result.returncode == 0, result.stderr
        response = json.loads((tmp_path / "response").read_text())
        assert response == {"status": "201 Created", "code": 201, "header": ["answer", "another"], "body": "response body"}
        assert (tmp_path / "follow").read_text() == "redirected"
        assert (tmp_path / "stop").read_text() == "302"
        assert ("/submit", {"example": "sent", "other": "also", "tokens": ["first", "second", "third"], "length": len("café🙂 payload".encode("utf-8"))}, "café🙂 payload".encode("utf-8")) in received
        assert sum(path == "/target" for path, _, _ in received) == 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_terminal_environment_and_constraints(tmp_path):
    (tmp_path / "input").write_text("from-file")
    source = '''
import (
 "tool/cli"
 "tool/file"
 "tool/os"
)
command: run: {
  ask: cli.Ask & {prompt: "", response: string}
  env: os.Getenv & {WORKFLOW_VALUE: string, WORKFLOW_OTHER: string}
  read: file.Read & {filename: "input", contents: string}
  output: file.Create & {filename: "output", contents: "\\(ask.response)|\\(env.WORKFLOW_VALUE)|\\(env.WORKFLOW_OTHER)|\\(read.contents)"}
  print: cli.Print & {text: output.contents}
}
command: conflict: {
  env: os.Getenv & {WORKFLOW_VALUE: "different"}
  output: file.Create & {filename: "conflict", contents: env.WORKFLOW_VALUE}
}
command: fileConflict: {
  read: file.Read & {filename: "input", contents: "different"}
  output: file.Create & {filename: "file-conflict", contents: read.contents}
}
'''
    env = dict(os.environ, WORKFLOW_VALUE="from-env", WORKFLOW_OTHER="second-env")
    result = workflow(tmp_path, source, stdin="from-user\n", env=env)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "output").read_text() == "from-user|from-env|second-env|from-file"
    assert b"from-user|from-env|second-env|from-file" in result.stdout
    rejected(workflow(tmp_path, source, "conflict", env=env))
    rejected(workflow(tmp_path, source, "fileConflict", env=env))


def test_http_timeout_and_network_failure(tmp_path):
    phases = []
    body_finished = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            phases.append(self.path)
            try:
                if self.path == "/start":
                    # Each phase fits the short timeout, but their sum does
                    # not: a deadline reset on redirect or body must fail.
                    time.sleep(9)
                    self.send_response(302)
                    self.send_header("Location", "/body")
                    self.end_headers()
                else:
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.flush()
                    time.sleep(9)
                    body_finished.set()
                    self.wfile.write(b"complete")
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/start"
        def source(timeout, target=url):
            return '''
import (
 "tool/http"
 "tool/file"
)
command: run: {
  request: http.Do & {method: "GET", url: %s, timeout: %s, response: body: string}
  output: file.Create & {filename: "response", contents: request.response.body}
}
''' % (json.dumps(target), json.dumps(timeout))

        result = workflow(tmp_path, source("45s"))
        assert result.returncode == 0, result.stderr
        assert (tmp_path / "response").read_text() == "complete"
        assert phases == ["/start", "/body"]
        assert body_finished.is_set()
        (tmp_path / "response").unlink()
        phases.clear()
        body_finished.clear()
        result = workflow(tmp_path, source("12s"))
        rejected(result)
        assert b"command.run.request" in result.stderr
        # A whole-request deadline returns before the server completes its body.
        # Each 9s phase fits 12s; the 18s total leaves a 6s observation reserve.
        assert not body_finished.is_set()
        assert not (tmp_path / "response").exists()
        assert phases == ["/start", "/body"]
        for timeout in ("0s", "-1s", "invalid"):
            rejected(workflow(tmp_path, source(timeout)))
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
    rejected(workflow(tmp_path, source("25s")))


def test_http_tls_trust_certificates(tmp_path):
    for name in ("server", "other"):
        result = run_process([
            "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
            "-keyout", str(tmp_path / (name + ".key")),
            "-out", str(tmp_path / (name + ".pem")), "-days", "1",
            "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1",
        ], cwd=tmp_path)
        assert result.returncode == 0, result.stderr

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"secure response")

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(tmp_path / "server.pem", tmp_path / "server.key")
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"https://127.0.0.1:{server.server_port}/"
        def source(certificate=None):
            trust = "" if certificate is None else ", tls: caCert: " + json.dumps(certificate)
            return '''
import (
 "tool/http"
 "tool/file"
)
command: run: {
  request: http.Do & {method: "GET", url: %s%s, response: body: string}
  output: file.Create & {filename: "response", contents: request.response.body}
}
''' % (json.dumps(url), trust)

        result = workflow(tmp_path, source())
        rejected(result)
        assert b"command.run.request" in result.stderr
        assert not (tmp_path / "response").exists()
        result = workflow(tmp_path, source((tmp_path / "server.pem").read_text()))
        assert result.returncode == 0, result.stderr
        assert (tmp_path / "response").read_text() == "secure response"
        (tmp_path / "response").unlink()
        result = workflow(tmp_path, source((tmp_path / "other.pem").read_text()))
        rejected(result)
        assert b"command.run.request" in result.stderr
        assert not (tmp_path / "response").exists()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
