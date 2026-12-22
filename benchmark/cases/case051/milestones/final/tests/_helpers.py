# feature: F00
"""Shared public-C-API transport; this module contains no feature expectations.

The product directory is the caller's working directory. Library and executable
paths are always supplied by the caller, never discovered on PATH or imported
from an installed Python package. Database owns an isolated process so its
deadline covers native calls, result decoding, IPC, and native destruction.
Different Connection objects may be used concurrently from different threads.

QueryResult preserves native status and error data. Accessing rows of a failed
query raises ProductError; a helper failure raises HelperError instead. No SQL
settings, transactions, permissions, or result ordering are changed implicitly.

ABI declarations below are from the shipped public velndb.h. No C++ symbols or
private headers are used. BIGNUM and VARIANT vector encodings are not published
there: non-null values of those types raise HelperError rather than being
guessed or converted silently to text. Feature authors must use documented SQL
projections for those contents until a public decoding surface is specified.
Low-level CAPI users own their handles and must run native work in a bounded
process (run_process is available for standalone public-API drivers).
"""

from __future__ import annotations

import concurrent.futures as _futures
import ctypes as _ct
import dataclasses as _dc
import decimal as _decimal
import json as _json
import math as _math
import multiprocessing as _mp
import os as _os
import pathlib as _pathlib
import signal as _signal
import subprocess as _subprocess
import threading as _threading
import time as _time
import traceback as _traceback
import uuid as _uuid
from collections import Counter as _Counter


__all__ = [
    "HelperError", "HelperTimeout", "ProductError", "ErrorInfo", "LogicalType",
    "Column", "TemporalValue", "IntervalValue", "StructValue", "MapValue",
    "UnionValue", "QueryResult", "ProcessResult", "CResult", "HugeInt",
    "UHugeInt", "StringT", "ListEntry", "CAPI", "Database", "Connection",
    "parse_json", "parse_json_lines", "read_json", "read_json_lines",
    "ordered_equal", "unordered_equal", "run_process",
]


class HelperError(RuntimeError):
    """Report transport, ABI, decoding, or lifecycle failure; never a SQL answer."""


class HelperTimeout(HelperError):
    """Report expiration of a finite helper deadline; never a product error code."""


class ProductError(RuntimeError):
    """Raised with .status and .error (ErrorInfo) for a failed public API call."""

    def __init__(self, status, error):
        """Create an exception retaining the native status and unmodified error."""
        self.status = status
        self.error = error
        super().__init__(f"Public API status {status}: {error.message}")


@_dc.dataclass(frozen=True)
class ErrorInfo:
    """Native message and numeric error type (None if unavailable); no exit code."""

    message: str | None
    error_type: int | None

    def json(self):
        """Parse the entire message as JSON; missing/malformed data raises."""
        if self.message is None:
            raise HelperError("The public error carrier has no message")
        return parse_json(self.message)


@_dc.dataclass(frozen=True)
class LogicalType:
    """Copied public type ID/name, alias and recursive metadata; errors raise."""

    type_id: int
    name: str
    alias: str | None = None
    children: tuple = ()  # Ordered (member name or None, LogicalType) pairs.
    precision: int | None = None
    scale: int | None = None
    array_size: int | None = None
    enum_values: tuple = ()
    storage_type_id: int | None = None


@_dc.dataclass(frozen=True)
class Column:
    """Copied column name and logical type in result order; errors raise."""

    name: str
    logical_type: LogicalType


@_dc.dataclass(frozen=True)
class TemporalValue:
    """Exact public tick count/unit; optional offset in seconds; errors raise.

    Dates count days from 1970-01-01; timestamps count ticks from that epoch;
    times count ticks since midnight. Special native sentinel ticks are retained
    without guessing their interpretation. Zoned times expose their public
    UTC offset; zoned timestamps retain their instant and logical column type.
    """

    ticks: int
    unit: str
    offset_seconds: int | None = None


@_dc.dataclass(frozen=True)
class IntervalValue:
    """Exact public months, days, microseconds; no calendar conversion or status."""

    months: int
    days: int
    microseconds: int


@_dc.dataclass(frozen=True)
class StructValue:
    """Ordered (field name, decoded value) pairs; None denotes a SQL-null child."""

    fields: tuple


@_dc.dataclass(frozen=True)
class MapValue:
    """Decoded key/value pairs preserving occurrence order; no Python key coercion."""

    entries: tuple


@_dc.dataclass(frozen=True)
class UnionValue:
    """Public union tag/name and decoded active value; no inferred inactive value."""

    tag: int
    name: str
    value: object


@_dc.dataclass(frozen=True)
class QueryResult:
    """Native query status, error, ordered columns, and completely consumed rows.

    status is the original velndb_state, not a process exit status. error is
    None only when the public error carrier is empty and status is success.
    rows_changed is copied from the public accessor, never inferred from rows.
    A fetch error retains the original call status and sets error/phase; rows
    then raises ProductError so a failed fetch cannot resemble an empty result.
    """

    status: int
    error: ErrorInfo | None
    columns: tuple
    _rows: tuple | None
    rows_changed: int | None
    phase: str

    @property
    def rows(self):
        """Return fully copied row tuples; SQL or fetch failure raises ProductError."""
        if self.error is not None:
            raise ProductError(self.status, self.error)
        if self.status != 0 or self._rows is None:
            raise HelperError("Result has no readable rows or public error carrier")
        return self._rows


