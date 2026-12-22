# feature: F06
"""Persistence outcomes, interruption recovery, and failed-session refusal."""

import signal

import pytest

from _helpers import start_process
from F06_helpers import f06_caller, f06_run


@pytest.fixture(scope="module")
def durability_caller():
    with f06_caller() as caller:
        yield caller


def test_default_commit_persists_without_clean_shutdown(durability_caller, tmp_path):
    f06_run(durability_caller, "default")
    for finish in ("clean", "abrupt"):
        path = tmp_path / finish
        with start_process([durability_caller, "child", path, "committed"]) as child:
            assert child.read_json() == {"phase": "committed"}
            if finish == "clean":
                child.send_json("continue")
                assert child.read_json() == {"complete": True}
                result = child.wait()
                assert result.returncode == 0, result
            else:
                result = child.kill()
                assert result.returncode == -signal.SIGKILL, result
        f06_run(durability_caller, "inspect", path, "after")


def test_non_durable_visibility_close_and_later_immediate_commit(durability_caller):
    f06_run(durability_caller, "non_durable")


def test_interrupted_updates_recover_whole_cross_table_state(durability_caller, tmp_path):
    for phase in ("update", "write_before", "sync_before", "sync_after"):
        path = tmp_path / phase
        with start_process([durability_caller, "child", path, phase]) as child:
            observed = child.read_json()
            if phase == "update":
                assert observed == {"phase": "update"}
                expected = "before"
            else:
                # A commit may finish without this particular storage call.
                # Its positive completion then requires the complete new state.
                assert observed in ({"phase": phase}, {"phase": "committed"})
                expected = "after" if observed["phase"] == "committed" else "whole"
            result = child.kill()
            assert result.returncode == -signal.SIGKILL, result
        f06_run(durability_caller, "inspect", path, expected)


def test_commit_storage_failure_reports_and_disables_session_writes(durability_caller):
    f06_run(durability_caller, "failures")
