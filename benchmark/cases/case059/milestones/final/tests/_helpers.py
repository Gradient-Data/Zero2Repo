# feature: F00
"""Shared transport, with no product expectations.

The judge starts Python in the prepared product directory. Pass that directory
explicitly when running elsewhere. Children always run there; fixture files use
absolute paths. Entry points and JavaScript imports are supplied by callers.
No installation, source-tree import, or installed-package fallback is performed.

The observation bridge accepts plain ESM import statements and an async function
body. The body must return ``success(value)`` or ``await observe(action)``.
Only observe catches an action's rejection; setup, serialization, malformed
records and transport failures raise HelperError. Put async result consumption
inside the action when its rejection is part of the observation.

Bridge values are tagged JSON graphs, deliberately not ordinary JSON values:
every node has ``type``; primitives have ``value`` (undefined/null have none).
Numbers use textual NaN/Infinity/-Infinity/-0 where needed; bigint uses decimal
text. Containers have ``id`` and later occurrences use {type: 'ref', id: N}.
Arrays have ``items``; objects/errors have ``properties``; errors also carry
their nonenumerable own fields. Bytes have ``base64`` and ``view``. Map/set
nodes have ``entries``/``items``. Dates have an ISO ``value``. Functions, symbols,
accessors, sparse arrays and unsupported object classes fail serialization rather
than lose information. Object identity is scoped to one observation payload.
Feature authors inspect these records directly; no equality oracle is supplied.
"""

from __future__ import annotations

import base64 as _base64
import contextlib as _contextlib
import dataclasses as _dataclasses
import json as _json
import math as _math
import os as _os
from pathlib import Path as _Path
import signal as _signal
import stat as _stat
import subprocess as _subprocess
import tempfile as _tempfile
import time as _time
from typing import Any as _Any

__all__ = [
    'HelperError', 'CommandResult', 'Observation', 'Process', 'product_directory',
    'support_file', 'prepared_artifact', 'package_manifest', 'workspace',
    'write_files', 'environment', 'run_command', 'run_cli', 'run_node',
    'start_process', 'run_observation', 'read_json', 'read_json_lines',
    'read_file', 'file_state', 'select_outputs', 'one_output', 'dependencies',
    'diagnostic_fields', 'wait_until',
]


class HelperError(RuntimeError):
    """An infrastructure/observation failure; raised, never a product result."""


@_dataclasses.dataclass(frozen=True)
class CommandResult:
    """Captured argv, exit status, UTF-8 stdout/stderr and monotonic duration.

    Nonzero statuses (negative for signals) are ordinary results. Startup,
    timeout and decoding failures instead raise HelperError.
    """

    args: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str
    duration: float


@_dataclasses.dataclass(frozen=True)
class Observation:
    """Explicit success/failure status, tagged payload and transport result.

    ``value`` is populated for success, ``error`` for an observed rejection.
    The payload follows the module's graph schema. Transport/bridge errors
    raise HelperError; an observed rejection does not change the child status.
    """

    status: str
    value: _Any
    error: _Any
    process: CommandResult


def product_directory(path=None):
    """Return the existing product directory (default: current working directory).

    No search/fallback is made. Invalid paths raise HelperError; no exit status.
    """
    try:
        root = _Path.cwd() if path is None else _Path(path).resolve(strict=True)
        if not root.is_dir():
            raise HelperError(f'Product directory is not a directory: {root}')
        return root
    except OSError as exc:
        raise HelperError(f'Cannot access product directory: {path}') from exc


def support_file(relative):
    """Return an existing file explicitly relative to this helper's directory.

    Missing, non-file or escaping paths raise HelperError; no exit status.
    """
    return prepared_artifact(relative, root=_Path(__file__).resolve().parent)


