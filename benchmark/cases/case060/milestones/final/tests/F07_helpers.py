# feature: F07
"""Rust consumers for interned value acceptance tests."""
from pathlib import Path

import pytest
from _helpers import rust_project

F07_RUST = r'''
use velnora::{Database, Durability, Setter};
use velnora::plumbing::AsId;
use std::hash::{Hash, Hasher};

#[derive(Clone, Debug, Eq, PartialEq, velnora::VelnoraValue)]
struct Key(u32);
impl Hash for Key { fn hash<H: Hasher>(&self, h: &mut H) { 0u8.hash(h); } }
#[velnora::input]
struct Input { #[returns(copy)] value: u32 }
#[velnora::interned]
struct Single<'db> { value: Key }
#[velnora::interned]
struct Pair<'db> { left: Key, right: Key }
#[velnora::interned]
struct Text<'db> { value: String }
#[velnora::interned]
struct Nested<'db> { #[returns(copy)] inner: Text<'db>, value: u32 }
#[velnora::interned(revisions = 4)]
struct Window<'db> { value: Key }
#[velnora::interned(revisions = usize::MAX)]
struct Permanent<'db> { value: Key }
#[velnora::tracked(returns(copy))]
fn single(db: &dyn Database, input: Input, n: u32) -> Single<'_> {
    let _ = input.value(db); Single::new(db, Key(n))
}
#[velnora::tracked(returns(copy))]
fn other(db: &dyn Database, input: Input, n: u32) -> Single<'_> {
    let _ = input.value(db); Single::new(db, Key(n))
}
#[velnora::tracked(returns(copy))]
fn window(db: &dyn Database, input: Input, n: u32) -> Window<'_> {
    let _ = input.value(db); Window::new(db, Key(n))
}
#[velnora::tracked(returns(copy))]
fn permanent(db: &dyn Database, input: Input, n: u32) -> Permanent<'_> {
    let _ = input.value(db); Permanent::new(db, Key(n))
}

#[test]
fn identity() {
    let db = velnora::DatabaseImpl::new(); let input = Input::new(&db, 0);
    let a = single(&db,input,7); let b = other(&db,input,7); let c = single(&db,input,8);
    assert!(a == b); assert!(a != c); assert_eq!((a.value(&db).0,c.value(&db).0),(7,8));
    let p = Pair::new(&db, Key(1), Key(2));
    assert!(p == Pair::new(&db, Key(1), Key(2)));
    assert!(p != Pair::new(&db, Key(2), Key(2)));
    assert!(p != Pair::new(&db, Key(1), Key(3)));
}
#[test]
fn nested_borrowed() {
    let db = velnora::DatabaseImpl::new();
    let owned = Text::new(&db, String::from("alpha"));
    let borrowed = Text::new(&db, "alpha"); let different = Text::new(&db, "beta");
    assert!(owned == borrowed); assert!(owned != different);
    let n = Nested::new(&db, owned, 42); let n2 = Nested::new(&db, borrowed, 42);
    assert!(n == n2); assert!(n != Nested::new(&db, different, 42));
    assert_eq!(n.inner(&db).value(&db), "alpha"); assert_eq!(*n.value(&db), 42);
}
#[test]
fn immutable_values() {
    let db = velnora::DatabaseImpl::new();
    let old = Text::new(&db, "before"); let new = Text::new(&db, "after");
    assert!(old != new); assert_eq!(old.value(&db), "before"); assert_eq!(new.value(&db), "after");
}
#[test]
fn retention_window() {
    let mut selected_db = velnora::DatabaseImpl::new();
    let selected_input = Input::new(&selected_db, 0);
    let selected = window(&selected_db, selected_input, 0).as_id();
    for n in 1..=3 {
        selected_db.synthetic_write(Durability::LOW);
        assert_eq!(window(&selected_db, selected_input, n).value(&selected_db).0, n);
    }
    assert_eq!(window(&selected_db, selected_input, 0).as_id(), selected);
    let mut db = velnora::DatabaseImpl::new(); let input = Input::new(&db, 0);
    let s = single(&db,input,0).as_id(); let w = window(&db,input,0).as_id();
    for _ in 0..5 { db.synthetic_write(Durability::LOW); }
    for n in 1..=2 {
        db.synthetic_write(Durability::LOW);
        assert_eq!(single(&db,input,n).value(&db).0,n);
        assert_eq!(window(&db,input,n).value(&db).0,n);
    }
    assert_eq!(single(&db,input,0).as_id(),s); assert_eq!(window(&db,input,0).as_id(),w);
    for n in 3..=5 {
        db.synthetic_write(Durability::LOW);
        assert_eq!(single(&db,input,0).as_id(),s);
        assert_eq!(window(&db,input,0).as_id(),w);
        assert_eq!(single(&db,input,n).value(&db).0,n);
        assert_eq!(window(&db,input,n).value(&db).0,n);
    }
}
#[test]
fn permanent_retention() {
    let mut db = velnora::DatabaseImpl::new();
    let low = Input::new(&db, 0);
    let high = Input::builder(0).durability(Durability::HIGH).new(&db);
    let p = permanent(&db,low,0).as_id();
    let outside = Single::new(&db, Key(100)).as_id();
    let durable = single(&db,high,200).as_id();
    for n in 1..20 {
        db.synthetic_write(Durability::LOW);
        assert_eq!(single(&db,low,n).value(&db).0,n);
        assert_eq!(permanent(&db,low,n).value(&db).0,n);
    }
    let a = permanent(&db,low,0); assert_eq!(a.as_id(),p); assert_eq!(a.value(&db).0,0);
    let b = Single::new(&db,Key(100)); assert_eq!(b.as_id(),outside); assert_eq!(b.value(&db).0,100);
    let c = single(&db,high,200); assert_eq!(c.as_id(),durable); assert_eq!(c.value(&db).0,200);
}
'''

@pytest.fixture(scope="module")
def f07_client():
    with rust_project(product_dir=Path("/app"), product_name="velnora",
                      cargo=Path("/usr/local/bin/cargo"), sources={"src/lib.rs": F07_RUST}) as project:
        built = project.build_tests(args=("--lib",))
        yield project, built.executable("suite_client")
