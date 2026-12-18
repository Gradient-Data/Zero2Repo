# feature: F00
"""Shared public-interface machinery; no product expectations or pytest fixtures.

Commands, paths, settings, readiness predicates and authentication are supplied by
callers. Children run in product_dir (the caller's working directory by default),
never in a temporary data directory. No binary discovery or installation occurs.
Local service processes are supported because protocol tests require them;
feature-specific Redis interoperability and TLS fixtures belong to their owners.

Process results preserve stdout/stderr as bytes and the exact subprocess status
(negative for a signal). Nonzero status is data, not an infrastructure failure.
RESP errors likewise remain values, including errors inside aggregates. Transport,
framing, observation and coordination failures raise HarnessError, an
AssertionError subclass. All waits have finite caller-adjustable limits.
"""

import copy as _copy
import dataclasses as _dc
import decimal as _decimal
import json as _json
import math as _math
import operator as _operator
import os as _os
from pathlib import Path as _Path
import re as _re
import signal as _signal
import socket as _socket
import subprocess as _subprocess
import tempfile as _tempfile
import threading as _threading
import time as _time

__all__ = [
    "HarnessError", "ProcessResult", "Workspace", "ManagedProcess",
    "run_command", "wait_until", "reserve_tcp_port", "RespError", "RespFrame",
    "RespClient", "encode_command", "parse_json", "parse_fields", "parse_info",
    "parse_client_list", "MonitorRecord", "parse_monitor", "Invocation",
    "CallRecord", "run_concurrently", "is_serializable",
]


class HarnessError(AssertionError):
    """Machinery failure, never a product answer; optional result holds exit/output data."""

    def __init__(self, message, *, result=None):
        """Construct the failure with optional ProcessResult; does not inspect its status."""
        super().__init__(message)
        self.result = result


def _seconds(value):
    value = float(value)
    if not _math.isfinite(value) or value <= 0:
        raise ValueError("timeout/interval must be finite and positive")
    return value


def _environment(changes):
    result = _os.environ.copy()
    for key, value in (changes or {}).items():
        if value is None:
            result.pop(key, None)
        else:
            result[key] = str(value)
    return result


def _command(argv):
    if isinstance(argv, (str, bytes)) or not argv:
        raise ValueError("argv must be a nonempty argument sequence, not shell text")
    return tuple(_os.fspath(part) for part in argv)


@_dc.dataclass(frozen=True)
class ProcessResult:
    """Captured argv, exact returncode, byte stdout/stderr and elapsed seconds.

    Nonzero/negative returncode is returned unchanged. A process that never
    started or exceeded a helper deadline raises HarnessError instead.
    """

    argv: tuple
    returncode: int
    stdout: bytes
    stderr: bytes
    elapsed: float


def run_command(argv, *, input_bytes=None, timeout=10, product_dir=None, env=None):
    """Return ProcessResult for a bounded public CLI call, including nonzero exits.

    input_bytes is fed to stdin; stdout and stderr are captured independently.
    env overlays inherited variables (None removes one). product_dir defaults to
    cwd. Spawn/timeout failures raise HarnessError; timeout.result captures the
    killed process's status and output. No shell or package manager is selected.
    """
    argv = _command(argv)
    timeout = _seconds(timeout)
    started = _time.monotonic()
    try:
        proc = _subprocess.Popen(
            argv, cwd=_Path(product_dir or _Path.cwd()).resolve(),
            env=_environment(env), stdin=_subprocess.PIPE,
            stdout=_subprocess.PIPE, stderr=_subprocess.PIPE, start_new_session=True,
        )
    except OSError as exc:
        raise HarnessError(f"cannot start {argv!r}: {exc}") from exc
    try:
        out, err = proc.communicate(input_bytes, timeout=timeout)
    except _subprocess.TimeoutExpired as exc:
        _kill_group(proc, _signal.SIGKILL)
        try:
            out, err = proc.communicate(timeout=2)
        except _subprocess.TimeoutExpired as cleanup:
            proc.stdout.close()
            proc.stderr.close()
            raise HarnessError(f"{argv!r}: capture did not close after kill") from cleanup
        result = ProcessResult(argv, proc.returncode, out, err, _time.monotonic() - started)
        raise HarnessError(f"{argv!r}: exceeded {timeout}s", result=result) from exc
    return ProcessResult(argv, proc.returncode, out, err, _time.monotonic() - started)


