# feature: F16
"""Rust consumer for runtime inspection."""
from pathlib import Path
import pytest
from _helpers import rust_project, rust_cfg_env

F16_RUST = r'''
use velnora::{Database, Setter};
use std::sync::{Arc, Mutex, atomic::{AtomicUsize, Ordering}};

#[velnora::db]
trait View: Database { fn calls(&self) -> &AtomicUsize; }
#[velnora::db]
struct Db { storage: velnora::Storage<Self>, calls: Arc<AtomicUsize> }
#[velnora::db]
impl Database for Db {}
#[velnora::db]
impl View for Db { fn calls(&self) -> &AtomicUsize { &self.calls } }

#[velnora::input(heap_size = estimate)]
struct Input { #[returns(copy)] value: usize }
#[velnora::interned(heap_size = estimate)]
struct Intern<'db> { #[returns(copy)] value: usize }
#[velnora::tracked(heap_size = estimate)]
struct Entity<'db> { #[returns(copy)] value: usize }
fn estimate((value,): &(usize,)) -> usize { 3 * *value + 5 }
fn result_estimate(value: &usize) -> usize { 2 * *value + 7 }
fn known_zero(_: &usize) -> usize { 0 }
#[velnora::tracked(returns(copy), heap_size = result_estimate)]
fn computed(db: &dyn View, input: Input) -> usize {
    db.calls().fetch_add(1, Ordering::SeqCst);
    input.value(db)
}
#[velnora::tracked(returns(copy))]
fn unestimated(db: &dyn View, input: Input) -> usize { input.value(db) }
#[velnora::tracked(returns(copy), heap_size = known_zero)]
fn zero_estimate(db: &dyn View, input: Input) -> usize { input.value(db) }
#[velnora::tracked(returns(copy))]
fn produce(db: &dyn View, input: Input) -> Option<Entity<'_>> {
    let value = input.value(db);
    (value > 0).then(|| Entity::new(db, value))
}
#[velnora::tracked(returns(copy))]
fn entity_result<'db>(db: &'db dyn View, entity: Entity<'db>) -> usize { entity.value(db) }
fn database() -> Db { Db { storage: velnora::Storage::default(), calls: Arc::default() } }

#[test]
fn evaluation_and_reuse() {
    let events = Arc::new(Mutex::new(Vec::new()));
    let sink = events.clone();
    let mut db = Db { storage: velnora::Storage::new(Some(Box::new(move |event| {
        match event.kind {
            velnora::EventKind::WillExecute { database_key } => sink.lock().unwrap().push((0, database_key, event.thread_id)),
            velnora::EventKind::DidValidateMemoizedValue { database_key } => sink.lock().unwrap().push((1, database_key, event.thread_id)),
            _ => {}
        }
    }))), calls: Arc::default() };
    let input = Input::new(&db, 7);
    let unrelated = Input::new(&db, 2);
    let thread = std::thread::current().id();
    assert_eq!(computed(&db, input), 7);
    assert_eq!(db.calls.load(Ordering::SeqCst), 1);
    let first = events.lock().unwrap().clone();
    let execution = first.iter().find(|e| e.0 == 0 && e.2 == thread).unwrap().1;
    unrelated.set_value(&mut db).to(3);
    events.lock().unwrap().clear();
    assert_eq!(computed(&db, input), 7);
    assert_eq!(db.calls.load(Ordering::SeqCst), 1);
    let later = events.lock().unwrap().clone();
    assert!(later.iter().any(|e| e.0 == 1 && e.1 == execution && e.2 == thread));
    assert!(!later.iter().any(|e| e.0 == 0 && e.1 == execution));
    input.set_value(&mut db).to(9);
    events.lock().unwrap().clear();
    assert_eq!(computed(&db, input), 9);
    assert_eq!(db.calls.load(Ordering::SeqCst), 2);
    assert!(events.lock().unwrap().iter().any(|e| e.0 == 0 && e.1 == execution && e.2 == thread));
}

#[test]
fn counts() {
    let mut db = database();
    let a = Input::new(&db, 3);
    let b = Input::new(&db, 8);
    assert!(Intern::new(&db, 3) == Intern::new(&db, 3));
    let _ = Intern::new(&db, 8);
    assert_eq!(computed(&db, a), 3);
    assert_eq!(computed(&db, b), 8);
    // FP-16.06 counts distinct completed keys, not requests or executions.
    assert_eq!(computed(&db, a), 3);
    assert_eq!(computed(&db, b), 8);
    assert!(produce(&db, a).is_some());
    assert!(produce(&db, b).is_some());
    let report = <dyn Database>::memory_usage(&mut db);
    let count = |name| report.structs.iter().find(|s| s.debug_name() == name).unwrap().count();
    assert_eq!(count("Input"), 2);
    assert_eq!(count("Intern"), 2);
    assert_eq!(count("Entity"), 2);
    assert_eq!(report.queries["computed"].count(), 2);
    a.set_value(&mut db).to(0);
    assert!(produce(&db, a).is_none());
    assert_eq!(computed(&db, a), 0);
    assert_eq!(computed(&db, b), 8);
    let report = <dyn Database>::memory_usage(&mut db);
    assert_eq!(report.structs.iter().find(|s| s.debug_name() == "Entity").unwrap().count(), 1);
    assert_eq!(report.queries["computed"].count(), 2);
    b.set_value(&mut db).to(0);
    assert!(produce(&db, b).is_none());
    assert_eq!(computed(&db, b), 0);
    let report = <dyn Database>::memory_usage(&mut db);
    // Empty live groups may be omitted; positive groups must still be reported.
    assert_eq!(report.structs.iter().filter(|s| s.debug_name() == "Entity")
               .map(|s| s.count()).sum::<usize>(), 0);
    assert_eq!(report.structs.iter().find(|s| s.debug_name() == "Input").unwrap().count(), 2);
    assert_eq!(report.queries["computed"].count(), 2);
}

#[velnora::input]
struct Narrow { #[returns(copy)] value: u64 }
#[velnora::input]
struct Wide { #[returns(copy)] value: [u64; 32] }
#[test]
fn byte_totals() {
    let mut db = database();
    let mut reports = Vec::new();
    for (n, additional) in [(3_u64, 3), (7, 4)] {
        for _ in 0..additional {
            Narrow::new(&db, n); Wide::new(&db, [n; 32]);
        }
        let report = <dyn Database>::memory_usage(&mut db);
        let info = |name| { let s = report.structs.iter().find(|s| s.debug_name() == name).unwrap();
                            (s.count() as usize, s.size_of_fields(), s.size_of_metadata()) };
        reports.push((info("Narrow"), info("Wide")));
    }
    let narrow_value = std::mem::size_of::<u64>();
    let wide_value = std::mem::size_of::<[u64; 32]>();
    let ((n3, w3), (n7, w7)) = (reports[0], reports[1]);
    assert_eq!((n3.0, w3.0, n7.0, w7.0), (3, 3, 7, 7));
    for ((count, fields, metadata), (count7, fields7, metadata7), value) in
        [(n3, n7, narrow_value), (w3, w7, wide_value)] {
        // Totals are sums over identical instances.
        assert_eq!(fields * count7, fields7 * count, "stored-value bytes are not summed per instance");
        assert_eq!(metadata * count7, metadata7 * count, "bookkeeping bytes are not summed per instance");
        // Each instance stores its field value, and the stored-value measure
        // does not include the bookkeeping around it.
        let per_instance = fields / count;
        assert!(per_instance >= value && per_instance < 2 * value, "{per_instance} for a {value}-byte value");
        assert!(metadata > 0);
    }
    // The value bytes are not counted as bookkeeping.
    let narrow_meta = n7.2 / 7; let wide_meta = w7.2 / 7;
    assert!(wide_meta < narrow_meta + (wide_value - narrow_value),
            "bookkeeping grew with the stored value: {narrow_meta} vs {wide_meta}");
}
#[test]
fn estimates() {
    let mut db = database();
    let a = Input::new(&db, 3);
    let b = Input::new(&db, 8);
    let z = Input::new(&db, 0);
    let _ = Intern::new(&db, 5);
    let _ = Intern::new(&db, 16);
    assert!(produce(&db, a).is_some());
    assert_eq!(computed(&db, a), 3);
    assert_eq!(computed(&db, b), 8);
    assert_eq!(unestimated(&db, z), 0);
    assert_eq!(zero_estimate(&db, z), 0);
    let report = <dyn Database>::memory_usage(&mut db);
    // FP-16.06: independently sum each application's estimates per live group.
    for (name, expected) in [("Input", 48), ("Intern", 73), ("Entity", 14)] {
        let info = report.structs.iter().find(|s| s.debug_name() == name).unwrap();
        assert_eq!(info.heap_size_of_fields(), Some(expected));
    }
    assert_eq!(report.queries["computed"].heap_size_of_fields(), Some(36));
    assert_eq!(report.queries["unestimated"].heap_size_of_fields(), None);
    assert_eq!(report.queries["zero_estimate"].heap_size_of_fields(), Some(0));
    let c = Input::new(&db, 6);
    assert!(produce(&db, c).is_some());
    assert_eq!(computed(&db, c), 6);
    assert_eq!(computed(&db, z), 0);
    let report = <dyn Database>::memory_usage(&mut db);
    for (name, expected) in [("Input", 71), ("Intern", 73), ("Entity", 37)] {
        let info = report.structs.iter().find(|s| s.debug_name() == name).unwrap();
        assert_eq!(info.heap_size_of_fields(), Some(expected));
    }
    assert_eq!(report.queries["computed"].heap_size_of_fields(), Some(62));
    assert_eq!(report.queries["unestimated"].heap_size_of_fields(), None);
    assert_eq!(report.queries["zero_estimate"].heap_size_of_fields(), Some(0));
}

'''

