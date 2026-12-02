# feature: F03
"""Index persistence, snapshots, transactions and writer ownership."""
import pytest
from F03_helpers import ProbeBuilder, temporary_directory, LIFECYCLE_SOURCE


@pytest.fixture(scope="module")
def lifecycle_probe():
    with ProbeBuilder() as builder:
        yield builder.build(LIFECYCLE_SOURCE)


def test_F03_T01(lifecycle_probe):
    assert lifecycle_probe.run_json(operation="ram") == {
        "all": [11, 29, 37], "matching": [11, 37]}
    with temporary_directory() as path:
        lifecycle_probe.run_json(operation="create", payload={"path": str(path)})
        # No supplied schema or data reaches the independently started opener.
        reopened = lifecycle_probe.run_json(operation="open", payload={"path": str(path), "term": "cedar"})
        assert reopened["all"] == [11, 29, 37]
        assert reopened["matching"] == [11, 37]
        assert lifecycle_probe.run_json(operation="open", payload={"path": str(path), "term": "birch"})["matching"] == [29]
        # FP-03.06 and FP-01.01: exercise persisted field behavior rather than
        # comparing an unspecified schema serialization.
        lifecycle_probe.run_json(operation="schema_write", payload={"path": str(path),
            "document": {"key": 97, "category": "MiXeD phrase", "priority": -307}})
        assert lifecycle_probe.run_json(operation="schema_values", payload={"path": str(path)}) == [
            [11, None, [], ["cedar"]], [29, None, [], ["birch"]], [37, None, [], ["cedar"]], [97, -307, [-307], ["MiXeD phrase"]]]
        # The whole-value preset must retain its raw analysis after reopening.
        assert lifecycle_probe.run_json(operation="open", payload={"path": str(path), "term": "MiXeD phrase"})["matching"] == [97]
        assert lifecycle_probe.run_json(operation="open", payload={"path": str(path), "term": "mixed"})["matching"] == []



def test_F03_T02(lifecycle_probe):
    assert lifecycle_probe.run_json(operation="snapshots") == {"checked": True}


def test_F03_T03(lifecycle_probe):
    assert lifecycle_probe.run_json(operation="delete") == {"checked": True}


def test_F03_T04(lifecycle_probe):
    assert lifecycle_probe.run_json(operation="rollback") == {"checked": True}


def test_F03_T05(lifecycle_probe):
    with temporary_directory() as path:
        payload = {"path": str(path)}
        lifecycle_probe.run_json(operation="create", payload=payload)
        with lifecycle_probe.session() as holder:
            holder.send("hold", payload)
            assert holder.receive() == {"ready": True}
            with lifecycle_probe.session() as contender:
                contender.send("compete", payload)
                assert contender.receive() == {"writer": "busy"}
                holder.send("release")
                assert holder.receive() == {"released": True}
                # The independently opened handle stays alive across release.
                contender.send("retry")
                assert contender.receive() == {
                    "writer": "acquired", "all": [11, 29, 37, 83], "matching": [83]}
        assert lifecycle_probe.run_json(operation="open", payload={**payload, "term": "acquired"})["matching"] == [83]


def test_F03_T06(lifecycle_probe):
    with temporary_directory() as path:
        payload = {"path": str(path)}
        assert lifecycle_probe.run_json(operation="missing", payload=payload) == {"open": "missing"}
        lifecycle_probe.run_json(operation="create", payload=payload)
        assert lifecycle_probe.run_json(operation="open", payload={**payload, "term": "birch"})["matching"] == [29]
