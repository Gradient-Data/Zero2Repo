# feature: F07
"""Snapshot isolation, thread sharing, retained results and close boundaries."""

import pytest
from F07_helpers import f07_caller, f07_run


@pytest.fixture(scope="module")
def snapshot_caller():
    with f07_caller() as caller:
        yield caller


def test_snapshots_preserve_records_and_catalog_across_edits_and_deletion(snapshot_caller, tmp_path):
    f07_run(snapshot_caller, "snapshots", tmp_path / "database")


def test_idle_readers_and_writer_allow_each_other_to_complete(snapshot_caller, tmp_path):
    f07_run(snapshot_caller, "coexist", tmp_path / "database")


def test_thread_read_snapshots_and_shared_writer_tables(snapshot_caller, tmp_path):
    f07_run(snapshot_caller, "threaded", tmp_path / "database")


def test_retained_tables_values_and_traversals_preserve_snapshot(snapshot_caller, tmp_path):
    f07_run(snapshot_caller, "retained", tmp_path / "database")


def test_explicit_read_close_refuses_each_retained_result_until_release(snapshot_caller, tmp_path):
    f07_run(snapshot_caller, "close_retained", tmp_path / "database")


def test_database_close_invalidates_reads_after_live_writer_finishes(snapshot_caller, tmp_path):
    f07_run(snapshot_caller, "database_close", tmp_path / "database")
