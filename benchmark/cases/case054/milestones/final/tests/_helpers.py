# feature: F00
"""Shared driving and observation machinery, with no product verdicts.

Children always run in the product directory (the caller's current directory
unless explicitly supplied). Entry points and output schemas are caller inputs.
Nonzero product statuses are data; launch, timeout, decoding and parsing failures
raise. Feature tests own success/warning/refusal assertions, including those
called expect_success, expect_warning and expect_refusal in the suite plan.
No service fixture is needed here: this module only drives local processes.
"""

from __future__ import annotations

import csv as _csv
import io as _io
import math as _math
import os as _os
from pathlib import Path as _Path
import re as _re
import shutil as _shutil
import signal as _signal
import subprocess as _subprocess
import tempfile as _tempfile
from contextlib import contextmanager as _contextmanager
from dataclasses import dataclass as _dataclass
from datetime import datetime as _datetime, timezone as _timezone
from decimal import Decimal as _Decimal
from fractions import Fraction as _Fraction
import xml.etree.ElementTree as _ET

__all__ = [
    'HelperError', 'RunResult', 'Workspace', 'isolated_workspace',
    'controlled_environment', 'resolve_executable', 'run_cli', 'write_input',
    'snapshot_bytes', 'read_eval', 'read_template_records', 'read_csv',
    'read_xml', 'resolve_xml_references', 'independent_quantity',
    'precision_tolerance', 'local_date_bracket', 'quantity_records',
]


class HelperError(RuntimeError):
    """Observation/setup failure; never represents a product exit status."""


@_dataclass(frozen=True)
class RunResult:
    """Completed process data; returncode includes nonzero exits/negative signals.

    stdout/stderr retain decoded text, including whitespace. UTC before/after
    bracket the invocation. Infrastructure failures raise instead of returning
    this object. No interpretation of product diagnostics is performed.
    """

    argv: tuple[str, ...]
    cwd: _Path
    returncode: int
    stdout: str
    stderr: str
    before: _datetime
    after: _datetime


@_dataclass(frozen=True)
class Workspace:
    """Temporary paths/environment; no status is implied by this setup object.

    root/home/tmp are separate from product_dir, which remains the child cwd.
    env is a complete mutable child environment, not the parent's environment.
    Files and directories disappear when isolated_workspace exits.
    """

    root: _Path
    home: _Path
    tmp: _Path
    product_dir: _Path
    env: dict[str, str]


def controlled_environment(*, base=None, overrides=None, home=None,
                           tmp=None, timezone='UTC', locale='C'):
    """Return a child environment with controlled locale/configuration.

    Inherit base (os.environ by default), remove VIRELA/VIRELA_* settings,
    PYTHONPATH/PYTHONHOME and pager settings, then apply locale, optional home,
    temp directory, timezone and finally overrides. A None override removes a
    variable. timezone=None preserves the base TZ. No parent state is changed;
    invalid environment values raise rather than implying product failure.
    """
    env = dict(_os.environ if base is None else base)
    for name in tuple(env):
        if (name == 'VIRELA' or name.startswith('VIRELA_') or
                name in ('PYTHONPATH', 'PYTHONHOME', 'PAGER', 'LESS')):
            del env[name]
    env.update(LC_ALL=locale, LANG=locale)
    if timezone is not None:
        env['TZ'] = timezone
    if home is not None:
        env['HOME'] = str(home)
        env['XDG_CONFIG_HOME'] = str(_Path(home) / '.config')
    if tmp is not None:
        env['TMPDIR'] = str(tmp)
    for name, value in (overrides or {}).items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = _os.fspath(value) if isinstance(value, _os.PathLike) else str(value)
    return env