def prepared_artifact(relative, *, root=None):
    """Return an existing prepared file below root, without installed fallbacks.

    Caller supplies its published relative path. Missing/escaping paths raise
    HelperError; this does not build anything or produce an exit status.
    """
    root = product_directory(root)
    try:
        path = (root / relative).resolve(strict=True)
        path.relative_to(root)
        if not path.is_file():
            raise HelperError(f'Prepared artifact is not a file: {path}')
        return path
    except (OSError, ValueError) as exc:
        raise HelperError(f'Cannot access prepared artifact {relative!r} in {root}') from exc


def package_manifest(*, root=None, filename='package.json'):
    """Return parsed public package metadata at the supplied manifest filename.

    Missing files, invalid JSON or a non-object manifest raise HelperError;
    metadata is not interpreted as a behavioral expectation. No exit status.
    """
    value = read_json(prepared_artifact(filename, root=root))
    if not isinstance(value, dict):
        raise HelperError('Package manifest is not a JSON object')
    return value


@_contextlib.contextmanager
def workspace(*, parent=None, prefix='suite-'):
    """Yield an absolute temporary directory and remove it on exit.

    This never changes Python's or a child's cwd. Allocation/cleanup failures
    raise HelperError; exceptions from the caller propagate. No exit status.
    """
    try:
        path = _Path(_tempfile.mkdtemp(prefix=prefix, dir=parent)).resolve()
    except OSError as exc:
        raise HelperError('Cannot allocate workspace') from exc
    try:
        yield path
    finally:
        import shutil as _shutil
        try:
            _shutil.rmtree(path)
        except OSError as exc:
            raise HelperError(f'Cannot clean workspace {path}') from exc


def write_files(root, files):
    """Write relative-name to str/bytes fixtures; return name to absolute path.

    Creates parents, refuses paths outside root, and raises HelperError on
    invalid input or filesystem failures. No child is run and no status exists.
    """
    root = product_directory(root)
    result = {}
    for name, content in files.items():
        try:
            path = (root / name).resolve()
            path.relative_to(root)
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, str):
                path.write_text(content, encoding='utf-8')
            elif isinstance(content, bytes):
                path.write_bytes(content)
            else:
                raise HelperError(f'Fixture {name!r} needs str or bytes content')
            result[name] = path
        except (OSError, ValueError) as exc:
            raise HelperError(f'Cannot write fixture {name!r}') from exc
    return result


def environment(overrides=None, *, inherit=True):
    """Return a child environment, merging strings and deleting None entries.

    inherit=False starts empty. Invalid keys/values raise HelperError; this
    does not mutate os.environ or run a process, so there is no exit status.
    """
    result = dict(_os.environ) if inherit else {}
    for key, value in (overrides or {}).items():
        if not isinstance(key, str) or not key or '=' in key or '\0' in key:
            raise HelperError(f'Invalid environment key: {key!r}')
        if value is None:
            result.pop(key, None)
        elif not isinstance(value, str) or '\0' in value:
            raise HelperError(f'Invalid environment value for {key!r}')
        else:
            result[key] = value
    return result


def _seconds(value):
    if not isinstance(value, (int, float)) or not _math.isfinite(value) or value <= 0:
        raise HelperError('A finite positive timeout is required')
    return value


