# feature: F13
from pathlib import Path
import pytest
from _helpers import rust_project

F13_RUST = r'''
use velnora::Setter;
use std::sync::{Arc, mpsc, Mutex, atomic::{AtomicBool, Ordering}};

#[velnora::input]
struct Input { #[returns(copy)] value: u32 }
#[velnora::tracked(returns(copy))]
fn seed(db: &dyn velnora::Database, x: Input) -> u32 { x.value(db) }
static IDS: Mutex<Vec<(velnora::Id, Input)>> = Mutex::new(Vec::new());
fn selected(db: &dyn velnora::Database, id: velnora::Id, x: Input, cyclic: bool) -> u32 {
    assert!(cyclic); IDS.lock().unwrap().push((id, x)); seed(db, x)
}
#[velnora::tracked(returns(copy), cycle_result = selected)]
fn single(db: &dyn velnora::Database, x: Input, cyclic: bool) -> u32 {
    if cyclic { single(db, x, cyclic) + 1 } else { x.value(db) + 10 }
}
fn select_a(_: &dyn velnora::Database, _: velnora::Id, _: Input) -> u32 { 21 }
fn select_b(_: &dyn velnora::Database, _: velnora::Id, _: Input) -> u32 { 34 }
#[velnora::tracked(returns(copy), cycle_result = select_a)]
fn a(db: &dyn velnora::Database, x: Input) -> u32 { b(db, x) + 1 }
#[velnora::tracked(returns(copy), cycle_result = select_b)]
fn b(db: &dyn velnora::Database, x: Input) -> u32 { a(db, x) + 2 }

#[velnora::tracked]
struct Item<'db> { #[returns(copy)] value: u32 }
#[velnora::tracked(returns(copy))]
fn make(db: &dyn velnora::Database, x: Input) -> Item<'_> { Item::new(db, x.value(db)) }
#[velnora::tracked(returns(copy), cycle_result = |db, _, x| make(db, x))]
fn good_item(db: &dyn velnora::Database, x: Input) -> Item<'_> { good_item(db, x) }
#[velnora::tracked(returns(copy), cycle_result = |db, _, x: Input| Item::new(db, x.value(db)))]
fn bad_item(db: &dyn velnora::Database, x: Input) -> Item<'_> { bad_item(db, x) }

#[velnora::db]
trait Cross: velnora::Database { fn meet(&self, side: usize); }
struct Gates { send: [mpsc::Sender<()>; 2], recv: [Mutex<mpsc::Receiver<()>>; 2], entered: [AtomicBool; 2] }
#[velnora::db]
#[derive(Clone)]
struct Db { storage: velnora::Storage<Self>, gates: Arc<Gates> }
#[velnora::db] impl velnora::Database for Db {}
#[velnora::db] impl Cross for Db {
    fn meet(&self, side: usize) { if !self.gates.entered[side].swap(true, Ordering::SeqCst) {
        self.gates.send[side].send(()).unwrap();
        self.gates.recv[side].lock().unwrap().recv_timeout(std::time::Duration::from_secs(10)).unwrap();
    } }
}
#[velnora::tracked(returns(copy), cycle_result = |db, _, x: Input| x.value(db))]
fn cross_a(db: &dyn Cross, x: Input) -> u32 { db.meet(0); cross_b(db, x) + 1 }
#[velnora::tracked(returns(copy), cycle_result = |db, _, x: Input| x.value(db) + 100)]
fn cross_b(db: &dyn Cross, x: Input) -> u32 { db.meet(1); cross_a(db, x) + 1 }

#[test]
fn results() {
    for first in [true, false] {
        let db = velnora::DatabaseImpl::default(); let x = Input::new(&db, 7);
        assert_eq!(single(&db, x, false), 17);
        assert_eq!(single(&db, x, true), 7);
        if first { assert_eq!(a(&db, x), 21); } else { assert_eq!(b(&db, x), 34); }
        assert_eq!(a(&db, x), 21); assert_eq!(b(&db, x), 34);
    }
}
#[test]
fn context_and_refresh() {
    IDS.lock().unwrap().clear();
    let mut db = velnora::DatabaseImpl::default(); let x = Input::new(&db, 8);
    assert_eq!(single(&db, x, true), 8);
    x.set_value(&mut db).to(19);
    assert_eq!(single(&db, x, true), 19);
    let records = IDS.lock().unwrap(); assert!(records.len() >= 2);
    assert!(records.iter().all(|(id, arg)| *id == records[0].0 && *arg == x));
}
#[test]
fn entities() {
    let db = velnora::DatabaseImpl::default(); let x = Input::new(&db, 47);
    assert_eq!(good_item(&db, x).value(&db), 47);
    assert!(std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| bad_item(&db, x))).is_err());
}
#[test]
fn shared() {
    let (left_tx, left_rx) = mpsc::channel();
    let (right_tx, right_rx) = mpsc::channel();
    let gates = Arc::new(Gates { send: [left_tx, right_tx], recv: [Mutex::new(right_rx), Mutex::new(left_rx)],
        entered: [AtomicBool::new(false), AtomicBool::new(false)] });
    let mut db = Db { storage: velnora::Storage::default(), gates };
    let x = Input::new(&db, 5);
    for value in [5, 13] {
        if value != 5 { x.set_value(&mut db).to(value); for gate in &db.gates.entered { gate.store(false, Ordering::SeqCst); } }
        let left = db.clone(); let right = db.clone();
        let t1 = std::thread::spawn(move || cross_a(&left, x));
        let t2 = std::thread::spawn(move || cross_b(&right, x));
        assert_eq!(t1.join().unwrap(), value); assert_eq!(t2.join().unwrap(), value + 100);
    }
}
'''

@pytest.fixture(scope="module")
def f13_client():
    with rust_project(product_dir=Path('/app'), product_name='velnora', cargo=Path('/usr/local/bin/cargo'), sources={'src/lib.rs': F13_RUST}) as project:
        built = project.build_tests(args=('--lib',))
        yield project, built.executable('suite_client')
