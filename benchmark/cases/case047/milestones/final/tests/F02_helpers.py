# feature: F02
"""Real supplied storage and isolated build callers."""

from contextlib import contextmanager
import json
from pathlib import Path
import shutil
import sys

from _helpers import cargo_build, rust_library_directory, run_command, rust_project


F02_STORAGE = r'''
use velnora::{Database, DatabaseError, ReadableDatabase, ReadableTable, StorageBackend,
           StorageError, TableDefinition, TableHandle};
use velnora::backends::InMemoryBackend;
use std::sync::{Arc, Mutex};

#[derive(Debug, Default)]
struct State {
    bytes: Vec<u8>, saved: Vec<u8>, closes: usize, after_close: usize, accesses: usize,
    fault: Option<&'static str>, faults: usize,
}
#[derive(Debug, Clone, Default)]
struct Supplied(Arc<Mutex<State>>);
impl Supplied {
    fn access<T>(&self, operation: &str, f: impl FnOnce(&mut State) -> Result<T, velnora::io::Error>)
        -> Result<T, velnora::io::Error> {
        let mut s = self.0.lock().unwrap();
        s.accesses += 1;
        if s.closes != 0 {
            s.after_close += 1;
            return Err(velnora::io::Error::other("access after close"));
        }
        if s.fault == Some(operation) {
            s.faults += 1;
            return Err(velnora::io::Error::other("supplied storage failure"));
        }
        f(&mut s)
    }
    fn report(&self, phase: &str) {
        let s = self.0.lock().unwrap();
        println!("{{\"phase\":\"{phase}\",\"closes\":{},\"after_close\":{},\"accesses\":{},\"faults\":{}}}",
            s.closes, s.after_close, s.accesses, s.faults);
    }
}
impl StorageBackend for Supplied {
    fn try_lock_range(&self, _start: core::ops::Bound<u64>, _end: core::ops::Bound<u64>) -> Result<bool, velnora::BackendError> {
        self.access("lock", |_| Ok(())).map_err(velnora::BackendError::Io)?;
        Err(velnora::BackendError::Unsupported)
    }
    fn try_lock_shared_range(&self, _start: core::ops::Bound<u64>, _end: core::ops::Bound<u64>) -> Result<bool, velnora::BackendError> {
        self.access("lock", |_| Ok(())).map_err(velnora::BackendError::Io)?;
        Err(velnora::BackendError::Unsupported)
    }
    fn lock_range(&self, _start: core::ops::Bound<u64>, _end: core::ops::Bound<u64>) -> Result<(), velnora::BackendError> {
        self.access("lock", |_| Ok(())).map_err(velnora::BackendError::Io)?;
        Err(velnora::BackendError::Unsupported)
    }
    fn lock_shared_range(&self, _start: core::ops::Bound<u64>, _end: core::ops::Bound<u64>) -> Result<(), velnora::BackendError> {
        self.access("lock", |_| Ok(())).map_err(velnora::BackendError::Io)?;
        Err(velnora::BackendError::Unsupported)
    }
    fn unlock_range(&self, _start: core::ops::Bound<u64>, _end: core::ops::Bound<u64>) -> Result<(), velnora::BackendError> {
        self.access("lock", |_| Ok(())).map_err(velnora::BackendError::Io)?;
        Err(velnora::BackendError::Unsupported)
    }
    fn query_lock_range(&self, _start: core::ops::Bound<u64>, _end: core::ops::Bound<u64>) -> Result<bool, velnora::BackendError> {
        self.access("lock", |_| Ok(())).map_err(velnora::BackendError::Io)?;
        Err(velnora::BackendError::Unsupported)
    }
    fn len(&self) -> Result<u64, velnora::io::Error> {
        self.access("len", |s| Ok(s.bytes.len() as u64))
    }
    fn read(&self, offset: u64, out: &mut [u8]) -> Result<(), velnora::io::Error> {
        self.access("read", |s| {
            let start = usize::try_from(offset).unwrap();
            let data = s.bytes.get(start..start.checked_add(out.len()).unwrap())
                .ok_or_else(|| velnora::io::Error::other("read beyond storage"))?;
            out.copy_from_slice(data); Ok(())
        })
    }
    fn write(&self, offset: u64, data: &[u8]) -> Result<(), velnora::io::Error> {
        self.access("write", |s| {
            let start = usize::try_from(offset).unwrap();
            let out = s.bytes.get_mut(start..start.checked_add(data.len()).unwrap())
                .ok_or_else(|| velnora::io::Error::other("write beyond storage"))?;
            out.copy_from_slice(data); Ok(())
        })
    }
    fn set_len(&self, len: u64) -> Result<(), velnora::io::Error> {
        self.access("set_len", |s| { s.bytes.resize(usize::try_from(len).unwrap(), 0); Ok(()) })
    }
    fn sync_data(&self) -> Result<(), velnora::io::Error> { self.access("sync", |s| { s.saved = s.bytes.clone(); Ok(()) }) }
    fn close(&self) -> Result<(), velnora::io::Error> {
        self.0.lock().unwrap().closes += 1; Ok(())
    }
}
const RECORDS: TableDefinition<u64, u64> = TableDefinition::new("records");
fn put(db: &Database, key: u64, value: u64) {
    let tx = db.begin_write().unwrap();
    tx.open_table(RECORDS).unwrap().insert(key, value).unwrap();
    tx.commit().unwrap();
}
fn contents(db: &Database) {
    let tx = db.begin_read().unwrap();
    let names: Vec<_> = tx.list_tables().unwrap().map(|t| t.name().to_owned()).collect();
    let rows: Vec<[u64; 2]> = if names.is_empty() { Vec::new() } else {
        tx.open_table(RECORDS).unwrap().iter().unwrap().map(|r| {
            let (k, v) = r.unwrap(); [k.value(), v.value()]
        }).collect()
    };
    println!("{{\"tables\":{:?},\"rows\":{:?}}}", names, rows);
}
fn rejected(result: Result<Database, DatabaseError>, invalid: bool) {
    match result {
        Err(DatabaseError::Storage(StorageError::Io(error))) => {
            if invalid { assert_eq!(error.kind(), std::io::ErrorKind::InvalidData); }
            println!("{{\"result\":\"Storage/Io\"}}");
        }
        Ok(_) => panic!("Expected supplied storage failure, opening succeeded"),
        Err(error) => panic!("Expected supplied storage failure, got {error:?}"),
    }
}
'''

