# feature: F00
"""External-consumer transport shared by the feature suites.

The product root defaults to the judge's working directory. Rust source supplied
by callers must use public APIs, consume results completely, and serialize public
error variants/payloads explicitly. This module supplies no product operations or
expected outcomes. Consumer result writes use a private file (one JSON value per
line for sessions), independent of library stdout/stderr. Feature helpers own index/schema,
search, fast-value and panic-capture code inside their consumer sources.

Typical use: with ProbeBuilder() as builder: probe = builder.build(source).
probe.run_json(operation="create", payload={...}) starts a fresh process; a
probe.session() instead keeps one process alive for JSON-line exchanges. Temporary
index paths can be retained independently using temporary_directory(), including
across probe exits. No schema or documents are implicitly injected on reopen.
"""

from __future__ import annotations

import contextlib as _contextlib
import dataclasses as _dataclasses
import hashlib as _hashlib
import json as _json
import math as _math
import os as _os
from pathlib import Path as _Path
import selectors as _selectors
import shutil as _shutil
import signal as _signal
import subprocess as _subprocess
import tempfile as _tempfile
import time as _time

__all__ = ["ProbeFailure", "ProcessResult", "temporary_directory", "run_command",
           "parse_json", "ProbeBuilder", "RustProbe", "ProbeSession"]


# This macro belongs only to the external consumer crate. It does not intercept
# library diagnostics or calls: their stdout and stderr remain diagnostic data.
_RESULT_WRITER = r'''
macro_rules! println {
    ($($arg:tt)*) => {{
        if let Some(path) = std::env::var_os("F00_CONSUMER_RESULTS") {
            use std::io::Write as _;
            let mut file = std::fs::OpenOptions::new().append(true).open(path).unwrap();
            writeln!(&mut file, $($arg)*).unwrap();
        } else {
            std::println!($($arg)*);
        }
    }};
}
'''


class ProbeFailure(AssertionError):
    """Machinery failure; carries diagnostics, never a product error value.

    Launch, compilation, unexpected exit, timeout and decoding failures raise
    this exception. Expected library errors belong in caller-produced JSON.
    """


@_dataclasses.dataclass(frozen=True)
class ProcessResult:
    """Captured command, exit status, UTF-8 stdout and stderr.

    Returned only for explicitly accepted statuses; negative returncode denotes
    a signal when the caller explicitly accepts it. Capture/decoding errors raise
    ProbeFailure rather than yielding partial or absent results.
    """

    command: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str

    def json(self):
        """Return the complete stdout JSON value; invalid JSON raises ProbeFailure.

        Exit status was validated before this result was returned.
        """
        return parse_json(self.stdout)


def _duration(value):
    if not _math.isfinite(value) or value <= 0:
        raise ProbeFailure("timeout must be positive and finite")
    return value


def _environment(overrides):
    env = _os.environ.copy()
    for key, value in (overrides or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = str(value)
    return env


def _root(path):
    return _Path.cwd().resolve() if path is None else _Path(path).resolve()


def _stop(process):
    # Only signal the process group created for this particular invocation.
    try:
        _os.killpg(process.pid, _signal.SIGKILL)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=5)
    except _subprocess.TimeoutExpired as exc:
        raise ProbeFailure("probe did not exit after kill") from exc


def _decode(data, *, errors="strict"):
    try:
        return data.decode("utf-8", errors=errors)
    except UnicodeError as exc:
        raise ProbeFailure("probe output is not valid UTF-8") from exc


def _invalid_constant(value):
    raise ValueError(f"non-JSON numeric constant: {value}")


def parse_json(text):
    """Return a complete JSON value, preserving integers and nulls.

    Malformed/trailing data, nonfinite constants and bad encoding raise
    ProbeFailure. No status is inferred from JSON content.
    """
    try:
        if isinstance(text, bytes):
            text = text.decode("utf-8")
        return _json.loads(text, parse_constant=_invalid_constant)
    except (ValueError, TypeError, UnicodeError) as exc:
        raise ProbeFailure(f"cannot decode probe JSON: {exc}; input={text!r}") from exc


