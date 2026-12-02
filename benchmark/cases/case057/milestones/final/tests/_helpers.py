# feature: F00
"""Shared public-interface drivers; no product defaults or behavior oracles.

Commands run in the product working directory, inherited from pytest. Supply
executables (prefer absolute paths), flags, routes, encodings and predicates at
the call site. Support files should be addressed relative to the caller's
``__file__``, never by changing the child working directory. No packages are
installed here. Specialized protocols and semantic oracles belong in FNN_helpers.

Nonzero command exits and HTTP error statuses are observations, not exceptions.
Driver, timeout, transport and decoding failures raise. Local peer services are
supported for offline integration; no external services are contacted implicitly.
"""

import contextlib as _contextlib
import dataclasses as _dc
import http.server as _http_server
import json as _json
import math as _math
import os as _os
import pathlib as _pathlib
import signal as _signal
import socketserver as _socketserver
import subprocess as _subprocess
import tempfile as _tempfile
import threading as _threading
import time as _time
import urllib.error as _urlerror
import urllib.parse as _urlparse
import urllib.request as _urlrequest
import xml.etree.ElementTree as _etree


def _positive(value):
    if not _math.isfinite(value) or value <= 0:
        raise ValueError("timeout/interval must be positive and finite")
    return value


def _command(command):
    if isinstance(command, (str, bytes, _os.PathLike)):
        raise TypeError("command must be an argument sequence, not a shell string")
    result = tuple(_os.fspath(arg) for arg in command)
    if not result:
        raise ValueError("command must not be empty")
    return result


def child_environment(overrides=None):
    """Return inherited environment with overrides; None values remove keys.

    Does not mutate the parent; invalid environment values raise when used.
    """
    result = _os.environ.copy()
    for key, value in (overrides or {}).items():
        if value is None:
            result.pop(key, None)
        else:
            result[key] = _os.fspath(value)
    return result


@_dc.dataclass(frozen=True)
class CommandResult:
    """Captured argv, returncode and byte stdout/stderr; negative status is a signal.

    Nonzero exits are retained. Construction/decoding errors raise normally.
    """

    args: tuple
    returncode: int
    stdout: bytes
    stderr: bytes

    def stdout_text(self, encoding="utf-8"):
        """Return strictly decoded stdout; decoding errors raise; status is unchanged."""
        return self.stdout.decode(encoding)

    def stderr_text(self, encoding="utf-8"):
        """Return strictly decoded stderr; decoding errors raise; status is unchanged."""
        return self.stderr.decode(encoding)


def run_command(command, *, input=None, env=None, timeout=30, encoding="utf-8"):
    """Return CommandResult for argv in the current product directory, without a shell.

    Input accepts bytes or text. Nonzero status is returned; launch errors raise
    OSError and expiration raises AssertionError with partial channels. The timed
    out child is killed and reaped by subprocess.run.
    """
    args = _command(command)
    if isinstance(input, str):
        input = input.encode(encoding)
    try:
        result = _subprocess.run(
            args, input=input, stdout=_subprocess.PIPE, stderr=_subprocess.PIPE,
            cwd=_os.getcwd(), env=child_environment(env), timeout=_positive(timeout),
        )
    except _subprocess.TimeoutExpired as exc:
        raise AssertionError(
            f"Command exceeded {timeout}s: {args!r}\n"
            f"stdout={exc.stdout!r}\nstderr={exc.stderr!r}"
        ) from exc
    return CommandResult(args, result.returncode, result.stdout, result.stderr)


