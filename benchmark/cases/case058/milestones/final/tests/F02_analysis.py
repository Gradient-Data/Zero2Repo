# feature: F02
"""Acceptance checks for public analysis and analyzer-bound indexing."""
import pytest
from F02_helpers import ProbeBuilder, ANALYSIS_SOURCE, SNOWBALL_VECTORS


@pytest.fixture(scope="module")
def analysis_probe():
    with ProbeBuilder() as builder:
        yield builder.build(ANALYSIS_SOURCE)


def test_F02_T01(analysis_probe):
    assert analysis_probe.run_json(operation="T01") == {"checked": True}


def test_F02_T02(analysis_probe):
    assert analysis_probe.run_json(operation="T02") == {"checked": True}


def test_F02_T03(analysis_probe):
    assert analysis_probe.run_json(operation="T03") == {"checked": True}


def test_F02_T04(analysis_probe):
    assert analysis_probe.run_json(operation="T04") == {"checked": True}


def test_F02_T05(analysis_probe):
    assert analysis_probe.run_json(operation="T05", payload=SNOWBALL_VECTORS) == {"checked": True}


def test_F02_T06(analysis_probe):
    assert analysis_probe.run_json(operation="T06") == {"checked": True}


def test_F02_T07(analysis_probe):
    assert analysis_probe.run_json(operation="T07") == {"checked": True}


def test_F02_T08(analysis_probe):
    assert analysis_probe.run_json(operation="T08") == {"checked": True}


def test_F02_T09(analysis_probe):
    assert analysis_probe.run_json(operation="T09") == {"checked": True}
