# feature: F13
"""Savepoint behavior through the public Rust transaction API."""

import pytest
from F02_helpers import f02_project, f02_build
from _helpers import run_command

SOURCE = r'''
use velnora::{Database, ReadableDatabase, ReadableTable, TableDefinition, TableHandle, SavepointError, Durability, SetDurabilityError, ConcurrencyMode};
const A: TableDefinition<u64,u64> = TableDefinition::new("a");
const B: TableDefinition<u64,u64> = TableDefinition::new("b");
fn put(db: &Database, value:u64) { let mut t=db.begin_write().unwrap(); {t.open_table(A).unwrap().insert(1,value).unwrap();} t.commit().unwrap(); }
fn value(db:&Database)->u64 { let t=db.begin_read().unwrap(); let a=t.open_table(A).unwrap(); let v=a.get(1).unwrap().unwrap().value(); v }
fn invalid<T>(r:Result<T,SavepointError>) { assert!(matches!(r,Err(SavepointError::InvalidSavepoint))); }
fn immediate<T>(r:Result<T,SavepointError>) { assert!(matches!(r,Err(SavepointError::ImmediateDurabilityRequired))); }
fn main() {
 let args:Vec<String>=std::env::args().collect(); let path=&args[2];
 let db=Database::create(path).unwrap(); put(&db,10);
 match args[1].as_str() {
 "eligibility" => {
  let mut t=db.begin_write().unwrap(); let s=t.ephemeral_savepoint().unwrap();
  let id=t.persistent_savepoint().unwrap(); assert!(t.delete_persistent_savepoint(id).unwrap());
  let _s2=t.ephemeral_savepoint().unwrap(); t.restore_savepoint(&s).unwrap(); invalid(t.ephemeral_savepoint()); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); {t.open_table(A).unwrap();} invalid(t.ephemeral_savepoint()); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); assert!(!t.delete_table(B).unwrap()); invalid(t.ephemeral_savepoint()); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); assert!(t.rename_table(A,B).is_ok()); invalid(t.ephemeral_savepoint()); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); assert!(t.open_table(TableDefinition::<u64,u32>::new("a")).is_err()); t.ephemeral_savepoint().unwrap(); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); assert!(t.open_multimap_table(velnora::MultimapTableDefinition::<u64,u64>::new("a")).is_err()); t.ephemeral_savepoint().unwrap(); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); assert!(t.rename_table(B,A).is_err()); invalid(t.ephemeral_savepoint()); t.abort().unwrap();
  let other=Database::create(format!("{path}.other")).unwrap(); let mut t=other.begin_write().unwrap(); let foreign=t.ephemeral_savepoint().unwrap(); t.commit().unwrap();
  let mut t=db.begin_write().unwrap(); invalid(t.restore_savepoint(&foreign)); t.ephemeral_savepoint().unwrap(); t.abort().unwrap();
 }
 "ephemeral" => {
  let mut t=db.begin_write().unwrap(); let s=t.ephemeral_savepoint().unwrap(); t.commit().unwrap(); put(&db,20);
  let mut t=db.begin_write().unwrap(); t.restore_savepoint(&s).unwrap(); t.commit().unwrap(); assert_eq!(value(&db),10);
  drop(s); drop(db); let mut builder=Database::builder(); builder.set_concurrency_mode(ConcurrencyMode::SingleWriter); let db=builder.open(path).unwrap();
  let mut t=db.begin_write().unwrap(); let s=t.ephemeral_savepoint().unwrap(); t.commit().unwrap(); put(&db,30);
  let mut t=db.begin_write().unwrap(); t.restore_savepoint(&s).unwrap(); t.commit().unwrap(); assert_eq!(value(&db),10);
 }
 "persistent" => {
  let mut t=db.begin_write().unwrap(); let id=t.persistent_savepoint().unwrap(); t.commit().unwrap(); drop(db);
  let db=Database::open(path).unwrap(); put(&db,20); let mut t=db.begin_write().unwrap();
  assert!(t.list_persistent_savepoints().unwrap().any(|x| x==id)); let s=t.get_persistent_savepoint(id).unwrap(); t.restore_savepoint(&s).unwrap();
  assert!(t.delete_persistent_savepoint(id).unwrap()); assert!(!t.delete_persistent_savepoint(id).unwrap()); invalid(t.get_persistent_savepoint(id)); t.commit().unwrap(); assert_eq!(value(&db),10);
 }
 "restore" => {
  let mut t=db.begin_write().unwrap(); let s=t.ephemeral_savepoint().unwrap(); t.commit().unwrap(); put(&db,20);
  let mut t=db.begin_write().unwrap(); {t.open_table(A).unwrap().insert(1,30).unwrap(); t.open_table(B).unwrap().insert(2,40).unwrap();}
  t.restore_savepoint(&s).unwrap(); {let a=t.open_table(A).unwrap(); assert_eq!(a.get(1).unwrap().unwrap().value(),10);} assert!(!t.list_tables().unwrap().any(|x| x.name()=="b")); t.abort().unwrap(); assert_eq!(value(&db),20);
  let mut t=db.begin_write().unwrap(); t.restore_savepoint(&s).unwrap(); t.commit().unwrap(); assert_eq!(value(&db),10);
  put(&db,50); let mut t=db.begin_write().unwrap(); t.restore_savepoint(&s).unwrap(); t.commit().unwrap(); assert_eq!(value(&db),10);
 }
 "invalidation" => {
  let mut t=db.begin_write().unwrap(); let old=t.ephemeral_savepoint().unwrap(); t.commit().unwrap(); put(&db,20);
  let mut t=db.begin_write().unwrap(); let new=t.ephemeral_savepoint().unwrap(); t.commit().unwrap();
  let mut t=db.begin_write().unwrap(); t.restore_savepoint(&old).unwrap(); invalid(t.restore_savepoint(&new)); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); t.restore_savepoint(&new).unwrap(); t.commit().unwrap(); assert_eq!(value(&db),20);
  let mut t=db.begin_write().unwrap(); t.restore_savepoint(&old).unwrap(); t.commit().unwrap();
  let mut t=db.begin_write().unwrap(); invalid(t.restore_savepoint(&new)); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); let older=t.persistent_savepoint().unwrap(); t.commit().unwrap(); put(&db,30);
  let mut t=db.begin_write().unwrap(); let newer=t.persistent_savepoint().unwrap(); t.commit().unwrap();
  let mut t=db.begin_write().unwrap(); let old=t.get_persistent_savepoint(older).unwrap(); let new=t.get_persistent_savepoint(newer).unwrap();
  t.restore_savepoint(&old).unwrap(); invalid(t.restore_savepoint(&new)); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); let new=t.get_persistent_savepoint(newer).unwrap(); t.restore_savepoint(&new).unwrap(); t.commit().unwrap(); assert_eq!(value(&db),30);
  let mut t=db.begin_write().unwrap(); let old=t.get_persistent_savepoint(older).unwrap(); t.restore_savepoint(&old).unwrap(); t.commit().unwrap();
  let mut t=db.begin_write().unwrap(); invalid(t.get_persistent_savepoint(newer)); t.abort().unwrap();
 }
 "invalid" => {
  let other=Database::create(format!("{path}.other")).unwrap(); let mut t=other.begin_write().unwrap(); let foreign=t.ephemeral_savepoint().unwrap(); t.commit().unwrap();
  let mut t=db.begin_write().unwrap(); t.set_durability(Durability::None).unwrap(); invalid(t.restore_savepoint(&foreign)); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); let id=t.persistent_savepoint().unwrap(); let stale=t.get_persistent_savepoint(id).unwrap(); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); let _new=t.persistent_savepoint().unwrap(); t.commit().unwrap();
  let mut t=db.begin_write().unwrap(); invalid(t.restore_savepoint(&stale)); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); let id=t.persistent_savepoint().unwrap(); let deleted=t.get_persistent_savepoint(id).unwrap(); t.commit().unwrap();
  let mut t=db.begin_write().unwrap(); assert!(t.delete_persistent_savepoint(id).unwrap()); t.commit().unwrap();
  let mut t=db.begin_write().unwrap(); t.persistent_savepoint().unwrap(); t.commit().unwrap();
  let mut t=db.begin_write().unwrap(); t.set_durability(Durability::None).unwrap(); invalid(t.restore_savepoint(&deleted)); t.abort().unwrap();
  let shared_path=format!("{path}.shared"); let mut builder=Database::builder(); builder.set_concurrency_mode(ConcurrencyMode::MultiWriter);
  let first=builder.create(&shared_path).unwrap(); let second=builder.open(&shared_path).unwrap();
  let mut t=first.begin_write().unwrap(); let aborted=t.persistent_savepoint().unwrap(); let stale=t.get_persistent_savepoint(aborted).unwrap(); t.abort().unwrap();
  let mut t=second.begin_write().unwrap(); let _reused=t.persistent_savepoint().unwrap(); t.commit().unwrap();
  let mut t=first.begin_write().unwrap(); invalid(t.restore_savepoint(&stale)); t.abort().unwrap();
 }
 "lifecycle" => {
  let mut t=db.begin_write().unwrap(); let aborted=t.persistent_savepoint().unwrap(); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); invalid(t.get_persistent_savepoint(aborted)); assert!(!t.list_persistent_savepoints().unwrap().any(|x|x==aborted)); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); let id=t.persistent_savepoint().unwrap(); t.commit().unwrap();
  let mut t=db.begin_write().unwrap(); assert!(t.delete_persistent_savepoint(id).unwrap()); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); assert!(t.list_persistent_savepoints().unwrap().any(|x|x==id)); let s=t.get_persistent_savepoint(id).unwrap(); t.restore_savepoint(&s).unwrap(); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); assert!(t.delete_persistent_savepoint(id).unwrap()); t.commit().unwrap();
  let mut t=db.begin_write().unwrap(); invalid(t.get_persistent_savepoint(id)); t.abort().unwrap();
 }
 "durability" => {
  let mut t=db.begin_write().unwrap(); let old=t.ephemeral_savepoint().unwrap(); let id=t.persistent_savepoint().unwrap(); t.commit().unwrap();
  let mut t=db.begin_write().unwrap(); t.set_durability(Durability::None).unwrap(); {t.open_table(A).unwrap();} immediate(t.persistent_savepoint()); immediate(t.delete_persistent_savepoint(id)); immediate(t.delete_persistent_savepoint(u64::MAX)); immediate(t.restore_savepoint(&old)); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); t.persistent_savepoint().unwrap(); assert!(matches!(t.set_durability(Durability::None),Err(SetDurabilityError::PersistentSavepointModified))); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); assert!(t.delete_persistent_savepoint(id).unwrap()); assert!(matches!(t.set_durability(Durability::None),Err(SetDurabilityError::PersistentSavepointModified))); t.abort().unwrap();
  drop(old); drop(db); let mut builder=Database::builder(); builder.set_concurrency_mode(ConcurrencyMode::MultiWriter); let db=builder.open(path).unwrap(); let mut t=db.begin_write().unwrap(); {t.open_table(A).unwrap();} assert!(matches!(t.ephemeral_savepoint(),Err(SavepointError::EphemeralSavepointUnsupported))); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); t.persistent_savepoint().unwrap(); assert!(matches!(t.set_durability(Durability::None),Err(SetDurabilityError::PersistentSavepointModified))); t.abort().unwrap();
  let mut t=db.begin_write().unwrap(); assert!(t.delete_persistent_savepoint(id).unwrap()); assert!(matches!(t.set_durability(Durability::None),Err(SetDurabilityError::PersistentSavepointModified))); t.abort().unwrap();
 }
 _=>panic!("unknown case"),
 }
}
'''