def _kill_group(proc, sig):
    try:
        _os.killpg(proc.pid, sig)
    except ProcessLookupError:
        pass  # An already-exited owned process needs no further signal.


class Workspace:
    """Owned isolated writable files; context entry returns self, exit removes them.

    file()/directory() return absolute Paths. Contents and config syntax are
    caller-owned; no product defaults are inserted. Filesystem errors raise.
    """

    def __init__(self, *, parent=None, prefix="suite-"):
        """Create an isolated directory; return via root; creation errors raise."""
        self._temp = _tempfile.TemporaryDirectory(prefix=prefix, dir=parent)
        self.root = _Path(self._temp.name).resolve()

    def _path(self, name):
        path = (self.root / name).resolve()
        if path != self.root and self.root not in path.parents:
            raise ValueError("workspace paths must stay inside the owned directory")
        return path

    def directory(self, name):
        """Return/create a named directory under root; path/I/O errors raise."""
        path = self._path(name)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def file(self, name, content):
        """Write caller-supplied bytes or UTF-8 text and return its absolute Path; errors raise."""
        path = self._path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)
        return path

    def close(self):
        """Remove this workspace; return None and propagate cleanup failures."""
        self._temp.cleanup()

    def __enter__(self):
        """Return this workspace; no process is implicitly started."""
        return self

    def __exit__(self, *exc):
        """Remove owned files, return None, and propagate the body/cleanup exception."""
        self.close()


class ManagedProcess:
    """Owned foreground process with independent complete byte log capture.

    No settings, readiness commands or shutdown protocol are imposed. Caller
    configuration must keep the service in the foreground. Reusing this object
    preserves caller-owned files and argv across restart. Context exit terminates
    only its owned process group and closes capture files; save results beforehand.
    """

    def __init__(self, argv, *, product_dir=None, env=None):
        """Record invocation/cwd/env without starting; invalid arguments raise."""
        self.argv = _command(argv)
        self.product_dir = _Path(product_dir or _Path.cwd()).resolve()
        self.env = dict(env or {})
        self._proc = None
        self._out = None
        self._err = None
        self._started = None

    def start(self):
        """Start and return self without assuming readiness; spawn failures raise HarnessError."""
        if self._proc is not None and self._proc.poll() is None:
            raise HarnessError("owned process is already running")
        self._close_logs()
        self._out = _tempfile.TemporaryFile()
        self._err = _tempfile.TemporaryFile()
        self._started = _time.monotonic()
        try:
            self._proc = _subprocess.Popen(
                self.argv, cwd=self.product_dir, env=_environment(self.env),
                stdin=_subprocess.DEVNULL, stdout=self._out, stderr=self._err,
                start_new_session=True,
            )
        except OSError as exc:
            self._close_logs()
            raise HarnessError(f"cannot start {self.argv!r}: {exc}") from exc
        return self

    @property
    def returncode(self):
        """Return exact current exit status, or None while running; unstarted access raises."""
        if self._proc is None:
            raise HarnessError("process has not been started")
        return self._proc.poll()

    def output(self):
        """Return current (stdout, stderr) bytes without requiring exit; capture errors raise."""
        if self._out is None:
            raise HarnessError("process capture is not open")
        # pread leaves the child's shared file offsets undisturbed.
        def read_all(stream):
            size = _os.fstat(stream.fileno()).st_size
            chunks = []
            offset = 0
            while offset < size:
                part = _os.pread(stream.fileno(), min(size - offset, 65536), offset)
                if not part:
                    raise HarnessError("log capture ended before its recorded size")
                chunks.append(part)
                offset += len(part)
            return b"".join(chunks)
        return read_all(self._out), read_all(self._err)

    def wait(self, *, timeout=10):
        """Return exact ProcessResult after exit, including failure; deadline raises with live logs."""
        timeout = _seconds(timeout)
        if self._proc is None:
            raise HarnessError("process has not been started")
        try:
            status = self._proc.wait(timeout=timeout)
        except _subprocess.TimeoutExpired as exc:
            out, err = self.output()
            raise HarnessError(f"process exit deadline exceeded; stdout={out!r}; stderr={err!r}") from exc
        out, err = self.output()
        return ProcessResult(self.argv, status, out, err, _time.monotonic() - self._started)

    def wait_ready(self, probe, *, timeout=10, interval=0.02,
                   retry_exceptions=(ConnectionRefusedError, FileNotFoundError)):
        """Return truthy probe result before deadline; early exit/deadline raises with logs.

        probe receives remaining seconds and must bound its own I/O by that
        budget. Only explicitly listed transient exceptions are retried; all
        others propagate. Default retries cover not-yet-listening TCP/Unix sockets.
        No PING, authentication or other product behavior is hidden here.
        """
        deadline = _time.monotonic() + _seconds(timeout)
        interval = _seconds(interval)
        last = None
        while True:
            if self.returncode is not None:
                result = self.wait(timeout=1)
                raise HarnessError(f"process exited before readiness: {result!r}", result=result)
            remaining = deadline - _time.monotonic()
            if remaining <= 0:
                out, err = self.output()
                raise HarnessError(f"readiness deadline; last={last!r}; stdout={out!r}; stderr={err!r}")
            try:
                last = probe(remaining)
            except retry_exceptions as exc:
                last = exc
            else:
                if last:
                    if _time.monotonic() > deadline:
                        raise HarnessError("readiness probe exceeded its deadline")
                    return last
            _time.sleep(min(interval, max(0, deadline - _time.monotonic())))

    def stop(self, *, timeout=5, kill_timeout=2):
        """SIGTERM owned group, escalating to SIGKILL; return actual ProcessResult.

        An already-exited process retains its status. Failure to reap raises;
        signal exits are not normalized to successful shutdown.
        """
        timeout, kill_timeout = _seconds(timeout), _seconds(kill_timeout)
        if self.returncode is None:
            _kill_group(self._proc, _signal.SIGTERM)
            try:
                self._proc.wait(timeout=timeout)
            except _subprocess.TimeoutExpired:
                _kill_group(self._proc, _signal.SIGKILL)
        # Also stop any remaining members of this explicitly owned group.
        _kill_group(self._proc, _signal.SIGKILL)
        return self.wait(timeout=kill_timeout)

    def restart(self, *, timeout=5, kill_timeout=2):
        """Stop/start with identical argv, cwd and files; return self; lifecycle errors raise.

        Prior logs are replaced; obtain stop()/wait() results first if needed.
        This is transport machinery, not a clean-shutdown or persistence check.
        """
        self.stop(timeout=timeout, kill_timeout=kill_timeout)
        return self.start()

    def _close_logs(self):
        for stream in (self._out, self._err):
            if stream is not None:
                stream.close()
        self._out = self._err = None

    def close(self):
        """Stop owned process and close capture; return final result, or None if unstarted.

        Lifecycle errors propagate, including cleanup failures.
        """
        try:
            return self.stop() if self._proc is not None else None
        finally:
            self._close_logs()

    def __enter__(self):
        """Start and return self; no readiness assumption; start errors raise."""
        return self.start()

    def __exit__(self, *exc):
        """Stop owned process/close capture; return None; body and cleanup errors propagate."""
        self.close()