@_contextlib.contextmanager
def temporary_directory(*, parent=None):
    """Yield a fresh absolute Path and remove it on scope exit.

    The directory holds only caller state and survives individual child exits.
    Filesystem/cleanup errors raise; no product status is interpreted.
    """
    with _tempfile.TemporaryDirectory(prefix="f00-state-", dir=parent) as name:
        yield _Path(name).resolve()


def run_command(command, *, product_root=None, input_text=None, env=None,
                timeout=60, accepted_returncodes=(0,), _diagnostic_output=False):
    """Return ProcessResult from a bounded fresh process in the product root.

    command is an argument sequence, never a shell string. input_text is UTF-8
    stdin (or bytes); env overlays inherited variables, with None removing a key.
    Unexpected statuses, launch/decode errors and timeouts raise ProbeFailure
    with captured diagnostics. To observe a documented process failure, supply
    its accepted status explicitly. Library errors should normally use JSON.
    """
    _duration(timeout)
    if isinstance(command, (str, bytes)):
        raise ProbeFailure("command must be an argument sequence")
    args = tuple(str(part) for part in command)
    data = input_text.encode("utf-8") if isinstance(input_text, str) else input_text
    try:
        process = _subprocess.Popen(args, cwd=_root(product_root),
                                    env=_environment(env), stdin=_subprocess.PIPE,
                                    stdout=_subprocess.PIPE, stderr=_subprocess.PIPE,
                                    start_new_session=True)
    except (OSError, ValueError) as exc:
        raise ProbeFailure(f"cannot launch {args!r}: {exc}") from exc
    try:
        out, err = process.communicate(data, timeout=timeout)
    except _subprocess.TimeoutExpired as exc:
        _stop(process)
        out, err = process.communicate(timeout=5)
        raise ProbeFailure(f"command timed out: {args!r}\nstdout={out!r}\nstderr={err!r}") from exc
    errors = "replace" if _diagnostic_output else "strict"
    result = ProcessResult(args, process.returncode,
                           _decode(out, errors=errors), _decode(err, errors=errors))
    if result.returncode not in accepted_returncodes:
        raise ProbeFailure(f"command exited {result.returncode}: {args!r}\n"
                           f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}")
    return result


