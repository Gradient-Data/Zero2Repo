# feature: F10
"""Ordered ordinary-table scans and predicate operations."""

import pytest
from F02_helpers import f02_project, f02_build
from _helpers import run_command

SOURCE = r'''
use velnora::{Database, ReadableDatabase, ReadableTable, TableDefinition};
use std::ops::Bound::{Included, Excluded, Unbounded};
const T: TableDefinition<u64, u64> = TableDefinition::new("items");
fn pair(x: (velnora::AccessGuard<u64>, velnora::AccessGuard<u64>)) -> (u64,u64) { (x.0.value(), x.1.value()) }
fn main() {
 let a:Vec<_> = std::env::args().collect();
 let db=Database::create(&a[2]).unwrap();
 let w=db.begin_write().unwrap();
 { let mut t=w.open_table(T).unwrap(); for k in 1..=6 { t.insert(k,k*10).unwrap(); } }
 w.commit().unwrap();
 match a[1].as_str() {
 "range" => { let r=db.begin_read().unwrap(); let t=r.open_table(T).unwrap();
 let all=vec![(1,10),(2,20),(3,30),(4,40),(5,50),(6,60)];
 assert_eq!(t.iter().unwrap().map(|x| pair(x.unwrap())).collect::<Vec<_>>(),all);
 for (lo,hi,want) in [
 (Included(2),Included(5),vec![(2,20),(3,30),(4,40),(5,50)]),
 (Excluded(2),Excluded(5),vec![(3,30),(4,40)]),
 (Unbounded,Excluded(3),vec![(1,10),(2,20)]),
 (Excluded(4),Unbounded,vec![(5,50),(6,60)]),
 (Included(8),Unbounded,vec![])] {
 assert_eq!(t.range((lo,hi)).unwrap().map(|x| pair(x.unwrap())).collect::<Vec<_>>(),want); }
 }
 "ends" => { let r=db.begin_read().unwrap(); let t=r.open_table(T).unwrap();
 let mut x=t.iter().unwrap(); assert_eq!(pair(x.next().unwrap().unwrap()),(1,10));
 let mut y=x.clone(); assert_eq!(pair(x.next_back().unwrap().unwrap()),(6,60));
 assert_eq!(pair(y.next().unwrap().unwrap()),(2,20));
 assert_eq!(pair(x.next().unwrap().unwrap()),(2,20));
 assert_eq!(pair(x.next_back().unwrap().unwrap()),(5,50));
 assert_eq!(pair(x.next().unwrap().unwrap()),(3,30));
 assert_eq!(pair(x.next_back().unwrap().unwrap()),(4,40));
 assert!(x.next().is_none()); assert!(x.next_back().is_none());
 assert_eq!(y.map(|v| pair(v.unwrap())).collect::<Vec<_>>(),vec![(3,30),(4,40),(5,50),(6,60)]);
 }
 "extrema" => { let w=db.begin_write().unwrap(); {let mut t=w.open_table(T).unwrap();
 assert_eq!(pair(t.first().unwrap().unwrap()),(1,10)); assert_eq!(pair(t.last().unwrap().unwrap()),(6,60));
 assert_eq!(t.iter().unwrap().count(),6);
 assert_eq!(pair(t.pop_first().unwrap().unwrap()),(1,10)); assert_eq!(pair(t.pop_last().unwrap().unwrap()),(6,60));
 assert_eq!(t.iter().unwrap().map(|x| pair(x.unwrap())).collect::<Vec<_>>(),vec![(2,20),(3,30),(4,40),(5,50)]);
 // FP-10.03: each removal returns exactly the current extreme. Bound the drain.
 for k in 2..=5 { assert_eq!(pair(t.pop_first().unwrap().unwrap()),(k,k*10)); } assert!(t.first().unwrap().is_none()); assert!(t.last().unwrap().is_none());
 assert!(t.pop_first().unwrap().is_none()); assert!(t.pop_last().unwrap().is_none()); assert_eq!(t.iter().unwrap().count(),0);
 } w.commit().unwrap(); }
 "retain" => { let w=db.begin_write().unwrap(); {let mut t=w.open_table(T).unwrap();
 t.retain_in(2..=5, |k,v| (k+v/10)%4==0).unwrap();
 assert_eq!(t.iter().unwrap().map(|x| pair(x.unwrap())).collect::<Vec<_>>(),vec![(1,10),(2,20),(4,40),(6,60)]);
 t.retain(|k,v| k==1 || v>=50).unwrap();
 assert_eq!(t.iter().unwrap().map(|x| pair(x.unwrap())).collect::<Vec<_>>(),vec![(1,10),(6,60)]);
 } w.commit().unwrap(); }
 "extract" => { let w=db.begin_write().unwrap(); {let mut t=w.open_table(T).unwrap();
 let seen=std::sync::Arc::new(std::sync::Mutex::new(Vec::new()));
 let observed=seen.clone(); {let mut e=t.extract_if(move |k,_| {observed.lock().unwrap().push(k); k%2==0}).unwrap();
 assert_eq!(pair(e.next().unwrap().unwrap()),(2,20)); assert_eq!(pair(e.next_back().unwrap().unwrap()),(6,60)); e.close().unwrap(); }
 assert_eq!(*seen.lock().unwrap(),vec![1,2,6]);
 assert_eq!(t.iter().unwrap().map(|x| pair(x.unwrap())).collect::<Vec<_>>(),vec![(1,10),(3,30),(4,40),(5,50)]);
 let seen=std::sync::Arc::new(std::sync::Mutex::new(Vec::new()));
 let observed=seen.clone(); {let mut e=t.extract_from_if(3..=5, move |k,_| {observed.lock().unwrap().push(k); k%2==1}).unwrap();
 assert_eq!(pair(e.next_back().unwrap().unwrap()),(5,50)); e.close().unwrap(); }
 assert_eq!(*seen.lock().unwrap(),vec![5]);
 assert_eq!(t.iter().unwrap().map(|x| pair(x.unwrap())).collect::<Vec<_>>(),vec![(1,10),(3,30),(4,40)]);
 // Stopping by release must leave unread predicates and records untouched too.
 let seen=std::sync::Arc::new(std::sync::Mutex::new(Vec::new()));
 let observed=seen.clone();
 { let mut e=t.extract_from_if(1..=4, move |k,_| {observed.lock().unwrap().push(k); true}).unwrap();
   assert_eq!(pair(e.next().unwrap().unwrap()),(1,10)); }
 assert_eq!(*seen.lock().unwrap(),vec![1]);
 assert_eq!(t.iter().unwrap().map(|x| pair(x.unwrap())).collect::<Vec<_>>(),vec![(3,30),(4,40)]);
 } w.commit().unwrap();
 let r=db.begin_read().unwrap();
 assert_eq!(r.open_table(T).unwrap().iter().unwrap().map(|x| pair(x.unwrap())).collect::<Vec<_>>(),vec![(3,30),(4,40)]);
 }
 _=>panic!("unknown scenario") }
}
'''

# Completion belongs to the external caller, after all product assertions.
SOURCE = SOURCE.replace("fn main()", "fn checked_main()", 1) + '\nfn main() { checked_main(); println!("F10 caller completed"); }\n'

@pytest.fixture(scope="module")
def caller():
    with f02_project({"src/main.rs": SOURCE}) as (project, cargo):
        build = f02_build(project, cargo)
        assert build.process.returncode == 0, build.process
        yield build.executable("f02_storage_caller")

def run_case(caller, tmp_path, scenario):
    result = run_command([caller, scenario, tmp_path / "data.velnora"])
    assert result.returncode == 0, result
    assert b"F10 caller completed" in result.stdout.splitlines(), result

def test_ranges(caller, tmp_path):
    run_case(caller, tmp_path, "range")

def test_double_ended_clone(caller, tmp_path):
    run_case(caller, tmp_path, "ends")

def test_extrema(caller, tmp_path):
    run_case(caller, tmp_path, "extrema")

def test_retention(caller, tmp_path):
    run_case(caller, tmp_path, "retain")

def test_extraction(caller, tmp_path):
    run_case(caller, tmp_path, "extract")
