# feature: F06
"""Acceptance tests for tracked derived entities."""
from pathlib import Path
from F01_helpers import f01_run
from F06_helpers import f06_client


def test_f06_t01(f06_client):
    f01_run(f06_client, "producer_identity")


def test_f06_t02(f06_client):
    f01_run(f06_client, "occurrence_identity")


def test_f06_t03(f06_client):
    f01_run(f06_client, "field_dependencies")


def test_f06_t04(f06_client):
    f01_run(f06_client, "always_changed")


def test_f06_t05(f06_client):
    f01_run(f06_client, "construction_boundary")


def test_f06_t06(f06_client):
    project, _ = f06_client
    path = project.root / "src/bin/mutation.rs"
    path.parent.mkdir(parents=True, exist_ok=True)
    source = '''
use velnora::Setter;
#[velnora::tracked]
struct Entity<'db> { #[tracked] #[returns(copy)] value: u32 }
#[velnora::tracked(returns(copy))]
fn make(db: &dyn velnora::Database) -> Entity<'_> { Entity::new(db, 3) }
fn main() {
    let mut db = velnora::DatabaseImpl::new();
    let entity = make(&db);
    assert_eq!(entity.value(&db), 3);
'''
    path.write_text(source + "}\n")
    built = project.build(args=("--bin", "mutation"))
    project.run(built.executable("mutation")).require_success()
    path.write_text(source + "    entity.set_value(&mut db).to(4);\n}\n")
    checked = project.check(args=("--bin", "mutation"))
    assert checked.process.returncode != 0
    assert checked.errors_in_source(path, source_root=project.root), checked.process.stderr


def test_f06_t07(f06_client):
    f01_run(f06_client, "retirement")