class Process:
    """An owned Linux process group with file-backed stdout/stderr capture.

    Use start_process as a context manager. finish returns CommandResult even
    for a nonzero exit. read_output returns current text; poll returns None or
    the exit status. Timeouts, I/O and decoding failures raise HelperError.
    Cleanup terminates only this process group, with bounded TERM/KILL waits.
    """

    def __init__(self, command, *, root=None, env=None, input=None):
        """Start command in product root; input is fixed str/bytes or None (EOF).

        Startup errors raise HelperError; nonzero exits are read via finish.
        File-backed stdin avoids blocking while feeding a pipe.
        """
        if isinstance(command, (str, bytes)) or not command:
            raise HelperError('Pass a nonempty argv sequence, not shell text')
        self.args = tuple(_os.fspath(arg) for arg in command)
        self._files = []
        self._started = _time.monotonic()
        self._process = None
        try:
            self._stdin, self._stdout, self._stderr = [
                _tempfile.TemporaryFile() for _ in range(3)
            ]
            self._files = [self._stdin, self._stdout, self._stderr]
            if input is not None:
                data = input.encode('utf-8') if isinstance(input, str) else input
                if not isinstance(data, bytes):
                    raise HelperError('stdin must be str, bytes or None')
                self._stdin.write(data)
                self._stdin.seek(0)
            self._process = _subprocess.Popen(
                self.args, cwd=product_directory(root), env=environment(env),
                stdin=self._stdin, stdout=self._stdout, stderr=self._stderr,
                start_new_session=True,
            )
        except (OSError, ValueError, HelperError) as exc:
            for stream in self._files:
                stream.close()
            raise HelperError(f'Cannot start {self.args!r}: {exc}') from exc

    def poll(self):
        """Return None while running, else exit status (negative for signals)."""
        return self._process.poll()

    def read_output(self):
        """Return current (stdout, stderr) text; invalid UTF-8/I/O raises.

        An incomplete final UTF-8 character during execution also raises;
        callers needing such output should wait for finish. No status returned.
        """
        try:
            return tuple(
                _os.pread(stream.fileno(), _os.fstat(stream.fileno()).st_size, 0)
                .decode('utf-8') for stream in (self._stdout, self._stderr)
            )
        except (OSError, ValueError, UnicodeError) as exc:
            raise HelperError('Cannot read child output') from exc

    def finish(self, *, timeout=30):
        """Wait at most timeout seconds and return captured CommandResult.

        Nonzero product exits are retained. Timeout kills owned processes and
        raises HelperError including captured channels, rather than a result.
        """
        try:
            self._process.wait(timeout=_seconds(timeout))
        except _subprocess.TimeoutExpired as exc:
            self._stop()
            stdout, stderr = self.read_output()
            raise HelperError(
                f'Command timed out: {self.args!r}\nstdout:\n{stdout}\nstderr:\n{stderr}'
            ) from exc
        stdout, stderr = self.read_output()
        return CommandResult(self.args, self._process.returncode, stdout, stderr,
                             _time.monotonic() - self._started)

    def _stop(self):
        # A finished leader can still have children; address the owned group.
        for sig in (_signal.SIGTERM, _signal.SIGKILL):
            try:
                _os.killpg(self._process.pid, sig)
            except ProcessLookupError:
                break
            except OSError as exc:
                raise HelperError('Cannot signal owned process group') from exc
            if sig == _signal.SIGTERM:
                try:
                    self._process.wait(timeout=1)
                except _subprocess.TimeoutExpired:
                    pass
        try:
            self._process.wait(timeout=2)
        except _subprocess.TimeoutExpired as exc:
            raise HelperError('Owned process did not exit after SIGKILL') from exc

    def close(self):
        """Terminate owned group and release capture files; return None.

        Cleanup errors raise HelperError. This is idempotent; it does not turn
        a deliberate termination into an observed product failure.
        """
        if self._files:
            try:
                self._stop()
            finally:
                for stream in self._files:
                    stream.close()
                self._files = []


@_contextlib.contextmanager
def start_process(command, *, root=None, env=None, input=None):
    """Yield Process; always clean its owned process group/files on exit.

    Child cwd is the product root, never a fixture directory. Startup/cleanup
    errors raise HelperError; finish/poll expose the actual child exit status.
    """
    child = Process(command, root=root, env=env, input=input)
    try:
        yield child
    finally:
        child.close()


def run_command(command, *, root=None, env=None, input=None, timeout=30):
    """Return CommandResult after bounded execution in the product directory.

    Nonzero exits are returned, not asserted. Startup/timeout/capture failures
    raise HelperError. Executables (including any package manager) are supplied
    by the caller; package managers must be named by absolute path.
    """
    _seconds(timeout)
    with start_process(command, root=root, env=env, input=input) as child:
        return child.finish(timeout=timeout)


