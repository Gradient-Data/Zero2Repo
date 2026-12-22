# feature: F08
"""Participation, snapshot, recovery, and persistent visibility across processes."""

from concurrent.futures import ThreadPoolExecutor, wait

import pytest

from F08_helpers import f08_caller, f08_run, f08_participant, f08_command, f08_receive


@pytest.fixture(scope="module")
def sharing_caller():
    with f08_caller() as caller:
        yield caller


def test_default_exclusive_writer_and_coexisting_readers(sharing_caller, tmp_path):
    path = tmp_path / "default.velnora"
    assert f08_run(sharing_caller, "seed", path) == [{"ok": True}]
    with f08_participant(sharing_caller, path) as writer:
        f08_command(writer, "read", {"state": "before"})
        for mode in ("default", "single", "multi"):
            for role in ("writer", "reader"):
                with f08_participant(sharing_caller, path, mode, role, opened=False):
                    pass
    with f08_participant(sharing_caller, path, role="reader") as first:
        with f08_participant(sharing_caller, path, role="reader") as second:
            for reader in (first, second):
                f08_command(reader, "read", {"state": "before"})
            for mode in ("default", "single", "multi"):
                with f08_participant(sharing_caller, path, mode, opened=False):
                    pass
    with f08_participant(sharing_caller, path) as writer:
        f08_command(writer, "edit")
        f08_command(writer, "read", {"state": "after"})


def test_shared_participant_compatibility_and_mode_conflicts(sharing_caller, tmp_path):
    for mode, incompatible in (("single", "multi"), ("multi", "single")):
        path = tmp_path / (mode + ".velnora")
        f08_run(sharing_caller, "seed", path)
        with f08_participant(sharing_caller, path, mode) as first:
            with f08_participant(sharing_caller, path, mode, "reader") as reader:
                f08_command(first, "read", {"state": "before"})
                f08_command(reader, "read", {"state": "before"})
                with f08_participant(sharing_caller, path, incompatible, opened=False):
                    pass
                with f08_participant(sharing_caller, path, mode, opened=(mode == "multi")) as peer:
                    if mode == "multi":
                        f08_command(peer, "edit")
                    else:
                        f08_command(first, "edit")
                    f08_command(reader, "read", {"state": "after"})
                    f08_command(first, "read", {"state": "after"})


def test_cross_process_writers_wait_and_resume_from_latest_commit(sharing_caller, tmp_path):
    # Ending the holder in each supported way is a distinct release boundary.
    for finish in ("commit", "abort", "drop"):
        path = tmp_path / (finish + ".velnora")
        f08_run(sharing_caller, "seed", path)
        with f08_participant(sharing_caller, path, "multi") as holder:
            with f08_participant(sharing_caller, path, "multi") as contender:
                holder.send_json("begin")
                assert f08_receive(holder) == {"attempt": True}
                assert f08_receive(holder) == {"begun": True}
                f08_command(holder, "edit_held")
                contender.send_json("begin")
                assert f08_receive(contender) == {"attempt": True}
                with ThreadPoolExecutor(max_workers=1) as pool:
                    begun = pool.submit(f08_receive, contender)
                    try:
                        # Observe completion of begin_write, not mere process survival.
                        completed, _ = wait([begun], timeout=0.3)
                        assert not completed, "A second process acquired an active write transaction"
                    finally:
                        f08_command(holder, finish)
                    assert begun.result(timeout=30) == {"begun": True}
                state = "after" if finish == "commit" else "before"
                f08_command(contender, "local", {"state": state})
                if finish != "commit":
                    f08_command(contender, "edit_held")
                f08_command(contender, "commit")
                f08_command(contender, "append:0")
                f08_command(holder, "check_append:1")


def test_peer_snapshots_and_rotating_writers_preserve_records_and_catalog(sharing_caller, tmp_path):
    for mode in ("single", "multi"):
        path = tmp_path / (mode + ".velnora")
        f08_run(sharing_caller, "seed", path)
        with f08_participant(sharing_caller, path, mode) as writer:
            with f08_participant(sharing_caller, path, mode, "reader") as reader:
                f08_command(reader, "pin", {"state": "before"})
                f08_command(writer, "edit")
                f08_command(reader, "read", {"state": "after"})
                f08_command(reader, "old", {"state": "before"})
                if mode == "multi":
                    with f08_participant(sharing_caller, path, mode) as peer:
                        for n in range(24):
                            f08_command(peer if n % 2 == 0 else writer, f"append:{n}")
                            f08_command(reader, f"check_append:{n+1}")
                            f08_command(reader, "old", {"state": "before"})
                else:
                    for n in range(24):
                        f08_command(writer, f"append:{n}")
                        f08_command(reader, f"check_append:{n+1}")
                        f08_command(reader, "old", {"state": "before"})