class ProbeBuilder:
    """Context-managed offline compiler/cache of caller-owned Rust consumers.

    build returns RustProbe; build/transport failures raise ProbeFailure. The
    product is a path dependency with default features enabled. Cache and Cargo
    artifacts live only in this builder's temporary directory and are removed
    on exit. No product files are modified. Use one builder for suite-wide reuse.
    """

    def __init__(self, *, product_root=None, package="velnora", cargo=None,
                 env=None, build_timeout=1200, temporary_parent=None):
        """Configure a builder; return None, raising for an unavailable Cargo.

        cargo is an absolute executable path (otherwise resolved once via PATH).
        package names the public library dependency, exposed as `product` in
        consumer Rust source. Build timeout bounds each offline invocation.
        """
        self.product_root = _root(product_root)
        self.package = package
        resolved = _shutil.which("cargo") if cargo is None else str(cargo)
        if not resolved or not _Path(resolved).is_absolute():
            raise ProbeFailure("Cargo must resolve to an absolute executable path")
        self.cargo = str(_Path(resolved).absolute())
        self.env = dict(env or {})
        self.build_timeout = _duration(build_timeout)
        self._temporary_parent = temporary_parent
        self._temporary = None
        self._cache = {}

    def __enter__(self):
        """Return this active builder; temporary-directory errors propagate."""
        if self._temporary is not None:
            raise ProbeFailure("builder is already active")
        self._temporary = _tempfile.TemporaryDirectory(prefix="f00-build-", dir=self._temporary_parent)
        self._directory = _Path(self._temporary.name).resolve()
        return self

    def __exit__(self, exc_type, exc, traceback):
        """Remove build artifacts; return None without suppressing failures."""
        if self._temporary is not None:
            self._temporary.cleanup()
            self._temporary = None
        self._cache.clear()

    def build(self, source, *, dependencies=None):
        """Return a cached RustProbe compiled from complete caller Rust source.

        Source imports the supplied root as `product`. dependencies maps extra
        crate names to TOML inline-table-compatible values (e.g. version strings
        or {"version": "1", "features": ["derive"]}). serde and serde_json are
        included for test-owned transport. Only consumer result writes are redirected:
        callers capture construction, execution and full consumption together,
        including any explicitly documented panic. Compilation failures raise.
        """
        if self._temporary is None:
            raise ProbeFailure("use ProbeBuilder as a context manager")
        deps = {"serde": {"version": "1", "features": ["derive"]},
                "serde_json": "1"}
        deps.update(dependencies or {})
        if "product" in deps:
            raise ProbeFailure("the product dependency cannot be overridden")
        spec = _json.dumps([source, deps], sort_keys=True, allow_nan=False)
        key = _hashlib.sha256(spec.encode()).hexdigest()
        if key in self._cache:
            return self._cache[key]
        name = "probe_" + key[:24]
        directory = self._directory / name
        (directory / "src").mkdir(parents=True)
        (directory / "src" / "main.rs").write_text(_RESULT_WRITER + source, encoding="utf-8")
        manifest = (f'[package]\nname = {_toml(name)}\nversion = "0.0.0"\n'
                    'edition = "2021"\n\n[workspace]\n\n[dependencies]\n'
                    f'product = {{ package = {_toml(self.package)}, '
                    f'path = {_toml(str(self.product_root))} }}\n')
        manifest += "".join(f"{_toml(k)} = {_toml(v)}\n" for k, v in deps.items())
        manifest_path = directory / "Cargo.toml"
        manifest_path.write_text(manifest, encoding="utf-8")
        env = dict(self.env)
        env.update(CARGO_NET_OFFLINE="true", CARGO_TARGET_DIR=str(self._directory / "target"))
        result = run_command([self.cargo, "build", "--offline", "--manifest-path",
                              str(manifest_path), "--bin", name, "--message-format=json"],
                             product_root=self.product_root, env=env, timeout=self.build_timeout)
        executables = []
        for line in result.stdout.splitlines():
            message = parse_json(line)
            if (message.get("reason") == "compiler-artifact"
                    and message.get("target", {}).get("name") == name
                    and message.get("executable") is not None):
                executables.append(message["executable"])
        if len(executables) != 1 or not _Path(executables[0]).is_file():
            raise ProbeFailure(f"Cargo did not report one executable: {result.stdout}")
        probe = RustProbe(executables[0], product_root=self.product_root, env=self.env)
        self._cache[key] = probe
        return probe


def _toml(value):
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{_toml(k)} = {_toml(v)}" for k, v in value.items()) + " }"
    if isinstance(value, (str, bool, int, float, list)):
        return _json.dumps(value, ensure_ascii=True, allow_nan=False)
    raise ProbeFailure(f"unsupported manifest value: {value!r}")


class RustProbe:
    """A caller-supplied executable rooted in the product working directory.

    run returns captured status/output; run_json returns parsed JSON. Unexpected
    exit, timeout and decoding failures raise ProbeFailure, never null/absence.
    """

    def __init__(self, executable, *, product_root=None, env=None):
        """Store an absolute executable path; return None, interpreting no status."""
        self.executable = str(_Path(executable).resolve())
        self.product_root = _root(product_root)
        self.env = dict(env or {})

    def run(self, args=(), *, input_text=None, timeout=60, accepted_returncodes=(0,)):
        """Return ProcessResult from a fresh process; unexpected exits/errors raise."""
        return run_command([self.executable, *args], product_root=self.product_root,
                           env=self.env, input_text=input_text, timeout=timeout,
                           accepted_returncodes=accepted_returncodes)

    def run_json(self, *, operation, payload=None, args=(), timeout=60):
        """Send {operation, payload} and return the complete consumer result JSON.

        Each call is a fresh process. Nonzero exit or malformed output raises;
        published product errors must be explicitly serialized by the probe.
        """
        request = _json.dumps({"operation": operation, "payload": payload}, allow_nan=False)
        with _tempfile.NamedTemporaryFile() as results:
            env = {**self.env, "F00_CONSUMER_RESULTS": results.name}
            diagnostic = run_command([self.executable, *args], product_root=self.product_root,
                                     env=env, input_text=request + "\n", timeout=timeout,
                                     _diagnostic_output=True)
            try:
                return parse_json(results.read())
            except ProbeFailure as exc:
                raise ProbeFailure(f"{exc}; stdout={diagnostic.stdout!r}; "
                                   f"stderr={diagnostic.stderr!r}") from exc

    def session(self, args=(), *, timeout=60):
        """Return an unstarted ProbeSession context with bounded exchanges.

        Status is checked on normal context exit; crashes/timeouts raise.
        """
        return ProbeSession([self.executable, *args], product_root=self.product_root,
                            env=self.env, timeout=timeout, _result_file=True)