F02_MAIN = r'''
fn update_failed(db: &Database, key: u64, value: u64) -> bool {
    let tx = match db.begin_write() {
        Ok(tx) => tx,
        Err(velnora::TransactionError::Storage(StorageError::Io(_))) => return true,
        Err(error) => panic!("Unrelated transaction failure: {error:?}"),
    };
    let updated = (|| {
        let mut table = tx.open_table(RECORDS).map_err(|error| match error {
            velnora::TableError::Storage(error) => error,
            error => panic!("Unrelated table failure: {error:?}"),
        })?;
        table.insert(key, value).map(|_| ())
    })();
    match updated {
        Err(StorageError::Io(_)) => { drop(tx); true },
        Err(error) => panic!("Unrelated update failure: {error:?}"),
        Ok(()) => match tx.commit() {
            Ok(()) => false,
            Err(velnora::CommitError::Storage(StorageError::Io(_))) => true,
            Err(error) => panic!("Unrelated finalization failure: {error:?}"),
        },
    }
}
fn main() {
    let args: Vec<_> = std::env::args().collect();
    match args[1].as_str() {
        "supplied" => {
            for file in [false, true] {
                let path = std::path::Path::new(&args[2]);
                let backend = Supplied::default();
                let db = if file {
                    Database::builder().create_file(std::fs::OpenOptions::new().create(true).truncate(true).read(true).write(true).open(path).unwrap()).unwrap()
                } else { Database::builder().create_with_backend(backend.clone()).unwrap() };
                contents(&db);
                put(&db, 37, 804); put(&db, 92, 1163); contents(&db); drop(db);
                let db = if file {
                    Database::builder().create_file(std::fs::OpenOptions::new().read(true).write(true).open(path).unwrap()).unwrap()
                } else {
                    let reopened = Supplied::default();
                    reopened.0.lock().unwrap().bytes = backend.0.lock().unwrap().bytes.clone();
                    Database::builder().create_with_backend(reopened).unwrap()
                };
                contents(&db); put(&db, 37, 1906); contents(&db); drop(db);
                for data in [b"unrelated document\n".to_vec(), vec![0; 16384]] {
                    if file {
                        std::fs::write(path, &data).unwrap();
                        rejected(Database::builder().create_file(std::fs::OpenOptions::new().read(true).write(true).open(path).unwrap()), true);
                    } else {
                        let bad = Supplied::default(); bad.0.lock().unwrap().bytes = data;
                        rejected(Database::builder().create_with_backend(bad), true);
                    }
                }
            }
        }
        "memory" => {
            let first = Database::builder().create_with_backend(InMemoryBackend::new()).unwrap();
            contents(&first); put(&first, 37, 804); put(&first, 92, 1163); contents(&first);
            let second = Database::builder().create_with_backend(InMemoryBackend::new()).unwrap();
            contents(&second); put(&second, 37, 2491); contents(&second); contents(&first);
            drop(first); drop(second);
            contents(&Database::builder().create_with_backend(InMemoryBackend::new()).unwrap());
        }
        "lifetime" => {
            let seed = Supplied::default();
            let db = Database::builder().create_with_backend(seed.clone()).unwrap();
            put(&db, 37, 804); contents(&db); drop(db); seed.report("normal");
            let valid = seed.0.lock().unwrap().bytes.clone();
            let durable = Supplied::default();
            durable.0.lock().unwrap().bytes = seed.0.lock().unwrap().saved.clone();
            let db = Database::builder().create_with_backend(durable).unwrap();
            assert_eq!(db.begin_read().unwrap().open_table(RECORDS).unwrap().get(37).unwrap().unwrap().value(), 804);
            drop(db);
            for operation in ["len", "read", "set_len", "write", "sync"] {
                let backend = Supplied::default();
                {
                    let mut s = backend.0.lock().unwrap();
                    if operation == "read" { s.bytes = valid.clone(); }
                    s.fault = Some(operation);
                }
                let opened = Database::builder().create_with_backend(backend.clone());
                if operation == "sync" && backend.0.lock().unwrap().faults == 0 {
                    // FP-02.03 exposes actual failures; FP-06.01 requires durable
                    // commits, without fixing a persistence phase during open.
                    let db = opened.unwrap();
                    assert_eq!(backend.0.lock().unwrap().closes, 0);
                    assert_eq!(db.begin_read().unwrap().list_tables().unwrap().count(), 0);
                    assert!(update_failed(&db, 37, 1804), "Actual sync failure must be exposed");
                    assert!(backend.0.lock().unwrap().faults > 0);
                    backend.0.lock().unwrap().fault = None;
                    drop(db);
                    println!("{{\"result\":\"Storage/Io\"}}");
                } else {
                    rejected(opened, false);
                }
                backend.report(operation);
            }
            let invalid = Supplied::default(); invalid.0.lock().unwrap().bytes = vec![0xAB; 4096];
            rejected(Database::builder().create_with_backend(invalid.clone()), true);
            invalid.report("invalid");
            // Start from working storage, then fail actual update I/O.
            // Writes may happen during mutation or during finalization.
            for operation in ["write", "sync"] {
                let backend = Supplied::default();
                let db = Database::builder().create_with_backend(backend.clone()).unwrap();
                put(&db, 37, 804);
                let tx = db.begin_write().unwrap();
                let updated = {
                    let mut table = tx.open_table(RECORDS).unwrap();
                    assert_eq!(table.get(37).unwrap().unwrap().value(), 804);
                    backend.0.lock().unwrap().fault = Some(operation);
                    table.insert(92, 1163).map(|_| ())
                };
                let failed = match updated {
                    Err(StorageError::Io(_)) => { drop(tx); true },
                    Err(error) => panic!("Unrelated update failure: {error:?}"),
                    Ok(()) => match tx.commit() {
                        Ok(()) => false,
                        Err(velnora::CommitError::Storage(StorageError::Io(_))) => true,
                        Err(error) => panic!("Unrelated finalization failure: {error:?}"),
                    },
                };
                assert_eq!(failed, backend.0.lock().unwrap().faults > 0,
                           "Actual storage failures must be exposed");
                backend.0.lock().unwrap().fault = None;
                if !failed {
                    let image = Supplied::default();
                    image.0.lock().unwrap().bytes = backend.0.lock().unwrap().saved.clone();
                    let reopened = Database::builder().create_with_backend(image).unwrap();
                    let read = reopened.begin_read().unwrap();
                    let table = read.open_table(RECORDS).unwrap();
                    assert_eq!(table.iter().unwrap().map(|r| {
                        let (k, v) = r.unwrap(); (k.value(), v.value())
                    }).collect::<Vec<_>>(), vec![(37, 804), (92, 1163)]);
                }
                drop(db);
                let state = backend.0.lock().unwrap();
                assert_eq!(state.closes, 1);
                assert_eq!(state.after_close, 0);
            }
            for finish in ["commit", "abort", "drop"] {
                let backend = Supplied::default();
                let db = Database::builder().create_with_backend(backend.clone()).unwrap();
                put(&db, 37, 804);
                let tx = db.begin_write().unwrap(); drop(db); backend.report("retained");
                {
                    let mut table = tx.open_table(RECORDS).unwrap();
                    assert_eq!(table.get(37).unwrap().unwrap().value(), 804);
                    table.insert(92, 1163).unwrap();
                    assert_eq!(table.get(92).unwrap().unwrap().value(), 1163);
                }
                match finish { "commit" => tx.commit().unwrap(), "abort" => tx.abort().unwrap(), _ => drop(tx) }
                backend.report(finish);
            }
        }
        other => panic!("Unknown command: {other}"),
    }
}
'''