@_dc.dataclass(frozen=True)
class ProcessResult:
    """Completed process args, byte stdout/stderr, raw returncode and elapsed seconds.

    A negative returncode means a terminating POSIX signal. Nonzero product
    exits are returned unchanged; launch, capture, and deadline failures raise.
    """

    args: tuple
    stdout: bytes
    stderr: bytes
    returncode: int
    elapsed: float


class CResult(_ct.Structure):
    """Public velndb_result ABI container; access via C functions; no Python status."""

    _fields_ = [
        ("deprecated_column_count", _ct.c_uint64),
        ("deprecated_row_count", _ct.c_uint64),
        ("deprecated_rows_changed", _ct.c_uint64),
        ("deprecated_columns", _ct.c_void_p),
        ("deprecated_error_message", _ct.c_void_p),
        ("internal_data", _ct.c_void_p),
    ]


class HugeInt(_ct.Structure):
    """Public signed 128-bit ABI (upper * 2**64 + lower); no exit status."""

    _fields_ = [("lower", _ct.c_uint64), ("upper", _ct.c_int64)]


class UHugeInt(_ct.Structure):
    """Public unsigned 128-bit ABI (upper * 2**64 + lower); no exit status."""

    _fields_ = [("lower", _ct.c_uint64), ("upper", _ct.c_uint64)]


class _StringPointer(_ct.Structure):
    _fields_ = [("length", _ct.c_uint32), ("prefix", _ct.c_char * 4),
                ("ptr", _ct.c_void_p)]


class _StringInline(_ct.Structure):
    _fields_ = [("length", _ct.c_uint32), ("inlined", _ct.c_char * 12)]


class _StringUnion(_ct.Union):
    _fields_ = [("pointer", _StringPointer), ("inlined", _StringInline)]


class StringT(_ct.Structure):
    """Non-owning public velndb_string_t ABI; use public length/data accessors."""

    _fields_ = [("value", _StringUnion)]


class ListEntry(_ct.Structure):
    """Public list-vector offset/length ABI; neither field encodes exit status."""

    _fields_ = [("offset", _ct.c_uint64), ("length", _ct.c_uint64)]


class _Interval(_ct.Structure):
    _fields_ = [("months", _ct.c_int32), ("days", _ct.c_int32),
                ("micros", _ct.c_int64)]


class _TimeTZ(_ct.Structure):
    _fields_ = [("bits", _ct.c_uint64)]


class _TimeParts(_ct.Structure):
    _fields_ = [("hour", _ct.c_int8), ("min", _ct.c_int8),
                ("sec", _ct.c_int8), ("micros", _ct.c_int32)]


class _TimeTZParts(_ct.Structure):
    _fields_ = [("time", _TimeParts), ("offset", _ct.c_int32)]


# Numeric values are the published VELNDB_TYPE ABI, not feature expectations.
_TYPE_NAMES = (
    "INVALID BOOLEAN TINYINT SMALLINT INTEGER BIGINT UTINYINT USMALLINT "
    "UINTEGER UBIGINT FLOAT DOUBLE TIMESTAMP DATE TIME INTERVAL HUGEINT "
    "VARCHAR BLOB DECIMAL TIMESTAMP_S TIMESTAMP_MS TIMESTAMP_NS ENUM LIST "
    "STRUCT MAP UUID UNION BIT TIME_TZ TIMESTAMP_TZ UHUGEINT ARRAY ANY "
    "BIGNUM SQLNULL STRING_LITERAL INTEGER_LITERAL TIME_NS GEOMETRY VARIANT "
    "TIMESTAMP_TZ_NS"
).split()
_SCALARS = {
    1: _ct.c_bool, 2: _ct.c_int8, 3: _ct.c_int16, 4: _ct.c_int32,
    5: _ct.c_int64, 6: _ct.c_uint8, 7: _ct.c_uint16, 8: _ct.c_uint32,
    9: _ct.c_uint64, 10: _ct.c_float, 11: _ct.c_double,
}
_TEMPORALS = {
    12: (_ct.c_int64, "microseconds"), 13: (_ct.c_int32, "days"),
    14: (_ct.c_int64, "microseconds"), 20: (_ct.c_int64, "seconds"),
    21: (_ct.c_int64, "milliseconds"), 22: (_ct.c_int64, "nanoseconds"),
    31: (_ct.c_int64, "microseconds"), 39: (_ct.c_int64, "nanoseconds"),
    42: (_ct.c_int64, "nanoseconds"),
}


def _duration(timeout):
    timeout = float(timeout)
    if not _math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be finite and strictly positive")
    return timeout


