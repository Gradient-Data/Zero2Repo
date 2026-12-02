# feature: F00
"""Shared transport and format readers; no product behavior is checked here.

Commands and result channels are supplied by callers, pending the published
interface contract. Native C/Rust probes and Web/Wasm runners use the same
command transport as the CLI. Probe JSON is a test-side wire format, not a
required product interface. All paths to support files must be explicit.

HTML, CSS and DOT readers require html5lib, tinycss2 and pydot respectively.
Missing dependencies raise their original import errors; nothing is installed.
"""

import contextlib as _contextlib
import dataclasses as _dataclasses
import errno as _errno
import fcntl as _fcntl
import json as _json
import math as _math
import os as _os
from pathlib import Path as _Path
import pty as _pty
import selectors as _selectors
import shutil as _shutil
import signal as _signal
import subprocess as _subprocess
import tempfile as _tempfile
import termios as _termios
import time as _time
import xml.etree.ElementTree as _ET

__all__ = [
    "HelperError", "CommandResult", "Workspace", "PtyStep",
    "isolated_workspace", "resolve_executable", "run_command", "run_pty",
    "write_file", "write_path_list", "parse_json", "read_json",
    "parse_xml", "parse_html", "parse_css", "parse_dot", "parse_sexpression",
]


class HelperError(AssertionError):
    """Machinery failure, never a product result.

    Raised for timeouts, incomplete interactions or unreadable format records.
    Original exceptions are chained; process failures include captured bytes.
    Ordinary product exit statuses remain in CommandResult instead.
    """


@_dataclasses.dataclass(frozen=True)
class CommandResult:
    """Return immutable command, cwd, raw streams, status and elapsed seconds.

    A nonzero returncode is a product result, including negative signal numbers.
    Transport errors raise instead of returning this object. PTY stdout is the
    terminal transcript (with terminal transformations); stderr stays separate.
    """

    argv: tuple[str, ...]
    cwd: _Path
    stdout: bytes
    stderr: bytes
    returncode: int
    elapsed: float

    def output(self, channel, *, encoding=None):
        """Return the explicitly named stdout/stderr as bytes or strict text.

        Does not interpret exit status. Unknown channels and decoding failures
        raise ValueError and UnicodeDecodeError respectively.
        """
        if channel not in ("stdout", "stderr"):
            raise ValueError("channel must be 'stdout' or 'stderr'")
        data = getattr(self, channel)
        return data if encoding is None else data.decode(encoding, errors="strict")


@_dataclasses.dataclass(frozen=True)
class Workspace:
    """Yield temporary root/project paths and an isolated environment mapping.

    No process is started and no status is implied. Filesystem errors propagate.
    Each context gets fresh home, configuration, cache, data and temporary dirs.
    """

    root: _Path
    project: _Path
    env: dict[str, str]


@_dataclasses.dataclass(frozen=True)
class PtyStep:
    """Describe an exact terminal byte prompt followed by bytes to send.

    Consumed by run_pty in order; it returns no result itself. Invalid values
    raise ValueError there; a missing prompt raises HelperError with the trace.
    Prompt wording is supplied by the caller, never inferred by this module.
    """

    wait_for: bytes
    send: bytes


@_contextlib.contextmanager
def isolated_workspace(*, parent=None, base_env=None, overrides=None):
    """Yield Workspace and remove it on exit, including exceptional exit.

    Inherit base_env (os.environ when omitted), replace user/XDG/tmp locations,
    then apply explicit overrides. No global cwd/environment is changed and no
    product exit is evaluated. Creation and cleanup errors propagate unchanged.
    Supply the same base environment and files for independent comparison arms.
    """
    with _tempfile.TemporaryDirectory(prefix="suite-", dir=parent) as directory:
        root = _Path(directory).resolve()
        env = dict(_os.environ if base_env is None else base_env)
        directories = {
            "HOME": "home", "XDG_CONFIG_HOME": "config",
            "XDG_CACHE_HOME": "cache", "XDG_DATA_HOME": "data",
            "XDG_STATE_HOME": "state", "XDG_RUNTIME_DIR": "runtime",
            "TMPDIR": "tmp",
        }
        for key, name in directories.items():
            path = root / name
            path.mkdir(mode=0o700)
            env[key] = str(path)
        env["XDG_CONFIG_DIRS"] = env["XDG_CONFIG_HOME"]
        env["XDG_DATA_DIRS"] = env["XDG_DATA_HOME"]
        env["TMP"] = env["TMPDIR"]
        env["TEMP"] = env["TMPDIR"]
        env.update({} if overrides is None else overrides)
        project = root / "project"
        project.mkdir()
        yield Workspace(root, project, env)


