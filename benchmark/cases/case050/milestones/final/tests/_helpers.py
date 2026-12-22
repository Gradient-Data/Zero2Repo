# feature: F00
"""Shared process, build, workspace, and environment helpers for the suite."""

from __future__ import annotations

import math
import os
import shutil
import signal
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Iterator, Mapping, Sequence


__all__ = [
    "assert_data_equal",
    "ProcessExecutionError",
    "ProcessResult",
    "build_cli",
    "candidate_cli",
    "build_go_driver",
    "isolated_environment",
    "run_process",
    "stop_process",
    "temporary_workspace",
]


@dataclass(frozen=True)
class ProcessResult:
    """A completed process result with byte output and its unmodified exit status.

    Any exit status, including nonzero, is stored in ``returncode``. Failures
    to start, wait for, or observe a process raise ``ProcessExecutionError``.
    """

    command: tuple[str, ...]
    cwd: Path
    stdout: bytes
    stderr: bytes
    returncode: int


class ProcessExecutionError(RuntimeError):
    """A required process operation failed before producing a usable result.

    ``returncode`` contains a known nonzero tool status, or is ``None`` when
    startup failed, the process timed out, or its status could not be observed.
    ``timed_out`` distinguishes a timeout. ``stdout`` and ``stderr`` contain
    any bytes captured before failure. The originating exception is available
    through ``__cause__``.
    """

    def __init__(
        self,
        command: tuple[str, ...],
        cwd: Path,
        *,
        cause: BaseException,
        returncode: int | None = None,
        stdout: bytes = b"",
        stderr: bytes = b"",
        timed_out: bool = False,
    ) -> None:
        self.command = command
        self.cwd = cwd
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.timed_out = timed_out
        if timed_out:
            reason = "timed out"
        elif returncode is not None:
            reason = f"exited with status {returncode}"
        else:
            reason = "could not be started or observed"
        message = f"process {command!r} {reason} in {str(cwd)!r}: {cause}"
        if stderr:
            message += "\n" + stderr.decode("utf-8", errors="backslashreplace")
        super().__init__(message)


def stop_process(process, timeout=5):
    """Bound cleanup of a service started with start_new_session=True.

    Descendants may retain service pipes after the leader exits, so clean the
    process group as well as reaping the leader. Preserve its actual status.
    """
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        pass
    finally:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait(timeout=timeout)