F16_EXTRA = r'''
use std::sync::mpsc;
use std::time::Duration;
use std::thread::{self, ThreadId};
use velnora::Cancelled;
const LIMIT: Duration = Duration::from_secs(10);
fn recv<T>(rx: &mpsc::Receiver<T>) -> T { rx.recv_timeout(LIMIT).expect("operation timed out") }

#[velnora::db]
trait Concurrent: Database { fn control(&self) -> &Control; }
struct Control { entered: mpsc::Sender<ThreadId>, release: Mutex<mpsc::Receiver<()>> }
#[velnora::db]
#[derive(Clone)]
struct ConcurrentDb { storage: velnora::Storage<Self>, control: Arc<Control> }
#[velnora::db]
impl Database for ConcurrentDb {}
#[velnora::db]
impl Concurrent for ConcurrentDb { fn control(&self) -> &Control { &self.control } }
#[velnora::tracked(returns(copy))]
fn held(db: &dyn Concurrent, input: Input) -> usize {
    db.control().entered.send(thread::current().id()).unwrap();
    recv(&db.control().release.lock().unwrap());
    db.unwind_if_revision_cancelled();
    input.value(db)
}
fn concurrent(events: Arc<Mutex<Vec<velnora::Event>>>, notice: mpsc::Sender<u8>)
    -> (ConcurrentDb, mpsc::Receiver<ThreadId>, mpsc::Sender<()>) {
    let (entered, entered_rx) = mpsc::channel();
    let (release, release_rx) = mpsc::channel();
    let storage = velnora::Storage::new(Some(Box::new(move |event| {
        match event.kind {
            velnora::EventKind::WillBlockOn { .. } => { notice.send(1).unwrap(); }
            velnora::EventKind::DidSetCancellationFlag => { notice.send(2).unwrap(); }
            _ => {}
        }
        events.lock().unwrap().push(event);
    })));
    (ConcurrentDb { storage, control: Arc::new(Control { entered, release: Mutex::new(release_rx) }) }, entered_rx, release)
}

#[test]
fn waiting_event() {
    let events = Arc::new(Mutex::new(Vec::new()));
    let (notice, notices) = mpsc::channel();
    let (db, entered, release) = concurrent(events.clone(), notice);
    let input = Input::new(&db, 17);
    let first_db = db.clone();
    let first = thread::spawn(move || held(&first_db, input));
    let executor = recv(&entered);
    let second_db = db.clone();
    let (id_tx, id_rx) = mpsc::channel();
    let second = thread::spawn(move || { id_tx.send(thread::current().id()).unwrap(); held(&second_db, input) });
    let waiter = recv(&id_rx);
    assert_eq!(recv(&notices), 1);
    release.send(()).unwrap();
    assert_eq!(first.join().unwrap(), 17);
    assert_eq!(second.join().unwrap(), 17);
    let events = events.lock().unwrap();
    let executed = events.iter().find_map(|e| match e.kind {
        velnora::EventKind::WillExecute { database_key } if e.thread_id == executor => Some(database_key),
        _ => None
    }).unwrap();
    assert!(events.iter().any(|e| match e.kind {
        velnora::EventKind::WillBlockOn { database_key, other_thread_id } =>
            database_key == executed && e.thread_id == waiter && other_thread_id == executor,
        _ => false
    }));
}

#[test]
fn cancellation_events() {
    let events = Arc::new(Mutex::new(Vec::new()));
    let (notice, notices) = mpsc::channel();
    let (mut db, entered, release) = concurrent(events.clone(), notice);
    let input = Input::new(&db, 12);
    let worker_db = db.clone();
    let worker = thread::spawn(move || {
        let result = Cancelled::catch(|| held(&worker_db, input));
        (worker_db, result)
    });
    let worker_id = recv(&entered);
    let (id_tx, id_rx) = mpsc::channel();
    let writer = thread::spawn(move || {
        id_tx.send(thread::current().id()).unwrap();
        db.trigger_cancellation();
        db
    });
    let writer_id = recv(&id_rx);
    assert_eq!(recv(&notices), 2);
    release.send(()).unwrap();
    let (worker_db, result) = worker.join().unwrap();
    assert!(matches!(result, Err(Cancelled::PendingWrite)));
    drop(worker_db);
    let db = writer.join().unwrap();
    assert_eq!(input.value(&db), 12);
    let events = events.lock().unwrap();
    assert!(events.iter().any(|e| e.thread_id == writer_id && matches!(e.kind, velnora::EventKind::DidSetCancellationFlag)));
    assert!(events.iter().any(|e| e.thread_id == worker_id && matches!(e.kind, velnora::EventKind::WillCheckCancellation)));
}

#[velnora::tracked(returns(copy), cycle_initial = |_, _, _, _| 0)]
fn fixed(db: &dyn View, input: Input) -> usize {
    db.calls().fetch_add(1, Ordering::SeqCst);
    (fixed(db, input) + 1).min(input.value(db))
}
#[velnora::db]
trait CycleView: Database { fn rendezvous(&self, side: usize); }
struct CycleGates {
    send: [mpsc::Sender<()>; 2],
    recv: [Mutex<mpsc::Receiver<()>>; 2],
    entered: [std::sync::atomic::AtomicBool; 2],
}
#[velnora::db]
#[derive(Clone)]
struct CycleDb { storage: velnora::Storage<Self>, gates: Arc<CycleGates> }
#[velnora::db] impl Database for CycleDb {}
#[velnora::db] impl CycleView for CycleDb {
    fn rendezvous(&self, side: usize) {
        if !self.gates.entered[side].swap(true, Ordering::SeqCst) {
            self.gates.send[side].send(()).unwrap();
            self.gates.recv[side].lock().unwrap().recv_timeout(LIMIT).unwrap();
        }
    }
}
#[velnora::tracked(returns(copy), cycle_initial = |_, _, _, _| 0)]
fn cycle_left(db: &dyn CycleView, input: Input) -> usize {
    db.rendezvous(0); cycle_right(db, input)
}
#[velnora::tracked(returns(copy), cycle_initial = |_, _, _, _| 0)]
fn cycle_right(db: &dyn CycleView, input: Input) -> usize {
    db.rendezvous(1); (cycle_left(db, input) + 1).min(input.value(db))
}
#[test]
fn cycle_events() {
    let events = Arc::new(Mutex::new(Vec::new()));
    let sink = events.clone();
    let db = Db { storage: velnora::Storage::new(Some(Box::new(move |e| sink.lock().unwrap().push(e)))), calls: Arc::default() };
    let input = Input::new(&db, 3);
    assert_eq!(fixed(&db, input), 3);
    assert!(db.calls.load(Ordering::SeqCst) > 1);
    let tid = thread::current().id();
    let events = events.lock().unwrap();
    let execution = events.iter().find_map(|e| match e.kind {
        velnora::EventKind::WillExecute { database_key } if e.thread_id == tid => Some(database_key), _ => None
    }).unwrap();
    let iterations: Vec<_> = events.iter().filter_map(|e| match e.kind {
        velnora::EventKind::WillIterateCycle { database_key, iteration } if database_key == execution && e.thread_id == tid => Some(iteration), _ => None
    }).collect();
    assert!(!iterations.is_empty());
    // FP-16.03: the current iteration must advance through this multi-step cycle.
    assert!(iterations.iter().all(|&iteration| (1..=200).contains(&iteration)));
    assert!(iterations.windows(2).all(|pair| pair[0] <= pair[1]));
    assert!(iterations.windows(2).any(|pair| pair[0] < pair[1]));
    let last_iteration = events.iter().rposition(|e| matches!(e.kind,
        velnora::EventKind::WillIterateCycle { database_key, .. }
        if database_key == execution && e.thread_id == tid)).unwrap();
    assert!(events.iter().enumerate().any(|(position, e)| match e.kind {
        velnora::EventKind::DidFinalizeCycle { database_key, iteration } =>
            database_key == execution && e.thread_id == tid
                && position > last_iteration && iterations.last() == Some(&iteration),
        _ => false
    }));
    drop(events);

    // Several independent rounds: which handle drives the cycle depends on
    // scheduling, and every round must attribute every cycle event correctly.
    for limit in 3_usize..43 {
        let captured = Arc::new(Mutex::new(Vec::new()));
        let sink = captured.clone();
        let (left_tx, left_rx) = mpsc::channel();
        let (right_tx, right_rx) = mpsc::channel();
        let db = CycleDb {
            storage: velnora::Storage::new(Some(Box::new(move |e| sink.lock().unwrap().push(e)))),
            gates: Arc::new(CycleGates {
                send: [left_tx, right_tx], recv: [Mutex::new(right_rx), Mutex::new(left_rx)],
                entered: [std::sync::atomic::AtomicBool::new(false), std::sync::atomic::AtomicBool::new(false)],
            }),
        };
        let input = Input::new(&db, limit);
        let left = db.clone(); let right = db.clone();
        let a = thread::spawn(move || (thread::current().id(), cycle_left(&left, input)));
        let b = thread::spawn(move || (thread::current().id(), cycle_right(&right, input)));
        let (left_id, left_value) = a.join().unwrap();
        let (right_id, right_value) = b.join().unwrap();
        assert_eq!((left_value, right_value), (limit, limit));
        assert_ne!(left_id, right_id);
        let captured = captured.lock().unwrap();
        for id in [left_id, right_id] {
            assert!(captured.iter().any(|e| e.thread_id == id && matches!(e.kind, velnora::EventKind::WillExecute { .. })));
        }
        assert!(captured.iter().any(|e| matches!(e.kind, velnora::EventKind::WillIterateCycle { .. })));
        assert!(captured.iter().any(|e| matches!(e.kind, velnora::EventKind::DidFinalizeCycle { .. })));
        // Each cycle event names a query that took part in this cycle, and is
        // reported by a thread that had begun executing that same query.
        let executed: Vec<_> = captured.iter().filter_map(|e| match e.kind {
            velnora::EventKind::WillExecute { database_key } => Some((database_key, e.thread_id)), _ => None
        }).collect();
        let keys: std::collections::HashSet<_> = executed.iter().map(|(k, _)| *k).collect();
        assert_eq!(keys.len(), 2, "both cycle queries execute");
        for (position, event) in captured.iter().enumerate() {
            let (key, iteration, further) = match event.kind {
                velnora::EventKind::WillIterateCycle { database_key, iteration } => (database_key, iteration, true),
                velnora::EventKind::DidFinalizeCycle { database_key, iteration } => (database_key, iteration, false),
                _ => continue,
            };
            assert!(event.thread_id == left_id || event.thread_id == right_id);
            assert!(keys.contains(&key));
            assert!(iteration <= 200 && (!further || iteration >= 1));
            assert!(captured[..position].iter().any(|e| e.thread_id == event.thread_id
                && matches!(e.kind, velnora::EventKind::WillExecute { database_key } if database_key == key)),
                "cycle event for a query its thread never executed");
        }
    }
}

#[test]
fn retirement_events() {
    let events = Arc::new(Mutex::new(Vec::new()));
    let sink = events.clone();
    let mut db = Db { storage: velnora::Storage::new(Some(Box::new(move |e| sink.lock().unwrap().push(e)))), calls: Arc::default() };
    let input = Input::new(&db, 4);
    let entity = produce(&db, input).unwrap();
    assert_eq!(entity.value(&db), 4);
    events.lock().unwrap().clear();
    assert_eq!(entity_result(&db, entity), 4);
    let query_key = events.lock().unwrap().iter().find_map(|e| match e.kind {
        velnora::EventKind::WillExecute { database_key } => Some(database_key),
        _ => None,
    }).unwrap();
    let entity_id = velnora::plumbing::AsId::as_id(&entity);
    let tid = thread::current().id();
    events.lock().unwrap().clear();
    input.set_value(&mut db).to(0);
    assert!(produce(&db, input).is_none());
    let events = events.lock().unwrap();
    let (producer, output) = events.iter().find_map(|e| match e.kind {
        velnora::EventKind::WillDiscardStaleOutput { execute_key, output_key } if e.thread_id == tid => Some((execute_key, output_key)),
        _ => None
    }).unwrap();
    assert_eq!(output.key_index(), entity_id);
    assert!(events.iter().any(|e| e.thread_id == tid && matches!(e.kind, velnora::EventKind::WillExecute { database_key } if database_key == producer)));
    assert!(events.iter().any(|e| e.thread_id == tid && matches!(e.kind, velnora::EventKind::DidDiscard { key } if key == output)));
    assert!(events.iter().any(|e| e.thread_id == tid && matches!(e.kind, velnora::EventKind::DidDiscard { key } if key == query_key)));
}
'''