def _bounded(action, timeout):
    # poll() alone cannot bound recv(): a worker may die partway through a frame.
    # A daemon thread keeps even a blocked OS send/recv inside the owner's limit.
    finished = _threading.Event()
    outcome = []

    def execute():
        try:
            outcome.append((True, action()))
        except BaseException as error:
            outcome.append((False, error))
        finally:
            finished.set()

    thread = _threading.Thread(target=execute, daemon=True, name="F00-bounded-transport")
    thread.start()
    if not finished.wait(timeout):
        raise HelperTimeout(f"Public C API transport exceeded {timeout} seconds")
    success, value = outcome[0]
    if not success:
        raise value
    return value


def _cstring(value):
    value = _os.fspath(value) if isinstance(value, _os.PathLike) else value
    data = value.encode("utf-8") if isinstance(value, str) else value
    if not isinstance(data, bytes):
        raise TypeError("Expected text, bytes, or a filesystem path")
    if b"\0" in data:
        raise ValueError("NUL cannot be represented by a C string")
    return data


def parse_json(text):
    """Return parsed JSON without searching for a payload; parse failures raise.

    Integers retain arbitrary precision and fractional numbers use Decimal.
    Non-JSON constants such as NaN are rejected. No process status is inferred.
    """
    def reject_constant(token):
        raise ValueError(f"Invalid JSON numeric constant: {token}")

    return _json.loads(text, parse_float=_decimal.Decimal,
                       parse_constant=reject_constant)


def parse_json_lines(text):
    """Return one parsed value per nonempty JSON line; malformed lines raise.

    Blank lines are rejected, rather than discarded as possible missing output.
    An empty stream returns (). No exit status is inferred from output.
    """
    if isinstance(text, bytes):
        text = text.decode("utf-8")
    return tuple(parse_json(line) for line in text.splitlines())


def read_json(path):
    """Read an explicit UTF-8 file and return parsed JSON; I/O/parse errors raise."""
    return parse_json(_pathlib.Path(path).read_text(encoding="utf-8"))


def read_json_lines(path):
    """Read an explicit UTF-8 JSON Lines file; I/O/parse errors raise, never []."""
    return parse_json_lines(_pathlib.Path(path).read_text(encoding="utf-8"))


def _freeze(value):
    if _dc.is_dataclass(value) and not isinstance(value, type):
        return (type(value), tuple((f.name, _freeze(getattr(value, f.name)))
                                   for f in _dc.fields(value)))
    if isinstance(value, dict):
        return (dict, frozenset((_freeze(k), _freeze(v)) for k, v in value.items()))
    if isinstance(value, (tuple, list)):
        return (type(value), tuple(_freeze(v) for v in value))
    if isinstance(value, (set, frozenset)):
        return (type(value), frozenset(_freeze(v) for v in value))
    # NaN policy belongs to the feature assertion, not this comparator.
    if isinstance(value, float) and _math.isnan(value):
        raise ValueError("Compare NaN explicitly with the feature's chosen policy")
    if isinstance(value, _decimal.Decimal) and value.is_nan():
        raise ValueError("Compare Decimal NaN explicitly with the feature's policy")
    hash(value)  # Unsupported mutable objects must fail, not be stringified.
    return (type(value), value)


def ordered_equal(actual, expected):
    """Return structural equality in row order; no assertion or status handling.

    Container/scalar types are retained; mapping member order is ignored.
    Unsupported objects and NaN raise, requiring an explicit caller policy.
    """
    return tuple(_freeze(row) for row in actual) == tuple(_freeze(row) for row in expected)


def unordered_equal(actual, expected):
    """Return row-multiset equality, preserving duplicates; no assertions.

    Values use ordered_equal's structural rules within each row. Unsupported
    objects and NaN raise; row order alone is ignored, not nested list order.
    """
    return _Counter(_freeze(row) for row in actual) == _Counter(_freeze(row) for row in expected)


