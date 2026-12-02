# feature: F01
"""Acceptance checks for database files and handle lifetime."""

import pytest

from _helpers import start_process
from F01_helpers import f01_call, f01_database_caller, f01_assert_contents


@pytest.fixture(scope="module")
def file_caller():
    with f01_database_caller() as caller:
        yield caller


def test_create_initializes_and_preserves(file_caller, tmp_path):
    for initial_state in ("missing", "empty"):
        path = tmp_path / initial_state
        if initial_state == "empty":
            path.touch()
        initial, written = f01_call(file_caller, "initialize", path)
        assert initial == {"initial_tables": []}
        f01_assert_contents(written)
        f01_assert_contents(f01_call(file_caller, "create_snapshot", path)[0])
        f01_assert_contents(f01_call(file_caller, "open_snapshot", path)[0])
        f01_assert_contents(f01_call(file_caller, "extend", path)[0], extended=True)
        f01_assert_contents(f01_call(file_caller, "create_snapshot", path)[0], extended=True)


def test_open_and_create_refuse_invalid_storage(file_caller, tmp_path):
    missing = tmp_path / "missing"
    assert f01_call(file_caller, "open_outcome", missing) == [
        {"result": "Storage/Io", "kind": "NotFound"},
    ]
    assert not missing.exists()
    invalid_inputs = (
        ("empty", b""),
        ("plain", b"ordinary non-database contents\n"),
        ("nonempty_zero_bytes", bytes(16384)),
    )
    for name, original in invalid_inputs:
        path = tmp_path / name
        path.write_bytes(original)
        assert f01_call(file_caller, "open_outcome", path) == [
            {"result": "Storage/Io", "kind": "InvalidData"},
        ]
        assert path.read_bytes() == original
        if original:
            assert f01_call(file_caller, "create_outcome", path) == [
                {"result": "Storage/Io", "kind": "InvalidData"},
            ]
            assert path.read_bytes() == original


def test_readonly_inspects_without_changes(file_caller, tmp_path):
    path = tmp_path / "readonly"
    _, written = f01_call(file_caller, "initialize", path)
    f01_assert_contents(written)
    original = path.read_bytes()
    # Read-only access must also preserve storage when write permission exists.
    f01_assert_contents(f01_call(file_caller, "readonly_snapshot", path)[0])
    assert path.read_bytes() == original
    path.chmod(0o444)
    try:
        # Verify the actual identity cannot open this storage for writing.
        with pytest.raises(PermissionError):
            with path.open("r+b"):
                pass
        f01_assert_contents(f01_call(file_caller, "readonly_snapshot", path)[0])
        f01_assert_contents(f01_call(file_caller, "readonly_snapshot", path)[0])
    finally:
        path.chmod(0o600)
    assert path.read_bytes() == original
    f01_assert_contents(f01_call(file_caller, "open_snapshot", path)[0])


def test_filesystem_permission_failures_are_storage_errors(file_caller, tmp_path):
    path = tmp_path / "accessible"
    _, written = f01_call(file_caller, "initialize", path)
    f01_assert_contents(written)
    f01_assert_contents(f01_call(file_caller, "open_snapshot", path)[0])
    path.chmod(0)
    try:
        with pytest.raises(PermissionError):
            with path.open("rb"):
                pass
        for command in ("open_outcome", "create_outcome"):
            assert f01_call(file_caller, command, path) == [
                {"result": "Storage/Io", "kind": "PermissionDenied"},
            ]
    finally:
        path.chmod(0o600)
    f01_assert_contents(f01_call(file_caller, "open_snapshot", path)[0])
    directory = tmp_path / "creation"
    directory.mkdir()
    baseline = directory / "baseline"
    f01_assert_contents(f01_call(file_caller, "initialize", baseline)[1])
    directory.chmod(0o555)
    try:
        with pytest.raises(PermissionError):
            with (directory / "os_probe").open("wb"):
                pass
        assert f01_call(file_caller, "create_outcome", directory / "new") == [
            {"result": "Storage/Io", "kind": "PermissionDenied"},
        ]
    finally:
        directory.chmod(0o700)


def test_releasing_writer_releases_file_claim(file_caller, tmp_path):
    path = tmp_path / "lifetime"
    f01_assert_contents(f01_call(file_caller, "initialize", path)[1])
    # The contender is a separate process, so process-local registries cannot
    # stand in for the file claim. No write transaction survives the release.
    with start_process([file_caller, "hold", path]) as holder:
        f01_assert_contents(holder.read_json())
        assert f01_call(file_caller, "open_outcome", path) == [
            {"result": "DatabaseAlreadyOpen"},
        ]
        assert f01_call(file_caller, "create_outcome", path) == [
            {"result": "DatabaseAlreadyOpen"},
        ]
        holder.send_json("release")
        assert holder.read_json() == {"released": True}
        # Reopen while the holder process still exists; it released the handle.
        f01_assert_contents(f01_call(file_caller, "open_snapshot", path)[0])
        holder.send_json("finish")
        result = holder.wait()
        assert result.returncode == 0, result
    f01_assert_contents(f01_call(file_caller, "readonly_snapshot", path)[0])