def resolve_executable(entry, *, product_dir, env):
    """Return an absolute executable path without starting it.

    Explicit relative paths resolve against product_dir; bare names resolve
    only through env's explicit PATH. No candidate layouts or alternate tools
    are tried. Missing/nonexecutable entries raise FileNotFoundError or
    PermissionError, not a product exit status. Package managers thus execute
    by absolute path as well.
    """
    name = _os.fspath(entry)
    if not name:
        raise ValueError("an executable entry is required")
    if _os.path.isabs(name) or _os.sep in name:
        path = _Path(name)
        if not path.is_absolute():
            path = _Path(product_dir).resolve(strict=True) / path
        path = path.resolve(strict=True)
    else:
        # Resolve relative PATH entries as the child would, against its cwd.
        root = _Path(product_dir).resolve(strict=True)
        search = _os.pathsep.join(
            str(root / part) if not _os.path.isabs(part) else part
            for part in env["PATH"].split(_os.pathsep)
        )
        found = _shutil.which(name, path=search)
        if found is None:
            raise FileNotFoundError(f"Executable not found on explicit PATH: {name}")
        path = _Path(found).resolve(strict=True)
    if not path.is_file() or not _os.access(path, _os.X_OK):
        raise PermissionError(f"Entry is not an executable file: {path}")
    return str(path)


def _prepare(entry, args, product_dir, env, timeout):
    if not _math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be finite and positive")
    cwd = _Path(product_dir).resolve(strict=True)
    if not cwd.is_dir():
        raise NotADirectoryError(cwd)
    executable = resolve_executable(entry, product_dir=cwd, env=env)
    return (executable, *(_os.fspath(arg) for arg in args)), cwd


def _kill_group(process):
    try:
        _os.killpg(process.pid, _signal.SIGKILL)
    except ProcessLookupError:
        pass  # The child group has already exited; there is nothing to kill.


def run_command(entry, args=(), *, product_dir, env, input=None,
                encoding="utf-8", timeout=60.0):
    """Return CommandResult for a CLI, compiled probe or language runtime.

    Keep the child cwd at product_dir. Input is bytes, strictly encoded text,
    or None (closed empty stdin). Capture both streams as bytes and preserve
    every exit status without checking it. Launch errors propagate; timeout
    raises HelperError with partial streams and kills this invocation's group.
    The single deadline covers execution; cleanup has a separate two-second
    bound. No shell, builds, dependency installation or entry guessing occurs.
    """
    argv, cwd = _prepare(entry, args, product_dir, env, timeout)
    if isinstance(input, str):
        input = input.encode(encoding, errors="strict")
    if input is not None and not isinstance(input, bytes):
        raise TypeError("input must be bytes, str or None")
    start = _time.monotonic()
    with _subprocess.Popen(
        argv, cwd=cwd, env=dict(env), stdin=_subprocess.PIPE,
        stdout=_subprocess.PIPE, stderr=_subprocess.PIPE, start_new_session=True,
    ) as process:
        try:
            stdout, stderr = process.communicate(input, timeout=timeout)
        except _subprocess.TimeoutExpired as error:
            _kill_group(process)
            try:
                stdout, stderr = process.communicate(timeout=2.0)
            except _subprocess.TimeoutExpired as cleanup_error:
                raise HelperError(
                    f"Process cleanup exceeded its bound: {argv!r}; "
                    f"stdout={cleanup_error.output!r}; stderr={cleanup_error.stderr!r}"
                ) from cleanup_error
            raise HelperError(
                f"Command exceeded {timeout}s: {argv!r}; "
                f"stdout={stdout!r}; stderr={stderr!r}"
            ) from error
        except BaseException:
            _kill_group(process)
            process.wait(timeout=2.0)
            raise
        return CommandResult(argv, cwd, stdout, stderr, process.returncode,
                             _time.monotonic() - start)


