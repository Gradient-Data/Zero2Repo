# feature: F00
"""Public-interface machinery shared by the feature suites.

Commands are explicit argv sequences. Children keep the product directory (the
judge's initial cwd); temporary projects are selected through caller-owned CLI
arguments or protocol parameters. No helper changes the parent's cwd or env.
Product exits are observations, not assertions. Launch, timeout, transport and
malformed-output failures raise HelperError, retaining evidence. RPC errors raise
RpcError; request_raw exposes their complete wire envelopes when needed.

The plan leaves human/watch/type grammars unresolved. Their parsers are explicit
caller arguments; no output layout, type equivalence, or feature rule is guessed.
Feature suites own expectations and semantic comparisons. No services are needed
for these local file and stdio transports.
"""

import contextlib as _contextlib
import dataclasses as _dataclasses
import json as _json
import math as _math
import os as _os
import pathlib as _pathlib
import selectors as _selectors
import signal as _signal
import subprocess as _subprocess
import tempfile as _tempfile
import time as _time
import urllib.parse as _urlparse

__all__ = [
    "HelperError", "RpcError", "CommandResult", "environment", "project",
    "write_files", "write_json", "read_json", "file_uri", "uri_path",
    "source_position", "position_offset", "apply_text_edits", "apply_workspace_edit",
    "run_command", "parse_json", "parse_report", "classify_status",
    "Process", "JsonRpc", "LspClient", "TypeServerClient", "decode_references",
]


class HelperError(AssertionError):
    """Machinery failure, never a product answer; evidence contains raw observations."""

    def __init__(self, message, evidence=None):
        """Return None, retaining evidence on this exception; does not substitute results."""
        self.evidence = evidence
        super().__init__(message + ("\nEvidence: " + repr(evidence) if evidence is not None else ""))


class RpcError(HelperError):
    """JSON-RPC failure retaining response/code/data verbatim, distinct from null results."""

    def __init__(self, response):
        """Return None and retain a complete RPC error response; malformed input raises."""
        self.response = response
        self.code = response["error"]["code"]
        self.data = response["error"].get("data")
        super().__init__("JSON-RPC request failed", response)


def _timeout(value):
    if not isinstance(value, (int, float)) or not _math.isfinite(value) or value <= 0:
        raise HelperError("Timeout must be positive and finite", value)
    return float(value)


def _remaining(deadline):
    left = deadline - _time.monotonic()
    if left <= 0:
        raise HelperError("Observation deadline expired")
    return left


def environment(overrides=None, *, base=None):
    """Return an independent environment; None overrides remove keys; invalid values raise.

    Copy the parent by default; base={} creates a fully controlled environment.
    Interpreter selection and package search locations are caller-owned settings.
    """
    result = dict(_os.environ if base is None else base)
    for key, value in (overrides or {}).items():
        if value is None:
            result.pop(key, None)
        else:
            result[key] = _os.fspath(value) if isinstance(value, _os.PathLike) else str(value)
    return result


@_contextlib.contextmanager
def project(files=None, *, parent=None):
    """Yield an isolated temporary Path, removing it on exit; filesystem errors raise.

    File values are exact str or bytes, including caller-written JSONC/TOML.
    This neither changes cwd nor configures analysis or installs packages.
    """
    with _tempfile.TemporaryDirectory(prefix="suite-project-", dir=parent) as directory:
        root = _pathlib.Path(directory)
        write_files(root, files or {})
        yield root


def _owned_path(root, name):
    root = _pathlib.Path(root).resolve()
    name = _pathlib.Path(name)
    if name.is_absolute():
        raise HelperError("Project filename must be relative", str(name))
    path = (root / name).resolve()
    if root not in path.parents:
        raise HelperError("Path escapes the caller-owned project", str(path))
    return path


