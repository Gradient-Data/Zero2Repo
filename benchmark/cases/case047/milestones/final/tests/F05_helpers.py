# feature: F05
"""External callers for public table catalog operations."""

from contextlib import contextmanager
from F02_helpers import f02_project, f02_build
from _helpers import run_command


F05_CATALOG = r'''
use velnora::{Database, ReadableDatabase, ReadableTable, ReadableMultimapTable,
    ReadableTableMetadata, TableDefinition, MultimapTableDefinition, TableHandle,
    MultimapTableHandle, TableError, Value, Key, TypeName, WriteTransaction};
use std::collections::BTreeSet;
use std::cmp::Ordering;

macro_rules! ot { ($name:expr) => { TableDefinition::<u64, &'static str>::new($name) }; }
macro_rules! mt { ($name:expr) => { MultimapTableDefinition::<u64, u64>::new($name) }; }
macro_rules! failure {
    ($result:expr, $pattern:pat) => {
        match $result {
            Err($pattern) => (),
            Err(e) => panic!("Unexpected table error: {e:?}"),
            Ok(_) => panic!("Operation unexpectedly succeeded"),
        }
    };
}
fn names(got: impl Iterator<Item=impl AsRef<str>>, expected: &[&str]) {
    let got: Vec<String> = got.map(|n| n.as_ref().to_owned()).collect();
    assert_eq!(got.len(), expected.len());
    assert_eq!(got.into_iter().collect::<BTreeSet<_>>(), expected.iter().map(|s| s.to_string()).collect());
}
fn write_names(tx: &WriteTransaction, ordinary: &[&str], multi: &[&str]) {
    names(tx.list_tables().unwrap().map(|h| h.name().to_owned()), ordinary);
    names(tx.list_multimap_tables().unwrap().map(|h| h.name().to_owned()), multi);
}
fn seed(db: &Database) {
    let tx = db.begin_write().unwrap();
    { let mut t = tx.open_table(ot!("ordinary")).unwrap();
      t.insert(7, "first payload").unwrap(); t.insert(91, "second payload").unwrap(); }
    { let mut t = tx.open_multimap_table(mt!("multi")).unwrap();
      t.insert(13, 21).unwrap(); t.insert(13, 55).unwrap(); t.insert(29, 8).unwrap(); }
    tx.commit().unwrap();
}
fn check_o(tx: &velnora::ReadTransaction, name: &str) {
    let t = tx.open_table(ot!(name)).unwrap();
    assert_eq!(t.len().unwrap(), 2);
    assert_eq!(t.get(7).unwrap().unwrap().value(), "first payload");
    assert_eq!(t.get(91).unwrap().unwrap().value(), "second payload");
}
fn check_m(tx: &velnora::ReadTransaction, name: &str) {
    let t = tx.open_multimap_table(mt!(name)).unwrap();
    assert_eq!(t.len().unwrap(), 3);
    assert_eq!(t.get(13).unwrap().map(|v| v.unwrap().value()).collect::<BTreeSet<_>>(), BTreeSet::from([21,55]));
    assert_eq!(t.get(29).unwrap().map(|v| v.unwrap().value()).collect::<Vec<_>>(), vec![8]);
}
fn creation(path: &str) {
    // Invalid definitions are a public panic, with no promise about its prose.
    for multi in [false, true] {
        let empty = String::new();
        assert!(std::panic::catch_unwind(|| {
            if multi { let _ = mt!(&empty); } else { let _ = ot!(&empty); }
        }).is_err());
    }
    let db = Database::create(path).unwrap();
    let read = db.begin_read().unwrap();
    failure!(read.open_table(ot!("absent")), TableError::TableDoesNotExist(_));
    failure!(read.open_multimap_table(mt!("absent")), TableError::TableDoesNotExist(_));
    drop(read);
    let tx = db.begin_write().unwrap();
    for name in ["ordinary", "other table", "table-\u{6c34}"] {
        let mut t = tx.open_table(ot!(name)).unwrap();
        assert_eq!(t.len().unwrap(), 0); assert!(t.get(7).unwrap().is_none());
        t.insert(7, name).unwrap();
    }
    { let mut t = tx.open_multimap_table(mt!("multi")).unwrap();
      assert_eq!(t.len().unwrap(), 0); assert!(t.get(13).unwrap().next().is_none());
      t.insert(13, 55).unwrap(); }
    // A missing read opening must not have reserved that name.
    assert_eq!(tx.open_table(ot!("absent")).unwrap().len().unwrap(), 0);
    write_names(&tx, &["ordinary", "other table", "table-\u{6c34}", "absent"], &["multi"]);
    tx.commit().unwrap(); drop(db);
    let db = Database::open(path).unwrap(); let tx = db.begin_read().unwrap();
    for name in ["ordinary", "other table", "table-\u{6c34}"] {
        assert_eq!(tx.open_table(ot!(name)).unwrap().get(7).unwrap().unwrap().value(), name);
    }
    assert_eq!(tx.open_table(ot!("absent")).unwrap().len().unwrap(), 0);
    assert_eq!(tx.open_multimap_table(mt!("multi")).unwrap().get(13).unwrap().next().unwrap().unwrap().value(), 55);
    failure!(tx.open_table(ot!("multi")), TableError::TableIsMultimap(_));
    failure!(tx.open_multimap_table(mt!("ordinary")), TableError::TableIsNotMultimap(_));
    failure!(tx.open_table(ot!("still absent")), TableError::TableDoesNotExist(_));
    failure!(tx.open_multimap_table(mt!("still absent")), TableError::TableDoesNotExist(_));
}
macro_rules! conflict_checks {
    ($tx:expr) => {{
        // Kind is checked before either requested identity, in both directions.
        failure!($tx.open_table(TableDefinition::<i32, i32>::new("multi")), TableError::TableIsMultimap(_));
        failure!($tx.open_multimap_table(MultimapTableDefinition::<i32, i32>::new("ordinary")), TableError::TableIsNotMultimap(_));
        failure!($tx.open_table(TableDefinition::<i32, &str>::new("ordinary")), TableError::TableTypeMismatch { .. });
        failure!($tx.open_table(TableDefinition::<u64, &[u8]>::new("ordinary")), TableError::TableTypeMismatch { .. });
        failure!($tx.open_multimap_table(MultimapTableDefinition::<i32, u64>::new("multi")), TableError::TableTypeMismatch { .. });
        failure!($tx.open_multimap_table(MultimapTableDefinition::<u64, i64>::new("multi")), TableError::TableTypeMismatch { .. });
    }};
}
fn identities(path: &str) {
    let db = Database::create(path).unwrap(); seed(&db); drop(db);
    let db = Database::open(path).unwrap();
    let read = db.begin_read().unwrap(); conflict_checks!(read);
    check_o(&read, "ordinary"); check_m(&read, "multi"); drop(read);
    let tx = db.begin_write().unwrap(); conflict_checks!(tx);
    assert_eq!(tx.open_table(ot!("ordinary")).unwrap().get(91).unwrap().unwrap().value(), "second payload");
    assert_eq!(tx.open_multimap_table(mt!("multi")).unwrap().len().unwrap(), 3);
    tx.commit().unwrap();
    let read = db.begin_read().unwrap(); check_o(&read, "ordinary"); check_m(&read, "multi");
}
// Caller-defined reversible values with one identity and alternative widths.
// Width zero denotes variable width; only the caller's declarations use it.
#[derive(Debug)]
struct F05Width<const W: usize>;
impl<const W: usize> Value for F05Width<W> {
    type SelfType<'a> = u64;
    type AsBytes<'a> = Vec<u8>;
    fn fixed_width() -> Option<usize> { if W == 0 { None } else { Some(W) } }
    fn from_bytes<'a>(b: &'a [u8]) -> u64 where Self: 'a {
        let mut out = [0; 8]; out[..b.len()].copy_from_slice(b); u64::from_le_bytes(out)
    }
    fn as_bytes<'a, 'b: 'a>(v: &'a u64) -> Vec<u8> where Self: 'b {
        v.to_le_bytes()[..if W == 0 { 8 } else { W }].to_vec()
    }
    fn type_name() -> TypeName { TypeName::new("acceptance.f05.width") }
}
impl<const W: usize> Key for F05Width<W> {
    fn compare(a: &[u8], b: &[u8]) -> Ordering { Self::from_bytes(a).cmp(&Self::from_bytes(b)) }
}
fn widths(path: &str) {
    let db = Database::create(path).unwrap();
    let tx = db.begin_write().unwrap();
    for name in ["fixed", "variable"] {
        if name == "fixed" {
            tx.open_table(TableDefinition::<F05Width<4>, F05Width<4>>::new(name)).unwrap().insert(17, 231).unwrap();
            tx.open_multimap_table(MultimapTableDefinition::<F05Width<4>, F05Width<4>>::new("mfixed")).unwrap().insert(17, 231).unwrap();
        } else {
            tx.open_table(TableDefinition::<F05Width<0>, F05Width<0>>::new(name)).unwrap().insert(17, 231).unwrap();
            tx.open_multimap_table(MultimapTableDefinition::<F05Width<0>, F05Width<0>>::new("mvariable")).unwrap().insert(17, 231).unwrap();
        }
    }
    tx.commit().unwrap(); drop(db);
    let db = Database::open(path).unwrap();
    macro_rules! changed {
        ($tx:expr, $k:ty, $v:ty, $name:expr, $mname:expr) => {{
            failure!($tx.open_table(TableDefinition::<$k, $v>::new($name)), TableError::TypeDefinitionChanged { .. });
            failure!($tx.open_multimap_table(MultimapTableDefinition::<$k, $v>::new($mname)), TableError::TypeDefinitionChanged { .. });
        }};
    }
    macro_rules! width_checks {
        ($tx:expr) => {{
            changed!($tx, F05Width<8>, F05Width<4>, "fixed", "mfixed");
            changed!($tx, F05Width<4>, F05Width<8>, "fixed", "mfixed");
            changed!($tx, F05Width<0>, F05Width<4>, "fixed", "mfixed");
            changed!($tx, F05Width<4>, F05Width<0>, "fixed", "mfixed");
            changed!($tx, F05Width<4>, F05Width<0>, "variable", "mvariable");
            changed!($tx, F05Width<0>, F05Width<4>, "variable", "mvariable");
            assert_eq!($tx.open_table(TableDefinition::<F05Width<4>, F05Width<4>>::new("fixed")).unwrap().get(17).unwrap().unwrap().value(), 231);
            assert_eq!($tx.open_table(TableDefinition::<F05Width<0>, F05Width<0>>::new("variable")).unwrap().get(17).unwrap().unwrap().value(), 231);
            for name in ["mfixed", "mvariable"] {
                let got = if name == "mfixed" {
                    $tx.open_multimap_table(MultimapTableDefinition::<F05Width<4>, F05Width<4>>::new(name)).unwrap().get(17).unwrap().map(|v| v.unwrap().value()).collect::<Vec<_>>()
                } else {
                    $tx.open_multimap_table(MultimapTableDefinition::<F05Width<0>, F05Width<0>>::new(name)).unwrap().get(17).unwrap().map(|v| v.unwrap().value()).collect::<Vec<_>>()
                };
                assert_eq!(got, vec![231]);
            }
        }};
    }
    let read = db.begin_read().unwrap(); width_checks!(read); drop(read);
    let tx = db.begin_write().unwrap(); width_checks!(tx); tx.commit().unwrap();
}
// The caller fixes these stored representations, so byte accounting does not
// prescribe how any built-in type must be encoded.
#[derive(Debug)]
struct F05RawBytes;
impl Value for F05RawBytes {
    type SelfType<'a> = &'a [u8]; type AsBytes<'a> = &'a [u8];
    fn fixed_width() -> Option<usize> { None }
    fn from_bytes<'a>(b: &'a [u8]) -> &'a [u8] where Self: 'a { b }
    fn as_bytes<'a, 'b: 'a>(v: &'a &'b [u8]) -> &'a [u8] where Self: 'b { v }
    fn type_name() -> TypeName { TypeName::new("acceptance.f05.raw-bytes") }
}
impl Key for F05RawBytes {
    fn compare(a: &[u8], b: &[u8]) -> Ordering { a.cmp(b) }
}
fn inspection(path: &str) {
    let db = Database::create(path).unwrap();
    let bytes: TableDefinition<F05RawBytes, F05RawBytes> = TableDefinition::new("byte records");
    let tx = db.begin_write().unwrap();
    { let mut t = tx.open_table(bytes).unwrap();
      t.insert(&b"ab"[..], &b"payload"[..]).unwrap();
      t.insert(&b"longer-key"[..], &b"\x00\xff\x03"[..]).unwrap(); }
    { let mut t = tx.open_table(TableDefinition::<F05RawBytes, F05RawBytes>::new("ordinary")).unwrap();
      t.insert(&b"solo"[..], &b"another payload"[..]).unwrap(); }
    { let mut t = tx.open_multimap_table(mt!("multi")).unwrap();
      t.insert(13, 21).unwrap(); t.insert(13, 55).unwrap(); t.insert(29, 8).unwrap(); }
    tx.open_table(ot!("empty")).unwrap(); tx.open_multimap_table(mt!("empty multi")).unwrap();
    write_names(&tx, &["ordinary", "byte records", "empty"], &["multi", "empty multi"]);
    tx.commit().unwrap();
    let read = db.begin_read().unwrap();
    let ordinary: Vec<_> = read.list_tables().unwrap().collect();
    let multi: Vec<_> = read.list_multimap_tables().unwrap().collect();
    names(ordinary.iter().map(|h| h.name()), &["ordinary", "byte records", "empty"]);
    names(multi.iter().map(|h| h.name()), &["multi", "empty multi"]);
    for h in ordinary {
        let name = h.name().to_owned(); let table = read.open_untyped_table(h).unwrap();
        let (count, stored) = match name.as_str() {
            "ordinary" => (1, b"solo".len() + b"another payload".len()),
            "byte records" => (2, b"ab".len()+b"payload".len()+b"longer-key".len()+3),
            "empty" => (0, 0), _ => panic!("Unexpected listed table"),
        };
        assert_eq!(table.len().unwrap(), count); assert_eq!(table.stats().unwrap().stored_bytes(), stored as u64);
    }
    for h in multi {
        let populated = h.name() == "multi"; let table = read.open_untyped_multimap_table(h).unwrap();
        assert_eq!(table.len().unwrap(), if populated { 3 } else { 0 });
        let usage = table.stats().unwrap().stored_bytes();
        if populated { assert!(usage > 0); } else { assert_eq!(usage, 0); }
    }
    drop(read);
    // Storage usage is observed for an actual added association, without
    // prescribing multimap layout or a metadata overhead.
    let read = db.begin_read().unwrap();
    let before = read.open_untyped_multimap_table(mt!("multi")).unwrap().stats().unwrap().stored_bytes();
    drop(read);
    let tx = db.begin_write().unwrap(); tx.open_multimap_table(mt!("multi")).unwrap().insert(13, 1001).unwrap(); tx.commit().unwrap();
    let read = db.begin_read().unwrap(); let table = read.open_untyped_multimap_table(mt!("multi")).unwrap();
    assert_eq!(table.len().unwrap(), 4); assert!(table.stats().unwrap().stored_bytes() > before);
}
fn renaming(path: &str) {
    let db = Database::create(path).unwrap(); seed(&db);
    let mut tx = db.begin_write().unwrap();
    tx.open_table(ot!("occupied")).unwrap().insert(2, "untouched").unwrap();
    tx.open_multimap_table(mt!("occupied multi")).unwrap().insert(3, 477).unwrap();
    tx.rename_table(ot!("ordinary"), ot!("ordinary")).unwrap();
    tx.rename_multimap_table(mt!("multi"), mt!("multi")).unwrap();
    for dest in ["free", "occupied", "multi", "missing"] {
        failure!(tx.rename_table(ot!("missing"), ot!(dest)), TableError::TableDoesNotExist(_));
    }
    for dest in ["free", "occupied multi", "ordinary", "missing"] {
        failure!(tx.rename_multimap_table(mt!("missing"), mt!(dest)), TableError::TableDoesNotExist(_));
    }
    for dest in ["free", "occupied", "ordinary", "multi"] {
        failure!(tx.rename_table(ot!("multi"), ot!(dest)), TableError::TableIsMultimap(_));
    }
    for dest in ["free", "occupied multi", "multi", "ordinary"] {
        failure!(tx.rename_multimap_table(mt!("ordinary"), mt!(dest)), TableError::TableIsNotMultimap(_));
    }
    failure!(tx.rename_table(ot!("ordinary"), ot!("occupied")), TableError::TableExists(_));
    failure!(tx.rename_table(ot!("ordinary"), ot!("multi")), TableError::TableIsMultimap(_));
    failure!(tx.rename_multimap_table(mt!("multi"), mt!("occupied multi")), TableError::TableExists(_));
    failure!(tx.rename_multimap_table(mt!("multi"), mt!("ordinary")), TableError::TableIsNotMultimap(_));
    tx.rename_table(ot!("ordinary"), ot!("renamed ordinary")).unwrap();
    tx.rename_multimap_table(mt!("multi"), mt!("renamed multi")).unwrap();
    write_names(&tx, &["renamed ordinary", "occupied"], &["renamed multi", "occupied multi"]);
    tx.commit().unwrap(); drop(db);
    let db = Database::open(path).unwrap(); let read = db.begin_read().unwrap();
    check_o(&read, "renamed ordinary"); check_m(&read, "renamed multi");
    failure!(read.open_table(ot!("ordinary")), TableError::TableDoesNotExist(_));
    failure!(read.open_multimap_table(mt!("multi")), TableError::TableDoesNotExist(_));
    failure!(read.open_table(TableDefinition::<u64, u64>::new("renamed ordinary")), TableError::TableTypeMismatch { .. });
    failure!(read.open_multimap_table(MultimapTableDefinition::<i64, u64>::new("renamed multi")), TableError::TableTypeMismatch { .. });
    assert_eq!(read.open_table(ot!("occupied")).unwrap().get(2).unwrap().unwrap().value(), "untouched");
    assert_eq!(read.open_multimap_table(mt!("occupied multi")).unwrap().get(3).unwrap().next().unwrap().unwrap().value(), 477);
}
fn deletion(path: &str) {
    let db = Database::create(path).unwrap(); seed(&db);
    let mut tx = db.begin_write().unwrap();
    tx.open_table(ot!("survivor")).unwrap().insert(3, "kept").unwrap();
    // No live writable handles: the kind error itself must be reached.
    failure!(tx.delete_table(ot!("multi")), TableError::TableIsMultimap(_));
    failure!(tx.delete_multimap_table(mt!("ordinary")), TableError::TableIsNotMultimap(_));
    tx.commit().unwrap();
    let read = db.begin_read().unwrap(); check_o(&read, "ordinary"); check_m(&read, "multi"); drop(read);
    let mut tx = db.begin_write().unwrap();
    assert!(tx.delete_table(ot!("ordinary")).unwrap());
    assert!(tx.delete_multimap_table(mt!("multi")).unwrap());
    assert!(!tx.delete_table(ot!("ordinary")).unwrap());
    assert!(!tx.delete_multimap_table(mt!("multi")).unwrap());
    assert!(!tx.delete_table(ot!("never existed")).unwrap());
    assert!(!tx.delete_multimap_table(mt!("never existed")).unwrap());
    write_names(&tx, &["survivor"], &[]); tx.commit().unwrap();
    let read = db.begin_read().unwrap();
    failure!(read.open_table(ot!("ordinary")), TableError::TableDoesNotExist(_));
    failure!(read.open_multimap_table(mt!("multi")), TableError::TableDoesNotExist(_)); drop(read);
    let mut tx = db.begin_write().unwrap();
    assert_eq!(tx.open_table(ot!("ordinary")).unwrap().len().unwrap(), 0);
    assert_eq!(tx.open_multimap_table(mt!("multi")).unwrap().len().unwrap(), 0);
    // The shared names are also free for a new kind and new type declaration.
    assert!(tx.delete_table(ot!("ordinary")).unwrap());
    assert!(tx.delete_multimap_table(mt!("multi")).unwrap());
    tx.open_multimap_table(mt!("ordinary")).unwrap().insert(5, 811).unwrap();
    tx.open_table(ot!("multi")).unwrap().insert(9, "new contents").unwrap();
    tx.commit().unwrap(); drop(db);
    let db = Database::open(path).unwrap(); let read = db.begin_read().unwrap();
    assert_eq!(read.open_table(ot!("survivor")).unwrap().get(3).unwrap().unwrap().value(), "kept");
    let t = read.open_multimap_table(mt!("ordinary")).unwrap(); assert_eq!(t.len().unwrap(), 1);
    assert_eq!(t.get(5).unwrap().next().unwrap().unwrap().value(), 811);
    let t = read.open_table(ot!("multi")).unwrap(); assert_eq!(t.len().unwrap(), 1);
    assert_eq!(t.get(9).unwrap().unwrap().value(), "new contents");
}
fn live_handles(path: &str) {
    let db = Database::create(path).unwrap(); seed(&db);
    let mut tx = db.begin_write().unwrap();
    {
        let mut t = tx.open_table(ot!("ordinary")).unwrap();
        t.insert(91, "live edit").unwrap();
        failure!(tx.open_table(ot!("ordinary")), TableError::TableAlreadyOpen(..));
        failure!(tx.open_table(TableDefinition::<i32, i32>::new("ordinary")), TableError::TableAlreadyOpen(..));
        failure!(tx.open_multimap_table(mt!("ordinary")), TableError::TableAlreadyOpen(..));
        failure!(tx.rename_table(ot!("ordinary"), ot!("ordinary")), TableError::TableAlreadyOpen(..));
        failure!(tx.rename_table(ot!("ordinary"), ot!("moved")), TableError::TableAlreadyOpen(..));
        failure!(tx.rename_multimap_table(mt!("ordinary"), mt!("moved")), TableError::TableAlreadyOpen(..));
        failure!(tx.delete_table(ot!("ordinary")), TableError::TableAlreadyOpen(..));
        failure!(tx.delete_multimap_table(mt!("ordinary")), TableError::TableAlreadyOpen(..));
        assert_eq!(t.get(91).unwrap().unwrap().value(), "live edit");
    }
    assert_eq!(tx.open_table(ot!("ordinary")).unwrap().get(91).unwrap().unwrap().value(), "live edit");
    tx.rename_table(ot!("ordinary"), ot!("ordinary")).unwrap();
    tx.rename_table(ot!("ordinary"), ot!("moved")).unwrap();
    assert_eq!(tx.open_table(ot!("moved")).unwrap().get(91).unwrap().unwrap().value(), "live edit");
    assert!(tx.delete_table(ot!("moved")).unwrap());
    {
        let mut t = tx.open_multimap_table(mt!("multi")).unwrap(); t.insert(13, 89).unwrap();
        failure!(tx.open_multimap_table(mt!("multi")), TableError::TableAlreadyOpen(..));
        failure!(tx.open_multimap_table(MultimapTableDefinition::<i32, i32>::new("multi")), TableError::TableAlreadyOpen(..));
        failure!(tx.open_table(ot!("multi")), TableError::TableAlreadyOpen(..));
        failure!(tx.rename_multimap_table(mt!("multi"), mt!("multi")), TableError::TableAlreadyOpen(..));
        failure!(tx.rename_multimap_table(mt!("multi"), mt!("moved")), TableError::TableAlreadyOpen(..));
        failure!(tx.rename_table(ot!("multi"), ot!("moved")), TableError::TableAlreadyOpen(..));
        failure!(tx.delete_multimap_table(mt!("multi")), TableError::TableAlreadyOpen(..));
        failure!(tx.delete_table(ot!("multi")), TableError::TableAlreadyOpen(..));
        assert_eq!(t.len().unwrap(), 4);
    }
    assert_eq!(tx.open_multimap_table(mt!("multi")).unwrap().get(13).unwrap().map(|v| v.unwrap().value()).collect::<BTreeSet<_>>(), BTreeSet::from([21,55,89]));
    tx.rename_multimap_table(mt!("multi"), mt!("multi")).unwrap();
    tx.rename_multimap_table(mt!("multi"), mt!("moved")).unwrap();
    assert_eq!(tx.open_multimap_table(mt!("moved")).unwrap().len().unwrap(), 4);
    assert!(tx.delete_multimap_table(mt!("moved")).unwrap());
    write_names(&tx, &[], &[]); tx.commit().unwrap();
    let read = db.begin_read().unwrap();
    failure!(read.open_table(ot!("moved")), TableError::TableDoesNotExist(_));
    failure!(read.open_multimap_table(mt!("moved")), TableError::TableDoesNotExist(_));
}
fn main() {
    let args: Vec<_> = std::env::args().collect();
    match args[1].as_str() {
        "creation" => creation(&args[2]), "identities" => identities(&args[2]),
        "widths" => widths(&args[2]), "inspection" => inspection(&args[2]),
        "renaming" => renaming(&args[2]), "deletion" => deletion(&args[2]),
        "live" => live_handles(&args[2]), _ => panic!("Unknown catalog operation"),
    }
    println!("F05 caller completed");
}
'''


@contextmanager
def f05_caller():
    with f02_project({"src/main.rs": F05_CATALOG}, panic="unwind") as (project, cargo):
        build = f02_build(project, cargo)
        assert build.process.returncode == 0, (
            build.process.stderr.decode() + "\n" + "\n".join(
                m["message"]["rendered"] or m["message"]["message"]
                for m in build.messages if m["reason"] == "compiler-message"))
        yield build.executable("f02_storage_caller")


def f05_run(caller, operation, path):
    result = run_command([caller, operation, path], timeout=120)
    assert result.returncode == 0, result
    # This marker belongs to the external caller: an early product exit cannot
    # substitute for reaching all native assertions. Other log lines are free.
    assert b"F05 caller completed" in result.stdout.splitlines(), result