def _terminal_session():
    _os.setsid()
    _fcntl.ioctl(0, _termios.TIOCSCTTY, 0)


def run_pty(entry, args=(), *, steps, product_dir, env, timeout=60.0):
    """Return CommandResult after bounded, ordered Linux terminal interaction.

    Each PtyStep waits for literal stdout-terminal bytes then sends its reply.
    Terminal echo is disabled, stderr is captured separately, and all input,
    output and process-exit waits share one deadline. Nonzero exits are returned
    after all steps; early exit, missing prompts and timeouts raise HelperError
    with both streams. OS errors propagate; the created process group is killed
    and reaped on failure. Callers supply explicit EOF/control bytes if needed.
    """
    argv, cwd = _prepare(entry, args, product_dir, env, timeout)
    steps = tuple(steps)
    for step in steps:
        if (not isinstance(step, PtyStep) or not isinstance(step.wait_for, bytes)
                or not step.wait_for or not isinstance(step.send, bytes)):
            raise ValueError("steps require nonempty byte prompts and byte replies")
    master, slave = _pty.openpty()
    process = None
    output = bytearray()
    errors = bytearray()
    start = _time.monotonic()
    deadline = start + timeout
    index = 0
    consumed = 0
    pending = bytearray()
    try:
        settings = _termios.tcgetattr(slave)
        settings[3] &= ~_termios.ECHO
        _termios.tcsetattr(slave, _termios.TCSANOW, settings)
        process = _subprocess.Popen(
            argv, cwd=cwd, env=dict(env), stdin=slave, stdout=slave,
            stderr=_subprocess.PIPE, preexec_fn=_terminal_session,
        )
        _os.close(slave)
        slave = None
        _os.set_blocking(master, False)
        with _selectors.DefaultSelector() as selector:
            selector.register(master, _selectors.EVENT_READ, output)
            selector.register(process.stderr, _selectors.EVENT_READ, errors)
            terminal_open = True
            while selector.get_map():
                remaining = deadline - _time.monotonic()
                if remaining <= 0:
                    raise HelperError(f"Terminal deadline exceeded ({timeout}s)")
                for key, events in selector.select(timeout=remaining):
                    if events & _selectors.EVENT_WRITE:
                        written = _os.write(master, pending)
                        del pending[:written]
                        if not pending:
                            selector.modify(master, _selectors.EVENT_READ, output)
                    if events & _selectors.EVENT_READ:
                        try:
                            chunk = _os.read(key.fd, 65536)
                        except OSError as error:
                            if key.fd == master and error.errno == _errno.EIO:
                                chunk = b""  # Linux PTY end-of-stream indication.
                            else:
                                raise
                        if not chunk:
                            selector.unregister(key.fileobj)
                            if key.fd == master:
                                terminal_open = False
                        else:
                            key.data.extend(chunk)
                if index < len(steps) and not pending:
                    step = steps[index]
                    position = output.find(step.wait_for, consumed)
                    if position >= 0:
                        if not terminal_open:
                            raise HelperError("Terminal closed before reply could be sent")
                        consumed = position + len(step.wait_for)
                        pending.extend(step.send)
                        index += 1
                        if pending:
                            selector.modify(master, _selectors.EVENT_READ |
                                            _selectors.EVENT_WRITE, output)
                if not terminal_open and (index < len(steps) or pending):
                    raise HelperError("Terminal closed before interaction completed")
            remaining = deadline - _time.monotonic()
            if remaining <= 0:
                raise HelperError("Terminal deadline exceeded before process exit")
            process.wait(timeout=remaining)
        return CommandResult(argv, cwd, bytes(output), bytes(errors),
                             process.returncode, _time.monotonic() - start)
    except BaseException as error:
        if process is not None:
            _kill_group(process)
            process.wait(timeout=2.0)
        if isinstance(error, (HelperError, _subprocess.TimeoutExpired)):
            raise HelperError(
                f"{error}; command={argv!r}; stdout={bytes(output)!r}; "
                f"stderr={bytes(errors)!r}"
            ) from error
        raise
    finally:
        _os.close(master)
        if slave is not None:
            _os.close(slave)
        if process is not None:
            process.stderr.close()


