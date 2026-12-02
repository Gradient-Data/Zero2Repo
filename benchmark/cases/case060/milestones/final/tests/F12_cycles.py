# feature: F12
from F01_helpers import f01_run
from F12_helpers import f12_client
from pathlib import Path
from _helpers import rust_project


def test_f12_t01(f12_client):
    f01_run(f12_client, "default_cycle_failure")


def test_f12_t06(f12_client):
    f01_run(f12_client, "direct_initial_entity_failure")


def test_f12_t09(f12_client):
    f01_run(f12_client, "mixed_cycle_failure")


def test_f12_t02(f12_client):
    f01_run(f12_client, "stable_defaults")


def test_f12_t03(f12_client):
    f01_run(f12_client, "context")


def test_f12_t04(f12_client):
    f01_run(f12_client, "starting_context")


def test_f12_t05(f12_client):
    f01_run(f12_client, "recovery_queries")


def test_f12_t08(f12_client):
    f01_run(f12_client, "context")
    common = '''
fn refine(_: &dyn velnora::Database, _: &velnora::Cycle, _: &u32, value: u32) -> u32 { value }
'''
    cases = {
        "missing": common + '''
#[velnora::tracked(returns(copy), cycle_fn = refine)]
fn query(db: &dyn velnora::Database) -> u32 { query(db) }
fn main() { let db = velnora::DatabaseImpl::default(); query(&db); }
''',
        "noeq": common + '''
#[velnora::tracked(returns(copy), no_eq, cycle_initial = |_, _, _| 0, cycle_fn = refine)]
fn query(db: &dyn velnora::Database) -> u32 { query(db) }
fn main() { let db = velnora::DatabaseImpl::default(); query(&db); }
''',
    }
    with rust_project(product_dir=Path("/app"), product_name="velnora",
                      cargo=Path("/usr/local/bin/cargo"),
                      sources={f"src/bin/{name}.rs": source for name, source in cases.items()}) as project:
        for name in cases:
            result = project.check(args=("--bin", name))
            assert result.process.returncode != 0
            assert result.errors_in_source(project.root / f"src/bin/{name}.rs", source_root=project.root)


def test_f12_t07(f12_client):
    f01_run(f12_client, "iteration_within_limit")


def test_f12_t11(f12_client):
    f01_run(f12_client, "interrupted_retry")


def test_f12_t10(f12_client):
    f01_run(f12_client, "cross_handles")