def run_process(command, *, input=None, timeout=30.0, env=None):
    """Run explicit argv in the current product directory; return ProcessResult.

    input is bytes/text or None (closed stdin). env overlays inherited variables;
    None values remove keys. stdout/stderr remain separate bytes. Nonzero exits
    are returned unchanged. Launch/capture errors raise; timeout kills only this
    call's new process group, reaps it with a finite wait, and raises
    HelperTimeout retaining TimeoutExpired as its cause. Package managers, if
    invoked by callers, must be specified by absolute executable path.
    """
    timeout = _duration(timeout)
    if isinstance(command, (str, bytes)):
        raise TypeError("command must be an argv sequence, not a shell command")
    argv = tuple(_os.fspath(part) for part in command)
    if not argv:
        raise ValueError("command must not be empty")
    environment = _os.environ.copy()
    if env is not None:
        for key, value in env.items():
            if value is None:
                environment.pop(key, None)
            else:
                environment[key] = value
    if isinstance(input, str):
        input = input.encode("utf-8")
    started = _time.monotonic()
    process = _subprocess.Popen(
        argv, cwd=_os.getcwd(), env=environment, stdin=_subprocess.PIPE,
        stdout=_subprocess.PIPE, stderr=_subprocess.PIPE, start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(input, timeout=timeout)
    except BaseException as error:
        try:
            _os.killpg(process.pid, _signal.SIGKILL)
        except ProcessLookupError:
            pass  # The owned group already exited; this is not a product answer.
        try:
            process.communicate(timeout=5.0)
        except _subprocess.TimeoutExpired as cleanup_error:
            raise HelperError("Owned process group did not close its pipes after SIGKILL") from cleanup_error
        if isinstance(error, _subprocess.TimeoutExpired):
            raise HelperTimeout(f"Process exceeded {timeout} seconds: {argv!r}") from error
        raise
    return ProcessResult(argv, stdout, stderr, process.returncode, _time.monotonic() - started)


class CAPI:
    """Load exactly the supplied shared library and expose typed public C calls.

    Loading/binding/decoding failures raise; native statuses remain native ints.
    No search, alternate library, SQL configuration or success assertion occurs.
    Low-level calls have no intrinsic timeout: use a bounded owning process.
    """

    def __init__(self, library_path):
        """Load an explicit library path; OSError retains the loader's cause."""
        self.path = str(_pathlib.Path(library_path).resolve(strict=True))
        self.library = _ct.CDLL(self.path)
        self._functions = {}

    def bind(self, name, restype, argtypes):
        """Return a typed public velndb_* function; missing/conflicting ABI raises.

        This is the extension point for later public API helpers. Callers supply
        the signature from the public contract. No native return is interpreted.
        """
        if not name.startswith("velndb_") or not name.isidentifier():
            raise ValueError("Only public velndb_* C symbols may be bound")
        signature = (restype, tuple(argtypes))
        if name in self._functions:
            previous, function = self._functions[name]
            if signature != previous:
                raise HelperError(f"Conflicting ABI declaration for {name}")
            return function
        function = getattr(self.library, name)
        function.restype = restype
        function.argtypes = list(argtypes)
        self._functions[name] = (signature, function)
        return function

    def function(self, name):
        """Return a centrally declared core function; unknown/missing names raise."""
        restype, arguments = _SIGNATURES[name]
        return self.bind(name, restype, arguments)

    def logical_type(self, handle):
        """Copy a borrowed logical type recursively; caller still owns the handle.

        Returns LogicalType. Owned child types/names are freed here. Missing
        metadata or an unknown type ID raises, never a substitute type.
        """
        if not handle:
            raise HelperError("Public logical-type accessor returned NULL")
        call = self.function
        type_id = call("velndb_get_type_id")(handle)
        if not 0 < type_id < len(_TYPE_NAMES):
            raise HelperError(f"No published decoder for logical type ID {type_id}")
        alias = self._owned_text(call("velndb_logical_type_get_alias")(handle), nullable=True)
        children, enums = [], ()
        precision = scale = array_size = storage = None

        def child(function_name, *args):
            owned = _ct.c_void_p(call(function_name)(handle, *args))
            try:
                return self.logical_type(owned)
            finally:
                call("velndb_destroy_logical_type")(_ct.byref(owned))

        if type_id == 19:
            precision = call("velndb_decimal_width")(handle)
            scale = call("velndb_decimal_scale")(handle)
            storage = call("velndb_decimal_internal_type")(handle)
        elif type_id == 23:
            storage = call("velndb_enum_internal_type")(handle)
            enums = tuple(self._owned_text(call("velndb_enum_dictionary_value")(handle, i))
                          for i in range(call("velndb_enum_dictionary_size")(handle)))
        elif type_id == 24:
            children.append((None, child("velndb_list_type_child_type")))
        elif type_id == 33:
            children.append((None, child("velndb_array_type_child_type")))
            array_size = call("velndb_array_type_array_size")(handle)
        elif type_id == 26:
            children.extend((("key", child("velndb_map_type_key_type")),
                             ("value", child("velndb_map_type_value_type"))))
        elif type_id in (25, 28):
            prefix = "velndb_struct_type_child" if type_id == 25 else "velndb_union_type_member"
            for i in range(call(prefix + "_count")(handle)):
                name = self._owned_text(call(prefix + "_name")(handle, i))
                children.append((name, child(prefix + "_type", i)))
        return LogicalType(type_id, _TYPE_NAMES[type_id], alias, tuple(children),
                           precision, scale, array_size, enums, storage)

    def decode_vector(self, vector, logical_type, row):
        """Copy a public vector element, recursively; SQL null is Python None.

        Scalars retain native Python values; decimals are exact Decimal values;
        temporal values retain ticks/unit, blobs and WKB are bytes. LIST/ARRAY
        return tuples; STRUCT/MAP/UNION use the corresponding value records.
        BIT returns its public binary payload (not a printed bit string).
        Unsupported public encodings raise HelperError, never text or NULL.
        vector remains borrowed. Native failures require process isolation.
        """
        if not vector:
            raise HelperError("Public vector accessor returned NULL")
        if row < 0:
            raise ValueError("row must be nonnegative")
        call = self.function
        mask = call("velndb_vector_get_validity")(vector)
        if not call("velndb_validity_row_is_valid")(mask, row):
            return None
        kind = logical_type.type_id

        def element(ctype, index=row):
            data = call("velndb_vector_get_data")(vector)
            if not data:
                raise HelperError("Public vector data is NULL for a valid scalar")
            return _ct.cast(data, _ct.POINTER(ctype))[index]

        def member(index, description):
            child = call("velndb_struct_vector_get_child")(vector, index)
            return self.decode_vector(child, description, row)

        if kind in _SCALARS:
            return element(_SCALARS[kind])
        if kind in _TEMPORALS:
            ctype, unit = _TEMPORALS[kind]
            return TemporalValue(element(ctype), unit)
        if kind == 30:
            parts = call("velndb_from_time_tz")(element(_TimeTZ))
            ticks = ((parts.time.hour * 60 + parts.time.min) * 60 + parts.time.sec) * 1_000_000 + parts.time.micros
            return TemporalValue(ticks, "microseconds", parts.offset)
        if kind == 15:
            value = element(_Interval)
            return IntervalValue(value.months, value.days, value.micros)
        if kind in (16, 32, 27):
            value = element(HugeInt if kind in (16, 27) else UHugeInt)
            integer = value.upper * (1 << 64) + value.lower
            if kind == 27:
                # The public UUID vector representation flips the signed high bit.
                return _uuid.UUID(int=(integer % (1 << 128)) ^ (1 << 127))
            return integer
        if kind == 19:
            storage = logical_type.storage_type_id
            if storage == 16:
                value = element(HugeInt)
                integer = value.upper * (1 << 64) + value.lower
            elif storage in _SCALARS:
                integer = element(_SCALARS[storage])
            else:
                raise HelperError(f"Unsupported public decimal storage type {storage}")
            # Tuple construction avoids the caller's decimal-context precision.
            digits = tuple(int(d) for d in str(abs(integer)))
            return _decimal.Decimal((int(integer < 0), digits, -logical_type.scale))
        if kind in (17, 18, 29, 40):
            string = element(StringT)
            size = call("velndb_string_t_length")(string)
            pointer = call("velndb_string_t_data")(_ct.byref(string))
            if size and not pointer:
                raise HelperError("Public string data is NULL with nonzero length")
            payload = _ct.string_at(pointer, size)
            return payload.decode("utf-8") if kind == 17 else payload
        if kind == 23:
            if logical_type.storage_type_id not in _SCALARS:
                raise HelperError("Unsupported public enum storage type")
            index = element(_SCALARS[logical_type.storage_type_id])
            return logical_type.enum_values[index]
        if kind in (24, 33):
            if kind == 24:
                entry = element(ListEntry)
                offset, length = entry.offset, entry.length
                size = call("velndb_list_vector_get_size")(vector)
                if offset > size or length > size - offset:
                    raise HelperError("Public list offsets exceed its child vector")
                child = call("velndb_list_vector_get_child")(vector)
            else:
                length = logical_type.array_size
                offset = row * length
                child = call("velndb_array_vector_get_child")(vector)
            description = logical_type.children[0][1]
            return tuple(self.decode_vector(child, description, i)
                         for i in range(offset, offset + length))
        if kind == 25:
            return StructValue(tuple((name, member(i, description))
                                     for i, (name, description) in enumerate(logical_type.children)))
        if kind == 26:
            entry = element(ListEntry)
            child = call("velndb_list_vector_get_child")(vector)
            size = call("velndb_list_vector_get_size")(vector)
            if entry.offset > size or entry.length > size - entry.offset:
                raise HelperError("Public map offsets exceed its child vector")
            keys = call("velndb_struct_vector_get_child")(child, 0)
            values = call("velndb_struct_vector_get_child")(child, 1)
            kt, vt = (description for _, description in logical_type.children)
            return MapValue(tuple((self.decode_vector(keys, kt, i),
                                   self.decode_vector(values, vt, i))
                                  for i in range(entry.offset, entry.offset + entry.length)))
        if kind == 28:
            tag = member(0, LogicalType(6, "UTINYINT"))
            if tag is None or tag >= len(logical_type.children):
                raise HelperError("Public union tag does not identify a declared member")
            name, description = logical_type.children[tag]
            return UnionValue(tag, name, member(tag + 1, description))
        raise HelperError(f"No documented public vector decoding for {logical_type.name}; use explicit public SQL projections")

    def consume_result(self, result, status):
        """Copy metadata and fully fetch a borrowed CResult into QueryResult.

        The caller must destroy result, including on failure. Public query/fetch
        errors are retained as ErrorInfo; helper decoding errors raise. This
        function never returns partially consumed rows as a successful result.
        Native calls and the fetch loop must be enclosed in a bounded process.
        """
        call = self.function
        reference = _ct.byref(result)

        def error_info():
            message = call("velndb_result_error")(reference)
            error_type = call("velndb_result_error_type")(reference)
            return ErrorInfo(message.decode("utf-8") if message is not None else None, error_type)

        if status != 0:
            return QueryResult(status, error_info(), (), None, None, "call")
        columns = []
        for col in range(call("velndb_column_count")(reference)):
            name = call("velndb_column_name")(reference, col)
            if name is None:
                raise HelperError("Public column-name accessor returned NULL")
            handle = _ct.c_void_p(call("velndb_column_logical_type")(reference, col))
            try:
                description = self.logical_type(handle)
            finally:
                call("velndb_destroy_logical_type")(_ct.byref(handle))
            columns.append(Column(name.decode("utf-8"), description))
        rows = []
        while True:
            chunk = _ct.c_void_p(call("velndb_fetch_chunk")(result))
            if not chunk:
                break
            try:
                if call("velndb_data_chunk_get_column_count")(chunk) != len(columns):
                    raise HelperError("Public chunk and result metadata have different column counts")
                vectors = tuple(call("velndb_data_chunk_get_vector")(chunk, i)
                                for i in range(len(columns)))
                for row in range(call("velndb_data_chunk_get_size")(chunk)):
                    rows.append(tuple(self.decode_vector(vector, column.logical_type, row)
                                      for vector, column in zip(vectors, columns)))
            finally:
                call("velndb_destroy_data_chunk")(_ct.byref(chunk))
        if call("velndb_result_error")(reference) is not None:
            return QueryResult(status, error_info(), tuple(columns), None, None, "fetch")
        return QueryResult(status, None, tuple(columns), tuple(rows),
                           call("velndb_rows_changed")(reference), "complete")

    def _owned_text(self, pointer, nullable=False):
        if not pointer:
            if nullable:
                return None
            raise HelperError("Public allocated-string accessor returned NULL")
        try:
            return _ct.string_at(pointer).decode("utf-8")
        finally:
            self.function("velndb_free")(pointer)


_P = _ct.c_void_p
_PP = _ct.POINTER(_P)
_I = _ct.c_int
_U64 = _ct.c_uint64
_R = _ct.POINTER(CResult)
_SIGNATURES = {
    "velndb_create_config": (_I, [_PP]),
    "velndb_set_config": (_I, [_P, _ct.c_char_p, _ct.c_char_p]),
    "velndb_destroy_config": (None, [_PP]),
    "velndb_open_ext": (_I, [_ct.c_char_p, _PP, _P, _PP]),
    "velndb_close": (None, [_PP]),
    "velndb_connect": (_I, [_P, _PP]),
    "velndb_disconnect": (None, [_PP]),
    "velndb_interrupt": (None, [_P]),
    "velndb_query": (_I, [_P, _ct.c_char_p, _R]),
    "velndb_destroy_result": (None, [_R]),
    "velndb_column_count": (_U64, [_R]),
    "velndb_column_name": (_ct.c_char_p, [_R, _U64]),
    "velndb_column_logical_type": (_P, [_R, _U64]),
    "velndb_result_error": (_ct.c_char_p, [_R]),
    "velndb_result_error_type": (_I, [_R]),
    "velndb_rows_changed": (_U64, [_R]),
    "velndb_fetch_chunk": (_P, [CResult]),
    "velndb_destroy_data_chunk": (None, [_PP]),
    "velndb_data_chunk_get_size": (_U64, [_P]),
    "velndb_data_chunk_get_column_count": (_U64, [_P]),
    "velndb_data_chunk_get_vector": (_P, [_P, _U64]),
    "velndb_vector_get_data": (_P, [_P]),
    "velndb_vector_get_validity": (_ct.POINTER(_U64), [_P]),
    "velndb_validity_row_is_valid": (_ct.c_bool, [_ct.POINTER(_U64), _U64]),
    "velndb_string_t_length": (_ct.c_uint32, [StringT]),
    "velndb_string_t_data": (_P, [_ct.POINTER(StringT)]),
    "velndb_from_time_tz": (_TimeTZParts, [_TimeTZ]),
    "velndb_list_vector_get_child": (_P, [_P]),
    "velndb_list_vector_get_size": (_U64, [_P]),
    "velndb_struct_vector_get_child": (_P, [_P, _U64]),
    "velndb_array_vector_get_child": (_P, [_P]),
    "velndb_get_type_id": (_I, [_P]),
    "velndb_logical_type_get_alias": (_P, [_P]),
    "velndb_destroy_logical_type": (None, [_PP]),
    "velndb_decimal_width": (_ct.c_uint8, [_P]),
    "velndb_decimal_scale": (_ct.c_uint8, [_P]),
    "velndb_decimal_internal_type": (_I, [_P]),
    "velndb_enum_internal_type": (_I, [_P]),
    "velndb_enum_dictionary_size": (_ct.c_uint32, [_P]),
    "velndb_enum_dictionary_value": (_P, [_P, _U64]),
    "velndb_list_type_child_type": (_P, [_P]),
    "velndb_array_type_child_type": (_P, [_P]),
    "velndb_array_type_array_size": (_U64, [_P]),
    "velndb_map_type_key_type": (_P, [_P]),
    "velndb_map_type_value_type": (_P, [_P]),
    "velndb_struct_type_child_count": (_U64, [_P]),
    "velndb_struct_type_child_name": (_P, [_P, _U64]),
    "velndb_struct_type_child_type": (_P, [_P, _U64]),
    "velndb_union_type_member_count": (_U64, [_P]),
    "velndb_union_type_member_name": (_P, [_P, _U64]),
    "velndb_union_type_member_type": (_P, [_P, _U64]),
    "velndb_free": (None, [_P]),
}


def _reply_error(pipe):
    pipe.send(("helper_error", _traceback.format_exc()))


def _database_worker(channel, library, directory, path, options, max_workers):
    # All native ownership stays in this process. The parent owns its deadline.
    api = database = None
    connections = {}
    table_lock = _threading.Lock()
    executor = None
    try:
        _os.chdir(directory)
        api = CAPI(library)
        call = api.function
        database, config, message = _P(), _P(), _P()
        try:
            status = call("velndb_create_config")(_ct.byref(config))
            if status != 0:
                channel.send(("product_error", status, ErrorInfo(None, None)))
                return
            for name, value in options.items():
                status = call("velndb_set_config")(config, _cstring(name), _cstring(value))
                if status != 0:
                    channel.send(("product_error", status, ErrorInfo(None, None)))
                    return
            status = call("velndb_open_ext")(None if path is None else _cstring(path),
                                              _ct.byref(database), config, _ct.byref(message))
            if status != 0:
                text = _ct.string_at(message).decode("utf-8") if message else None
                channel.send(("product_error", status, ErrorInfo(text, None)))
                return
        finally:
            if message:
                call("velndb_free")(message)
            if config:
                call("velndb_destroy_config")(_ct.byref(config))
        channel.send(("ok", None))
        next_id = 0

        def dispatch(operation, args, reply):
            try:
                identifier = args[0]
                with table_lock:
                    handle, lock = connections[identifier]
                if operation == "interrupt":
                    # A connection lock must not prevent cancellation of its query.
                    call("velndb_interrupt")(handle)
                    reply.send(("ok", None))
                    return
                with lock:
                    if not handle:
                        raise HelperError("Connection has been disconnected")
                    if operation == "disconnect":
                        call("velndb_disconnect")(_ct.byref(handle))
                        with table_lock:
                            del connections[identifier]
                        reply.send(("ok", None))
                    elif operation == "query":
                        result = CResult()
                        try:
                            status = call("velndb_query")(handle, args[1], _ct.byref(result))
                            copied = api.consume_result(result, status)
                        finally:
                            call("velndb_destroy_result")(_ct.byref(result))
                        reply.send(("ok", copied))
                    else:
                        raise HelperError(f"Unknown worker operation: {operation}")
            except BaseException:
                _reply_error(reply)
            finally:
                reply.close()

        executor = _futures.ThreadPoolExecutor(max_workers=max_workers)
        while True:
            operation, args, reply = channel.recv()
            if operation == "close":
                executor.shutdown(wait=True)
                executor = None
                for handle, _ in connections.values():
                    call("velndb_disconnect")(_ct.byref(handle))
                connections.clear()
                call("velndb_close")(_ct.byref(database))
                reply.send(("ok", None))
                reply.close()
                break
            if operation == "connect":
                try:
                    handle = _P()
                    status = call("velndb_connect")(database, _ct.byref(handle))
                    if status != 0:
                        reply.send(("product_error", status, ErrorInfo(None, None)))
                    else:
                        identifier = next_id
                        next_id += 1
                        with table_lock:
                            connections[identifier] = (handle, _threading.Lock())
                        reply.send(("ok", identifier))
                except BaseException:
                    _reply_error(reply)
                finally:
                    reply.close()
            else:
                executor.submit(dispatch, operation, args, reply)
    except EOFError:
        pass  # The owning parent closed its control channel; no result is sent.
    except BaseException:
        _reply_error(channel)
    finally:
        if executor is not None:
            executor.shutdown(wait=True)
        if api is not None:
            for handle, _ in connections.values():
                api.function("velndb_disconnect")(_ct.byref(handle))
            if database:
                api.function("velndb_close")(_ct.byref(database))
        channel.close()


class Database:
    """Own one native database and its bounded worker; use as a context manager.

    Native opening/configuration failures raise ProductError with the available
    public carrier (open/config APIs do not provide a numeric error type).
    Helper/IPC/crash/deadline failures raise HelperError/HelperTimeout. Closing
    the database invalidates its connections. No success rule is asserted.
    """

    def __init__(self, library_path, path=None, *, config=None, timeout=30.0,
                 max_workers=8):
        """Open an explicit library and optional database path in a child process.

        path=None is passed as NULL to velndb_open_ext; config maps explicit
        string names to string values, without added options. timeout bounds
        each complete operation. max_workers bounds concurrent native calls.
        Initialization returns an owning Database or raises, never an empty DB.
        """
        self.timeout = _duration(timeout)
        if not isinstance(max_workers, int) or max_workers < 2:
            raise ValueError("max_workers must be an integer of at least two")
        library = str(_pathlib.Path(library_path).resolve(strict=True))
        directory = _os.getcwd()
        options = {} if config is None else dict(config)
        for name, value in options.items():
            _cstring(name)
            _cstring(value)
        if path is not None:
            path = _os.fspath(path)
            _cstring(path)
        self._context = _mp.get_context("spawn")
        self._channel, child_channel = self._context.Pipe()
        self._send_lock = _threading.Lock()
        self._lifecycle_lock = _threading.Lock()
        self._closed = False
        self._process = self._context.Process(
            target=_database_worker,
            args=(child_channel, library, directory, path, options, max_workers),
            name="F00-public-c-api",
        )
        self._process.start()
        child_channel.close()
        try:
            self._receive(self._channel, self.timeout)
        except BaseException:
            self._abort()
            raise

    def connect(self, *, timeout=None):
        """Return a Connection sharing this database; native/helper failures raise."""
        identifier = self._request("connect", (), timeout)
        return Connection(self, identifier)

    def close(self, *, timeout=None):
        """Close all native resources and reap the worker; return None or raise.

        Repeated close is harmless. Pending native work shares this finite
        deadline; exceeding it kills only this owned worker and raises.
        """
        with self._lifecycle_lock:
            if self._closed:
                return
            duration = self.timeout if timeout is None else _duration(timeout)
            started = _time.monotonic()
            try:
                self._request("close", (), duration)
                remaining = duration - (_time.monotonic() - started)
                self._process.join(max(0, remaining))
                if self._process.is_alive():
                    raise HelperTimeout("Database worker did not exit after closing")
                if self._process.exitcode != 0:
                    raise HelperError(f"Database worker exited with {self._process.exitcode}")
            except BaseException:
                self._abort()
                raise
            self._closed = True
            self._channel.close()

    def __enter__(self):
        """Return this open Database; entering a closed owner raises HelperError."""
        if self._closed:
            raise HelperError("Database is closed")
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        """Close the owner, return False; body and cleanup failures remain visible."""
        self.close()
        return False

    def _receive(self, receiver, timeout):
        return _bounded(lambda: self._read_response(receiver), timeout)

    def _read_response(self, receiver):
        try:
            response = receiver.recv()
        except (EOFError, OSError) as error:
            raise HelperError(f"Database worker channel failed; exit status {self._process.exitcode}") from error
        if response[0] == "ok":
            return response[1]
        if response[0] == "product_error":
            raise ProductError(response[1], response[2])
        if response[0] == "helper_error":
            raise HelperError("Public C API worker failed:\n" + response[1])
        raise HelperError(f"Invalid worker response: {response!r}")

    def _request(self, operation, args, timeout):
        if self._closed:
            raise HelperError("Database is closed")
        duration = self.timeout if timeout is None else _duration(timeout)
        receiver, sender = self._context.Pipe(duplex=False)
        try:
            def exchange():
                if not self._send_lock.acquire(timeout=duration):
                    raise HelperTimeout("C API command queue exceeded its deadline")
                try:
                    self._channel.send((operation, args, sender))
                finally:
                    self._send_lock.release()
                return self._read_response(receiver)

            return _bounded(exchange, duration)
        except ProductError:
            raise
        except BaseException:
            self._abort()
            raise
        finally:
            sender.close()
            receiver.close()

    def _abort(self):
        self._closed = True
        self._channel.close()
        if self._process.is_alive():
            self._process.kill()
        self._process.join(5.0)
        if self._process.is_alive():
            raise HelperError("Owned C API worker did not exit after SIGKILL")


class Connection:
    """Own a connection ID in a Database worker; native handles never escape.

    Queries return QueryResult, including SQL failures. Helper failures raise.
    Calls on one connection are serialized; interrupt bypasses that lock.
    Different connections may run concurrently. Database.close owns final cleanup.
    """

    def __init__(self, database, identifier):
        """Wrap an ID returned by Database.connect; no native call/status is made."""
        self.database = database
        self.identifier = identifier
        self._closed = False

    def query(self, sql, *, timeout=None):
        """Return fully consumed QueryResult, retaining SQL failures as error data.

        timeout covers execution, fetching and decoding. An infrastructure or
        deadline failure raises and invalidates the owning database worker.
        Access .rows to read success data; failed-result access raises ProductError.
        """
        if self._closed:
            raise HelperError("Connection is closed")
        return self.database._request("query", (self.identifier, _cstring(sql)), timeout)

    def interrupt(self, *, timeout=None):
        """Call public connection interruption; return None or raise helper failure.

        The interrupted query's QueryResult carries its actual native outcome;
        this method does not invent an interruption result or retry the query.
        """
        if self._closed:
            raise HelperError("Connection is closed")
        return self.database._request("interrupt", (self.identifier,), timeout)

    def close(self, *, timeout=None):
        """Disconnect and return None; native cleanup/deadline failures raise.

        Repeated close, or closing after the database was closed, is harmless.
        """
        if self._closed:
            return
        if not self.database._closed:
            self.database._request("disconnect", (self.identifier,), timeout)
        self._closed = True

    def __enter__(self):
        """Return this connection; entering a closed connection/owner raises."""
        if self._closed or self.database._closed:
            raise HelperError("Connection or database is closed")
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        """Disconnect, return False; retain body/cleanup failures via exceptions."""
        self.close()
        return False
