# feature: F00
"""Shared invocation machinery; product expectations belong in feature tests.

Commands always run in the product directory captured when this module is
imported. Support files must be passed by absolute path. Rust callers supply
complete manifests and source, including their plain public imports. Python
callers supply source with plain public imports and use the image's real
extension through its normal import environment; this module neither installs
packages nor changes import paths. Cargo's JSON messages are build metadata,
not evidence of a database operation succeeding.
"""

import contextlib as _contextlib
import dataclasses as _dataclasses
import json as _json
import math as _math
import os as _os
from pathlib import Path as _Path
import queue as _queue
import select as _select
import signal as _signal
import subprocess as _subprocess
import sys as _sys
import tempfile as _tempfile
import threading as _threading
import time as _time


__all__ = [
    "HelperError", "CommandResult", "CargoResult", "ManagedProcess",
    "product_directory", "rust_library_directory", "temporary_directory", "rust_project",
    "parse_json", "parse_json_lines", "run_command", "run_python",
    "start_process", "cargo_build",
]

_PRODUCT_DIRECTORY = _Path.cwd().resolve()


class HelperError(AssertionError):
    """Signal a machinery failure, never a product result or product exit code.

    Startup, deadline, stream and artifact failures raise this exception with
    their original exception chained when available. Product nonzero exits are
    instead returned in CommandResult.
    """


def _deadline(timeout):
    if not _math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a finite positive number of seconds")
    return _time.monotonic() + timeout


def _remaining(deadline):
    remaining = deadline - _time.monotonic()
    if remaining <= 0:
        raise HelperError("operation exceeded its deadline")
    return remaining


def _environment(overrides):
    environment = _os.environ.copy()
    for key, value in (overrides or {}).items():
        if value is None:
            environment.pop(key, None)
        else:
            environment[key] = _os.fspath(value)
    return environment


def _argv(command):
    if isinstance(command, (str, bytes, _os.PathLike)):
        raise TypeError("command must be a nonempty sequence of arguments")
    arguments = tuple(_os.fspath(part) for part in command)
    if not arguments:
        raise ValueError("command must not be empty")
    return arguments


def rust_library_directory():
    """Resolve the public Rust package in a single package or a Cargo workspace."""
    result = run_command(("cargo", "metadata", "--offline", "--no-deps",
                          "--format-version", "1", "--manifest-path",
                          str(product_directory() / "Cargo.toml")))
    assert result.returncode == 0, result.stderr
    metadata = _json.loads(result.stdout)
    members = set(metadata["workspace_members"])
    libraries = [
        _Path(package["manifest_path"]).resolve().parent
        for package in metadata["packages"]
        if package["id"] in members and package["name"] == "velnora"
        and any(target["name"] == "velnora" and {"lib", "rlib"}.intersection(target["crate_types"])
                for target in package["targets"])
    ]
    assert len(libraries) == 1, libraries
    assert libraries[0].is_relative_to(product_directory()), libraries
    return libraries[0]


def product_directory():
    """Return the absolute product working directory; no process is started.

    Filesystem resolution errors propagate during module import.
    """
    return _PRODUCT_DIRECTORY


@_dataclasses.dataclass(frozen=True)
class CommandResult:
    """Return raw process evidence: args, signed returncode, stdout and stderr.

    Streams are bytes without decoding or trimming. Zero/nonzero status and
    negative Linux signal status are preserved, including intentional kills.
    Machinery failures raise HelperError instead of returning this object.
    """

    args: tuple
    returncode: int
    stdout: bytes
    stderr: bytes


def parse_json(data):
    """Return one decoded JSON value from bytes or text, with no field guessing.

    Invalid encoding/JSON raises its original parser exception; no exit status
    is inferred from the value. Nonstandard NaN and Infinity are rejected.
    """
    return _json.loads(data, parse_constant=_invalid_constant)


def _invalid_constant(value):
    raise ValueError("nonstandard JSON constant: " + value)


def parse_json_lines(data):
    """Return all JSON values from nonempty lines of bytes or text, in order.

    Every nonempty line is parsed, including the last unterminated line. Invalid
    encoding/JSON raises; blank separator lines carry no value. Exit codes are
    never inferred from messages.
    """
    return [parse_json(line) for line in data.splitlines() if line.strip()]