def run_cli(command, args=(), **kwargs):
    """Return run_command's result for caller-supplied CLI argv prefix + args.

    command is a sequence, e.g. [absolute_node, absolute_cli]. Nonzero statuses
    are preserved; infrastructure failures raise HelperError. kwargs are those
    of run_command, including stdin, environment, product root and timeout.
    """
    if isinstance(command, (str, bytes)):
        raise HelperError('CLI command must be an argv sequence')
    return run_command([*command, *args], **kwargs)


def run_node(node, source, *, args=(), **kwargs):
    """Run caller-authored ESM source with supplied Node executable; return result.

    Node evaluates in product cwd so explicit public package imports resolve
    there. Nonzero exits are returned; infrastructure errors raise HelperError.
    kwargs follow run_command; stdin is independent of the evaluated source.
    """
    return run_command([node, '--input-type=module', '--eval', source, '--', *args],
                       **kwargs)


_BRIDGE = r'''
import { writeFileSync as __bridgeWrite } from 'node:fs';
function success(value) { return {status: 'success', value}; }
async function observe(action) {
  try { return success(await action()); }
  catch (error) { return {status: 'failure', error}; }
}
function __bridgeEncode(root) {
  const seen = new Map();
  function encode(value) {
    if (value === undefined) return {type: 'undefined'};
    if (value === null) return {type: 'null'};
    const type = typeof value;
    if (type === 'string' || type === 'boolean') return {type, value};
    if (type === 'number') return {type, value: Object.is(value, -0) ? '-0' :
      Number.isFinite(value) ? value : String(value)};
    if (type === 'bigint') return {type, value: String(value)};
    if (type !== 'object') throw new TypeError('Unsupported observation type: ' + type);
    if (seen.has(value)) return {type: 'ref', id: seen.get(value)};
    const id = seen.size + 1;
    seen.set(value, id);
    if (value instanceof ArrayBuffer || ArrayBuffer.isView(value)) {
      const bytes = value instanceof ArrayBuffer ? new Uint8Array(value) :
        new Uint8Array(value.buffer, value.byteOffset, value.byteLength);
      return {type: 'bytes', id, view: value.constructor.name,
        base64: Buffer.from(bytes).toString('base64')};
    }
    if (value instanceof Date) return {type: 'date', id, value: value.toISOString()};
    if (value instanceof Map) return {type: 'map', id,
      entries: [...value].map(([key, item]) => [encode(key), encode(item)])};
    if (value instanceof Set) return {type: 'set', id, items: [...value].map(encode)};
    if (Object.getOwnPropertySymbols(value).length)
      throw new TypeError('Symbol properties cannot be observed losslessly');
    if (Array.isArray(value)) {
      const keys = Object.getOwnPropertyNames(value);
      if (keys.length !== value.length + 1)
        throw new TypeError('Sparse arrays or extra array properties are unsupported');
      const items = [];
      for (let i = 0; i < value.length; i++) {
        const d = Object.getOwnPropertyDescriptor(value, String(i));
        if (!d || !('value' in d)) throw new TypeError('Array accessor/hole');
        items.push(encode(d.value));
      }
      return {type: 'array', id, items};
    }
    const error = value instanceof Error;
    const proto = Object.getPrototypeOf(value);
    if (!error && proto !== Object.prototype && proto !== null)
      throw new TypeError('Unsupported observation class; project public fields explicitly');
    const properties = Object.create(null);
    for (const key of Object.getOwnPropertyNames(value)) {
      const d = Object.getOwnPropertyDescriptor(value, key);
      if (!('value' in d)) throw new TypeError('Observation accessor: ' + key);
      properties[key] = encode(d.value);
    }
    return {type: error ? 'error' : 'object', id, properties};
  }
  return encode(root);
}
'''


