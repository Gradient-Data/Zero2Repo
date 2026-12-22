# feature: F00
"""Shared driving machinery, without feature expectations.

C probes define int probe_main(int argc, char **argv) and emit one JSON value.
Injected support uses only nex2.h: helper_json_string(text),
helper_json_bytes(pointer, length), and helper_capture_status(return_code).
The latter emits {"return_code": int, "error": null|{"klass": int,
"message": string|null}}. Call it immediately after the public API operation.
Binary values use {"hex": string, "length": integer}; use binary_value to read
these losslessly. Collect callbacks/iterators before releasing their owners.
Product API failures stay in JSON; crashes and machinery failures raise.
All children keep the product directory as cwd; support paths are explicit.
"""

import contextlib as _contextlib
import dataclasses as _dataclasses
import json as _json
import math as _math
import os as _os
from pathlib import Path as _Path
import shlex as _shlex
import signal as _signal
import socket as _socket
import subprocess as _subprocess
import tempfile as _tempfile


class HelperError(RuntimeError):
    """Represent machinery/setup failure; no product answer or exit status is returned."""


def _path(path):
    return _Path(path).resolve(strict=True)


def _timeout(seconds):
    if not isinstance(seconds, (int, float)) or not _math.isfinite(seconds) or seconds <= 0:
        raise HelperError("timeout must be finite and positive")
    return seconds


