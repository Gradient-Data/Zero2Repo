# feature: F00
"""Shared Rust-consumer transport; no application declarations or product oracles.

Use ``rust_project`` with caller-owned Rust sources, the public dependency name,
product directory and an absolute Cargo path. Cargo runs offline from the product
working directory. Default dependency features remain enabled. Optional product features are
requested explicitly by consumers that need them.

Build/check failures are observations: inspect their raw status and structured
Cargo diagnostics. They are never classified as expected product rejection here.
Transport, timeout, filesystem and parsing failures raise with their causes.
Runtime stdout has no assumed protocol; callers explicitly choose a JSON parser
only when their consumer actually emits JSON. Support files must be supplied by
explicit paths, never found by changing the child's working directory.
"""

import contextlib as _contextlib
import dataclasses as _dataclasses
import json as _json
import math as _math
import os as _os
from pathlib import Path as _Path
import signal as _signal
import subprocess as _subprocess
import tempfile as _tempfile
import time as _time
from collections.abc import Mapping as _Mapping, Sequence as _Sequence
from typing import Any as _Any, Iterator as _Iterator


class HelperError(AssertionError):
    """A machinery failure, never a product answer; carries the original cause.

    Process exits are returned normally unless ``require_success`` is requested.
    Raised messages include captured output when a child has been started.
    """


@_dataclasses.dataclass(frozen=True)
class ProcessResult:
    """Captured command, raw exit status, UTF-8 streams and elapsed seconds.

    ``returncode`` follows subprocess conventions (negative means a signal).
    Nonzero exits are retained; launch, decoding and timeout failures raise.
    """

    command: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str
    elapsed: float

    def require_success(self) -> "ProcessResult":
        """Return this result on exit zero; otherwise raise with both streams.

        This checks process completion only and does not classify product errors.
        """
        if self.returncode != 0:
            raise HelperError(
                f"Command exited with status {self.returncode}: {self.command!r}"
                f"\nstdout:\n{self.stdout}\nstderr:\n{self.stderr}"
            )
        return self


def _positive_timeout(value: float) -> None:
    if not _math.isfinite(value) or value <= 0:
        raise ValueError("Timeout must be finite and positive")