def write_files(root, files):
    """Write relative-name/text-or-bytes pairs; return Paths; invalid paths/content/I/O raise."""
    paths = []
    for name, contents in files.items():
        path = _owned_path(root, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(contents, bytes):
            path.write_bytes(contents)
        elif isinstance(contents, str):
            with path.open("w", encoding="utf-8", newline="") as stream:
                stream.write(contents)
        else:
            raise HelperError("File content must be text or bytes", name)
        paths.append(path)
    return paths


def write_json(path, value):
    """Return Path after writing caller data as UTF-8 JSON; serialization/I/O failures raise."""
    text = _json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    path = _pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def read_json(path):
    """Return JSON parsed from the named file; missing/unreadable/malformed files raise."""
    return parse_json(_pathlib.Path(path).read_text(encoding="utf-8"))


def file_uri(path):
    """Return an absolute file URI; invalid path conversion raises, no process is run."""
    return _pathlib.Path(path).absolute().as_uri()


def uri_path(uri):
    """Return local Path for a file URI; nonlocal/nonfile/query/fragment URIs raise."""
    parts = _urlparse.urlsplit(uri)
    if parts.scheme != "file" or parts.netloc not in ("", "localhost") or parts.query or parts.fragment:
        raise HelperError("Expected a local file URI", uri)
    return _pathlib.Path(_urlparse.unquote(parts.path, errors="strict"))


def source_position(text, marker, *, occurrence=0, offset=0):
    """Return zero-based UTF-16 LSP position at a literal marker plus codepoint offset.

    occurrence is zero-based; missing markers and out-of-document offsets raise.
    Source is not rewritten, and markers have no product-specific meaning.
    """
    if not marker or type(occurrence) is not int or occurrence < 0:
        raise HelperError("Expected a nonempty marker and nonnegative occurrence")
    start = 0
    for _ in range(occurrence + 1):
        found = text.find(marker, start)
        if found < 0:
            raise HelperError("Source marker not found", marker)
        start = found + len(marker)
    target = found + offset
    if not 0 <= target <= len(text):
        raise HelperError("Marker offset outside source", target)
    prefix = text[:target]
    return {"line": prefix.count("\n"),
            "character": len(prefix.rsplit("\n", 1)[-1].encode("utf-16-le")) // 2}


def position_offset(text, position):
    """Return codepoint offset for a zero-based UTF-16 position; invalid coordinates raise."""
    line, column = position["line"], position["character"]
    if type(line) is not int or type(column) is not int or line < 0 or column < 0:
        raise HelperError("Invalid LSP position", position)
    lines = text.split("\n")
    if line >= len(lines):
        raise HelperError("LSP line outside document", position)
    content = lines[line].removesuffix("\r")
    units = 0
    for index in range(len(content) + 1):
        if units == column:
            return sum(len(part) + 1 for part in lines[:line]) + index
        if index < len(content):
            units += len(content[index].encode("utf-16-le")) // 2
    raise HelperError("LSP column outside line or inside surrogate pair", position)


def apply_text_edits(text, edits):
    """Return text after simultaneous LSP TextEdits; invalid/overlapping ranges raise.

    Equal-position insertions preserve array order. Syntax and intended symbol
    relationships are inspected by callers, not asserted by this transformation.
    """
    spans = []
    for index, edit in enumerate(edits):
        start = position_offset(text, edit["range"]["start"])
        end = position_offset(text, edit["range"]["end"])
        if end < start or not isinstance(edit["newText"], str):
            raise HelperError("Invalid TextEdit", edit)
        spans.append((start, end, index, edit["newText"]))
    ordered = sorted(spans)
    prior_start = prior_end = -1
    for start, end, _, _ in ordered:
        if start < prior_end or (start == prior_start and end > start):
            raise HelperError("Overlapping TextEdits", edits)
        prior_start, prior_end = start, end
    for start, end, _, replacement in reversed(ordered):
        text = text[:start] + replacement + text[end:]
    return text


def apply_workspace_edit(documents, edit, *, versions=None):
    """Return a new URI->text map after WorkspaceEdit; invalid edits/versions raise.

    Handles changes, versioned documentChanges, create/rename/delete resources.
    No disk writes occur. Versioned edits require caller versions; resource
    operations affect exact URI keys. Null is not coerced to an empty edit.
    """
    result = dict(documents)
    if not isinstance(edit, dict):
        raise HelperError("Expected WorkspaceEdit object", edit)
    if "changes" in edit and "documentChanges" in edit:
        raise HelperError("WorkspaceEdit supplies both edit forms", edit)
    for uri, edits in edit.get("changes", {}).items():
        result[uri] = apply_text_edits(result[uri], edits)
    for change in edit.get("documentChanges", []):
        if "textDocument" in change:
            document = change["textDocument"]
            uri, version = document["uri"], document.get("version")
            if version is not None and (versions is None or versions.get(uri) != version):
                raise HelperError("Edit version differs from client version", change)
            result[uri] = apply_text_edits(result[uri], change["edits"])
            continue
        kind, options = change["kind"], change.get("options", {})
        if kind == "create":
            uri = change["uri"]
            if uri in result and not options.get("overwrite"):
                if options.get("ignoreIfExists"):
                    continue
                raise HelperError("CreateFile target exists", uri)
            result[uri] = ""
        elif kind == "rename":
            old, new = change["oldUri"], change["newUri"]
            if new in result and not options.get("overwrite"):
                if options.get("ignoreIfExists"):
                    continue
                raise HelperError("RenameFile target exists", new)
            result[new] = result.pop(old)
        elif kind == "delete":
            uri = change["uri"]
            if uri not in result and not options.get("ignoreIfNotExists"):
                raise HelperError("DeleteFile target does not exist", uri)
            result.pop(uri, None)
        else:
            raise HelperError("Unknown resource operation", change)
    return result


@_dataclasses.dataclass(frozen=True)
class CommandResult:
    """Observed argv/cwd/returncode/stdout/stderr, with UTF-8 text channels.

    All nonnegative exits remain data. Signal termination and machinery errors
    raise before a result is returned; no product status is asserted here.
    """

    argv: tuple
    cwd: str
    returncode: int
    stdout: str
    stderr: str

    def json(self, *, channel="stdout"):
        """Return JSON from the explicitly named channel; invalid channel/JSON raises."""
        if channel not in ("stdout", "stderr"):
            raise HelperError("Unknown output channel", channel)
        return parse_json(getattr(self, channel), evidence=self)


def parse_json(text, *, evidence=None):
    """Return parsed JSON; malformed input, nonfinite constants and duplicate keys raise."""
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate JSON key: " + key)
            result[key] = value
        return result

    def constant(value):
        raise ValueError("Non-JSON constant: " + value)

    try:
        return _json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
    except (ValueError, TypeError, UnicodeError) as error:
        raise HelperError("Cannot parse JSON: " + str(error), text if evidence is None else evidence) from error


def parse_report(text, parser):
    """Return parser(text) using a caller-supplied published grammar; parse errors raise.

    For human/dependency/search-path/revelation/type reports or framed watch
    cycles. No leftover-text scan or association guessing occurs. Use parse_json
    for JSON. Semantic type comparison remains a feature-suite responsibility.
    """
    try:
        return parser(text)
    except Exception as error:
        raise HelperError("Report parser failed: " + str(error), text) from error


def classify_status(result, statuses):
    """Return caller-supplied statuses[result.returncode]; unknown statuses raise with evidence."""
    if result.returncode not in statuses:
        raise HelperError("Unclassified exit status", result)
    return statuses[result.returncode]


class Process:
    """Owned stdio process with bounded I/O and retained stdout/stderr bytearrays.

    argv is explicit, never shell text. cwd defaults to the judge's product cwd
    and must name the product when supplied; no automatic project chdir occurs.
    env is complete or None to inherit. I/O and deadline errors raise HelperError;
    wait exposes raw exit status, including negative signal codes.
    """

    def __init__(self, argv, *, cwd=None, env=None, timeout=30):
        """Launch argv, returning None; invalid argv/launch failures raise with evidence."""
        if isinstance(argv, (str, bytes)) or not argv:
            raise HelperError("Expected a nonempty argv sequence", argv)
        self.argv = tuple(_os.fspath(arg) for arg in argv)
        self.cwd = str(_pathlib.Path.cwd() if cwd is None else _pathlib.Path(cwd).resolve())
        self.timeout = _timeout(timeout)
        self.stdout, self.stderr = bytearray(), bytearray()
        self._closed = False
        self._selector = _selectors.DefaultSelector()
        try:
            self._child = _subprocess.Popen(self.argv, cwd=self.cwd, env=env,
                stdin=_subprocess.PIPE, stdout=_subprocess.PIPE, stderr=_subprocess.PIPE,
                start_new_session=True, bufsize=0)
            for name in ("stdout", "stderr"):
                pipe = getattr(self._child, name)
                _os.set_blocking(pipe.fileno(), False)
                self._selector.register(pipe, _selectors.EVENT_READ, name)
            _os.set_blocking(self._child.stdin.fileno(), False)
        except (OSError, ValueError) as error:
            if hasattr(self, "_child"):
                self.close()
            else:
                self._selector.close()
            raise HelperError("Cannot launch process: " + str(error), self.argv) from error

    def evidence(self):
        """Return argv/cwd/raw status/exact byte channels; status None denotes a live child."""
        return {"argv": self.argv, "cwd": self.cwd, "returncode": self._child.poll(),
                "stdout": bytes(self.stdout), "stderr": bytes(self.stderr)}

    def _pump(self, timeout):
        chunks = []
        for key, _ in self._selector.select(timeout):
            try:
                data = _os.read(key.fileobj.fileno(), 65536)
            except BlockingIOError:
                continue
            except OSError as error:
                raise HelperError("Cannot read output", self.evidence()) from error
            if not data:
                self._selector.unregister(key.fileobj)
            else:
                getattr(self, key.data).extend(data)
                chunks.append((key.data, data))
        return chunks

    def read(self, *, timeout=None):
        """Return next list of (channel, bytes) chunks; EOF/deadline/I/O failures raise."""
        deadline = _time.monotonic() + _timeout(self.timeout if timeout is None else timeout)
        try:
            while True:
                if not self._selector.get_map():
                    raise HelperError("Process output ended", self.evidence())
                chunks = self._pump(_remaining(deadline))
                if chunks:
                    return chunks
        except HelperError as error:
            raise HelperError(str(error), self.evidence()) from error

    def write(self, data, *, timeout=None):
        """Write bytes to stdin, return None; broken pipes/deadlines/I/O failures raise."""
        deadline = _time.monotonic() + _timeout(self.timeout if timeout is None else timeout)
        data = memoryview(data)
        with _selectors.DefaultSelector() as writer:
            try:
                writer.register(self._child.stdin, _selectors.EVENT_WRITE)
                while data:
                    left = _remaining(deadline)
                    self._pump(0)
                    if not writer.select(min(left, 0.05)):
                        continue
                    try:
                        count = _os.write(self._child.stdin.fileno(), data[:65536])
                    except BlockingIOError:
                        continue
                    if count <= 0:
                        raise HelperError("stdin made no progress", self.evidence())
                    data = data[count:]
            except (OSError, ValueError, HelperError) as error:
                raise HelperError("Cannot write input: " + str(error), self.evidence()) from error

    def end_input(self):
        """Close stdin, return None; close errors raise and output remains readable."""
        self._child.stdin.close()

    def wait(self, *, timeout=None):
        """Drain output and return raw exit code; bounded wait/I/O failures raise with evidence."""
        deadline = _time.monotonic() + _timeout(self.timeout if timeout is None else timeout)
        try:
            while self._selector.get_map():
                self._pump(_remaining(deadline))
            return self._child.wait(timeout=_remaining(deadline))
        except (HelperError, _subprocess.TimeoutExpired) as error:
            raise HelperError("Process did not complete before deadline", self.evidence()) from error

    def observe(self, parser, *, channel="stdout", start=0, timeout=None):
        """Return (value, end_byte_offset) for a caller-framed stream item, or raise.

        parser(bytes_since_start) returns None for incomplete input, otherwise
        (value, consumed_bytes). It must implement the published cycle/report
        grammar; malformed input, invalid consumed lengths, EOF or deadline raise.
        """
        if channel not in ("stdout", "stderr") or start < 0:
            raise HelperError("Invalid stream observation channel/offset")
        deadline = _time.monotonic() + _timeout(self.timeout if timeout is None else timeout)
        while True:
            raw = bytes(getattr(self, channel)[start:])
            parsed = parse_report(raw, parser)
            if parsed is not None:
                value, consumed = parsed
                if type(consumed) is not int or not 0 < consumed <= len(raw):
                    raise HelperError("Invalid parser consumed length", parsed)
                return value, start + consumed
            self.read(timeout=_remaining(deadline))

    def close(self):
        """Terminate only this owned process group, return status; bounded cleanup errors raise."""
        if self._closed:
            return self._child.returncode
        self._closed = True
        try:
            try:
                _os.killpg(self._child.pid, _signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                self.wait(timeout=2)
            except HelperError:
                try:
                    _os.killpg(self._child.pid, _signal.SIGKILL)
                except ProcessLookupError:
                    pass
                self.wait(timeout=2)
            return self._child.returncode
        finally:
            self._selector.close()
            for pipe in (self._child.stdin, self._child.stdout, self._child.stderr):
                pipe.close()

    def __enter__(self):
        """Return this process; launch failures already raised during construction."""
        return self

    def __exit__(self, exc_type, exc, traceback):
        """Close owned processes, return False; exceptions are never suppressed."""
        self.close()
        return False


def run_command(argv, *, cwd=None, env=None, input=None, timeout=30):
    """Return CommandResult with raw nonnegative exit status and UTF-8 output.

    input is str/bytes/None (EOF). Launch/I/O/deadline/UTF-8 failures and signal
    termination raise with evidence. cwd remains the product directory, not the
    fixture project. Callers invoking package managers must use absolute paths.
    """
    deadline = _time.monotonic() + _timeout(timeout)
    with Process(argv, cwd=cwd, env=env, timeout=timeout) as process:
        if input is not None:
            process.write(input.encode("utf-8") if isinstance(input, str) else input,
                          timeout=_remaining(deadline))
        process.end_input()
        status = process.wait(timeout=_remaining(deadline))
        if status < 0:
            raise HelperError("Product terminated by signal", process.evidence())
        try:
            stdout, stderr = process.stdout.decode("utf-8"), process.stderr.decode("utf-8")
        except UnicodeError as error:
            raise HelperError("Product output is not UTF-8", process.evidence()) from error
        return CommandResult(process.argv, process.cwd, status, stdout, stderr)


class JsonRpc:
    """Content-Length framed JSON-RPC 2.0 over an owned stdio Process.

    traffic retains direction and parsed messages; process retains exact bytes.
    Responses and notifications are never conflated. Server requests need explicit
    handlers; unsupported requests receive -32601 and raise HelperError.
    """

    def __init__(self, argv, *, cwd=None, env=None, timeout=30, handlers=None):
        """Start transport, return None; launch failures raise; no initialization is implied."""
        self.process = Process(argv, cwd=cwd, env=env, timeout=timeout)
        self.timeout = _timeout(timeout)
        self.handlers = dict(handlers or {})
        self.traffic, self.notifications, self.server_requests = [], [], []
        self._responses, self._outstanding = {}, set()
        self._next_id, self._cursor = 0, 0

    def send(self, message, *, timeout=None):
        """Send one JSON message, return None; encoding/transport/deadline failures raise."""
        try:
            body = _json.dumps(message, ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (ValueError, TypeError, UnicodeError) as error:
            raise HelperError("Cannot encode RPC message", message) from error
        self.process.write(b"Content-Length: " + str(len(body)).encode("ascii") + b"\r\n\r\n" + body,
                           timeout=self.timeout if timeout is None else timeout)
        self.traffic.append(("sent", message))

    def notify(self, method, params=None, *, timeout=None):
        """Send notification, return None; None omits params; encoding/transport errors raise."""
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        self.send(message, timeout=timeout)

    def _receive(self, deadline):
        while True:
            raw = bytes(self.process.stdout[self._cursor:])
            boundary = raw.find(b"\r\n\r\n")
            if boundary >= 0:
                try:
                    headers = {}
                    for line in raw[:boundary].decode("ascii").split("\r\n"):
                        key, value = line.split(":", 1)
                        key = key.strip().lower()
                        if key in headers:
                            raise ValueError("Duplicate header")
                        headers[key] = value.strip()
                    length_text = headers["content-length"]
                    if not length_text.isascii() or not length_text.isdecimal():
                        raise ValueError("Invalid Content-Length")
                    length = int(length_text)
                except (ValueError, KeyError, UnicodeError) as error:
                    raise HelperError("Malformed RPC header", raw) from error
                end = boundary + 4 + length
                if len(raw) >= end:
                    message = parse_json(raw[boundary + 4:end])
                    self._cursor += end
                    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
                        raise HelperError("Malformed RPC envelope", message)
                    self.traffic.append(("received", message))
                    return message
            if boundary < 0 and len(raw) > 65536:
                raise HelperError("RPC header exceeds transport bound", raw)
            self.process.read(timeout=_remaining(deadline))

    def _dispatch(self, message, deadline):
        if "method" in message:
            if "id" not in message:
                self.notifications.append(message)
                return
            self.server_requests.append(message)
            handler = self.handlers.get(message["method"])
            if handler is None:
                self.send({"jsonrpc": "2.0", "id": message["id"], "error": {
                    "code": -32601, "message": "No client handler registered"}}, timeout=_remaining(deadline))
                raise HelperError("Unhandled server request", message)
            try:
                result = handler(message.get("params"))
            except Exception as error:
                raise HelperError("Client request handler failed", message) from error
            self.send({"jsonrpc": "2.0", "id": message["id"], "result": result}, timeout=_remaining(deadline))
        else:
            identifier = message.get("id")
            if type(identifier) is not int or identifier not in self._outstanding:
                raise HelperError("Unmatched/duplicate RPC response", message)
            if ("result" in message) == ("error" in message):
                raise HelperError("RPC response needs exactly one outcome", message)
            if "error" in message:
                error = message["error"]
                if not isinstance(error, dict) or type(error.get("code")) is not int or not isinstance(error.get("message"), str):
                    raise HelperError("Malformed RPC error", message)
            self._outstanding.remove(identifier)
            self._responses[identifier] = message

    def request_raw(self, method, params=None, *, timeout=None):
        """Return the complete matched response, including errors; transport/deadline failures raise."""
        deadline = _time.monotonic() + _timeout(self.timeout if timeout is None else timeout)
        self._next_id += 1
        identifier = self._next_id
        self._outstanding.add(identifier)
        message = {"jsonrpc": "2.0", "id": identifier, "method": method}
        if params is not None:
            message["params"] = params
        self.send(message, timeout=_remaining(deadline))
        try:
            while identifier not in self._responses:
                self._dispatch(self._receive(deadline), deadline)
        except HelperError as error:
            raise HelperError(str(error), {"process": self.process.evidence(), "traffic": self.traffic}) from error
        return self._responses.pop(identifier)

    def request(self, method, params=None, *, timeout=None):
        """Return exact result, including null; RPC errors raise RpcError, transport errors raise."""
        response = self.request_raw(method, params, timeout=timeout)
        if "error" in response:
            raise RpcError(response)
        return response["result"]

    def wait_notification(self, method, predicate=None, *, after=0, timeout=None):
        """Return (queue_index, message) matching method/predicate at index >= after.

        Queue entries persist. Capture len(notifications) before a mutation and
        use a state/version predicate or explicit protocol barrier. No match by
        deadline or EOF raises; it never represents an empty product result.
        """
        deadline = _time.monotonic() + _timeout(self.timeout if timeout is None else timeout)
        if type(after) is not int or after < 0:
            raise HelperError("Invalid notification cursor", after)
        cursor = after
        try:
            while True:
                while cursor < len(self.notifications):
                    index, message = cursor, self.notifications[cursor]
                    cursor += 1
                    if message["method"] == method and (predicate is None or predicate(message.get("params"))):
                        return index, message
                self._dispatch(self._receive(deadline), deadline)
        except HelperError as error:
            raise HelperError(str(error), {"process": self.process.evidence(), "traffic": self.traffic}) from error

    def wait_server_request(self, method, predicate=None, *, after=0, timeout=None):
        """Return a handled server request, allowing it before or after a response."""
        deadline = _time.monotonic() + _timeout(self.timeout if timeout is None else timeout)
        if type(after) is not int or after < 0:
            raise HelperError("Invalid server-request cursor", after)
        cursor = after
        try:
            while True:
                while cursor < len(self.server_requests):
                    index, message = cursor, self.server_requests[cursor]
                    cursor += 1
                    if message["method"] == method and (predicate is None or predicate(message.get("params"))):
                        return index, message
                self._dispatch(self._receive(deadline), deadline)
        except HelperError as error:
            raise HelperError(str(error), {"process": self.process.evidence(), "traffic": self.traffic}) from error

    def shutdown(self, *, timeout=None):
        """Perform LSP shutdown/exit, return raw exit status; RPC/I/O/deadline failures raise."""
        deadline = _time.monotonic() + _timeout(self.timeout if timeout is None else timeout)
        self.request("shutdown", timeout=_remaining(deadline))
        self.notify("exit", timeout=_remaining(deadline))
        self.process.end_input()
        return self.process.wait(timeout=_remaining(deadline))

    def close(self):
        """Terminate the owned process group, return raw status; cleanup failures raise."""
        return self.process.close()

    def __enter__(self):
        """Return this transport; no handshake or product behavior is assumed."""
        return self

    def __exit__(self, exc_type, exc, traceback):
        """Close owned processes, return False; exceptions are never suppressed."""
        self.close()
        return False


class LspClient(JsonRpc):
    """LSP conveniences with caller-owned initialization, configuration and documents.

    No checking mode, diagnostic scope or product extension is selected implicitly.
    Generic request supports navigation/completion without result coercion.
    """

    def __init__(self, *args, configuration=None, handlers=None, **kwargs):
        """Start transport, return None; launch/configuration-handler failures raise.

        configuration is callable(params)->results or None. Registrations are
        recorded/acknowledged; other requests need explicit handlers, including
        workspace/applyEdit. Nothing silently claims that an edit was applied.
        """
        handlers = dict(handlers or {})
        self.registrations, self.documents, self.versions = {}, {}, {}
        if configuration is not None:
            handlers.setdefault("workspace/configuration", configuration)
        handlers.setdefault("client/registerCapability", self._register)
        handlers.setdefault("client/unregisterCapability", self._unregister)
        super().__init__(*args, handlers=handlers, **kwargs)

    def _register(self, params):
        for registration in params["registrations"]:
            self.registrations[registration["id"]] = registration
        return None

    def _unregister(self, params):
        for registration in params["unregisterations"]:
            del self.registrations[registration["id"]]
        return None

    def initialize(self, params, *, timeout=None):
        """Return initialize result then send initialized; exact caller params, errors raise."""
        deadline = _time.monotonic() + _timeout(self.timeout if timeout is None else timeout)
        result = self.request("initialize", params, timeout=_remaining(deadline))
        self.notify("initialized", {}, timeout=_remaining(deadline))
        return result

    def open_document(self, uri, text, *, version=1, language_id="python"):
        """Send didOpen, retain client text/version, return None; duplicate docs/I/O errors raise."""
        if uri in self.documents:
            raise HelperError("Document already open in client", uri)
        self.notify("textDocument/didOpen", {"textDocument": {
            "uri": uri, "languageId": language_id, "version": version, "text": text}})
        self.documents[uri], self.versions[uri] = text, version

    def change_document(self, uri, changes, *, version):
        """Send didChange, update text, return None; invalid versions/ranges/I/O raise.

        changes is full-replacement str or sequential content-change objects.
        No publication is assumed; diagnostics requires explicit state correlation.
        """
        if version <= self.versions[uri]:
            raise HelperError("Client document version must increase", version)
        changes = [{"text": changes}] if isinstance(changes, str) else changes
        text = self.documents[uri]
        for change in changes:
            text = (apply_text_edits(text, [{"range": change["range"], "newText": change["text"]}])
                    if "range" in change else change["text"])
        self.notify("textDocument/didChange", {"textDocument": {"uri": uri, "version": version},
                                               "contentChanges": changes})
        self.documents[uri], self.versions[uri] = text, version

    def close_document(self, uri):
        """Send didClose, release client buffer, return None; unknown docs/I/O errors raise."""
        if uri not in self.documents:
            raise HelperError("Document not open in client", uri)
        self.notify("textDocument/didClose", {"textDocument": {"uri": uri}})
        del self.documents[uri]
        del self.versions[uri]

    def configure(self, settings):
        """Send exact didChangeConfiguration settings, return None; transport failures raise.

        Omitted settings stay omitted; no restart occurs. Update configuration
        callback state separately when the server obtains settings by request.
        """
        self.notify("workspace/didChangeConfiguration", {"settings": settings})

    def diagnostics(self, uri, *, predicate, after=0, timeout=None):
        """Return publishDiagnostics params matching URI and required state predicate.

        Retain version and diagnostic carriers verbatim, including empty lists.
        predicate(params) must correlate the requested document state. EOF,
        deadline and transport errors raise rather than implying no diagnostics.
        """
        _, message = self.wait_notification("textDocument/publishDiagnostics",
            lambda params: params["uri"] == uri and predicate(params), after=after, timeout=timeout)
        return message["params"]

    def at(self, method, uri, position, *, extra=None, timeout=None):
        """Return exact document/position request result; RPC/transport/deadline errors raise."""
        params = dict(extra or {})
        params.update(textDocument={"uri": uri}, position=position)
        return self.request(method, params, timeout=timeout)

    def references(self, uri, position, *, include_declaration, timeout=None):
        """Return exact references result with explicit includeDeclaration; RPC/I/O errors raise."""
        return self.at("textDocument/references", uri, position,
            extra={"context": {"includeDeclaration": include_declaration}}, timeout=timeout)

    def execute_command(self, command, arguments, *, timeout=None):
        """Return exact executeCommand result using caller command/arguments; errors raise."""
        return self.request("workspace/executeCommand", {"command": command, "arguments": arguments}, timeout=timeout)


def _snapshot_number(value):
    if type(value) is not int and not (type(value) is float and _math.isfinite(value)):
        raise HelperError("Expected a finite numeric snapshot identifier", value)
    return value


class TypeServerClient(LspClient):
    """LSP transport plus Type Server requests, retaining opaque snapshots and type payloads.

    Generic request/notify accepts caller-owned node, notebook, import, search-path
    and redirection payloads. Only the published numeric snapshot wire form is validated here; feature suites assert stale-error and type semantics.
    """

    def snapshot(self, *, timeout=None):
        """Return the opaque numeric getSnapshot result; malformed types or RPC/I/O failures raise."""
        return _snapshot_number(self.request("typeServer/getSnapshot", timeout=timeout))

    def protocol_version(self, *, timeout=None):
        """Return exact supported-protocol-version result; RPC/transport failures raise."""
        return self.request("typeServer/getSupportedProtocolVersion", timeout=timeout)

    def node_request(self, method, node, snapshot, *, timeout=None):
        """Return exact node/declaration query using arg/snapshot; RPC/transport errors raise."""
        return self.request(method, {"arg": node, "snapshot": snapshot}, timeout=timeout)

    def snapshot_changed(self, *, after=0, predicate=None, timeout=None):
        """Return snapshotChanged params after validating numeric old/new; preserve their values."""
        def valid(params):
            _snapshot_number(params["old"])
            _snapshot_number(params["new"])
            return predicate is None or predicate(params)
        _, message = self.wait_notification("typeServer/snapshotChanged", valid, after=after, timeout=timeout)
        return message["params"]


def decode_references(value, resolve_reference, *, max_depth=64, max_nodes=10000):
    """Return expanded JSON using a caller-supplied public reference decoder.

    resolve_reference(object) returns (identity, payload) for references, otherwise
    None; missing references must raise. Inline values are preserved; repeated
    references expand equivalently. Cycles and traversal bounds raise, never
    silently truncate. No handle spelling, type meaning, or ordering is inferred.
    """
    if type(max_depth) is not int or type(max_nodes) is not int or max_depth < 0 or max_nodes < 1:
        raise HelperError("Invalid reference traversal bounds")
    remaining = max_nodes

    def visit(item, depth, active):
        nonlocal remaining
        remaining -= 1
        if remaining < 0 or depth > max_depth:
            raise HelperError("Reference traversal bound exceeded", value)
        if isinstance(item, dict):
            reference = resolve_reference(item)
            if reference is not None:
                identity, payload = reference
                if identity in active:
                    raise HelperError("Cyclic reference requires graph-aware caller handling", identity)
                return visit(payload, depth + 1, active | {identity})
            return {key: visit(child, depth + 1, active) for key, child in item.items()}
        if isinstance(item, list):
            return [visit(child, depth + 1, active) for child in item]
        if item is None or isinstance(item, (str, int, float, bool)):
            return item
        raise HelperError("Payload is not JSON", item)

    return visit(value, 0, set())
