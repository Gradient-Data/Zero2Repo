# feature: F00
"""Shared public-CLI and Git fixture machinery; no product expectations.

Resolve launchers before entering fixture repositories. Product invocations run
in the caller's explicit working repository, never in the tests directory.
Output grammars awaiting a public contract must be supplied by the caller;
this module deliberately supplies no speculative diagnostic categories.
All subprocess waits are bounded. Normal product refusals remain Result values;
launch, signal, timeout, decoding, parsing, and failed Git observations raise.
"""

import dataclasses as _dc
import json as _json
import os as _os
import pathlib as _pathlib
import re as _re
import shutil as _shutil
import signal as _signal
import stat as _stat
import subprocess as _subprocess
import sys as _sys
import tempfile as _tempfile
import tomllib as _tomllib
from contextlib import contextmanager as _contextmanager


class HelperError(RuntimeError):
    """Machinery/observation failure; raised, never returned as product output."""


@_dc.dataclass(frozen=True)
class Result:
    """Captured argv, cwd, normal exit code, and exact output bytes.

    Nonzero normal exits are data. Signals/timeouts/launch failures raise before
    a Result is created. Text properties decode UTF-8 strictly and may raise.
    """

    args: tuple
    cwd: _pathlib.Path
    returncode: int
    stdout_bytes: bytes
    stderr_bytes: bytes

    @property
    def stdout(self):
        """Return UTF-8 stdout; decoding errors raise, regardless of exit code."""
        return self.stdout_bytes.decode('utf-8')

    @property
    def stderr(self):
        """Return UTF-8 stderr; decoding errors raise, regardless of exit code."""
        return self.stderr_bytes.decode('utf-8')

    def diagnostics(self):
        """Return debugging text including both channels and the normal status."""
        return (f'argv={self.args!r}\ncwd={self.cwd}\nexit={self.returncode}\n'
                f'stdout={self.stdout_bytes!r}\nstderr={self.stderr_bytes!r}')


def resolve_launcher(entry, *, base_dir=None, search_path=None):
    """Return an absolute executable argv tuple for a caller-selected entry.

    A string/path means one executable, never a shell command. Relative paths
    resolve against base_dir (default current product directory); bare names
    use search_path or PATH. Missing/non-executable entries raise HelperError.
    Remaining vector elements are retained verbatim, with no subprocess run.
    """
    vector = [entry] if isinstance(entry, (str, _os.PathLike)) else list(entry)
    if not vector:
        raise HelperError('empty launcher')
    name = _os.fspath(vector[0])
    base = _pathlib.Path(base_dir or _os.getcwd()).resolve()
    if '/' in name:
        candidate = _pathlib.Path(name)
        candidate = candidate if candidate.is_absolute() else base / candidate
    else:
        found = _shutil.which(name, path=search_path)
        if found is None:
            raise HelperError(f'executable not found: {name!r}')
        candidate = _pathlib.Path(found)
        if not candidate.is_absolute():
            candidate = base / candidate
    candidate = candidate.resolve()
    if not candidate.is_file() or not _os.access(candidate, _os.X_OK):
        raise HelperError(f'not an executable file: {candidate}')
    return (str(candidate), *(str(arg) for arg in vector[1:]))