def run_observation(node, body, *, imports='', root=None, env=None,
                    input=None, timeout=30):
    """Return Observation from caller's public-import ESM probe.

    imports contains literal ESM imports; body returns success(value) or
    await observe(async () => value). observe catches only that action's
    rejection, including awaited consumption. Payloads are tagged graphs as
    documented above. A separate private file carries JSON, so stdout/stderr
    remain untouched. Nonzero bridge exits, missing/invalid records and
    serialization failures raise HelperError, never a product failure value.
    """
    with workspace() as temporary:
        record = temporary / 'observation.json'
        source = imports + '\n' + _BRIDGE + '\n' + r'''
const __bridgeRecord = await (async () => {
''' + body + r'''
})();
if (!__bridgeRecord || !['success', 'failure'].includes(__bridgeRecord.status))
  throw new TypeError('Probe must return success(value) or await observe(action)');
const __bridgeKey = __bridgeRecord.status === 'success' ? 'value' : 'error';
if (!Object.hasOwn(__bridgeRecord, __bridgeKey))
  throw new TypeError('Probe record lacks its payload');
__bridgeWrite(''' + _json.dumps(str(record)) + r''', JSON.stringify({
  status: __bridgeRecord.status,
  payload: __bridgeEncode(__bridgeRecord[__bridgeKey])
}));
'''
        result = run_node(node, source, root=root, env=env, input=input, timeout=timeout)
        if result.returncode != 0:
            raise HelperError(f'Observation process exited {result.returncode}\n'
                              f'stdout:\n{result.stdout}\nstderr:\n{result.stderr}')
        data = read_json(record)
        if (not isinstance(data, dict) or data.get('status') not in ('success', 'failure')
                or not isinstance(data.get('payload'), dict)
                or 'type' not in data['payload']):
            raise HelperError('Malformed observation envelope')
        ok = data['status'] == 'success'
        return Observation(data['status'], data['payload'] if ok else None,
                           None if ok else data['payload'], result)


def read_file(path, *, binary=False):
    """Return file bytes or UTF-8 text; missing/unreadable/invalid text raises.

    No absence sentinel or child exit status is returned.
    """
    try:
        return _Path(path).read_bytes() if binary else _Path(path).read_text(encoding='utf-8')
    except (OSError, UnicodeError) as exc:
        raise HelperError(f'Cannot read file {path}') from exc


def _strict_json(text):
    def invalid(value):
        raise ValueError(f'Non-JSON numeric token: {value}')

    def object_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f'Duplicate JSON member: {key!r}')
            result[key] = value
        return result

    return _json.loads(text, parse_constant=invalid, object_pairs_hook=object_pairs)


def read_json(path):
    """Parse an explicitly named UTF-8 JSON file and return its JSON value.

    Missing files, malformed/duplicate fields and non-JSON numbers raise
    HelperError. Nothing is extracted from prose or guessed; no exit status.
    """
    try:
        return _strict_json(read_file(path))
    except (ValueError, TypeError) as exc:
        raise HelperError(f'Cannot parse JSON file {path}') from exc


def read_json_lines(path):
    """Return records from a caller-designated UTF-8 JSON-lines file.

    Every line must be a complete JSON value; blank or partial records raise
    HelperError, as do read failures. Empty file returns []; no exit status.
    """
    records = []
    for number, line in enumerate(read_file(path).splitlines(), 1):
        try:
            records.append(_strict_json(line))
        except (ValueError, TypeError) as exc:
            raise HelperError(f'Invalid JSON record {number} in {path}') from exc
    return records


def file_state(path):
    """Return explicit filesystem state: kind and bytes/target as applicable.

    Only ENOENT means {'kind': 'absent'}. Files yield content bytes, symlinks
    their target text, directories their kind. Other I/O errors raise
    HelperError rather than becoming absence. No process status is involved.
    """
    path = _Path(path)
    try:
        info = path.lstat()
        if _stat.S_ISLNK(info.st_mode):
            return {'kind': 'symlink', 'target': _os.readlink(path)}
        if _stat.S_ISREG(info.st_mode):
            return {'kind': 'file', 'content': path.read_bytes()}
        if _stat.S_ISDIR(info.st_mode):
            return {'kind': 'directory'}
        return {'kind': 'other', 'mode': info.st_mode}
    except FileNotFoundError:
        return {'kind': 'absent'}
    except OSError as exc:
        raise HelperError(f'Cannot inspect filesystem state {path}') from exc


