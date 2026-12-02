# feature: F00
"""Shared, assertion-free transport for public C API probes.

All product paths, build commands, headers and link inputs come from callers.
There is no work at import time and no pytest fixture or test registration.

Typical ownership: a session fixture calls build_library with the documented
Make command and archive path. A feature uses temporary_directory, supplies a
complete C translation unit to compile_bridge, and calls run_bridge. The C
program includes only public headers and owns its product handles and buffers.
Put a sequence of calls, buffer mutations, observations and releases in that
one program to retain state in one process. Each run starts a fresh process.
API return values must be emitted as observations, not mapped to bridge exit
codes: a nonzero bridge exit means the observation mechanism failed.

Use stdin bytes or write_files for exact length-counted inputs. c_bytes also
provides a C literal and its explicit byte length; it does not interpret Swift.
Feature helpers own all product-specific readers, traversals and assertions.
"""

from __future__ import annotations

import contextlib as _contextlib
import functools as _functools
import shutil as _shutil
import dataclasses as _dataclasses
import json as _json
import math as _math
import os as _os
import pathlib as _pathlib
import signal as _signal
import subprocess as _subprocess
import tempfile as _tempfile

__all__ = [
    "HelperError", "ProcessResult", "BuildResult", "run_process",
    "build_library", "compile_bridge", "run_bridge", "temporary_directory",
    "write_files", "c_bytes",
]


class HelperError(AssertionError):
    """Infrastructure failure, never a product answer.

    result is the captured ProcessResult when available, otherwise None.
    Spawn, timeout, filesystem and parsing failures retain their original
    exception as __cause__. Nonzero build/bridge exits retain both streams.
    """

    def __init__(self, message, *, result=None):
        """Initialize the exception; return None and retain the raw result."""
        self.result = result
        if result is not None:
            message += (
                f"\ncommand: {result.command!r}\ncwd: {str(result.cwd)!r}"
                f"\nreturncode: {result.returncode!r}"
                f"\nstdout: {result.stdout!r}\nstderr: {result.stderr!r}"
            )
        super().__init__(message)


@_dataclasses.dataclass(frozen=True)
class ProcessResult:
    """Raw process observation: command, cwd, returncode and byte streams.

    A normal exit has its actual nonnegative returncode, including nonzero.
    Negative signal statuses appear on HelperError.result. On timeout before
    reaping, returncode can be None; such results are only attached to errors.
    No decoding, stream merging or product-status interpretation is implicit.
    """

    command: tuple[str, ...]
    cwd: _pathlib.Path
    returncode: int | None
    stdout: bytes
    stderr: bytes

    def text(self, channel, *, encoding="utf-8"):
        """Return strictly decoded stdout or stderr, selected explicitly.

        Exit status is unchanged. Invalid channels raise ValueError; decoding
        failures raise HelperError with this result and the original cause.
        """
        if channel not in ("stdout", "stderr"):
            raise ValueError("channel must be 'stdout' or 'stderr'")
        try:
            return getattr(self, channel).decode(encoding, errors="strict")
        except (UnicodeError, LookupError) as exc:
            raise HelperError(f"Cannot decode {channel}", result=self) from exc

    def json(self, channel):
        """Parse the entire selected UTF-8 stream and return its JSON value.

        Does not interpret exit status or search for embedded JSON. Malformed
        JSON raises HelperError with raw output and the parser's original cause.
        """
        def reject_constant(value):
            raise ValueError(f"Non-JSON numeric constant: {value}")

        try:
            return _json.loads(self.text(channel), parse_constant=reject_constant)
        except ValueError as exc:
            raise HelperError(f"Cannot parse {channel} as JSON", result=self) from exc


@_dataclasses.dataclass(frozen=True)
class BuildResult:
    """An artifact path and the successful build's raw ProcessResult.

    Returned only after a zero build exit and an existing artifact. Build,
    compiler and artifact-read failures raise HelperError instead of returning
    an old artifact. The caller owns the artifact directory and its lifetime.
    """

    path: _pathlib.Path
    process: ProcessResult


def _command(command):
    if isinstance(command, (str, bytes, _os.PathLike)):
        raise TypeError("command must be an argument sequence, not a shell string")
    args = tuple(_os.fspath(part) for part in command)
    if not args or any(not isinstance(part, str) or "\0" in part for part in args):
        raise ValueError("command must contain NUL-free text arguments")
    return args


def _environment(changes):
    env = _os.environ.copy()
    if changes is not None:
        for key, value in changes.items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value
    return env


def _stop(process):
    # The new process session is ours; never signal unrelated processes.
    try:
        _os.killpg(process.pid, _signal.SIGKILL)
    except ProcessLookupError:
        pass  # Exiting between the timeout and kill is an ordinary race.
    return process.communicate(timeout=5)


