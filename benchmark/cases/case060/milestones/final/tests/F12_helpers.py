# feature: F12
"""Public cyclic-query client."""
from pathlib import Path

import pytest

from _helpers import rust_project

F12_RUST = r'''
use velnora::Setter;
use std::sync::Mutex;
use std::sync::{Arc, atomic::{AtomicBool, AtomicUsize, Ordering}};
use std::sync::mpsc;
use std::time::Duration;

#[velnora::input]
struct Input { #[returns(copy)] limit: u32 }

#[velnora::tracked(returns(copy), cycle_initial = |_, _, _, _| 0)]
fn count(db: &dyn velnora::Database, input: Input) -> u32 {
    (count(db, input) + 1).min(input.limit(db))
}

#[velnora::tracked(returns(copy), cycle_initial = |_, _, _, _| 0)]
fn outer(db: &dyn velnora::Database, input: Input) -> u32 {
    inner(db, input).max(count(db, input))
}
#[velnora::tracked(returns(copy), cycle_initial = |_, _, _, _| 0)]
fn inner(db: &dyn velnora::Database, input: Input) -> u32 {
    (outer(db, input) + 1).min(input.limit(db))
}

#[velnora::tracked(returns(copy))]
fn seed(db: &dyn velnora::Database, input: Input) -> u32 { input.limit(db) }
#[velnora::tracked(returns(copy), cycle_initial = |db, _, _, input| seed(db, input) / 2, cycle_fn = refine)]
fn uses_queries(db: &dyn velnora::Database, input: Input) -> u32 {
    uses_queries(db, input)
}
fn refine(db: &dyn velnora::Database, _cycle: &velnora::Cycle, previous: &u32, value: u32, input: Input) -> u32 {
    (*previous).max(value).max(seed(db, input))
}

static CONTEXT: Mutex<Vec<(velnora::Id, u32, u32, u32, bool)>> = Mutex::new(Vec::new());
static INITIAL_ID: Mutex<Option<velnora::Id>> = Mutex::new(None);
#[velnora::tracked(returns(copy), cycle_initial = context_initial, cycle_fn = context_refine)]
fn contextual(db: &dyn velnora::Database, input: Input) -> u32 {
    (contextual(db, input) + 1).min(input.limit(db))
}
fn context_initial(_db: &dyn velnora::Database, id: velnora::Id, previous: Option<&u32>, _input: Input) -> u32 {
    *INITIAL_ID.lock().unwrap() = Some(id);
    previous.copied().unwrap_or(0)
}
fn context_refine(db: &dyn velnora::Database, cycle: &velnora::Cycle, previous: &u32, value: u32, input: Input) -> u32 {
    CONTEXT.lock().unwrap().push((cycle.id(), *previous, value, cycle.iteration(), cycle.head_ids().any(|id| id == cycle.id())));
    value.min(input.limit(db) - 1)
}

#[velnora::tracked]
struct Item<'db> { #[returns(copy)] value: u32 }
#[velnora::tracked(returns(copy))]
fn make_item(db: &dyn velnora::Database, input: Input) -> Item<'_> { Item::new(db, input.limit(db)) }
#[velnora::tracked(returns(copy), cycle_initial = |db, _, _, input| make_item(db, input))]
fn item_cycle(db: &dyn velnora::Database, input: Input) -> Item<'_> { item_cycle(db, input) }

#[velnora::tracked(returns(copy))]
fn plain_cycle(db: &dyn velnora::Database, input: Input) -> u32 { plain_cycle(db, input) }
#[velnora::tracked(returns(copy), cycle_initial = |_, _, _, _| 0)]
fn mixed_configured(db: &dyn velnora::Database, input: Input) -> u32 { mixed_plain(db, input).min(input.limit(db)) }
#[velnora::tracked(returns(copy))]
fn mixed_plain(db: &dyn velnora::Database, input: Input) -> u32 { mixed_configured(db, input) }
#[velnora::tracked(returns(copy), cycle_initial = |db, _, _, input: Input| Item::new(db, input.limit(db)))]
fn invalid_item_cycle(db: &dyn velnora::Database, input: Input) -> Item<'_> { invalid_item_cycle(db, input) }

#[test]
fn default_cycle_failure() {
    let db = velnora::DatabaseImpl::default();
    let input = Input::new(&db, 4);
    assert_eq!(seed(&db, input), 4);
    assert!(std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| plain_cycle(&db, input))).is_err());
}
#[test]
fn mixed_cycle_failure() {
    let db = velnora::DatabaseImpl::default();
    let input = Input::new(&db, 4);
    assert_eq!(mixed_configured(&db, input), 0);
    let db = velnora::DatabaseImpl::default();
    let input = Input::new(&db, 4);
    assert!(std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| mixed_plain(&db, input))).is_err());
}
#[test]
fn direct_initial_entity_failure() {
    let db = velnora::DatabaseImpl::default();
    let input = Input::new(&db, 4);
    assert_eq!(item_cycle(&db, input).value(&db), 4);
    assert!(std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| invalid_item_cycle(&db, input))).is_err());
}

static STARTS: Mutex<Vec<(velnora::Id, Option<u8>, Input, bool)>> = Mutex::new(Vec::new());
static GRAPH_RESULTS: Mutex<Vec<(u8, u8)>> = Mutex::new(Vec::new());
fn graph_start(tag: u8, id: velnora::Id, previous: Option<&u8>, key: Input) -> u8 {
    let observed = previous.is_some_and(|previous| GRAPH_RESULTS.lock().unwrap().iter().rev().find(|(kind, _)| *kind == tag).is_some_and(|(_, value)| value == previous));
    STARTS.lock().unwrap().push((id, previous.copied(), key, observed));
    previous.copied().unwrap_or(0)
}
fn outer_start(_: &dyn velnora::Database, id: velnora::Id, previous: Option<&u8>, key: Input) -> u8 { graph_start(0, id, previous, key) }
fn successor_start(_: &dyn velnora::Database, id: velnora::Id, previous: Option<&u8>, key: Input) -> u8 { graph_start(1, id, previous, key) }
fn conditional_start(_: &dyn velnora::Database, id: velnora::Id, previous: Option<&u8>, key: Input) -> u8 { graph_start(2, id, previous, key) }
fn graph_result(tag: u8, result: u8) -> u8 { GRAPH_RESULTS.lock().unwrap().push((tag, result)); result }
#[velnora::tracked(returns(copy), cycle_initial = outer_start)]
fn graph_outer(db: &dyn velnora::Database, key: Input) -> u8 {
    graph_result(0, graph_conditional(db, key).min(1).max(graph_successor(db, key)))
}
#[velnora::tracked(returns(copy), cycle_initial = successor_start)]
fn graph_successor(db: &dyn velnora::Database, key: Input) -> u8 {
    graph_result(1, (graph_conditional(db, key) + 1).min(2))
}
#[velnora::tracked(returns(copy), cycle_initial = conditional_start)]
fn graph_conditional(db: &dyn velnora::Database, key: Input) -> u8 {
    let value = graph_outer(db, key);
    graph_result(2, if value >= 2 { value.max(graph_successor(db, key)) } else { value })
}

#[velnora::db]
trait RecoveryDb: velnora::Database { fn mode(&self) -> &AtomicUsize; }
#[velnora::db]
#[derive(Clone, Default)]
struct SharedDb { storage: velnora::Storage<Self>, mode: Arc<AtomicUsize> }
#[velnora::db]
impl velnora::Database for SharedDb {}
#[velnora::db]
impl RecoveryDb for SharedDb { fn mode(&self) -> &AtomicUsize { &self.mode } }
#[derive(Debug)]
struct RuleFailure;
#[velnora::tracked(returns(copy), cycle_initial = |_, _, _, _| 0, cycle_fn = interrupt_refine)]
fn interruptible(db: &dyn RecoveryDb, input: Input) -> u32 {
    (interruptible(db, input) + 1).min(input.limit(db))
}
fn interrupt_refine(db: &dyn RecoveryDb, _: &velnora::Cycle, _: &u32, value: u32, _: Input) -> u32 {
    match db.mode().swap(0, Ordering::SeqCst) {
        1 => std::panic::panic_any(RuleFailure),
        _ => ()
    }
    value
}

#[velnora::db]
trait CrossView: velnora::Database { fn rendezvous(&self, side: usize); }
struct Gates { send: [mpsc::Sender<()>; 2], recv: [Mutex<mpsc::Receiver<()>>; 2], entered: [AtomicBool; 2] }
#[velnora::db]
#[derive(Clone)]
struct CrossDb { storage: velnora::Storage<Self>, gates: Arc<Gates> }
#[velnora::db]
impl velnora::Database for CrossDb {}
#[velnora::db]
impl CrossView for CrossDb {
    fn rendezvous(&self, side: usize) {
        if !self.gates.entered[side].swap(true, Ordering::SeqCst) {
            self.gates.send[side].send(()).unwrap();
            self.gates.recv[side].lock().unwrap().recv_timeout(Duration::from_secs(10)).unwrap();
        }
    }
}
#[velnora::tracked(returns(copy), cycle_initial = |_, _, _, _| 0)]
fn cross_a(db: &dyn CrossView, input: Input) -> u32 {
    db.rendezvous(0); cross_b(db, input)
}
#[velnora::tracked(returns(copy), cycle_initial = |_, _, _, _| 0)]
fn cross_b(db: &dyn CrossView, input: Input) -> u32 {
    db.rendezvous(1); (cross_a(db, input) + 1).min(input.limit(db))
}

#[velnora::db]
trait CancelView: velnora::Database { fn pause_once(&self); }
struct PauseControl { entered: mpsc::Sender<()>, release: Mutex<mpsc::Receiver<()>>, first: AtomicBool }
#[velnora::db]
#[derive(Clone)]
struct CancelDb { storage: velnora::Storage<Self>, control: Arc<PauseControl> }
#[velnora::db]
impl velnora::Database for CancelDb {}
#[velnora::db]
impl CancelView for CancelDb {
    fn pause_once(&self) {
        if !self.control.first.swap(true, Ordering::SeqCst) {
            self.control.entered.send(()).unwrap();
            self.control.release.lock().unwrap().recv_timeout(Duration::from_secs(10)).unwrap();
        }
    }
}
#[velnora::tracked(returns(copy), cycle_initial = |_, _, _, _| 0)]
fn cancel_a(db: &dyn CancelView, input: Input) -> u32 {
    let value = cancel_b(db, input);
    db.pause_once();
    db.unwind_if_revision_cancelled();
    value
}
#[velnora::tracked(returns(copy), cycle_initial = |_, _, _, _| 0)]
fn cancel_b(db: &dyn CancelView, input: Input) -> u32 {
    (cancel_a(db, input) + 1).min(input.limit(db))
}

#[test]
fn stable_defaults() {
    for limit in [3, 8] {
        let db = velnora::DatabaseImpl::default();
        let input = Input::new(&db, limit);
        assert_eq!(count(&db, input), limit);
        assert_eq!(outer(&db, input), limit);
        assert_eq!(inner(&db, input), limit);
    }
}
#[test]
fn recovery_queries() {
    let mut db = velnora::DatabaseImpl::default();
    let input = Input::new(&db, 4);
    assert_eq!(uses_queries(&db, input), 4);
    input.set_limit(&mut db).to(9);
    assert_eq!(uses_queries(&db, input), 9);
    assert_eq!(item_cycle(&db, input).value(&db), 9);
    input.set_limit(&mut db).to(12);
    assert_eq!(item_cycle(&db, input).value(&db), 12);
}
#[test]
fn context() {
    CONTEXT.lock().unwrap().clear();
    let db = velnora::DatabaseImpl::default();
    let input = Input::new(&db, 5);
    assert_eq!(contextual(&db, input), 4);
    let id = INITIAL_ID.lock().unwrap().unwrap();
    let records = CONTEXT.lock().unwrap();
    assert!(!records.is_empty());
    for &(actual, previous, value, iteration, has_head) in records.iter() {
        assert_eq!(actual, id);
        assert!(has_head);
        assert!(iteration <= 200);
        assert_eq!(value, (previous + 1).min(5));
    }
}
#[test]
fn iteration_within_limit() {
    CONTEXT.lock().unwrap().clear();
    let db = velnora::DatabaseImpl::default();
    // Reaching 198 from 0 one step per iteration needs close to 200
    // iterations, so this converges only near the limit; 202 cannot.
    let input = Input::new(&db, 199);
    assert_eq!(contextual(&db, input), 198);
    let records = CONTEXT.lock().unwrap();
    assert!(!records.is_empty());
    assert!(records.iter().all(|record| record.3 <= 200));
    drop(records);
    CONTEXT.lock().unwrap().clear();
    let db = velnora::DatabaseImpl::default();
    let input = Input::new(&db, 203);
    assert!(std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| contextual(&db, input))).is_err());
    // FP-12.06 bounds caller-visible iterations on failure as well as success.
    let records = CONTEXT.lock().unwrap();
    assert!(records.iter().all(|record| record.3 <= 200),
            "failure path exposed iteration above 200");
}
#[test]
fn starting_context() {
    for entry in [graph_outer, graph_successor, graph_conditional] {
        STARTS.lock().unwrap().clear();
        GRAPH_RESULTS.lock().unwrap().clear();
        let db = velnora::DatabaseImpl::default();
        let input = Input::new(&db, 37);
        assert_eq!(entry(&db, input), 2);
        assert_eq!(graph_outer(&db, input), 2);
        assert_eq!(graph_successor(&db, input), 2);
        assert_eq!(graph_conditional(&db, input), 2);
        let starts = STARTS.lock().unwrap();
        assert!(!starts.is_empty());
        for &(_id, previous, argument, observed) in starts.iter() {
            assert!(argument == input);
            if previous.is_some() {
                assert!(observed);
            }
        }
    }
}
#[test]
fn interrupted_retry() {
    for mode in [1] {
        let mut db = SharedDb::default();
        let input = Input::new(&db, 5);
        db.mode.store(mode, Ordering::SeqCst);
        let worker = db.clone();
        let handle = std::thread::spawn(move || {
            std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| velnora::Cancelled::catch(|| interruptible(&worker, input))))
        });
        let result = handle.join().unwrap();
        if mode == 1 {
            assert!(result.unwrap_err().is::<RuleFailure>());
            let retry = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| velnora::Cancelled::catch(|| interruptible(&db, input))));
            if let Ok(Ok(value)) = retry { assert_eq!(value, 5); }
            input.set_limit(&mut db).to(6);
        }
        assert_eq!(interruptible(&db, input), 6);
    }
    let (entered_tx, entered_rx) = mpsc::channel();
    let (release_tx, release_rx) = mpsc::channel();
    let (cancelled_tx, cancelled_rx) = mpsc::channel();
    let storage = velnora::Storage::new(Some(Box::new(move |event| {
        if matches!(event.kind, velnora::EventKind::DidSetCancellationFlag) { cancelled_tx.send(()).unwrap(); }
    })));
    let db = CancelDb { storage, control: Arc::new(PauseControl {
        entered: entered_tx, release: Mutex::new(release_rx), first: AtomicBool::new(false)
    }) };
    let input = Input::new(&db, 5);
    let worker_db = db.clone();
    let worker = std::thread::spawn(move || velnora::Cancelled::catch(|| cancel_a(&worker_db, input)));
    entered_rx.recv_timeout(Duration::from_secs(10)).unwrap();
    let writer = std::thread::spawn(move || {
        let mut db = db;
        velnora::Database::trigger_cancellation(&mut db);
        db
    });
    cancelled_rx.recv_timeout(Duration::from_secs(10)).unwrap();
    release_tx.send(()).unwrap();
    assert!(matches!(worker.join().unwrap(), Err(velnora::Cancelled::PendingWrite)));
    let db = writer.join().unwrap();
    assert_eq!(cancel_a(&db, input), 5);
}
#[test]
fn cross_handles() {
    let (left_tx, left_rx) = mpsc::channel();
    let (right_tx, right_rx) = mpsc::channel();
    let gates = Arc::new(Gates { send: [left_tx, right_tx], recv: [Mutex::new(right_rx), Mutex::new(left_rx)],
        entered: [AtomicBool::new(false), AtomicBool::new(false)] });
    let mut db = CrossDb { storage: velnora::Storage::default(), gates };
    let input = Input::new(&db, 3);
    for limit in [3, 7] {
        if limit == 7 {
            input.set_limit(&mut db).to(limit);
            for entered in &db.gates.entered { entered.store(false, Ordering::SeqCst); }
        }
        let a = db.clone(); let b = db.clone();
        let ta = std::thread::spawn(move || cross_a(&a, input));
        let tb = std::thread::spawn(move || cross_b(&b, input));
        assert_eq!(ta.join().unwrap(), limit);
        assert_eq!(tb.join().unwrap(), limit);
    }
}
'''

@pytest.fixture(scope="module")
def f12_client():
    with rust_project(product_dir=Path("/app"), product_name="velnora",
                      cargo=Path("/usr/local/bin/cargo"), sources={"src/lib.rs": F12_RUST}) as project:
        built = project.build_tests(args=("--lib",))
        yield project, built.executable("suite_client")