# Completion belongs to the external caller, after all product assertions.
SOURCE = SOURCE.replace("fn main()", "fn checked_main()", 1) + '\nfn main() { checked_main(); println!("F13 caller completed"); }\n'

@pytest.fixture(scope="module")
def caller():
    with f02_project({"src/main.rs": SOURCE}) as (project, cargo):
        build = f02_build(project, cargo)
        assert build.process.returncode == 0, [m["message"]["rendered"] for m in build.messages if m["reason"] == "compiler-message"]
        yield build.executable("f02_storage_caller")

def run_case(caller, tmp_path, case):
    result = run_command([caller, case, tmp_path / "db"])
    assert result.returncode == 0, result
    assert b"F13 caller completed" in result.stdout.splitlines(), result

def test_capture_eligibility(caller, tmp_path): run_case(caller, tmp_path, "eligibility")
def test_ephemeral_restore(caller, tmp_path): run_case(caller, tmp_path, "ephemeral")
def test_persistent_reopen(caller, tmp_path): run_case(caller, tmp_path, "persistent")
def test_restore_state(caller, tmp_path): run_case(caller, tmp_path, "restore")
def test_invalidation_transaction(caller, tmp_path): run_case(caller, tmp_path, "invalidation")
def test_invalid_handles(caller, tmp_path): run_case(caller, tmp_path, "invalid")
def test_persistent_lifecycle(caller, tmp_path): run_case(caller, tmp_path, "lifecycle")
def test_durability(caller, tmp_path): run_case(caller, tmp_path, "durability")
