# feature: F14
"""Acceptance checks for integrity and recovery entry points."""

from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor, wait

from _helpers import parse_json_lines, run_command, start_process
from F02_helpers import F02_STORAGE, f02_project, f02_build
from F04_helpers import F04_TRANSACTIONS
from F06_helpers import F06_DURABILITY
from F08_helpers import F08_SHARING, f08_caller, f08_command, f08_participant, f08_receive, f08_run


F14_CALLER = r'''
use velnora::{ConcurrencyMode, TransactionError};
use std::sync::atomic::{AtomicUsize, Ordering};

#[derive(Debug)]
struct F14Observed {
    inner: F06Backend, reads: Arc<Mutex<Vec<(usize, usize)>>>,
}
impl StorageBackend for F14Observed {
    fn len(&self) -> std::io::Result<u64> { self.inner.len() }
    fn read(&self, offset: u64, out: &mut [u8]) -> std::io::Result<()> {
        self.inner.read(offset, out)?;
        self.reads.lock().unwrap().push((offset.try_into().unwrap(), out.len()));
        Ok(())
    }
    fn write(&self, o: u64, b: &[u8]) -> std::io::Result<()> { self.inner.write(o, b) }
    fn set_len(&self, n: u64) -> std::io::Result<()> { self.inner.set_len(n) }
    fn sync_data(&self) -> std::io::Result<()> { self.inner.sync_data() }
    fn close(&self) -> std::io::Result<()> { self.inner.close() }
}
fn f14_cold_matches(bytes: &[u8]) -> bool {
    matches!(std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        match Database::builder().create_with_backend(F06Backend::image(bytes.to_vec())) {
            Ok(db) => f04_view(&db) == f04_before(), Err(_) => false,
        }
    })), Ok(true))
}
fn intact() {
    let b = F06Backend::default(); let mut db = f06_open(b.clone());
    f04_seed(&db);
    assert!(db.check_integrity().unwrap());
    assert_eq!(f04_view(&db), f04_before());
    let mut tx = db.begin_write().unwrap();
    tx.set_durability(Durability::None).unwrap(); f04_edit(&mut tx); tx.commit().unwrap();
    assert_eq!(f04_view(&db), f04_after());
    assert!(db.check_integrity().unwrap());
    assert_eq!(f04_view(&db), f04_after());
    assert_eq!(f06_saved_view(&b), f04_after());
    drop(db);
    assert_eq!(f04_view(&f06_open(F06Backend::image(b.live()))), f04_after());

    // FP-14.01: validate backing contents, not merely an I/O operation.
    // Learn record-read ranges without guessing a native page layout.
    // Eager readers may do no later I/O: they use the complete image instead.
    let b = F06Backend::default(); let db = f06_open(b.clone());
    f04_seed(&db); drop(db);
    let b = F06Backend::image(b.live());
    let reads = Arc::new(Mutex::new(Vec::new()));
    let mut builder = Database::builder(); builder.set_cache_size(0);
    let mut db = builder.create_with_backend(F14Observed { inner: b.clone(), reads: reads.clone() }).unwrap();
    assert!(db.check_integrity().unwrap());
    reads.lock().unwrap().clear();
    assert_eq!(f04_view(&db), f04_before());
    let mut damaged = b.live();
    for &(start, length) in reads.lock().unwrap().iter() {
        damaged[start..start + length].fill(0);
    }
    // A separate cold reader establishes that these bytes do not carry the
    // known records; it cannot consume the live handle's cached state.
    if f14_cold_matches(&damaged) { damaged.fill(0); }
    assert!(!f14_cold_matches(&damaged), "Damage did not invalidate the seeded image");
    b.inner.0.lock().unwrap().bytes = damaged;
    match db.check_integrity() {
        Ok(true) => panic!("Damaged backing records certified already intact"),
        Ok(false) => {
            // Repaired contents must be usable and survive close/reopen;
            // the documents do not fix what survives external corruption.
            let repaired = f04_view(&db);
            assert!(db.check_integrity().unwrap());
            drop(db);
            assert_eq!(f04_view(&f06_open(F06Backend::image(b.live()))), repaired);
        },
        Err(DatabaseError::Storage(_)) => {},
        Err(error) => panic!("Unrelated checking failure: {error:?}"),
    }
}
fn conflict(db: &mut Database) {
    assert!(matches!(db.check_integrity(), Err(DatabaseError::TransactionInProgress)));
}
fn conflicts() {
    let mut db = f06_open(F06Backend::default()); f04_seed(&db);
    let read = db.begin_read().unwrap(); conflict(&mut db); drop(read);
    let write = db.begin_write().unwrap(); conflict(&mut db); write.abort().unwrap();
    let write = db.begin_write().unwrap(); let save = write.ephemeral_savepoint().unwrap();
    write.abort().unwrap(); conflict(&mut db); drop(save);
    let read = db.begin_read().unwrap();
    let table = read.open_table(A).unwrap();
    let value = table.get_owned(1).unwrap().unwrap();
    drop(table); drop(read); conflict(&mut db); drop(value);
    assert!(db.check_integrity().unwrap());
    let mut expected = f04_before(); f04_progress(&db, &mut expected);
    assert_eq!(f04_view(&db), expected);
}
fn failure() {
    let b = F06Backend::default(); let mut db = f06_open(b.clone()); f04_seed(&db);
    b.inner.0.lock().unwrap().fault = Some("read");
    assert!(matches!(db.check_integrity(), Err(DatabaseError::Storage(StorageError::Io(_)))));
    assert!(b.inner.0.lock().unwrap().faults > 0);
    b.inner.0.lock().unwrap().fault = None;
    assert!(matches!(db.begin_write(), Err(TransactionError::Storage(_))));
    drop(db);
    let reopened = f06_open(F06Backend::image(b.live()));
    assert_eq!(f04_view(&reopened), f04_before());
    let mut expected = f04_before(); f04_progress(&reopened, &mut expected);
    assert_eq!(f04_view(&reopened), expected);
}
fn clean_open(path: &str) {
    let calls = Arc::new(AtomicUsize::new(0));
    let mut builder = Database::builder(); let counter = calls.clone();
    builder.set_repair_callback(move |_| { counter.fetch_add(1, Ordering::SeqCst); });
    let db = builder.create(path).unwrap(); f04_seed(&db); drop(db);
    assert_eq!(calls.load(Ordering::SeqCst), 0);
    let db = builder.open(path).unwrap(); assert_eq!(f04_view(&db), f04_before()); drop(db);
    assert_eq!(calls.load(Ordering::SeqCst), 0);
}
fn unclean_create(path: &str) {
    let db = Database::create(path).unwrap(); f04_seed(&db);
    std::process::exit(0);
}
fn recover(path: &str) {
    let calls = Arc::new(AtomicUsize::new(0)); let counter = calls.clone();
    let mut builder = Database::builder();
    builder.set_repair_callback(move |session| {
        assert!((0.0..1.0).contains(&session.progress()));
        counter.fetch_add(1, Ordering::SeqCst); session.abort();
    });
    assert!(matches!(builder.open(path), Err(DatabaseError::RepairAborted)));
    assert!(calls.load(Ordering::SeqCst) > 0);
    let calls = Arc::new(AtomicUsize::new(0)); let counter = calls.clone();
    let mut builder = Database::builder();
    builder.set_repair_callback(move |session| {
        assert!((0.0..1.0).contains(&session.progress()));
        counter.fetch_add(1, Ordering::SeqCst);
    });
    let db = builder.open(path).unwrap(); assert!(calls.load(Ordering::SeqCst) > 0);
    assert_eq!(f04_view(&db), f04_before());
}
fn main() {
    let args: Vec<_> = std::env::args().collect();
    match args[1].as_str() {
        "intact" => intact(), "conflicts" => conflicts(), "failure" => failure(),
        "clean_open" => clean_open(&args[2]), "unclean_create" => unclean_create(&args[2]),
        "recover" => recover(&args[2]), _ => panic!("Unknown operation"),
    }
    println!("{{\"complete\":true}}");
}
'''

