# feature: F00
"""Transport and file helpers; callers supply public commands and input schemas.

The working directory supplied by the harness is the product directory. Support
files must be passed by explicit path. No helper interprets a product rejection
as a transport error or embeds feature expectations. Library adapters, when
needed, are caller-supplied programs using the documented public API.
"""

import contextlib as _contextlib
import json as _json
import math as _math
import os as _os
import selectors as _selectors
import signal as _signal
import subprocess as _subprocess
import tempfile as _tempfile
import time as _time
from pathlib import Path as _Path

__all__ = [
    "run_command", "write_json", "read_json", "parse_json",
    "temporary_workspace", "JsonProcess",
]


def _duration(value):
    if not _math.isfinite(value) or value <= 0:
        raise ValueError("timeout must be finite and positive")
    return value


def _environment(overrides):
    result = _os.environ.copy()
    if overrides is not None:
        result.update(overrides)
    return result


def _kill_and_wait(process, timeout):
    # Only the new session created by this helper belongs to this invocation.
    try:
        _os.killpg(process.pid, _signal.SIGKILL)
    except ProcessLookupError:
        # The group may already have exited between polling and signalling.
        pass
    process.wait(timeout=timeout)


def run_command(command, *, input=None, env=None, timeout=30):
    """Return CompletedProcess(args, returncode, stdout, stderr), with UTF-8 text.

    Run caller-supplied argv without a shell in the current product directory.
    Input is text or None (EOF); environment overrides extend the inherited
    environment. Nonzero exits and signal statuses are returned unchanged.
    Startup, encoding, I/O and invalid timeout errors raise. On timeout the owned
    process group is killed and reaped with a bounded wait, then TimeoutExpired
    is raised with captured stdout/stderr. No package manager is invoked here;
    callers invoking one must supply its absolute executable path.
    """
    timeout = _duration(timeout)
    with _tempfile.TemporaryFile() as stdout, _tempfile.TemporaryFile() as stderr:
        process = _subprocess.Popen(
            command, stdin=_subprocess.PIPE, stdout=stdout, stderr=stderr,
            text=True, encoding="utf-8", env=_environment(env),
            cwd=_Path.cwd(), start_new_session=True,
        )
        try:
            try:
                process.communicate(input=input, timeout=timeout)
            except _subprocess.TimeoutExpired as error:
                _kill_and_wait(process, timeout)
                stdout.seek(0)
                stderr.seek(0)
                error.output = stdout.read().decode("utf-8")
                error.stderr = stderr.read().decode("utf-8")
                raise
            stdout.seek(0)
            stderr.seek(0)
            return _subprocess.CompletedProcess(
                process.args, process.returncode,
                stdout.read().decode("utf-8"), stderr.read().decode("utf-8"),
            )
        finally:
            if process.poll() is None:
                _kill_and_wait(process, timeout)
            if process.stdin is not None:
                process.stdin.close()


def write_json(path, value):
    """Write value as UTF-8 JSON and return Path; serialization/I/O errors raise.

    No product is run and there is no exit status. Parent directories must exist.
    """
    path = _Path(path)
    with path.open("w", encoding="utf-8") as stream:
        _json.dump(value, stream, ensure_ascii=False, allow_nan=False)
    return path


def read_json(path):
    """Return a file's parsed JSON value; I/O and JSON decoding errors raise.

    No product is run and there is no exit status; no schema is assumed.
    """
    with _Path(path).open(encoding="utf-8") as stream:
        return _json.load(stream)


def parse_json(text):
    """Return a complete parsed JSON value from text/bytes; decoding errors raise.

    No product is run and there is no exit status; no output field is guessed.
    """
    return _json.loads(text)


@_contextlib.contextmanager
def temporary_workspace(*, parent=None):
    """Yield a temporary Path for input/output files and remove it on exit.

    This never changes the product working directory. Creation and cleanup
    errors raise; there is no product exit status. An optional parent selects
    where the temporary directory is created.
    """
    with _tempfile.TemporaryDirectory(dir=parent) as directory:
        yield _Path(directory)


