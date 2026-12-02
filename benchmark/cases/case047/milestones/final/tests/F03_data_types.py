# feature: F03
"""Acceptance tests for native typed values, ordering, and stored-size limits."""

import pytest

from F02_helpers import f02_project, f02_build
from F03_helpers import f03_caller, f03_run


@pytest.fixture(scope="module")
def typed_caller():
    with f03_caller() as caller:
        yield caller


def test_builtin_scalar_values_round_trip(typed_caller, tmp_path):
    f03_run(typed_caller, "scalars", tmp_path / "scalar")


def test_composite_values_preserve_composition(typed_caller, tmp_path):
    f03_run(typed_caller, "composites", tmp_path / "composite")


def test_builtin_keys_lookup_iterate_and_range_in_semantic_order(typed_caller, tmp_path):
    f03_run(typed_caller, "keys", tmp_path / "keys")


def test_floats_and_sequences_have_no_builtin_key_support():
    source = '''use velnora::{TableDefinition, Value};
fn stored<T: Value>() {}
fn main() { stored::<REPLACEMENT>(); let _: TableDefinition<u64, REPLACEMENT> = TableDefinition::new("values"); }
'''
    with f02_project({"src/main.rs": source.replace("REPLACEMENT", "u64")}) as (project, cargo):
        entry = project / "src/main.rs"
        for ty in ("f32", "f64", "Vec<u8>"):
            # The exact type is a valid value in a valid table, offline.
            baseline = source.replace("REPLACEMENT", ty)
            entry.write_text(baseline)
            valid = f02_build(project, cargo)
            assert valid.process.returncode == 0, valid.process
            # Only the key/value positions change in the otherwise valid caller.
            entry.write_text(baseline.replace(f'TableDefinition<u64, {ty}>', f'TableDefinition<{ty}, u64>'))
            rejected = f02_build(project, cargo)
            assert rejected.process.returncode != 0, rejected.process
            entry.write_text(baseline)
            restored = f02_build(project, cargo)
            assert restored.process.returncode == 0, restored.process


def test_caller_defined_values_and_key_equivalence(typed_caller, tmp_path):
    f03_run(typed_caller, "custom", tmp_path / "custom")


def test_real_representation_size_boundaries_are_accepted(typed_caller, tmp_path):
    f03_run(typed_caller, "accepted", tmp_path / "accepted")


def test_oversized_operations_refuse_and_preserve_records(typed_caller, tmp_path):
    f03_run(typed_caller, "oversized", tmp_path / "oversized")


def test_calendar_time_offset_and_uuid_integrations(typed_caller, tmp_path):
    f03_run(typed_caller, "integrations", tmp_path / "integrations")