@_contextlib.contextmanager
def temporary_directory(*, parent=None):
    """Yield an absolute temporary Path and remove it on context exit.

    Creation/cleanup errors propagate; exceptions in the body are not suppressed.
    This does not change the product working directory or represent an exit code.
    """
    with _tempfile.TemporaryDirectory(dir=parent, prefix="suite-") as directory:
        yield _Path(directory).resolve()


@_contextlib.contextmanager
def rust_project(manifest, files, *, parent=None):
    """Yield a temporary external Cargo project Path containing caller input.

    manifest is the complete Cargo.toml text; files maps relative paths to text
    or bytes, allowing binary, library and no-std callers. No dependencies,
    product imports or feature flags are invented. Unsafe paths and duplicate
    manifest input raise ValueError; I/O and body errors propagate. No build is
    performed and no exit status is represented.
    """
    with temporary_directory(parent=parent) as directory:
        (directory / "Cargo.toml").write_text(manifest, encoding="utf-8")
        for name, content in files.items():
            relative = _Path(name)
            if relative.is_absolute() or ".." in relative.parts or relative == _Path("."):
                raise ValueError("project files must have safe relative paths")
            if relative == _Path("Cargo.toml"):
                raise ValueError("supply Cargo.toml through manifest only")
            destination = directory / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                destination.write_bytes(content)
            else:
                destination.write_text(content, encoding="utf-8")
        yield directory


def _kill_group(process):
    try:
        _os.killpg(process.pid, _signal.SIGKILL)
    except ProcessLookupError:
        pass  # The exact process group has already exited.


def run_command(command, *, input=None, env=None, timeout=120):
    """Return CommandResult for an argv command, including nonzero exits.

    input is bytes or None (immediate stdin EOF). env overlays the inherited
    environment; a None value removes that variable. stdout/stderr are captured
    separately as bytes. Startup and timeout raise HelperError; timeout kills
    only this invocation's process group and preserves partial logs in the error.
    """
    deadline = _deadline(timeout)
    arguments = _argv(command)
    if input is not None and not isinstance(input, bytes):
        raise TypeError("input must be bytes or None")
    try:
        process = _subprocess.Popen(
            arguments, cwd=_PRODUCT_DIRECTORY, env=_environment(env),
            stdin=_subprocess.PIPE, stdout=_subprocess.PIPE,
            stderr=_subprocess.PIPE, start_new_session=True,
        )
    except OSError as error:
        raise HelperError(f"cannot start {arguments!r}") from error
    try:
        stdout, stderr = process.communicate(input, timeout=_remaining(deadline))
    except BaseException as error:
        _kill_group(process)
        try:
            stdout, stderr = process.communicate(timeout=5)
        except _subprocess.TimeoutExpired as cleanup_error:
            raise HelperError(f"cannot reap {arguments!r} after termination") from cleanup_error
        if isinstance(error, (_subprocess.TimeoutExpired, HelperError)):
            raise HelperError(
                f"command exceeded {timeout}s: {arguments!r}; "
                f"stdout={stdout!r}; stderr={stderr!r}"
            ) from error
        raise
    return CommandResult(arguments, process.returncode, stdout, stderr)


def run_python(source, args=(), *, python=None, input=None, env=None, timeout=120):
    """Return CommandResult for caller-supplied Python source and argv arguments.

    Uses the supplied interpreter or the running interpreter, with normal public
    imports and the product cwd. Nonzero exits are returned unchanged; startup,
    timeout and invalid input errors follow run_command. No extension is mocked,
    installed, dynamically imported or silently substituted.
    """
    executable = _sys.executable if python is None else _os.fspath(python)
    return run_command(
        [executable, "-c", source, *args], input=input, env=env, timeout=timeout,
    )


