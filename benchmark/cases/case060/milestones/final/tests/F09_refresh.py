# feature: F09
"""Acceptance tests for refreshing computations that read external state."""

from F01_helpers import f01_run
from F09_helpers import f09_client


def test_f09_t01(f09_client):
    f01_run(f09_client, "refresh")


def test_f09_t02(f09_client):
    f01_run(f09_client, "legal_changes")
    f01_run(f09_client, "synthetic_durability")


def test_f09_t03(f09_client):
    f01_run(f09_client, "immutable_change")
