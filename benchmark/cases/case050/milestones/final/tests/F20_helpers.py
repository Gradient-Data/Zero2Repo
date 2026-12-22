# feature: F20
"""Bounded JSON-RPC transport for an editor session."""
import json
import re
import queue
import subprocess
import threading
import time
import tempfile

from _helpers import build_go_driver, candidate_cli, run_process, stop_process


class EditorSession:
    def __init__(self, root, arguments=(), *, capabilities=None):
        self.errors = tempfile.TemporaryFile()
        try:
            self.process = subprocess.Popen([candidate_cli(), "lsp", *arguments], cwd=root,
                                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=self.errors, start_new_session=True)
        except BaseException:
            self.errors.close()
            raise
        self.messages = queue.Queue()
        self.number = 0
        self.pending = []
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
        try:
            self.request("initialize", {"processId": None, "rootUri": root.as_uri(),
                                        "capabilities": {} if capabilities is None else capabilities, "workspaceFolders": None})
            self.notify("initialized", {})
        except BaseException:
            self.close()
            raise

    def _read(self):
        try:
            while True:
                headers = {}
                while True:
                    line = self.process.stdout.readline()
                    if not line:
                        raise EOFError("language server closed stdout")
                    if line in (b"\r\n", b"\n"):
                        break
                    key, value = line.decode("ascii").split(":", 1)
                    headers[key.lower()] = value.strip()
                length = int(headers["content-length"])
                body = self.process.stdout.read(length)
                if len(body) != length:
                    raise EOFError("truncated language server response")
                self.messages.put(json.loads(body))
        except Exception as exc:
            self.messages.put(exc)

    def send(self, payload):
        body = json.dumps(payload).encode()
        self.process.stdin.write(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
        self.process.stdin.flush()

    def notify(self, method, params):
        self.send({"jsonrpc": "2.0", "method": method, "params": params})

    def wait(self, predicate, timeout=25):
        deadline = time.monotonic() + timeout
        while True:
            for i, message in enumerate(self.pending):
                if predicate(message):
                    return self.pending.pop(i)
            remaining = deadline - time.monotonic()
            assert remaining > 0, f"timed out waiting for server; pending={self.pending!r}"
            try:
                message = self.messages.get(timeout=remaining)
            except queue.Empty as exc:
                raise AssertionError(f"timed out waiting for server; pending={self.pending!r}") from exc
            if isinstance(message, Exception):
                raise message
            if "method" in message and "id" in message:
                self.send({"jsonrpc": "2.0", "id": message["id"], "result": None})
            elif predicate(message):
                return message
            else:
                self.pending.append(message)

    def request(self, method, params):
        self.number += 1
        number = self.number
        self.send({"jsonrpc": "2.0", "id": number, "method": method, "params": params})
        result = self.wait(lambda m: m.get("id") == number and "method" not in m)
        assert "error" not in result, result
        return result["result"]

    def diagnostics(self, uri):
        return self.wait(lambda m: m.get("method") == "textDocument/publishDiagnostics"
                         and m["params"]["uri"] == uri)["params"]

    def close(self):
        stop_process(self.process)
        self.process.stdin.close()
        self.reader.join(timeout=5)
        assert not self.reader.is_alive(), "language server response reader did not finish"
        self.process.stdout.close()
        self.errors.close()


def apply_workspace_edits(edit, sources):
    changes = dict(edit.get("changes") or {})
    for item in edit.get("documentChanges") or []:
        changes.setdefault(item["textDocument"]["uri"], []).extend(item["edits"])
    result = dict(sources)
    for uri, edits in changes.items():
        source = result[uri]
        lines = source.splitlines(keepends=True)
        if not lines or source.endswith(("\n", "\r")):
            lines.append("")
        def offset(position):
            prefix = "".join(lines[:position["line"]])
            line = lines[position["line"]]
            if line.endswith("\r\n"):
                line = line[:-2]
            elif line.endswith(("\n", "\r")):
                line = line[:-1]
            units = 0
            for index, char in enumerate(line):
                if units == position["character"]:
                    return len(prefix) + index
                units += len(char.encode("utf-16-le")) // 2
            assert units == position["character"]
            return len(prefix) + len(line)
        spans = [(offset(item["range"]["start"]), offset(item["range"]["end"]), item["newText"]) for item in edits]
        for start, end, replacement in sorted(spans, reverse=True):
            source = source[:start] + replacement + source[end:]
        result[uri] = source
    return result


STRUCTURE_READER = r'''
package main
import (
 "encoding/json"
 "os"
 "velnoralang.invalid/go/velnora/ast"
 "velnoralang.invalid/go/velnora/parser"
)
func main() {
 var source string
 if err := json.NewDecoder(os.Stdin).Decode(&source); err != nil { panic(err) }
 f, err := parser.ParseFile("editor.velnora", source)
 if err != nil { panic(err) }
 explicit := [][]string{}
 var walk func([]ast.Decl, []string)
 walk = func(decls []ast.Decl, prefix []string) {
  for _, decl := range decls {
   field, ok := decl.(*ast.Field); if !ok { continue }
   label, _, err := ast.LabelName(field.Label); if err != nil { panic(err) }
   path := append(append([]string{}, prefix...), label)
   if value, ok := field.Value.(*ast.StructLit); ok {
    if value.Lbrace.HasAbsPos() && value.Rbrace.HasAbsPos() { explicit = append(explicit, path) }
    walk(value.Elts, path)
   }
  }
 }
 walk(f.Decls, nil)
 if err := json.NewEncoder(os.Stdout).Encode(explicit); err != nil { panic(err) }
}
'''


def build_structure_reader(output):
    return build_go_driver(STRUCTURE_READER, output)


def explicit_struct_paths(reader, source):
    result = run_process([reader], stdin=json.dumps(source))
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout)


def hover_parts(hover):
    """Read the documented Markdown label and its VELNORA expression slot."""
    assert hover is not None
    contents = hover["contents"]
    assert contents["kind"] == "markdown"
    documentation, separator, constraint = contents["value"].replace("\r\n", "\n").partition("Unified with:")
    assert separator, hover
    constraint = constraint.strip()
    if constraint.startswith("```velnora\n") and constraint.endswith("\n```"):
        constraint = constraint[len("```velnora\n"):-len("\n```")]
    else:
        assert constraint.startswith("`") and constraint.endswith("`"), hover
        constraint = constraint[1:-1]
    assert constraint.strip(), hover
    return documentation, constraint


def source_tokens(source):
    """Ignore layout between tokens, retaining literal contents and identifiers."""
    return re.findall(
        r"(?s)//[^\n]*|/\*.*?\*/|\#*(?:\"{3}.*?\"{3}|'{3}.*?'{3}|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*')\#*|[\w$]+|[^\s]",
        source)
