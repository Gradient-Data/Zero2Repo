# feature: F10
"""Acceptance tests for producer-specified query results."""
from F01_helpers import f01_run
from F10_helpers import f10_client
from pathlib import Path

def test_f10_t01(f10_client):
    f01_run(f10_client, "supplied_and_ordinary")

def test_f10_t02(f10_client):
    f01_run(f10_client, "rerun_producer")

def test_f10_t03(f10_client):
    f01_run(f10_client, "established_result")

def test_f10_t04(f10_client):
    f01_run(f10_client, "running_result")

def test_f10_t05(f10_client):
    f01_run(f10_client, "invalid_owner")

def test_f10_t06(f10_client):
    project, _ = f10_client
    f01_run(f10_client, "supplied_and_ordinary")
    path = project.root / "src/bin/invalid_key.rs"
    path.parent.mkdir(parents=True, exist_ok=True)
    source = '''
%s { #[returns(copy)] value: u32 }
#[velnora::tracked(returns(copy)%s)]
fn query<'db>(db: &'db dyn velnora::Database, key: %s) -> u32 { key.value(db) + 1 }
#[velnora::tracked(returns(copy))]
fn producer<'db>(db: &'db dyn velnora::Database, key: %s) -> u32 {
    %s
    query(db, key)
}
fn main() {
    let db = velnora::DatabaseImpl::new();
    let key = Key::new(&db, 12);
    let result = producer(&db, key);
    %s
}
'''
    for declaration, key in (("#[velnora::input] struct Key", "Key"),
                             ("#[velnora::interned] struct Key<'db>", "Key<'db>")):
        path.write_text(source % (declaration, "", key, key, "", "assert_eq!(result, 13);"))
        baseline = project.build(args=("--bin", "invalid_key"))
        project.run(baseline.executable("invalid_key")).require_success()
        invalid = source % (declaration, ", specify", key, key,
                            "query::specify(db, key, 99);", "let _ = result;")
        # Contract: the runtime alternative is a catchable unwind. Include
        # construction and consumption so its evaluation phase stays open.
        invalid = invalid.replace("fn main() {", """fn main() {
    let refusal = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {""")
        invalid = invalid.replace("let _ = result;\n}", """let _ = result;
    }));
    assert!(refusal.is_err(), "Invalid specification key was accepted");
}""")
        path.write_text(invalid)
        result = project.build(args=("--bin", "invalid_key"))
        if result.process.returncode:
            assert result.errors_in_source(path, source_root=project.root), result.process.stderr
        else:
            project.run(result.executable("invalid_key")).require_success()

def test_f10_t07(f10_client):
    f01_run(f10_client, "duplicate_assignment")
