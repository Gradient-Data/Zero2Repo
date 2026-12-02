# feature: F07
"""External Rust callers for snapshot and retained-result observations."""

from contextlib import contextmanager
from F02_helpers import f02_project, f02_build
from _helpers import run_command


F07_CALLER = r'''
use velnora::{Database, ReadableDatabase, ReadableTable, ReadableMultimapTable,
    ReadTransaction, TableDefinition, MultimapTableDefinition, TableHandle,
    MultimapTableHandle, TableError, TransactionError, StorageError};
use std::collections::{BTreeMap, BTreeSet};
use std::sync::mpsc;
use std::thread;
use std::time::Duration;

const DATA: TableDefinition<u64, &str> = TableDefinition::new("records");
const OTHER: TableDefinition<u64, &str> = TableDefinition::new("other");
const MULTI: MultimapTableDefinition<u64, u64> = MultimapTableDefinition::new("associations");
fn seed(db: &Database) {
    let w = db.begin_write().unwrap();
    { let mut t = w.open_table(DATA).unwrap();
      t.insert(4, "first version").unwrap(); t.insert(19, "stable value").unwrap(); }
    { let mut t = w.open_multimap_table(MULTI).unwrap();
      t.insert(4, 31).unwrap(); t.insert(4, 73).unwrap(); t.insert(19, 211).unwrap(); }
    w.commit().unwrap();
}
fn rows(r: &ReadTransaction) -> BTreeMap<u64, String> {
    r.open_table(DATA).unwrap().iter().unwrap().map(|row| {
        let (k,v) = row.unwrap(); (k.value(), v.value().to_owned())
    }).collect()
}
fn expected_rows(changed: bool) -> BTreeMap<u64, String> {
    if changed { BTreeMap::from([(4, "second version".into()), (27, "added value".into())]) }
    else { BTreeMap::from([(4, "first version".into()), (19, "stable value".into())]) }
}
fn catalog(r: &ReadTransaction, ordinary: &[&str], multi: &[&str]) {
    let names: Vec<_> = r.list_tables().unwrap().map(|h| h.name().to_owned()).collect();
    assert_eq!(names.len(), ordinary.len());
    assert_eq!(names.into_iter().collect::<BTreeSet<_>>(), ordinary.iter().map(|s| s.to_string()).collect());
    let names: Vec<_> = r.list_multimap_tables().unwrap().map(|h| h.name().to_owned()).collect();
    assert_eq!(names.len(), multi.len());
    assert_eq!(names.into_iter().collect::<BTreeSet<_>>(), multi.iter().map(|s| s.to_string()).collect());
}
fn snapshot(r: &ReadTransaction, changed: bool) {
    catalog(r, if changed { &["records", "other"] } else { &["records"] }, &["associations"]);
    assert_eq!(rows(r), expected_rows(changed));
    let got: BTreeMap<_, Vec<_>> = r.open_multimap_table(MULTI).unwrap().iter().unwrap().map(|row| {
        let (k, values) = row.unwrap();
        (k.value(), values.map(|v| v.unwrap().value()).collect())
    }).collect();
    assert_eq!(got, if changed { BTreeMap::from([(4, vec![73, 89]), (19, vec![211])]) }
        else { BTreeMap::from([(4, vec![31, 73]), (19, vec![211])]) });
    if changed {
        assert_eq!(r.open_table(OTHER).unwrap().get(62).unwrap().unwrap().value(), "new table");
    }
}
fn edit(w: &velnora::WriteTransaction) {
    { let mut t = w.open_table(DATA).unwrap();
      t.insert(4, "second version").unwrap(); t.remove(19).unwrap(); t.insert(27, "added value").unwrap(); }
    w.open_table(OTHER).unwrap().insert(62, "new table").unwrap();
    { let mut t = w.open_multimap_table(MULTI).unwrap();
      t.remove(4, 31).unwrap(); t.insert(4, 89).unwrap(); }
}
fn snapshots(path: &str) {
    let db = Database::create(path).unwrap(); seed(&db);
    let before = db.begin_read().unwrap(); snapshot(&before, false);
    let w = db.begin_write().unwrap(); edit(&w);
    snapshot(&before, false);
    let during = db.begin_read().unwrap(); snapshot(&during, false);
    w.commit().unwrap();
    let after = db.begin_read().unwrap(); snapshot(&after, true);
    snapshot(&before, false); snapshot(&during, false);
    let mut w = db.begin_write().unwrap();
    assert!(w.delete_table(DATA).unwrap()); assert!(w.delete_table(OTHER).unwrap());
    assert!(w.delete_multimap_table(MULTI).unwrap()); w.commit().unwrap();
    let empty = db.begin_read().unwrap(); catalog(&empty, &[], &[]);
    match empty.open_table(DATA) {
        Err(TableError::TableDoesNotExist(_)) => (), _ => panic!("Deleted table was not reported missing"),
    }
    snapshot(&before, false); snapshot(&during, false); snapshot(&after, true);
}
fn coexist(path: &str) {
    let db = Database::create(path).unwrap(); seed(&db);
    let first = db.begin_read().unwrap(); let second = db.begin_read().unwrap();
    thread::scope(|s| {
        let (send, recv) = mpsc::channel(); let db = &db;
        s.spawn(move || { let w = db.begin_write().unwrap(); edit(&w); w.commit().unwrap(); send.send(()).unwrap(); });
        // Deadline bounds a deadlock; it is not a throughput requirement.
        recv.recv_timeout(Duration::from_secs(30)).expect("Writer blocked by idle readers");
        snapshot(&first, false); snapshot(&second, false);
    });
    snapshot(&db.begin_read().unwrap(), true);
    let w = db.begin_write().unwrap();
    w.open_table(DATA).unwrap().insert(4, "uncommitted").unwrap();
    thread::scope(|s| {
        let (send, recv) = mpsc::channel(); let db = &db;
        s.spawn(move || {
            let a = db.begin_read().unwrap(); let b = db.begin_read().unwrap();
            snapshot(&a, true); snapshot(&b, true); send.send(()).unwrap();
        });
        recv.recv_timeout(Duration::from_secs(30)).expect("Reader blocked by idle writer");
    });
    w.abort().unwrap(); snapshot(&db.begin_read().unwrap(), true);
}
fn threaded(path: &str) {
    let db = Database::create(path).unwrap(); seed(&db);
    thread::scope(|s| {
        let (ready, received) = mpsc::channel();
        let mut release = Vec::new();
        let mut readers = Vec::new();
        for _ in 0..3 {
            let (send, recv) = mpsc::channel(); release.push(send);
            let ready = ready.clone(); let db = &db;
            readers.push(s.spawn(move || {
                let r = db.begin_read().unwrap(); snapshot(&r, false); ready.send(()).unwrap();
                recv.recv_timeout(Duration::from_secs(30)).unwrap(); snapshot(&r, false);
                let fresh = db.begin_read().unwrap();
                catalog(&fresh, &["records", "other"], &["associations"]);
                assert_eq!(fresh.open_table(DATA).unwrap().get(4).unwrap().unwrap().value(), "thread edit");
            }));
        }
        for _ in 0..3 { received.recv_timeout(Duration::from_secs(30)).unwrap(); }
        let w = db.begin_write().unwrap();
        { let mut a = w.open_table(DATA).unwrap(); let mut b = w.open_table(OTHER).unwrap();
          thread::scope(|s| {
              s.spawn(move || { a.insert(4, "thread edit").unwrap(); a.remove(19).unwrap(); a.insert(81, "thread addition").unwrap(); });
              s.spawn(move || { b.insert(7, "separate table").unwrap(); b.insert(39, "another row").unwrap(); });
          }); }
        // Nothing from the pending writer is visible through an independent read.
        snapshot(&db.begin_read().unwrap(), false);
        w.commit().unwrap();
        for send in release { send.send(()).unwrap(); }
        for reader in readers { reader.join().unwrap(); }
    });
    let r = db.begin_read().unwrap();
    assert_eq!(rows(&r), BTreeMap::from([(4, "thread edit".into()), (81, "thread addition".into())]));
    let other: BTreeMap<_, _> = r.open_table(OTHER).unwrap().iter().unwrap().map(|x| {
        let (k,v) = x.unwrap(); (k.value(), v.value().to_owned())
    }).collect();
    assert_eq!(other, BTreeMap::from([(7, "separate table".into()), (39, "another row".into())]));
}
fn retained(path: &str) {
    let db = Database::create(path).unwrap(); seed(&db);
    let keeper = db.begin_read().unwrap();
    let kept_table = keeper.open_table(DATA).unwrap();
    let kept_multi = keeper.open_multimap_table(MULTI).unwrap(); drop(keeper);
    // Give each independent result its own originating transaction so that
    // another retained result cannot keep its parent alive accidentally.
    let value = { let r = db.begin_read().unwrap(); let t = r.open_table(DATA).unwrap();
        t.get_owned(4).unwrap().unwrap() };
    let range = { let r = db.begin_read().unwrap(); let t = r.open_table(DATA).unwrap();
        t.range_owned(4..28).unwrap() };
    let (key, item) = { let r = db.begin_read().unwrap(); let t = r.open_table(DATA).unwrap();
        let mut range = t.range_owned(19..28).unwrap(); range.next().unwrap().unwrap() };
    let values = { let r = db.begin_read().unwrap(); let t = r.open_multimap_table(MULTI).unwrap();
        t.get_owned(4).unwrap() };
    let mrange = { let r = db.begin_read().unwrap(); let t = r.open_multimap_table(MULTI).unwrap();
        t.range_owned(4..28).unwrap() };
    let (mkey, mvalue) = { let r = db.begin_read().unwrap(); let t = r.open_multimap_table(MULTI).unwrap();
        let mut range = t.range_owned(4..19).unwrap();
        let (k,mut values) = range.next().unwrap().unwrap();
        (k, values.next().unwrap().unwrap()) };
    let w = db.begin_write().unwrap(); edit(&w); w.commit().unwrap();
    snapshot(&db.begin_read().unwrap(), true);
    assert_eq!(kept_table.get(4).unwrap().unwrap().value(), "first version");
    assert_eq!(kept_multi.get(4).unwrap().map(|v| v.unwrap().value()).collect::<Vec<_>>(), vec![31,73]);
    assert_eq!(value.value(), "first version");
    assert_eq!((key.value(), item.value()), (19, "stable value"));
    assert_eq!(range.map(|x| { let (k,v) = x.unwrap(); (k.value(), v.value().to_owned()) }).collect::<BTreeMap<_,_>>(), expected_rows(false));
    assert_eq!(values.map(|v| v.unwrap().value()).collect::<Vec<_>>(), vec![31,73]);
    assert_eq!((mkey.value(), mvalue.value()), (4,31));
    let got: BTreeMap<_, Vec<_>> = mrange.map(|x| {
        let (k,v) = x.unwrap(); (k.value(), v.map(|v| v.unwrap().value()).collect())
    }).collect();
    assert_eq!(got, BTreeMap::from([(4,vec![31,73]), (19,vec![211])]));
}
fn refused(r: ReadTransaction) -> impl FnOnce() {
    let retained = match r.close() {
        Err(TransactionError::ReadTransactionStillInUse(r)) => r,
        other => panic!("Expected retained-result close refusal: {other:?}"),
    };
    move || retained.close().unwrap()
}
fn close_retained(path: &str) {
    let db = Database::create(path).unwrap(); seed(&db);
    db.begin_read().unwrap().close().unwrap();
    // Each iteration keeps only the named result; siblings cannot mask a missing retention.
    for kind in 0..5 {
        let r = db.begin_read().unwrap(); let t = r.open_table(DATA).unwrap();
        match kind {
            0 => { assert_eq!(t.get(4).unwrap().unwrap().value(), "first version"); let r = refused(r); drop(t); r(); }
            1 => { let v = t.get_owned(4).unwrap().unwrap(); drop(t); let r = refused(r); assert_eq!(v.value(), "first version"); drop(v); r(); }
            2 => { let range = t.range_owned(4..28).unwrap(); drop(t); let r = refused(r); drop(range); r(); }
            3 | 4 => {
                let mut range = t.range_owned(4..28).unwrap(); let (k,v) = range.next().unwrap().unwrap();
                drop(range); drop(t);
                if kind == 3 { drop(v); let r = refused(r); assert_eq!(k.value(), 4); drop(k); r(); }
                else { drop(k); let r = refused(r); assert_eq!(v.value(), "first version"); drop(v); r(); }
            }
            _ => unreachable!(),
        }
    }
    for kind in 0..6 {
        let r = db.begin_read().unwrap(); let t = r.open_multimap_table(MULTI).unwrap();
        match kind {
            0 => { let r = refused(r); drop(t); r(); }
            1 => { let v = t.get_owned(4).unwrap(); drop(t); let r = refused(r); drop(v); r(); }
            2 => { let range = t.range_owned(4..28).unwrap(); drop(t); let r = refused(r); drop(range); r(); }
            3..=5 => {
                let mut range = t.range_owned(4..28).unwrap(); let (k,mut v) = range.next().unwrap().unwrap(); drop(range); drop(t);
                if kind == 3 { drop(v); let r = refused(r); assert_eq!(k.value(), 4); drop(k); r(); }
                else if kind == 4 { drop(k); let r = refused(r); assert_eq!(v.next().unwrap().unwrap().value(), 31); drop(v); r(); }
                else { let value = v.next().unwrap().unwrap(); drop(k); drop(v); let r = refused(r); assert_eq!(value.value(),31); drop(value); r(); }
            }
            _ => unreachable!(),
        }
    }
}
fn closed(r: &ReadTransaction) {
    let listing = r.list_tables().map(|it| it.map(|h| h.name().to_owned()).collect::<Vec<_>>());
    assert!(matches!(listing, Err(StorageError::DatabaseClosed)), "Unexpected closed listing: {listing:?}");
    let listing = r.list_multimap_tables().map(|it| it.map(|h| h.name().to_owned()).collect::<Vec<_>>());
    assert!(matches!(listing, Err(StorageError::DatabaseClosed)), "Unexpected closed listing: {listing:?}");
    match r.open_table(DATA) {
        Err(TableError::Storage(StorageError::DatabaseClosed)) => (),
        Ok(_) => panic!("Closed database allowed a table read"),
        Err(error) => panic!("Unexpected table error: {error:?}"),
    }
    match r.open_multimap_table(MULTI) {
        Err(TableError::Storage(StorageError::DatabaseClosed)) => (),
        Err(e) => panic!("Unexpected multimap error: {e:?}"),
        Ok(_) => panic!("Closed database allowed a multimap read"),
    }
}
fn database_close(path: &str) {
    for finish in ["direct", "commit", "abort", "drop"] {
        let file = format!("{path}-{finish}");
        // Cached-page reads in the original bypass the closed-storage check.
        // Exercise the documented close boundary without that cache-hit defect.
        let db = Database::builder().set_cache_size(0).create(&file).unwrap(); seed(&db);
        let r = db.begin_read().unwrap(); snapshot(&r, false);
        if finish == "direct" { drop(db); }
        else {
            let w = db.begin_write().unwrap(); edit(&w); drop(db);
            snapshot(&r, false);
            match finish { "commit" => w.commit().unwrap(), "abort" => w.abort().unwrap(), "drop" => drop(w), _ => unreachable!() }
        }
        closed(&r);
    }
}
fn main() {
    let args: Vec<_> = std::env::args().collect();
    match args[1].as_str() {
        "snapshots" => snapshots(&args[2]), "coexist" => coexist(&args[2]),
        "threaded" => threaded(&args[2]), "retained" => retained(&args[2]),
        "close_retained" => close_retained(&args[2]), "database_close" => database_close(&args[2]),
        _ => panic!("Unknown snapshot operation"),
    }
    println!("F07 caller completed");
}
'''


@contextmanager
def f07_caller():
    with f02_project({"src/main.rs": F07_CALLER}, panic="unwind") as (project, cargo):
        build = f02_build(project, cargo)
        diagnostics = "\n".join(
            m["message"]["rendered"] or m["message"]["message"]
            for m in build.messages if m["reason"] == "compiler-message"
        )
        assert build.process.returncode == 0, build.process.stderr.decode() + diagnostics
        yield build.executable("f02_storage_caller")


def f07_run(caller, operation, path):
    result = run_command([caller, operation, path], timeout=120)
    assert result.returncode == 0, result
    assert b"F07 caller completed" in result.stdout.splitlines(), result
