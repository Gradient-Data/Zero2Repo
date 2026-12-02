# feature: F06
from F00_probes import write_rust_probe, run_probe
"""Public Rust counter probes; JavaScript probes reuse F01's runner."""
from functools import lru_cache
from pathlib import Path
import tempfile
from _helpers import run_native


@lru_cache(maxsize=1)
def _counter_executable():
    dependencies = Path.cwd() / "rust/target/debug/deps"
    libraries = list(dependencies.glob("libquorvella-*.rlib"))
    assert len(libraries) == 1, f"Expected one built library: {libraries}"
    directory = Path(tempfile.mkdtemp(prefix="F06-native-"))
    source = directory / "probe.rs"
    write_rust_probe(source, COUNTER_SOURCE)
    executable = directory / "probe"
    result = run_native(["rustc", "--edition=2021", str(source), "--extern",
                         f"quorvella={libraries[0]}", "-L", f"dependency={dependencies}",
                         "-o", str(executable)], timeout=120)
    assert result.returncode == 0, result.text("stderr")
    return executable


def check_counter_native(scenario):
    result = run_probe([str(_counter_executable()), scenario])
    assert result.returncode == 0, result.text("stderr")


COUNTER_SOURCE = r'''
use quorvella::{AutoCommit, ReadDoc, ScalarValue as S, ObjType, QuorvellaError, ActorId, ROOT};
use quorvella::transaction::Transactable;
fn main() {
 let mut d=AutoCommit::new().with_actor(ActorId::from(vec![1]));
 let list=d.put_object(ROOT,"items",ObjType::List).unwrap();
 match std::env::args().nth(1).unwrap().as_str() {
 "concurrent" => {
  // Exact arithmetic beyond floating-point integer precision, near both i64
  // edges, with overlapping histories and every intermediate total in range.
  for start in [i64::MAX-1000,i64::MIN+1000,9_007_199_254_740_993] {
   let mut base=AutoCommit::new().with_actor(ActorId::from(vec![1]));
   let items=base.put_object(ROOT,"items",ObjType::List).unwrap();
   base.put(ROOT,"n",S::counter(start)).unwrap();
   base.insert(&items,0,S::counter(start)).unwrap();base.commit();
   let mut a=base.fork().with_actor(ActorId::from(vec![2]));
   let mut b=base.fork().with_actor(ActorId::from(vec![3]));
   a.increment(ROOT,"n",17).unwrap();a.increment(&items,0,-19).unwrap();a.commit();
   b.increment(ROOT,"n",-31).unwrap();b.increment(&items,0,23).unwrap();b.commit();
   let mut shared=base.fork();shared.merge(&mut a).unwrap();shared.merge(&mut b).unwrap();
   let mut left=shared.fork();let mut right=shared.fork();
   left.increment(ROOT,"n",43).unwrap();left.increment(&items,0,-29).unwrap();left.commit();
   right.increment(ROOT,"n",-7).unwrap();right.increment(&items,0,11).unwrap();right.commit();
   left.merge(&mut right).unwrap();
   for _ in 0..3 {
    assert_eq!(left.get(ROOT,"n").unwrap().unwrap().0.to_i64(),Some(start+22));
    assert_eq!(left.get(&items,0).unwrap().unwrap().0.to_i64(),Some(start-14));
    left.merge(&mut shared).unwrap();left.merge(&mut a).unwrap();left.merge(&mut right).unwrap();
   }
  }
 },
 "local" => {
  d.put(ROOT,"n",S::counter(-15)).unwrap();
  d.insert(&list,0,S::counter(40)).unwrap();
  assert_eq!(d.get(ROOT,"n").unwrap().unwrap().0.to_i64(),Some(-15));
  assert_eq!(d.get(&list,0).unwrap().unwrap().0.to_i64(),Some(40));
  d.increment(ROOT,"n",21).unwrap(); d.increment(&list,0,-53).unwrap();
  assert_eq!(d.get(ROOT,"n").unwrap().unwrap().0.to_i64(),Some(6));
  assert_eq!(d.get(&list,0).unwrap().unwrap().0.to_i64(),Some(-13));
 },
 "missing" => {
  assert!(matches!(d.increment(ROOT,"absent",7),Err(QuorvellaError::MissingCounter)));
  d.put(ROOT,"n","plain").unwrap(); d.insert(&list,0,"plain").unwrap();
  assert!(matches!(d.increment(ROOT,"n",7),Err(QuorvellaError::MissingCounter)));
  assert!(matches!(d.increment(&list,0,7),Err(QuorvellaError::MissingCounter)));
  assert_eq!(d.get(ROOT,"n").unwrap().unwrap().0.to_str(),Some("plain"));
  assert_eq!(d.get(&list,0).unwrap().unwrap().0.to_str(),Some("plain"));
  d.commit(); let mut other=d.fork().with_actor(ActorId::from(vec![2]));
  d.put(ROOT,"n",S::counter(23)).unwrap(); d.put(&list,0,S::counter(-11)).unwrap();
  other.put(ROOT,"n","other").unwrap(); other.put(&list,0,"other").unwrap();
  d.merge(&mut other).unwrap();
  assert_eq!(d.get_all(ROOT,"n").unwrap().len(),2);
  assert_eq!(d.get_all(&list,0).unwrap().len(),2);
  d.increment(ROOT,"n",8).unwrap(); d.increment(&list,0,-6).unwrap();
  for (obj,prop,expected) in [(&ROOT,quorvella::Prop::from("n"),31),(&list,quorvella::Prop::from(0usize),-17)] {
   let values=d.get_all(obj,prop).unwrap();
   assert_eq!(values.iter().filter_map(|(v,_)|v.to_i64()).collect::<Vec<_>>(),vec![expected]);
  }
 },
 _=>panic!("unknown scenario")
 }
}
'''