def wait_until(probe, *, timeout=5, interval=0.02, description="observation"):
    """Return a truthy probe(remaining_seconds) result; deadline raises HarnessError.

    False results request another observation. Every probe exception propagates;
    inability to read never becomes absence. The probe must bound its own I/O
    using the remaining budget. No unbounded background worker is created.
    """
    deadline = _time.monotonic() + _seconds(timeout)
    interval = _seconds(interval)
    last = None
    while True:
        remaining = deadline - _time.monotonic()
        if remaining <= 0:
            raise HarnessError(f"{description}: deadline exceeded; last={last!r}")
        last = probe(remaining)
        if _time.monotonic() > deadline:
            raise HarnessError(f"{description}: probe exceeded deadline")
        if last:
            return last
        _time.sleep(min(interval, max(0, deadline - _time.monotonic())))


def reserve_tcp_port(*, host="127.0.0.1"):
    """Return a bound, listening IPv4 socket with an OS-selected port; bind errors raise.

    Caller owns/closes it and reads getsockname()[1]. If closed before launching
    a service, the usual allocation race remains; this is not a free-port promise.
    """
    sock = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
    try:
        sock.bind((host, 0))
        sock.listen()
        return sock
    except BaseException:
        sock.close()
        raise


@_dc.dataclass(frozen=True)
class RespError:
    """A product error value with exact bytes and simple/blob framing flag; never raised.

    code returns the wire's first token, without interpreting prose as a category.
    """

    data: bytes
    blob: bool = False

    @property
    def code(self):
        """Return the exact first space-delimited wire token as bytes; no status is inferred."""
        return self.data.partition(b" ")[0]


