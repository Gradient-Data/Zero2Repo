# feature: F11
"""Rust client for accumulator behavior."""
from pathlib import Path

import pytest

from _helpers import rust_project

F11_RUST = r'''
use velnora::{Accumulator, Setter};
use std::sync::Mutex;
use std::panic::{catch_unwind, AssertUnwindSafe};

#[velnora::db]
trait View: velnora::Database { fn record(&self, name: &'static str); }
#[velnora::db]
#[derive(Default)]
struct Db { storage: velnora::Storage<Self>, calls: Mutex<Vec<&'static str>> }
#[velnora::db]
impl velnora::Database for Db {}
#[velnora::db]
impl View for Db {
    fn record(&self, name: &'static str) { self.calls.lock().unwrap().push(name); }
}
impl Db {
    fn count(&self, name: &str) -> usize {
        self.calls.lock().unwrap().iter().filter(|v| **v == name).count()
    }
}
#[velnora::input]
struct Input { #[returns(copy)] n: i32, #[returns(copy)] branch: bool, #[returns(copy)] other: i32 }
#[velnora::accumulator]
struct Note(i32);
#[velnora::accumulator]
struct Other(i32);

#[velnora::tracked(returns(copy))]
fn leaf(db: &dyn View, data: Input, key: i32) -> i32 {
    db.record("leaf");
    Note(data.n(db) + key).accumulate(db);
    Other(key * 10).accumulate(db);
    7
}
#[velnora::tracked(returns(copy))]
fn middle(db: &dyn View, data: Input) -> i32 {
    Note(20).accumulate(db);
    leaf(db, data, 1);
    Note(21).accumulate(db);
    3
}
#[velnora::tracked(returns(copy))]
fn root(db: &dyn View, data: Input) -> i32 {
    db.record("root");
    Note(10).accumulate(db);
    middle(db, data);
    Note(11).accumulate(db);
    if data.branch(db) { leaf(db, data, 2); } else { leaf(db, data, 3); }
    Other(99).accumulate(db);
    42
}
#[velnora::tracked(returns(copy))]
fn shared(db: &dyn View, data: Input) { leaf(db, data, 1); }
#[velnora::tracked(returns(copy))]
fn duplicate_root(db: &dyn View, data: Input) {
    Note(5).accumulate(db);
    Note(5).accumulate(db);
    leaf(db, data, 1);
    shared(db, data);
    leaf(db, data, 1);
    leaf(db, data, 2);
}
#[velnora::tracked(returns(copy))]
fn consumer(db: &dyn View, data: Input) -> i32 {
    leaf::accumulated::<Note>(db, data, 1).iter().map(|v| v.0).sum()
}
fn notes(db: &Db, data: Input) -> Vec<i32> {
    root::accumulated::<Note>(db, data).iter().map(|v| v.0).collect()
}

#[test]
fn typed_current() {
    let mut db = Db::default(); let data = Input::new(&db, 4, true, 0);
    assert_eq!(notes(&db, data), vec![10, 11, 20, 21, 5, 6]);
    assert_eq!(root::accumulated::<Other>(&db, data).iter().map(|v| v.0).collect::<Vec<_>>(), vec![99, 10, 20]);
    assert_eq!(root(&db, data), 42);
    data.set_n(&mut db).to(8);
    assert_eq!(notes(&db, data), vec![10, 11, 20, 21, 9, 10]);
    assert_eq!(root(&db, data), 42);
}
#[test]
fn ordering() {
    let db = Db::default(); let data = Input::new(&db, 4, true, 0);
    assert_eq!(notes(&db, data), vec![10, 11, 20, 21, 5, 6]);
}
#[test]
fn duplicates() {
    let db = Db::default(); let data = Input::new(&db, 4, true, 0);
    let values: Vec<_> = duplicate_root::accumulated::<Note>(&db, data).iter().map(|v| v.0).collect();
    assert_eq!(values, vec![5, 5, 5, 6]);
}
#[test]
fn replacement_and_reuse() {
    let mut db = Db::default(); let data = Input::new(&db, 4, true, 0);
    assert_eq!(notes(&db, data), vec![10, 11, 20, 21, 5, 6]);
    assert_eq!(db.count("leaf"), 2);
    data.set_other(&mut db).to(1);
    assert_eq!(notes(&db, data), vec![10, 11, 20, 21, 5, 6]);
    assert_eq!(db.count("leaf"), 2);
    data.set_n(&mut db).to(8);
    assert_eq!(notes(&db, data), vec![10, 11, 20, 21, 9, 10]);
    assert_eq!(db.count("leaf"), 4);
    assert_eq!(root(&db, data), 42);
    data.set_branch(&mut db).to(false);
    assert_eq!(notes(&db, data), vec![10, 11, 20, 21, 9, 11]);
    assert_eq!(root(&db, data), 42);
    data.set_branch(&mut db).to(true);
    assert_eq!(notes(&db, data), vec![10, 11, 20, 21, 9, 10]);
}
#[test]
fn accumulated_dependency() {
    let mut db = Db::default(); let data = Input::new(&db, 4, true, 0);
    assert_eq!(consumer(&db, data), 5);
    data.set_n(&mut db).to(12);
    assert_eq!(consumer(&db, data), 13);
}
#[test]
fn missing_producer() {
    let db = Db::default(); let data = Input::new(&db, 4, true, 0);
    assert_eq!(leaf::accumulated::<Note>(&db, data, 1).iter().map(|v| v.0).collect::<Vec<_>>(), vec![5]);
    assert!(catch_unwind(AssertUnwindSafe(|| Note(8).accumulate(&db))).is_err());
}
'''

@pytest.fixture(scope="module")
def f11_client():
    with rust_project(product_dir=Path("/app"), product_name="velnora",
                      cargo=Path("/usr/local/bin/cargo"), sources={"src/lib.rs": F11_RUST}) as project:
        built = project.build_tests(args=("--lib",))
        yield project, built.executable("suite_client")