def select_outputs(result, *, type=None, fileName=None, facadeModuleId=None,
                   dependency=None, dependency_field='imports'):
    """Return matching output descriptions by explicit public fields.

    result is a decoded {'output': [...]} value or its output list. None means
    no filter; dependency tests membership in the named dependency field.
    No matches returns []; missing/malformed requested carriers raise
    HelperError. This selects observations without asserting product behavior.
    """
    if isinstance(result, dict):
        if 'output' not in result:
            raise HelperError('Output result has no output field')
        result = result['output']
    if not isinstance(result, list):
        raise HelperError('Output carrier is not a list')
    selected = []
    for item in result:
        if not isinstance(item, dict) or 'type' not in item:
            raise HelperError('Malformed output description')
        matches = True
        for field, wanted in (('type', type), ('fileName', fileName),
                              ('facadeModuleId', facadeModuleId)):
            if wanted is not None:
                if field not in item:
                    # A carrier belonging to a different output type does not
                    # have chunk-only fields; explicitly select type first.
                    if type is not None and item['type'] != type:
                        matches = False
                        break
                    raise HelperError(f'Output description lacks {field}')
                matches = matches and item[field] == wanted
        if matches and dependency is not None:
            matches = dependency in dependencies(item, field=dependency_field)
        if matches:
            selected.append(item)
    return selected


def one_output(result, **filters):
    """Return the single selected output; missing/ambiguous selection raises.

    Filters follow select_outputs. HelperError denotes an unreadable selection,
    not an absent product result; no process exit status is changed.
    """
    values = select_outputs(result, **filters)
    if len(values) != 1:
        raise HelperError(f'Expected an unambiguous output selection; found {len(values)}')
    return values[0]


def dependencies(chunk, *, field='imports'):
    """Return a copy of a chunk's explicitly named string dependency list.

    Missing/malformed fields raise HelperError; empty lists remain empty.
    No path/specifier guessing or process status interpretation is performed.
    """
    if not isinstance(chunk, dict) or field not in chunk:
        raise HelperError(f'Chunk lacks dependency field {field}')
    values = chunk[field]
    if not isinstance(values, list) or any(not isinstance(v, str) for v in values):
        raise HelperError(f'Chunk dependency field {field} is not a string list')
    return list(values)


def diagnostic_fields(diagnostic, *fields):
    """Return only explicitly requested diagnostic fields as a dictionary.

    Missing carriers raise HelperError; values/codes are neither inferred
    from messages nor asserted. Caller supplies decoded public diagnostic
    data, not a CLI prose channel. No exit status is produced.
    """
    if not isinstance(diagnostic, dict):
        raise HelperError('Diagnostic is not an object')
    missing = [field for field in fields if field not in diagnostic]
    if missing:
        raise HelperError(f'Diagnostic lacks requested fields: {missing!r}')
    return {field: diagnostic[field] for field in fields}


def wait_until(probe, *, timeout=10, interval=0.02, description='observation'):
    """Return the first truthy probe result within a finite monotonic deadline.

    Probe must itself be nonblocking or bounded; its exceptions propagate,
    never become absence. Deadline expiry raises HelperError. This offers no
    product-specific predicate or exit-status interpretation.
    """
    deadline = _time.monotonic() + _seconds(timeout)
    _seconds(interval)
    while True:
        value = probe()
        if value:
            return value
        remaining = deadline - _time.monotonic()
        if remaining <= 0:
            raise HelperError(f'Timed out waiting for {description}')
        _time.sleep(min(interval, remaining))
