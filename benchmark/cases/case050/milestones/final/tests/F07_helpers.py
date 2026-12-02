# feature: F07
"""Real module-registry lifecycle and public module API transport."""
import json
import subprocess
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from _helpers import build_go_driver, candidate_cli, isolated_environment, run_process, stop_process
from F06_helpers import export_package_values, run_package_cli, write_package_files


REGISTRY_DRIVER = r'''
package main
import (
 "context"
 "encoding/json"
 "errors"
 "os"
 "velnoralang.invalid/go/velnora/velnoracontext"
 "velnoralang.invalid/go/mod/modconfig"
 "velnoralang.invalid/go/mod/modregistry"
 "velnoralang.invalid/go/mod/module"
)
func main() {
 var q struct { Path, Version string }
 if err := json.NewDecoder(os.Stdin).Decode(&q); err != nil { panic(err) }
 resolver, err := modconfig.NewResolver(nil)
 if err != nil { panic(err) }
 client := modregistry.NewClientWithResolver(resolver)
 out := map[string]any{}
 if q.Version == "" {
  versions, err := client.ModuleVersions(context.Background(), q.Path)
  if err != nil { panic(err) }
  out["versions"] = versions
 } else {
  mv, err := module.NewVersion(q.Path, q.Version)
  if err != nil { panic(err) }
  m, err := client.GetModule(context.Background(), mv)
  if errors.Is(err, modregistry.ErrNotFound) {
   out["not_found"] = true
  } else {
   if err != nil { panic(err) }
   data, err := m.ModuleFile(context.Background())
   if err != nil { panic(err) }
   value, err := velnoracontext.New().CompileBytes(data).MarshalJSON()
   if err != nil { panic(err) }
   out["metadata"] = json.RawMessage(value)
   out["not_found"] = false
  }
 }
 if err := json.NewEncoder(os.Stdout).Encode(out); err != nil { panic(err) }
}
'''


def build_registry_reader(output):
    return build_go_driver(REGISTRY_DRIVER, output)


def read_registry(binary, env, path, version=""):
    result = run_process([binary], env=env, stdin=json.dumps({"Path": path, "Version": version}))
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout)


@contextmanager
def module_registry(directory):
    directory.mkdir(parents=True, exist_ok=True)
    # Regular files cannot block the service on unconsumed logs. Read startup
    # through a separate descriptor so a partial line cannot defeat the bound.
    with (directory / "registry-errors").open("w+b") as errors, \
            (directory / "registry-output").open("wb") as output, \
            (directory / "registry-output").open("rb") as announcement:
        process = subprocess.Popen(
            [candidate_cli(), "mod", "registry", "127.0.0.1:0"],
            stdout=output, stderr=errors, start_new_session=True,
        )
        try:
            deadline = time.monotonic() + 10
            data = b""
            while not data.endswith(b"\n"):
                data += announcement.readline(1024)
                assert len(data) <= 4096, "invalid registry listening address line"
                if data.endswith(b"\n"):
                    break
                assert process.poll() is None, "registry exited before announcing its listening address"
                assert time.monotonic() < deadline, "registry did not announce its listening address"
                time.sleep(0.01)
            line = data.decode().removesuffix("\n")
            assert line.startswith("listening on "), line
            address = line.removeprefix("listening on ")
            yield address + "+insecure"
        finally:
            stop_process(process)
            assert process.returncode == 0, (directory / "registry-errors").read_text()


@contextmanager
def denied_registry():
    """An actual HTTP access-control boundary, with no module responses."""
    class Denied(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_error(403)

        def do_HEAD(self):
            self.send_error(403)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Denied)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"127.0.0.1:{server.server_port}+insecure"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def module_environment(directory, registry):
    return isolated_environment(directory, updates={"VELNORA_REGISTRY": registry}, remove=[
        "VELNORA_CACHE_DIR", "VELNORA_CONFIG_DIR", "VELNORA_EXPERIMENT", "VELNORA_DEBUG",
    ])


def module_command(directory, env, *args):
    result = run_package_cli(directory, "mod", *args, env=env)
    assert result.returncode == 0, result.stderr.decode()
    return result


def module_metadata(directory, env, local=False):
    filename = "velnora.mod/local-module.velnora" if local else "velnora.mod/module.velnora"
    return export_package_values(directory, filename, env=env)[0]


def make_module(directory, identity, body="value: 1", deps=None, files=None):
    metadata = {"module": identity, "language": {"version": "v0.17.0"},
                "source": {"kind": "self"}}
    if deps:
        metadata["deps"] = deps
    content = {"velnora.mod/module.velnora": json.dumps(metadata), "main.velnora": "package lib\n" + body + "\n"}
    content.update(files or {})
    return write_package_files(directory, content)


def release_module(directory, env, identity, version, body="value: 1", deps=None, files=None):
    root = make_module(directory, identity, body, deps, files)
    module_command(root, env, "tidy")
    module_command(root, env, "publish", version)
    return root


def dependency_versions(metadata):
    return {path: dep["v"] for path, dep in metadata.get("deps", {}).items()}
