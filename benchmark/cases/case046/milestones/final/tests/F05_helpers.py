# feature: F05
from F00_probes import write_rust_probe, run_probe
"""Native historical-transaction probes using the public Rust API."""
from functools import lru_cache
from pathlib import Path
import tempfile
from _helpers import run_native


@lru_cache(maxsize=1)
def _historical_executable():
    dependencies = Path.cwd() / "rust/target/debug/deps"
    libraries = list(dependencies.glob("libquorvella-*.rlib"))
    assert len(libraries) == 1, f"Expected one built library: {libraries}"
    directory = Path(tempfile.mkdtemp(prefix="F05-native-"))
    source = directory / "probe.rs"
    write_rust_probe(source, HISTORICAL_SOURCE)
    executable = directory / "probe"
    result = run_native(["rustc", "--edition=2021", str(source), "--extern",
                         f"quorvella={libraries[0]}", "-L", f"dependency={dependencies}",
                         "-o", str(executable)], timeout=120)
    assert result.returncode == 0, result.text("stderr")
    return executable


def check_historical_native(scenario):
    result = run_probe([str(_historical_executable()), scenario])
    assert result.returncode == 0, result.text("stderr")


HISTORICAL_SOURCE = r'''
use quorvella::{Quorvella, ReadDoc, ObjType, PatchLog, ChangeHash, ROOT};
use quorvella::transaction::Transactable;
use std::collections::HashSet;
fn heads(d: &Quorvella) -> HashSet<ChangeHash> { d.get_heads().into_iter().collect() }
fn history(d: &Quorvella) -> HashSet<ChangeHash> { d.get_changes(&[]).iter().map(|c|c.hash()).collect() }
fn main() {
 match std::env::args().nth(1).unwrap().as_str() {
  "scope" => scope(), "branch" => branch(), "noop" => noop(),
  _ => panic!("unknown scenario")
 }
}
fn scope() {
 let mut d=Quorvella::new();
 let list;
 {let mut t=d.transaction(); t.put(ROOT,"n",12_i64).unwrap();
  list=t.put_object(ROOT,"items",ObjType::List).unwrap();
  t.insert(&list,0,10_i64).unwrap(); t.insert(&list,1,20_i64).unwrap(); t.commit();}
 let past=d.get_heads();
 {let mut t=d.transaction(); t.put(ROOT,"n",90_i64).unwrap();
  t.put(&list,0,80_i64).unwrap(); t.put(ROOT,"latest",71_i64).unwrap(); t.commit();}
 let old=history(&d);
 {let mut t=d.transaction_at(PatchLog::null(),&past).unwrap();
  assert_eq!(t.get(ROOT,"n").unwrap().unwrap().0.to_i64(),Some(12));
  assert_eq!(t.get(&list,0).unwrap().unwrap().0.to_i64(),Some(10));
  assert!(t.get(ROOT,"latest").unwrap().is_none());
  t.put(ROOT,"n",31_i64).unwrap(); t.put(&list,0,41_i64).unwrap();
  let n=t.get(ROOT,"n").unwrap().unwrap().0.to_i64().unwrap();
  let item=t.get(&list,0).unwrap().unwrap().0.to_i64().unwrap();
  assert_eq!((n,item),(31,41)); t.put(ROOT,"derived",n+item).unwrap(); t.commit();}
 assert_eq!(d.get(ROOT,"derived").unwrap().unwrap().0.to_i64(),Some(72));
 assert_eq!(d.get(ROOT,"latest").unwrap().unwrap().0.to_i64(),Some(71));
 assert_eq!(d.get_all(ROOT,"n").unwrap().iter().map(|(v,_)|v.to_i64().unwrap()).collect::<HashSet<_>>(),HashSet::from([31,90]));
 assert_eq!(d.get_all(&list,0).unwrap().iter().map(|(v,_)|v.to_i64().unwrap()).collect::<HashSet<_>>(),HashSet::from([41,80]));
 assert_eq!(d.get(&list,1).unwrap().unwrap().0.to_i64(),Some(20));
 let now=history(&d); assert_eq!(now.len(),old.len()+1); assert!(old.is_subset(&now));
 assert_eq!(d.get_at(ROOT,"n",&past).unwrap().unwrap().0.to_i64(),Some(12));
 assert_eq!(d.get_at(&list,0,&past).unwrap().unwrap().0.to_i64(),Some(10));
}
fn forked() -> (Quorvella,ChangeHash,ChangeHash,ChangeHash) {
 let mut d=Quorvella::new();
 {let mut t=d.transaction(); t.put(ROOT,"root",11_i64).unwrap(); t.commit();}
 let root=d.get_heads()[0]; let mut other=d.fork();
 let l={let mut t=d.transaction(); t.put(ROOT,"left",22_i64).unwrap(); t.commit().0.unwrap()};
 let r={let mut t=other.transaction(); t.put(ROOT,"right",33_i64).unwrap(); t.commit().0.unwrap()};
 d.merge(&mut other).unwrap(); (d,root,l,r)
}
fn branch() {
 let (mut d,root,l,r)=forked();
 let h={let mut t=d.transaction_at(PatchLog::null(),&[l]).unwrap();
  t.put(ROOT,"branch",44_i64).unwrap(); t.commit().0.unwrap()};
 assert!(![root,l,r].contains(&h)); assert_eq!(heads(&d),HashSet::from([r,h]));
 assert_eq!(d.length_at(ROOT,&[h]),3);
 for (k,v) in [("root",11),("left",22),("branch",44)] {
  assert_eq!(d.get_at(ROOT,k,&[h]).unwrap().unwrap().0.to_i64(),Some(v));
  assert_eq!(d.get(ROOT,k).unwrap().unwrap().0.to_i64(),Some(v));
 }
 assert!(d.get_at(ROOT,"right",&[h]).unwrap().is_none());
 assert_eq!(d.get(ROOT,"right").unwrap().unwrap().0.to_i64(),Some(33));
 let combined=d.get_heads();
 let next={let mut t=d.transaction_at(PatchLog::null(),&combined).unwrap();
  t.put(ROOT,"final",55_i64).unwrap(); t.commit().0.unwrap()};
 assert_eq!(heads(&d),HashSet::from([next])); assert_eq!(d.length_at(ROOT,&[next]),5);
 assert_eq!(d.get_at(ROOT,"final",&[next]).unwrap().unwrap().0.to_i64(),Some(55));
}
fn noop() {
 let (mut d,root,l,_)=forked(); let before=heads(&d); let old=history(&d);
 for scope in [vec![root],vec![l],d.get_heads()] {
  let t=d.transaction_at(PatchLog::null(),&scope).unwrap();
  assert_eq!(t.get(ROOT,"root").unwrap().unwrap().0.to_i64(),Some(11));
  assert!(t.commit().0.is_none()); assert_eq!(heads(&d),before); assert_eq!(history(&d),old);
  assert_eq!(d.length(ROOT),3);
  for (k,v) in [("root",11),("left",22),("right",33)] {
   assert_eq!(d.get(ROOT,k).unwrap().unwrap().0.to_i64(),Some(v));
  }
 }
 let mut empty=Quorvella::new();
 assert!(empty.transaction_at(PatchLog::null(),&[]).unwrap().commit().0.is_none());
 assert!(empty.get_heads().is_empty()); assert!(empty.get_changes(&[]).is_empty());
 assert_eq!(empty.length(ROOT),0);
}
'''
