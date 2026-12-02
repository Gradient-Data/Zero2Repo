# feature: F02
"""Acceptance checks for caller storage, lifetime, and filesystem-free builds."""

import pytest

from F01_helpers import f01_call
from F02_helpers import (
    f02_storage_caller, f02_project, f02_build, f02_without_std_sysroot, f02_assert_views,
)


@pytest.fixture(scope="module")
def storage_caller():
    with f02_storage_caller() as caller:
        yield caller


def test_supplied_storage_initializes_preserves_and_rejects(storage_caller, tmp_path):
    observations = f01_call(storage_caller, "supplied", tmp_path / "opened")
    expected = [
        {"tables": [], "rows": []},
        {"tables": ["records"], "rows": [[37, 804], [92, 1163]]},
        {"tables": ["records"], "rows": [[37, 804], [92, 1163]]},
        {"tables": ["records"], "rows": [[37, 1906], [92, 1163]]},
        {"result": "Storage/Io"}, {"result": "Storage/Io"},
    ]
    # The same semantic expectations apply to an opened file and caller storage.
    f02_assert_views(observations, expected * 2)


def test_memory_instances_have_independent_transactional_contents(storage_caller, tmp_path):
    f02_assert_views(f01_call(storage_caller, "memory", tmp_path), [
        {"tables": [], "rows": []},
        {"tables": ["records"], "rows": [[37, 804], [92, 1163]]},
        {"tables": [], "rows": []},
        {"tables": ["records"], "rows": [[37, 2491]]},
        {"tables": ["records"], "rows": [[37, 804], [92, 1163]]},
        {"tables": [], "rows": []},
    ])


def test_supplied_storage_errors_and_exactly_once_release(storage_caller, tmp_path):
    observations = f01_call(storage_caller, "lifetime", tmp_path)
    assert observations.pop(0) == {"tables": ["records"], "rows": [[37, 804]]}
    normal = observations.pop(0)
    assert normal["phase"] == "normal"
    assert normal["closes"] == 1 and normal["after_close"] == 0
    assert normal["accesses"] > 0 and normal["faults"] == 0
    for phase in ("len", "read", "set_len", "write", "sync", "invalid"):
        assert observations.pop(0) == {"result": "Storage/Io"}
        event = observations.pop(0)
        assert event["phase"] == phase
        assert event["closes"] == 1 and event["after_close"] == 0
        assert event["accesses"] > 0
        if phase != "invalid":
            assert event["faults"] > 0
    for phase in ("commit", "abort", "drop"):
        retained, completed = observations[:2]
        del observations[:2]
        assert retained["phase"] == "retained"
        assert retained["closes"] == 0 and retained["after_close"] == 0
        assert completed["phase"] == phase
        assert completed["closes"] == 1 and completed["after_close"] == 0
    assert observations == []


# This caller must compile where libstd is physically unavailable to the target.
# It is a library: allocation and panic handlers are the final application's job.
FREESTANDING_CALLER = r'''
#![no_std]
use velnora::{Database, ReadableDatabase, ReadableTable, TableDefinition};
use velnora::backends::InMemoryBackend;
pub fn transaction() -> u64 {
    let db = Database::builder().create_with_backend(InMemoryBackend::new()).unwrap();
    const TABLE: TableDefinition<u64, u64> = TableDefinition::new("data");
    let tx = db.begin_write().unwrap();
    tx.open_table(TABLE).unwrap().insert(13, 721).unwrap();
    tx.commit().unwrap();
    db.begin_read().unwrap().open_table(TABLE).unwrap().get(13).unwrap().unwrap().value()
}
'''


def test_filesystem_free_build_compiles_and_runs_transactions(tmp_path):
    with f02_project({"src/lib.rs": FREESTANDING_CALLER}, no_std=True) as (project, cargo):
        target = f02_without_std_sysroot(tmp_path / "sysroot")
        flags = f"--sysroot={tmp_path / 'sysroot'}"
        build = f02_build(project, cargo, args=("--target", target, "--lib"), env={"RUSTFLAGS": flags})
        assert build.process.returncode == 0, build.process
        # Prove this compiler environment really refuses std, rather than merely
        # trusting the dependency's selected Cargo features.
        (project / "src/lib.rs").write_text("extern crate std;\npub fn probe() {}\n")
        probe = f02_build(project, cargo, args=("--target", target, "--lib"), env={"RUSTFLAGS": flags})
        assert probe.process.returncode != 0, probe.process
    with f02_storage_caller(no_std=True) as caller:
        f02_assert_views(f01_call(caller, "transactions", tmp_path), [
            {"tables": [], "rows": []},
            {"tables": ["records"], "rows": [[37, 804], [92, 1163]]},
            {"tables": ["records"], "rows": [[37, 804], [92, 1163]]},
        ])