class ManagedProcess:
    """Own one child with file-backed captured channels and bounded lifecycle calls.

    Construction starts supplied argv in the product directory. Context exit
    terminates then, if necessary, kills only this child and reaps it. Nonzero
    status is observed, never asserted; launch/IO errors and wait expiration raise.
    Use a fresh instance with the same arguments/files for restart observations.
    """

    def __init__(self, command, *, env=None, input=None, encoding="utf-8", stop_timeout=5):
        """Start argv; return an owner. Input is preloaded; stdin then reaches EOF.

        Launch and input errors raise; no readiness or exit behavior is assumed.
        """
        self.args = _command(command)
        self.stop_timeout = _positive(stop_timeout)
        self._closed = False
        self._out = _tempfile.TemporaryFile()
        self._err = _tempfile.TemporaryFile()
        try:
            with _tempfile.TemporaryFile() as source:
                if input is not None:
                    source.write(input.encode(encoding) if isinstance(input, str) else input)
                source.seek(0)
                self._child = _subprocess.Popen(
                    self.args, stdin=source, stdout=self._out, stderr=self._err,
                    cwd=_os.getcwd(), env=child_environment(env),
                )
        except BaseException:
            self._out.close()
            self._err.close()
            raise

    @property
    def pid(self):
        """Return the owned child's PID; this does not imply it is still running."""
        return self._child.pid

    @property
    def returncode(self):
        """Return None while alive, exit code when done, or negative signal number."""
        return self._child.poll()

    def output(self):
        """Return current (stdout, stderr) bytes; IO errors raise, status is separate."""
        if self._closed:
            return self._final_output
        # pread leaves the child's shared file offsets untouched.
        return tuple(_os.pread(f.fileno(), _os.fstat(f.fileno()).st_size, 0)
                     for f in (self._out, self._err))

    def send_signal(self, signum):
        """Send signum to the owned child, returning None; OS errors propagate."""
        self._child.send_signal(signum)

    def wait(self, timeout=10):
        """Return CommandResult after exit; expiration raises AssertionError with logs.

        The owner remains responsible for cleanup after a wait timeout.
        """
        try:
            status = self._child.wait(timeout=_positive(timeout))
        except _subprocess.TimeoutExpired as exc:
            raise AssertionError(f"Child {self.args!r} did not exit: {self.output()!r}") from exc
        out, err = self.output()
        return CommandResult(self.args, status, out, err)

    def stop(self, *, force=False, timeout=None):
        """Terminate or kill this child and return CommandResult, preserving exit status.

        Graceful-stop expiration escalates to kill with a second bounded wait;
        failure to reap raises. An already exited child is simply observed.
        """
        bound = self.stop_timeout if timeout is None else _positive(timeout)
        if self.returncode is None:
            self._child.send_signal(_signal.SIGKILL if force else _signal.SIGTERM)
            try:
                self._child.wait(timeout=bound)
            except _subprocess.TimeoutExpired:
                self._child.kill()
        return self.wait(timeout=bound)

    def close(self):
        """Stop/reap the child and close logs, returning None; cleanup failures raise."""
        if not self._closed:
            self.stop()
            self._final_output = self.output()
            self._out.close()
            self._err.close()
            self._closed = True

    def __enter__(self):
        """Return this running owner; no startup success is implied."""
        return self

    def __exit__(self, *exc):
        """Clean up the owned child; return None so body/cleanup errors propagate."""
        self.close()


def wait_for(observe, accept=bool, *, timeout=10, interval=0.05,
             retry_exceptions=(), description="observation"):
    """Return the first observation accepted by the caller within a monotonic bound.

    Only explicitly supplied exception types are retried. Other observer/parser
    errors propagate. Expiration raises AssertionError with the last outcome.
    Each observe call must itself have a bounded wait (use remaining-time-aware
    drivers for tight deadlines). No product readiness condition is built in.
    """
    deadline = _time.monotonic() + _positive(timeout)
    _positive(interval)
    last = None
    while True:
        try:
            last = observe()
        except retry_exceptions as exc:
            last = exc
        else:
            if accept(last):
                return last
        remaining = deadline - _time.monotonic()
        if remaining <= 0:
            raise AssertionError(f"Timed out waiting for {description}; last={last!r}")
        _time.sleep(min(interval, remaining))


