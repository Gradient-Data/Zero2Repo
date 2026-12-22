# feature: F11
"""Positioned ordinary-table cursors."""
import pytest
from F02_helpers import F02_STORAGE, f02_project, f02_build
from _helpers import run_command

SOURCE = r'''
use velnora::{CursorError, Database, ReadableDatabase, ReadableTable, ReadableTableMetadata, TableDefinition};
use std::ops::Bound::{Included, Excluded, Unbounded};
const T: TableDefinition<u64,u64> = TableDefinition::new("items");
fn pair(x: Option<(velnora::AccessGuard<u64>,velnora::AccessGuard<u64>)>) -> Option<(u64,u64)> {
 x.map(|(k,v)| (k.value(),v.value()))
}
unsafe extern "C" {
 fn mmap(addr: *mut std::ffi::c_void, len: usize, prot: i32, flags: i32, fd: i32, offset: i64) -> *mut std::ffi::c_void;
 fn munmap(addr: *mut std::ffi::c_void, len: usize) -> i32;
}
fn main() {
 let a: Vec<_> = std::env::args().collect();
 let db = Database::create(&a[2]).unwrap();
 let w = db.begin_write().unwrap();
 { let mut t = w.open_table(T).unwrap(); for k in [10,20,30] { t.insert(k,k*10).unwrap(); } }
 w.commit().unwrap();
 match a[1].as_str() {
 "bounds" => {
 let cases = [(Unbounded,true,None,Some((10,100))), (Included(20),true,Some((10,100)),Some((20,200))),
 (Excluded(20),true,Some((20,200)),Some((30,300))), (Included(25),true,Some((20,200)),Some((30,300))),
 (Included(40),true,Some((30,300)),None), (Unbounded,false,Some((30,300)),None),
 (Included(20),false,Some((20,200)),Some((30,300))), (Excluded(20),false,Some((10,100)),Some((20,200))),
 (Included(25),false,Some((20,200)),Some((30,300))), (Excluded(10),false,None,Some((10,100)))];
 { let r=db.begin_read().unwrap(); let t=r.open_table(T).unwrap();
 for (b,lower,p,n) in cases { let mut c=if lower {t.lower_bound(b).unwrap()} else {t.upper_bound(b).unwrap()};
 assert_eq!(pair(c.peek_prev().unwrap()),p); assert_eq!(pair(c.peek_next().unwrap()),n); } }
 let w=db.begin_write().unwrap(); {let mut t=w.open_table(T).unwrap();
 for (b,lower,p,n) in cases { let mut c=if lower {t.lower_bound_mut(b).unwrap()} else {t.upper_bound_mut(b).unwrap()};
 assert_eq!(pair(c.peek_prev().unwrap()),p); assert_eq!(pair(c.peek_next().unwrap()),n); c.close().unwrap(); }} w.commit().unwrap();
 }
 "move" => {let r=db.begin_read().unwrap(); let t=r.open_table(T).unwrap(); let mut c=t.lower_bound(Unbounded::<u64>).unwrap();
 assert_eq!(pair(c.peek_prev().unwrap()),None); assert_eq!(pair(c.prev().unwrap()),None);
 for k in [10,20,30] {assert_eq!(pair(c.peek_next().unwrap()),Some((k,k*10))); assert_eq!(pair(c.peek_next().unwrap()),Some((k,k*10))); assert_eq!(pair(c.next().unwrap()),Some((k,k*10)));}
 assert_eq!(pair(c.next().unwrap()),None); assert_eq!(pair(c.peek_next().unwrap()),None);
 for k in [30,20,10] {assert_eq!(pair(c.peek_prev().unwrap()),Some((k,k*10))); assert_eq!(pair(c.prev().unwrap()),Some((k,k*10)));}
 assert_eq!(pair(c.prev().unwrap()),None); assert_eq!(pair(c.next().unwrap()),Some((10,100))); }
 "insert" => {let w=db.begin_write().unwrap(); {let mut t=w.open_table(T).unwrap();
 let mut c=t.lower_bound_mut(Included(20u64)).unwrap();
 for k in [5,10,20,25] {assert!(matches!(c.insert_before(k,k*10),Err(CursorError::UnorderedKey)));}
 assert_eq!(pair(c.peek_prev().unwrap()),Some((10,100))); assert_eq!(pair(c.peek_next().unwrap()),Some((20,200)));
 c.insert_before(15,150).unwrap(); assert_eq!(pair(c.peek_prev().unwrap()),Some((15,150))); assert_eq!(pair(c.peek_next().unwrap()),Some((20,200)));
 c.insert_after(17,170).unwrap(); assert_eq!(pair(c.peek_prev().unwrap()),Some((15,150))); assert_eq!(pair(c.peek_next().unwrap()),Some((17,170)));
 assert!(matches!(c.insert_after(17,170),Err(CursorError::UnorderedKey))); c.close().unwrap();
 assert_eq!(t.iter().unwrap().map(|x| {let (k,v)=x.unwrap();(k.value(),v.value())}).collect::<Vec<_>>(),vec![(10,100),(15,150),(17,170),(20,200),(30,300)]);
 // A missing neighbor imposes no ordering limit, including an empty table.
 { let mut c=t.lower_bound_mut(Unbounded::<u64>).unwrap();
   c.insert_after(5,50).unwrap();
   assert_eq!(pair(c.peek_prev().unwrap()),None);
   assert_eq!(pair(c.peek_next().unwrap()),Some((5,50))); c.close().unwrap(); }
 } { let mut t=w.open_table(TableDefinition::<u64,u64>::new("initially empty")).unwrap();
   let mut c=t.lower_bound_mut(Unbounded::<u64>).unwrap();
   c.insert_before(9,90).unwrap();
   assert_eq!(pair(c.peek_prev().unwrap()),Some((9,90)));
   assert_eq!(pair(c.peek_next().unwrap()),None); c.close().unwrap();
 } w.commit().unwrap();
 let r=db.begin_read().unwrap();
 assert_eq!(pair(r.open_table(T).unwrap().first().unwrap()),Some((5,50)));
 let empty=r.open_table(TableDefinition::<u64,u64>::new("initially empty")).unwrap();
 assert_eq!(empty.len().unwrap(),1); assert_eq!(pair(empty.first().unwrap()),Some((9,90)));
 }
 "remove" => {let w=db.begin_write().unwrap(); {let mut t=w.open_table(T).unwrap(); let mut c=t.lower_bound_mut(Included(20u64)).unwrap();
 c.insert_before(15,150).unwrap(); assert_eq!(pair(c.remove_prev().unwrap()),Some((15,150)));
 assert_eq!(pair(c.peek_prev().unwrap()),Some((10,100))); assert_eq!(pair(c.peek_next().unwrap()),Some((20,200)));
 assert_eq!(pair(c.remove_next().unwrap()),Some((20,200))); assert_eq!(pair(c.peek_next().unwrap()),Some((30,300)));
 assert_eq!(pair(c.next().unwrap()),Some((30,300))); assert_eq!(pair(c.remove_next().unwrap()),None);
 assert_eq!(pair(c.remove_prev().unwrap()),Some((30,300))); assert_eq!(pair(c.remove_prev().unwrap()),Some((10,100)));
 assert_eq!(pair(c.remove_prev().unwrap()),None); assert_eq!(pair(c.remove_next().unwrap()),None); c.close().unwrap(); } w.commit().unwrap(); }
 "close" => {let w=db.begin_write().unwrap(); {let mut t=w.open_table(T).unwrap(); let mut c=t.upper_bound_mut(Unbounded::<u64>).unwrap();
 for k in 31..1031 {c.insert_before(k,k*10).unwrap();} c.close().unwrap();} w.commit().unwrap();
 let r=db.begin_read().unwrap(); let t=r.open_table(T).unwrap(); let got:Vec<_>=t.iter().unwrap().map(|x| {let (k,v)=x.unwrap();(k.value(),v.value())}).collect();
 let expected:Vec<_>=[10,20,30].into_iter().chain(31..1031).map(|k|(k,k*10)).collect(); assert_eq!(got,expected); }
 "oversize" => {
 let len=3usize * 1024 * 1024 * 1024 + 1;
 let address=unsafe { mmap(std::ptr::null_mut(),len,1,0x22,-1,0) };
 assert_ne!(address as isize,-1,"anonymous mapping failed");
 let bytes=unsafe { std::slice::from_raw_parts(address.cast::<u8>(),len) };
 let w=db.begin_write().unwrap(); { let mut t=w.open_table(TableDefinition::<u64,&[u8]>::new("large")).unwrap();
   t.insert(10, &[1u8][..]).unwrap(); let mut c=t.lower_bound_mut(Included(10u64)).unwrap();
   for before in [true,false] { let result=if before { c.insert_before(10,bytes) } else { c.insert_after(10,bytes) };
     assert!(matches!(result, Err(CursorError::Storage(velnora::StorageError::ValueTooLarge(_))))); }
   c.close().unwrap(); assert_eq!(t.get(10).unwrap().unwrap().value(), &[1u8]);
 } w.abort().unwrap(); assert_eq!(unsafe { munmap(address,len) },0);
 }
 _ => panic!("unknown scenario")
 }
}
'''