def run_process(command, *, cwd=None, input=b"", env=None, timeout=30):
    """Run an argv sequence without a shell; return a raw ProcessResult.

    cwd defaults to the harness's product working directory. input is bytes
    (including embedded NULs) or UTF-8 text, sent verbatim before closing stdin.
    env overlays inherited variables; None values remove individual variables
    without modifying the Python process environment. timeout is a positive,
    finite number of seconds. Streams remain separate byte strings.

    Normal nonzero exits are returned for caller assertions. Signal exits,
    launch failures and timeouts raise HelperError; available output and the
    original exception are retained. Timeout cleanup kills only this process
    group and has its own five-second bound. No retry or cached result is used.
    """
    args = _command(command)
    if isinstance(timeout, bool) or not _math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a positive finite number of seconds")
    if isinstance(input, str):
        input = input.encode("utf-8")
    if not isinstance(input, bytes):
        raise TypeError("input must be bytes or text")
    directory = _pathlib.Path.cwd() if cwd is None else _pathlib.Path(cwd).absolute()
    try:
        process = _subprocess.Popen(
            args, cwd=directory, env=_environment(env),
            stdin=_subprocess.PIPE, stdout=_subprocess.PIPE,
            stderr=_subprocess.PIPE, start_new_session=True,
        )
    except (OSError, ValueError) as exc:
        raise HelperError(f"Cannot launch {args!r} in {str(directory)!r}") from exc
    try:
        stdout, stderr = process.communicate(input=input, timeout=timeout)
    except _subprocess.TimeoutExpired as exc:
        try:
            stdout, stderr = _stop(process)
        except (OSError, _subprocess.TimeoutExpired) as cleanup:
            partial = ProcessResult(args, directory, process.returncode,
                                    exc.output or b"", exc.stderr or b"")
            raise HelperError(
                f"Process exceeded {timeout}s; cleanup failed: {cleanup!r}",
                result=partial,
            ) from exc
        result = ProcessResult(args, directory, process.returncode, stdout, stderr)
        raise HelperError(f"Process exceeded {timeout}s", result=result) from exc
    except BaseException as exc:
        try:
            _stop(process)
        except (OSError, _subprocess.TimeoutExpired) as cleanup:
            raise HelperError(f"Process I/O failed; cleanup failed: {cleanup!r}") from exc
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        raise HelperError(f"Process I/O failed for {args!r}") from exc
    finally:
        for stream in (process.stdin, process.stdout, process.stderr):
            stream.close()
    result = ProcessResult(args, directory, process.returncode, stdout, stderr)
    if result.returncode < 0:
        raise HelperError("Process terminated by a signal", result=result)
    return result


def _success(result, activity):
    if result.returncode != 0:
        raise HelperError(f"{activity} failed", result=result)


def _artifact(path, result):
    try:
        with path.open("rb"):
            pass
    except OSError as exc:
        raise HelperError(f"Cannot read built artifact {str(path)!r}", result=result) from exc
    return BuildResult(path, result)


@_functools.lru_cache(maxsize=None)
def _check_build(command, product, library, env_items, timeout):
    # The documented build runs on a writable copy, once per session. The
    # archive used by every observation still comes from the delivered tree.
    with temporary_directory() as directory:
        staged = directory / "product"
        _shutil.copytree(product, staged, symlinks=True)
        for path in (staged, *staged.rglob("*")):
            if not path.is_symlink():
                path.chmod(path.stat().st_mode | 0o200 | (0o100 if path.is_dir() else 0))
        result = run_process(command, cwd=staged, env=dict(env_items), timeout=timeout)
        _success(result, "Library build")
        _artifact(staged / library, result)
        return result


def build_library(command, *, library, cwd=None, env=None, timeout=180):
    """Check the delivered artifact and the public build independently.

    Make is verified in a writable copy. Never rebuild the read-only delivery
    or substitute the copy's output for a missing delivered library.
    """
    product = _pathlib.Path.cwd() if cwd is None else _pathlib.Path(cwd).absolute()
    path = _pathlib.Path(library)
    relative = path.relative_to(product) if path.is_absolute() else path
    delivered = _artifact(product / relative, None)
    result = _check_build(_command(command), product, relative,
                          tuple(sorted((env or {}).items())), timeout)
    return BuildResult(delivered.path, result)


