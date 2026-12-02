# feature: F16
"""Compaction effects through the public database API and file system."""

import pytest
from F02_helpers import f02_project, f02_build
from F08_helpers import f08_caller, f08_run, f08_participant, f08_command
from _helpers import run_command

SOURCE = r'''
use velnora::{Database, ReadableDatabase, ReadableTable, TableDefinition, TableHandle, CompactionError, ConcurrencyMode, Key, TypeName, Value};
#[derive(Debug)] struct TestKey;
impl Value for TestKey {
 type SelfType<'a> = u64; type AsBytes<'a> = [u8; 8];
 fn fixed_width() -> Option<usize> { Some(8) }
 fn from_bytes<'a>(b: &'a [u8]) -> u64 where Self: 'a { u64::from_be_bytes(b.try_into().unwrap()) }
 fn as_bytes<'a, 'b: 'a>(v: &'a u64) -> [u8; 8] where Self: 'b { v.to_be_bytes() }
 fn type_name() -> TypeName { TypeName::new("compaction-key") }
}
impl Key for TestKey { fn compare(a: &[u8], b: &[u8]) -> std::cmp::Ordering { a.cmp(b) } }
#[derive(Debug)] struct TestValue;
impl Value for TestValue {
 type SelfType<'a> = &'a [u8]; type AsBytes<'a> = &'a [u8];
 fn fixed_width() -> Option<usize> { None }
 fn from_bytes<'a>(b: &'a [u8]) -> &'a [u8] where Self: 'a { b }
 fn as_bytes<'a, 'b: 'a>(v: &'a &'b [u8]) -> &'a [u8] where Self: 'b { v }
 fn type_name() -> TypeName { TypeName::new("compaction-value") }
}
const T: TableDefinition<TestKey, TestValue> = TableDefinition::new("records");
const EMPTY: TableDefinition<u64, u64> = TableDefinition::new("empty");
fn seed(path: &str, n: u64, empty: bool) {
 let db=Database::create(path).unwrap(); let t=db.begin_write().unwrap();
 { let mut table=t.open_table(T).unwrap();
   for k in 0..n+5 { let value=vec![(k % 251) as u8; 1024]; table.insert(k, value.as_slice()).unwrap(); }
   if empty { t.open_table(EMPTY).unwrap(); }
 } t.commit().unwrap();
 if n>0 { let t=db.begin_write().unwrap(); {let mut table=t.open_table(T).unwrap(); for k in 5..n+5 { table.remove(k).unwrap(); }} t.commit().unwrap(); }
}
fn check(db: &Database, empty: bool) {
 let t=db.begin_read().unwrap(); let names: Vec<_>=t.list_tables().unwrap().map(|x|x.name().to_owned()).collect();
 assert_eq!(names.len(), if empty {2} else {1}); assert!(names.iter().any(|x|x=="records"));
 if empty { assert!(names.iter().any(|x|x=="empty")); assert!(t.open_table(EMPTY).unwrap().iter().unwrap().next().is_none()); }
 let table=t.open_table(T).unwrap(); let rows: Vec<_>=table.iter().unwrap().map(|x| {let (k,v)=x.unwrap(); (k.value(),v.value().to_vec())}).collect();
 let expected: Vec<_>=(0..5u64).map(|k|(k,vec![k as u8;1024])).collect();
 assert_eq!(rows,expected);
}
fn main() {
 let a:Vec<_>=std::env::args().collect(); let path=&a[2];
 match a[1].as_str() {
 "seed" => seed(path,a[3].parse().unwrap(),a[4]=="yes"),
 "compact" => { let mut db=Database::open(path).unwrap(); db.compact().unwrap(); },
 "check_single" => { let db=Database::open(path).unwrap(); check(&db,false); },
 "check" => { let db=Database::open(path).unwrap(); check(&db,true); let t=db.begin_write().unwrap(); {t.open_table(T).unwrap().insert(42,&[7u8][..]).unwrap();} t.commit().unwrap(); let t=db.begin_read().unwrap(); let table=t.open_table(T).unwrap(); assert_eq!(table.get(42).unwrap().unwrap().value(),&[7u8]); },
 "conflicts" => {
  let mut db=Database::create(path).unwrap(); let mut t=db.begin_write().unwrap(); let ephemeral=t.ephemeral_savepoint().unwrap(); let id=t.persistent_savepoint().unwrap(); t.commit().unwrap();
  let read=db.begin_read().unwrap(); assert!(matches!(db.compact(),Err(CompactionError::PersistentSavepointExists))); drop(read);
  let mut t=db.begin_write().unwrap(); assert!(t.delete_persistent_savepoint(id).unwrap()); t.commit().unwrap();
  let read=db.begin_read().unwrap(); assert!(matches!(db.compact(),Err(CompactionError::EphemeralSavepointExists))); drop(read); drop(ephemeral);
  let read=db.begin_read().unwrap(); assert!(matches!(db.compact(),Err(CompactionError::TransactionInProgress))); drop(read);
  let write=db.begin_write().unwrap(); assert!(matches!(db.compact(),Err(CompactionError::TransactionInProgress))); write.abort().unwrap(); db.compact().unwrap();
 },
 "peer" => { let mut b=Database::builder(); b.set_concurrency_mode(ConcurrencyMode::SingleWriter); let mut db=b.open(path).unwrap();
  if a[3]=="held" { assert!(matches!(db.compact(),Err(CompactionError::TransactionInProgress))); } else {db.compact().unwrap();} },
 _ => panic!("unknown operation"),
 }
}
'''


