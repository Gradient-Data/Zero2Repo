# feature: F05
"""Named table creation, compatibility, inspection and management."""

import pytest
from F05_helpers import f05_caller, f05_run


@pytest.fixture(scope="module")
def catalog_caller():
    with f05_caller() as caller:
        yield caller


def test_create_named_tables_and_reject_invalid_or_missing_definitions(catalog_caller, tmp_path):
    f05_run(catalog_caller, "creation", tmp_path / "catalog")


def test_persisted_types_and_wrong_kind_precedence(catalog_caller, tmp_path):
    f05_run(catalog_caller, "identities", tmp_path / "catalog")


def test_changed_key_and_value_width_definitions(catalog_caller, tmp_path):
    f05_run(catalog_caller, "widths", tmp_path / "catalog")


def test_separate_listings_and_untyped_counts_and_usage(catalog_caller, tmp_path):
    f05_run(catalog_caller, "inspection", tmp_path / "catalog")


def test_rename_preserves_tables_and_conflict_precedence(catalog_caller, tmp_path):
    f05_run(catalog_caller, "renaming", tmp_path / "catalog")


def test_delete_reports_existence_rejects_wrong_kind_and_frees_names(catalog_caller, tmp_path):
    f05_run(catalog_caller, "deletion", tmp_path / "catalog")


def test_live_writable_handles_block_conflicting_operations_until_released(catalog_caller, tmp_path):
    f05_run(catalog_caller, "live", tmp_path / "catalog")