# Completion belongs to the external caller, after all product assertions.
SOURCE = SOURCE.replace("fn main()", "fn checked_main()", 1) + '\nfn main() { checked_main(); println!("F11 caller completed"); }\n'

@pytest.fixture(scope="module")
def caller():
    with f02_project({"src/main.rs": SOURCE}) as (project, cargo):
        build = f02_build(project, cargo)
        assert build.process.returncode == 0, build.process
        yield build.executable("f02_storage_caller")

def run_cursor_case(caller, tmp_path, scenario):
    result = run_command([caller, scenario, tmp_path / "data.velnora"])
    assert result.returncode == 0, result
    assert b"F11 caller completed" in result.stdout.splitlines(), result

def test_bounds(caller, tmp_path):
    run_cursor_case(caller, tmp_path, "bounds")

def test_movement(caller, tmp_path):
    run_cursor_case(caller, tmp_path, "move")

def test_insertion(caller, tmp_path):
    run_cursor_case(caller, tmp_path, "insert")
    run_cursor_case(caller, tmp_path, "oversize")

def test_removal(caller, tmp_path):
    run_cursor_case(caller, tmp_path, "remove")

def test_close(caller, tmp_path):
    run_cursor_case(caller, tmp_path, "close")
    source = F02_STORAGE.split("const RECORDS:")[0].replace("velnora::io::Error", "std::io::Error") + r'''
use std::ops::Bound::Unbounded;
const T: TableDefinition<u64, u64> = TableDefinition::new("items");
fn main() {
    let backend = Supplied::default();
    let db = Database::builder().set_cache_size(0).create_with_backend(backend.clone()).unwrap();
    let tx = db.begin_write().unwrap();
    { let mut table = tx.open_table(T).unwrap(); for key in 0..10_000u64 { table.insert(key, key + 17).unwrap(); } }
    tx.commit().unwrap();
    let tx = db.begin_write().unwrap();
    let reported = { let mut table = tx.open_table(T).unwrap(); let mut cursor = table.upper_bound_mut(Unbounded::<u64>).unwrap();
      cursor.insert_before(10_000, 10_017).unwrap();
      backend.0.lock().unwrap().fault = Some("write");
      // Completing the insertion may or may not write storage when closing.
      let closed = cursor.close();
      let failed_at_close = backend.0.lock().unwrap().faults > 0;
      assert!(closed.is_ok() || failed_at_close, "Closing failed without a storage failure");
      if failed_at_close { backend.0.lock().unwrap().fault = None; }
      if closed.is_ok() { assert_eq!(table.get(10_000).unwrap().unwrap().value(), 10_017); }
      closed.is_err()
    };
    // A failure is exposed by closing or by refusing the commit; a successful
    // commit never silently loses the accepted insertion.
    let committed = tx.commit();
    assert!(backend.0.lock().unwrap().faults > 0, "The storage failure was never exercised");
    backend.0.lock().unwrap().fault = None;
    if committed.is_ok() {
        assert!(reported, "A storage failure was reported neither by closing nor by committing");
        let read = db.begin_read().unwrap(); let table = read.open_table(T).unwrap();
        let rows: Vec<_> = table.iter().unwrap().map(|r| { let (k, v) = r.unwrap(); (k.value(), v.value()) }).collect();
        // Reported at close: the insertion may be absent, but nothing else changes.
        let mut expected: Vec<_> = (0..10_000u64).map(|k| (k, k + 17)).collect();
        if rows.len() == 10_001 { expected.push((10_000, 10_017)); }
        assert_eq!(rows, expected);
    }
}
'''
    source = source.replace("fn main()", "fn checked_main()", 1) + '\nfn main() { checked_main(); println!("F11 caller completed"); }\n'
    with f02_project({"src/main.rs": source}) as (project, cargo):
        build = f02_build(project, cargo)
        assert build.process.returncode == 0, build.process
        result = run_command([build.executable("f02_storage_caller")])
        assert result.returncode == 0, result
        assert b"F11 caller completed" in result.stdout.splitlines(), result
