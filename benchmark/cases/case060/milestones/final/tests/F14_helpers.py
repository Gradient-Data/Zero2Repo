# feature: F14
from pathlib import Path
import pytest
from _helpers import rust_project

F14_RUST = r'''
use velnora::Database as _;
use std::sync::{Arc, Weak, atomic::{AtomicUsize, Ordering}};

#[velnora::input]
struct Key { #[returns(copy)] value: u32 }
static INNER: AtomicUsize = AtomicUsize::new(0);
static OUTER: AtomicUsize = AtomicUsize::new(0);

#[velnora::tracked(returns(clone))]
fn unlimited(db: &dyn velnora::Database, key: Key) -> Arc<u32> { Arc::new(key.value(db)) }
#[velnora::tracked(returns(clone), lru = 2)]
fn bounded(db: &dyn velnora::Database, key: Key) -> Arc<u32> {
    INNER.fetch_add(1, Ordering::SeqCst); Arc::new(key.value(db))
}
#[velnora::tracked(returns(clone), lru = 1)]
fn other(db: &dyn velnora::Database, key: Key) -> Arc<u32> { Arc::new(key.value(db) + 100) }
#[velnora::tracked(returns(copy))]
fn caller(db: &dyn velnora::Database, key: Key) -> u32 {
    OUTER.fetch_add(1, Ordering::SeqCst); *bounded(db, key) + 10
}
fn keys(db: &dyn velnora::Database, n: u32) -> Vec<Key> { (0..n).map(|i| Key::new(db, i)).collect() }
fn get(f: fn(&dyn velnora::Database, Key) -> Arc<u32>, db: &dyn velnora::Database, key: Key, expected: u32) -> Weak<u32> {
    let result = f(db, key); assert_eq!(*result, expected); Arc::downgrade(&result)
}
fn alive(w: &Weak<u32>) -> bool { w.upgrade().is_some() }

#[test]
fn default_unlimited() {
    let mut db = velnora::DatabaseImpl::default(); let ks = keys(&db, 24);
    let refs: Vec<_> = ks.iter().enumerate().map(|(i, &k)| get(unlimited, &db, k, i as u32)).collect();
    db.synthetic_write(velnora::Durability::HIGH);
    assert!(refs.iter().all(alive));
    for (i, &k) in ks.iter().enumerate() { assert_eq!(*unlimited(&db, k), i as u32); }
    assert!(refs.iter().all(alive));
}
#[test]
fn capacities() {
    let mut db = velnora::DatabaseImpl::default(); let ks = keys(&db, 5);
    let a: Vec<_> = (0..3).map(|i| get(bounded, &db, ks[i], i as u32)).collect();
    let b: Vec<_> = (0..3).map(|i| get(other, &db, ks[i], i as u32 + 100)).collect();
    assert_eq!(*bounded(&db, ks[0]), 0);
    db.trigger_lru_eviction();
    assert_eq!(a.iter().map(alive).collect::<Vec<_>>(), vec![true, false, true]);
    assert_eq!(b.iter().map(alive).collect::<Vec<_>>(), vec![false, false, true]);
    bounded::set_lru_capacity(&mut db, 1);
    let a3 = get(bounded, &db, ks[3], 3);
    let b3 = get(other, &db, ks[3], 103);
    db.synthetic_write(velnora::Durability::HIGH);
    assert!(!alive(&a[0]) && !alive(&a[2]) && alive(&a3));
    assert!(!alive(&b[2]) && alive(&b3));
    bounded::set_lru_capacity(&mut db, 3);
    let a4 = get(bounded, &db, ks[4], 4);
    let a0 = get(bounded, &db, ks[0], 0);
    db.trigger_lru_eviction();
    assert!(alive(&a3) && alive(&a4) && alive(&a0) && alive(&b3));
}
#[test]
fn recompute_and_caller() {
    let mut db = velnora::DatabaseImpl::default(); let ks = keys(&db, 4);
    let old = get(bounded, &db, ks[0], 0);
    assert_eq!(caller(&db, ks[0]), 10);
    for i in 1..4 { assert_eq!(*bounded(&db, ks[i]), i as u32); }
    db.synthetic_write(velnora::Durability::HIGH);
    assert!(!alive(&old));
    let before = INNER.load(Ordering::SeqCst);
    let outer_before = OUTER.load(Ordering::SeqCst);
    assert_eq!(caller(&db, ks[0]), 10);
    assert_eq!(OUTER.load(Ordering::SeqCst), outer_before);
    assert_eq!(*bounded(&db, ks[0]), 0);
    assert!(INNER.load(Ordering::SeqCst) > before);
}
#[test]
fn disable() {
    let mut db = velnora::DatabaseImpl::default(); let ks = keys(&db, 6);
    let old: Vec<_> = (0..3).map(|i| get(bounded, &db, ks[i], i as u32)).collect();
    db.trigger_lru_eviction(); assert!(!alive(&old[0]));
    bounded::set_lru_capacity(&mut db, 0);
    let refs: Vec<_> = (0..6).map(|i| get(bounded, &db, ks[i], i as u32)).collect();
    db.synthetic_write(velnora::Durability::HIGH); db.trigger_lru_eviction();
    assert!(refs.iter().all(alive));
    for (i, &k) in ks.iter().enumerate() { assert_eq!(*bounded(&db, k), i as u32); }
}
'''

@pytest.fixture(scope='module')
def f14_client():
    with rust_project(product_dir=Path('/app'), product_name='velnora', cargo=Path('/usr/local/bin/cargo'), sources={'src/lib.rs': F14_RUST}) as project:
        built = project.build_tests(args=('--lib',))
        yield project, built.executable('suite_client')
