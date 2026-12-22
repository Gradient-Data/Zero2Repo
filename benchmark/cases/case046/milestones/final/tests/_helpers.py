# feature: F00
"""Shared transport machinery; product entry points and observations are caller-owned.

Children always run in the product directory (the pytest working directory by
default). Support scripts and artifact paths must be supplied explicitly. No
product error, absence value, output field, or binary format is inferred here.
JavaScript probes must import published entries using ordinary import syntax;
native probes must use the published Rust/C interface. Probe authors must finish
awaiting promises and consuming iterators before emitting their observations.
"""

import contextlib as _contextlib
import dataclasses as _dataclasses
import json as _json
import math as _math
import os as _os
from pathlib import Path as _Path
import signal as _signal
import secrets as _secrets
import subprocess as _subprocess
import tempfile as _tempfile

__all__ = [
    "HelperError", "ProcessResult", "run_command", "run_cli",
    "run_javascript", "run_native", "parse_json", "read_json",
    "isolated_workspace", "run_fresh_consumer",
]


class HelperError(RuntimeError):
    """Raised for invocation, timeout, decoding, or workspace failures; never a result.

    Ordinary product exit statuses remain in ProcessResult. This exception does
    not classify a product refusal or represent a contracted absence value.
    """


@_dataclasses.dataclass(frozen=True)
class ProcessResult:
    """Complete child result: argv, product cwd, returncode, stdout and stderr bytes.

    returncode is the unmodified process status (negative for a terminating
    signal on Linux). Nonzero statuses are data for callers to inspect; transport
    errors and timeouts raise HelperError instead of returning this object.
    """

    argv: tuple
    cwd: _Path
    returncode: int
    stdout: bytes
    stderr: bytes

    def text(self, channel="stdout", encoding="utf-8"):
        """Return one explicitly named channel decoded strictly with encoding.

        Exit status is unchanged; unknown channels and decoding errors raise
        HelperError. Channels are never combined or searched for a result.
        """
        if channel not in ("stdout", "stderr"):
            raise HelperError(f"Unknown output channel: {channel!r}")
        try:
            return getattr(self, channel).decode(encoding, errors="strict")
        except (UnicodeError, LookupError) as exc:
            raise HelperError(f"Cannot decode {channel} from {self.argv!r}") from exc

    def json(self, channel="stdout", encoding="utf-8"):
        """Parse the entire named channel as JSON and return its decoded value.

        No status check or field selection is implicit. Bad JSON/encoding raises
        HelperError even when the product exited nonzero.
        """
        return parse_json(self.text(channel, encoding))