class ProbeSession:
    """Context-managed JSON-line process for caller-defined readiness/release.

    send feeds named operations; receive returns exactly one parsed JSON value.
    No readiness/release names or successful product outcomes are assumed. Every
    exchange and final exit is bounded. stderr is captured in a temporary file
    to avoid pipe backpressure. Only this session's process group is terminated.
    """

    def __init__(self, command, *, product_root=None, env=None, timeout=60,
                 _result_file=False):
        """Configure a session; return None, raising on invalid timeout/command."""
        if isinstance(command, (str, bytes)):
            raise ProbeFailure("command must be an argument sequence")
        self.command = tuple(str(p) for p in command)
        self.product_root = _root(product_root)
        self.env = env
        self.timeout = _duration(timeout)
        self._pending = bytearray()
        self._output = bytearray()
        self._process = None
        self._result = None
        self._result_file = _result_file

    def __enter__(self):
        """Start and return this session; launch errors raise ProbeFailure."""
        if self._process is not None:
            raise ProbeFailure("session cannot be started twice")
        self._stderr = _tempfile.TemporaryFile()
        self._results = _tempfile.NamedTemporaryFile() if self._result_file else None
        self._stdout = _tempfile.TemporaryFile() if self._result_file else None
        env = _environment(self.env)
        if self._results is not None:
            env["F00_CONSUMER_RESULTS"] = self._results.name
        try:
            self._process = _subprocess.Popen(
                self.command, cwd=self.product_root, env=env,
                stdin=_subprocess.PIPE, stdout=self._stdout or _subprocess.PIPE, stderr=self._stderr,
                start_new_session=True, bufsize=0)
            _os.set_blocking(self._process.stdin.fileno(), False)
            if self._results is None:
                _os.set_blocking(self._process.stdout.fileno(), False)
        except (OSError, ValueError) as exc:
            if self._process is not None:
                _stop(self._process)
            self._stderr.close()
            for stream in (self._results, self._stdout):
                if stream is not None:
                    stream.close()
            raise ProbeFailure(f"cannot start session {self.command!r}: {exc}") from exc
        return self

    def _wait(self, stream, event, deadline):
        remaining = deadline - _time.monotonic()
        if remaining <= 0:
            raise ProbeFailure(f"session timed out: {self.command!r}; stdout={bytes(self._output)!r}")
        with _selectors.DefaultSelector() as selector:
            selector.register(stream, event)
            if not selector.select(remaining):
                raise ProbeFailure(f"session timed out: {self.command!r}; stdout={bytes(self._output)!r}")

    def _active(self):
        if self._process is None or self._result is not None:
            raise ProbeFailure("session is not active")
        return self._process

    def send(self, operation, payload=None, *, timeout=None):
        """Write one {operation, payload} JSON line; return None.

        A blocked write, early process exit or serialization failure raises;
        neither scheduling messages nor replies imply product success.
        """
        process = self._active()
        try:
            data = _json.dumps({"operation": operation, "payload": payload}, allow_nan=False).encode() + b"\n"
            deadline = _time.monotonic() + _duration(self.timeout if timeout is None else timeout)
            view = memoryview(data)
            while view:
                self._wait(process.stdin, _selectors.EVENT_WRITE, deadline)
                try:
                    count = _os.write(process.stdin.fileno(), view)
                except BlockingIOError:
                    continue
                view = view[count:]
        except (OSError, ValueError, TypeError) as exc:
            raise ProbeFailure(f"cannot send probe request: {exc}") from exc

    def receive(self, *, timeout=None):
        """Return the next complete JSON-line value, preserving all JSON types.

        Invalid JSON/UTF-8, missing newline, early EOF or timeout raises
        ProbeFailure. No field or label is guessed or consumed implicitly.
        """
        process = self._active()
        deadline = _time.monotonic() + _duration(self.timeout if timeout is None else timeout)
        while b"\n" not in self._pending:
            if _time.monotonic() >= deadline:
                raise ProbeFailure(f"session timed out: {self.command!r}; results={bytes(self._output)!r}")
            if self._results is None:
                self._wait(process.stdout, _selectors.EVENT_READ, deadline)
            try:
                stream = self._results if self._results is not None else process.stdout
                chunk = _os.read(stream.fileno(), 65536)
            except BlockingIOError:
                continue
            if not chunk:
                if self._results is not None and process.poll() is None:
                    remaining = deadline - _time.monotonic()
                    if remaining <= 0:
                        raise ProbeFailure(f"session timed out: {self.command!r}; results={bytes(self._output)!r}")
                    _time.sleep(min(0.01, remaining))
                    continue
                self._stderr.seek(0)
                diagnostics = self._stderr.read()
                if self._stdout is not None:
                    self._stdout.seek(0)
                    diagnostics += b"\nlibrary stdout:\n" + self._stdout.read()
                raise ProbeFailure(f"probe EOF before JSON line; status={process.poll()}; "
                                   f"stdout={bytes(self._output)!r}; stderr={diagnostics!r}")
            self._pending.extend(chunk)
            self._output.extend(chunk)
        line, _, rest = self._pending.partition(b"\n")
        self._pending = bytearray(rest)
        return parse_json(bytes(line))

    def finish(self, *, timeout=None, accepted_returncodes=(0,)):
        """Close stdin, drain stdout and return complete ProcessResult.

        Includes previously received lines. Unexpected status or failure to exit
        within the bound raises; remaining output is captured without guessing
        whether the caller intended it as a reply. Repeated calls return the
        already validated result.
        """
        if self._result is not None:
            if self._result.returncode not in accepted_returncodes:
                raise ProbeFailure(f"unexpected session status: {self._result.returncode}")
            return self._result
        process = self._active()
        process.stdin.close()
        process.stdin = None
        try:
            out, _ = process.communicate(timeout=_duration(self.timeout if timeout is None else timeout))
        except _subprocess.TimeoutExpired as exc:
            _stop(process)
            raise ProbeFailure(f"session did not finish: {self.command!r}") from exc
        if self._results is not None:
            out = self._results.read()
        self._output.extend(out)
        self._stderr.seek(0)
        diagnostics = self._stderr.read()
        if self._stdout is not None:
            self._stdout.seek(0)
            diagnostics += b"\nlibrary stdout:\n" + self._stdout.read()
        self._result = ProcessResult(self.command, process.returncode,
                                     _decode(bytes(self._output)),
                                     _decode(diagnostics, errors="replace" if self._result_file else "strict"))
        if self._result.returncode not in accepted_returncodes:
            raise ProbeFailure(f"session exited {self._result.returncode}; "
                               f"stdout={self._result.stdout!r}; stderr={self._result.stderr!r}")
        return self._result

    def __exit__(self, exc_type, exc, traceback):
        """Finish normally or terminate on error; return None, preserving failures."""
        try:
            if exc_type is None and self._result is None:
                self.finish()
        finally:
            if self._process is not None:
                # Also remove children left behind after the probe leader exits.
                _stop(self._process)
                for stream in (self._process.stdin, self._process.stdout):
                    if stream is not None:
                        stream.close()
            self._stderr.close()
            for stream in (self._results, self._stdout):
                if stream is not None:
                    stream.close()