@_dc.dataclass(frozen=True)
class HTTPResponse:
    """HTTP status, duplicate-preserving header pairs, raw body and final URL.

    Error statuses remain data. Explicit decoding methods raise on malformed
    bodies rather than substituting empty results.
    """

    status: int
    headers: tuple
    body: bytes
    url: str

    def header_values(self, name):
        """Return all values for case-insensitive name; missing headers return ()."""
        return tuple(v for k, v in self.headers if k.lower() == name.lower())

    def text(self, encoding="utf-8"):
        """Return strictly decoded body; decoding errors raise; HTTP status is retained."""
        return self.body.decode(encoding)

    def json(self):
        """Return the complete parsed JSON value; malformed/trailing content raises."""
        return _json.loads(self.body)


def http_request(url, *, method="GET", params=None, headers=None, body=None,
                 timeout=10, ssl_context=None, follow_redirects=False):
    """Return a fully captured HTTPResponse, including 4xx/5xx status and body.

    Supply a complete public URL; params accepts pairs, including repeated keys.
    Body must be bytes. Proxy environment variables are ignored for reproducible
    local requests. TLS uses normal validation unless a context is supplied.
    Transport/length/read errors raise; a bounded read deadline raises
    AssertionError. Redirects are preserved unless explicitly enabled.
    """
    bound = _positive(timeout)
    if params:
        parts = _urlparse.urlsplit(url)
        query = _urlparse.urlencode(params, doseq=True)
        url = _urlparse.urlunsplit(parts._replace(query="&".join(filter(None, (parts.query, query)))))

    class _NoRedirect(_urlrequest.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, hdrs, newurl):
            return None

    handlers = [_urlrequest.ProxyHandler({}), _urlrequest.HTTPSHandler(context=ssl_context)]
    if not follow_redirects:
        handlers.append(_NoRedirect())
    opener = _urlrequest.build_opener(*handlers)
    request = _urlrequest.Request(url, data=body, headers=headers or {}, method=method)
    deadline = _time.monotonic() + bound
    try:
        response = opener.open(request, timeout=bound)
    except _urlerror.HTTPError as exc:
        response = exc
    with response:
        chunks = []
        while True:
            if _time.monotonic() >= deadline:
                raise AssertionError(f"HTTP capture exceeded {timeout}s: {url}")
            chunk = response.read1(65536)
            if not chunk:
                break
            chunks.append(chunk)
        captured = b"".join(chunks)
        lengths = response.headers.get_all("Content-Length", [])
        if method.upper() != "HEAD" and response.code not in (204, 304) and lengths:
            if any(int(length) != len(captured) for length in lengths):
                raise ValueError(f"Incomplete HTTP body from {url}")
        return HTTPResponse(response.code, tuple(response.headers.items()), captured, response.geturl())


def parse_json(data):
    """Return a complete JSON value from text/bytes; malformed/trailing data raises."""
    return _json.loads(data)


def parse_yaml(data):
    """Return one safely parsed YAML document; missing PyYAML/invalid input raises."""
    import yaml
    return yaml.safe_load(data)


def parse_xml(data):
    """Return an XML root element (e.g. JUnit); malformed/truncated input raises."""
    return _etree.fromstring(data)


def parse_ndjson(data):
    """Return all newline-delimited JSON records, retaining error/trailer records.

    UTF-8 and every nonempty line are parsed strictly; malformed records raise.
    No record is classified, dropped, or treated as successful by this helper.
    """
    text = data.decode("utf-8") if isinstance(data, bytes) else data
    return [_json.loads(line) for line in text.split("\n") if line.strip()]


@_dc.dataclass(frozen=True)
class SSEEvent:
    """Parsed SSE event type, joined data, persistent ID and optional retry integer.

    No product status is inferred. json() raises on malformed JSON payloads.
    """

    event: str
    data: str
    id: str
    retry: object = None

    def json(self):
        """Return complete JSON data payload; syntax/decoding errors raise."""
        return _json.loads(self.data)