@_contextmanager
def isolated_workspace(*, product_dir=None, parent=None, base_env=None,
                       overrides=None, timezone='UTC', locale='C'):
    """Yield Workspace with fresh home/temp and controlled environment.

    Does not chdir, add product options, choose a reporting date, or launch a
    process. Configuration tests can set overrides or edit the yielded env;
    run_cli receives that complete environment explicitly. Setup/cleanup I/O
    failures raise. parent optionally selects the temporary-directory parent.
    """
    product = _Path.cwd() if product_dir is None else _Path(product_dir).resolve()
    if not product.is_dir():
        raise HelperError(f'Product directory is unavailable: {product}')
    with _tempfile.TemporaryDirectory(prefix='suite-', dir=parent) as directory:
        root = _Path(directory)
        home, tmp = root / 'home', root / 'tmp'
        home.mkdir()
        tmp.mkdir()
        env = controlled_environment(base=base_env, overrides=overrides,
                                     home=home, tmp=tmp,
                                     timezone=timezone, locale=locale)
        yield Workspace(root, home, tmp, product, env)


def write_input(path, content, *, encoding='utf-8', mode=None):
    """Write exact text/bytes to path and return its absolute Path.

    Creates parent directories, without dedenting or normalizing text. Optional
    mode is applied after writing. I/O and encoding failures raise; no product
    is run and no exit status is synthesized.
    """
    target = _Path(path).absolute()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content.encode(encoding) if isinstance(content, str) else content)
    if mode is not None:
        target.chmod(mode)
    return target


def snapshot_bytes(paths):
    """Return {absolute Path: exact bytes} for explicit input paths.

    Missing/unreadable files raise, including an empty or invalid read source;
    snapshots are not compared here and convey no product status.
    """
    return {_Path(path).absolute(): _Path(path).read_bytes() for path in paths}


def resolve_executable(entrypoint, *, product_dir=None, env=None):
    """Return an absolute executable path or raise HelperError.

    Explicit relative paths resolve against product_dir/current cwd; bare names
    prefer a same-named executable in that directory, then the supplied PATH.
    No recursive build-layout search or installation is attempted. Package
    managers, if used by callers, must be supplied as absolute paths.
    """
    product = _Path.cwd() if product_dir is None else _Path(product_dir).resolve()
    name = _os.fspath(entrypoint)
    candidate = _Path(name)
    if not candidate.is_absolute():
        candidate = product / candidate
    if candidate.is_file() and _os.access(candidate, _os.X_OK):
        return str(candidate.resolve())
    if _os.sep not in name:
        found = _shutil.which(name, path=(env if env is not None else _os.environ).get('PATH', _os.defpath))
        if found:
            found_path = _Path(found)
            if not found_path.is_absolute():
                found_path = product / found_path
            if found_path.is_file() and _os.access(found_path, _os.X_OK):
                return str(found_path.resolve())
    raise HelperError(f'Executable unavailable: {name!r} (product directory {product})')


