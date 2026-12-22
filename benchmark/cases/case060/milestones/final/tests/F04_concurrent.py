# feature: F04
"""Acceptance tests for concurrent database handles."""
from F01_helpers import f01_run
from F04_helpers import f04_client


def test_f04_t01(f04_client):
    f01_run(f04_client, "shared_state")


def test_f04_t02(f04_client):
    f01_run(f04_client, "shared_completion")


def test_f04_t03(f04_client):
    f01_run(f04_client, "independent_progress")


def test_f04_t04(f04_client):
    f01_run(f04_client, "dependency_failure")