F14_SHARING = r'''
struct F14PausedFile { file: FileBackend, pause: Arc<Mutex<bool>> }
impl std::fmt::Debug for F14PausedFile {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("F14PausedFile").finish_non_exhaustive()
    }
}
impl StorageBackend for F14PausedFile {
    fn len(&self) -> std::io::Result<u64> { self.file.len() }
    fn read(&self, offset: u64, out: &mut [u8]) -> std::io::Result<()> {
        let mut pause = self.pause.lock().unwrap();
        if *pause {
            *pause = false; drop(pause);
            f08_emit(r#"{"paused":true}"#);
            assert_eq!(f08_input(), "continue");
        }
        self.file.read(offset, out)
    }
    fn write(&self, o: u64, b: &[u8]) -> std::io::Result<()> { self.file.write(o,b) }
    fn set_len(&self, n: u64) -> std::io::Result<()> { self.file.set_len(n) }
    fn sync_data(&self) -> std::io::Result<()> { self.file.sync_data() }
    fn close(&self) -> std::io::Result<()> { self.file.close() }
    fn try_lock_range(&self, s: Bound<u64>, e: Bound<u64>) -> Result<bool, BackendError> { self.file.try_lock_range(s,e) }
    fn try_lock_shared_range(&self, s: Bound<u64>, e: Bound<u64>) -> Result<bool, BackendError> { self.file.try_lock_shared_range(s,e) }
    fn lock_range(&self, s: Bound<u64>, e: Bound<u64>) -> Result<(), BackendError> { self.file.lock_range(s,e) }
    fn lock_shared_range(&self, s: Bound<u64>, e: Bound<u64>) -> Result<(), BackendError> { self.file.lock_shared_range(s,e) }
    fn unlock_range(&self, s: Bound<u64>, e: Bound<u64>) -> Result<(), BackendError> { self.file.unlock_range(s,e) }
    fn query_lock_range(&self, s: Bound<u64>, e: Bound<u64>) -> Result<bool, BackendError> { self.file.query_lock_range(s,e) }
}
fn main() {
    let path = std::env::args().nth(1).unwrap();
    let file = std::fs::OpenOptions::new().read(true).write(true).open(path).unwrap();
    let pause = Arc::new(Mutex::new(false));
    let mut db = f08_builder("multi").create_with_backend(F14PausedFile {
        file: FileBackend::new(file).unwrap(), pause: pause.clone(),
    }).unwrap();
    f08_emit(r#"{"open":"ok"}"#);
    loop {
        match f08_input().as_str() {
            command @ ("check" | "pause") => {
                *pause.lock().unwrap() = command == "pause";
                f08_emit(r#"{"attempt":true}"#);
                let intact = db.check_integrity().unwrap();
                f08_emit(&format!(r#"{{"intact":{intact}}}"#));
            },
            "quit" => { drop(db); f08_emit(r#"{"closed":true}"#); return; },
            _ => panic!("Unknown command"),
        }
    }
}
'''