def run_process(
    command: Sequence[str | os.PathLike[str]],
    *,
    cwd: str | os.PathLike[str] | None = None,
    env: Mapping[str, str] | None = None,
    stdin: bytes | str | None = None,
    timeout: float = 30.0,
    cleanup_timeout: float = 2.0,
) -> ProcessResult:
    """Run an argument vector without a shell and capture complete byte streams.

    ``cwd`` defaults to the current directory. ``env`` replaces the inherited
    environment when supplied. Text input is UTF-8 encoded; absent input is
    closed at process start. Any process exit status, including nonzero, is
    returned unchanged in ``ProcessResult``. Startup, timeout, and observation
    failures raise ``ProcessExecutionError`` with partial output and the
    original exception as its cause.
    """

    if isinstance(command, (str, bytes)) or not command:
        raise ValueError("command must be a non-empty argument sequence")
    args = tuple(os.fspath(part) for part in command)
    if any(not isinstance(part, str) for part in args):
        raise TypeError("command arguments must be text paths or strings")
    if any(not part for part in args):
        raise ValueError("command arguments must not be empty")
    if not math.isfinite(timeout) or not math.isfinite(cleanup_timeout):
        raise ValueError("process and cleanup timeouts must be finite")
    if timeout <= 0 or cleanup_timeout <= 0:
        raise ValueError("process and cleanup timeouts must be positive")

    working_directory = Path.cwd() if cwd is None else Path(cwd)
    working_directory = working_directory.resolve()
    if not working_directory.is_dir():
        raise NotADirectoryError(working_directory)

    process_environment: dict[str, str] | None = None
    if env is not None:
        process_environment = dict(env)
        if any(not isinstance(key, str) or not isinstance(value, str)
               for key, value in process_environment.items()):
            raise TypeError("environment keys and values must be strings")

    if isinstance(stdin, str):
        input_bytes = stdin.encode("utf-8")
    elif stdin is None or isinstance(stdin, bytes):
        input_bytes = stdin
    else:
        raise TypeError("stdin must be bytes, text, or None")

    try:
        process = subprocess.Popen(
            args,
            cwd=working_directory,
            env=process_environment,
            stdin=subprocess.PIPE if input_bytes is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=(os.name == "posix"),
        )
    except OSError as exc:
        raise ProcessExecutionError(args, working_directory, cause=exc) from exc

    try:
        stdout, stderr = process.communicate(input=input_bytes, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        try:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
        except ProcessLookupError:
            pass
        except OSError:
            # Preserve the timeout as the primary failure; bounded collection
            # below still records any output available from the process.
            pass
        try:
            stdout, stderr = process.communicate(timeout=cleanup_timeout)
        except subprocess.TimeoutExpired as cleanup_exc:
            stdout = cleanup_exc.output or exc.output or b""
            stderr = cleanup_exc.stderr or exc.stderr or b""
        failure = ProcessExecutionError(
            args,
            working_directory,
            cause=exc,
            stdout=stdout or b"",
            stderr=stderr or b"",
            timed_out=True,
        )
        raise failure from exc
    except OSError as exc:
        try:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
        except OSError:
            pass
        try:
            stdout, stderr = process.communicate(timeout=cleanup_timeout)
        except subprocess.TimeoutExpired as cleanup_exc:
            stdout = cleanup_exc.output or b""
            stderr = cleanup_exc.stderr or b""
        except OSError:
            stdout, stderr = b"", b""
        raise ProcessExecutionError(
            args,
            working_directory,
            cause=exc,
            returncode=process.poll(),
            stdout=stdout or b"",
            stderr=stderr or b"",
        ) from exc

    return ProcessResult(
        command=args,
        cwd=working_directory,
        stdout=stdout,
        stderr=stderr,
        returncode=process.returncode,
    )


def _resolve_go_executable(
    go_executable: str | os.PathLike[str] | None,
) -> str:
    """Resolve the Go compiler to an absolute executable path or raise."""

    requested = "go" if go_executable is None else os.fspath(go_executable)
    if os.path.dirname(requested):
        candidate = Path(requested).resolve()
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
        raise FileNotFoundError(f"Go compiler is not executable: {candidate}")
    located = shutil.which(requested)
    if located is None:
        raise FileNotFoundError(f"Go compiler {requested!r} was not found on PATH")
    return str(Path(located).resolve())


_cli_workspace = None


@lru_cache(maxsize=1)
def candidate_cli() -> Path:
    """Build the candidate CLI once in a temporary directory for this process."""
    global _cli_workspace
    _cli_workspace = tempfile.TemporaryDirectory(prefix="candidate-cli-")
    return build_cli(Path(_cli_workspace.name) / "velnora")


def build_cli(
    output: str | os.PathLike[str],
    *,
    cwd: str | os.PathLike[str] | None = None,
    env: Mapping[str, str] | None = None,
    go_executable: str | os.PathLike[str] | None = None,
    timeout: float = 300.0,
) -> Path:
    """Build the suite's CLI entry point and return its absolute binary path.

    Builds use read-only module resolution and omit VCS stamping so that
    a read-only checkout owned by another account can be built.
    The shared plan fixes the build target as ``./cmd/velnora``. A failed build
    raises ``ProcessExecutionError`` with captured output and the original
    cause. A nonzero build status is retained in ``returncode``; startup and
    timeout failures retain their original causes and captured output.
    """

    product_directory = Path.cwd() if cwd is None else Path(cwd)
    product_directory = product_directory.resolve()
    binary = Path(output)
    if not binary.is_absolute():
        binary = product_directory / binary
    binary = binary.resolve()
    binary.parent.mkdir(parents=True, exist_ok=True)
    compiler = _resolve_go_executable(go_executable)
    result = run_process(
        (compiler, "build", "-mod=readonly", "-buildvcs=false", "-o", str(binary), "./cmd/velnora"),
        cwd=product_directory,
        env=env,
        timeout=timeout,
    )
    if result.returncode != 0:
        cause = subprocess.CalledProcessError(
            result.returncode, result.command, output=result.stdout, stderr=result.stderr
        )
        raise ProcessExecutionError(
            result.command,
            result.cwd,
            cause=cause,
            returncode=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
        ) from cause
    return binary


def build_go_driver(
    source: str,
    output: str | os.PathLike[str],
    *,
    cwd: str | os.PathLike[str] | None = None,
    env: Mapping[str, str] | None = None,
    go_executable: str | os.PathLike[str] | None = None,
    timeout: float = 300.0,
) -> Path:
    """Compile caller-provided Go driver source and return its binary path.

    The source is written to a temporary system directory and removed after
    compilation, while the compiler runs with ``cwd`` as its working
    directory. The helper does not add imports or product behavior to it.
    A nonzero build status, startup failure, or timeout raises
    ``ProcessExecutionError`` with captured output and the original cause.
    """

    product_directory = Path.cwd() if cwd is None else Path(cwd)
    product_directory = product_directory.resolve()
    binary = Path(output)
    if not binary.is_absolute():
        binary = product_directory / binary
    binary = binary.resolve()
    binary.parent.mkdir(parents=True, exist_ok=True)
    compiler = _resolve_go_executable(go_executable)

    with tempfile.TemporaryDirectory(prefix="velnora-go-driver-") as temp_dir:
        source_path = Path(temp_dir) / "main.go"
        source_path.write_text(source, encoding="utf-8")
        result = run_process(
            (compiler, "build", "-o", str(binary), str(source_path)),
            cwd=product_directory,
            env=env,
            timeout=timeout,
        )
    if result.returncode != 0:
        cause = subprocess.CalledProcessError(
            result.returncode, result.command, output=result.stdout, stderr=result.stderr
        )
        raise ProcessExecutionError(
            result.command,
            result.cwd,
            cause=cause,
            returncode=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
        ) from cause
    return binary


@contextmanager
def temporary_workspace(
    base: str | os.PathLike[str] | None = None,
    *,
    prefix: str = "velnora-test-",
) -> Iterator[Path]:
    """Yield a fresh directory and remove it when the context exits.

    ``base`` defaults to the current directory, keeping relative product
    resources available from the harness working directory. Filesystem errors
    creating or removing the workspace are raised to the caller.
    """

    parent = Path.cwd() if base is None else Path(base)
    parent = parent.resolve()
    if not parent.is_dir():
        raise NotADirectoryError(parent)
    with tempfile.TemporaryDirectory(prefix=prefix, dir=parent) as directory:
        yield Path(directory)


def isolated_environment(
    workspace: str | os.PathLike[str],
    *,
    updates: Mapping[str, str] | None = None,
    remove: Sequence[str] = (),
) -> dict[str, str]:
    """Return an inherited environment with workspace-local home and cache.

    ``updates`` overlays caller-selected variables and ``remove`` deletes
    inherited variables; ``HOME`` and ``XDG_CACHE_HOME`` are reserved and
    always point beneath the workspace. The helper sets standard ``HOME`` and
    ``XDG_CACHE_HOME`` paths beneath ``workspace``; it does not invent
    product-specific registry or module settings. No process is started and
    the caller's environment is not modified.
    """

    root = Path(workspace).resolve()
    root.mkdir(parents=True, exist_ok=True)
    home = root / "home"
    cache = root / "cache"
    home.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)

    result = os.environ.copy()
    for key in remove:
        if not isinstance(key, str):
            raise TypeError("environment variable names must be strings")
        result.pop(key, None)
    if updates is not None:
        if "HOME" in updates or "XDG_CACHE_HOME" in updates:
            raise ValueError("HOME and XDG_CACHE_HOME are reserved for workspace isolation")
        for key, value in updates.items():
            if not isinstance(key, str) or not isinstance(value, str):
                raise TypeError("environment keys and values must be strings")
            result[key] = value
    result["HOME"] = str(home)
    result["XDG_CACHE_HOME"] = str(cache)
    return result


def assert_data_equal(actual, expected):
    """Compare decoded data, retaining booleans' distinction from numbers.

    JSON has one numeric kind: 2 and 2.0 may represent the same value. Python's
    boolean subclass of int must not make true/false stand in for 1/0, including
    inside a nested list or object.
    """
    if isinstance(expected, bool) or expected is None:
        assert actual is expected, (actual, expected)
    elif isinstance(expected, (int, float)):
        assert type(actual) in (int, float), (actual, expected)
        assert actual == expected, (actual, expected)
    elif isinstance(expected, dict):
        assert isinstance(actual, dict) and actual.keys() == expected.keys(), (actual, expected)
        for key in expected:
            assert_data_equal(actual[key], expected[key])
    elif isinstance(expected, list):
        assert isinstance(actual, list) and len(actual) == len(expected), (actual, expected)
        for item, wanted in zip(actual, expected):
            assert_data_equal(item, wanted)
    else:
        assert type(actual) is type(expected) and actual == expected, (actual, expected)
