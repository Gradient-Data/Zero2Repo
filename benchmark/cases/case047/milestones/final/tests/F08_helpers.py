# feature: F08
"""Real independent-process participants and persistence-boundary storage."""

from contextlib import contextmanager
from _helpers import HelperError, start_process, run_command, parse_json_lines
from F02_helpers import F02_STORAGE, f02_project, f02_build
from F04_helpers import F04_TRANSACTIONS


F08_SHARING = r'''
use velnora::{ConcurrencyMode, ReadOnlyDatabase, SetDurabilityError, BackendError};
use velnora::backends::FileBackend;
use std::ops::Bound;
use std::io::{BufRead, Write};

fn f08_emit(s: &str) { println!("{s}"); std::io::stdout().flush().unwrap(); }
fn f08_input() -> String {
    let mut s = String::new();
    assert!(std::io::stdin().lock().read_line(&mut s).unwrap() > 0, "Controller disconnected");
    s.trim().trim_matches('"').to_owned()
}
fn f08_builder(mode: &str) -> velnora::Builder {
    let mut b = Database::builder();
    match mode {
        "default" => (),
        "single" => { b.set_concurrency_mode(ConcurrencyMode::SingleWriter); },
        "multi" => { b.set_concurrency_mode(ConcurrencyMode::MultiWriter); },
        _ => panic!("Unknown sharing mode"),
    }
    b
}
fn f08_state(v: View) {
    if v == f04_before() { f08_emit(r#"{"state":"before"}"#); }
    else if v == f04_after() { f08_emit(r#"{"state":"after"}"#); }
    else { panic!("Unexpected or partial state: {v:?}"); }
}
fn f08_check_append(v: View, round: u64) {
    let mut expected = f04_after();
    for n in 0..round { expected.ordinary.get_mut("balances").unwrap().push((100+n, 1000+13*n)); }
    assert_eq!(v, expected);
}

#[derive(Debug, Default)]
struct F08Save {
    saved: Vec<u8>, count: usize, pause: Option<usize>, armed: bool,
}
struct F08File {
    file: FileBackend, path: String, image: String, control: Arc<Mutex<F08Save>>,
}
impl std::fmt::Debug for F08File {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("F08File").finish_non_exhaustive()
    }
}
impl StorageBackend for F08File {
    fn len(&self) -> std::io::Result<u64> { self.file.len() }
    fn read(&self, o: u64, b: &mut [u8]) -> std::io::Result<()> { self.file.read(o,b) }
    fn write(&self, o: u64, b: &[u8]) -> std::io::Result<()> { self.file.write(o,b) }
    fn set_len(&self, n: u64) -> std::io::Result<()> { self.file.set_len(n) }
    fn sync_data(&self) -> std::io::Result<()> {
        let mut c = self.control.lock().unwrap();
        if c.armed { c.count += 1; }
        if c.armed && c.pause == Some(c.count) {
            // Freeze the last successful save before this still-pending save.
            std::fs::write(&self.image, &c.saved)?;
            f08_emit(&format!(r#"{{"paused":{}}}"#, c.count));
            assert_eq!(f08_input(), "continue");
        }
        self.file.sync_data()?;
        c.saved = std::fs::read(&self.path)?;
        std::fs::write(&self.image, &c.saved)?;
        Ok(())
    }
    fn close(&self) -> std::io::Result<()> { self.file.close() }
    fn try_lock_range(&self, s: Bound<u64>, e: Bound<u64>) -> Result<bool, BackendError> { self.file.try_lock_range(s,e) }
    fn try_lock_shared_range(&self, s: Bound<u64>, e: Bound<u64>) -> Result<bool, BackendError> { self.file.try_lock_shared_range(s,e) }
    fn lock_range(&self, s: Bound<u64>, e: Bound<u64>) -> Result<(), BackendError> { self.file.lock_range(s,e) }
    fn lock_shared_range(&self, s: Bound<u64>, e: Bound<u64>) -> Result<(), BackendError> { self.file.lock_shared_range(s,e) }
    fn unlock_range(&self, s: Bound<u64>, e: Bound<u64>) -> Result<(), BackendError> { self.file.unlock_range(s,e) }
    fn query_lock_range(&self, s: Bound<u64>, e: Bound<u64>) -> Result<bool, BackendError> { self.file.query_lock_range(s,e) }
}
fn f08_worker(path: &str, mode: &str, role: &str, image: &str) {
    let control = Arc::new(Mutex::new(F08Save { saved: std::fs::read(path).unwrap(), ..Default::default() }));
    let mut db: Option<Database> = None;
    let mut ro: Option<ReadOnlyDatabase> = None;
    let opened = if role == "reader" {
        f08_builder(mode).open_read_only(path).map(|r| ro = Some(r))
    } else if role == "saved_writer" {
        let f = std::fs::OpenOptions::new().read(true).write(true).open(path).unwrap();
        f08_builder(mode).create_with_backend(F08File {
            file: FileBackend::new(f).unwrap(), path: path.into(), image: image.into(), control: control.clone(),
        }).map(|r| db = Some(r))
    } else { f08_builder(mode).open(path).map(|r| db = Some(r)) };
    match opened {
        Ok(()) => f08_emit(r#"{"open":"ok"}"#),
        Err(DatabaseError::DatabaseAlreadyOpen) => { f08_emit(r#"{"open":"already_open"}"#); return; },
        Err(e) => panic!("Unexpected database open failure: {e:?}"),
    }
    let read = || {
        if let Some(d) = &db { d.begin_read().unwrap() } else { ro.as_ref().unwrap().begin_read().unwrap() }
    };
    let mut old: Option<ReadTransaction> = None;
    let mut held: Option<WriteTransaction> = None;
    loop {
        let cmd = f08_input();
        let parts: Vec<_> = cmd.split(':').collect();
        match parts[0] {
            "read" => { f08_state(f04_read(&read())); continue; },
            "pin" => { old = Some(read()); f08_state(f04_read(old.as_ref().unwrap())); continue; },
            "old" => { f08_state(f04_read(old.as_ref().unwrap())); continue; },
            "unpin" => { old = None; },
            "begin" => {
                f08_emit(r#"{"attempt":true}"#);
                held = Some(db.as_ref().unwrap().begin_write().unwrap());
                f08_emit(r#"{"begun":true}"#); continue;
            },
            "local" => { f08_state(f04_local(held.as_ref().unwrap())); continue; },
            "edit_held" => f04_edit(held.as_mut().unwrap()),
            "partial" => { held.as_ref().unwrap().open_table(B).unwrap().insert(777,888).unwrap(); },
            "commit" => held.take().unwrap().commit().unwrap(),
            "abort" => held.take().unwrap().abort().unwrap(),
            "drop" => drop(held.take().unwrap()),
            "edit" | "count" | "pause" => {
                let mut tx = db.as_ref().unwrap().begin_write().unwrap(); f04_edit(&mut tx);
                if parts[0] != "edit" {
                    let mut c = control.lock().unwrap(); c.count = 0; c.armed = true;
                    c.pause = if parts[0] == "pause" { Some(parts[1].parse().unwrap()) } else { None };
                }
                tx.commit().unwrap();
                assert_eq!(f04_view(db.as_ref().unwrap()), f04_after());
                if parts[0] != "edit" {
                    let mut c = control.lock().unwrap(); c.armed = false;
                    f08_emit(&format!(r#"{{"syncs":{}}}"#,c.count)); continue;
                }
            },
            "append" => {
                let n: u64 = parts[1].parse().unwrap();
                let tx = db.as_ref().unwrap().begin_write().unwrap();
                f08_check_append(f04_local(&tx), n);
                tx.open_table(B).unwrap().insert(100+n,1000+13*n).unwrap(); tx.commit().unwrap();
                f08_check_append(f04_read(&read()), n+1);
            },
            "check_append" => f08_check_append(f04_read(&read()), parts[1].parse().unwrap()),
            "non_durable" => {
                let mut tx = db.as_ref().unwrap().begin_write().unwrap();
                assert!(matches!(tx.set_durability(Durability::None), Err(SetDurabilityError::NonDurableCommitUnsupported)));
                tx.set_durability(Durability::Immediate).unwrap(); tx.abort().unwrap();
            },
            "quit" => { drop(held); drop(old); drop(ro); drop(db); f08_emit(r#"{"closed":true}"#); return; },
            _ => panic!("Unknown participant command"),
        }
        f08_emit(r#"{"ok":true}"#);
    }
}
fn f08_unsupported() {
    // Same real caller-owned storage is usable under the default regime.
    let db = Database::builder().create_with_backend(Supplied::default()).unwrap();
    f04_seed(&db); assert_eq!(f04_view(&db), f04_before()); drop(db);
    for mode in ["single", "multi"] {
        assert!(matches!(f08_builder(mode).create_with_backend(Supplied::default()),
            Err(DatabaseError::Storage(StorageError::Unsupported))));
    }
}
fn main() {
    let args: Vec<_> = std::env::args().collect();
    match args[1].as_str() {
        "seed" => { let db = Database::create(&args[2]).unwrap(); f04_seed(&db); },
        "worker" => { f08_worker(&args[2], &args[3], &args[4], &args[5]); return; },
        "image" => {
            let b = Supplied::default(); b.0.lock().unwrap().bytes = std::fs::read(&args[2]).unwrap();
            let db = Database::builder().create_with_backend(b).unwrap();
            f08_state(f04_view(&db)); return;
        },
        "unsupported" => f08_unsupported(),
        _ => panic!("Unknown sharing operation"),
    }
    f08_emit(r#"{"ok":true}"#);
}
'''


