# feature: F00
"""Shared, product-agnostic drivers used by the feature test suites."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Mapping, Sequence


@dataclass(frozen=True)
class CommandResult:
    """Captured process result; ``returncode`` is the process exit status."""

    returncode: int
    stdout: bytes
    stderr: bytes

    @property
    def ok(self) -> bool:
        """Return whether the process exited with status zero."""
        return self.returncode == 0


def run_command(
    command: Sequence[os.PathLike[str] | str],
    *,
    cwd: os.PathLike[str] | str,
    stdin: bytes | str | None = None,
    env: Mapping[str, str] | None = None,
    timeout: float = 60.0,
) -> CommandResult:
    """Run ``command`` in ``cwd`` and return raw stdout, stderr, and exit status.

    A missing executable, invalid working directory, timeout, or other process
    failure raises an exception; non-zero product exits are represented by the
    returned ``returncode``.
    """
    if timeout <= 0:
        raise ValueError("timeout must be positive")
    data = stdin.encode() if isinstance(stdin, str) else stdin
    process_env = None if env is None else dict(env)
    completed = subprocess.run(
        [os.fspath(part) for part in command],
        cwd=os.fspath(cwd),
        input=data,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=process_env,
        timeout=timeout,
        check=False,
    )
    return CommandResult(completed.returncode, completed.stdout, completed.stderr)


def run_cli(command: Sequence[os.PathLike[str] | str], **kwargs: Any) -> CommandResult:
    """Invoke a caller-supplied CLI and return raw channels and exit status.

    Keyword arguments are those of :func:`run_command`; process and timeout
    failures raise, while a product failure is returned in ``returncode``.
    """
    return run_command(command, **kwargs)


def invoke_api(operation: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Call a public API operation and return its complete result.

    The callable and all arguments are supplied by the test. Any exception
    raised by the API propagates unchanged so failures cannot be mistaken for
    a successful result.
    """
    return operation(*args, **kwargs)


def run_api(operation: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Alias for :func:`invoke_api` for callers that use API terminology."""
    return invoke_api(operation, *args, **kwargs)


@contextmanager
def temporary_project(
    files: Mapping[str | os.PathLike[str], bytes | str] | None = None,
    *,
    symlinks: Mapping[str | os.PathLike[str], str | os.PathLike[str]] | None = None,
    prefix: str = "feature-",
) -> Iterator[Path]:
    """Yield an isolated temporary project directory and remove it afterwards.

    ``files`` are written as exact bytes (or UTF-8 text), and ``symlinks`` maps
    link paths to their explicitly supplied targets. Creation or cleanup errors
    raise instead of being converted into test data.
    """
    root = Path(tempfile.mkdtemp(prefix=prefix))
    try:
        for name, content in (files or {}).items():
            path = root / os.fspath(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode() if isinstance(content, str) else content)
        for name, target in (symlinks or {}).items():
            link = root / os.fspath(name)
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(target)
        yield root
    finally:
        shutil.rmtree(root)


project_fixture = temporary_project


def parse_json(data: bytes | str) -> Any:
    """Parse and return a JSON document; malformed input raises ``JSONDecodeError``."""
    return json.loads(data.decode() if isinstance(data, bytes) else data)


def parse_source_map(data: bytes | str) -> Mapping[str, Any]:
    """Parse a source-map JSON document and return its object unchanged."""
    value = parse_json(data)
    if not isinstance(value, dict):
        raise ValueError("source map must be a JSON object")
    return value


def parse_metadata(data: bytes | str) -> Mapping[str, Any]:
    """Parse a metadata JSON document and return its object unchanged."""
    value = parse_json(data)
    if not isinstance(value, dict):
        raise ValueError("metadata must be a JSON object")
    return value


def parse_analysis(data: bytes | str) -> str:
    """Decode readable size-analysis text without interpreting unspecified layout."""
    return data.decode() if isinstance(data, bytes) else data


def parse_event_stream(data: bytes | str) -> list[Any]:
    """Parse a newline-delimited JSON event stream into its event values."""
    text = data.decode() if isinstance(data, bytes) else data
    events: list[Any] = []
    for line in text.splitlines():
        if line.strip():
            events.append(parse_json(line))
    return events


@dataclass(frozen=True)
class HTTPResponse:
    """HTTP status, headers, and raw body returned by :func:`http_request`."""

    status: int
    headers: Mapping[str, str]
    body: bytes


def http_request(
    url: str,
    *,
    method: str = "GET",
    body: bytes | None = None,
    headers: Mapping[str, str] | None = None,
    timeout: float = 10.0,
) -> HTTPResponse:
    """Make one bounded HTTP request and return status, headers, and raw body.

    HTTP error statuses are returned as responses. URL, transport, and timeout
    failures raise; no status is silently converted into a successful value.
    """
    if timeout <= 0:
        raise ValueError("timeout must be positive")
    request = urllib.request.Request(url, data=body, headers=dict(headers or {}), method=method)
    try:
        response = urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        return HTTPResponse(error.code, dict(error.headers.items()), error.read())
    with response:
        return HTTPResponse(response.status, dict(response.headers.items()), response.read())


def execute_generated(
    command: Sequence[os.PathLike[str] | str],
    source: bytes | str,
    *,
    cwd: os.PathLike[str] | str,
    source_name: str = "generated-output.js",
    stdin: bytes | str | None = None,
    env: Mapping[str, str] | None = None,
    timeout: float = 60.0,
) -> CommandResult:
    """Write generated source in a temporary file and execute a supplied command.

    The command receives the generated file path as its final argument; its
    stdout, stderr, and exit status are returned using :class:`CommandResult`.
    File and process errors raise.
    """
    base = Path(cwd)
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="generated-", dir=base) as directory:
        path = Path(directory) / source_name
        path.write_bytes(source.encode() if isinstance(source, str) else source)
        return run_command([*command, path], cwd=base, stdin=stdin, env=env, timeout=timeout)


def wait_until(
    predicate: Callable[[], Any], *, timeout: float = 10.0, interval: float = 0.01
) -> Any:
    """Poll a caller-supplied predicate until it is truthy, with bounded waiting."""
    if timeout <= 0 or interval <= 0:
        raise ValueError("timeout and interval must be positive")
    deadline = time.monotonic() + timeout
    while True:
        value = predicate()
        if value:
            return value
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("condition was not met before timeout")
        time.sleep(min(interval, remaining))


def median(values: Iterable[float]) -> float:
    """Return the statistical median of finite timing values; empty input raises."""
    ordered = sorted(float(value) for value in values)
    if not ordered:
        raise ValueError("median requires at least one value")
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


__all__ = [
    "CommandResult",
    "HTTPResponse",
    "execute_generated",
    "http_request",
    "invoke_api",
    "median",
    "parse_analysis",
    "parse_event_stream",
    "parse_json",
    "parse_metadata",
    "parse_source_map",
    "project_fixture",
    "run_api",
    "run_cli",
    "run_command",
    "temporary_project",
    "wait_until",
]