def test_shared_commits_are_durable_before_peer_visibility(sharing_caller, tmp_path):
    for mode in ("single", "multi"):
        baseline = tmp_path / (mode + "-baseline.velnora")
        baseline_image = tmp_path / (mode + "-baseline.saved")
        f08_run(sharing_caller, "seed", baseline)
        baseline_image.write_bytes(baseline.read_bytes())
        with f08_participant(sharing_caller, baseline, mode, "saved_writer", image=baseline_image) as writer:
            f08_command(writer, "non_durable")
            writer.send_json("count")
            saves = f08_receive(writer)["syncs"]
            assert f08_run(sharing_caller, "image", baseline_image) == [{"state": "after"}]
        for boundary in range(1, saves + 1):
            path = tmp_path / f"{mode}-{boundary}.velnora"
            image = tmp_path / f"{mode}-{boundary}.saved"
            f08_run(sharing_caller, "seed", path)
            with f08_participant(sharing_caller, path, mode, "saved_writer", image=image) as writer:
                with f08_participant(sharing_caller, path, mode, "reader") as reader:
                    f08_command(reader, "read", {"state": "before"})
                    writer.send_json(f"pause:{boundary}")
                    boundary_result = f08_receive(writer)
                    if "syncs" in boundary_result:
                        # The caller may use a different number of saves on this run.
                        # It has finished rather than paused; require the full outcome.
                        assert boundary_result["syncs"] < boundary
                        f08_command(reader, "read", {"state": "after"})
                        assert f08_run(sharing_caller, "image", image) == [{"state": "after"}]
                        continue
                    assert boundary_result == {"paused": boundary}
                    with ThreadPoolExecutor(max_workers=1) as pool:
                        reader.send_json("read")
                        observed = pool.submit(f08_receive, reader)
                        try:
                            wait([observed], timeout=0.3)
                            frozen = f08_run(sharing_caller, "image", image)
                            assert frozen in ([{"state": "before"}], [{"state": "after"}])
                            if observed.done():
                                state = observed.result()
                                assert state in ({"state": "before"}, {"state": "after"})
                                if state == {"state": "after"}:
                                    assert frozen == [{"state": "after"}], "Visible commit was not yet persistent"
                        finally:
                            writer.send_json("continue")
                        completed_save = f08_receive(writer)
                        assert completed_save["syncs"] >= boundary
                        assert observed.result(timeout=30) in ({"state": "before"}, {"state": "after"})
                    f08_command(reader, "read", {"state": "after"})
                    assert f08_run(sharing_caller, "image", image) == [{"state": "after"}]


def test_termination_releases_participation_and_recovers_whole_state(sharing_caller, tmp_path):
    for mode in ("default", "single", "multi"):
        path = tmp_path / (mode + ".velnora")
        f08_run(sharing_caller, "seed", path)
        # The abrupt context kills the actual process without product cleanup.
        if mode == "default":
            with f08_participant(sharing_caller, path, mode, abrupt=True) as writer:
                writer.send_json("begin")
                assert f08_receive(writer) == {"attempt": True}
                assert f08_receive(writer) == {"begun": True}
                f08_command(writer, "edit_held")
            with f08_participant(sharing_caller, path, mode) as recovered:
                f08_command(recovered, "read", {"state": "before"})
                f08_command(recovered, "edit")
                f08_command(recovered, "append:0")
        else:
            with f08_participant(sharing_caller, path, mode, "reader") as survivor:
                f08_command(survivor, "pin", {"state": "before"})
                with f08_participant(sharing_caller, path, mode, abrupt=True) as writer:
                    f08_command(writer, "edit")
                    writer.send_json("begin")
                    assert f08_receive(writer) == {"attempt": True}
                    assert f08_receive(writer) == {"begun": True}
                    # A real uncommitted insertion follows the acknowledged commit.
                    f08_command(writer, "partial")
                with f08_participant(sharing_caller, path, mode) as recovered:
                    f08_command(recovered, "read", {"state": "after"})
                    f08_command(recovered, "append:0")
                    f08_command(survivor, "old", {"state": "before"})
                    f08_command(survivor, "check_append:1")
        if mode != "default":
            interrupted = tmp_path / (mode + "-interrupted.velnora")
            f08_run(sharing_caller, "seed", interrupted)
            with f08_participant(sharing_caller, interrupted, mode, "reader") as survivor:
                f08_command(survivor, "pin", {"state": "before"})
                with f08_participant(sharing_caller, interrupted, mode, "saved_writer", abrupt=True) as writer:
                    writer.send_json("pause:1")
                    assert f08_receive(writer) == {"paused": 1}
                with f08_participant(sharing_caller, interrupted, mode) as recovered:
                    recovered.send_json("read")
                    state = f08_receive(recovered)
                    assert state in ({"state": "before"}, {"state": "after"})
                    if state == {"state": "before"}:
                        f08_command(recovered, "edit")
                    f08_command(recovered, "append:0")
                    f08_command(survivor, "old", {"state": "before"})
                    f08_command(survivor, "check_append:1")
        # A dead read-only participant must also release exclusion of writers.
        with f08_participant(sharing_caller, path, role="reader", abrupt=True) as reader:
            f08_command(reader, "check_append:1")
        with f08_participant(sharing_caller, path) as writer:
            f08_command(writer, "append:1")


def test_storage_without_sharing_refuses_shared_modes(sharing_caller):
    assert f08_run(sharing_caller, "unsupported") == [{"ok": True}]