@contextmanager
def f02_project(files, *, no_std=False, features=(), panic="abort"):
    cargo = shutil.which("cargo")
    if cargo is None:
        raise RuntimeError("Cargo is required")
    selected = (["experimental-api-5"] if no_std else []) + list(features)
    dependency = {"path": str(rust_library_directory()), "default-features": not no_std, "features": selected}
    # JSON values are also TOML inline-table values, except object separators.
    dep = ', '.join(f'{key} = {json.dumps(value)}' for key, value in dependency.items())
    manifest = ('[package]\nname = "f02_storage_caller"\nversion = "0.0.0"\nedition = "2024"\n'
                '[dependencies]\nvelnora = { ' + dep + ' }\n'
                f'[profile.dev]\npanic = "{panic}"\n')
    with rust_project(manifest, files) as project:
        yield project, cargo


def f02_build(project, cargo, *, args=(), env=None, action="build"):
    result = cargo_build(project / "Cargo.toml", cargo=cargo, target_dir=project / "target",
                         args=args, env=env, action=action)
    if result.process.returncode != 0:
        for message in result.messages:
            if message["reason"] == "compiler-message" and message["message"]["level"] == "error":
                print(message["message"]["rendered"] or message["message"]["message"], file=sys.stderr)
    return result


@contextmanager
def f02_storage_caller(*, no_std=False):
    source = (F02_STORAGE + F02_MAIN).replace("velnora::io::Error", "std::io::Error")
    if no_std:
        source = F02_STORAGE.split("fn rejected(")[0] + r'''
fn main() {
    let db = Database::builder().create_with_backend(Supplied::default()).unwrap();
    contents(&db); put(&db, 37, 804); put(&db, 92, 1163); contents(&db);
    let tx = db.begin_write().unwrap();
    tx.open_table(RECORDS).unwrap().insert(37, 9999).unwrap();
    tx.abort().unwrap(); contents(&db);
}
'''
    with f02_project({"src/main.rs": source}, no_std=no_std) as (project, cargo):
        build = f02_build(project, cargo)
        assert build.process.returncode == 0, build.process
        yield build.executable("f02_storage_caller")