@_dc.dataclass(frozen=True)
class RespFrame:
    """One parsed RESP frame: kind is its ASCII type marker, value is lossless.

    Aggregate value is a tuple of child frames; maps/attributes use tuples of
    (key-frame, value-frame) pairs, retaining duplicates and unhashable keys.
    Verbatim values retain the three-byte format plus colon. Attribute and push
    frames are returned explicitly, never silently consumed. Null arrays/bulks
    retain their kind and None value. Product errors contain RespError values.
    """

    kind: str
    value: object

    def unwrap(self):
        """Return Python scalars/lists; maps/attributes become lists of key/value tuples.

        Errors stay RespError, sets/pushes become lists in wire order, and null
        remains None. Use the frame itself when framing/type distinctions matter.
        """
        if self.value is None:
            return None
        if self.kind in ("%", "|"):
            return [(key.unwrap(), value.unwrap()) for key, value in self.value]
        if self.kind in ("*", "~", ">"):
            return [item.unwrap() for item in self.value]
        return self.value


def _argument(value):
    if isinstance(value, bytes):
        return value
    if isinstance(value, (bytearray, memoryview)):
        return bytes(value)
    if isinstance(value, str):
        return value.encode("utf-8")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value).encode("ascii")
    raise TypeError("RESP arguments must be bytes, text, integers or floats")


def encode_command(*arguments):
    """Return binary-safe RESP array-of-bulk request bytes; invalid argument types raise.

    This only frames caller-supplied arguments; it validates no product command.
    """
    parts = [b"*" + str(len(arguments)).encode("ascii") + b"\r\n"]
    for value in arguments:
        value = _argument(value)
        parts.extend((b"$" + str(len(value)).encode("ascii") + b"\r\n", value, b"\r\n"))
    return b"".join(parts)


