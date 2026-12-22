# feature: F12
import pytest

from F02_helpers import f02_build, f02_project
from F03_helpers import F03_CUSTOM
from _helpers import run_command


SOURCE = r'''
use velnora::{Database, MultimapTableDefinition, ReadableMultimapTable, ReadableTableMetadata, Value, Key, TypeName};
use std::cmp::Ordering;
use std::ops::Bound::{Included, Excluded, Unbounded};
const T: MultimapTableDefinition<u64, u64> = MultimapTableDefinition::new("associations");
'''+ F03_CUSTOM.split("fn custom()", 1)[0] + r'''
fn main() {
 let args: Vec<_> = std::env::args().collect();
 let db = Database::create(&args[2]).unwrap(); let tx = db.begin_write().unwrap();
 { let mut t = tx.open_multimap_table(T).unwrap();
 match args[1].as_str() {
 "sets" => {
  assert!(t.is_empty().unwrap()); assert_eq!(t.len().unwrap(), 0);
  assert!(!t.insert(7, 30).unwrap()); assert!(!t.insert(7, 10).unwrap());
  assert!(!t.insert(9, 30).unwrap()); assert!(t.insert(7, 30).unwrap());
  assert_eq!(t.len().unwrap(), 3); assert!(!t.is_empty().unwrap());
  assert_eq!(t.get(7).unwrap().map(|v| v.unwrap().value()).collect::<Vec<_>>(), vec![10,30]);
  assert_eq!(t.get(9).unwrap().map(|v| v.unwrap().value()).collect::<Vec<_>>(), vec![30]);
  assert_eq!(t.get(8).unwrap().len(), 0);
  let custom: MultimapTableDefinition<Folded, Folded> = MultimapTableDefinition::new("custom");
  let mut c=tx.open_multimap_table(custom).unwrap();
  assert!(!c.insert("Alpha".to_owned(), "One".to_owned()).unwrap());
  assert!(c.insert("ALPHA".to_owned(), "oNE".to_owned()).unwrap());
  assert!(!c.insert("alpha".to_owned(), "Two".to_owned()).unwrap());
  assert_eq!(c.len().unwrap(),2);
  let values=c.get("aLpHa".to_owned()).unwrap().map(|v| v.unwrap().value().to_ascii_lowercase()).collect::<Vec<_>>();
  assert_eq!(values,vec!["two","one"]);
 },
 "values" => {
  for v in [40,10,30,20] { t.insert(7,v).unwrap(); }
  let mut v=t.get(7).unwrap(); assert_eq!(v.len(),4);
  assert_eq!(v.next().unwrap().unwrap().value(),10); assert_eq!(v.len(),3);
  assert_eq!(v.next_back().unwrap().unwrap().value(),40); assert_eq!(v.len(),2);
  assert_eq!(v.next_back().unwrap().unwrap().value(),30); assert_eq!(v.len(),1);
  assert_eq!(v.next().unwrap().unwrap().value(),20); assert_eq!(v.len(),0);
  assert!(v.next().is_none()); assert!(v.next_back().is_none()); drop(v);
  let mut expected:Vec<u64>=(0..257).map(|i| (i*7919)%4099).collect(); expected.sort();
  for value in expected.iter().rev() { assert!(!t.insert(9,*value).unwrap()); }
  assert!(t.insert(9,expected[150]).unwrap());
  assert_eq!(t.len().unwrap(),261);
  let mut values=t.get(9).unwrap();
  let mut remaining:std::collections::VecDeque<_>=expected.iter().copied().collect();
  let mut back=false;
  while !remaining.is_empty() {
   assert_eq!(values.len(),remaining.len() as u64);
   let want=if back {remaining.pop_back()} else {remaining.pop_front()}.unwrap();
   let got=if back {values.next_back()} else {values.next()}.unwrap().unwrap().value();
   assert_eq!(got,want); back=!back;
  }
  assert_eq!(values.len(),0); assert!(values.next().is_none()); assert!(values.next_back().is_none());
 },
 "ranges" => {
  for (k,v) in [(4,42),(1,12),(3,31),(1,11),(5,51),(4,41),(2,21)] { t.insert(k,v).unwrap(); }
  let collect = |r: velnora::MultimapRange<'_, u64, u64>| r.map(|row| { let (k,v)=row.unwrap(); (k.value(),v.map(|x| x.unwrap().value()).collect::<Vec<_>>()) }).collect::<Vec<_>>();
  assert_eq!(collect(t.iter().unwrap()), vec![(1,vec![11,12]),(2,vec![21]),(3,vec![31]),(4,vec![41,42]),(5,vec![51])]);
  assert_eq!(collect(t.range((Included(2), Excluded(5))).unwrap()), vec![(2,vec![21]),(3,vec![31]),(4,vec![41,42])]);
  assert_eq!(collect(t.range((Excluded(2), Included(4))).unwrap()), vec![(3,vec![31]),(4,vec![41,42])]);
  assert_eq!(collect(t.range((Unbounded, Included(2))).unwrap()), vec![(1,vec![11,12]),(2,vec![21])]);
  assert_eq!(collect(t.range((Excluded(3), Unbounded)).unwrap()), vec![(4,vec![41,42]),(5,vec![51])]);
  let mut r=t.iter().unwrap();
  for (back, key, expected) in [(true,5,vec![51]),(false,1,vec![11,12]),(true,4,vec![41,42]),(false,2,vec![21]),(true,3,vec![31])] {
   let (k,values)=if back {r.next_back()} else {r.next()}.unwrap().unwrap();
   assert_eq!(k.value(),key); assert_eq!(values.map(|v| v.unwrap().value()).collect::<Vec<_>>(),expected);
  }
  assert!(r.next().is_none()); assert!(r.next_back().is_none());
 },
 "remove" => {
  for (k,v) in [(1,10),(1,20),(1,30),(2,50),(2,40)] { t.insert(k,v).unwrap(); }
  assert!(!t.remove(1,99).unwrap()); assert!(!t.remove(9,10).unwrap());
  assert!(t.remove(1,20).unwrap()); assert!(!t.remove(1,20).unwrap());
  assert_eq!(t.len().unwrap(),4);
  let mut removed=t.remove_all(1).unwrap(); let retained=removed.next().unwrap().unwrap();
  assert_eq!(retained.value(),10); drop(removed); assert_eq!(retained.value(),10); drop(retained);
  assert_eq!(t.get(1).unwrap().len(),0); assert_eq!(t.len().unwrap(),2);
  assert_eq!(t.get(2).unwrap().map(|v| v.unwrap().value()).collect::<Vec<_>>(),vec![40,50]);
  let removed=t.remove_all(2).unwrap().map(|v| v.unwrap().value()).collect::<Vec<_>>();
  assert_eq!(removed,vec![40,50]); assert_eq!(t.len().unwrap(),0); assert!(t.is_empty().unwrap());
  assert_eq!(t.remove_all(9).unwrap().len(),0);
  // FP-12.01/04: removal uses declared equality, preserving other associations.
  let custom: MultimapTableDefinition<Folded, Folded> = MultimapTableDefinition::new("custom_remove");
  let mut c=tx.open_multimap_table(custom).unwrap();
  c.insert("Alpha".to_owned(), "One".to_owned()).unwrap();
  c.insert("Alpha".to_owned(), "Two".to_owned()).unwrap();
  c.insert("Beta".to_owned(), "Keep".to_owned()).unwrap();
  assert_eq!(c.len().unwrap(),3);
  assert!(c.remove("ALPHA".to_owned(), "oNE".to_owned()).unwrap());
  assert!(!c.remove("alpha".to_owned(), "ONE".to_owned()).unwrap());
  assert_eq!(c.get("aLpHa".to_owned()).unwrap().map(|v| v.unwrap().value()).collect::<Vec<_>>(),vec!["Two".to_owned()]);
  assert_eq!(c.len().unwrap(),2);
  let mut removed=c.remove_all("ALPHA".to_owned()).unwrap();
  assert_eq!(removed.next().unwrap().unwrap().value(),"Two");
  assert!(removed.next().is_none()); drop(removed);
  assert_eq!(c.get("alpha".to_owned()).unwrap().len(),0);
  assert_eq!(c.get("BETA".to_owned()).unwrap().next().unwrap().unwrap().value(),"Keep");
  assert_eq!(c.len().unwrap(),1);
 }, _ => panic!("unknown scenario") }
 } tx.commit().unwrap();
}
'''


