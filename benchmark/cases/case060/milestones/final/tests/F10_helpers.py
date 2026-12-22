# feature: F10
"""Rust consumer for producer-specified results."""
from pathlib import Path
import pytest
from _helpers import rust_project

F10_RUST = r'''
use velnora::Setter;
use std::sync::Mutex;
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::sync::{Arc, mpsc};
use std::time::Duration;

#[velnora::db]
trait View: velnora::Database { fn record(&self, n: u32); }
#[velnora::db]
#[derive(Default)]
struct Db { storage: velnora::Storage<Self>, calls: Mutex<Vec<u32>> }
#[velnora::db]
impl velnora::Database for Db {}
#[velnora::db]
impl View for Db { fn record(&self, n:u32) { self.calls.lock().unwrap().push(n); } }
#[velnora::input]
struct Input { #[returns(copy)] mode: u32 }
#[velnora::tracked]
struct Entity<'db> { #[returns(copy)] number: u32 }
#[velnora::tracked(returns(copy), specify)]
fn value<'db>(db: &'db dyn View, e: Entity<'db>) -> u32 {
    db.record(e.number(db)); e.number(db) + 10
}
#[velnora::tracked(returns(copy), specify)]
fn second<'db>(_db: &'db dyn View, _e: Entity<'db>) -> u32 { 400 }
#[velnora::tracked(returns(copy))]
fn produce(db: &dyn View, input: Input) -> (Entity<'_>, Entity<'_>) {
    let mode = input.mode(db);
    let a = Entity::new(db, 1); let b = Entity::new(db, 2);
    if mode == 1 { value::specify(db, a, 101); }
    if mode == 2 { value::specify(db, a, 202); }
    (a,b)
}
#[velnora::tracked(returns(copy))]
fn established(db: &dyn View, _input: Input) -> u32 {
    let e = Entity::new(db, 3);
    let before = value(db,e);
    value::specify(db,e,999);
    assert_eq!(before,13);
    value(db,e)
}
#[velnora::tracked(returns(copy))]
fn foreign(db: &dyn View, input: Input) {
    let (e,_) = produce(db,input);
    value::specify(db,e,999);
}
#[velnora::tracked(returns(copy))]
fn same_producer(db: &dyn View, input: Input, other: Input, attempt: bool) -> Entity<'_> {
    if attempt {
        let e = same_producer(db,other,other,false);
        value::specify(db,e,999);
        e
    } else {
        let e = Entity::new(db,input.mode(db));
        value::specify(db,e,55);
        e
    }
}
#[velnora::tracked(returns(copy))]
fn legal_assignments(db: &dyn View, _input: Input) -> (u32,u32,u32) {
    let a = Entity::new(db, 7); let b = Entity::new(db, 8);
    value::specify(db,a,71); value::specify(db,b,81);
    second::specify(db,a,72);
    (value(db,a), value(db,b), second(db,a))
}
#[velnora::tracked(returns(copy))]
fn duplicate(db: &dyn View, _input: Input) {
    let a = Entity::new(db, 7);
    value::specify(db,a,71);
    value::specify(db,a,73);
}
#[test]
fn supplied_and_ordinary() {
    let db = Db::default(); let input = Input::new(&db,1);
    let (a,b) = produce(&db,input);
    assert_eq!(value(&db,a),101); assert_eq!(value(&db,b),12);
    assert_eq!(*db.calls.lock().unwrap(),vec![2]);
}
#[test]
fn rerun_producer() {
    let mut db = Db::default(); let input = Input::new(&db,1);
    let (a,_) = produce(&db,input); assert_eq!(value(&db,a),101);
    input.set_mode(&mut db).to(2);
    let (a,_) = produce(&db,input); assert_eq!(value(&db,a),202);
    input.set_mode(&mut db).to(0);
    let (a,_) = produce(&db,input); assert_eq!(value(&db,a),11);
    assert_eq!(*db.calls.lock().unwrap(),vec![1]);
}
#[test]
fn established_result() {
    let db = Db::default(); let input = Input::new(&db,0);
    assert_eq!(established(&db,input),13);
    assert_eq!(*db.calls.lock().unwrap(),vec![3]);
}
#[test]
fn invalid_owner() {
    let db = Db::default(); let input = Input::new(&db,1);
    let (e,_) = produce(&db,input); assert_eq!(value(&db,e),101);
    assert!(catch_unwind(AssertUnwindSafe(|| value::specify(&db,e,999))).is_err());
    assert!(catch_unwind(AssertUnwindSafe(|| foreign(&db,input))).is_err());
    let other = Input::new(&db,4);
    let owned = same_producer(&db,other,other,false);
    assert_eq!(value(&db,owned),55);
    assert!(catch_unwind(AssertUnwindSafe(|| same_producer(&db,input,other,true))).is_err());
}
#[test]
fn duplicate_assignment() {
    let db = Db::default(); let input = Input::new(&db,0);
    assert_eq!(legal_assignments(&db,input), (71,81,72));
    assert!(catch_unwind(AssertUnwindSafe(|| duplicate(&db,input))).is_err());
}

struct Handshake {
    entered_tx: mpsc::Sender<()>, entered_rx: Mutex<mpsc::Receiver<()>>,
    release_tx: mpsc::Sender<()>, release_rx: Mutex<mpsc::Receiver<()>>,
}
#[velnora::db]
trait ConcurrentView: velnora::Database {
    fn clone_handle(&self) -> ConcurrentDb;
    fn handshake(&self) -> &Handshake;
}
#[velnora::db]
#[derive(Clone)]
struct ConcurrentDb { storage: velnora::Storage<Self>, handshake: Arc<Handshake> }
#[velnora::db]
impl velnora::Database for ConcurrentDb {}
#[velnora::db]
impl ConcurrentView for ConcurrentDb {
    fn clone_handle(&self) -> ConcurrentDb { self.clone() }
    fn handshake(&self) -> &Handshake { &self.handshake }
}
#[velnora::tracked(returns(copy), specify)]
fn held_value<'db>(db: &'db dyn ConcurrentView, e: Entity<'db>) -> u32 {
    db.handshake().entered_tx.send(()).unwrap();
    db.handshake().release_rx.lock().unwrap().recv_timeout(Duration::from_secs(10))
        .expect("ordinary query was not released");
    e.number(db) + 10
}
#[velnora::tracked(returns(copy))]
fn concurrent_producer(db: &dyn ConcurrentView, _input: Input) -> (u32,u32) {
    let e = Entity::new(db, 6);
    let handle = db.clone_handle();
    std::thread::scope(|scope| {
        let worker = scope.spawn(move || held_value(&handle, e));
        db.handshake().entered_rx.lock().unwrap().recv_timeout(Duration::from_secs(10))
            .expect("ordinary query did not start");
        held_value::specify(db,e,999);
        db.handshake().release_tx.send(()).unwrap();
        let first = worker.join().unwrap();
        (first, held_value(db,e))
    })
}
#[test]
fn running_result() {
    let (entered_tx, entered_rx) = mpsc::channel();
    let (release_tx, release_rx) = mpsc::channel();
    let db = ConcurrentDb { storage: velnora::Storage::default(), handshake: Arc::new(Handshake {
        entered_tx, entered_rx: Mutex::new(entered_rx), release_tx, release_rx: Mutex::new(release_rx),
    }) };
    let input = Input::new(&db,0);
    assert_eq!(concurrent_producer(&db,input), (16,16));
}
'''

@pytest.fixture(scope="module")
def f10_client():
    with rust_project(product_dir=Path("/app"), product_name="velnora",
                      cargo=Path("/usr/local/bin/cargo"), sources={"src/lib.rs": F10_RUST}) as project:
        built = project.build_tests(args=("--lib",))
        yield project, built.executable("suite_client")