class ManagedProcess:
    """Own a child with bounded byte input, JSON-line output and raw logs.

    Construct via start_process for automatic cleanup. Each public operation has
    a finite timeout. Nonzero exits are returned by wait/kill; startup, protocol,
    premature EOF and deadline failures raise. stderr is drained independently
    so diagnostics cannot block stdout handshakes. Messages describe the caller's
    protocol; this class assigns no product meaning to them.
    """

    def __init__(self, command, *, env=None):
        """Start argv in the product cwd; return an owner or raise HelperError.

        No exit status is inferred before wait. The child has its own session.
        """
        self._args = _argv(command)
        try:
            self._process = _subprocess.Popen(
                self._args, cwd=_PRODUCT_DIRECTORY, env=_environment(env),
                stdin=_subprocess.PIPE, stdout=_subprocess.PIPE,
                stderr=_subprocess.PIPE, start_new_session=True, bufsize=0,
            )
        except OSError as error:
            raise HelperError(f"cannot start {self._args!r}") from error
        self._messages = _queue.Queue()
        self._stdout = []
        self._stderr = []
        self._stream_errors = []
        self._buffer = b""
        self._eof = False
        self._result = None
        self._threads = []
        for stream, chunks, messages in (
            (self._process.stdout, self._stdout, self._messages),
            (self._process.stderr, self._stderr, None),
        ):
            thread = _threading.Thread(
                target=self._pump, args=(stream, chunks, messages), daemon=True,
            )
            thread.start()
            self._threads.append(thread)

    def _pump(self, stream, chunks, messages):
        try:
            while True:
                chunk = stream.read(65536)
                if not chunk:
                    break
                chunks.append(chunk)
                if messages is not None:
                    messages.put(chunk)
        except Exception as error:
            self._stream_errors.append(error)
            if messages is not None:
                messages.put(error)
            self._messages.put(HelperError(f"cannot read child stream: {error!r}"))
        finally:
            stream.close()
            if messages is not None:
                messages.put(None)

    def send_json(self, value, *, timeout=10):
        """Send one JSON value and newline; return None after all bytes are sent.

        Encoding errors propagate. Closed input, OS errors and deadline expiry
        raise HelperError; successful sending does not imply product acceptance.
        """
        deadline = _deadline(timeout)
        data = memoryview((_json.dumps(value, allow_nan=False) + "\n").encode("utf-8"))
        try:
            descriptor = self._process.stdin.fileno()
            _os.set_blocking(descriptor, False)
            while data:
                _, writable, _ = _select.select([], [descriptor], [], _remaining(deadline))
                if not writable:
                    raise HelperError("child stdin write exceeded its deadline")
                try:
                    written = _os.write(descriptor, data)
                except BlockingIOError:
                    continue
                if written == 0:
                    raise HelperError("child stdin accepted no bytes")
                data = data[written:]
        except (OSError, ValueError) as error:
            raise HelperError("cannot write child stdin") from error

    def read_json(self, *, timeout=10):
        """Return the next stdout JSON-line value, without searching by label.

        Blank/malformed messages raise parser errors. EOF before a value,
        stream failures and timeout raise HelperError, never a missing-result
        value. An unterminated final JSON value is accepted only at actual EOF.
        """
        deadline = _deadline(timeout)
        while b"\n" not in self._buffer and not self._eof:
            try:
                chunk = self._messages.get(timeout=_remaining(deadline))
            except _queue.Empty as error:
                raise HelperError("child JSON message exceeded its deadline") from error
            if isinstance(chunk, Exception):
                raise HelperError("cannot read child output") from chunk
            if chunk is None:
                self._eof = True
            else:
                self._buffer += chunk
        if b"\n" in self._buffer:
            line, self._buffer = self._buffer.split(b"\n", 1)
        elif self._buffer:
            line, self._buffer = self._buffer, b""
        else:
            raise HelperError(f"child stdout ended before a JSON message: {self._args!r}")
        return parse_json(line)

    def wait(self, *, timeout=120):
        """Close stdin, await exit and return CommandResult with complete raw logs.

        Nonzero/signal exits remain data. Timeout or incomplete stream draining
        raises HelperError; use the context manager to guarantee cleanup on error.
        A subsequent wait returns the previously collected result.
        """
        if self._result is not None:
            return self._result
        deadline = _deadline(timeout)
        self._process.stdin.close()
        try:
            self._process.wait(timeout=_remaining(deadline))
        except _subprocess.TimeoutExpired as error:
            raise HelperError(f"child exit exceeded {timeout}s: {self._args!r}") from error
        for thread in self._threads:
            thread.join(timeout=_remaining(deadline))
            if thread.is_alive():
                raise HelperError("child stream did not close before its deadline")
        if self._stream_errors:
            raise HelperError("cannot capture complete child logs") from self._stream_errors[0]
        self._result = CommandResult(
            self._args, self._process.returncode,
            b"".join(self._stdout), b"".join(self._stderr),
        )
        return self._result

    def kill(self, *, timeout=5):
        """SIGKILL this invocation's process group and return its CommandResult.

        The actual exit status is preserved, even if the child already exited.
        Once wait has collected a result, no signal is sent again.
        Reaping/draining failure raises HelperError. No clean product shutdown
        is requested, making this suitable for caller-coordinated abrupt exits.
        """
        if self._result is None:
            _kill_group(self._process)
        return self.wait(timeout=timeout)


