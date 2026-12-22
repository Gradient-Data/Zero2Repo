# feature: F04
"""Public Rust transaction callers using the earlier real storage implementation."""

from contextlib import contextmanager

from _helpers import parse_json_lines, run_command
from F02_helpers import F02_STORAGE, f02_project, f02_build


F04_TRANSACTIONS = r'''
use velnora::{CommitError, Durability, MultimapTableDefinition, MultimapTableHandle,
           ReadableMultimapTable, ReadTransaction, SavepointError, TableError,
           WriteTransaction};
use std::collections::BTreeMap;
use std::sync::{Condvar, mpsc};
use std::time::Duration;

const A: TableDefinition<u64, u64> = TableDefinition::new("accounts");
const B: TableDefinition<u64, u64> = TableDefinition::new("balances");
const OLD: TableDefinition<u64, u64> = TableDefinition::new("old");
const NEW: TableDefinition<u64, u64> = TableDefinition::new("new");
const M: MultimapTableDefinition<u64, u64> = MultimapTableDefinition::new("links");

#[derive(Debug, Clone, PartialEq, Eq)]
struct View {
    ordinary: BTreeMap<String, Vec<(u64, u64)>>,
    multi: BTreeMap<String, Vec<(u64, u64)>>,
}
macro_rules! collect_view {
    ($tx:expr) => {{
        let mut ordinary = BTreeMap::new();
        for h in $tx.list_tables().unwrap() {
            let name = h.name().to_string();
            let t = $tx.open_table(TableDefinition::<u64, u64>::new(&name)).unwrap();
            let mut rows: Vec<_> = t.iter().unwrap().map(|r| {
                let (k, v) = r.unwrap(); (k.value(), v.value())
            }).collect();
            rows.sort();
            assert!(ordinary.insert(name, rows).is_none());
        }
        let mut multi = BTreeMap::new();
        for h in $tx.list_multimap_tables().unwrap() {
            let name = h.name().to_string();
            let t = $tx.open_multimap_table(MultimapTableDefinition::<u64, u64>::new(&name)).unwrap();
            let mut rows = Vec::new();
            for r in t.iter().unwrap() {
                let (k, vs) = r.unwrap();
                for v in vs { rows.push((k.value(), v.unwrap().value())); }
            }
            rows.sort();
            assert!(multi.insert(name, rows).is_none());
        }
        View { ordinary, multi }
    }};
}
fn f04_read(tx: &ReadTransaction) -> View { collect_view!(tx) }
fn f04_local(tx: &WriteTransaction) -> View { collect_view!(tx) }
fn f04_view(db: &Database) -> View { f04_read(&db.begin_read().unwrap()) }
fn f04_before() -> View {
    View {
        ordinary: BTreeMap::from([
            ("accounts".into(), vec![(1, 17), (2, 29), (3, 41), (4, 53)]),
            ("balances".into(), vec![(8, 311)]),
            ("old".into(), vec![(6, 97)]),
        ]),
        multi: BTreeMap::from([("links".into(), vec![(5, 71), (5, 83), (9, 101)])]),
    }
}
fn f04_after() -> View {
    View {
        ordinary: BTreeMap::from([
            ("accounts".into(), vec![(1, 217), (3, 41), (4, 53), (7, 163)]),
            ("balances".into(), vec![(8, 907)]),
            ("new".into(), vec![(12, 419)]),
        ]),
        multi: BTreeMap::from([("links".into(), vec![(5, 83), (5, 197), (9, 101)])]),
    }
}
fn f04_seed(db: &Database) {
    let tx = db.begin_write().unwrap();
    {
        let mut a = tx.open_table(A).unwrap();
        for (k, v) in [(1, 17), (2, 29), (3, 41), (4, 53)] { a.insert(k, v).unwrap(); }
        tx.open_table(B).unwrap().insert(8, 311).unwrap();
        tx.open_table(OLD).unwrap().insert(6, 97).unwrap();
        let mut m = tx.open_multimap_table(M).unwrap();
        for (k, v) in [(5, 71), (5, 83), (9, 101)] { m.insert(k, v).unwrap(); }
    }
    tx.commit().unwrap();
    assert_eq!(f04_view(db), f04_before());
}
fn f04_edit(tx: &mut WriteTransaction) {
    {
        let mut a = tx.open_table(A).unwrap();
        a.insert(1, 217).unwrap(); a.remove(2).unwrap(); a.insert(7, 163).unwrap();
        assert_eq!(a.get(1).unwrap().unwrap().value(), 217);
        assert!(a.get(2).unwrap().is_none());
        tx.open_table(B).unwrap().insert(8, 907).unwrap();
        tx.open_table(NEW).unwrap().insert(12, 419).unwrap();
        let mut m = tx.open_multimap_table(M).unwrap();
        m.remove(5, 71).unwrap(); m.insert(5, 197).unwrap();
    }
    assert!(tx.delete_table(OLD).unwrap());
}
fn f04_progress(db: &Database, expected: &mut View) {
    let tx = db.begin_write().unwrap();
    tx.open_table(B).unwrap().insert(19, 1237).unwrap();
    tx.commit().unwrap();
    expected.ordinary.get_mut("balances").unwrap().push((19, 1237));
    assert_eq!(f04_view(db), *expected);
}

#[derive(Debug, Default)]
struct F04Control {
    reads: usize, fail_at: Option<usize>, hits: usize,
    pause: bool, paused: bool, released: bool,
}
#[derive(Debug, Clone, Default)]
struct F04Backend {
    inner: Supplied,
    control: Arc<(Mutex<F04Control>, Condvar)>,
}
impl F04Backend {
    fn image(bytes: Vec<u8>) -> Self {
        let b = Self::default(); b.inner.0.lock().unwrap().bytes = bytes; b
    }
    fn arm(&self, fail_at: Option<usize>) {
        let mut c = self.control.0.lock().unwrap();
        c.reads = 0; c.hits = 0; c.fail_at = fail_at;
    }
    fn counts(&self) -> (usize, usize) {
        let c = self.control.0.lock().unwrap(); (c.reads, c.hits)
    }
    fn disarm(&self) { self.control.0.lock().unwrap().fail_at = None; }
    fn bytes(&self) -> Vec<u8> { self.inner.0.lock().unwrap().bytes.clone() }
    fn release(&self) {
        let (lock, cv) = &*self.control;
        lock.lock().unwrap().released = true; cv.notify_all();
    }
    fn wait_paused(&self) {
        let (lock, cv) = &*self.control;
        let (c, timeout) = cv.wait_timeout_while(lock.lock().unwrap(), Duration::from_secs(10), |c| !c.paused).unwrap();
        assert!(c.paused && !timeout.timed_out(), "Commit never reached the storage boundary");
    }
}
impl StorageBackend for F04Backend {
    fn len(&self) -> Result<u64, std::io::Error> { self.inner.len() }
    fn read(&self, offset: u64, out: &mut [u8]) -> Result<(), std::io::Error> {
        {
            let mut c = self.control.0.lock().unwrap();
            c.reads += 1;
            if c.fail_at == Some(c.reads) {
                c.hits += 1;
                return Err(std::io::Error::other("caller storage read failure"));
            }
        }
        self.inner.read(offset, out)
    }
    fn write(&self, offset: u64, data: &[u8]) -> Result<(), std::io::Error> { self.inner.write(offset, data) }
    fn set_len(&self, len: u64) -> Result<(), std::io::Error> { self.inner.set_len(len) }
    fn sync_data(&self) -> Result<(), std::io::Error> {
        let (lock, cv) = &*self.control;
        let mut c = lock.lock().unwrap();
        if c.pause && !c.paused {
            c.paused = true; cv.notify_all();
            let (guard, timeout) = cv.wait_timeout_while(c, Duration::from_secs(10), |c| !c.released).unwrap();
            assert!(guard.released && !timeout.timed_out(), "Storage boundary not released");
        }
        self.inner.sync_data()
    }
    fn close(&self) -> Result<(), std::io::Error> { self.inner.close() }
}
fn f04_open(b: F04Backend) -> Database {
    Database::builder().set_cache_size(0).create_with_backend(b).unwrap()
}
fn f04_image() -> Vec<u8> {
    let b = F04Backend::default(); let db = f04_open(b.clone());
    f04_seed(&db); drop(db); b.bytes()
}
fn f04_storage_error(e: &StorageError) -> bool {
    matches!(e, StorageError::Io(_) | StorageError::PreviousIo | StorageError::Corrupted(_))
}
fn f04_refused(result: Result<(), CommitError>) {
    match result {
        Err(CommitError::TransactionPoisoned) => (),
        Err(CommitError::Storage(e)) => assert!(f04_storage_error(&e), "Unexpected storage failure: {e:?}"),
        other => panic!("Failed mutation committed or returned an unrelated failure: {other:?}"),
    }
}
// A later writer is probed on this very handle, before any reopen. All
// fallible use stays in the same classification, including a deferred failure.
#[derive(Clone, Copy)]
enum F04Continuation { Unchanged, Committed, Uncertain }
fn f04_after_io(db: &Database, b: &F04Backend, expected: View) -> F04Continuation {
    assert_eq!(b.counts().1, 1, "The supplied storage must actually fail");
    b.disarm();
    let mut committing = false;
    let attempt = (|| -> Result<(), velnora::Error> {
        let tx = db.begin_write()?;
        tx.open_table(B)?.insert(19, 1237)?;
        committing = true;
        tx.commit()?;
        Ok(())
    })();
    match attempt {
        Ok(()) => {
            let mut wanted = expected;
            wanted.ordinary.get_mut("balances").unwrap().push((19, 1237));
            assert_eq!(f04_view(db), wanted);
            F04Continuation::Committed
        }
        Err(e) => {
            assert!(matches!(e, velnora::Error::Io(_) | velnora::Error::PreviousIo | velnora::Error::Corrupted(_)),
                    "Unrelated failure in subsequent writer: {e:?}");
            // An independently storage-failed commit may have published the
            // complete new transaction. Earlier failures cannot have done so.
            if committing { F04Continuation::Uncertain } else { F04Continuation::Unchanged }
        }
    }
}
fn f04_reopen(b: &F04Backend, expected: &View, continued: F04Continuation) -> Database {
    let reopened = f04_open(F04Backend::image(b.bytes()));
    let mut with_marker = expected.clone();
    with_marker.ordinary.get_mut("balances").unwrap().push((19, 1237));
    let actual = f04_view(&reopened);
    match continued {
        F04Continuation::Unchanged => assert_eq!(actual, *expected),
        F04Continuation::Committed => assert_eq!(actual, with_marker),
        F04Continuation::Uncertain => assert!(actual == *expected || actual == with_marker,
                                             "Partial subsequent commit: {actual:?}"),
    }
    reopened
}

fn f04_atomic() {
    for finish in ["commit", "abort", "drop"] {
        let backend = F04Backend::default();
        let db = Arc::new(f04_open(backend.clone()));
        f04_seed(&db);
        let mut tx = db.begin_write().unwrap(); f04_edit(&mut tx);
        assert_eq!(f04_local(&tx), f04_after());
        assert_eq!(f04_view(&db), f04_before());
        if finish == "commit" {
            backend.control.0.lock().unwrap().pause = true;
            let commit = std::thread::spawn(move || tx.commit().unwrap());
            backend.wait_paused();
            let release = backend.clone();
            let releaser = std::thread::spawn(move || {
                // This only releases a blocked storage call; no timing or
                // nonblocking-read behaviour is part of the verdict.
                std::thread::sleep(Duration::from_millis(200)); release.release();
            });
            // The read is invoked here while the commit's real storage call is
            // held. It is allowed to wait until that commit has finished.
            let view = f04_read(&db.begin_read().unwrap());
            assert!(view == f04_before() || view == f04_after(), "Mixed transaction: {view:?}");
            releaser.join().unwrap(); commit.join().unwrap();
            assert_eq!(f04_view(&db), f04_after());
        } else {
            if finish == "abort" { tx.abort().unwrap(); } else { drop(tx); }
            assert_eq!(f04_view(&db), f04_before());
        }
        drop(db);
        f04_reopen(&backend, &if finish == "commit" { f04_after() } else { f04_before() }, F04Continuation::Unchanged);
    }
}
fn f04_serial() {
    for finish in ["commit", "abort", "drop"] {
        let db = Arc::new(f04_open(F04Backend::default())); f04_seed(&db);
        let first = db.begin_write().unwrap();
        first.open_table(B).unwrap().insert(8, 907).unwrap();
        let peer = db.clone();
        let (attempted, attempt) = mpsc::channel();
        let (acquired, acquisition) = mpsc::channel();
        let second = std::thread::spawn(move || {
            attempted.send(()).unwrap();
            let tx = peer.begin_write().unwrap();
            let value = tx.open_table(B).unwrap().get(8).unwrap().unwrap().value();
            acquired.send(value).unwrap();
            tx.open_table(B).unwrap().insert(8, value + 113).unwrap();
            tx.commit().unwrap();
        });
        attempt.recv_timeout(Duration::from_secs(10)).unwrap();
        assert!(matches!(acquisition.recv_timeout(Duration::from_millis(200)), Err(mpsc::RecvTimeoutError::Timeout)),
                "Second begin_write completed before the live writer ended");
        match finish { "commit" => first.commit().unwrap(), "abort" => first.abort().unwrap(), _ => drop(first) }
        let expected = if finish == "commit" { 907 } else { 311 };
        assert_eq!(acquisition.recv_timeout(Duration::from_secs(10)).unwrap(), expected);
        second.join().unwrap();
        let mut wanted = f04_before(); wanted.ordinary.insert("balances".into(), vec![(8, expected + 113)]);
        assert_eq!(f04_view(&db), wanted);
    }
}
fn f04_lifetime(path: &std::path::Path, finish: &str) {
    use std::io::{BufRead, Write};
    let db = Database::create(path).unwrap(); f04_seed(&db);
    let mut tx = db.begin_write().unwrap(); drop(db);
    f04_edit(&mut tx); assert_eq!(f04_local(&tx), f04_after());
    println!("{{\"phase\":\"live\"}}"); std::io::stdout().flush().unwrap();
    let mut line = String::new(); std::io::stdin().lock().read_line(&mut line).unwrap();
    assert_eq!(line.trim(), "\"finish\"");
    match finish { "commit" => tx.commit().unwrap(), "abort" => tx.abort().unwrap(), "drop" => drop(tx), _ => panic!("Unknown finish") }
    println!("{{\"phase\":\"finished\"}}"); std::io::stdout().flush().unwrap();
    line.clear(); std::io::stdin().lock().read_line(&mut line).unwrap(); assert_eq!(line.trim(), "\"exit\"");
}
fn f04_panic() {
    for extract in [false, true] {
        let db = f04_open(F04Backend::default()); f04_seed(&db);
        let mut tx = db.begin_write().unwrap(); f04_edit(&mut tx);
        {
            let mut table = tx.open_table(A).unwrap();
            let calls = std::sync::Arc::new(std::sync::atomic::AtomicUsize::new(0));
            let result = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
                let observed = calls.clone();
                let predicate = move |_: u64, _: u64| {
                    let count = observed.fetch_add(1, std::sync::atomic::Ordering::SeqCst) + 1;
                    assert_ne!(count, 2, "caller predicate panic"); extract
                };
                if extract {
                    let mut removed = table.extract_if(predicate).unwrap();
                    while let Some(item) = removed.next() { let _ = item.unwrap(); }
                    removed.close().unwrap();
                } else { table.retain(predicate).unwrap(); }
            }));
            assert!(result.is_err()); assert!(calls.load(std::sync::atomic::Ordering::SeqCst) >= 2, "No earlier predicate mutation was exercised");
        }
        assert!(matches!(tx.commit(), Err(CommitError::TransactionPoisoned)));
        let mut wanted = f04_before(); assert_eq!(f04_view(&db), wanted);
        f04_progress(&db, &mut wanted);
    }
}
fn f04_catalog_action(tx: &mut WriteTransaction, op: &str) -> Result<(), TableError> {
    match op {
        "rename" => tx.rename_table(A, TableDefinition::<u64, u64>::new("renamed")),
        "delete" => tx.delete_table(A).map(|exists| assert!(exists)),
        "rename_multi" => tx.rename_multimap_table(M, MultimapTableDefinition::<u64, u64>::new("renamed")),
        "delete_multi" => tx.delete_multimap_table(M).map(|exists| assert!(exists)),
        _ => panic!("Unknown catalog action"),
    }
}
fn f04_catalog_case(image: &[u8], op: &str, fail_at: Option<usize>) -> usize {
    let b = F04Backend::image(image.to_vec()); let db = f04_open(b.clone());
    let mut tx = db.begin_write().unwrap();
    // Prior edits affect other tables, so a failure must roll back more than
    // the single catalog operation under test.
    tx.open_table(B).unwrap().insert(8, 907).unwrap();
    tx.open_table(NEW).unwrap().insert(12, 419).unwrap();
    b.arm(fail_at);
    let result = f04_catalog_action(&mut tx, op);
    let (reads, hits) = b.counts(); b.disarm();
    let mut wanted = f04_before();
    if fail_at.is_some() {
        assert_eq!(hits, 1);
        assert!(matches!(result, Err(TableError::Storage(ref e)) if f04_storage_error(e)), "Expected storage failure: {result:?}");
        f04_refused(tx.commit());
        let continued = f04_after_io(&db, &b, wanted.clone());
        drop(db); f04_reopen(&b, &wanted, continued);
    } else {
        result.unwrap(); tx.commit().unwrap();
        wanted.ordinary.insert("balances".into(), vec![(8, 907)]);
        wanted.ordinary.insert("new".into(), vec![(12, 419)]);
        let map = if op.ends_with("multi") { &mut wanted.multi } else { &mut wanted.ordinary };
        let name = if op.ends_with("multi") { "links" } else { "accounts" };
        let rows = map.remove(name).unwrap(); if op.starts_with("rename") { map.insert("renamed".into(), rows); }
        assert_eq!(f04_view(&db), wanted);
    }
    reads
}
fn f04_catalog() {
    let image = f04_image();
    for op in ["rename", "delete", "rename_multi", "delete_multi"] {
        let reads = f04_catalog_case(&image, op, None);
        // Preparing transaction state may satisfy this operation without another read.
        // Fault every read boundary observed on the live successful operation;
        // no fixed I/O count, page offset, or file layout is assumed.
        for point in 1..=reads { f04_catalog_case(&image, op, Some(point)); }
        println!("{{\"operation\":\"{op}\",\"fault_points\":{reads}}}");
    }
}
fn f04_validation_restore() {
    let db = f04_open(F04Backend::default()); f04_seed(&db);
    let mut tx = db.begin_write().unwrap(); let oldest = tx.persistent_savepoint().unwrap(); tx.commit().unwrap();
    let mut tx = db.begin_write().unwrap(); f04_edit(&mut tx); tx.commit().unwrap();
    let mut tx = db.begin_write().unwrap(); tx.persistent_savepoint().unwrap(); tx.commit().unwrap();
    let mut tx = db.begin_write().unwrap();
    let point = tx.get_persistent_savepoint(oldest).unwrap();
    let mut expected_points: Vec<_> = tx.list_persistent_savepoints().unwrap().collect(); expected_points.sort();
    tx.set_durability(Durability::None).unwrap();
    tx.open_table(B).unwrap().insert(8, 1559).unwrap();
    assert!(matches!(tx.restore_savepoint(&point), Err(SavepointError::ImmediateDurabilityRequired)));
    let mut edited = f04_after(); edited.ordinary.insert("balances".into(), vec![(8, 1559)]);
    let mut wanted = match tx.commit() {
        Ok(()) => edited,
        Err(CommitError::TransactionPoisoned) => f04_after(),
        Err(e) => panic!("Validation failure caused unrelated storage failure: {e:?}"),
    };
    assert_eq!(f04_view(&db), wanted);
    let check = db.begin_write().unwrap();
    let mut points: Vec<_> = check.list_persistent_savepoints().unwrap().collect(); points.sort();
    assert_eq!(points, expected_points); check.abort().unwrap();
    f04_progress(&db, &mut wanted);
}
fn f04_restore_case(image: &[u8], point: u64, fail_at: Option<usize>) -> usize {
    let b = F04Backend::image(image.to_vec()); let db = f04_open(b.clone());
    let mut tx = db.begin_write().unwrap(); let sp = tx.get_persistent_savepoint(point).unwrap();
    let mut expected_points: Vec<_> = tx.list_persistent_savepoints().unwrap().collect();
    expected_points.sort();
    tx.open_table(B).unwrap().insert(8, 1559).unwrap();
    b.arm(fail_at); let restored = tx.restore_savepoint(&sp);
    let (reads, hits) = b.counts(); b.disarm();
    if fail_at.is_some() {
        assert_eq!(hits, 1);
        assert!(matches!(restored, Err(SavepointError::Storage(ref e)) if f04_storage_error(e)), "Expected restore I/O failure: {restored:?}");
        let before = f04_after();
        let wanted = match tx.commit() {
            Ok(()) => {
                let actual = f04_view(&db);
                let mut edited = before.clone(); edited.ordinary.insert("balances".into(), vec![(8, 1559)]);
                assert!(actual == edited || actual == f04_before(), "Partial restoration committed: {actual:?}");
                // This fixture contains the captured oldest point and one newer
                // point. Identities need not encode their creation order.
                if actual == f04_before() { expected_points.retain(|id| *id == point); }
                actual
            }
            Err(CommitError::TransactionPoisoned) => before,
            Err(CommitError::Storage(ref e)) if f04_storage_error(e) => before,
            other => panic!("Unrelated restore commit result: {other:?}"),
        };
        let continued = f04_after_io(&db, &b, wanted.clone());
        drop(sp); drop(db);
        let reopened = f04_reopen(&b, &wanted, continued);
        let tx = reopened.begin_write().unwrap();
        let mut points: Vec<_> = tx.list_persistent_savepoints().unwrap().collect(); points.sort();
        assert_eq!(points, expected_points); tx.abort().unwrap();
    } else {
        restored.unwrap(); tx.commit().unwrap(); assert_eq!(f04_view(&db), f04_before());
    }
    reads
}
fn f04_restore() {
    f04_validation_restore();
    let b = F04Backend::default(); let db = f04_open(b.clone()); f04_seed(&db);
    let mut tx = db.begin_write().unwrap(); let point = tx.persistent_savepoint().unwrap(); tx.commit().unwrap();
    let mut tx = db.begin_write().unwrap(); f04_edit(&mut tx); tx.commit().unwrap();
    let mut tx = db.begin_write().unwrap(); tx.persistent_savepoint().unwrap(); tx.commit().unwrap();
    drop(db); let image = b.bytes();
    let reads = f04_restore_case(&image, point, None);
    for n in 1..=reads { f04_restore_case(&image, point, Some(n)); }
    println!("{{\"operation\":\"restore\",\"fault_points\":{reads}}}");
}
fn main() {
    let args: Vec<_> = std::env::args().collect();
    match args[1].as_str() {
        "atomic" => f04_atomic(), "serial" => f04_serial(), "panic" => f04_panic(),
        "catalog" => f04_catalog(), "restore" => f04_restore(),
        "lifetime" => f04_lifetime(std::path::Path::new(&args[2]), &args[3]),
        "inspect" => {
            let db = Database::open(&args[2]).unwrap();
            assert_eq!(f04_view(&db), if args[3] == "commit" { f04_after() } else { f04_before() });
        }
        _ => panic!("Unknown transaction command"),
    }
    println!("{{\"complete\":true}}");
}
'''


@contextmanager
def f04_caller():
    # Reuse the earlier caller's real byte storage, including strict bounds and
    # lifecycle handling. The added wrapper only coordinates and injects I/O.
    source = F02_STORAGE.replace("velnora::io::Error", "std::io::Error") + F04_TRANSACTIONS
    with f02_project({"src/main.rs": source}, panic="unwind") as (project, cargo):
        build = f02_build(project, cargo)
        assert build.process.returncode == 0, build.process
        yield build.executable("f02_storage_caller")


def f04_run(caller, command, *args):
    result = run_command([caller, command, *args], timeout=120)
    assert result.returncode == 0, result
    observations = parse_json_lines(result.stdout)
    assert observations[-1] == {"complete": True}, observations
    return observations