class JsonProcess:
    """Drive caller-selected stdio JSON framing without interpreting responses.

    Use 'content-length' for header-framed JSON or 'line' for JSON lines.
    The child stays in the product directory. Methods raise on helper failures;
    JSON error responses remain ordinary messages. close() returns the actual
    exit status and stderr; neither is converted to a behaviour assertion.
    Instances are synchronous and must be closed, preferably with a with block.
    """

    def __init__(self, command, *, framing, env=None, timeout=30):
        """Start command and return None; startup/configuration errors raise.

        Exit status is initially pending and can be read through returncode.
        Environment overrides extend the inherited environment.
        """
        if framing not in ("content-length", "line"):
            raise ValueError("unsupported JSON framing")
        self._timeout = _duration(timeout)
        self._framing = framing
        self._buffer = bytearray()
        self._pending = []
        self._closed = False
        self._close_result = None
        self._close_error = None
        self._stderr = _tempfile.TemporaryFile()
        self._selector = _selectors.DefaultSelector()
        self._process = None
        try:
            self._process = _subprocess.Popen(
                command, stdin=_subprocess.PIPE, stdout=_subprocess.PIPE,
                stderr=self._stderr, env=_environment(env), bufsize=0,
                cwd=_Path.cwd(), start_new_session=True,
            )
            _os.set_blocking(self._process.stdin.fileno(), False)
            _os.set_blocking(self._process.stdout.fileno(), False)
            self._selector.register(self._process.stdout, _selectors.EVENT_READ)
        except BaseException:
            try:
                if self._process is not None:
                    _kill_and_wait(self._process, self._timeout)
                    self._process.stdin.close()
                    self._process.stdout.close()
            finally:
                self._selector.close()
                self._stderr.close()
            raise

    @property
    def returncode(self):
        """Return the actual polled exit status or None while running; errors raise.

        Reading this property never waits or interprets a nonzero status.
        """
        return self._process.poll()

    @property
    def stderr(self):
        """Return stderr captured so far as UTF-8 text; read/decode errors raise.

        This does not wait or interpret exit status and remains usable after close.
        """
        if self._closed:
            if self._close_error is not None:
                raise self._close_error
            return self._close_result[1]
        # pread does not move the file offset shared with the child writer.
        size = _os.fstat(self._stderr.fileno()).st_size
        return _os.pread(self._stderr.fileno(), size, 0).decode("utf-8")

    def _ensure_open(self):
        if self._closed:
            raise ValueError("JSON process is closed")

    def send(self, message):
        """Send one JSON value and return None; encoding/write/timeout errors raise.

        Nonzero exits are not interpreted; returncode exposes the child status.
        """
        self._ensure_open()
        payload = _json.dumps(message, ensure_ascii=False, allow_nan=False).encode("utf-8")
        if self._framing == "content-length":
            payload = b"Content-Length: " + str(len(payload)).encode("ascii") + b"\r\n\r\n" + payload
        else:
            payload += b"\n"
        payload = memoryview(payload)
        deadline = _time.monotonic() + self._timeout
        with _selectors.DefaultSelector() as selector:
            fd = self._process.stdin.fileno()
            selector.register(fd, _selectors.EVENT_WRITE)
            while payload:
                remaining = deadline - _time.monotonic()
                if remaining <= 0 or not selector.select(remaining):
                    raise TimeoutError("timed out writing JSON message")
                try:
                    count = _os.write(fd, payload)
                except BlockingIOError:
                    continue
                if count == 0:
                    raise BrokenPipeError("process closed its input")
                payload = payload[count:]

    def _read_chunk(self, deadline):
        while True:
            remaining = deadline - _time.monotonic()
            if remaining <= 0 or not self._selector.select(remaining):
                raise TimeoutError("timed out reading JSON message")
            try:
                chunk = _os.read(self._process.stdout.fileno(), 65536)
            except BlockingIOError:
                continue
            if not chunk:
                raise EOFError("process closed its output before a complete message")
            self._buffer.extend(chunk)
            return

    def _read_until(self, marker, deadline):
        while marker not in self._buffer:
            self._read_chunk(deadline)
        index = self._buffer.index(marker)
        result = bytes(self._buffer[:index])
        del self._buffer[:index + len(marker)]
        return result

    def _receive_wire(self, deadline):
        if self._framing == "line":
            return _json.loads(self._read_until(b"\n", deadline))
        headers = self._read_until(b"\r\n\r\n", deadline)
        lengths = []
        for line in headers.split(b"\r\n"):
            name, separator, value = line.partition(b":")
            if not separator:
                raise ValueError("malformed message header")
            if name.strip().lower() == b"content-length":
                raw_length = value.strip()
                if not raw_length or not raw_length.isdigit():
                    raise ValueError("invalid Content-Length header")
                lengths.append(int(raw_length))
        if len(lengths) != 1:
            raise ValueError("expected one Content-Length header")
        length = lengths[0]
        while len(self._buffer) < length:
            self._read_chunk(deadline)
        payload = bytes(self._buffer[:length])
        del self._buffer[:length]
        return _json.loads(payload)

    def receive(self, *, timeout=None):
        """Return the oldest queued message, or read the next parsed JSON value.

        Timeout must be finite and positive. Transport/JSON errors raise; EOF
        before a complete message raises EOFError. Product error messages and
        nonzero exits are not reinterpreted; returncode exposes the latter.
        """
        self._ensure_open()
        duration = _duration(self._timeout if timeout is None else timeout)
        if self._pending:
            return self._pending.pop(0)
        return self._receive_wire(_time.monotonic() + duration)

    def receive_matching(self, predicate, *, timeout=None):
        """Return the first matching JSON value, retaining others in arrival order.

        The whole search has one deadline. Predicate, decoding, transport and
        timeout errors raise; EOF raises EOFError. Product error messages remain
        messages, and exit status is available through returncode or close().
        """
        self._ensure_open()
        duration = _duration(self._timeout if timeout is None else timeout)
        deadline = _time.monotonic() + duration
        for index, message in enumerate(self._pending):
            if _time.monotonic() >= deadline:
                raise TimeoutError("timed out waiting for matching JSON message")
            if predicate(message):
                return self._pending.pop(index)
        while True:
            if _time.monotonic() >= deadline:
                raise TimeoutError("timed out waiting for matching JSON message")
            message = self._receive_wire(deadline)
            self._pending.append(message)
            if predicate(message):
                return self._pending.pop()

    def close(self):
        """Close stdin, drain stdout and return (actual exit status, stderr text).

        Repeated successful calls return the same tuple. Nonzero status is
        returned unchanged. If shutdown exceeds the configured deadline, kill
        the owned process group, reap with a bounded wait, then raise the original
        TimeoutExpired. Cleanup/I/O/decode errors raise; repeated failed closes
        re-raise the stored error. No protocol shutdown request is invented.
        """
        if self._closed:
            if self._close_error is not None:
                raise self._close_error
            return self._close_result
        try:
            self._process.stdin.close()
            self._process.stdin = None
            try:
                tail, _ = self._process.communicate(timeout=self._timeout)
            except _subprocess.TimeoutExpired as error:
                _kill_and_wait(self._process, self._timeout)
                error.stderr = self.stderr
                raise
            self._buffer.extend(tail)
            self._close_result = (self._process.returncode, self.stderr)
            return self._close_result
        except BaseException as error:
            self._close_error = error
            raise
        finally:
            try:
                if self._process.poll() is None:
                    _kill_and_wait(self._process, self._timeout)
            finally:
                self._closed = True
                self._selector.close()
                self._process.stdout.close()
                self._stderr.close()

    def __enter__(self):
        """Return this open driver; a closed driver raises ValueError.

        This performs no wait and does not interpret exit status.
        """
        self._ensure_open()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        """Close and return False, propagating body errors and cleanup errors.

        Cleanup failures retain the body error through Python exception chaining.
        Product exit status is retained by close(), never asserted here.
        """
        self.close()
        return False