class RespClient:
    """Explicit TCP/Unix/TLS RESP2/3 connection with bounded binary I/O.

    Construct through connect() or supply an owned socket. One reader and one
    writer may operate concurrently; multiple simultaneous readers/writers need
    caller coordination. No AUTH, HELLO, retries or reconnection is implicit.
    sent/received hold complete wire bytes, including malformed/partial replies.
    """

    def __init__(self, sock, *, timeout=5, max_bytes=64 * 1024 * 1024,
                 max_items=1000000, max_depth=64):
        """Own sock; return a client; finite bounds are required and invalid limits raise."""
        self.socket = sock
        self.timeout = _seconds(timeout)
        if min(max_bytes, max_items, max_depth) <= 0:
            raise ValueError("RESP resource limits must be positive")
        self.max_bytes, self.max_items, self.max_depth = max_bytes, max_items, max_depth
        self.sent = bytearray()
        self.received = bytearray()
        self._buffer = bytearray()
        self._closed = False
        self._broken_reader = False

    @classmethod
    def connect(cls, address, *, timeout=5, ssl_context=None, server_hostname=None, **limits):
        """Return connected client for (host, port) or Unix path, optionally wrapped in TLS.

        Caller supplies TLS policy via SSLContext. Connect/handshake failure
        raises HarnessError, never None; its cause retains the socket/SSL error.
        The timeout bounds connection plus handshake together.
        """
        deadline = _time.monotonic() + _seconds(timeout)
        sock = None
        try:
            if isinstance(address, tuple):
                sock = _socket.create_connection(address, timeout=timeout)
            else:
                sock = _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM)
                sock.settimeout(timeout)
                sock.connect(_os.fspath(address))
            if ssl_context is not None:
                remaining = deadline - _time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("connection deadline exceeded")
                sock.settimeout(remaining)
                sock = ssl_context.wrap_socket(sock, server_hostname=server_hostname)
            if _time.monotonic() > deadline:
                raise TimeoutError("connection deadline exceeded")
            return cls(sock, timeout=timeout, **limits)
        except BaseException as exc:
            if sock is not None:
                sock.close()
            if isinstance(exc, OSError):
                raise HarnessError(f"cannot connect to {address!r}: {exc}") from exc
            raise

    def send_raw(self, data, *, timeout=None):
        """Send bytes verbatim; return None; timeout/closure raises HarnessError.

        sent records confirmed send() bytes, not an assumed complete request.
        Suitable for caller-built malformed requests or streamed request chunks.
        """
        if self._closed:
            raise HarnessError("connection is closed")
        deadline = _time.monotonic() + _seconds(self.timeout if timeout is None else timeout)
        view = memoryview(data)
        offset = 0
        try:
            while offset < len(view):
                self.socket.settimeout(_remaining(deadline))
                count = self.socket.send(view[offset:])
                if count == 0:
                    raise ConnectionError("zero-byte send")
                self.sent.extend(view[offset:offset + count])
                offset += count
        except OSError as exc:
            raise HarnessError(f"send failed after {offset}/{len(view)} bytes: {exc}") from exc

    def send(self, *arguments, timeout=None):
        """Frame/send caller arguments; return None; encoding/I/O failures raise."""
        self.send_raw(encode_command(*arguments), timeout=timeout)

    def _receive(self, deadline):
        self.socket.settimeout(_remaining(deadline))
        data = self.socket.recv(65536)
        if not data:
            raise EOFError("peer closed before a complete frame")
        # Pipelined replies can stall on delayed ACKs. Linux resets this
        # socket option after each burst, so renew it after each read.
        if self.socket.family in (_socket.AF_INET, _socket.AF_INET6):
            self.socket.setsockopt(_socket.IPPROTO_TCP, _socket.TCP_QUICKACK, 1)
        self.received.extend(data)
        self._buffer.extend(data)

    def _take(self, count, deadline, budget):
        if count < 0 or count > budget[0]:
            raise HarnessError("RESP byte budget exceeded; increase max_bytes explicitly")
        while len(self._buffer) < count:
            self._receive(deadline)
        result = bytes(self._buffer[:count])
        del self._buffer[:count]
        budget[0] -= count
        return result

    def _line(self, deadline, budget):
        while True:
            end = self._buffer.find(b"\r\n")
            if end >= 0:
                return self._take(end + 2, deadline, budget)[:-2]
            if len(self._buffer) >= budget[0]:
                raise HarnessError("unterminated RESP line exceeds byte budget")
            self._receive(deadline)

    def _frame(self, deadline, budget, depth):
        if depth > self.max_depth or budget[1] <= 0:
            raise HarnessError("RESP nesting/item budget exceeded")
        budget[1] -= 1
        kind = self._take(1, deadline, budget).decode("ascii")
        line = self._line(deadline, budget)
        if kind in ("+", "-"):
            return RespFrame(kind, RespError(line) if kind == "-" else line)
        if kind in (":", "("):
            return RespFrame(kind, _integer(line, allow_plus=True))
        if kind == ",":
            if line in (b"inf", b"-inf", b"nan"):
                return RespFrame(kind, float(line))
            if not _re.fullmatch(rb"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", line):
                raise HarnessError("malformed RESP double")
            return RespFrame(kind, float(line))
        if kind == "_":
            if line:
                raise HarnessError("RESP null has a payload")
            return RespFrame(kind, None)
        if kind == "#":
            if line not in (b"t", b"f"):
                raise HarnessError("malformed RESP boolean")
            return RespFrame(kind, line == b"t")
        if kind in ("$", "!", "="):
            if line == b"?" and kind == "$":
                chunks = []
                while True:
                    if self._take(1, deadline, budget) != b";":
                        raise HarnessError("expected RESP string chunk")
                    count = _integer(self._line(deadline, budget))
                    if count == 0:
                        return RespFrame(kind, b"".join(chunks))
                    if count < 0:
                        raise HarnessError("negative RESP chunk length")
                    chunks.append(self._take(count, deadline, budget))
                    if self._take(2, deadline, budget) != b"\r\n":
                        raise HarnessError("missing RESP chunk terminator")
            count = _integer(line)
            if count == -1 and kind == "$":
                return RespFrame(kind, None)
            payload = self._take(count, deadline, budget)
            if self._take(2, deadline, budget) != b"\r\n":
                raise HarnessError("missing RESP bulk terminator")
            if kind == "=" and (len(payload) < 4 or payload[3:4] != b":"):
                raise HarnessError("malformed RESP verbatim format")
            return RespFrame(kind, RespError(payload, True) if kind == "!" else payload)
        if kind in ("*", "%", "~", ">", "|"):
            streamed = line == b"?"
            count = None if streamed else _integer(line)
            if count == -1 and kind == "*":
                return RespFrame(kind, None)
            pairs = kind in ("%", "|")
            total = None if streamed else count * (2 if pairs else 1)
            if total is not None and (count < 0 or total > budget[1]):
                raise HarnessError("invalid/oversized RESP aggregate")
            children = []
            while total is None or len(children) < total:
                if streamed:
                    while len(self._buffer) < 1:
                        self._receive(deadline)
                    if self._buffer[:1] == b".":
                        if self._take(3, deadline, budget) != b".\r\n":
                            raise HarnessError("invalid RESP stream terminator")
                        break
                children.append(self._frame(deadline, budget, depth + 1))
            if pairs:
                if len(children) % 2:
                    raise HarnessError("RESP map ended without a value")
                return RespFrame(kind, tuple(zip(children[::2], children[1::2])))
            return RespFrame(kind, tuple(children))
        raise HarnessError(f"unknown RESP type marker {kind!r}")

    def read_frame(self, *, timeout=None):
        """Return one typed RespFrame, preserving errors/pushes/attributes explicitly.

        A finite deadline covers the whole frame, including all streamed chunks.
        EOF, malformed framing, resource-limit and timeout failures raise
        HarnessError and invalidate further framed reads; received retains bytes.
        """
        if self._closed or self._broken_reader:
            raise HarnessError("connection is closed or previous framed read failed")
        deadline = _time.monotonic() + _seconds(self.timeout if timeout is None else timeout)
        try:
            return self._frame(deadline, [self.max_bytes, self.max_items], 0)
        except (OSError, EOFError, UnicodeError, ValueError, HarnessError) as exc:
            self._broken_reader = True
            raise HarnessError(f"RESP read failed: {exc}; captured {len(self.received)} bytes") from exc

    def read_reply(self, *, timeout=None):
        """Return one frame's unwrap() value; product errors are values; read failures raise."""
        return self.read_frame(timeout=timeout).unwrap()

    def execute(self, *arguments, timeout=None):
        """Send and return one unwrapped reply within a shared deadline; I/O failures raise.

        No asynchronous pushes/attributes are skipped; use explicit read_frame()
        when the session can emit them. Nested product errors remain values.
        """
        deadline = _time.monotonic() + _seconds(self.timeout if timeout is None else timeout)
        self.send(*arguments, timeout=_remaining(deadline))
        return self.read_reply(timeout=_remaining(deadline))

    def pipeline(self, commands, *, timeout=None):
        """Return ordered typed frames for a finite sequence of caller commands.

        A single deadline covers send and all replies. No pushes/attributes are
        silently skipped. Product errors remain frames; encoding/I/O errors raise.
        """
        commands = tuple(commands)
        deadline = _time.monotonic() + _seconds(self.timeout if timeout is None else timeout)
        self.send_raw(b"".join(encode_command(*args) for args in commands), timeout=_remaining(deadline))
        return [self.read_frame(timeout=_remaining(deadline)) for _ in commands]

    def close(self):
        """Close the owned socket; return None; close errors propagate."""
        self._closed = True
        self.socket.close()

    def __enter__(self):
        """Return this already-connected client; no commands are issued."""
        return self

    def __exit__(self, *exc):
        """Close owned socket, return None, and propagate body/close errors."""
        self.close()


