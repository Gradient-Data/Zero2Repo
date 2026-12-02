# feature: F03
from F00_probes import write_rust_probe, run_probe
"""Public native revision probes and a reusable concurrent JavaScript history."""
from functools import lru_cache
from pathlib import Path
import tempfile
from _helpers import run_native


@lru_cache(maxsize=1)
def _revision_executable():
    dependencies = Path.cwd() / "rust/target/debug/deps"
    libraries = list(dependencies.glob("libquorvella-*.rlib"))
    assert len(libraries) == 1, f"Expected one built library: {libraries}"
    directory = Path(tempfile.mkdtemp(prefix="F03-native-"))
    source = directory / "probe.rs"
    write_rust_probe(source, REVISION_SOURCE)
    executable = directory / "probe"
    result = run_native(["rustc", "--edition=2021", str(source), "--extern",
                         f"quorvella={libraries[0]}", "-L", f"dependency={dependencies}",
                         "-o", str(executable)], timeout=120)
    assert result.returncode == 0, result.text("stderr")
    return executable


def check_revision_native(scenario):
    result = run_probe([str(_revision_executable()), scenario])
    assert result.returncode == 0, result.text("stderr")


CONCURRENT_HISTORY = '''
function concurrentHistory() {
  let base = A.change(A.init({actor:"aa"}),{message:"root",time:101},x => {x.root=11});
  const root = A.getHeads(base)[0];
  let right = A.clone(base,{actor:"bb"});
  let left = A.change(base,{message:"left",time:202},x => {x.left=22});
  right = A.change(right,{message:"right",time:303},x => {x.right=33});
  const l = A.getHeads(left)[0], r = A.getHeads(right)[0];
  const joined = A.merge(left,right);
  return {joined, root, l, r, expected:new Map([
    [root,{actor:"aa",message:"root",time:101,deps:[],key:"root",value:11}],
    [l,{actor:"aa",message:"left",time:202,deps:[root],key:"left",value:22}],
    [r,{actor:"bb",message:"right",time:303,deps:[root],key:"right",value:33}]
  ])};
}
'''


REVISION_SOURCE = r'''
use quorvella::{AutoCommit, ActorId, ReadDoc, ObjType, QuorvellaError, ROOT};
use quorvella::transaction::Transactable;
fn main() {
 match std::env::args().nth(1).unwrap().as_str() {
 "reads" => reads(), "branches" => branches(), "unknown" => unknown(),
 _ => panic!("unknown scenario")
 }
}
fn reads() {
 let mut d=AutoCommit::new();
 let map=d.put_object(ROOT,"map",ObjType::Map).unwrap();
 let list=d.put_object(&map,"list",ObjType::List).unwrap();
 d.insert(&list,0,17_i64).unwrap(); d.insert(&list,1,29_i64).unwrap();
 d.put(&map,"gone",41_i64).unwrap(); d.commit(); let h=d.get_heads();
 for round in 0..2 {
   if round==0 {
     d.put(&list,0,88_i64).unwrap(); d.delete(&map,"gone").unwrap();
     d.put_object(ROOT,"map",ObjType::Map).unwrap(); d.commit();
   } else { d.delete(ROOT,"map").unwrap(); d.put(ROOT,"later",99_i64).unwrap(); d.commit(); }
   assert_eq!(d.get_at(ROOT,"map",&h).unwrap().unwrap().1,map);
   assert_eq!(d.get_at(&map,"list",&h).unwrap().unwrap().1,list);
   assert_eq!(d.get_at(&list,0,&h).unwrap().unwrap().0.to_i64(),Some(17));
   assert_eq!(d.get_at(&list,1,&h).unwrap().unwrap().0.to_i64(),Some(29));
   assert_eq!(d.length_at(&list,&h),2);
   assert_eq!(d.get_at(&map,"gone",&h).unwrap().unwrap().0.to_i64(),Some(41));
   assert_eq!(d.length_at(ROOT,&[]),0);
   assert!(d.get_at(ROOT,"map",&[]).unwrap().is_none());
 }
}
fn branches() {
 let mut d=AutoCommit::new().with_actor(ActorId::from(vec![0xaa]));
 d.put(ROOT,"n",10_i64).unwrap(); d.commit(); let old=d.get_heads();
 d.put(ROOT,"n",20_i64).unwrap(); d.commit(); let current=d.get_heads();
 let history=d.get_changes(&[]).iter().map(|c|c.hash()).collect::<Vec<_>>();
 let source_actor=d.get_actor().clone();
 let mut live=d.fork(); let mut past=d.fork_at(&old).unwrap();
 assert_ne!(live.get_actor(),&source_actor); assert_ne!(past.get_actor(),&source_actor);
 assert_ne!(live.get_actor(),past.get_actor());
 let supplied=ActorId::from(vec![0xcc]);
 let mut chosen=d.fork_at(&old).unwrap().with_actor(supplied.clone());
 assert_eq!(chosen.get_actor(),&supplied);
 for (branch,value,heads,count) in [(&mut live,20_i64,&current,2),(&mut past,10,&old,1),(&mut chosen,10,&old,1)] {
   assert_eq!(branch.get(ROOT,"n").unwrap().unwrap().0.to_i64(),Some(value));
   assert_eq!(&branch.get_heads(),heads);
   assert_eq!(branch.get_changes(&[]).len(),count);
   branch.put(ROOT,"n",value+7).unwrap(); branch.commit();
   assert_eq!(branch.get(ROOT,"n").unwrap().unwrap().0.to_i64(),Some(value+7));
   assert_eq!(d.get(ROOT,"n").unwrap().unwrap().0.to_i64(),Some(20));
 }
 d.put(ROOT,"original",31_i64).unwrap(); d.commit();
 for branch in [&live,&past,&chosen] { assert!(branch.get(ROOT,"original").unwrap().is_none()); }
 assert_eq!(d.get_changes(&[]).iter().take(2).map(|c|c.hash()).collect::<Vec<_>>(),history);
 let mut empty=d.fork_at(&[]).unwrap(); assert_eq!(empty.length(ROOT),0);
 assert!(empty.get_heads().is_empty()); assert!(empty.get_changes(&[]).is_empty());
 empty.put(ROOT,"fresh",42_i64).unwrap(); empty.commit();
 assert_eq!(empty.get(ROOT,"fresh").unwrap().unwrap().0.to_i64(),Some(42));
 assert!(d.get(ROOT,"fresh").unwrap().is_none());
}
fn unknown() {
 let mut d=AutoCommit::new(); d.put(ROOT,"n",7_i64).unwrap(); d.commit();
 let heads=d.get_heads(); let mut foreign=AutoCommit::new();
 foreign.put(ROOT,"foreign",9_i64).unwrap(); foreign.commit(); let h=foreign.get_heads()[0];
 assert!(matches!(d.fork_at(&[h]),Err(QuorvellaError::InvalidHash(hash)) if hash==h));
 assert!(matches!(d.fork_at(&[heads[0],h]),Err(QuorvellaError::InvalidHash(hash)) if hash==h));
 assert_eq!(d.get_heads(),heads); assert_eq!(d.get(ROOT,"n").unwrap().unwrap().0.to_i64(),Some(7));
 let fork=d.fork_at(&heads).unwrap(); assert_eq!(fork.get(ROOT,"n").unwrap().unwrap().0.to_i64(),Some(7));
}
'''