def compile_bridge(source, directory, *, compiler, include_dirs, libraries,
                   cflags=("-std=c11",), ldflags=(), env=None, timeout=60):
    """Compile caller-supplied C into a BuildResult in a caller-owned directory.

    source is a complete translation unit using only public product headers.
    compiler is a GCC/Clang-compatible argv prefix; include_dirs contains only
    published header directories. libraries contains explicit archive paths or
    BuildResults, in link order. All relative paths resolve against Python's
    current working directory. cflags precede the source; ldflags follow the
    libraries. No private sources, stubs or implicit libraries are linked.

    The directory must exist. bridge.c and bridge are reserved output names;
    pre-existing files are rejected. The caller keeps this directory alive
    through execution and removes it afterwards, e.g. temporary_directory.
    Filesystem/compiler failures raise HelperError; no executable is returned
    on a nonzero exit. Compiler output is retained in BuildResult.process.
    """
    directory = _pathlib.Path(directory).absolute()
    source_path = directory / "bridge.c"
    executable = directory / "bridge"
    includes = tuple(_pathlib.Path(path).absolute() for path in include_dirs)
    archives = tuple(
        _pathlib.Path(item.path if isinstance(item, BuildResult) else item).absolute()
        for item in libraries
    )
    args = list(_command(compiler)) + list(cflags)
    for path in includes:
        args.extend(("-I", str(path)))
    args.extend((str(source_path), *(str(path) for path in archives),
                 *ldflags, "-o", str(executable)))
    try:
        if executable.exists() or executable.is_symlink():
            raise FileExistsError(f"Bridge output already exists: {executable}")
        with source_path.open("x", encoding="utf-8", newline="") as stream:
            stream.write(source)
    except OSError as exc:
        raise HelperError(f"Cannot create bridge source in {directory}") from exc
    result = run_process(args, cwd=directory, env=env, timeout=timeout)
    _success(result, "Bridge compilation")
    return _artifact(executable, result)


def run_bridge(executable, args=(), *, cwd=None, input=b"", env=None, timeout=30):
    """Run a C bridge once and return its raw zero-exit ProcessResult.

    executable is a path or BuildResult. All operations in that C program share
    one process and its handle lifetimes. Product return values belong in the
    emitted observations. Any nonzero bridge exit is an infrastructure failure
    and raises HelperError with both streams, as do signal exits and timeouts.
    Use run_process instead when a public CLI's nonzero exit is itself a result.
    """
    path = executable.path if isinstance(executable, BuildResult) else executable
    command = (str(_pathlib.Path(path).absolute()), *args)
    result = run_process(command, cwd=cwd, input=input, env=env, timeout=timeout)
    _success(result, "Bridge observation")
    return result


@_contextlib.contextmanager
def temporary_directory(*, parent=None):
    """Yield a fresh Path and remove only that directory on context exit.

    Returns a context manager, not a process status. Creation/cleanup errors
    propagate as filesystem exceptions; exceptions from the body also propagate.
    Keep bridges, library outputs and real project fixtures inside this scope.
    """
    with _tempfile.TemporaryDirectory(prefix="f00-", dir=parent) as directory:
        yield _pathlib.Path(directory)


def write_files(directory, files):
    """Write relative filename-to-bytes/text entries and return their Path map.

    Bytes are unchanged; text is UTF-8 with no newline conversion. Parent
    directories are created, existing files are never overwritten, and paths
    outside directory are rejected (including resolved symlink escapes).
    There is no process exit status. Filesystem failures raise HelperError with
    their cause; partial writes remain for inspection and caller-owned cleanup.
    """
    root = _pathlib.Path(directory).resolve()
    paths = {}
    for name, content in files.items():
        relative = _pathlib.Path(name)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("fixture names must be relative paths without '..'")
        path = root / relative
        if not path.resolve().is_relative_to(root):
            raise ValueError("fixture path escapes its directory")
        data = content.encode("utf-8") if isinstance(content, str) else content
        if not isinstance(data, bytes):
            raise TypeError("fixture contents must be bytes or text")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(data)
        except OSError as exc:
            raise HelperError(f"Cannot write fixture file {str(path)!r}") from exc
        paths[name] = path
    return paths


def c_bytes(data):
    """Return (C string literal, byte length) for bytes or UTF-8 text.

    Every byte is a three-digit octal escape, preserving embedded NULs without
    ambiguous escape boundaries. C adds its normal final NUL, excluded from the
    returned length. To construct nonterminated storage, initialize a nonempty
    char array with exactly that length. This helper does not call the product
    or represent an exit status; invalid input raises TypeError/UnicodeError.
    """
    if isinstance(data, str):
        data = data.encode("utf-8")
    if not isinstance(data, bytes):
        raise TypeError("data must be bytes or text")
    return '"' + "".join(f"\\{byte:03o}" for byte in data) + '"', len(data)