@contextmanager
def f14_caller():
    source = (F02_STORAGE.replace("velnora::io::Error", "std::io::Error")
              + F04_TRANSACTIONS.split("fn f04_atomic()", 1)[0]
              + F06_DURABILITY.split("fn main()", 1)[0].replace("use velnora::TransactionError;", "")
              + F14_CALLER)
    with f02_project({"src/main.rs": source}, panic="unwind") as (project, cargo):
        build = f02_build(project, cargo)
        assert build.process.returncode == 0, build.process
        yield build.executable("f02_storage_caller")


def f14_run(*invocations):
    """Run each argument list on one build of the caller."""
    with f14_caller() as caller:
        for arguments in invocations:
            result = run_command([caller, *arguments], timeout=120)
            assert result.returncode == 0, result
            assert parse_json_lines(result.stdout) == [{"complete": True}], result


def test_intact_and_pending_state():
    # Checking intact storage preserves and persists pending committed state.
    f14_run(["intact"])


def test_local_conflicts():
    f14_run(["conflicts"])


def test_storage_failure_disables_writes():
    f14_run(["failure"])


def test_clean_open_without_repair(tmp_path):
    with f14_caller() as caller:
        clean = run_command([caller, "clean_open", tmp_path / "clean.velnora"], timeout=120)
        assert clean.returncode == 0, clean
        assert parse_json_lines(clean.stdout) == [{"complete": True}]
        path = tmp_path / "unclean.velnora"
        crashed = run_command([caller, "unclean_create", path], timeout=120)
        assert crashed.returncode == 0, crashed
        recovered = run_command([caller, "recover", path], timeout=120)
        assert recovered.returncode == 0, recovered
        assert parse_json_lines(recovered.stdout) == [{"complete": True}]


