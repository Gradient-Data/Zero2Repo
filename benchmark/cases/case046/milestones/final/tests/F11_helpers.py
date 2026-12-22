# feature: F11
from F00_probes import write_rust_probe, run_probe
"""Change-chain fixture and public native batch-refusal probe."""
from pathlib import Path
import tempfile
from _helpers import run_native

EXCHANGE_CHAIN = '''
function exchangeChain() {
  let doc=A.change(A.init({actor:"aa"}),x=>{x.items=[10]; x.count=new A.Counter(0)});
  const changes=[A.getLastLocalChange(doc)], hashes=[A.getHeads(doc)[0]];
  doc=A.change(doc,x=>{x.items.push(20); x.count.increment(3)});
  changes.push(A.getLastLocalChange(doc)); hashes.push(A.getHeads(doc)[0]);
  doc=A.change(doc,x=>{x.items.push(30); x.count.increment(4)});
  changes.push(A.getLastLocalChange(doc)); hashes.push(A.getHeads(doc)[0]);
  return {changes,hashes};
}
'''


def check_exchange_batch():
    dependencies = Path.cwd() / "rust/target/debug/deps"
    libraries = list(dependencies.glob("libquorvella-*.rlib"))
    assert len(libraries) == 1, f"Expected one built library: {libraries}"
    with tempfile.TemporaryDirectory(prefix="F11-native-") as directory:
        source = Path(directory) / "probe.rs"
        write_rust_probe(source, EXCHANGE_BATCH_SOURCE)
        executable = Path(directory) / "probe"
        result = run_native(["rustc", "--edition=2021", str(source), "--extern",
                             f"quorvella={libraries[0]}", "-L", f"dependency={dependencies}",
                             "-o", str(executable)], timeout=120)
        assert result.returncode == 0, result.text("stderr")
        result = run_probe([str(executable)])
        assert result.returncode == 0, result.text("stderr")


EXCHANGE_BATCH_SOURCE = r'''
use quorvella::{AutoCommit, ActorId, QuorvellaError, ReadDoc, ROOT};
use quorvella::transaction::Transactable;
fn main() {
 let mut base=AutoCommit::new().with_actor(ActorId::from(vec![0xaa]));
 base.put(ROOT,"seed",7_i64).unwrap(); base.commit();
 let h=base.get_heads();
 let actor=ActorId::from(vec![0xbb]);
 let mut left=base.fork().with_actor(actor.clone());
 left.put(ROOT,"left",17_i64).unwrap(); left.commit();
 let l=left.get_changes(&h).pop().unwrap();
 let mut right=base.fork().with_actor(actor.clone());
 right.put(ROOT,"right",29_i64).unwrap(); right.commit();
 let r=right.get_changes(&h).pop().unwrap();
 let mut unrelated=base.fork().with_actor(ActorId::from(vec![0xcc]));
 unrelated.put(ROOT,"unrelated",41_i64).unwrap(); unrelated.commit();
 let u=unrelated.get_changes(&h).pop().unwrap();
 // Each new member is valid on its own; both writer collisions are tested:
 // against existing history and wholly inside the incoming group.
 for c in [&l,&r,&u] {
   let mut valid=base.clone(); valid.apply_changes([c.clone()]).unwrap();
   assert!(valid.get_change_by_hash(&c.hash()).is_some());
 }
 for existing in [false,true] {
   for reverse in [false,true] {
     let mut receiver=base.clone();
     if existing { receiver.apply_changes([l.clone()]).unwrap(); }
     let before=receiver.get_heads();
     let mut batch=if existing { vec![u.clone(),r.clone()] } else { vec![u.clone(),l.clone(),r.clone()] };
     if reverse { batch.reverse(); }
     assert!(matches!(receiver.apply_changes_batch(batch),
       Err(QuorvellaError::DuplicateSeqNumber(1,a)) if a==actor));
     assert_eq!(receiver.get_heads(),before);
     assert_eq!(receiver.get_changes(&[]).len(),if existing {2} else {1});
     assert!(receiver.get_change_by_hash(&u.hash()).is_none());
     assert!(receiver.get_change_by_hash(&r.hash()).is_none());
     assert_eq!(receiver.get_change_by_hash(&l.hash()).is_some(),existing);
     assert_eq!(receiver.get(ROOT,"seed").unwrap().unwrap().0.to_i64(),Some(7));
     assert!(receiver.get(ROOT,"unrelated").unwrap().is_none());
     assert!(receiver.get(ROOT,"right").unwrap().is_none());
     assert_eq!(receiver.get(ROOT,"left").unwrap().map(|(v,_)|v.to_i64().unwrap()),if existing {Some(17)} else {None});
   }
 }
}
'''