def run_cli(entrypoint, args=(), *, stdin=None, env=None, product_dir=None,
            timeout=30.0, encoding='utf-8'):
    """Return RunResult after fully consuming both output streams.

    entrypoint is an executable path/name; args is an argument sequence, never
    shell text. stdin is text/bytes; None sends EOF. env is a complete child
    environment (None inherits). No journal, --args-only or --now is inserted:
    callers explicitly select files/stdin, isolation and dates. Nonzero/signal
    exits are returned verbatim. Launch/decoding errors and elapsed timeouts
    raise HelperError with diagnostics; the process group is killed on timeout.
    All subprocess waits, including cleanup, are bounded.
    """
    if not _math.isfinite(timeout) or timeout <= 0:
        raise ValueError('timeout must be finite and positive')
    if isinstance(args, (str, bytes)):
        raise TypeError('args must be an argument sequence, not shell text')
    product = _Path.cwd() if product_dir is None else _Path(product_dir).resolve()
    executable = resolve_executable(entrypoint, product_dir=product, env=env)
    argv = (executable, *(str(arg) for arg in args))
    payload = stdin.encode(encoding) if isinstance(stdin, str) else stdin
    before = _datetime.now(_timezone.utc)
    try:
        process = _subprocess.Popen(argv, cwd=product, env=env,
                                    stdin=_subprocess.PIPE,
                                    stdout=_subprocess.PIPE,
                                    stderr=_subprocess.PIPE,
                                    start_new_session=True)
    except OSError as exc:
        raise HelperError(f'Cannot launch {argv!r} in {product}: {exc}') from exc
    try:
        out, err = process.communicate(payload, timeout=timeout)
    except BaseException as exc:
        try:
            _os.killpg(process.pid, _signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            out, err = process.communicate(timeout=2.0)
        except _subprocess.TimeoutExpired as cleanup:
            process.stdin.close() if process.stdin else None
            process.stdout.close() if process.stdout else None
            process.stderr.close() if process.stderr else None
            raise HelperError(f'Cleanup did not finish for {argv!r}; '
                              f'stdout={cleanup.output!r}; stderr={cleanup.stderr!r}') from exc
        if isinstance(exc, _subprocess.TimeoutExpired):
            raise HelperError(f'Timeout after {timeout}s: {argv!r}; '
                              f'stdout={out!r}; stderr={err!r}') from exc
        raise
    after = _datetime.now(_timezone.utc)
    try:
        return RunResult(argv, product, process.returncode,
                         out.decode(encoding), err.decode(encoding), before, after)
    except UnicodeError as exc:
        raise HelperError(f'Cannot decode {argv!r}; status={process.returncode}; '
                          f'stdout={out!r}; stderr={err!r}') from exc


def read_eval(text, parser):
    """Return parser(text), using the caller's complete scalar grammar.

    Pass stdout explicitly; no stripping, number scraping, empty-value guessing
    or exit-status interpretation occurs. parser must reject trailing/malformed
    input and may legitimately return an empty value. Parsing failures raise
    HelperError containing the raw text.
    """
    try:
        return parser(text)
    except Exception as exc:
        raise HelperError(f'Cannot parse scalar output: {text!r}') from exc


def read_template_records(text, parser):
    """Return a fully consumed list from caller-selected framed-field parser.

    parser receives the whole text and owns the explicit framing grammar for
    ordinary, continuation, group and total records. It must classify every
    input character and preserve empty fields. Iteration/parser failures raise
    HelperError with raw text; no status or output section is inferred here.
    """
    try:
        return list(parser(text))
    except Exception as exc:
        raise HelperError(f'Cannot parse framed output: {text!r}') from exc


def read_csv(text, *, columns=None, header=False, converters=None, **csv_options):
    """Return CSV rows as lists, or dicts when explicit columns/header exist.

    Uses the CSV parser, preserving quoted newlines and empty fields. columns
    defines the ordered schema for headerless output, or the exact expected
    header when header=True. converters maps named fields to parsing callables
    (e.g. independent_quantity). No accounting column order is guessed. Invalid
    CSV/width/header/conversion raises HelperError with raw text; status is not
    interpreted. Without a schema and header=False, rows remain string lists.
    """
    try:
        options = dict(csv_options)
        options['strict'] = True
        rows = list(_csv.reader(_io.StringIO(text, newline=''), **options))
        names = None if columns is None else list(columns)
        if header:
            if not rows:
                raise ValueError('CSV header missing')
            actual = rows.pop(0)
            if names is not None and actual != names:
                raise ValueError(f'Expected columns {names!r}, got {actual!r}')
            names = actual
        if names is None:
            if converters:
                raise ValueError('Named converters require columns')
            return rows
        if len(set(names)) != len(names):
            raise ValueError('Duplicate CSV column names')
        conversions = dict(converters or {})
        if conversions.keys() - set(names):
            raise ValueError('Converter names absent from schema')
        result = []
        for row in rows:
            if len(row) != len(names):
                raise ValueError(f'CSV record width {len(row)} != {len(names)}')
            record = dict(zip(names, row))
            for field, convert in conversions.items():
                record[field] = convert(record[field])
            result.append(record)
        return result
    except Exception as exc:
        raise HelperError(f'Cannot parse CSV: {text!r}; {exc}') from exc


def read_xml(text):
    """Return the XML root Element parsed from text/bytes.

    Preserves hierarchy and attribute/text semantics without choosing accounting
    paths or treating generated IDs as expected values. Callers select published
    paths directly. Malformed XML raises HelperError with raw output; no product
    status is interpreted and no missing-field fallback is supplied.
    """
    try:
        return _ET.fromstring(text)
    except Exception as exc:
        raise HelperError(f'Cannot parse XML: {text!r}') from exc


def resolve_xml_references(root, *, target_path, id_attribute,
                           reference_path, reference_attribute, namespaces=None):
    """Return (reference Element, target Element) pairs for explicit XML paths.

    IDs are used solely to resolve relationships, never as expected identities.
    Caller supplies the published paths and exact attribute names. Missing or
    duplicate IDs, missing attributes and dangling references raise HelperError;
    no exit status is interpreted. Empty selected paths produce empty lists,
    so required-path presence is a visible assertion in the feature test.
    """
    try:
        targets = {}
        for element in root.findall(target_path, namespaces):
            identity = element.attrib[id_attribute]
            if identity in targets:
                raise ValueError(f'Duplicate XML identity {identity!r}')
            targets[identity] = element
        return [(element, targets[element.attrib[reference_attribute]])
                for element in root.findall(reference_path, namespaces)]
    except Exception as exc:
        raise HelperError(f'Cannot resolve XML references: {exc}; '
                          f'XML={_ET.tostring(root, encoding="unicode")!r}') from exc


def independent_quantity(value):
    """Return an exact Fraction from finite decimal text, Decimal/int/Fraction.

    Accepts a signed decimal with optional exponent and a decimal point, never
    commodity decoration, grouping separators, float approximations or special
    values. Callers select numerical fields and their declared decimal grammar.
    Invalid values raise ValueError/TypeError; no product status is represented.
    """
    if isinstance(value, (_Fraction, int)) and not isinstance(value, bool):
        return _Fraction(value)
    if isinstance(value, str):
        if _re.fullmatch(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?', value) is None:
            raise ValueError(f'Not a finite decimal quantity: {value!r}')
        value = _Decimal(value)
    if not isinstance(value, _Decimal):
        raise TypeError('Quantity requires decimal text, Decimal, int or Fraction')
    if not value.is_finite():
        raise ValueError('Quantity must be finite')
    return _Fraction(value)


def precision_tolerance(decimal_places, *, units):
    """Return exact units * 10**(-decimal_places) as a Fraction.

    Both precision and tolerance units are supplied by the caller from the
    public rendering contract; no rounding rule or comparison is asserted.
    Invalid precision/units raise; no product status is represented.
    """
    if not isinstance(decimal_places, int) or isinstance(decimal_places, bool):
        raise TypeError('decimal_places must be an integer')
    return independent_quantity(units) * _Fraction(10) ** (-decimal_places)


def local_date_bracket(result, timezone):
    """Return (before_date, after_date) independently in caller's tzinfo.

    Uses RunResult's aware UTC instants and datetime's timezone conversion;
    timezone is a datetime tzinfo (fixed offsets require no external tz data).
    Does not mutate TZ, obtain dates from the product or infer an expected
    status. Invalid timezone/clock observations raise rather than return None.
    """
    if timezone is None:
        raise ValueError('An explicit child timezone is required')
    if result.before.tzinfo is None or result.after.tzinfo is None:
        raise ValueError('Clock brackets must be timezone aware')
    if result.after < result.before:
        raise HelperError('Wall clock moved backwards during observation')
    return (result.before.astimezone(timezone).date(),
            result.after.astimezone(timezone).date())


def quantity_records(records, columns):
    """Parse caller-identified decimal columns, preserving all other fields.

    Column positions come from the caller's published template or schema; no
    field type is inferred from the returned text. No tolerance is introduced.
    """
    return [[independent_quantity(value) if i in columns else value
             for i, value in enumerate(row)] for row in records]
