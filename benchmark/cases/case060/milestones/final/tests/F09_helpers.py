# feature: F09
"""Client scenarios for external-state refresh and synthetic changes."""

from pathlib import Path

import pytest

from _helpers import rust_project
from F01_helpers import F01_DURABILITY_RUST


F09_RUST = r'''
use velnora::{Database, Durability, Setter};
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::sync::atomic::{AtomicI64, AtomicUsize, Ordering};

#[velnora::db]
trait View: Database {
    fn external(&self) -> i64;
    fn record(&self);
}
#[velnora::db]
#[derive(Default)]
struct AppDb {
    storage: velnora::Storage<Self>,
    external: AtomicI64,
    calls: AtomicUsize,
}
#[velnora::db]
impl Database for AppDb {}
#[velnora::db]
impl View for AppDb {
    fn external(&self) -> i64 { self.external.load(Ordering::SeqCst) }
    fn record(&self) { self.calls.fetch_add(1, Ordering::SeqCst); }
}
#[velnora::input]
struct Input { #[returns(copy)] value: i64 }

#[velnora::tracked(returns(copy))]
fn external_value(db: &dyn View) -> i64 {
    db.report_untracked_read();
    db.record();
    db.external()
}

#[test]
fn refresh() {
    let mut db = AppDb::default();
    let input = Input::new(&db, 11);
    db.external.store(17, Ordering::SeqCst);
    assert_eq!(external_value(&db), 17);
    let calls = db.calls.load(Ordering::SeqCst);
    db.external.store(29, Ordering::SeqCst);
    input.set_value(&mut db).to(12);
    assert_eq!(external_value(&db), 29);
    assert!(db.calls.load(Ordering::SeqCst) > calls);
    let calls = db.calls.load(Ordering::SeqCst);
    db.external.store(-4, Ordering::SeqCst);
    db.synthetic_write(Durability::LOW);
    assert_eq!(external_value(&db), -4);
    assert!(db.calls.load(Ordering::SeqCst) > calls);
    assert_eq!(input.value(&db), 12);
}

#[test]
fn legal_changes() {
    let mut db = AppDb::default();
    let first = Input::new(&db, 41);
    let second = Input::new(&db, -8);
    db.external.store(5, Ordering::SeqCst);
    assert_eq!(external_value(&db), 5);
    for (durability, external) in [(Durability::LOW, 6), (Durability::MEDIUM, 7), (Durability::HIGH, 8)] {
        // Each accepted synthetic change advances the revision, so the
        // external-state computation runs again and observes the new state.
        let calls = db.calls.load(Ordering::SeqCst);
        db.external.store(external, Ordering::SeqCst);
        db.synthetic_write(durability);
        assert_eq!(external_value(&db), external);
        assert_eq!(db.calls.load(Ordering::SeqCst), calls + 1);
        assert_eq!(first.value(&db), 41);
        assert_eq!(second.value(&db), -8);
    }
}

#[test]
fn synthetic_durability() {
    use durability_cost::*;
    // A synthetic change of each level leaves results whose dependencies are
    // all more durable than that level cheap to revalidate.
    for (kind, level, label) in [(1, Durability::LOW, "low over medium"),
                                 (0, Durability::MEDIUM, "medium over high"),
                                 (4, Durability::HIGH, "high over never-changing")] {
        let mut db = velnora::DatabaseImpl::new();
        let small = build(&mut db, SMALL, kind);
        let large = build(&mut db, LARGE, kind);
        assert_constant(&mut db, label, small, large,
                        &mut |db: &mut velnora::DatabaseImpl| db.synthetic_write(level));
    }
}

#[test]
fn immutable_change() {
    let mut db = AppDb::default();
    let input = Input::new(&db, 73);
    db.synthetic_write(Durability::LOW);
    assert_eq!(input.value(&db), 73);
    let failure = catch_unwind(AssertUnwindSafe(|| db.synthetic_write(Durability::NEVER_CHANGE)));
    assert!(failure.is_err(), "Immutable change was accepted");
    assert_eq!(input.value(&db), 73);
}
'''


@pytest.fixture(scope="module")
def f09_client():
    with rust_project(
        product_dir=Path("/app"), product_name="velnora",
        cargo=Path("/usr/local/bin/cargo"), sources={"src/lib.rs": F09_RUST + F01_DURABILITY_RUST},
    ) as project:
        built = project.build_tests(args=("--lib",))
        yield project, built.executable("suite_client")