def isolated_env(home, *, overrides=None, inherit=None):
    """Return an environment with isolated HOME/XDG/Git config and no pager.

    Creates home/config directories. Removes inherited Git routing, identity,
    editor and signing environment so fixtures select these explicitly. None
    override values remove variables. Filesystem errors raise; no process runs.
    """
    env = dict(_os.environ if inherit is None else inherit)
    for key in list(env):
        if key.startswith('GIT_') or key in ('EDITOR', 'VISUAL', 'GNUPGHOME'):
            del env[key]
    home = _pathlib.Path(home).resolve()
    home.mkdir(parents=True, exist_ok=True)
    xdg = home / 'config'
    xdg.mkdir(exist_ok=True)
    env.update(HOME=str(home), XDG_CONFIG_HOME=str(xdg),
               GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=_os.devnull,
               GIT_TERMINAL_PROMPT='0', GIT_PAGER='cat', PAGER='cat',
               LC_ALL='C', TZ='UTC', NO_COLOR='1', TERM='dumb')
    for key, value in (overrides or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = str(value)
    return env


def run(argv, *, cwd, env=None, input=None, timeout=30, user=None, group=None):
    """Return Result for a complete explicit argv in the supplied working dir.

    Bytes or UTF-8 text input is closed after delivery; omitted input means EOF.
    env, when supplied, is the complete environment. Normal nonzero exits are
    retained. Launch failures, signals and timeouts raise HelperError with output.
    A new process group permits bounded timeout cleanup of editors/hooks too.
    Optional numeric user/group use Linux credential dropping (no sudo); the
    caller must provide traversable directories and appropriate ownership.
    """
    if timeout <= 0:
        raise ValueError('timeout must be positive')
    if isinstance(argv, (str, _os.PathLike)):
        raise TypeError('run requires an argv sequence, not a shell string')
    args = tuple(_os.fspath(a) for a in argv)
    if not args:
        raise ValueError('empty argv')
    directory = _pathlib.Path(cwd).resolve()
    payload = input.encode('utf-8') if isinstance(input, str) else input
    credentials = {}
    if user is not None:
        credentials.update(user=user, extra_groups=[])
    if group is not None:
        credentials['group'] = group
    try:
        proc = _subprocess.Popen(args, cwd=directory, env=env,
                                 stdin=_subprocess.PIPE, stdout=_subprocess.PIPE,
                                 stderr=_subprocess.PIPE, start_new_session=True,
                                 **credentials)
    except (OSError, ValueError) as exc:
        raise HelperError(f'cannot launch {args!r} in {directory}: {exc}') from exc
    try:
        out, err = proc.communicate(payload, timeout=timeout)
    except _subprocess.TimeoutExpired as exc:
        try:
            _os.killpg(proc.pid, _signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            out, err = proc.communicate(timeout=5)
        except _subprocess.TimeoutExpired:
            proc.stdout.close()
            proc.stderr.close()
            raise HelperError(f'timeout and incomplete cleanup: {args!r}; '
                              f'stdout={exc.output!r}; stderr={exc.stderr!r}') from exc
        raise HelperError(f'timeout ({timeout}s): {args!r} in {directory}; '
                          f'stdout={out!r}; stderr={err!r}') from exc
    result = Result(args, directory, proc.returncode, out, err)
    if result.returncode < 0:
        raise HelperError('process terminated by signal\n' + result.diagnostics())
    return result


class CLI:
    """Bound launcher and working repository; invocations return raw Results.

    Construction resolves the executable or raises. No product success or
    refusal is interpreted; every invocation retains both output channels.
    """

    def __init__(self, entry, *, cwd, env=None, timeout=30, base_dir=None):
        """Bind a caller-selected launcher, explicit cwd, environment and bound."""
        self.launcher = resolve_launcher(entry, base_dir=base_dir)
        self.cwd = _pathlib.Path(cwd).resolve()
        self.env = None if env is None else dict(env)
        self.timeout = timeout

    def __call__(self, *args, config=None, input=None, timeout=None,
                 user=None, group=None):
        """Return Result; optional --config is passed explicitly, without retry.

        Normal refusals remain data; machinery failures raise HelperError.
        The config path is absolute and resolved relative to this CLI's cwd.
        """
        prefix = []
        if config is not None:
            path = _pathlib.Path(config)
            if not path.is_absolute():
                path = self.cwd / path
            prefix = ['--config', str(path.resolve())]
        return run((*self.launcher, *prefix, *args), cwd=self.cwd, env=self.env,
                   input=input, timeout=self.timeout if timeout is None else timeout,
                   user=user, group=group)


def git(repo, *args, env=None, input=None, timeout=30):
    """Return a successful raw Git Result; any Git nonzero status raises.

    Git is an independent fixture/observation tool. Use run directly to examine
    intentional failing Git commands; this reader never treats errors as absence.
    """
    launcher = resolve_launcher('git')
    result = run((*launcher, *args), cwd=repo, env=env, input=input, timeout=timeout)
    if result.returncode:
        raise HelperError('Git observation/setup failed\n' + result.diagnostics())
    return result


@_contextmanager
def temporary_directory(*, parent=None, prefix='fixture-'):
    """Yield a temporary absolute Path and remove it on exit; IO errors raise.

    No process runs; parent is caller-selected, never inferred from test files.
    """
    with _tempfile.TemporaryDirectory(dir=parent, prefix=prefix) as directory:
        yield _pathlib.Path(directory).resolve()


def write_file(path, content, *, executable=False):
    """Return absolute path after writing exact bytes or UTF-8 text.

    Creates parents; executable=True adds execute bits. Filesystem errors raise;
    there is no product status and no content expectation is imposed.
    """
    path = _pathlib.Path(path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = content.encode('utf-8') if isinstance(content, str) else content
    path.write_bytes(data)
    if executable:
        path.chmod(path.stat().st_mode | 0o111)
    return path


def write_config(path, text):
    """Write caller-authored valid TOML and return its absolute selected path.

    Parses before writing, with no policy/key defaults. TOML/IO errors raise.
    Use write_file for intentionally malformed configuration fixtures.
    """
    _tomllib.loads(text)
    return write_file(path, text)


def read_toml(path):
    """Return parsed TOML file data; IO/parse errors raise, never imply absence."""
    with _pathlib.Path(path).open('rb') as stream:
        return _tomllib.load(stream)


def read_json(source):
    """Return JSON decoded from text/bytes; malformed input raises.

    Pass file contents explicitly. Missing keys and null stay distinct; no
    status, channel selection, or product success interpretation is performed.
    """
    return _json.loads(source)


def output_json(result, *, channel='stdout'):
    """Decode one selected channel as JSON; nonzero/invalid channel/JSON raises.

    Used with caller-selected JSON-emitting Tera templates; does not guess a
    JSON substring or infer missing template keys. Result retains raw output.
    """
    if channel not in ('stdout', 'stderr'):
        raise ValueError('channel must be stdout or stderr')
    if result.returncode:
        raise HelperError('JSON-producing invocation failed\n' + result.diagnostics())
    try:
        return read_json(getattr(result, channel))
    except (ValueError, UnicodeError) as exc:
        raise HelperError('cannot decode JSON\n' + result.diagnostics()) from exc


def init_repo(path, *, home, name='Fixture Author', email='fixture@example.invalid',
              branch='main', date='2001-01-01T00:00:00+0000'):
    """Return (repository Path, isolated env) after creating an unborn Git repo.

    Sets local identity, branch and deterministic author/committer dates; makes
    no commits and writes no product config. Setup/IO/Git failures raise.
    """
    repo = _pathlib.Path(path).resolve()
    repo.mkdir(parents=True, exist_ok=True)
    env = isolated_env(home, overrides={'GIT_AUTHOR_DATE': date,
                                      'GIT_COMMITTER_DATE': date})
    git(repo, 'init', '--initial-branch', branch, env=env)
    for key, value in [('user.name', name), ('user.email', email),
                       ('commit.gpgSign', 'false'), ('tag.gpgSign', 'false')]:
        git(repo, 'config', '--local', key, value, env=env)
    return repo, env


def fixture_commit(repo, message, *, files=None, env=None, date=None,
                   allow_empty=False):
    """Return full new commit identity from independent Git commit creation.

    Writes/stages only supplied files (None deletes a path); existing staged
    bytes stay staged. date optionally overrides both Git dates. Failures raise.
    """
    for name, data in (files or {}).items():
        path = _pathlib.Path(repo) / name
        if data is None:
            path.unlink()
        else:
            write_file(path, data)
        git(repo, 'add', '--', name, env=env)
    commit_env = dict(_os.environ if env is None else env)
    if date is not None:
        commit_env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    flags = ['--allow-empty'] if allow_empty else []
    git(repo, '-c', 'commit.gpgSign=false', 'commit', *flags, '-F', '-',
        env=commit_env, input=message)
    return git(repo, 'rev-parse', '--verify', 'HEAD', env=env).stdout.strip()


def fixture_tag(repo, name, *, target='HEAD', message=None, env=None):
    """Create an independent lightweight/annotated Git tag; return None.

    message selects annotation; no signing or overwrite is requested. Any
    setup error raises, including an existing tag or invalid target.
    """
    args = ['tag']
    if message is not None:
        args.extend(['-a', '-m', message])
    git(repo, *args, name, target, env=env)


def add_worktree(repo, path, *, branch, start='HEAD', env=None):
    """Return linked worktree Path after Git creates branch at start; errors raise.

    Caller owns cleanup (normally via a temporary fixture root); no commit or
    product invocation occurs and existing branches are not overwritten.
    """
    path = _pathlib.Path(path).resolve()
    git(repo, 'worktree', 'add', '-b', branch, str(path), start, env=env)
    return path


def staged_and_working(repo, path, staged, working, *, env=None):
    """Return saved (staged bytes, working bytes) after preparing their contrast.

    Stages the first content with Git, then writes the second without staging.
    IO/Git failures raise; no product rule or expected committed tree is assumed.
    """
    destination = _pathlib.Path(repo) / path
    write_file(destination, staged)
    saved_staged = destination.read_bytes()
    git(repo, 'add', '--', path, env=env)
    write_file(destination, working)
    return saved_staged, destination.read_bytes()


def refs(repo, *, env=None):
    """Return refname -> (full object id, object type) via for-each-ref.

    Empty refs yield {}; all Git/format errors raise. Annotated tags retain
    their tag-object identities instead of silently peeling to commits.
    """
    text = git(repo, 'for-each-ref', '--format=%(refname)%00%(objectname)%00%(objecttype)',
               env=env).stdout
    result = {}
    for line in text.splitlines():
        name, oid, kind = line.split('\0')
        result[name] = (oid, kind)
    return result


def head(repo, *, env=None):
    """Return full HEAD identity or None for a verified unborn symbolic branch.

    Detached HEAD resolves directly. Only a missing symbolic branch ref maps
    to None; malformed repositories and every other Git query failure raise.
    """
    symbolic = run((*resolve_launcher('git'), 'symbolic-ref', '-q', 'HEAD'),
                   cwd=repo, env=env)
    if symbolic.returncode == 0:
        name = symbolic.stdout.rstrip('\n')
        observed = refs(repo, env=env)
        if name not in observed:
            return None
    elif symbolic.returncode != 1:
        raise HelperError('cannot read symbolic HEAD\n' + symbolic.diagnostics())
    return git(repo, 'rev-parse', '--verify', 'HEAD', env=env).stdout.strip()


def commit_object(repo, revision='HEAD', *, env=None):
    """Return raw commit headers, parents, tree, and exact message bytes.

    Parses Git's commit-object header/body delimiter, including continuation
    headers such as signatures. Unknown revisions/wrong object types raise.
    No Conventional Commit validation or product-derived expectation occurs.
    """
    oid = git(repo, 'rev-parse', '--verify', revision + '^{commit}', env=env).stdout.strip()
    raw = git(repo, 'cat-file', 'commit', oid, env=env).stdout_bytes
    header, message = raw.split(b'\n\n', 1)
    headers = []
    for line in header.split(b'\n'):
        if line.startswith(b' '):
            key, value = headers[-1]
            headers[-1] = (key, value + b'\n' + line)
        else:
            key, value = line.split(b' ', 1)
            headers.append((key, value))
    trees = [v.decode('ascii') for k, v in headers if k == b'tree']
    if len(trees) != 1:
        raise HelperError(f'cannot read unique tree from {oid}')
    return {'oid': oid, 'headers': tuple(headers), 'tree': trees[0],
            'parents': tuple(v.decode('ascii') for k, v in headers if k == b'parent'),
            'message': message, 'raw': raw}


def tree_entries(repo, revision='HEAD', *, env=None):
    """Return recursive Git tree entries keyed by losslessly decoded paths.

    Values are (mode, object type, full object id); NUL records preserve tabs
    and newlines in filenames. Invalid revisions/Git/format errors raise.
    """
    raw = git(repo, 'ls-tree', '-r', '-z', '--full-tree', revision, env=env).stdout_bytes
    result = {}
    for entry in raw.split(b'\0'):
        if entry:
            meta, path = entry.split(b'\t', 1)
            mode, kind, oid = meta.decode('ascii').split(' ')
            result[_os.fsdecode(path)] = (mode, kind, oid)
    return result


def index_entries(repo, *, env=None):
    """Return ordered (path, mode, oid, stage) index records using NUL framing.

    Includes unmerged stages; an empty index yields (). Git/format errors raise.
    """
    raw = git(repo, 'ls-files', '--stage', '-z', env=env).stdout_bytes
    entries = []
    for entry in raw.split(b'\0'):
        if entry:
            meta, path = entry.split(b'\t', 1)
            mode, oid, stage = meta.decode('ascii').split(' ')
            entries.append((_os.fsdecode(path), mode, oid, int(stage)))
    return tuple(entries)


def blob(repo, object_spec, *, env=None):
    """Return exact Git blob bytes (e.g. HEAD:path or :path); all errors raise."""
    return git(repo, 'cat-file', 'blob', object_spec, env=env).stdout_bytes


def stashes(repo, *, env=None):
    """Return stash identities in reflog order; no stashes yield ().

    Uses Git's explicit %H format, not display descriptions. Query errors raise.
    """
    return tuple(git(repo, 'stash', 'list', '--format=%H', env=env).stdout.splitlines())


def worktree_files(repo):
    """Return all working file bytes/modes and symlink targets, excluding .git.

    Includes ignored/untracked files and empty directories. Symlinks are not
    followed. Filesystem errors and unsupported file kinds raise; no process runs.
    """
    root = _pathlib.Path(repo).resolve()
    result = {}
    for directory, dirs, files in _os.walk(root, followlinks=False, onerror=_raise_io):
        dirs[:] = sorted(d for d in dirs if d != '.git')
        for name in sorted(dirs + files):
            if name == '.git':
                continue
            path = _pathlib.Path(directory) / name
            mode = path.lstat().st_mode
            key = str(path.relative_to(root))
            if _stat.S_ISLNK(mode):
                result[key] = ('symlink', _stat.S_IMODE(mode), _os.readlink(path))
            elif _stat.S_ISREG(mode):
                result[key] = ('file', _stat.S_IMODE(mode), path.read_bytes())
            elif _stat.S_ISDIR(mode):
                result[key] = ('directory', _stat.S_IMODE(mode))
            else:
                raise HelperError(f'unsupported fixture file kind: {path}')
    return result


def _raise_io(exc):
    raise exc


def snapshot(repo, *, env=None):
    """Return comparable refs, HEAD, staged entries, files, status and stashes.

    Staged entries retain paths, modes, object identities and conflict stages.
    Git observations raise on errors. No equality assertion is made.
    """
    identity = head(repo, env=env)
    # status may refresh index metadata, so disable optional locks explicitly.
    status = git(repo, '--no-optional-locks', 'status', '--porcelain=v1', '-z',
                 '--untracked-files=all', env=env).stdout_bytes
    attachment = run((*resolve_launcher('git'), 'symbolic-ref', '-q', 'HEAD'),
                     cwd=repo, env=env)
    if attachment.returncode not in (0, 1):
        raise HelperError('cannot read symbolic HEAD\n' + attachment.diagnostics())
    return {'head': identity,
            'head_attachment': (attachment.stdout.rstrip('\n')
                                if attachment.returncode == 0 else None),
            'refs': refs(repo, env=env), 'index': index_entries(repo, env=env),
            'files': worktree_files(repo),
            'status': status, 'stashes': stashes(repo, env=env)}


def labeled_fields(result, *, channel, labels):
    """Return selected exact 'Label: value' fields as ordered value tuples.

    labels is supplied by the published shell's consumer. Omitted labels remain
    absent, repeated labels remain repeated, and explanatory lines are ignored.
    No required field, diagnostic kind, or exit status is asserted. Invalid
    channel/decoding raises; Result retains the complete original output.
    """
    if channel not in ('stdout', 'stderr'):
        raise ValueError('channel must be stdout or stderr')
    selected = set(labels)
    values = {}
    for line in getattr(result, channel).splitlines():
        label, separator, value = line.partition(':')
        if separator and label in selected:
            values.setdefault(label, []).append(value.lstrip())
    return {key: tuple(items) for key, items in values.items()}


def parse_records(result, *, channel, pattern):
    """Return ordered named captures from a caller-published text record grammar.

    Intended for CLI summary/log/violation/target/prompt forms, never JSON,
    TOML or Markdown. pattern is a compiled regex or regex text with named
    captures; it must encode the public grammar, not explanatory prose guesses.
    Unmatched text is retained in Result, not treated as successful records.
    Status is untouched. Invalid patterns/channels/decoding raise.
    """
    if channel not in ('stdout', 'stderr'):
        raise ValueError('channel must be stdout or stderr')
    grammar = _re.compile(pattern) if isinstance(pattern, str) else pattern
    if not grammar.groupindex:
        raise ValueError('record grammar must have named captures')
    return tuple(match.groupdict() for match in grammar.finditer(getattr(result, channel)))


def parse_markdown(text):
    """Return markdown_it tokens for caller-selected changelog Markdown.

    Headings, nested scope groups, entries, text, code identities and links keep
    their original sequence and nesting. Callers inspect semantic tokens rather
    than lines/positions; no type order, identifier length or required entry is
    imposed here. Missing parser/parse errors raise; no process status is read.
    """
    from markdown_it import MarkdownIt
    return MarkdownIt('commonmark').parse(text)


def markdown_blocks(text):
    """Return ordered Markdown headings and list-item records with token detail.

    Each record preserves heading ancestry, list nesting, inline token kinds,
    text, code spans and link destinations for scope/identity/package readers.
    Inline token semantics are preserved without guessing product entry syntax.
    Parser errors raise; empty input returns (). No behavior is asserted.
    """
    tokens = parse_markdown(text)
    headings = []
    items = []
    records = []
    pending_heading = None
    for token in tokens:
        if token.type == 'heading_open':
            pending_heading = int(token.tag[1:])
        elif token.type == 'list_item_open':
            items.append([])
        elif token.type == 'inline':
            children = tuple({'type': t.type, 'content': t.content,
                              'attrs': dict(t.attrs or {})} for t in (token.children or []))
            if pending_heading is not None:
                while headings and headings[-1][0] >= pending_heading:
                    headings.pop()
                headings.append((pending_heading, token.content))
                records.append({'kind': 'heading', 'headings': tuple(headings),
                                'inline': children, 'text': token.content})
                pending_heading = None
            elif items:
                record = {'kind': 'entry', 'headings': tuple(headings),
                          'depth': len(items), 'inline': children,
                          'text': token.content}
                records.append(record)
                items[-1].append(record)
        elif token.type == 'list_item_close':
            items.pop()
    return tuple(records)


def executable_program(path, body, *, interpreter=None):
    """Return executable path for caller-authored local program source.

    Default interpreter is this Python's absolute executable. Supply an absolute
    alternate interpreter for shell bodies. Source is written unchanged after a
    shebang; IO/invalid interpreter errors raise. Does not execute the program.
    """
    interpreter = str(interpreter or _sys.executable)
    if not _pathlib.Path(interpreter).is_absolute() or '\n' in interpreter or ' ' in interpreter:
        raise ValueError('interpreter must be a single absolute shebang path')
    return write_file(path, '#!' + interpreter + '\n' + body, executable=True)


def editor_program(path, *, replacement, completed, capture=None):
    """Return executable editor replacing its last argv file with exact bytes.

    Writes optional original-content capture and a JSON completion record only
    after replacement. Files are explicit absolute paths. Program failures yield
    a nonzero editor status; run/CLI retain product output and bound the wait.
    No cancellation content or product exit outcome is built in.
    """
    data = replacement.encode('utf-8') if isinstance(replacement, str) else replacement
    completed = str(_pathlib.Path(completed).resolve())
    capture = None if capture is None else str(_pathlib.Path(capture).resolve())
    body = ('import json, pathlib, sys\n'
            'target = pathlib.Path(sys.argv[-1])\n'
            f'capture = {capture!r}\n'
            'if capture is not None:\n'
            '    pathlib.Path(capture).write_bytes(target.read_bytes())\n'
            f'target.write_bytes({data!r})\n'
            f'pathlib.Path({completed!r}).write_text(json.dumps('
            '{"argv": sys.argv[1:], "completed": True}), encoding="utf-8")\n')
    return executable_program(path, body)


def hook_program(path, *, record, captures=None, stdout='', stderr='', exit_code=0):
    """Return executable hook recording argv/cwd and exact selected file bytes.

    captures maps caller-selected labels to explicit paths. Missing files and IO
    errors fail the hook, never masquerade as captured content. JSON records are
    appended after captures; requested streams and normal exit_code are emitted.
    No hook order, working directory, or release expectation is asserted.
    """
    if not isinstance(exit_code, int) or not 0 <= exit_code <= 255:
        raise ValueError('exit_code must be an integer in 0..255')
    record = str(_pathlib.Path(record).resolve())
    captures = {label: str(_pathlib.Path(source).resolve())
                for label, source in (captures or {}).items()}
    body = ('import base64, json, os, pathlib, sys\n'
            f'sources = {captures!r}\n'
            'data = {name: base64.b64encode(pathlib.Path(source).read_bytes()).decode("ascii")\n'
            '        for name, source in sources.items()}\n'
            f'with open({record!r}, "a", encoding="utf-8") as stream:\n'
            '    stream.write(json.dumps({"argv": sys.argv[1:], "cwd": os.getcwd(),\n'
            '                             "captures_base64": data}) + "\\n")\n'
            f'sys.stdout.write({stdout!r})\n'
            f'sys.stderr.write({stderr!r})\n'
            f'sys.exit({exit_code!r})\n')
    return executable_program(path, body)