# Completion belongs to the external caller, after all product assertions.
SOURCE = SOURCE.replace("fn main()", "fn checked_main()", 1) + '\nfn main() { checked_main(); println!("F16 caller completed"); }\n'

@pytest.fixture(scope="module")
def caller():
    with f02_project({"src/main.rs": SOURCE}) as (project, cargo):
        build = f02_build(project, cargo)
        assert build.process.returncode == 0, build.process
        yield build.executable("f02_storage_caller")


def invoke(caller, *args):
    result = run_command([caller, *args], timeout=120)
    assert result.returncode == 0, result
    assert b"F16 caller completed" in result.stdout.splitlines(), result


def test_compaction_preserves_and_reopens(caller, tmp_path):
    path = tmp_path / "data.velnora"
    invoke(caller, "seed", path, "2000", "yes")
    before = path.stat().st_size
    invoke(caller, "compact", path)
    assert path.stat().st_size <= before
    invoke(caller, "check", path)


# Reference measurement on the neutral image (two independent repeats):
# compacted bytes [small, tenfold] = [45056, 45056] in both, ratio 1.0.
# The threshold remains the public factor of two, not these reference sizes.
def test_compacted_size_growth(caller, tmp_path):
    baseline = tmp_path / "baseline.velnora"
    invoke(caller, "seed", baseline, "0", "no")
    small_count = max(2000, baseline.stat().st_size // (8 + 1024) + 1)
    sizes = []
    for repeat in range(2):
        pair = []
        for count in (small_count, 10 * small_count):
            path = tmp_path / f"{repeat}-{count}.velnora"
            invoke(caller, "seed", path, str(count), "no")
            before = path.stat().st_size
            invoke(caller, "compact", path)
            compacted = path.stat().st_size
            # FP-16.01 and .03 apply to the measured files themselves.
            assert compacted <= before
            pair.append(compacted)
            invoke(caller, "check_single", path)
        sizes.append(pair)
    for small, large in sizes:
        assert large < 2 * small, sizes


def test_compaction_conflicts(caller, tmp_path):
    invoke(caller, "conflicts", tmp_path / "local.velnora")
    path = tmp_path / "shared.velnora"
    with f08_caller() as peer:
        f08_run(peer, "seed", path)
        with f08_participant(peer, path, mode="single", role="reader") as participant:
            f08_command(participant, "pin", {"state": "before"})
            invoke(caller, "peer", path, "held")
            f08_command(participant, "unpin")
            invoke(caller, "peer", path, "released")
