# feature: F00
"""Fresh-process ESM observations; no product behavior is interpreted here.

Scenarios are top-level ESM source. They may use plain public imports and the
automatically imported package namespace ``Y``. Call ``emit(value)`` exactly
once. ``input`` contains the caller's input value. Identity comparisons and
expected-error classification belong in the scenario, before transport.

Example: run_js('emit({answer: input})', input=42).value

Only primitives, bytes, arrays and plain objects cross the result channel.
Explicitly project public objects and materialize iterables at observation
time, especially inside callbacks. No implicit toJSON or iterator invocation
is performed by transport. Product stdout and stderr are diagnostics only.
"""

import dataclasses as _dataclasses
import json as _json
import math as _math
import os as _os
import pathlib as _pathlib
import selectors as _selectors
import signal as _signal
import subprocess as _subprocess
import tempfile as _tempfile
import time as _time


class HarnessError(AssertionError):
    """Raised for invocation/observation failures, never returned as an answer.

    ``result`` is a JSResult when a child started, including its actual exit
    status (negative for a signal), stdout and stderr; otherwise it is None.
    """

    def __init__(self, message, result=None):
        self.result = result
        if result is not None:
            message += (f"\nexit status: {result.returncode}"
                        f"\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}")
        super().__init__(message)


class _Undefined:
    def __repr__(self):
        return "UNDEFINED"


UNDEFINED = _Undefined()
"""Transport sentinel for JS undefined; distinct from null/None and missing keys.

No exit status is attached; execution errors raise HarnessError instead.
"""


@_dataclasses.dataclass(frozen=True)
class JSResult:
    """Completed observation: value, stdout, stderr, returncode and command.

    run_js returns this only after exit status zero and a valid single result.
    HarnessError.result also uses this carrier on failure; value is then
    UNDEFINED and returncode records the actual child status. Diagnostics are
    decoded as UTF-8 with replacement; observation JSON is decoded strictly.
    """

    value: object
    stdout: str
    stderr: str
    returncode: int
    command: tuple


def _pack(value):
    if value is UNDEFINED:
        return ["undefined"]
    if value is None or isinstance(value, (str, bool, int)):
        if isinstance(value, int) and not isinstance(value, bool) and abs(value) > 2**53 - 1:
            return ["bigint", str(value)]
        return ["scalar", value]
    if isinstance(value, float):
        if not _math.isfinite(value):
            return ["number", "NaN" if _math.isnan(value) else
                    ("Infinity" if value > 0 else "-Infinity")]
        if value == 0 and _math.copysign(1, value) < 0:
            return ["number", "-0"]
        return ["scalar", value]
    if isinstance(value, (bytes, bytearray, memoryview)):
        return ["bytes", list(bytes(value))]
    if isinstance(value, (list, tuple)):
        return ["array", [_pack(v) for v in value]]
    if isinstance(value, dict) and all(isinstance(k, str) for k in value):
        return ["object", [[k, _pack(v)] for k, v in value.items()]]
    raise TypeError(f"Unsupported input transport value: {type(value).__name__}")


def _unpack(wire):
    if not isinstance(wire, list) or not wire or not isinstance(wire[0], str):
        raise ValueError("Invalid tagged observation")
    tag = wire[0]
    if tag == "undefined" and len(wire) == 1:
        return UNDEFINED
    if len(wire) != 2:
        raise ValueError("Invalid transport arity")
    value = wire[1]
    if tag == "scalar" and (value is None or isinstance(value, (str, bool, int, float))):
        return value
    if tag == "bytes" and isinstance(value, list) and all(
            type(v) is int and 0 <= v <= 255 for v in value):
        return bytes(value)
    if tag == "bigint" and isinstance(value, str):
        return int(value)
    if tag == "number" and isinstance(value, str):
        return {"NaN": float("nan"), "Infinity": float("inf"),
                "-Infinity": float("-inf"), "-0": -0.0}[value]
    if tag == "array" and isinstance(value, list):
        return [_unpack(v) for v in value]
    if tag == "object" and isinstance(value, list):
        result = {}
        for pair in value:
            if (not isinstance(pair, list) or len(pair) != 2
                    or not isinstance(pair[0], str) or pair[0] in result):
                raise ValueError("Invalid object transport entry")
            result[pair[0]] = _unpack(pair[1])
        return result
    raise ValueError(f"Invalid transport tag or payload: {tag}")


