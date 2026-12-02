# feature: F09
"""Single-value record operations through the public Rust API."""

import pytest
from F02_helpers import f02_project, f02_build
from _helpers import run_command


SOURCE = r'''
use velnora::{Database, Entry, MutInPlaceValue, ReadableDatabase, ReadableTable,
    ReadableTableMetadata, StorageError, TableDefinition, TypeName, Value};
const NUM: TableDefinition<u64, u64> = TableDefinition::new("numbers");
const STR: TableDefinition<u64, &str> = TableDefinition::new("strings");
const BYTES: TableDefinition<u64, &[u8]> = TableDefinition::new("bytes");
const CUSTOM: TableDefinition<u64, Custom> = TableDefinition::new("custom");
#[derive(Debug)] struct Custom;
impl Value for Custom {
    type SelfType<'a> = &'a [u8]; type AsBytes<'a> = &'a [u8];
    fn fixed_width() -> Option<usize> { None }
    fn from_bytes<'a>(b: &'a [u8]) -> &'a [u8] where Self: 'a { b }
    fn as_bytes<'a, 'b: 'a>(v: &'a &'b [u8]) -> &'a [u8] where Self: 'b { v }
    fn type_name() -> TypeName { TypeName::new("acceptance.f09.custom") }
}
impl MutInPlaceValue for Custom {
    type BaseRefType = [u8];
    fn initialize(_: &mut [u8]) {}
    fn from_bytes_mut(b: &mut [u8]) -> &mut [u8] { b }
}
fn records(db: &Database) {
 let tx=db.begin_write().unwrap(); { let mut t=tx.open_table(NUM).unwrap();
 assert!(t.is_empty().unwrap()); assert_eq!(t.len().unwrap(),0);
 assert!(t.get(4).unwrap().is_none()); assert!(t.remove(4).unwrap().is_none());
 assert!(t.insert(4, 31).unwrap().is_none()); assert!(t.insert(8, 52).unwrap().is_none());
 assert_eq!(t.insert(4, 77).unwrap().unwrap().value(),31);
 assert_eq!(t.get(4).unwrap().unwrap().value(),77); assert_eq!(t.get(8).unwrap().unwrap().value(),52);
 assert_eq!(t.len().unwrap(),2); assert!(!t.is_empty().unwrap());
 assert!(t.remove(9).unwrap().is_none()); assert_eq!(t.len().unwrap(),2);
 assert_eq!(t.remove(4).unwrap().unwrap().value(),77); assert!(t.get(4).unwrap().is_none());
 assert_eq!(t.len().unwrap(),1); assert_eq!(t.remove(8).unwrap().unwrap().value(),52);
 assert_eq!(t.len().unwrap(),0); assert!(t.is_empty().unwrap()); } tx.commit().unwrap();
}
fn writable(db: &Database) {
 let tx=db.begin_write().unwrap(); { let mut t=tx.open_table(STR).unwrap();
 assert!(t.get_mut(3).unwrap().is_none()); t.insert(3,"stone").unwrap();
 for (old,new) in [("stone","plant"),("plant","longer replacement"),("longer replacement","x")] {
 { let mut v=t.get_mut(3).unwrap().unwrap(); assert_eq!(v.value(),old); v.insert(new).unwrap(); assert_eq!(v.value(),new); }
 assert_eq!(t.get(3).unwrap().unwrap().value(),new); }
 } tx.commit().unwrap(); let r=db.begin_read().unwrap(); assert_eq!(r.open_table(STR).unwrap().get(3).unwrap().unwrap().value(),"x");
}
fn initialize(db: &Database) {
 let tx=db.begin_write().unwrap(); { let mut t=tx.open_table(NUM).unwrap();
 let e=t.entry(11).unwrap(); assert_eq!(*e.key(),11); assert!(matches!(e,Entry::Vacant(_)));
 assert_eq!(t.entry(11).unwrap().or_insert(25).unwrap().value(),25);
 let e=t.entry(11).unwrap(); assert_eq!(*e.key(),11); assert!(matches!(e,Entry::Occupied(_)));
 assert_eq!(t.entry(11).unwrap().or_insert(99).unwrap().value(),25);
 let mut calls=0; assert_eq!(t.entry(12).unwrap().or_insert_with(|| {calls+=1; 36}).unwrap().value(),36);
 assert_eq!(t.entry(12).unwrap().or_insert_with(|| {calls+=1; 88}).unwrap().value(),36); assert_eq!(calls,1);
 let mut keyed=0; assert_eq!(t.entry(13).unwrap().or_insert_with_key(|k| {keyed+=1; *k+40}).unwrap().value(),53);
 assert_eq!(t.entry(13).unwrap().or_insert_with_key(|_| {keyed+=1; 88}).unwrap().value(),53); assert_eq!(keyed,1);
 assert_eq!(t.get(11).unwrap().unwrap().value(),25); assert_eq!(t.get(12).unwrap().unwrap().value(),36); assert_eq!(t.get(13).unwrap().unwrap().value(),53);
 } tx.commit().unwrap();
}
fn modify(db: &Database) {
 let tx=db.begin_write().unwrap(); { let mut t=tx.open_table(NUM).unwrap();
 t.insert(1,10).unwrap(); t.insert(2,20).unwrap(); t.insert(3,30).unwrap();
 let mut calls=0; let e=t.entry(9).unwrap().and_modify(|_| {calls+=1; Ok(())}).unwrap(); assert!(matches!(e,Entry::Vacant(_))); assert_eq!(calls,0); assert!(t.get(9).unwrap().is_none());
 t.entry(1).unwrap().and_modify(|v| {calls+=1; v.insert(v.value()+5)}).unwrap(); assert_eq!(calls,1);
 match t.entry(1).unwrap() { Entry::Occupied(mut e) => { assert_eq!(e.get().unwrap().value(),15); assert_eq!(e.insert(42).unwrap().value(),15); }, _=>panic!("vacant") }
 assert_eq!(t.get(1).unwrap().unwrap().value(),42);
 match t.entry(2).unwrap() { Entry::Occupied(e)=>assert_eq!(e.remove().unwrap().value(),20), _=>panic!("vacant") }; assert!(t.get(2).unwrap().is_none());
 match t.entry(3).unwrap() { Entry::Occupied(e)=>{let (k,v)=e.remove_entry().unwrap(); assert_eq!((k,v.value()),(3,30));}, _=>panic!("vacant") }; assert!(t.get(3).unwrap().is_none());
 let err=t.entry(1).unwrap().and_modify(|_| Err(StorageError::ValueTooLarge(123))).err().expect("callback error");
 assert!(matches!(err,StorageError::ValueTooLarge(123))); assert_eq!(t.get(1).unwrap().unwrap().value(),42);
 } tx.commit().unwrap();
}
fn reserve(db: &Database) {
 let tx=db.begin_write().unwrap(); { let mut t=tx.open_table(BYTES).unwrap();
 for data in [&b""[..], &b"first"[..], &b""[..], &b"replacement bytes"[..]] { { let mut v=t.insert_reserve(1,data.len().try_into().unwrap()).unwrap(); assert_eq!(v.as_mut().len(),data.len()); v.as_mut().copy_from_slice(data); } assert_eq!(t.get(1).unwrap().unwrap().value(),data); }
 } { let mut t=tx.open_table(CUSTOM).unwrap();
 for data in [&b""[..], &b"custom"[..], &b""[..], &b"new custom content"[..]] { { let mut v=t.insert_reserve(2,data.len().try_into().unwrap()).unwrap(); assert_eq!(v.as_mut().len(),data.len()); v.as_mut().copy_from_slice(data); } assert_eq!(t.get(2).unwrap().unwrap().value(),data); }
 } tx.commit().unwrap(); let r=db.begin_read().unwrap();
 assert_eq!(r.open_table(BYTES).unwrap().get(1).unwrap().unwrap().value(),b"replacement bytes");
 assert_eq!(r.open_table(CUSTOM).unwrap().get(2).unwrap().unwrap().value(),b"new custom content");
}
fn main() { let a: Vec<_>=std::env::args().collect(); let db=Database::create(&a[2]).unwrap(); match a[1].as_str() { "records"=>records(&db), "writable"=>writable(&db), "initialize"=>initialize(&db), "modify"=>modify(&db), "reserve"=>reserve(&db), _=>panic!("unknown scenario") } }
'''


# Completion belongs to the external caller, after all product assertions.
SOURCE = SOURCE.replace("fn main()", "fn checked_main()", 1) + '\nfn main() { checked_main(); println!("F09 caller completed"); }\n'

@pytest.fixture(scope="module")
def caller():
    with f02_project({"src/main.rs": SOURCE}) as (project, cargo):
        build = f02_build(project, cargo)
        assert build.process.returncode == 0, build.process
        yield build.executable("f02_storage_caller")


def run_case(caller, tmp_path, scenario):
    result = run_command([caller, scenario, tmp_path / "records.velnora"])
    assert result.returncode == 0, result
    assert b"F09 caller completed" in result.stdout.splitlines(), result


def test_records(caller, tmp_path):
    run_case(caller, tmp_path, "records")


def test_writable_view(caller, tmp_path):
    run_case(caller, tmp_path, "writable")


def test_initialization(caller, tmp_path):
    run_case(caller, tmp_path, "initialize")


def test_conditional_modification(caller, tmp_path):
    run_case(caller, tmp_path, "modify")


def test_reservation(caller, tmp_path):
    run_case(caller, tmp_path, "reserve")