def run_command(command, *, product_dir=None, env=None, input=None,
                timeout=30, check=False):
    """Return CompletedProcess with byte stdout/stderr and exact returncode.

    command is argv, not shell text. cwd defaults to the current product
    directory. env overlays inherited variables; None removes a variable.
    input is bytes or UTF-8 text; absent input closes stdin. check=True raises
    HelperError on nonzero status. Launch errors, signals and timeouts always
    raise, with captured diagnostics. Timeout kills this child's process group
    and bounds final pipe draining; no product status is inferred from output.
    """
    if isinstance(command, (str, bytes)) or not command:
        raise HelperError("command must be a nonempty argv sequence")
    argv = [_os.fspath(arg) for arg in command]
    child_env = _os.environ.copy()
    for key, value in (env or {}).items():
        if value is None:
            child_env.pop(key, None)
        else:
            child_env[key] = _os.fspath(value)
    if isinstance(input, str):
        input = input.encode("utf-8")
    _timeout(timeout)
    try:
        cwd = _path(product_dir if product_dir is not None else _Path.cwd())
        proc = _subprocess.Popen(argv, cwd=cwd, env=child_env,
                                 stdin=_subprocess.PIPE, stdout=_subprocess.PIPE,
                                 stderr=_subprocess.PIPE, start_new_session=True)
        try:
            stdout, stderr = proc.communicate(input, timeout=timeout)
        except BaseException as exc:
            # Avoid Popen's context manager: its exit wait has no deadline.
            try:
                _os.killpg(proc.pid, _signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                stdout, stderr = proc.communicate(timeout=5)
            except _subprocess.TimeoutExpired as drain_exc:
                for stream in (proc.stdin, proc.stdout, proc.stderr):
                    if stream is not None:
                        stream.close()
                try:
                    proc.wait(timeout=5)
                except _subprocess.TimeoutExpired as cleanup_exc:
                    raise HelperError(f"child cleanup exceeded deadline: {argv!r}") from cleanup_exc
                raise HelperError(f"pipe drain exceeded deadline: {argv!r}; "
                                  f"stdout={drain_exc.output!r}; stderr={drain_exc.stderr!r}") from exc
            if isinstance(exc, _subprocess.TimeoutExpired):
                raise HelperError(f"timeout running {argv!r}; stdout={stdout!r}; stderr={stderr!r}") from exc
            raise
        finally:
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None:
                    stream.close()
        result = _subprocess.CompletedProcess(argv, proc.returncode, stdout, stderr)
    except OSError as exc:
        raise HelperError(f"cannot execute {argv!r}: {exc}") from exc
    if result.returncode < 0 or (check and result.returncode != 0):
        raise HelperError(f"command {argv!r} exited {result.returncode}; "
                          f"stdout={result.stdout!r}; stderr={result.stderr!r}")
    return result


@_dataclasses.dataclass(frozen=True)
class SDK:
    """Installed paths/tools/environment, returned only after successful installation.

    This value carries no exit status. build_sdk raises for failed preparation.
    env selects this SDK's pkg-config metadata and runtime libraries.
    """
    product_dir: _Path
    prefix: _Path
    work_dir: _Path
    compiler: tuple
    pkg_config: tuple
    env: dict


def build_sdk(product_dir, work_dir, *, cmake="cmake", compiler=("cc",),
              pkg_config=("pkg-config",), jobs=2, timeout=600, env=None):
    """Configure/build/install into fresh work_dir and return SDK.

    Uses public CMake installation with fixed lib directory, shared libraries,
    threads and HTTP. Source is untouched. work_dir must not exist and caller
    owns cleanup. Tool commands and source location are parameters. Failed
    preparation raises HelperError with process diagnostics; no fallback SDK.
    """
    if jobs < 1 or isinstance(compiler, str) or isinstance(pkg_config, str):
        raise HelperError("positive jobs and tool argv sequences required")
    if not compiler or not pkg_config:
        raise HelperError("compiler and pkg_config must be nonempty")
    product = _path(product_dir)
    work = _Path(work_dir).absolute()
    try:
        work.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        raise HelperError(f"cannot create SDK workspace {work}: {exc}") from exc
    build, prefix = work / "build", work / "prefix"
    options = ["-DBUILD_TESTS=OFF", "-DBUILD_CLI=OFF", "-DBUILD_EXAMPLES=OFF",
               "-DBUILD_SHARED_LIBS=ON", "-DUSE_THREADS=ON", "-DUSE_HTTP=ON",
               "-DCMAKE_BUILD_TYPE=Debug", "-DCMAKE_INSTALL_LIBDIR=lib",
               f"-DCMAKE_INSTALL_PREFIX={prefix}", f"-DCMAKE_C_COMPILER={compiler[0]}"]
    if len(compiler) > 1:
        options.append("-DCMAKE_C_COMPILER_ARG1=" + _shlex.join(compiler[1:]))
    for args in ([cmake, "-S", str(product), "-B", str(build), *options],
                 [cmake, "--build", str(build), "--parallel", str(jobs)],
                 [cmake, "--install", str(build)]):
        run_command(args, product_dir=product, env=env, timeout=timeout, check=True)
    sdk_env = dict(env or {})
    inherited_pc = sdk_env.get("PKG_CONFIG_PATH", _os.environ.get("PKG_CONFIG_PATH", ""))
    sdk_env["PKG_CONFIG_PATH"] = str(prefix / "lib/pkgconfig") + (
        _os.pathsep + inherited_pc if inherited_pc else "")
    # Select this libnex2 first while retaining the image's dependency metadata.
    # PKG_CONFIG_LIBDIR replaces the system defaults instead of extending them.
    sdk_env["PKG_CONFIG_LIBDIR"] = None
    inherited = sdk_env.get("LD_LIBRARY_PATH", _os.environ.get("LD_LIBRARY_PATH", ""))
    sdk_env["LD_LIBRARY_PATH"] = str(prefix / "lib") + (":" + inherited if inherited else "")
    for path in (prefix / "include/nex2.h", prefix / "lib/pkgconfig/libnex2.pc"):
        if not path.is_file():
            raise HelperError(f"missing installed public SDK file {path}")
    return SDK(product, prefix, work, tuple(compiler), tuple(pkg_config), sdk_env)


_C_SUPPORT = r"""
#include <nex2.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static void helper_json_string(const char *s) {
    const unsigned char *p = (const unsigned char *)s;
    if (!s) { fputs("null", stdout); return; }
    putchar('"');
    for (; *p; ++p) {
        if (*p == '"' || *p == '\\') { putchar('\\'); putchar(*p); }
        else if (*p < 32) printf("\\u%04x", (unsigned)*p);
        else putchar(*p);
    }
    putchar('"');
}
static void helper_json_bytes(const void *data, size_t size) {
    const unsigned char *p = (const unsigned char *)data;
    size_t i;
    if (!data && size) { fputs("invalid binary pointer\n", stderr); exit(121); }
    fputs("{\"hex\":\"", stdout);
    for (i = 0; i < size; ++i) printf("%02x", (unsigned)p[i]);
    printf("\",\"length\":%lu}", (unsigned long)size);
}
static void helper_capture_status(int rc) {
    const git_error *e = rc < 0 ? git_error_last() : NULL;
    int klass = e ? e->klass : 0;
    char *message = NULL;
    if (e && e->message) {
        size_t n = strlen(e->message) + 1;
        message = (char *)malloc(n);
        if (!message) { fputs("error capture allocation failed\n", stderr); exit(122); }
        memcpy(message, e->message, n);
    }
    printf("{\"return_code\":%d,\"error\":", rc);
    if (e) {
        printf("{\"klass\":%d,\"message\":", klass);
        helper_json_string(message); putchar('}');
    } else fputs("null", stdout);
    putchar('}'); free(message);
}
int probe_main(int argc, char **argv);
int main(int argc, char **argv) {
    int result, initialized = git_libnex2_init();
    if (initialized < 0) { fputs("library initialization failed\n", stderr); return 123; }
    result = probe_main(argc, argv);
    git_libnex2_shutdown();
    return result;
}
"""


@_dataclasses.dataclass(frozen=True)
class ProbeResult:
    """JSON data, raw byte stdout/stderr, and zero process returncode.

    Native statuses remain in data. run_probe raises on process/parse failure
    instead of constructing this value.
    """
    data: object
    stdout: bytes
    stderr: bytes
    returncode: int


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field: {key}")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError(f"non-JSON numeric constant: {value}")


def run_probe(sdk, source, args=(), *, input=None, env=None, timeout=30,
              compile_timeout=120, cflags=(), ldflags=()):
    """Compile public-API C source, execute it, and return ProbeResult.

    Source defines probe_main and emits exactly one UTF-8 JSON document.
    Callback/iterator work runs inside the bounded child. API codes stay in
    JSON; compiler errors, nonzero process exit, signals, timeout, duplicate
    fields and malformed JSON raise HelperError with raw diagnostics. Temporary
    compilation files are removed on success and failure. Scenario env overlays
    SDK env for execution; compilation always uses the selected SDK.
    """
    probe_env = dict(sdk.env)
    probe_env.update(env or {})
    flags = run_command([*sdk.pkg_config, "--cflags", "--libs", "libnex2"],
                        product_dir=sdk.product_dir, env=sdk.env,
                        timeout=compile_timeout, check=True)
    with _tempfile.TemporaryDirectory(prefix="probe-", dir=sdk.work_dir) as tmp:
        path = _Path(tmp)
        c_file, binary = path / "probe.c", path / "probe"
        c_file.write_text(_C_SUPPORT + "\n" + source, encoding="utf-8")
        run_command([*sdk.compiler, "-std=c99", *cflags, str(c_file), "-o", str(binary),
                     *_shlex.split(flags.stdout.decode("utf-8")),
                     f"-Wl,-rpath,{sdk.prefix / 'lib'}", *ldflags],
                    product_dir=sdk.product_dir, env=sdk.env,
                    timeout=compile_timeout, check=True)
        result = run_command([str(binary), *args], product_dir=sdk.product_dir,
                             env=probe_env, input=input, timeout=timeout, check=True)
    try:
        data = _json.loads(result.stdout.decode("utf-8"),
                           object_pairs_hook=_unique_object,
                           parse_constant=_invalid_constant)
    except (UnicodeError, ValueError) as exc:
        raise HelperError(f"malformed probe JSON: {exc}; stdout={result.stdout!r}; "
                          f"stderr={result.stderr!r}") from exc
    return ProbeResult(data, result.stdout, result.stderr, result.returncode)


def capture_call(record):
    """Return a structurally checked native-status JSON record unchanged.

    Pass the value emitted by helper_capture_status immediately after a public
    API call. Negative codes and nullable errors stay explicit; no code becomes
    absence or success. Malformed records raise HelperError. Collect associated
    callback/iterator values in the enclosing probe JSON within native lifetime;
    ProbeResult retains both raw streams.
    """
    if not isinstance(record, dict) or type(record.get("return_code")) is not int or "error" not in record:
        raise HelperError("expected explicit return_code and error fields")
    error = record["error"]
    if error is not None and (not isinstance(error, dict) or
                             type(error.get("klass")) is not int or "message" not in error or
                             not isinstance(error["message"], (str, type(None)))):
        raise HelperError("malformed published error fields")
    return record


def binary_value(record):
    """Return exact bytes from a {hex, length} JSON value, including NULs.

    Malformed encoding/length raises HelperError. No process status is read.
    """
    try:
        if not isinstance(record, dict) or type(record["length"]) is not int:
            raise ValueError("missing binary length")
        text = record["hex"]
        if not isinstance(text, str) or len(text) != 2 * record["length"]:
            raise ValueError("binary length mismatch")
        value = bytes.fromhex(text)
        if len(value) != record["length"]:
            raise ValueError("binary length mismatch")
        return value
    except (KeyError, TypeError, ValueError) as exc:
        raise HelperError(f"malformed binary record: {record!r}") from exc


@_contextlib.contextmanager
def sandbox(*, parent=None):
    """Yield a fresh absolute scenario root, deleting it even on exceptions.

    Does not chdir; setup/cleanup errors propagate. There is no exit status.
    """
    with _tempfile.TemporaryDirectory(prefix="scenario-", dir=parent) as tmp:
        yield _Path(tmp).resolve()


def isolated_environment(root, *, overrides=None):
    """Return Git-isolating environment overlays with deterministic metadata.

    Creates home/XDG/template directories beneath root. Removes inherited GIT_*
    variables except caller overrides. Filesystem errors propagate. No command
    runs, and no exit status is represented. Usable by fixtures and C probes.
    """
    root = _Path(root).resolve()
    for name in ("home", "xdg", "templates"):
        (root / name).mkdir(parents=True, exist_ok=True)
    env = {key: None for key in _os.environ if key.startswith("GIT_")}
    env.update(HOME=str(root / "home"), XDG_CONFIG_HOME=str(root / "xdg"),
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_SYSTEM=_os.devnull,
               GIT_CONFIG_GLOBAL=_os.devnull, GIT_ATTR_NOSYSTEM="1",
               GIT_TEMPLATE_DIR=str(root / "templates"), GIT_TERMINAL_PROMPT="0",
               GIT_AUTHOR_NAME="Fixture Author", GIT_AUTHOR_EMAIL="author@example.invalid",
               GIT_COMMITTER_NAME="Fixture Committer", GIT_COMMITTER_EMAIL="committer@example.invalid",
               GIT_AUTHOR_DATE="1700000000 +0000", GIT_COMMITTER_DATE="1700000000 +0000",
               LC_ALL="C", TZ="UTC")
    env.update(overrides or {})
    return env


@_dataclasses.dataclass
class FixtureManifest:
    """Caller-authored content/graph facts, independent of contestant observations.

    files maps scenario paths to bytes; parents maps fixture commit names to
    ordered parent names. Caller owns updates. No commands, statuses or errors
    are interpreted, and no graph/content expectation is generated here.
    """
    files: dict = _dataclasses.field(default_factory=dict)
    parents: dict = _dataclasses.field(default_factory=dict)


def git_fixture(git, args, *, root, repository=None, product_dir=None,
                input=None, timeout=30, check=True, env=None):
    """Run pinned Git 2.43.0 for fixtures; return byte CompletedProcess.

    git selects the executable. Configuration/metadata are isolated under root;
    repository is an absolute -C argument, while child cwd stays product_dir.
    Wrong version, launch errors, signals and timeouts raise HelperError.
    Nonzero status raises unless check=False. Maintain independent manifests
    from fixture inputs; never replace a contestant operation with Git.
    """
    isolated = isolated_environment(root, overrides=env)
    version = run_command([git, "--version"], product_dir=product_dir,
                          env=isolated, timeout=timeout, check=True)
    if version.stdout.strip() != b"git version 2.43.0":
        raise HelperError(f"fixture Git must be 2.43.0, got {version.stdout!r}")
    command = [git]
    if repository is not None:
        command.extend(["-C", str(_path(repository))])
    return run_command([*command, *args], product_dir=product_dir, env=isolated,
                       input=input, timeout=timeout, check=check)


def git_oracle(git, args, **kwargs):
    """Return independent Git observation; status/errors match git_fixture.

    Use documented machine-output flags with the matching parser below, or
    exact raw stdout. This function never invokes the contestant library.
    """
    return git_fixture(git, args, **kwargs)


def parse_nul_records(data):
    """Return raw byte records from NUL-terminated machine output.

    Empty input returns []; empty records are retained. Non-bytes or missing
    terminator raises HelperError. No process exit status is interpreted.
    """
    if not isinstance(data, bytes) or (data and not data.endswith(b"\0")):
        raise HelperError("expected NUL-terminated byte records")
    return data[:-1].split(b"\0") if data else []


def parse_batch_objects(data):
    """Return (oid, kind, raw_bytes) tuples from Git cat-file --batch output.

    Uses documented header byte counts, preserving arbitrary body delimiters.
    Missing-object reports and malformed/truncated output raise HelperError,
    never an absence value. No process status is interpreted.
    """
    if not isinstance(data, bytes):
        raise HelperError("batch object output must be bytes")
    records, offset = [], 0
    while offset < len(data):
        end = data.find(b"\n", offset)
        if end < 0:
            raise HelperError("unterminated batch object header")
        fields = data[offset:end].split(b" ")
        if len(fields) != 3 or not fields[2].isdigit():
            raise HelperError(f"unexpected batch object header {data[offset:end]!r}")
        size = int(fields[2])
        start, stop = end + 1, end + 1 + size
        if stop >= len(data) or data[stop:stop + 1] != b"\n":
            raise HelperError("truncated batch object body")
        try:
            records.append((fields[0].decode("ascii"), fields[1].decode("ascii"), data[start:stop]))
        except UnicodeError as exc:
            raise HelperError("non-ASCII batch object header") from exc
        offset = stop + 1
    return records


def environment_checks(root, *, nested_filesystem=None, product_dir=None, timeout=10):
    """Return measured prerequisite paths/devices; unavailable setup raises.

    Requires non-root, effective permission denial, symlink/executable support,
    same-filesystem scenario directories and loopback connect/accept. The
    optional nested_filesystem argument is retained for caller compatibility;
    when supplied it must be a writable descendant on the same filesystem.
    No mount or external service is needed. Socket/process waits are bounded;
    child cwd remains product_dir. HelperError or OS errors signal setup
    failure; no product exit status or behavioral answer is returned.
    """
    _timeout(timeout)
    if _os.geteuid() == 0:
        raise HelperError("environment checks require an unprivileged runner")
    root = _path(root)
    nested = _path(nested_filesystem) if nested_filesystem is not None else root
    if nested != root and root not in nested.parents:
        raise HelperError("scenario directory must be beneath root")
    if nested.stat().st_dev != root.stat().st_dev:
        raise HelperError("discovery scenarios require one filesystem")
    with _tempfile.TemporaryDirectory(dir=root, prefix="prerequisites-") as tmp:
        base = _Path(tmp)
        denied = base / "denied"
        denied.mkdir()
        denied.chmod(0o500)
        try:
            try:
                with (denied / "file").open("wb"):
                    pass
            except PermissionError:
                pass
            else:
                raise HelperError("unwritable directory did not deny creation")
        finally:
            denied.chmod(0o700)
        executable = base / "executable"
        executable.write_bytes(b"#!/bin/sh\nexit 0\n")
        executable.chmod(0o700)
        link = base / "link"
        link.symlink_to(executable.name)
        if not link.is_symlink() or link.read_bytes() != executable.read_bytes():
            raise HelperError("symlink prerequisite unavailable")
        run_command([str(link)], product_dir=product_dir, timeout=timeout, check=True)
    with _tempfile.TemporaryDirectory(dir=nested, prefix="discovery-check-") as tmp:
        if _Path(tmp).stat().st_dev != root.stat().st_dev:
            raise HelperError("scenario directories span filesystems")
    with _socket.socket() as listener:
        listener.settimeout(timeout)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        with _socket.create_connection(listener.getsockname(), timeout=timeout):
            peer, _ = listener.accept()
            peer.close()
    return {"root": root, "nested_filesystem": nested,
            "root_device": root.stat().st_dev, "nested_device": nested.stat().st_dev}
