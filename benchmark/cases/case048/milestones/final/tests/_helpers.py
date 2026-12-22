# feature: F00
"""Shared, product-independent process and filesystem helpers."""

import json
import os
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path


# The maximum case execution budget; individual operations have no speed promise.
PROBE_TIMEOUT_SECONDS = 6 * 60 * 60


def run_command(command, *, input=None, timeout, env=None):
    """Return a CompletedProcess with byte streams and the actual exit status.

    The child inherits the current working directory. A nonzero exit status is
    returned unchanged; startup failures and timeouts raise their original
    exceptions. The caller supplies a finite positive timeout in seconds.
    """
    if not 0 < timeout < float("inf"):
        raise ValueError("timeout must be finite and positive")
    return subprocess.run(
        command, input=input, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=timeout, env=env, check=False,
    )


def start_command(command, *, env=None):
    """Return a child process with piped byte streams and inherited cwd.

    Startup errors raise. The exit status is available from the returned
    process after it exits; callers must use bounded waits and clean it up.
    """
    return subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, env=env,
    )


def communicate(process, *, input=None, timeout):
    """Return stdout, stderr and exit status after a bounded child wait.

    Streams are bytes and nonzero status is returned unchanged. A timeout or
    communication failure raises; the caller remains responsible for cleanup.
    """
    if not 0 < timeout < float("inf"):
        raise ValueError("timeout must be finite and positive")
    stdout, stderr = process.communicate(input=input, timeout=timeout)
    return stdout, stderr, process.returncode


def stop_command(process, *, timeout):
    """Kill a running child and return its streams and actual exit status.

    Waiting is bounded by the finite positive timeout. Process and wait errors
    raise; an already exited child is collected without sending a signal.
    """
    if not 0 < timeout < float("inf"):
        raise ValueError("timeout must be finite and positive")
    if process.poll() is None:
        process.kill()
    stdout, stderr = process.communicate(timeout=timeout)
    return stdout, stderr, process.returncode


@contextmanager
def temporary_directory(*, parent=None):
    """Yield a temporary directory as a Path and remove it on exit.

    There is no process exit status. Creation and cleanup errors propagate.
    """
    with tempfile.TemporaryDirectory(dir=parent) as directory:
        yield Path(directory)


def read_json(path):
    """Return the parsed JSON value from a file; no exit status is involved.

    File, decoding and JSON parsing errors propagate unchanged.
    """
    with open(path, encoding="utf-8") as stream:
        return json.load(stream)


def allocated_bytes(path):
    """Return filesystem-allocated bytes for a directory and its contents.

    Each directory entry is counted without following symbolic links; there is
    no exit status. Filesystem errors propagate instead of producing a partial
    result.
    """
    def visit(entry):
        stat = entry.stat(follow_symlinks=False)
        total = stat.st_blocks * 512
        if entry.is_dir(follow_symlinks=False):
            with os.scandir(entry.path) as children:
                for child in children:
                    total += visit(child)
        return total

    path = os.fspath(path)
    stat = os.lstat(path)
    total = stat.st_blocks * 512
    if os.path.isdir(path) and not os.path.islink(path):
        with os.scandir(path) as entries:
            for entry in entries:
                total += visit(entry)
    return total


def completed_go_program(source, *, lifecycle=False):
    """Wrap a test-owned main; product early exits cannot forge completion."""
    import secrets
    token = "probe-completed-" + secrets.token_hex(24)
    assert source.count("func main()") == 1
    source = source.replace("func main()", "func probeMain()", 1)
    source = source.replace("PROBE_CHILD_COMPLETION", token)
    if lifecycle:
        # These modes intentionally exit without DB.Close, after their assertions.
        source = source.replace("NESTED_REFUSED", token + ":try-open-refused").replace("NESTED_SUCCESS", token + ":try-open")
        source = source.replace("os.Exit(0)", 'fmt.Println("' + token + ':"+os.Args[2]); os.Exit(0)')
        source = source.replace("os.Exit(3)", 'fmt.Println("' + token + ':try-open-refused"); os.Exit(3)')
        source += '\nfunc main() { probeMain(); fmt.Println("' + token + ':"+os.Args[2]) }\n'
    else:
        source += '\nfunc main() { probeMain(); fmt.Println("' + token + '") }\n'
    return source, token


def assert_probe_completed(result, token):
    diagnostics = result.stdout.decode(errors="replace") + result.stderr.decode(errors="replace")
    assert result.returncode == 0, diagnostics
    assert token.encode() in result.stdout.splitlines(), "probe did not complete\n" + diagnostics