def run_command(command, *, input=None, product_dir=None, env=None,
                inherit_env=True, timeout=60.0):
    """Run an argv sequence and return ProcessResult, including nonzero exits.

    input is bytes, UTF-8 text, or None (closed stdin). env overlays the inherited
    environment, or an empty environment when inherit_env=False; None values
    remove variables. cwd is product_dir, defaulting to the current product cwd.
    All output is captured as bytes without shell interpretation. Use absolute
    paths for package managers and for support scripts beside the tests.

    Start/read failures and a finite positive timeout expiring raise HelperError
    with diagnostics. On timeout the child's process group is killed and its
    direct child is reaped with a separately bounded wait. No output is treated
    as a product answer after transport failure.
    """
    if isinstance(command, (str, bytes, _os.PathLike)):
        raise HelperError("command must be a nonempty argv sequence")
    try:
        argv = tuple(_os.fspath(part) for part in command)
        if not argv:
            raise ValueError("empty command")
        limit = float(timeout)
        if not _math.isfinite(limit) or limit <= 0:
            raise ValueError("timeout must be finite and positive")
        cwd = _Path.cwd() if product_dir is None else _Path(product_dir).resolve()
        child_env = dict(_os.environ) if inherit_env else {}
        for key, value in (env or {}).items():
            if value is None:
                child_env.pop(key, None)
            else:
                child_env[key] = value
        payload = input.encode("utf-8") if isinstance(input, str) else input
        if payload is not None and not isinstance(payload, bytes):
            raise TypeError("input must be bytes, text, or None")
    except (TypeError, ValueError, OSError) as exc:
        raise HelperError(f"Invalid invocation: {exc}") from exc

    # File-backed capture avoids unbounded waits on output pipes inherited by
    # grandchildren, and preserves binary output without decoding or truncation.
    try:
        with _tempfile.TemporaryFile() as out, _tempfile.TemporaryFile() as err:
            child = _subprocess.Popen(
                argv, cwd=cwd, env=child_env, stdin=_subprocess.PIPE,
                stdout=out, stderr=err, start_new_session=True,
            )
            with _contextlib.closing(child.stdin):
                try:
                    child.communicate(payload, timeout=limit)
                except BaseException as exc:
                    try:
                        _os.killpg(child.pid, _signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    # Reap explicitly with a deadline, without Popen's
                    # context manager (whose final wait is unbounded).
                    try:
                        child.wait(timeout=5.0)
                    except _subprocess.TimeoutExpired as cleanup_exc:
                        raise HelperError(
                            f"Cannot reap child {child.pid} for {argv!r}"
                        ) from cleanup_exc
                    if isinstance(exc, _subprocess.TimeoutExpired):
                        out.seek(0)
                        err.seek(0)
                        raise HelperError(
                            f"Command timed out after {limit}s: {argv!r}; "
                            f"cwd={str(cwd)!r}; stdout={out.read()!r}; "
                            f"stderr={err.read()!r}"
                        ) from exc
                    raise
                out.seek(0)
                err.seek(0)
                return ProcessResult(argv, cwd, child.returncode, out.read(), err.read())
    except (OSError, ValueError, TypeError) as exc:
        raise HelperError(f"Cannot run/capture {argv!r} in {str(cwd)!r}: {exc}") from exc


def run_cli(command, **options):
    """Return run_command's complete result for a caller-supplied CLI argv.

    Nonzero status is returned; invocation/capture/timeout failures raise
    HelperError. All keyword options have run_command semantics.
    """
    return run_command(command, **options)


def run_javascript(runtime, source, *, args=(), **options):
    """Run caller-authored ES module source using a Node-compatible runtime argv.

    runtime is an explicit argv prefix; source contains the caller's ordinary
    public imports and observation code. args follow the evaluated source.
    Return ProcessResult with raw channels/status; transport errors raise
    HelperError. No package name, result envelope, or exception mapping is added.
    Relative imports resolve from the product cwd, never a temporary workspace.
    """
    if isinstance(runtime, (str, bytes, _os.PathLike)):
        raise HelperError("runtime must be an argv sequence")
    token = _secrets.token_hex(24)
    marker = ("\n" + token + "\n").encode()
    guarded = source + "\nprocess.stderr.write(" + _json.dumps(marker.decode()) + ");\n"
    result = run_command(
        [*runtime, "--input-type=module", "--eval", guarded, "--", *args], **options
    )
    if result.returncode == 0 and marker not in result.stderr:
        raise HelperError("JavaScript probe exited before its assertions completed")
    return _dataclasses.replace(result, stderr=result.stderr.replace(marker, b"", 1))


def run_native(command, **options):
    """Return complete results from a caller-supplied public Rust/C probe command.

    The caller supplies an already available executable or explicit build/run
    command and public API probe. Nonzero statuses are returned; transport
    failures raise HelperError. No compilation, install, or ABI is inferred.
    """
    return run_command(command, **options)


def parse_json(data):
    """Return the value parsed from an entire JSON str or byte document.

    JSON null returns None as parsed data, never as an error sentinel. Malformed
    input, invalid encoding, and non-JSON numeric constants raise HelperError.
    This parser performs no product exit-status or schema interpretation.
    """
    def reject_constant(value):
        raise ValueError(f"Non-JSON numeric constant: {value}")

    try:
        return _json.loads(data, parse_constant=reject_constant)
    except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
        raise HelperError(f"Cannot parse JSON: {exc}") from exc


def read_json(path):
    """Read exactly path as bytes and return its parsed JSON value.

    Read/parse failures raise HelperError; no search, fallback, absence mapping,
    or process-status interpretation is performed.
    """
    try:
        data = _Path(path).read_bytes()
    except (OSError, ValueError, TypeError) as exc:
        raise HelperError(f"Cannot read JSON file {path!r}") from exc
    return parse_json(data)


@_contextlib.contextmanager
def isolated_workspace(artifacts=None, *, parent=None):
    """Yield a new absolute temporary Path, deleting it when the context ends.

    artifacts maps relative filenames to bytes copied into the empty workspace.
    Paths escaping the workspace and non-byte content raise HelperError, as do
    creation/write/cleanup failures. Caller exceptions propagate unchanged; no
    exit status or product state is interpreted. The product cwd is unchanged.
    """
    try:
        temporary = _tempfile.TemporaryDirectory(prefix="suite-", dir=parent)
    except OSError as exc:
        raise HelperError("Cannot create isolated workspace") from exc
    try:
        root = _Path(temporary.name).resolve()
        try:
            for name, content in (artifacts or {}).items():
                relative = _Path(name)
                target = (root / relative).resolve()
                if relative.is_absolute() or not target.is_relative_to(root):
                    raise ValueError(f"Artifact path escapes workspace: {name!r}")
                if not isinstance(content, bytes):
                    raise TypeError(f"Artifact {name!r} must contain bytes")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
        except (OSError, ValueError, TypeError) as exc:
            raise HelperError(f"Cannot prepare isolated workspace: {exc}") from exc
        yield root
    finally:
        try:
            temporary.cleanup()
        except OSError as exc:
            raise HelperError("Cannot clean isolated workspace") from exc


def run_fresh_consumer(command_factory, artifacts, **options):
    """Return a new consumer process's ProcessResult using copied artifact bytes.

    command_factory receives the isolated workspace's absolute Path and returns
    an argv using explicit artifact paths. Only supplied artifacts are copied;
    no producer process or in-memory document is reused. The child still runs
    in the product cwd. Environment/stdin/timeout follow run_command options.
    This is process/workspace separation, not a filesystem security sandbox.
    Nonzero exits remain results; setup/transport failures raise HelperError and
    factory exceptions propagate. Temporary files are removed before returning.
    """
    with isolated_workspace(artifacts) as workspace:
        return run_command(command_factory(workspace), **options)