def parse_sse(data):
    """Return fully framed SSE events from captured UTF-8 text/bytes.

    Applies SSE comments, multiline data, event/id/retry fields and ID retention.
    Unknown fields are ignored per SSE. An unterminated final frame raises so
    truncated observations cannot silently lose events. JSON decoding is explicit
    through SSEEvent.json(); activation/removal semantics remain with the caller.
    """
    text = data.decode("utf-8-sig") if isinstance(data, bytes) else data.lstrip("\ufeff")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if text and not text.endswith("\n\n"):
        raise ValueError("Incomplete SSE frame")
    events, payload = [], []
    kind, last_id, retry = "message", "", None
    for line in text.split("\n"):
        if line == "":
            if payload:
                events.append(SSEEvent(kind, "\n".join(payload), last_id, retry))
            payload, kind = [], "message"
            continue
        if line.startswith(":"):
            continue
        field, sep, value = line.partition(":")
        if value.startswith(" "):
            value = value[1:]
        if field == "data":
            payload.append(value)
        elif field == "event":
            kind = value or "message"
        elif field == "id" and "\x00" not in value:
            last_id = value
        elif field == "retry" and value.isascii() and value.isdecimal():
            retry = int(value)
    return events


@_contextlib.contextmanager
def temporary_directory(*, parent=None, prefix="suite-"):
    """Yield an isolated Path, then delete only that directory; IO errors raise.

    Does not change cwd or process environment. Files remain available for the
    whole context, including child restarts within it.
    """
    with _tempfile.TemporaryDirectory(dir=parent, prefix=prefix) as directory:
        yield _pathlib.Path(directory)


def write_file(path, data, *, encoding="utf-8", atomic=True, mode=None):
    """Write supplied bytes/text at an explicit path and return its Path.

    Creates parents; optional atomic replacement supports live file updates.
    Optional mode applies to the new file. All write/replace failures raise.
    No configuration defaults, reloads, or content validation are supplied.
    """
    path = _pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = data.encode(encoding) if isinstance(data, str) else data
    if not atomic:
        path.write_bytes(payload)
        if mode is not None:
            path.chmod(mode)
        return path
    name = None
    try:
        with _tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            name = stream.name
            stream.write(payload)
            stream.flush()
            if mode is not None:
                _os.fchmod(stream.fileno(), mode)
        _os.replace(name, path)
    finally:
        if name is not None and _os.path.exists(name):
            _os.unlink(name)
    return path


@_dc.dataclass(frozen=True)
class PeerRequest:
    """Captured local-peer method, raw target, header pairs and body bytes.

    No success is inferred; peer handler/transport errors raise on peer access.
    """

    method: str
    target: str
    headers: tuple
    body: bytes


@_dc.dataclass(frozen=True)
class PeerResponse:
    """Caller-controlled status, header pairs and byte body for a local HTTP peer.

    Defaults describe an empty HTTP response, not expected product behavior;
    invalid values or failed transmission become peer errors.
    """

    status: int = 200
    headers: tuple = ()
    body: bytes = b""


