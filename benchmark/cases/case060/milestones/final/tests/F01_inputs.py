# feature: F01
"""Acceptance tests for mutable inputs and database scope."""

from pathlib import Path

from F01_helpers import f01_client, f01_run


def test_f01_t01(f01_client):
    f01_run(f01_client, "database_scope")


def test_f01_t02(f01_client):
    f01_run(f01_client, "identity_and_replacement")


def test_f01_t03(f01_client):
    f01_run(f01_client, "defaults_and_overrides")


def test_f01_t04(f01_client):
    project, _ = f01_client
    path = project.root / "src/bin/required.rs"
    path.parent.mkdir(parents=True, exist_ok=True)
    declaration = '''
use std::panic::{catch_unwind, AssertUnwindSafe};
#[velnora::input]
struct Required {
    #[returns(copy)]
    first: i64,
    #[returns(copy)]
    second: i64,
}
fn main() {
    let db = velnora::DatabaseImpl::new();
'''
    # Both public creation paths must work with complete initialization, in
    # the same target and environment as their corresponding negative arms.
    for complete, incomplete in [
        ("Required::new(&db, 17, 29)", "Required::new(&db, 17)"),
        ("Required::builder(17, 29).new(&db)", "Required::builder(17).new(&db)"),
    ]:
        path.write_text(declaration + f"let input = {complete};\n"
                        "assert_eq!((input.first(&db), input.second(&db)), (17, 29));\n}\n")
        built = project.build(args=("--bin", "required"))
        project.run(built.executable("required")).require_success()
        path.write_text(declaration +
                        f"let result = catch_unwind(AssertUnwindSafe(|| {{ {incomplete}; }}));\n"
                        "assert!(result.is_err(), \"Incomplete construction was accepted\");\n}\n")
        checked = project.check(args=("--bin", "required"))
        if checked.process.returncode != 0:
            # Structured diagnostics must locate an error in this consumer;
            # infrastructure/build-script failures are not rejection evidence.
            assert checked.errors_in_source(path, source_root=project.root), checked.process.stderr + checked.process.stdout
        else:
            # Do not prescribe the phase of rejection. All construction and
            # consumption take place inside the capture in this consumer.
            built = project.build(args=("--bin", "required"))
            project.run(built.executable("required")).require_success()


def test_f01_t05(f01_client):
    f01_run(f01_client, "singleton_scope")


def test_f01_t06(f01_client):
    f01_run(f01_client, "durability_selection")
    f01_run(f01_client, "durability_effect")


def test_f01_t07(f01_client):
    f01_run(f01_client, "irreversible_freezing")