@_contextlib.contextmanager
def start_process(command, *, env=None):
    """Yield a ManagedProcess, then clean up unfinished work within five seconds.

    Startup/cleanup errors raise. Body errors propagate; if cleanup also fails,
    Python's exception chain preserves the body error. No nonzero exit is hidden
    as success: callers obtain and inspect status through wait or kill.
    """
    process = ManagedProcess(command, env=env)
    try:
        yield process
    finally:
        process.kill(timeout=5)


@_dataclasses.dataclass(frozen=True)
class CargoResult:
    """Return a build's CommandResult and parsed Cargo JSON messages.

    A failed compilation is represented by process.returncode, including for
    negative compilation tests. Invocation/JSON errors raise instead of becoming
    compiler rejection evidence. No product behavior is inferred from a build.
    """

    process: CommandResult
    messages: list

    def artifacts(self, target_name, *, crate_type=None):
        """Return compiler-artifact objects matching explicit Cargo target fields.

        Returns an empty list if Cargo reported none, including on failed builds;
        raw build status remains in process. Malformed metadata raises directly.
        No executable or extension filename is guessed from its position.
        """
        return [
            message for message in self.messages
            if message["reason"] == "compiler-artifact"
            and message["target"]["name"] == target_name
            and (crate_type is None or crate_type in message["target"]["crate_types"])
        ]

    def executable(self, target_name):
        """Return the sole matching Cargo executable field as an absolute Path.

        Failed builds, absent/ambiguous artifacts or missing files raise
        HelperError. The caller selects the target name; no binary name, build
        directory layout or diagnostic wording is assumed.
        """
        if self.process.returncode != 0:
            raise HelperError(f"cannot select executable from failed build: {self.process!r}")
        candidates = [
            _Path(message["executable"]) for message in self.artifacts(target_name)
            if message["executable"] is not None
        ]
        if len(candidates) != 1:
            raise HelperError(f"expected one executable for target {target_name!r}: {candidates!r}")
        path = candidates[0].resolve(strict=True)
        if not path.is_file():
            raise HelperError(f"Cargo executable is not a file: {path}")
        return path


def cargo_build(manifest, *, cargo, target_dir, args=(), env=None, timeout=300,
                action="build"):
    """Return CargoResult for an offline Cargo action and caller-selected config.

    cargo must be an absolute package-manager path. manifest and target_dir are
    explicit paths; use separate target directories/environment overrides for
    configuration isolation. args carries feature, target, profile and package
    choices unchanged. Cargo runs from the product cwd, never the caller project
    directory. Nonzero compilation exits are returned; startup, timeout, invalid
    arguments and malformed JSON raise. This can build Rust callers or a real
    Python cdylib without installing it or altering Python import resolution.
    """
    executable = _Path(cargo)
    if not executable.is_absolute():
        raise ValueError("cargo must be an absolute executable path")
    manifest_path = _Path(manifest).resolve(strict=True)
    output_path = _Path(target_dir).resolve()
    process = run_command(
        [executable, action, "--offline", "--manifest-path", manifest_path,
         "--target-dir", output_path, "--message-format=json", *args],
        env=env, timeout=timeout,
    )
    messages = parse_json_lines(process.stdout)
    for message in messages:
        if not isinstance(message, dict) or "reason" not in message:
            raise HelperError("Cargo stdout contained a non-message JSON value")
    return CargoResult(process, messages)