def write_file(path, content, *, encoding="utf-8"):
    """Write exact bytes or strictly encoded text, creating parents; return Path.

    No newline conversion or product invocation occurs. Type, encoding and
    filesystem errors propagate; there is no exit status to interpret.
    """
    path = _Path(path)
    data = content.encode(encoding, errors="strict") if isinstance(content, str) else content
    if not isinstance(data, bytes):
        raise TypeError("content must be str or bytes")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def write_path_list(path, paths, *, encoding="utf-8"):
    """Return a file containing one caller-supplied path per line, in order.

    Reject embedded line breaks rather than change their meaning. Empty input
    writes an empty file. I/O/encoding errors propagate; no exit is evaluated.
    """
    names = [_os.fspath(item) for item in paths]
    if any(not isinstance(name, str) or not name or '\n' in name or '\r' in name
           for name in names):
        raise ValueError("path-list entries must be nonempty single-line strings")
    return write_file(path, ''.join(name + '\n' for name in names), encoding=encoding)


def parse_json(data):
    """Return one complete JSON value, without extracting surrounding prose.

    Decode errors, duplicate keys and non-JSON numeric constants raise; product
    exit status is independent and must be read from CommandResult by callers.
    """
    def pairs(items):
        value = {}
        for key, item in items:
            if key in value:
                raise ValueError(f"Duplicate JSON object key: {key!r}")
            value[key] = item
        return value

    def constant(value):
        raise ValueError(f"Invalid JSON numeric constant: {value}")

    return _json.loads(data, object_pairs_hook=pairs, parse_constant=constant)


def read_json(path):
    """Return the complete JSON value in an explicitly named file.

    Filesystem and parse errors propagate. Does not inspect a product status or
    guess a filename, record, field or channel.
    """
    return parse_json(_Path(path).read_bytes())


def parse_xml(data):
    """Return an ElementTree root for a complete XML document.

    Parse errors propagate with their original locations; no output cleanup or
    product exit checking is performed.
    """
    return _ET.fromstring(data)


def parse_html(data, *, fragment=True):
    """Return an html5lib etree fragment or complete document (fragment=False).

    Use HTML syntax rules, not XML or text matching. Missing dependencies and
    parser errors propagate; no product exit status is interpreted.
    """
    import html5lib

    parser = html5lib.HTMLParser(strict=True, tree=html5lib.getTreeBuilder("etree"))
    return parser.parseFragment(data) if fragment else parser.parse(data)


def parse_css(data, *, declarations=False):
    """Return tinycss2 stylesheet rules or an inline declaration list.

    Whitespace/comments are retained. Missing dependency, decoding and all
    nested CSS parse errors raise; no product exit status is interpreted.
    """
    import tinycss2

    if isinstance(data, bytes):
        data = data.decode("utf-8", errors="strict")
    nodes = (tinycss2.parse_declaration_list(data) if declarations
             else tinycss2.parse_stylesheet(data))
    pending = list(nodes)
    while pending:
        node = pending.pop()
        if node.type == "error":
            raise HelperError(f"CSS parse error at {node.source_line}:"
                              f"{node.source_column}: {node.message}")
        for attribute in ("content", "arguments", "prelude", "value"):
            children = getattr(node, attribute, None)
            if isinstance(children, (list, tuple)):
                pending.extend(children)
    return nodes


def parse_dot(data):
    """Return pydot's list of parsed DOT graphs, preserving graph attributes.

    Import, decoding and parser errors raise; a failed parse is never returned
    as an empty result. No graph identity or product exit status is inferred.
    """
    import pydot

    if isinstance(data, bytes):
        data = data.decode("utf-8", errors="strict")
    graphs = pydot.graph_from_dot_data(data)
    if not graphs:
        raise HelperError("DOT parser did not produce a graph")
    return graphs


