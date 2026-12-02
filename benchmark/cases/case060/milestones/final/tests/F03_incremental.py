# feature: F03
"""Acceptance tests for on-demand incremental application computations."""

from F01_helpers import f01_run
from F03_helpers import f03_client


def test_f03_t01(f03_client):
    f01_run(f03_client, "keyed_results")


def test_f03_t02(f03_client):
    f01_run(f03_client, "demand_only")


def test_f03_t03(f03_client):
    f01_run(f03_client, "independent_reuse")


def test_f03_t04(f03_client):
    f01_run(f03_client, "precise_dependencies")


def test_f03_t05(f03_client):
    f01_run(f03_client, "writes_are_changes")


def test_f03_t06(f03_client):
    f01_run(f03_client, "result_equality")


def test_f03_t07(f03_client):
    f01_run(f03_client, "changing_branches")


def test_f03_t08(f03_client):
    f01_run(f03_client, "failure_and_retry")
