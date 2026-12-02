# feature: F15
"""Storage usage in live table views and completed transaction edits."""

import pytest
from F15_helpers import f15_caller, f15_run


@pytest.fixture(scope="module")
def caller():
    with f15_caller() as executable:
        yield executable


def test_table_user_bytes_and_snapshot(caller, tmp_path):
    f15_run(caller, "table", tmp_path / "usage.velnora")


def test_database_user_bytes_all_tables(caller, tmp_path):
    f15_run(caller, "database", tmp_path / "usage.velnora")


def test_multimap_distinct_value_usage(caller, tmp_path):
    f15_run(caller, "multi", tmp_path / "usage.velnora")
