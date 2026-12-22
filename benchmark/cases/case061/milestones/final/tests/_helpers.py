# feature: F00
"""Shared, interface-neutral tools for driving a command-line product."""

import hashlib as _hashlib
import json as _json
import os as _os
import subprocess as _subprocess
import tomllib as _tomllib
from decimal import Decimal as _Decimal
from pathlib import Path as _Path


SYSTEM_TIMEZONE = "Asia/Kathmandu"


def run_command(command, *, cwd, input_text=None, env=None, timeout=30):
    """Return a completed process with text stdout, stderr and its raw exit status.

    The caller supplies the product working directory and any environment
    overrides. The machine timezone is set to a non-UTC zone so that configured
    and default (UTC) zones are observable rather than coinciding with the host.
    A nonzero exit is returned unchanged; launch, decoding and timeout errors
    propagate with their original details.
    """
    # Local Git fixtures and product Git reads must not inherit another checkout,
    # author identity, signing policy, hooks, or configuration from the host.
    environment = {key: value for key, value in _os.environ.items() if not key.startswith("GIT_")}
    environment.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
                        "GIT_TEMPLATE_DIR": ""})
    environment["TZ"] = SYSTEM_TIMEZONE
    if env is not None:
        environment.update(env)
    return _subprocess.run(
        command, cwd=cwd, input=input_text, env=environment, text=True,
        encoding="utf-8", stdout=_subprocess.PIPE, stderr=_subprocess.PIPE,
        timeout=timeout, check=False,
    )


def run_checked(command, *, cwd, input_text=None, env=None, timeout=30):
    """Return a completed process on exit zero; raise on any other exit or error.

    The raised process error retains the command, status, stdout and stderr.
    Launch, decoding and timeout errors also propagate.
    """
    result = run_command(command, cwd=cwd, input_text=input_text, env=env, timeout=timeout)
    result.check_returncode()
    return result


def write_text(path, content):
    """Write UTF-8 text to a path, creating parent directories, and return the path.

    Filesystem and encoding errors propagate; there is no process exit status.
    """
    path = _Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def read_text(path):
    """Return the complete UTF-8 text at a path; read and decoding errors propagate.

    This operation has no process exit status.
    """
    return _Path(path).read_text(encoding="utf-8")


def parse_json(text):
    """Return parsed JSON, preserving fractional numbers as exact decimals.

    Invalid JSON raises its parser error; there is no process exit status.
    """
    return _json.loads(text, parse_float=_Decimal)


def read_json(path):
    """Return parsed JSON from a UTF-8 file with exact fractional numbers.

    File, decoding and parser errors propagate; there is no process exit status.
    """
    data = parse_json(read_text(path))
    # reports.md declares these fields as decimal strings. Inspect the declared
    # carriers, accepting every finite decimal spelling and display precision.
    def decimal_fields(row, names):
        for name in names:
            if name in row:
                value = row[name]
                assert isinstance(value, str), (name, value)
                assert _Decimal(value).is_finite(), (name, value)

    def balances(report):
        for row in report.get("balances", []):
            decimal_fields(row, ("accountSum", "accountTreeSum"))
        for row in report.get("deltas", []):
            decimal_fields(row, ("delta",))

    balances(data)
    for group in data.get("groups", []):
        balances(group)
    for entry in data.get("transactions", []):
        decimal_fields(entry.get("txn", {}).get("location", {}), ("lat", "lon", "alt"))
        for posting in entry.get("postings", []):
            decimal_fields(posting, ("amount", "runningTotal", "rate"))
    return data


def read_toml(path):
    """Return parsed TOML from a file with fractional numbers as exact decimals.

    File and parser errors propagate; there is no process exit status.
    """
    with _Path(path).open("rb") as stream:
        return _tomllib.load(stream, parse_float=_Decimal)


def digest(algorithm, data):
    """Return the hexadecimal digest of bytes using the named standard algorithm.

    Unsupported algorithms and invalid input raise; there is no exit status.
    """
    return _hashlib.new(algorithm, data).hexdigest()


def git_init(git, repository, *, cwd, timeout=30):
    """Create a local Git repository and return the successful process result.

    The repository directory must already exist. Git errors, launch errors and
    timeouts raise; the child always runs in the supplied product directory.
    """
    return run_checked([git, "-C", str(_Path(repository).resolve()), "init"], cwd=cwd, timeout=timeout)


def git_commit(git, repository, message, *, cwd, name, email, env=None, timeout=30):
    """Stage the repository contents, commit them, and return the commit ID.

    The supplied identity is used for the commit. Git errors, launch errors,
    decoding errors and timeouts raise with their original process details.
    """
    base = [git, "-C", str(_Path(repository).resolve())]
    run_checked(base + ["add", "--all"], cwd=cwd, env=env, timeout=timeout)
    run_checked(base + ["-c", "user.name=" + name, "-c", "user.email=" + email,
                        "commit", "-m", message], cwd=cwd, env=env, timeout=timeout)
    return run_checked(base + ["rev-parse", "HEAD"], cwd=cwd, env=env, timeout=timeout).stdout.strip()