def _remaining(deadline):
    remaining = deadline - _time.monotonic()
    if remaining <= 0:
        raise TimeoutError("operation deadline exceeded")
    return remaining


def _integer(data, *, allow_plus=False):
    if not _re.fullmatch(rb"[+-]?[0-9]+" if allow_plus else rb"-?[0-9]+", data):
        raise HarnessError(f"invalid RESP integer {data!r}")
    return int(data)


def _text(data):
    if isinstance(data, bytes):
        try:
            return data.decode("utf-8")
        except UnicodeError as exc:
            raise HarnessError("diagnostic text is not UTF-8") from exc
    if not isinstance(data, str):
        raise TypeError("parser requires text or bytes, not an inferred reply location")
    return data


def parse_json(data):
    """Return JSON-decoded data, retaining null as None; malformed/ambiguous JSON raises.

    Reject duplicate object labels and nonstandard NaN/Infinity constants instead
    of silently losing fields. Caller selects the documented JSON carrier first.
    """
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise HarnessError(f"duplicate JSON field {key!r}")
            result[key] = value
        return result
    def constant(value):
        raise HarnessError(f"non-JSON constant {value!r}")
    try:
        return _json.loads(_text(data), object_pairs_hook=pairs, parse_constant=constant)
    except (ValueError, RecursionError) as exc:
        raise HarnessError(f"cannot parse JSON: {exc}") from exc


