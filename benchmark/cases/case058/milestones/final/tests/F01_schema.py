# feature: F01
"""Schema and document acceptance tests, via an external public Rust consumer."""
import pytest
from F01_helpers import ProbeBuilder, SOURCE


@pytest.fixture(scope="module")
def schema_probe():
    with ProbeBuilder() as builder:
        yield builder.build(SOURCE)


def test_F01_T01(schema_probe):
    assert schema_probe.run_json(operation="T01") == {"checked": True}


def test_F01_T02(schema_probe):
    assert schema_probe.run_json(operation="T02") == {"checked": True}


def test_F01_T03(schema_probe):
    assert schema_probe.run_json(operation="T03") == {"checked": True}


def test_F01_T04(schema_probe):
    assert schema_probe.run_json(operation="T04") == {"checked": True}


def test_F01_T05(schema_probe):
    assert schema_probe.run_json(operation="T05") == {"checked": True}


def test_F01_T06(schema_probe):
    assert schema_probe.run_json(operation="T06") == {"checked": True}


def test_F01_T07(schema_probe):
    assert schema_probe.run_json(operation="T07") == {"checked": True}


def test_F01_T08(schema_probe):
    assert schema_probe.run_json(operation="T08") == {"checked": True}


def test_F01_T09(schema_probe):
    assert schema_probe.run_json(operation="T09") == {"checked": True}