# Completion belongs to the external caller, after all product assertions.
SOURCE = SOURCE.replace("fn main()", "fn checked_main()", 1) + '\nfn main() { checked_main(); println!("F12 caller completed"); }\n'

@pytest.fixture(scope="module")
def caller():
    with f02_project({"src/main.rs": SOURCE}) as (project, cargo):
        build = f02_build(project, cargo)
        assert build.process.returncode == 0, build.process
        yield build.executable("f02_storage_caller")


def test_sets_and_count(caller, tmp_path):
    result = run_command([caller, "sets", tmp_path / "data.velnora"])
    assert result.returncode == 0, result
    assert b"F12 caller completed" in result.stdout.splitlines(), result


def test_value_ends(caller, tmp_path):
    result = run_command([caller, "values", tmp_path / "data.velnora"])
    assert result.returncode == 0, result
    assert b"F12 caller completed" in result.stdout.splitlines(), result


def test_key_ranges(caller, tmp_path):
    result = run_command([caller, "ranges", tmp_path / "data.velnora"])
    assert result.returncode == 0, result
    assert b"F12 caller completed" in result.stdout.splitlines(), result


def test_removal(caller, tmp_path):
    result = run_command([caller, "remove", tmp_path / "data.velnora"])
    assert result.returncode == 0, result
    assert b"F12 caller completed" in result.stdout.splitlines(), result