@contextmanager
def f14_sharing_caller():
    source = (F02_STORAGE.replace("velnora::io::Error", "std::io::Error")
              + F04_TRANSACTIONS.split("fn f04_atomic()", 1)[0]
              + F08_SHARING.split("#[derive(Debug, Default)]", 1)[0]
              + F14_SHARING)
    with f02_project({"src/main.rs": source}, panic="unwind") as (project, cargo):
        build = f02_build(project, cargo)
        assert build.process.returncode == 0, build.process
        yield build.executable("f02_storage_caller")


def test_shared_check_coordinates_writers_and_snapshots(tmp_path):
    path = tmp_path / "shared.velnora"
    with f08_caller() as peer_caller, f14_sharing_caller() as checker_caller:
        f08_run(peer_caller, "seed", path)
        with f08_participant(peer_caller, path, "multi") as writer:
            with f08_participant(peer_caller, path, "multi", "reader") as reader:
                with start_process([checker_caller, path]) as checker:
                    assert f08_receive(checker) == {"open": "ok"}
                    f08_command(reader, "pin", {"state": "before"})
                    writer.send_json("begin")
                    assert f08_receive(writer) == {"attempt": True}
                    assert f08_receive(writer) == {"begun": True}
                    f08_command(writer, "edit_held")
                    checker.send_json("check")
                    assert f08_receive(checker) == {"attempt": True}
                    with ThreadPoolExecutor(max_workers=1) as pool:
                        checked = pool.submit(f08_receive, checker)
                        try:
                            done, _ = wait([checked], timeout=0.3)
                            assert not done, "Checking completed during a peer write"
                        finally:
                            f08_command(writer, "commit")
                        assert checked.result(timeout=30) == {"intact": True}
                    f08_command(reader, "old", {"state": "before"})
                    f08_command(reader, "read", {"state": "after"})

                    checker.send_json("pause")
                    assert f08_receive(checker) == {"attempt": True}
                    assert f08_receive(checker) == {"paused": True}
                    writer.send_json("begin")
                    assert f08_receive(writer) == {"attempt": True}
                    with ThreadPoolExecutor(max_workers=1) as pool:
                        begun = pool.submit(f08_receive, writer)
                        try:
                            done, _ = wait([begun], timeout=0.3)
                            assert not done, "A peer write began during checking"
                        finally:
                            checker.send_json("continue")
                        assert f08_receive(checker) == {"intact": True}
                        assert begun.result(timeout=30) == {"begun": True}
                    f08_command(writer, "local", {"state": "after"})
                    f08_command(writer, "commit")
                    f08_command(writer, "append:0")
                    f08_command(reader, "old", {"state": "before"})
                    f08_command(reader, "check_append:1")
                    checker.send_json("quit")
                    assert f08_receive(checker) == {"closed": True}
                    result = checker.wait(timeout=30)
                    assert result.returncode == 0, result