_JS_TRANSPORT = r'''
import { writeSync as __h_write } from 'node:fs';
function __h_pack(v, ancestors = new Set()) {
  if (v === undefined) return ['undefined'];
  if (typeof v === 'bigint') return ['bigint', String(v)];
  if (typeof v === 'number' && (!Number.isFinite(v) || Object.is(v, -0)))
    return ['number', Object.is(v, -0) ? '-0' : String(v)];
  if (v === null || ['string', 'boolean', 'number'].includes(typeof v))
    return ['scalar', v];
  if (v instanceof Uint8Array) return ['bytes', Array.from(v)];
  if (typeof v !== 'object' || ancestors.has(v))
    throw new TypeError('Unsupported or cyclic observation');
  ancestors.add(v);
  try {
    if (Array.isArray(v))
      return ['array', Array.from(v, x => __h_pack(x, ancestors))];
    if (![Object.prototype, null].includes(Object.getPrototypeOf(v)))
      throw new TypeError('Project public objects explicitly before emit');
    if (Object.getOwnPropertySymbols(v).length)
      throw new TypeError('Symbol keys are not transportable');
    return ['object', Object.keys(v).map(k => [k, __h_pack(v[k], ancestors)])];
  } finally { ancestors.delete(v); }
}
function __h_unpack([tag, v]) {
  switch (tag) {
    case 'undefined': return undefined;
    case 'scalar': return v;
    case 'bigint': return BigInt(v);
    case 'number': return v === '-0' ? -0 : Number(v);
    case 'bytes': return Uint8Array.from(v);
    case 'array': return v.map(__h_unpack);
    case 'object': return Object.fromEntries(v.map(([k, x]) => [k, __h_unpack(x)]));
    default: throw new TypeError('Invalid input transport');
  }
}
/** Return an immediate observation, optionally materializing its iterable.
 * Errors propagate synchronously so scenario code can classify expected errors.
 * Promises must be awaited explicitly by the scenario before observation.
 */
function capture_public(read, {iterable = false} = {}) {
  const value = read();
  return iterable ? Array.from(value) : value;
}
let __h_emitted = false;
function emit(value) {
  if (__h_emitted) throw new Error('emit must be called exactly once');
  __h_emitted = true;
  const data = Buffer.from(JSON.stringify(__h_pack(value)), 'utf8');
  let offset = 0;
  while (offset < data.length)
    offset += __h_write(__H_RESULT_FD__, data, offset, data.length - offset);
}
'''


def capture_public(expression, *, iterable=False):
    """Return a JS expression that immediately reads an observation.

    Insert this string in a run_js scenario, including inside callbacks.
    iterable=True consumes the returned iterable there. JS errors propagate
    synchronously to scenario try/catch; unclassified errors fail run_js.
    This neither compares identity nor classifies an expected product error.
    """
    if not isinstance(expression, str) or not expression.strip():
        raise HarnessError("capture_public requires a nonempty JS expression")
    return (f"capture_public(() => ({expression}), "
            f"{{iterable: {'true' if iterable else 'false'}}})")


