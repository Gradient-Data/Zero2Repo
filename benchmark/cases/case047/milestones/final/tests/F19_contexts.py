# feature: F19
"""Python database and write-context acceptance checks."""

import os
from pathlib import Path
import shutil

import pytest

from _helpers import cargo_build, product_directory, run_python as _run_python
from F01_helpers import f01_assert_contents, f01_call, f01_database_caller


def run_python(source, *args, **kwargs):
    result = _run_python(source + "\nprint('F19 caller completed')\n", *args, **kwargs)
    assert result.returncode == 0, result
    assert b"F19 caller completed" in result.stdout.splitlines(), result
    return result


@pytest.fixture(scope="module", autouse=True)
def python_extension(tmp_path_factory):
    directory = tmp_path_factory.mktemp("python-extension")
    candidate = directory / "candidate"
    shutil.copytree(product_directory(), candidate,
                    ignore=shutil.ignore_patterns(".git", "target", "__pycache__"))
    cargo = shutil.which("cargo")
    assert cargo is not None, "cargo executable not found"
    build = cargo_build(
        candidate / "crates/velnora-python/Cargo.toml",
        cargo=cargo, target_dir=directory / "target", timeout=600,
    )
    assert build.process.returncode == 0, build.process
    artifacts = build.artifacts("velnora", crate_type="cdylib")
    files = [Path(name) for artifact in artifacts for name in artifact["filenames"]
             if name.endswith(".so")]
    assert len(files) == 1, f"expected one Python extension artifact: {files!r}"
    extension = directory / "velnora.so"
    shutil.copyfile(files[0], extension)
    previous = os.environ.get("PYTHONPATH")
    os.environ["PYTHONPATH"] = str(directory)
    try:
        result = run_python(
            "import pathlib, velnora, sys; assert pathlib.Path(velnora.__file__).resolve() == pathlib.Path(sys.argv[1]).resolve()",
            [extension],
        )
        assert result.returncode == 0, result
        yield
    finally:
        if previous is None:
            del os.environ["PYTHONPATH"]
        else:
            os.environ["PYTHONPATH"] = previous


@pytest.fixture(scope="module")
def file_caller():
    with f01_database_caller() as caller:
        yield caller


def test_python_create_and_preserve(file_caller, tmp_path):
    for state in ("missing", "empty"):
        path = tmp_path / state
        if state == "empty":
            path.touch()
        result = run_python("import velnora, sys; velnora.Database.create(sys.argv[1])", [path])
        assert result.returncode == 0, result
        # Opening refuses missing or empty files, so this observes the creation.
        assert f01_call(file_caller, "open_outcome", path) == [{"result": "ok"}]
        initial, seeded = f01_call(file_caller, "initialize", path)
        assert initial == {"initial_tables": []}
        f01_assert_contents(seeded)
        result = run_python("import velnora, sys; velnora.Database.create(sys.argv[1])", [path])
        assert result.returncode == 0, result
        f01_assert_contents(f01_call(file_caller, "open_snapshot", path)[0])
    invalid = tmp_path / "invalid"
    invalid.write_bytes(b"ordinary non-database contents\n")
    result = run_python('''
import velnora, sys
try:
    velnora.Database.create(sys.argv[1])
except velnora.StorageError:
    pass
else:
    raise AssertionError("invalid database accepted")
''', [invalid])
    assert result.returncode == 0, result


def test_context_completion_and_exception(tmp_path):
    result = run_python('''
import velnora, sys
db = velnora.Database.create(sys.argv[1])
with db.begin_write():
    pass
original = RuntimeError("caller exception")
try:
    with db.begin_write():
        raise original
except RuntimeError as caught:
    assert caught is original
else:
    raise AssertionError("caller exception suppressed")
with db.begin_write():
    pass
''', [tmp_path / "contexts"])
    assert result.returncode == 0, result
    result = run_python('''
import os, velnora, resource, signal, sys
db = velnora.Database.create(sys.argv[1])
with db.begin_write():
    pass
denied_writes = []
previous_handler = signal.signal(signal.SIGXFSZ, lambda *_: denied_writes.append(True))
previous_limit = resource.getrlimit(resource.RLIMIT_FSIZE)
reported = False
try:
    with db.begin_write():
        resource.setrlimit(resource.RLIMIT_FSIZE, (0, previous_limit[1]))
except velnora.StorageError:
    reported = True
finally:
    resource.setrlimit(resource.RLIMIT_FSIZE, previous_limit)
    signal.signal(signal.SIGXFSZ, previous_handler)
# Empty transactions may complete without writing. If the operating system
# actually refused a write, finalization must expose the storage failure.
assert reported or not denied_writes, "storage failure not reported"
''', [tmp_path / "limited"])
    assert result.returncode == 0, result


def test_transaction_retains_and_releases_database(tmp_path):
    result = run_python('''
import velnora, sys
path = sys.argv[1]
for finish in ("complete", "release"):
    txn = velnora.Database.create(path).begin_write()
    try:
        velnora.Database.create(path)
    except velnora.DatabaseAlreadyOpen:
        pass
    else:
        raise AssertionError("live transaction did not retain database")
    if finish == "complete":
        with txn:
            pass
        db = velnora.Database.create(path)
        with db.begin_write():
            pass
        del db
        assert txn is not None
    else:
        del txn
        db = velnora.Database.create(path)
        with db.begin_write():
            pass
        del db
''', [tmp_path / "lifetime"], timeout=30)
    assert result.returncode == 0, result


def test_reentry_is_refused(tmp_path):
    result = run_python('''
import velnora, sys
db = velnora.Database.create(sys.argv[1])
txn = db.begin_write()
with txn:
    try:
        with txn:
            raise AssertionError("nested entry succeeded")
    except velnora.TransactionError:
        pass
try:
    with txn:
        raise AssertionError("finalized entry succeeded")
except velnora.TransactionError:
    pass
else:
    raise AssertionError("finalized entry accepted")
with db.begin_write():
    pass
''', [tmp_path / "reentry"])
    assert result.returncode == 0, result