F16_DISPLAY = r'''
fn debug_fields(text: &str) -> (&str, std::collections::HashMap<&str, &str>) {
    let (name, body) = text.split_once('{').expect("debug struct opening");
    let body = body.trim().strip_suffix('}').expect("debug struct closing");
    let mut fields = std::collections::HashMap::new();
    let mut start = 0;
    let mut depth = 0usize;
    let mut quoted = false;
    let mut escaped = false;
    for (index, ch) in body.char_indices() {
        if quoted {
            if escaped { escaped = false; }
            else if ch == '\\' { escaped = true; }
            else if ch == '"' { quoted = false; }
        } else {
            match ch {
                '"' => quoted = true,
                '{' | '[' | '(' => depth += 1,
                '}' | ']' | ')' => depth = depth.checked_sub(1).expect("balanced debug value"),
                ',' if depth == 0 => {
                    let (key, value) = body[start..index].split_once(':').expect("debug field");
                    assert!(fields.insert(key.trim(), value.trim()).is_none());
                    start = index + 1;
                }
                _ => {}
            }
        }
    }
    assert!(!quoted && depth == 0);
    let last = body[start..].trim();
    if !last.is_empty() {
        let (key, value) = last.split_once(':').expect("debug field");
        assert!(fields.insert(key.trim(), value.trim()).is_none());
    }
    (name.trim(), fields)
}
#[velnora::input(debug)]
struct DebugInput { #[returns(copy)] value: u32 }
#[velnora::interned(debug)]
struct DebugIntern<'db> { #[returns(copy)] input: DebugInput, #[returns(copy)] number: u32 }
#[velnora::tracked(debug)]
struct DebugEntity<'db> { #[returns(copy)] nested: DebugIntern<'db>, #[returns(copy)] number: u32 }
#[velnora::tracked(returns(copy))]
fn debug_entity(db: &dyn View, input: DebugInput) -> DebugEntity<'_> {
    let nested = DebugIntern::new(db, input, 27);
    DebugEntity::new(db, nested, 39)
}
#[velnora::tracked(returns(copy))]
fn debug_only(db: &dyn View, input: DebugInput) -> u32 {
    db.calls().fetch_add(1, Ordering::SeqCst);
    // FP-16.04 requires actual fields during attached query inspection too.
    assert_eq!(debug_fields(&format!("{input:?}")).1["value"], "14");
    71
}
#[test]
fn inspect_values() {
    let mut db = database();
    let input = DebugInput::new(&db, 14);
    db.attach(|db| {
        let entity = debug_entity(db, input);
        let text = format!("{entity:?}");
        let (name, entity) = debug_fields(&text);
        assert_eq!(name, "DebugEntity");
        assert_eq!(entity["number"], "39");
        let (name, intern) = debug_fields(entity["nested"]);
        assert_eq!(name, "DebugIntern");
        assert_eq!(intern["number"], "27");
        let (name, input) = debug_fields(intern["input"]);
        assert_eq!(name, "DebugInput");
        assert_eq!(input["value"], "14");
    });
    input.set_value(&mut db).to(25);
    db.attach(|db| {
        let text = format!("{:?}", debug_entity(db, input));
        let (_, entity) = debug_fields(&text);
        let (_, intern) = debug_fields(entity["nested"]);
        let (_, input) = debug_fields(intern["input"]);
        assert_eq!(input["value"], "25");
    });
}
#[test]
fn debug_is_untracked() {
    let mut db = database();
    let input = DebugInput::new(&db, 14);
    // FP-16.04 promises dependency-free field inspection in an attached context.
    assert_eq!(db.attach(|db| debug_only(db, input)), 71);
    assert_eq!(db.calls.load(Ordering::SeqCst), 1);
    input.set_value(&mut db).to(25);
    // FP-16.04 promises dependency-free field inspection in an attached context.
    assert_eq!(db.attach(|db| debug_only(db, input)), 71);
    assert_eq!(db.calls.load(Ordering::SeqCst), 1);
    db.attach(|_| {
        let text = format!("{input:?}");
        assert_eq!(debug_fields(&text).1["value"], "25");
    });
}
#[velnora::tracked(returns(clone))]
fn trace_outer(db: &dyn Database, input: Input) -> String { trace_middle(db, input) }
#[velnora::tracked(returns(clone))]
fn trace_middle(db: &dyn Database, input: Input) -> String { trace_inner(db, input) }
#[velnora::tracked(returns(clone))]
fn trace_inner(_db: &dyn Database, _input: Input) -> String {
    format!("{}", velnora::Backtrace::capture().expect("active query chain"))
}
#[test]
fn call_chain() {
    assert!(velnora::Backtrace::capture().is_none());
    let db = database();
    let input = Input::new(&db, 1);
    let text = db.attach(|db| trace_outer(db, input));
    let names: Vec<_> = text.lines().filter_map(|line| {
        let (index, rest) = line.trim().split_once(':')?;
        index.trim().parse::<i128>().ok()?;
        let (name, arguments) = rest.trim().split_once('(').expect("frame opening");
        let arguments = arguments.trim().strip_suffix(')').expect("frame closing");
        assert!(!arguments.trim().is_empty(), "keyed frame has no argument");
        Some(name.trim())
    }).collect();
    assert_eq!(names, ["trace_inner", "trace_middle", "trace_outer"]);
}
'''

@pytest.fixture(scope="module")
def f16_client():
    with rust_project(product_dir=Path("/app"), product_name="velnora",
                      cargo=Path("/usr/local/bin/cargo"),
                      env=rust_cfg_env("--cfg", "velnora_unstable"), sources={"src/lib.rs": F16_RUST + F16_EXTRA + F16_DISPLAY}) as project:
        built = project.build_tests(args=("--lib",))
        yield project, built.executable("suite_client")