def test_filesystem_free_rejects_unwinding_and_file_entries(tmp_path):
    with f02_project({"src/lib.rs": FREESTANDING_CALLER}, no_std=True) as (project, cargo):
        baseline = f02_build(project, cargo)
        assert baseline.process.returncode == 0, baseline.process
        # Change only the panic policy for the same otherwise valid project.
        manifest = project / "Cargo.toml"
        original = manifest.read_text()
        manifest.write_text(original.replace('panic = "abort"', 'panic = "unwind"'))
        rejected = f02_build(project, cargo)
        assert rejected.process.returncode != 0, rejected.process
        manifest.write_text(original)
        for extra in (
            'pub fn file() { let _ = velnora::Database::create("unused"); }',
            'pub fn file() { let _ = velnora::Database::open("unused"); }',
            'pub fn file() { let _ = velnora::Database::builder().create("unused"); }',
            'pub fn file(f: std::fs::File) { let _ = velnora::Database::builder().create_file(f); }',
            'pub fn file() { let _ = velnora::ReadOnlyDatabase::open("unused"); }',
            'pub fn file(f: std::fs::File) { let _ = velnora::backends::FileBackend::new(f); }',
        ):
            # std is available to the host caller, but not enabled in the product.
            (project / "src/lib.rs").write_text(FREESTANDING_CALLER + '\nextern crate std;\n' + extra)
            rejected = f02_build(project, cargo)
            assert rejected.process.returncode != 0, rejected.process
        (project / "src/lib.rs").write_text(FREESTANDING_CALLER)
        restored = f02_build(project, cargo)
        assert restored.process.returncode == 0, restored.process

    # The optional integrations must also be checked without target libstd;
    # a std host can satisfy their transitive dependencies and is insufficient.
    with f02_project({"src/lib.rs": FREESTANDING_CALLER}, no_std=True) as (project, cargo):
        target = f02_without_std_sysroot(tmp_path / "sysroot")
        env = {"RUSTFLAGS": f"--sysroot={tmp_path / 'sysroot'}"}
        manifest = project / "Cargo.toml"
        original = manifest.read_text().replace('[profile.dev]',
            'chrono_v0_4 = { package = "chrono", version = "0.4", default-features = false }\n'
            'uuid = { version = "1", default-features = false }\n[profile.dev]')
        manifest.write_text(original)
        # External no-std types themselves must be available in the baseline;
        # rejection must depend on requesting the product's integration.
        types = (
            ("chrono_v0_4", "chrono_v0_4::NaiveDate"),
            ("chrono_v0_4", "chrono_v0_4::NaiveTime"),
            ("chrono_v0_4", "chrono_v0_4::NaiveDateTime"),
            ("chrono_v0_4", "chrono_v0_4::DateTime<chrono_v0_4::FixedOffset>"),
            ("chrono_v0_4", "chrono_v0_4::FixedOffset"),
            ("uuid", "uuid::Uuid"),
        )
        external_types = "\n".join(f"pub fn external_{i}(_: {ty}) {{}}"
                                    for i, (_, ty) in enumerate(types))
        (project / "src/lib.rs").write_text(FREESTANDING_CALLER + external_types)
        baseline = f02_build(project, cargo, args=("--target", target, "--lib"), env=env)
        assert baseline.process.returncode == 0, baseline.process
        for integration, ty in types:
            manifest.write_text(original.replace('["experimental-api-5"]',
                '["experimental-api-5", "' + integration + '"]'))
            (project / "src/lib.rs").write_text(FREESTANDING_CALLER + external_types +
                '\nfn stored<T: velnora::Value>() {}\npub fn integration() { stored::<' + ty + '>(); }')
            rejected = f02_build(project, cargo, args=("--target", target, "--lib"), env=env)
            assert rejected.process.returncode != 0, rejected.process
        manifest.write_text(original)
        (project / "src/lib.rs").write_text(FREESTANDING_CALLER + external_types)
        restored = f02_build(project, cargo, args=("--target", target, "--lib"), env=env)
        assert restored.process.returncode == 0, restored.process
