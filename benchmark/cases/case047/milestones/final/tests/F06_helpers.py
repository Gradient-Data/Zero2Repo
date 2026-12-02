# feature: F06
"""Durable caller-owned storage and real process-interruption probes."""

from contextlib import contextmanager

from _helpers import parse_json_lines, run_command
from F02_helpers import F02_STORAGE, f02_project, f02_build
from F04_helpers import F04_TRANSACTIONS


F06_DURABILITY = r'''
use velnora::TransactionError;
use velnora::backends::FileBackend;
use std::io::{BufRead, Write};

// Supplied owns the live bytes; saved is a separate persistence domain.
// Successful sync really saves all bytes. Reopening a saved image cannot
// accidentally consume unpersisted writes from the live storage.
#[derive(Debug, Default)]
struct F06Persistence {
    saved: Vec<u8>, syncs: usize, fault: Option<(usize, bool)>, hits: usize,
}
#[derive(Debug, Clone, Default)]
struct F06Backend {
    inner: Supplied,
    persistence: Arc<Mutex<F06Persistence>>,
}
impl F06Backend {
    fn image(bytes: Vec<u8>) -> Self {
        let b = Self::default();
        b.inner.0.lock().unwrap().bytes = bytes.clone();
        b.persistence.lock().unwrap().saved = bytes;
        b
    }
    fn saved(&self) -> Vec<u8> { self.persistence.lock().unwrap().saved.clone() }
    fn live(&self) -> Vec<u8> { self.inner.0.lock().unwrap().bytes.clone() }
    fn arm(&self, fault: Option<(usize, bool)>) {
        let mut p = self.persistence.lock().unwrap();
        p.syncs = 0; p.hits = 0; p.fault = fault;
    }
}
impl StorageBackend for F06Backend {
    fn len(&self) -> std::io::Result<u64> { self.inner.len() }
    fn read(&self, offset: u64, out: &mut [u8]) -> std::io::Result<()> { self.inner.read(offset, out) }
    fn write(&self, offset: u64, data: &[u8]) -> std::io::Result<()> { self.inner.write(offset, data) }
    fn set_len(&self, len: u64) -> std::io::Result<()> { self.inner.set_len(len) }
    fn sync_data(&self) -> std::io::Result<()> {
        let mut p = self.persistence.lock().unwrap(); p.syncs += 1;
        let failure = p.fault.filter(|(n, _)| *n == p.syncs);
        if failure == Some((p.syncs, false)) {
            p.hits += 1;
            return Err(std::io::Error::other("persistence failed before saving"));
        }
        self.inner.sync_data()?;
        p.saved = self.live();
        if failure == Some((p.syncs, true)) {
            p.hits += 1;
            return Err(std::io::Error::other("persistence failed after saving"));
        }
        Ok(())
    }
    fn close(&self) -> std::io::Result<()> { self.inner.close() }
}
fn f06_open(b: F06Backend) -> Database {
    Database::builder().create_with_backend(b).unwrap()
}
fn f06_saved_view(b: &F06Backend) -> View {
    f04_view(&f06_open(F06Backend::image(b.saved())))
}
fn f06_default() {
    let b = F06Backend::default(); let db = f06_open(b.clone());
    f04_seed(&db);
    assert_eq!(f06_saved_view(&b), f04_before());
    let mut tx = db.begin_write().unwrap(); f04_edit(&mut tx); tx.commit().unwrap();
    assert_eq!(f04_view(&db), f04_after());
    // Read before dropping the live handle: close cannot rescue the commit.
    assert_eq!(f06_saved_view(&b), f04_after());
    drop(db);
    assert_eq!(f04_view(&f06_open(F06Backend::image(b.live()))), f04_after());
}
fn f06_non_durable() {
    for finish in ["close", "immediate"] {
        let b = F06Backend::default(); let db = f06_open(b.clone()); f04_seed(&db);
        let mut tx = db.begin_write().unwrap();
        tx.set_durability(Durability::None).unwrap(); f04_edit(&mut tx); tx.commit().unwrap();
        assert_eq!(f04_view(&db), f04_after());
        let mut expected = f04_after();
        if finish == "immediate" {
            let mut tx = db.begin_write().unwrap();
            tx.set_durability(Durability::Immediate).unwrap();
            tx.open_table(B).unwrap().insert(19, 1237).unwrap(); tx.commit().unwrap();
            expected.ordinary.get_mut("balances").unwrap().push((19, 1237));
            assert_eq!(f06_saved_view(&b), expected);
        }
        drop(db);
        assert_eq!(f06_saved_view(&b), expected);
        assert_eq!(f04_view(&f06_open(F06Backend::image(b.live()))), expected);
    }
}
fn f06_failed_case(image: &[u8], fault: Option<(usize, bool)>) -> usize {
    let b = F06Backend::image(image.to_vec()); let db = f06_open(b.clone());
    assert_eq!(f04_view(&db), f04_before());
    let mut tx = db.begin_write().unwrap(); f04_edit(&mut tx); b.arm(fault);
    let committed = tx.commit();
    let syncs = b.persistence.lock().unwrap().syncs;
    if fault.is_some() {
        assert_eq!(b.persistence.lock().unwrap().hits, 1, "Storage fault not exercised");
        assert!(matches!(committed, Err(CommitError::Storage(StorageError::Io(_)))),
                "Commit must report the storage failure: {committed:?}");
        b.persistence.lock().unwrap().fault = None;
        // Clear the external fault first; refusal must belong to the session.
        for _ in 0..2 {
            assert!(matches!(db.begin_write(), Err(TransactionError::Storage(_))),
                    "Failed session accepted a new writer or returned an unrelated error");
        }
        let recovered = f06_saved_view(&b);
        assert!(recovered == f04_before() || recovered == f04_after(),
                "Partially persistent failed commit: {recovered:?}");
        drop(db);
        let reopened = f06_open(F06Backend::image(b.live()));
        let actual = f04_view(&reopened);
        assert!(actual == f04_before() || actual == f04_after(), "Partial recovery: {actual:?}");
        let mut wanted = actual; f04_progress(&reopened, &mut wanted);
    } else {
        committed.unwrap(); assert_eq!(f06_saved_view(&b), f04_after());
    }
    syncs
}
fn f06_failures() {
    let b = F06Backend::default(); let db = f06_open(b.clone()); f04_seed(&db); drop(db);
    let image = b.saved(); let syncs = f06_failed_case(&image, None);
    assert!(syncs > 0, "No persistence boundary available for fault injection");
    // Discover the caller-visible boundaries, without pinning their count or
    // their position in a particular file layout or commit algorithm.
    for n in 1..=syncs {
        for after in [false, true] { f06_failed_case(&image, Some((n, after))); }
    }
}
fn f06_hold(phase: &str) {
    println!("{{\"phase\":\"{phase}\"}}"); std::io::stdout().flush().unwrap();
    let mut line = String::new();
    assert!(std::io::stdin().lock().read_line(&mut line).unwrap() > 0, "Controller disconnected");
    assert_eq!(line.trim(), "\"continue\"");
}
struct F06File {
    inner: FileBackend,
    pause: Arc<Mutex<Option<String>>>,
}
impl std::fmt::Debug for F06File {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("F06File").finish_non_exhaustive()
    }
}
impl F06File {
    fn boundary(&self, operation: &str, after: bool) {
        let wanted = format!("{operation}_{}", if after { "after" } else { "before" });
        let mut p = self.pause.lock().unwrap();
        if p.as_deref() == Some(&wanted) {
            *p = None; drop(p); f06_hold(&wanted);
        }
    }
}
impl StorageBackend for F06File {
    fn len(&self) -> std::io::Result<u64> { self.inner.len() }
    fn read(&self, offset: u64, out: &mut [u8]) -> std::io::Result<()> { self.inner.read(offset, out) }
    fn write(&self, offset: u64, data: &[u8]) -> std::io::Result<()> {
        self.boundary("write", false); self.inner.write(offset, data)
    }
    fn set_len(&self, len: u64) -> std::io::Result<()> { self.inner.set_len(len) }
    fn sync_data(&self) -> std::io::Result<()> {
        self.boundary("sync", false); self.inner.sync_data()?; self.boundary("sync", true); Ok(())
    }
    fn close(&self) -> std::io::Result<()> { self.inner.close() }
}
fn f06_child(path: &str, phase: &str) {
    let file = std::fs::OpenOptions::new().create(true).truncate(true).read(true).write(true).open(path).unwrap();
    let pause = Arc::new(Mutex::new(None));
    let db = Database::builder().create_with_backend(F06File {
        inner: FileBackend::new(file).unwrap(), pause: pause.clone(),
    }).unwrap();
    f04_seed(&db);
    let mut tx = db.begin_write().unwrap();
    if phase == "update" {
        tx.open_table(A).unwrap().insert(1, 217).unwrap();
        f06_hold("update");
        tx.abort().unwrap();
    } else {
        f04_edit(&mut tx);
        if phase != "committed" { *pause.lock().unwrap() = Some(phase.to_string()); }
        tx.commit().unwrap();
        assert_eq!(f04_view(&db), f04_after());
        f06_hold("committed");
    }
    drop(db);
}
fn main() {
    let args: Vec<_> = std::env::args().collect();
    match args[1].as_str() {
        "default" => f06_default(),
        "non_durable" => f06_non_durable(),
        "failures" => f06_failures(),
        "child" => f06_child(&args[2], &args[3]),
        "inspect" => {
            let db = Database::open(&args[2]).unwrap();
            let actual = f04_view(&db);
            match args[3].as_str() {
                "before" => assert_eq!(actual, f04_before()),
                "after" => assert_eq!(actual, f04_after()),
                "whole" => assert!(actual == f04_before() || actual == f04_after(), "Partial crash recovery: {actual:?}"),
                _ => panic!("Unknown expected state"),
            }
            let mut wanted = actual; f04_progress(&db, &mut wanted);
        }
        _ => panic!("Unknown durability command"),
    }
    println!("{{\"complete\":true}}");
}
'''


@contextmanager
def f06_caller():
    # Import the earlier feature's semantic fixtures and complete-view reader.
    # Its standalone test commands are not included in this caller.
    source = (F02_STORAGE.replace("velnora::io::Error", "std::io::Error")
              + F04_TRANSACTIONS.split("fn f04_atomic()", 1)[0]
              + F06_DURABILITY)
    with f02_project({"src/main.rs": source}, panic="unwind") as (project, cargo):
        build = f02_build(project, cargo)
        assert build.process.returncode == 0, build.process
        yield build.executable("f02_storage_caller")


def f06_run(caller, command, *args):
    result = run_command([caller, command, *args], timeout=120)
    assert result.returncode == 0, result
    assert parse_json_lines(result.stdout) == [{"complete": True}], result