def run_process(
    command: _Sequence[str | _os.PathLike[str]],
    *,
    product_dir: str | _os.PathLike[str],
    input_text: str | None = None,
    env: _Mapping[str, str | None] | None = None,
    timeout: float = 120.0,
) -> ProcessResult:
    """Run argv in product_dir and return raw status plus separate UTF-8 streams.

    Input is sent to stdin, which is then closed (None sends EOF). Environment
    entries override the inherited environment; None removes a key. No shell is
    used. Nonzero exits are returned. Invalid arguments, launch/encoding errors
    and deadlines raise; timed-out process groups are killed and reaped within
    an additional five-second cleanup bound. Output is never parsed or filtered.
    """
    _positive_timeout(timeout)
    argv = tuple(_os.fspath(part) for part in command)
    if not argv:
        raise ValueError("Command must not be empty")
    cwd = _Path(product_dir).resolve(strict=True)
    child_env = _os.environ.copy()
    for key, value in (env or {}).items():
        if value is None:
            child_env.pop(key, None)
        else:
            child_env[key] = value
    payload = None if input_text is None else input_text.encode("utf-8")
    started = _time.monotonic()
    try:
        child = _subprocess.Popen(
            argv, cwd=cwd, env=child_env,
            stdin=_subprocess.PIPE, stdout=_subprocess.PIPE,
            stderr=_subprocess.PIPE, start_new_session=True,
        )
    except (OSError, ValueError) as exc:
        raise HelperError(f"Cannot start {argv!r} in {str(cwd)!r}") from exc
    try:
        out, err = child.communicate(payload, timeout=timeout)
    except BaseException as exc:
        # The new session isolates only this invocation and its descendants.
        try:
            _os.killpg(child.pid, _signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            out, err = child.communicate(timeout=5.0)
        except _subprocess.TimeoutExpired as cleanup_exc:
            for stream in (child.stdin, child.stdout, child.stderr):
                if stream is not None:
                    stream.close()
            raise HelperError(
                f"Process cleanup exceeded five seconds: {argv!r}; "
                f"original failure: {exc!r}; "
                f"stdout: {cleanup_exc.output!r}; stderr: {cleanup_exc.stderr!r}"
            ) from exc
        if isinstance(exc, _subprocess.TimeoutExpired):
            raise HelperError(
                f"Command exceeded {timeout} seconds: {argv!r}"
                f"\nstdout:\n{out!r}\nstderr:\n{err!r}"
            ) from exc
        raise
    try:
        stdout, stderr = out.decode("utf-8"), err.decode("utf-8")
    except UnicodeError as exc:
        raise HelperError(
            f"Command output is not UTF-8: {argv!r}; "
            f"status={child.returncode}; stdout={out!r}; stderr={err!r}"
        ) from exc
    return ProcessResult(argv, child.returncode, stdout, stderr,
                         _time.monotonic() - started)


def _reject_constant(value: str) -> _Any:
    raise ValueError(f"Non-JSON numeric constant: {value}")


def parse_json(text: str) -> _Any:
    """Return one decoded JSON value; malformed input raises with its cause.

    No fields, labels, numeric values or process statuses are interpreted.
    Nonstandard NaN and infinity tokens are rejected rather than normalized.
    """
    try:
        return _json.loads(text, parse_constant=_reject_constant)
    except (ValueError, RecursionError) as exc:
        raise HelperError(f"Cannot parse JSON document: {text!r}") from exc


def parse_json_lines(text: str) -> tuple[_Any, ...]:
    """Return decoded JSON values from a newline-delimited JSON stream.

    Empty output returns an empty tuple. Every present line must be valid JSON;
    blank lines and non-JSON text raise. A final newline is accepted. No exit
    status or semantic meaning is inferred from the decoded records.
    """
    return tuple(parse_json(line) for line in text.splitlines())


@_dataclasses.dataclass(frozen=True)
class CargoResult:
    """A raw process result and parsed Cargo JSON records in emission order.

    Compiler rejection remains a nonzero process status, not a helper exception.
    Transport or malformed JSON raises before this object is returned. No record
    is classified as an expected rejection or as proof of a product capability.
    """

    process: ProcessResult
    messages: tuple[dict[str, _Any], ...]

    @property
    def diagnostics(self) -> tuple[dict[str, _Any], ...]:
        """Return Cargo compiler-message payloads without filtering severity.

        The process exit status remains available on process; missing diagnostic
        payloads raise rather than supplying a fabricated diagnostic.
        """
        try:
            return tuple(message["message"] for message in self.messages
                         if message["reason"] == "compiler-message")
        except KeyError as exc:
            raise HelperError("Malformed Cargo compiler-message record") from exc

    def executable(self, target_name: str) -> _Path:
        """Return the unique executable artifact for an explicit Cargo target.

        A failed build, absent/ambiguous artifact, malformed record or absent file
        raises. The path is read from Cargo's executable field, never guessed
        from target-directory layout. This does not execute the artifact.
        """
        self.process.require_success()
        try:
            paths = {
                _Path(record["executable"])
                for record in self.messages
                if record["reason"] == "compiler-artifact"
                and record["target"]["name"] == target_name
                and record["executable"] is not None
            }
        except (KeyError, TypeError) as exc:
            raise HelperError("Malformed Cargo artifact record") from exc
        if len(paths) != 1:
            raise HelperError(
                f"Expected one executable for {target_name!r}, received {paths!r}"
            )
        path = paths.pop()
        if not path.is_absolute() or not path.is_file():
            raise HelperError(f"Cargo executable is not an existing absolute file: {path}")
        return path

    def errors_in_source(
        self, source: str | _os.PathLike[str], *,
        source_root: str | _os.PathLike[str],
    ) -> tuple[dict[str, _Any], ...]:
        """Locate primary errors directly or through their macro call sites.

        This attributes diagnostics, without deciding whether the consumer is
        valid or whether a compiler rejection is expected.
        """
        target = _Path(source).resolve()
        root = _Path(source_root)

        def locates(span: dict[str, _Any]) -> bool:
            while span:
                if (root / span["file_name"]).resolve() == target:
                    return True
                expansion = span.get("expansion")
                span = expansion["span"] if expansion else None
            return False

        return tuple(
            diagnostic for diagnostic in self.diagnostics
            if diagnostic["level"] == "error"
            and any(span["is_primary"] and locates(span)
                    for span in diagnostic["spans"])
        )


def _toml(value: _Any) -> str:
    if isinstance(value, str):
        return _json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_toml(item) for item in value) + "]"
    if isinstance(value, _Mapping):
        return "{ " + ", ".join(
            f"{_toml(key)} = {_toml(item)}" for key, item in value.items()
        ) + " }"
    raise TypeError(f"Unsupported Cargo dependency value: {value!r}")