def f02_without_std_sysroot(destination):
    """Use real host core/alloc artifacts with the standard library unavailable.

    An explicit target keeps host build scripts on the real host sysroot. No
    standard-library target is downloaded or assumed present in the image.
    """
    result = run_command(["rustc", "--print", "sysroot"])
    assert result.returncode == 0, result
    sysroot = Path(result.stdout.decode().strip())
    version = run_command(["rustc", "-vV"])
    assert version.returncode == 0, version
    host_lines = [line.removeprefix("host: ") for line in version.stdout.decode().splitlines()
                  if line.startswith("host: ")]
    assert len(host_lines) == 1, version
    target = host_lines[0]
    libraries = destination / "lib" / "rustlib" / target / "lib"
    libraries.mkdir(parents=True)
    for source in (sysroot / "lib" / "rustlib" / target / "lib").iterdir():
        if source.is_file() and not source.name.startswith(("libstd-", "libtest-", "libproc_macro-")):
            (libraries / source.name).symlink_to(source)
    return target


def f02_assert_views(observations, expected):
    """Compare logical contents without imposing table or traversal ordering."""
    assert len(observations) == len(expected)
    for actual, wanted in zip(observations, expected):
        if "result" in wanted:
            assert actual == wanted
        else:
            assert len(actual["tables"]) == len(wanted["tables"])
            assert set(actual["tables"]) == set(wanted["tables"])
            assert len(actual["rows"]) == len(wanted["rows"])
            assert dict(actual["rows"]) == dict(wanted["rows"])