def run_js(source, *, package="@quorvexa/core", node="node", input=UNDEFINED,
           timeout=15.0, env=None):
    """Return JSResult for a fresh successful Node ESM invocation.

    source is top-level ESM, fed through stdin with namespace Y, input,
    capture_public and emit available. package and node select public entry
    points. Static imports in source are supported. The child's cwd is always
    the current product directory, never the tests or a temporary directory.
    env overlays the inherited environment; None values remove variables.

    Exactly one emit and exit status zero are required. Spawn errors, nonzero
    exit, timeout, missing/malformed results and unsupported transport values
    raise HarnessError. Stdout/stderr never supply the observation. The finite
    timeout covers execution and result draining; cleanup waits at most two
    additional seconds. Each invocation has a separate process group.
    """
    if not isinstance(source, str) or not isinstance(package, str):
        raise HarnessError("source and package must be strings")
    if not isinstance(timeout, (int, float)) or not _math.isfinite(timeout) or timeout <= 0:
        raise HarnessError("timeout must be finite and positive")
    try:
        payload = _json.dumps(_pack(input), ensure_ascii=True, allow_nan=False)
        child_env = dict(_os.environ)
        for key, value in (env or {}).items():
            if value is None:
                child_env.pop(key, None)
            else:
                child_env[key] = value
        command = (str(node), "--input-type=module", "-")
        cwd = _pathlib.Path.cwd()
        read_fd, write_fd = _os.pipe()
    except Exception as exc:
        raise HarnessError(f"Cannot prepare invocation: {exc}") from exc
    process = None
    failure = None
    chunks = []
    try:
        with _tempfile.TemporaryFile() as script, _tempfile.TemporaryFile() as out, \
                _tempfile.TemporaryFile() as err, _selectors.DefaultSelector() as selector:
            program = (f"import * as Y from {_json.dumps(package)};\n"
                       + _JS_TRANSPORT.replace('__H_RESULT_FD__', str(write_fd))
                       + f"\nconst input = __h_unpack({payload});\n" + source + "\n")
            script.write(program.encode("utf-8"))
            script.seek(0)
            deadline = _time.monotonic() + timeout
            process = _subprocess.Popen(command, cwd=cwd, env=child_env,
                                        stdin=script, stdout=out, stderr=err,
                                        pass_fds=(write_fd,), start_new_session=True)
            _os.close(write_fd)
            write_fd = None
            _os.set_blocking(read_fd, False)
            selector.register(read_fd, _selectors.EVENT_READ)
            eof = False
            while not (eof and process.poll() is not None):
                remaining = deadline - _time.monotonic()
                if remaining <= 0:
                    failure = f"Node execution/result channel exceeded {timeout:g}s"
                    break
                for key, _ in selector.select(min(remaining, 0.05)):
                    block = _os.read(key.fd, 65536)
                    if block:
                        chunks.append(block)
                    else:
                        eof = True
                        selector.unregister(read_fd)
            if failure:
                _os.killpg(process.pid, _signal.SIGKILL)
            process.wait(timeout=2)
            out.seek(0)
            err.seek(0)
            result = JSResult(UNDEFINED, out.read().decode("utf-8", "replace"),
                              err.read().decode("utf-8", "replace"),
                              process.returncode, command)
            if failure or result.returncode != 0:
                raise HarnessError(failure or "Node exited unsuccessfully", result)
            try:
                raw = b"".join(chunks).decode("utf-8")
                wire = _json.loads(raw, parse_constant=lambda s: (_ for _ in ()).throw(
                    ValueError(f"Non-JSON constant: {s}")))
                value = _unpack(wire)
            except Exception as exc:
                raise HarnessError(f"Missing or invalid observation: {exc}", result) from exc
            return _dataclasses.replace(result, value=value)
    except HarnessError:
        raise
    except Exception as exc:
        raise HarnessError(f"Invocation machinery failed: {exc}") from exc
    finally:
        if process is not None and process.poll() is None:
            try:
                _os.killpg(process.pid, _signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=2)
            except _subprocess.TimeoutExpired as exc:
                raise HarnessError("Child did not exit after cleanup kill") from exc
        _os.close(read_fd)
        if write_fd is not None:
            _os.close(write_fd)


def transfer_bytes(producer, consumer, *, path=(), **run_options):
    """Return a fresh consumer JSResult, passing only producer bytes as input.

    producer must be a successful run_js JSResult. path explicitly addresses
    its byte value using dict keys/list indices (empty means the whole value).
    No source objects, process state or other observation fields are copied.
    consumer is top-level ESM source and reads a Uint8Array from input.
    run_options are run_js options except input. Invalid producer/path/type or
    consumer execution/observation failures raise HarnessError; exit status and
    diagnostics follow run_js. No binary codec or update family is chosen here.
    """
    if not isinstance(producer, JSResult) or producer.returncode != 0:
        raise HarnessError("transfer_bytes requires a successfully completed producer")
    try:
        value = producer.value
        for key in path:
            value = value[key]
    except Exception as exc:
        raise HarnessError(f"Cannot read binary observation at {path!r}: {exc}") from exc
    if not isinstance(value, bytes):
        raise HarnessError("Selected producer observation is not transported binary data")
    if "input" in run_options:
        raise HarnessError("transfer_bytes supplies consumer input itself")
    return run_js(consumer, input=bytes(value), **run_options)
