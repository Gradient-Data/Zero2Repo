# feature: F05
from pathlib import Path
import pytest
from _helpers import rust_project

F05_RUST = r'''
use velnora::{Database, Setter, Cancelled};
use std::sync::{Arc, Mutex, mpsc};
use std::time::Duration;
use std::thread;
const LIMIT: Duration = Duration::from_secs(10);
fn recv<T>(r: &mpsc::Receiver<T>) -> T { r.recv_timeout(LIMIT).expect("operation timed out") }
#[velnora::db]
trait View: Database { fn control(&self) -> &Control; }
struct Control { entered: mpsc::Sender<()>, release: Mutex<mpsc::Receiver<()>>, calls: Mutex<usize>, explicit: bool }
#[velnora::db]
#[derive(Clone)]
struct Db { storage: velnora::Storage<Self>, control: Arc<Control> }
#[velnora::db]
impl Database for Db {}
#[velnora::db]
impl View for Db { fn control(&self) -> &Control { &self.control } }
fn setup(explicit: bool) -> (Db, mpsc::Receiver<()>, mpsc::Sender<()>, mpsc::Receiver<()>, mpsc::Receiver<()>) {
 let (et, er) = mpsc::channel(); let (rt, rr) = mpsc::channel();
 let (bt, br) = mpsc::channel(); let (ct, cr) = mpsc::channel();
 let storage = velnora::Storage::new(Some(Box::new(move |e| match e.kind {
  velnora::EventKind::WillBlockOn { .. } => { bt.send(()).unwrap(); },
  velnora::EventKind::DidSetCancellationFlag => { ct.send(()).unwrap(); }, _ => ()
 })));
 (Db { storage, control: Arc::new(Control { entered: et, release: Mutex::new(rr), calls: Mutex::new(0), explicit }) }, er, rt, br, cr)
}
#[velnora::input]
struct Input { #[returns(copy)] value: i32 }
#[velnora::tracked(returns(copy))]
fn inner(db: &dyn View, i: Input) -> i32 { i.value(db) * 3 }
#[velnora::tracked(returns(copy))]
fn held(db: &dyn View, i: Input) -> i32 {
 let n = { let mut c = db.control().calls.lock().unwrap(); *c += 1; *c };
 if n == 1 { db.control().entered.send(()).unwrap(); db.control().release.lock().unwrap().recv_timeout(LIMIT).unwrap(); }
 if db.control().explicit {
  db.unwind_if_revision_cancelled();
  // FP-05.01/.03: this check, not a later query call, must terminate.
  panic!("explicit cancellation check returned");
 }
 inner(db, i) + 1
}
#[test]
fn local_checks() {
 for explicit in [true, false] {
  let (db, entered, release, _, _) = setup(explicit); let i = Input::new(&db, 4);
  // FP-05.01: tracked calls are cancellation points even when reused.
  assert_eq!(inner(&db, i), 12);
  let token = db.cancellation_token(); assert!(!token.is_cancelled());
  let worker = thread::spawn(move || Cancelled::catch(|| held(&db, i)));
  recv(&entered); token.cancel(); assert!(token.is_cancelled()); release.send(()).unwrap();
  assert!(matches!(worker.join().unwrap(), Err(Cancelled::Local)));
 }
}
#[test]
fn local_isolation() {
 let (db, entered, release, blocked, _) = setup(false); let i = Input::new(&db, 7);
 let a = db.clone(); let token = a.cancellation_token();
 let first = thread::spawn(move || Cancelled::catch(|| held(&a, i)));
 recv(&entered); let b = db.clone(); let second = thread::spawn(move || Cancelled::catch(|| held(&b, i)));
 recv(&blocked); token.cancel(); release.send(()).unwrap();
 assert!(matches!(first.join().unwrap(), Err(Cancelled::Local)));
 assert_eq!(second.join().unwrap().unwrap(), 22);
}
#[test]
fn pending_changes() {
 for write in [true, false] {
  let (mut db, entered, release, _, cancelled) = setup(write); let i = Input::new(&db, 5);
  let worker_db = db.clone(); let (done_tx, done_rx) = mpsc::channel();
  let worker = thread::spawn(move || { let r = Cancelled::catch(|| held(&worker_db, i)); done_tx.send(r).unwrap(); worker_db });
  recv(&entered); let (finished_tx, finished_rx) = mpsc::channel();
  let writer = thread::spawn(move || { if write { i.set_value(&mut db).to(9); } else { db.trigger_cancellation(); } finished_tx.send(()).unwrap(); db });
  recv(&cancelled); release.send(()).unwrap();
  assert!(matches!(recv(&done_rx), Err(Cancelled::PendingWrite)));
  assert!(finished_rx.try_recv().is_err());
  drop(worker.join().unwrap()); recv(&finished_rx); let db = writer.join().unwrap();
  assert_eq!(i.value(&db), if write { 9 } else { 5 });
 }
}
#[derive(Debug)] struct AppFailure(u32);
#[test]
fn application_failure() {
 let failure = std::panic::catch_unwind(|| Cancelled::catch(|| std::panic::panic_any(AppFailure(42)))).unwrap_err();
 assert_eq!(failure.downcast_ref::<AppFailure>().unwrap().0, 42);
}
#[test]
fn retry() {
 let (db, entered, release, _, _) = setup(false); let i = Input::new(&db, 8);
 let token = db.cancellation_token();
 let worker = thread::spawn(move || { let r = Cancelled::catch(|| held(&db, i)); (db, r) });
 recv(&entered); token.cancel(); release.send(()).unwrap(); let (db, r) = worker.join().unwrap();
 assert!(matches!(r, Err(Cancelled::Local))); assert_eq!(held(&db, i), 25);
 assert!(*db.control.calls.lock().unwrap() >= 2);
}
'''

@pytest.fixture(scope="module")
def f05_client():
    with rust_project(product_dir=Path("/app"), product_name="velnora", cargo=Path("/usr/local/bin/cargo"), sources={"src/lib.rs": F05_RUST}) as project:
        built = project.build_tests(args=("--lib",))
        yield project, built.executable("suite_client")