@_dataclasses.dataclass(frozen=True)
class CargoProject:
    """Paths and environment for a temporary consumer of a public Rust crate.

    Created by rust_project; valid only inside that context. Methods return raw
    product statuses and parsed Cargo records; machinery failures raise. Files
    and artifacts live outside the product, while all children run inside it.
    """

    root: _Path
    product_dir: _Path
    cargo: _Path
    env: _Mapping[str, str | None]

    def _cargo(self, action: str, args: _Sequence[str], timeout: float) -> CargoResult:
        result = run_process(
            [str(self.cargo), action, "--offline", "--manifest-path",
             str(self.root / "Cargo.toml"), "--target-dir", str(self.root / "target"),
             "--message-format=json", *args],
            product_dir=self.product_dir, env=self.env, timeout=timeout,
        )
        records = parse_json_lines(result.stdout)
        if any(not isinstance(record, dict) or "reason" not in record
               for record in records):
            raise HelperError(f"Malformed Cargo JSON records: {records!r}")
        return CargoResult(result, records)

    def check(self, *, args: _Sequence[str] = (), timeout: float = 300.0) -> CargoResult:
        """Return cargo check status and JSON records; nonzero exits are retained.

        Transport, timeout and JSON failures raise; no rejection is classified.
        """
        return self._cargo("check", args, timeout)

    def build(self, *, args: _Sequence[str] = (), timeout: float = 300.0) -> CargoResult:
        """Return cargo build status and JSON records, retaining nonzero exits.

        Transport, timeout and JSON failures raise. Read executable paths from
        the returned artifact records before running a consumer.
        """
        return self._cargo("build", args, timeout)

    def build_tests(self, *, args: _Sequence[str] = (), timeout: float = 300.0) -> CargoResult:
        """Compile client tests with cargo test --no-run and return CargoResult.

        Nonzero compiler exits are retained; machinery failures raise. Execute
        a named artifact separately to bound its runtime independently.
        """
        return self._cargo("test", ("--no-run", *args), timeout)

    def run(
        self, executable: str | _os.PathLike[str], *,
        args: _Sequence[str] = (), input_text: str | None = None,
        env: _Mapping[str, str | None] | None = None, timeout: float = 120.0,
    ) -> ProcessResult:
        """Run an explicit absolute consumer executable and return its raw result.

        Per-call environment overrides project environment. Nonzero runtime
        exits are retained; launch, timeout and decoding failures raise. Stdout
        and stderr remain separate and are not assigned an implicit protocol.
        """
        path = _Path(executable)
        if not path.is_absolute():
            raise ValueError("Consumer executable must be an absolute path")
        return run_process(
            [str(path), *args], product_dir=self.product_dir,
            input_text=input_text, env={**self.env, **(env or {})}, timeout=timeout,
        )


@_contextlib.contextmanager
def rust_project(
    *, product_dir: str | _os.PathLike[str], product_name: str,
    cargo: str | _os.PathLike[str], sources: _Mapping[str, str],
    product_features: _Sequence[str] = (),
    dependencies: _Mapping[str, _Any] | None = None,
    package_name: str = "suite_client", edition: str = "2024",
    env: _Mapping[str, str | None] | None = None,
) -> _Iterator[CargoProject]:
    """Yield a temporary CargoProject containing exactly caller-supplied sources.

    product_name is the public dependency name; its path is product_dir. Default
    crate features plus product_features are enabled. Additional dependency
    values are Cargo version strings or inline-table mappings (e.g. features,
    version, path); relative dependency paths resolve from the temporary project,
    so use absolute paths for support crates. Sources use relative file paths.
    A standalone workspace prevents membership in the product workspace.

    Cargo must be an explicit absolute executable path. All children retain the
    product directory as cwd. No product source or manifest is edited. This
    context returns no exit status; operations expose statuses on their results.
    Invalid setup/filesystem failures raise and temporary files are cleaned on
    exit, including exceptional exit. No dependencies are installed or fetched.
    """
    product = _Path(product_dir).resolve(strict=True)
    cargo_path = _Path(cargo)
    # Keep the supplied absolute path: resolving a rustup proxy symlink changes
    # its argv[0] and can change which tool rustup dispatches.
    if not cargo_path.is_absolute() or not cargo_path.is_file():
        raise ValueError("Cargo must name an existing absolute executable path")
    if not product.is_dir():
        raise ValueError("Product directory must be a directory")
    deps = dict(dependencies or {})
    if product_name in deps:
        raise ValueError("Additional dependencies must not replace the product dependency")
    deps[product_name] = {
        "path": str(product), "default-features": True,
        "features": list(product_features),
    }
    manifest = (
        "[package]\n"
        f"name = {_toml(package_name)}\nversion = \"0.0.0\"\n"
        f"edition = {_toml(edition)}\n\n[workspace]\n\n[dependencies]\n"
        + "".join(f"{_toml(name)} = {_toml(spec)}\n" for name, spec in deps.items())
    )
    with _tempfile.TemporaryDirectory(prefix="rust-consumer-") as temporary:
        root = _Path(temporary)
        (root / "Cargo.toml").write_text(manifest, encoding="utf-8")
        for relative, contents in sources.items():
            name = _Path(relative)
            if name.is_absolute() or ".." in name.parts or not name.parts:
                raise ValueError(f"Source path must stay inside the consumer: {relative!r}")
            if name == _Path("Cargo.toml"):
                raise ValueError("Sources must not replace the generated Cargo manifest")
            destination = root / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(contents, encoding="utf-8")
        yield CargoProject(root, product, cargo_path, dict(env or {}))


def rust_cfg_env(*arguments: str) -> dict[str, str]:
    """Append rustc arguments, preserving Cargo's active inherited flag form."""
    import shlex
    encoded = _os.environ.get("CARGO_ENCODED_RUSTFLAGS")
    flags = (shlex.split(_os.environ.get("RUSTFLAGS", "")) if encoded is None
             else encoded.split("\x1f") if encoded else [])
    return {"CARGO_ENCODED_RUSTFLAGS": "\x1f".join([*flags, *arguments])}