def parse_fields(data, *, separator=None, assignment="="):
    """Return named string fields from an explicit delimiter/assignment grammar.

    separator=None means whitespace-delimited tokens, suitable for CLIENT LIST;
    separator=',' handles INFO's named comma subfields. Split on the first
    assignment only; empty values are retained. Missing/duplicate labels raise
    HarnessError rather than being ignored. Values are not guessed/coerced.
    """
    if not assignment or separator == "":
        raise ValueError("field delimiters must be nonempty")
    text = _text(data)
    if not text.strip():
        return {}
    result = {}
    for token in text.split(separator):
        key, marker, value = token.partition(assignment)
        if not marker or not key or key in result:
            raise HarnessError(f"malformed or duplicate named field {token!r}")
        result[key] = value
    return result


def parse_info(data):
    """Return INFO field-name -> raw string value using its line/colon grammar.

    Blank lines and # section headings are structural and ignored. Values may
    contain colons and are never interpreted by position. Malformed/duplicate
    fields raise HarnessError; nested named records use parse_fields explicitly.
    """
    result = {}
    for line in _text(data).splitlines():
        if not line or line.startswith("#"):
            continue
        key, marker, value = line.partition(":")
        if not marker or not key or key in result:
            raise HarnessError(f"malformed or duplicate INFO field {line!r}")
        result[key] = value
    return result


def parse_client_list(data):
    """Return a list of named CLIENT LIST records, preserving unknown fields as strings.

    Empty output is an empty list; malformed records raise HarnessError. Fields
    are read by label, never by column number; no connected-client rule is imposed.
    """
    return [parse_fields(line) for line in _text(data).splitlines() if line]


@_dc.dataclass(frozen=True)
class MonitorRecord:
    """Parsed MONITOR timestamp (Decimal), opaque bracketed context bytes and argv bytes.

    Context is retained without guessing namespace, database or address fields.
    No product status is inferred; parse failures are raised by parse_monitor().
    """

    timestamp: object
    context: bytes
    argv: tuple


def parse_monitor(data):
    """Return MonitorRecord from Redis MONITOR's timestamp/context/quoted-argv grammar.

    Accept a decoded RESP string payload, not a wire frame. Parse Redis quoted
    byte escapes (including hex), not shell or JSON quoting. Malformed text or
    escapes raise HarnessError; no command or log prose is searched for.
    """
    data = data.encode("utf-8") if isinstance(data, str) else data
    if not isinstance(data, bytes):
        raise TypeError("MONITOR parser requires bytes or text")
    match = _re.match(rb"([0-9]+(?:\.[0-9]+)?) \[([^\]\r\n]*)\] ", data)
    if match is None:
        raise HarnessError("invalid MONITOR record header")
    offset = match.end()
    args = []
    escapes = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8,
               ord("a"): 7, ord('"'): 34, ord("\\"): 92}
    while offset < len(data):
        if data[offset] != 34:
            raise HarnessError("expected quoted MONITOR argument")
        offset += 1
        value = bytearray()
        while offset < len(data) and data[offset] != 34:
            char = data[offset]
            offset += 1
            if char == 92:
                if offset >= len(data):
                    raise HarnessError("truncated MONITOR escape")
                char = data[offset]
                offset += 1
                if char == ord("x"):
                    digits = data[offset:offset + 2]
                    if not _re.fullmatch(rb"[0-9A-Fa-f]{2}", digits):
                        raise HarnessError("invalid MONITOR hex escape")
                    char = int(digits, 16)
                    offset += 2
                elif char in escapes:
                    char = escapes[char]
                else:
                    raise HarnessError("unknown MONITOR escape")
            value.append(char)
        if offset == len(data):
            raise HarnessError("unterminated MONITOR argument")
        offset += 1
        args.append(bytes(value))
        if offset < len(data):
            if data[offset:offset + 1] != b" " or offset + 1 == len(data):
                raise HarnessError("invalid MONITOR argument delimiter")
            offset += 1
    if not args:
        raise HarnessError("MONITOR record has no command")
    return MonitorRecord(_decimal.Decimal(match[1].decode("ascii")), match[2], tuple(args))


@_dc.dataclass(frozen=True)
class Invocation:
    """A caller-labelled operation: name, argument tuple and zero-argument bounded action.

    action must return observable product results (including error values), and
    bound its own I/O. Exceptions are infrastructure failures in run_concurrently.
    """

    name: str
    arguments: tuple
    action: object


