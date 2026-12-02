# feature: F07
"""Acceptance tests for interned immutable values."""
from pathlib import Path
from F01_helpers import f01_run
from F07_helpers import f07_client


def test_f07_t01(f07_client):
    f01_run(f07_client, "identity")


def test_f07_t02(f07_client):
    f01_run(f07_client, "nested_borrowed")


def test_f07_t03(f07_client):
    f01_run(f07_client, "immutable_values")
    project, _ = f07_client
    path = project.root / "src/bin/immutable.rs"
    path.parent.mkdir(parents=True, exist_ok=True)
    source = '''
use velnora::Setter;
#[velnora::interned]
struct Value<'db> { #[returns(copy)] field: u32 }
fn main() {
    let mut db = velnora::DatabaseImpl::new();
    let value = Value::new(&db, 3);
    assert_eq!(value.field(&db), 3);
'''
    path.write_text(source + "}\n")
    built = project.build(args=("--bin", "immutable"))
    project.run(built.executable("immutable")).require_success()
    path.write_text(source + "    value.set_field(&mut db).to(4);\n}\n")
    result = project.check(args=("--bin", "immutable"))
    assert result.process.returncode != 0
    assert result.errors_in_source(path, source_root=project.root), result.process.stderr


def test_f07_t04(f07_client):
    f01_run(f07_client, "retention_window")


def test_f07_t05(f07_client):
    project, _ = f07_client
    path = project.root / "src/bin/retention.rs"
    path.parent.mkdir(parents=True, exist_ok=True)
    source = '''
#[velnora::interned(revisions = WINDOW)]
struct Value<'db> { #[returns(copy)] field: u32 }
fn main() {
    BODY
}
'''
    path.write_text(source.replace("WINDOW", "1").replace(
        "BODY", "let db = velnora::DatabaseImpl::new(); assert_eq!(Value::new(&db, 3).field(&db), 3);"))
    built = project.build(args=("--bin", "retention"))
    project.run(built.executable("retention")).require_success()
    # Only product operations are captured. A wrong returned field cannot
    # panic in a consumer assertion and masquerade as a product refusal.
    path.write_text(source.replace("WINDOW", "0").replace("BODY", '''
    let result = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        let db = velnora::DatabaseImpl::new();
        let _ = Value::new(&db, 3).field(&db);
    }));
    assert!(result.is_err(), "Zero retention was accepted");
    '''))
    result = project.build(args=("--bin", "retention"))
    if result.process.returncode:
        assert result.errors_in_source(path, source_root=project.root), result.process.stderr
    else:
        project.run(result.executable("retention")).require_success()


def test_f07_t06(f07_client):
    f01_run(f07_client, "permanent_retention")
