# feature: F04
"""Atomic transactions, writer lifetime, and failed-operation isolation."""

import pytest

from _helpers import start_process
from F01_helpers import f01_call, f01_database_caller
from F04_helpers import f04_caller, f04_run


@pytest.fixture(scope="module")
def transaction_caller():
    with f04_caller() as caller:
        yield caller


@pytest.fixture(scope="module")
def lifecycle_probe():
    with f01_database_caller() as caller:
        yield caller


def test_commit_abort_and_drop_preserve_whole_transaction_views(transaction_caller):
    f04_run(transaction_caller, "atomic")


def test_second_writer_waits_for_each_transaction_finish(transaction_caller):
    f04_run(transaction_caller, "serial")


def test_writer_survives_database_release_and_defers_file_release(
    transaction_caller, lifecycle_probe, tmp_path,
):
    for finish in ("commit", "abort", "drop"):
        path = tmp_path / finish
        with start_process([transaction_caller, "lifetime", path, finish]) as holder:
            assert holder.read_json() == {"phase": "live"}
            # A separate process tests the real file restriction while the
            # originating database handle has already been released.
            assert f01_call(lifecycle_probe, "open_outcome", path) == [
                {"result": "DatabaseAlreadyOpen"},
            ]
            holder.send_json("finish")
            assert holder.read_json() == {"phase": "finished"}
            # Reopen before the first process exits: transaction completion,
            # rather than process termination, must release the participation.
            f04_run(transaction_caller, "inspect", path, finish)
            holder.send_json("exit")
            assert holder.read_json() == {"complete": True}
            result = holder.wait()
            assert result.returncode == 0, result
        f04_run(transaction_caller, "inspect", path, finish)


def test_predicate_panics_refuse_commit_and_release_writer(transaction_caller):
    f04_run(transaction_caller, "panic")


def test_catalog_storage_failures_discard_all_prior_edits(transaction_caller):
    f04_run(transaction_caller, "catalog")


def test_failed_restore_cannot_publish_partial_state(transaction_caller):
    f04_run(transaction_caller, "restore")
