# feature: F04
"""Concurrent application clients for the database public interface."""
from pathlib import Path

import pytest

from _helpers import rust_project


F04_RUST = r'''
use velnora::Setter;
use std::sync::{Arc, Mutex, mpsc};
use std::time::Duration;
use std::thread;

const LIMIT: Duration = Duration::from_secs(10);

#[velnora::db]
trait View: velnora::Database {
    fn control(&self) -> &Control;
}
struct Control {
    entered: mpsc::Sender<()>,
    release: Mutex<mpsc::Receiver<()>>,
    calls: Mutex<usize>,
    fail: bool,
}
#[velnora::db]
#[derive(Clone)]
struct Db { storage: velnora::Storage<Self>, control: Arc<Control> }
#[velnora::db]
impl velnora::Database for Db {}
#[velnora::db]
impl View for Db { fn control(&self) -> &Control { &self.control } }

fn setup(fail: bool) -> (Db, mpsc::Receiver<()>, mpsc::Sender<()>, mpsc::Receiver<()>) {
    let (entered_tx, entered_rx) = mpsc::channel();
    let (release_tx, release_rx) = mpsc::channel();
    let (blocked_tx, blocked_rx) = mpsc::channel();
    let storage = velnora::Storage::new(Some(Box::new(move |event| {
        if matches!(event.kind, velnora::EventKind::WillBlockOn { .. }) {
            blocked_tx.send(()).unwrap();
        }
    })));
    let control = Arc::new(Control { entered: entered_tx, release: Mutex::new(release_rx), calls: Mutex::new(0), fail });
    (Db { storage, control }, entered_rx, release_tx, blocked_rx)
}
#[velnora::input]
struct Input { #[returns(copy)] value: i32 }
#[velnora::tracked(returns(copy))]
fn read(db: &dyn View, input: Input) -> i32 { input.value(db) * 3 + 1 }
#[derive(Debug, PartialEq)]
struct AppFailure;
#[velnora::tracked(returns(copy))]
fn held(db: &dyn View, input: Input) -> i32 {
    *db.control().calls.lock().unwrap() += 1;
    db.control().entered.send(()).unwrap();
    db.control().release.lock().unwrap().recv_timeout(LIMIT).unwrap();
    if db.control().fail { std::panic::panic_any(AppFailure); }
    input.value(db) * 3 + 1
}
fn receive<T>(rx: &mpsc::Receiver<T>) -> T { rx.recv_timeout(LIMIT).expect("concurrent operation did not complete") }

#[test]
fn shared_state() {
    let (mut db, _, _, _) = setup(false);
    let input = Input::new(&db, 7);
    for expected in [7, 19] {
        let a = db.clone();
        let b = db.clone();
        let x = thread::spawn(move || input.value(&a));
        let y = thread::spawn(move || read(&b, input));
        assert_eq!(x.join().unwrap(), expected);
        assert_eq!(y.join().unwrap(), expected * 3 + 1);
        if expected == 7 { input.set_value(&mut db).to(19); }
    }
}
#[test]
fn shared_completion() {
    let (db, entered, release, blocked) = setup(false);
    let input = Input::new(&db, 13);
    let a = db.clone();
    let first = thread::spawn(move || held(&a, input));
    receive(&entered);
    let b = db.clone();
    let second = thread::spawn(move || held(&b, input));
    receive(&blocked);
    release.send(()).unwrap();
    assert_eq!(first.join().unwrap(), 40);
    assert_eq!(second.join().unwrap(), 40);
    assert_eq!(*db.control.calls.lock().unwrap(), 1);
}
#[test]
fn independent_progress() {
    let (db, entered, release, _) = setup(false);
    let input = Input::new(&db, 5);
    let a = db.clone();
    let first = thread::spawn(move || held(&a, input));
    receive(&entered);
    let b = db.clone();
    let (tx, rx) = mpsc::channel();
    let second = thread::spawn(move || tx.send(read(&b, input)).unwrap());
    let result = rx.recv_timeout(LIMIT);
    release.send(()).unwrap();
    assert_eq!(first.join().unwrap(), 16);
    second.join().unwrap();
    assert_eq!(result.expect("independent query blocked"), 16);
}
#[test]
fn dependency_failure() {
    let (db, entered, release, blocked) = setup(true);
    let input = Input::new(&db, 3);
    let a = db.clone();
    let first = thread::spawn(move || std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| held(&a, input))));
    receive(&entered);
    let b = db.clone();
    let second = thread::spawn(move || std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| held(&b, input))));
    receive(&blocked);
    release.send(()).unwrap();
    let failure = first.join().unwrap().expect_err("application failure returned successfully");
    assert!(failure.downcast_ref::<AppFailure>().is_some());
    let failure = second.join().unwrap().expect_err("dependency failure returned successfully");
    assert!(matches!(failure.downcast_ref::<velnora::Cancelled>(), Some(velnora::Cancelled::PropagatedPanic)));
}
'''


@pytest.fixture(scope="module")
def f04_client():
    with rust_project(product_dir=Path("/app"), product_name="velnora",
                      cargo=Path("/usr/local/bin/cargo"), sources={"src/lib.rs": F04_RUST}) as project:
        built = project.build_tests(args=("--lib",))
        yield project, built.executable("suite_client")