def parse_sexpression(data):
    """Return one complete S-expression as nested tuples and string atoms.

    Parentheses encode lists; double-quoted atoms use JSON string escaping;
    bare atoms (including field labels) are preserved. Whitespace is ignored.
    Invalid/unbalanced/trailing syntax raises ValueError; decoding failures
    propagate. No tree shape, label or product exit status is checked.
    """
    if isinstance(data, bytes):
        data = data.decode("utf-8", errors="strict")
    decoder = _json.JSONDecoder()
    stack = []
    roots = []
    position = 0
    while position < len(data):
        char = data[position]
        if char.isspace():
            position += 1
            continue
        if char == '(':
            stack.append([])
            position += 1
            continue
        if char == ')':
            if not stack:
                raise ValueError(f"Unmatched closing parenthesis at {position}")
            value = tuple(stack.pop())
            position += 1
        elif char == '"':
            value, position = decoder.raw_decode(data, position)
        else:
            end = position
            while end < len(data) and not data[end].isspace() and data[end] not in '()"':
                end += 1
            value = data[position:end]
            position = end
        (stack[-1] if stack else roots).append(value)
    if stack or len(roots) != 1:
        raise ValueError("Expected exactly one complete S-expression")
    return roots[0]


def strip_sgr(text):
    """Remove SGR controls while preserving every source character."""
    import re
    return re.sub(r'(?:\x1b\[|\x9b)[0-9;:]*m', '', text)


def terminal_runs(text):
    """Read text runs with foreground and bold from standard SGR controls.

    Foregrounds are ('indexed', index), ('rgb', red, green, blue), or None
    for the terminal default. Color subparameters accept standard colons and
    the widespread legacy semicolon form. Unrelated SGR attributes do not
    alter these two observations.
    """
    import re
    foreground, bold, end = None, False, 0
    runs = []
    for match in re.finditer(r'(?:\x1b\[|\x9b)([0-9;:]*)m', text):
        if match.start() > end:
            runs.append((text[end:match.start()], foreground, bold))
        parameters = match.group(1).split(';')
        index = 0
        while index < len(parameters):
            parts = parameters[index].split(':')
            code = int(parts[0] or '0')
            if len(parts) > 1:
                if code in (38, 48, 58):
                    mode = int(parts[1] or '0')
                    color = None
                    if mode == 5 and len(parts) == 3:
                        color = ('indexed', int(parts[2]))
                    elif mode == 2 and len(parts) in (5, 6):
                        # A missing or zero color-space id denotes RGB.
                        if len(parts) == 5 or parts[2] in ('', '0'):
                            color = ('rgb', *(int(value) for value in parts[-3:]))
                    if code == 38 and color is not None:
                        foreground = color
                index += 1
                continue
            if code in (38, 48, 58) and index + 1 < len(parameters):
                mode = parameters[index + 1]
                count = 1 if mode == '5' else 3 if mode == '2' else 0
                if count and index + 2 + count <= len(parameters):
                    values = tuple(int(value) for value in parameters[index + 2:index + 2 + count])
                    if code == 38:
                        foreground = ('indexed' if count == 1 else 'rgb', *values)
                    index += 2 + count
                    continue
            if code == 0:
                foreground, bold = None, False
            elif code == 1:
                bold = True
            elif code == 22:
                bold = False
            elif 30 <= code <= 37:
                foreground = ('indexed', code - 30)
            elif 90 <= code <= 97:
                foreground = ('indexed', code - 90 + 8)
            elif code == 39:
                foreground = None
            index += 1
        end = match.end()
    if end < len(text):
        runs.append((text[end:], foreground, bold))
    return runs


def terminal_color_matches(foreground, ansi, rgb):
    """Compare a requested basic color with its equivalent RGB encodings."""
    if foreground in (('indexed', ansi), ('rgb', *rgb)):
        return True
    if foreground is None or foreground[0] != 'indexed':
        return False
    index = foreground[1]
    if 16 <= index < 232:
        value = index - 16
        levels = (0, 95, 135, 175, 215, 255)
        actual = (levels[value // 36], levels[value // 6 % 6], levels[value % 6])
    elif 232 <= index < 256:
        actual = (8 + 10 * (index - 232),) * 3
    elif 8 <= index < 16:
        actual = ((128, 128, 128), (255, 0, 0), (0, 255, 0), (255, 255, 0),
                  (0, 0, 255), (255, 0, 255), (0, 255, 255), (255, 255, 255))[index - 8]
    else:
        return False
    return actual == rgb