@contextmanager
def f08_caller():
    source = (F02_STORAGE.replace("velnora::io::Error", "std::io::Error")
              + F04_TRANSACTIONS.split("fn f04_atomic()", 1)[0] + F08_SHARING)
    with f02_project({"src/main.rs": source}, panic="unwind") as (project, cargo):
        build = f02_build(project, cargo)
        diagnostics = [m["message"] for m in build.messages if m["reason"] == "compiler-message"]
        assert build.process.returncode == 0, (build.process, diagnostics)
        yield build.executable("f02_storage_caller")


def f08_run(caller, operation, *args):
    result = run_command([caller, operation, *args], timeout=120)
    assert result.returncode == 0, result
    return parse_json_lines(result.stdout)


@contextmanager
def f08_participant(caller, path, mode="default", role="writer", *, opened=True, image=None, abrupt=False):
    with start_process([caller, "worker", path, mode, role, image or path.with_suffix(".saved")]) as child:
        assert f08_receive(child) == {"open": "ok" if opened else "already_open"}
        yield child
        if abrupt:
            result = child.kill()
            assert result.returncode == -9, result
            return
        if opened:
            child.send_json("quit")
            assert f08_receive(child) == {"closed": True}
        result = child.wait(timeout=30)
        assert result.returncode == 0, result


def f08_command(child, command, expected=None):
    child.send_json(command)
    observed = f08_receive(child)
    assert observed == ({"ok": True} if expected is None else expected)
    return observed


def f08_receive(child, *, timeout=30):
    try:
        return child.read_json(timeout=timeout)
    except HelperError as error:
        result = child.kill()
        raise AssertionError(f"Participant observation failed: {result!r}") from error