@_dc.dataclass(frozen=True)
class CallRecord:
    """One completed operation: name, arguments, monotonic invocation/response times, result.

    Timings enclose the actual action, not thread creation. No atomicity or
    correctness conclusion is stored. Failed actions raise instead of making
    an incomplete or fabricated record.
    """

    name: str
    arguments: tuple
    invoked: float
    returned: float
    result: object


def run_concurrently(invocations, *, timeout=10):
    """Return CallRecords in input order after releasing workers through one start gate.

    Actions should use distinct explicit clients. The gate encourages overlap;
    records reveal actual overlap without asserting it. Action exceptions or
    missing completions raise HarnessError. All coordination shares one finite
    deadline; actions must bound their own I/O. Workers are daemon threads so a
    broken action cannot hold pytest alive; callers still own their resources.
    """
    invocations = tuple(invocations)
    if not invocations:
        return []
    deadline = _time.monotonic() + _seconds(timeout)
    gate = _threading.Barrier(len(invocations) + 1)
    records = [None] * len(invocations)
    failures = [None] * len(invocations)

    def worker(index, invocation):
        try:
            gate.wait(timeout=_remaining(deadline))
            started = _time.monotonic()
            result = invocation.action()
            finished = _time.monotonic()
            records[index] = CallRecord(invocation.name, invocation.arguments, started, finished, result)
        except BaseException as exc:
            failures[index] = exc

    workers = [_threading.Thread(target=worker, args=(i, invocation), daemon=True)
               for i, invocation in enumerate(invocations)]
    try:
        for thread in workers:
            thread.start()
        gate.wait(timeout=_remaining(deadline))
        for thread in workers:
            thread.join(timeout=_remaining(deadline))
        if any(thread.is_alive() for thread in workers):
            raise HarnessError("concurrent actions exceeded deadline")
    except (TimeoutError, _threading.BrokenBarrierError) as exc:
        gate.abort()
        raise HarnessError("concurrent coordination deadline exceeded") from exc
    if any(failure is not None for failure in failures):
        index = next(i for i, failure in enumerate(failures) if failure is not None)
        raise HarnessError(f"concurrent action {index} failed: {failures[index]!r}") from failures[index]
    if any(record is None for record in records):
        raise HarnessError("concurrent history is incomplete")
    return records


def is_serializable(history, initial_state, step, *, equal=_operator.eq,
                    timeout=5, max_states=100000):
    """Return whether a completed history admits a real-time-respecting serial order.

    step(deepcopied_state, record) returns (next_state, expected_result), using
    an independent caller model; equal(expected, observed) compares outcomes.
    Each record must represent one atomic public operation. Separate observation
    reads remain separate records, never a fabricated snapshot. False means all
    candidate orders were exhausted. Invalid records, model/comparison errors,
    time/state-budget exhaustion raise (never masquerade as nonserializability).
    No product behavior or model is built in.
    """
    history = tuple(history)
    deadline = _time.monotonic() + _seconds(timeout)
    if max_states <= 0:
        raise ValueError("max_states must be positive")
    for record in history:
        if (not _math.isfinite(record.invoked) or not _math.isfinite(record.returned)
                or record.invoked > record.returned):
            raise HarnessError("history has invalid invocation/response times")
    predecessors = []
    for i, record in enumerate(history):
        predecessors.append({j for j, other in enumerate(history)
                             if i != j and other.returned <= record.invoked})
    pending = [(initial_state, frozenset())]
    visited = 0
    while pending:
        if _time.monotonic() > deadline or visited >= max_states:
            raise HarnessError("serial-history search budget exhausted")
        state, done = pending.pop()
        visited += 1
        if len(done) == len(history):
            return True
        for index, record in enumerate(history):
            if index in done or not predecessors[index].issubset(done):
                continue
            if _time.monotonic() > deadline:
                raise HarnessError("serial-history search deadline exceeded")
            next_state, expected = step(_copy.deepcopy(state), record)
            matches = equal(expected, record.result)
            if _time.monotonic() > deadline:
                raise HarnessError("serial-history model/comparison exceeded deadline")
            if matches:
                pending.append((next_state, done | {index}))
                if len(pending) > max_states:
                    raise HarnessError("serial-history pending-state budget exhausted")
    return False
