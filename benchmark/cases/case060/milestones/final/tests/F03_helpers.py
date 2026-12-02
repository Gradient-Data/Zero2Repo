# feature: F03
"""Application computations for incremental-query acceptance checks."""

from pathlib import Path

import pytest

from _helpers import rust_project


F03_RUST = r'''
use velnora::Setter;
use std::sync::Mutex;
use std::hash::{Hash, Hasher};
use std::panic::{catch_unwind, AssertUnwindSafe, panic_any};

#[velnora::db]
trait View: velnora::Database {
    fn record(&self, name: &'static str);
    fn offset(&self) -> i64;
}
#[velnora::db]
#[derive(Default)]
struct AppDb {
    storage: velnora::Storage<Self>,
    calls: Mutex<Vec<&'static str>>,
    offset: i64,
}
#[velnora::db]
impl velnora::Database for AppDb {}
#[velnora::db]
impl View for AppDb {
    fn record(&self, name: &'static str) { self.calls.lock().unwrap().push(name); }
    fn offset(&self) -> i64 { self.offset }
}
impl AppDb {
    fn count(&self, name: &str) -> usize {
        self.calls.lock().unwrap().iter().filter(|item| **item == name).count()
    }
    fn total(&self) -> usize { self.calls.lock().unwrap().len() }
}
#[velnora::input]
struct Data {
    #[returns(copy)] x: i64,
    #[returns(copy)] y: i64,
    #[returns(copy)] left: bool,
}
#[derive(Clone, Debug, PartialEq, Eq, velnora::VelnoraValue)]
struct Collision(i64);
impl Hash for Collision {
    fn hash<H: Hasher>(&self, state: &mut H) { 0_u8.hash(state); }
}
#[velnora::tracked(returns(copy))]
fn keyless(db: &dyn View) -> i64 {
    db.record("keyless");
    db.offset() * 3 + 2
}
#[velnora::tracked(returns(copy))]
fn read_x(db: &dyn View, data: Data) -> i64 {
    db.record("x");
    data.x(db) * 3 + 1
}
#[velnora::tracked(returns(copy))]
fn read_y(db: &dyn View, data: Data) -> i64 {
    db.record("y");
    data.y(db) - 4
}
#[velnora::tracked(returns(copy))]
fn ordered(db: &dyn View, data: Data, first: Collision, second: Collision) -> i64 {
    db.record("ordered");
    data.x(db) + first.0 * 100 + second.0
}
#[velnora::tracked(returns(copy))]
fn ignores_fields(db: &dyn View, _data: Data) -> i64 {
    db.record("ignores");
    37
}
#[velnora::tracked(returns(copy))]
fn outer(db: &dyn View, data: Data) -> i64 {
    db.record("outer");
    read_x(db, data) * 2
}
#[velnora::tracked(returns(copy))]
fn branch(db: &dyn View, data: Data) -> i64 {
    db.record("branch");
    if data.left(db) { read_x(db, data) } else { read_y(db, data) }
}

// Equality deliberately ignores provenance. A reader uses only the part that
// defines application equality, so either equal object may be retained.
#[derive(Clone, Debug, velnora::VelnoraValue)]
struct Classified { class: i64, provenance: i64 }
impl PartialEq for Classified {
    fn eq(&self, other: &Self) -> bool { self.class == other.class }
}
impl Eq for Classified {}
#[velnora::tracked]
fn classify(db: &dyn View, data: Data) -> Classified {
    db.record("classify");
    let n = data.x(db);
    Classified { class: n.abs(), provenance: n }
}
#[velnora::tracked(no_eq)]
fn classify_changed(db: &dyn View, data: Data) -> Classified {
    db.record("classify_changed");
    let n = data.x(db);
    Classified { class: n.abs(), provenance: n }
}
#[velnora::tracked(returns(copy))]
fn class_reader(db: &dyn View, data: Data) -> i64 {
    db.record("class_reader");
    classify(db, data).class + 10
}
#[velnora::tracked(returns(copy))]
fn changed_reader(db: &dyn View, data: Data) -> i64 {
    db.record("changed_reader");
    classify_changed(db, data).class + 10
}
#[derive(Debug, PartialEq, Eq)]
struct ApplicationFailure(i64);
#[velnora::tracked(returns(copy))]
fn fallible(db: &dyn View, data: Data) -> i64 {
    db.record("fallible");
    let n = data.x(db);
    if n < 0 { panic_any(ApplicationFailure(n)); }
    n * 5 + 6
}
#[velnora::tracked(returns(copy))]
fn fallible_outer(db: &dyn View, data: Data) -> i64 {
    db.record("fallible_outer");
    fallible(db, data) + 1
}

#[test]
fn keyed_results() {
    let mut a = AppDb { offset: 11, ..AppDb::default() };
    let b = AppDb { offset: -7, ..AppDb::default() };
    let ia = Data::new(&a, 5, 20, true);
    let ib = Data::new(&b, 19, 30, true);
    let same = Data::new(&a, 5, 20, true);
    assert_eq!(keyless(&a), 35);
    assert_eq!(keyless(&b), -19);
    assert_eq!(read_x(&a, ia), 16);
    assert_eq!(read_x(&b, ib), 58);
    assert_eq!(read_x(&a, same), 16);
    assert_eq!(a.count("x"), 2);
    for (first, second, expected) in [(2, 7, 212), (7, 2, 707), (2, 9, 214), (4, 7, 412)] {
        assert_eq!(ordered(&a, ia, Collision(first), Collision(second)), expected);
        assert_eq!(ordered(&a, ia, Collision(first), Collision(second)), expected);
    }
    assert_eq!(a.count("ordered"), 4);
    // The entity argument is part of the complete key as well, even when
    // two input identities have equal field contents.
    assert_eq!(ordered(&a, same, Collision(2), Collision(7)), 212);
    assert_eq!(ordered(&a, ia, Collision(2), Collision(7)), 212);
    assert_eq!(a.count("ordered"), 5);
    assert_eq!(a.count("keyless"), 1);
    assert_eq!(b.count("keyless"), 1);
    ia.set_x(&mut a).to(-8);
    assert_eq!(read_x(&a, ia), -23);
    assert_eq!(read_x(&a, same), 16);
    assert_eq!(read_x(&b, ib), 58);
    assert_eq!(keyless(&a), 35);
}
#[test]
fn demand_only() {
    let mut db = AppDb::default();
    let data = Data::new(&db, 4, 9, true);
    assert_eq!(db.total(), 0);
    data.set_x(&mut db).to(8);
    assert_eq!(db.total(), 0);
    assert_eq!(outer(&db, data), 50);
    assert_eq!(db.count("outer"), 1);
    assert_eq!(db.count("x"), 1);
    data.set_x(&mut db).to(13);
    assert_eq!(db.total(), 2);
    assert_eq!(outer(&db, data), 80);
    assert_eq!(db.count("outer"), 2);
    assert_eq!(db.count("x"), 2);
    data.set_x(&mut db).to(-2);
    assert_eq!(db.total(), 4);
    assert_eq!(read_x(&db, data), -5);
    assert_eq!(db.count("x"), 3);
    assert_eq!(db.count("outer"), 2);
}
#[test]
fn independent_reuse() {
    let mut db = AppDb::default();
    let a = Data::new(&db, 6, 18, true);
    let b = Data::new(&db, -3, 7, false);
    for _ in 0..3 {
        assert_eq!(read_x(&db, a), 19);
        assert_eq!(read_y(&db, a), 14);
        assert_eq!(read_x(&db, b), -8);
        assert_eq!(read_y(&db, b), 3);
        assert_eq!(outer(&db, a), 38);
    }
    assert_eq!((db.count("x"), db.count("y"), db.count("outer")), (2, 2, 1));
    // A later revision with no relevant writes has the same reuse guarantee.
    let unrelated = Data::new(&db, 100, 200, true);
    unrelated.set_y(&mut db).to(201);
    assert_eq!(outer(&db, a), 38);
    assert_eq!(read_y(&db, b), 3);
    assert_eq!((db.count("x"), db.count("y"), db.count("outer")), (2, 2, 1));
}
#[test]
fn precise_dependencies() {
    let mut db = AppDb::default();
    let a = Data::new(&db, 10, 30, true);
    let b = Data::new(&db, 10, 30, true);
    assert_eq!(outer(&db, a), 62);
    assert_eq!(ignores_fields(&db, a), 37);
    a.set_y(&mut db).to(-9);
    assert_eq!(outer(&db, a), 62);
    assert_eq!(ignores_fields(&db, a), 37);
    assert_eq!((db.count("outer"), db.count("x"), db.count("ignores")), (1, 1, 1));
    b.set_x(&mut db).to(48);
    assert_eq!(outer(&db, a), 62);
    assert_eq!((db.count("outer"), db.count("x")), (1, 1));
    a.set_x(&mut db).to(14);
    assert_eq!(outer(&db, a), 86);
    assert_eq!(ignores_fields(&db, a), 37);
    assert_eq!((db.count("outer"), db.count("x"), db.count("ignores")), (2, 2, 1));
}
#[test]
fn writes_are_changes() {
    let mut db = AppDb::default();
    let data = Data::new(&db, 7, 40, true);
    assert_eq!(read_x(&db, data), 22);
    for (n, expected, count) in [(-4, -11, 2), (-4, -11, 3), (12, 37, 4)] {
        data.set_x(&mut db).to(n);
        assert_eq!(read_x(&db, data), expected);
        assert_eq!(db.count("x"), count);
        assert_eq!(read_x(&db, data), expected);
        assert_eq!(db.count("x"), count);
    }
}
#[test]
fn result_equality() {
    let mut db = AppDb::default();
    let data = Data::new(&db, 8, 0, true);
    assert_eq!(class_reader(&db, data), 18);
    assert_eq!(changed_reader(&db, data), 18);
    data.set_x(&mut db).to(-8);
    assert_eq!(class_reader(&db, data), 18);
    assert_eq!(changed_reader(&db, data), 18);
    assert_eq!((db.count("classify"), db.count("classify_changed")), (2, 2));
    assert_eq!((db.count("class_reader"), db.count("changed_reader")), (1, 2));
    data.set_x(&mut db).to(3);
    assert_eq!(class_reader(&db, data), 13);
    assert_eq!(changed_reader(&db, data), 13);
    assert_eq!((db.count("classify"), db.count("classify_changed")), (3, 3));
    assert_eq!((db.count("class_reader"), db.count("changed_reader")), (2, 3));
    assert_eq!(changed_reader(&db, data), 13);
    assert_eq!(db.count("changed_reader"), 3);
}
#[test]
fn changing_branches() {
    let mut db = AppDb::default();
    let data = Data::new(&db, 3, 30, true);
    assert_eq!(branch(&db, data), 10);
    data.set_left(&mut db).to(false);
    assert_eq!(branch(&db, data), 26);
    assert_eq!(db.count("branch"), 2);
    data.set_x(&mut db).to(12);
    assert_eq!(branch(&db, data), 26);
    assert_eq!(db.count("branch"), 2);
    data.set_y(&mut db).to(50);
    assert_eq!(branch(&db, data), 46);
    assert_eq!(db.count("branch"), 3);
    data.set_left(&mut db).to(true);
    assert_eq!(branch(&db, data), 37);
    assert_eq!(db.count("branch"), 4);
    data.set_y(&mut db).to(-10);
    assert_eq!(branch(&db, data), 37);
    assert_eq!(db.count("branch"), 4);
    data.set_x(&mut db).to(-2);
    assert_eq!(branch(&db, data), -5);
    assert_eq!(db.count("branch"), 5);
}
#[test]
fn failure_and_retry() {
    let mut db = AppDb::default();
    let data = Data::new(&db, 2, 0, true);
    assert_eq!(fallible_outer(&db, data), 17);
    for n in [-7, -19] {
        data.set_x(&mut db).to(n);
        let failure = catch_unwind(AssertUnwindSafe(|| fallible_outer(&db, data)))
            .expect_err("Application failure became a successful query result");
        assert_eq!(failure.downcast_ref::<ApplicationFailure>(), Some(&ApplicationFailure(n)));
    }
    data.set_x(&mut db).to(9);
    assert_eq!(fallible_outer(&db, data), 52);
    assert_eq!(db.count("fallible"), 4);
    // Dependency verification may propagate failure before entering this
    // caller body; the failure path does not promise a caller invocation.
    let recovered_calls = db.count("fallible_outer");
    assert_eq!(fallible_outer(&db, data), 52);
    assert_eq!(db.count("fallible"), 4);
    assert_eq!(db.count("fallible_outer"), recovered_calls);
}
'''


@pytest.fixture(scope="module")
def f03_client():
    with rust_project(
        product_dir=Path("/app"), product_name="velnora",
        cargo=Path("/usr/local/bin/cargo"), sources={"src/lib.rs": F03_RUST},
    ) as project:
        built = project.build_tests(args=("--lib",))
        yield project, built.executable("suite_client")