class HTTPPeer:
    """Context-owned mutable local HTTP/HTTPS or Unix-socket peer with request capture.

    responder(PeerRequest) returns PeerResponse; supply a server SSLContext for
    TLS or a new unix_socket path for Unix HTTP. No external service, privilege,
    product-specific payload, or fixed route is required. Callback/IO failures
    are retained and raised by requests/check_errors/close, never hidden as an
    empty capture. Callbacks must bound their own waits.
    """

    def __init__(self, responder, *, host="127.0.0.1", port=0,
                 ssl_context=None, unix_socket=None, timeout=5, allow_response_disconnect=False):
        """Start an owned local listener; return owner; bind/TLS/start failures raise.

        The OS allocates a port when zero is supplied. Existing Unix paths are
        never removed or replaced. Each accepted connection has a read timeout.
        """
        self.responder = responder
        self.allow_response_disconnect = allow_response_disconnect
        self._timeout = _positive(timeout)
        self._requests, self._errors = [], []
        self._lock = _threading.Lock()
        self._closed = False
        owner = self

        class _Handler(_http_server.BaseHTTPRequestHandler):
            def setup(self):
                self.request.settimeout(owner._timeout)
                super().setup()

            def log_message(self, *args):
                pass

            def _handle(self):
                length = int(self.headers.get("Content-Length", "0"))
                if length < 0 or self.headers.get("Transfer-Encoding"):
                    raise ValueError("Peer requires explicit nonnegative Content-Length framing")
                body = self.rfile.read(length)
                if len(body) != length:
                    raise ValueError("Incomplete peer request body")
                request = PeerRequest(self.command, self.path, tuple(self.headers.items()), body)
                with owner._lock:
                    owner._requests.append(request)
                response = owner.responder(request)
                try:
                    self.send_response(response.status)
                    for key, value in response.headers:
                        self.send_header(key, value)
                    if not any(k.lower() == "content-length" for k, _ in response.headers):
                        self.send_header("Content-Length", str(len(response.body)))
                    self.end_headers()
                    if self.command != "HEAD" and response.body:
                        self.wfile.write(response.body)
                except (BrokenPipeError, ConnectionResetError):
                    if not owner.allow_response_disconnect:
                        raise

            do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = do_PATCH = do_OPTIONS = _handle

        class _Server(_http_server.HTTPServer):
            def handle_error(self, request, client_address):
                import sys as _sys
                with owner._lock:
                    owner._errors.append(_sys.exc_info()[1])

        class _UnixServer(_Server):
            import socket as _socket
            address_family = _socket.AF_UNIX

            def server_bind(self):
                _socketserver.TCPServer.server_bind(self)
                self.server_name, self.server_port = "localhost", 0

        self._unix_socket = _pathlib.Path(unix_socket) if unix_socket is not None else None
        if self._unix_socket is not None and self._unix_socket.exists():
            raise FileExistsError(self._unix_socket)
        cls = _UnixServer if self._unix_socket is not None else _Server
        self._server = cls(str(self._unix_socket) if self._unix_socket is not None else (host, port), _Handler)
        try:
            if ssl_context is not None:
                self._server.socket = ssl_context.wrap_socket(self._server.socket, server_side=True)
            self.address = self._server.server_address
            self.scheme = "https" if ssl_context is not None else "http"
            self._thread = _threading.Thread(
                target=self._server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True,
            )
            self._thread.start()
        except BaseException:
            self._server.server_close()
            if self._unix_socket is not None:
                self._unix_socket.unlink()
            raise

    @property
    def url(self):
        """Return the bound HTTP(S) origin; Unix peers raise ValueError (use address)."""
        if self._unix_socket is not None:
            raise ValueError("Unix peers have an address, not a TCP URL")
        host, port = self.address[:2]
        return f"{self.scheme}://{host}:{port}"

    @property
    def requests(self):
        """Return an immutable request snapshot; any recorded peer failure raises."""
        self.check_errors()
        with self._lock:
            return tuple(self._requests)

    def check_errors(self):
        """Return None if no peer failure was recorded; otherwise raise with cause."""
        with self._lock:
            if self._errors:
                raise AssertionError(f"Local peer failed: {self._errors!r}") from self._errors[0]

    def close(self):
        """Stop only this listener, unlink its owned socket; failures raise.

        Join is bounded; a blocked callback fails cleanup rather than hanging.
        """
        if not self._closed:
            # shutdown() itself waits without a timeout, so use its public
            # operation on a daemon thread and bound both joins here.
            shutdown = _threading.Thread(target=self._server.shutdown, daemon=True)
            shutdown.start()
            shutdown.join(self._timeout)
            self._thread.join(self._timeout)
            self._server.server_close()
            if self._unix_socket is not None:
                self._unix_socket.unlink()
            self._closed = True
            if shutdown.is_alive() or self._thread.is_alive():
                raise AssertionError("Local peer did not stop within its cleanup bound")
        self.check_errors()

    def __enter__(self):
        """Return this listening peer; no product behavior is assumed."""
        return self

    def __exit__(self, *exc):
        """Close this peer and propagate body/cleanup errors; return None."""
        self.close()
