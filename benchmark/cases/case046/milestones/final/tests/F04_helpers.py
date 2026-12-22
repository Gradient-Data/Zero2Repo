# feature: F04
from F00_probes import write_rust_probe, run_probe
"""Concurrent-assignment fixture and native inconsistent-history observation."""
from pathlib import Path
import tempfile
from _helpers import run_native

CONFLICT_PAIR = '''
function conflictPair(leftTime=100,rightTime=200) {
  const base=A.from({key:0,list:[0]},{actor:"aa"});
  let left=A.clone(base,{actor:"bb"}), right=A.clone(base,{actor:"cc"});
  left=A.change(left,{time:leftTime},x=>{x.key=17; x.list[0]=31});
  right=A.change(right,{time:rightTime},x=>{x.key=29; x.list[0]=43});
  const forward=A.merge(A.clone(left),right);
  const backward=A.merge(A.clone(right),left);
  return {left,right,forward,backward};
}
'''


def check_inconsistent_history():
    dependencies = Path.cwd() / "rust/target/debug/deps"
    libraries = list(dependencies.glob("libquorvella-*.rlib"))
    assert len(libraries) == 1, f"Expected one built library: {libraries}"
    with tempfile.TemporaryDirectory(prefix="F04-native-") as directory:
        source = Path(directory) / "probe.rs"
        write_rust_probe(source, INCONSISTENT_HISTORY)
        executable = Path(directory) / "probe"
        result = run_native(["rustc", "--edition=2021", str(source), "--extern",
                             f"quorvella={libraries[0]}", "-L", f"dependency={dependencies}",
                             "-o", str(executable)], timeout=120)
        assert result.returncode == 0, result.text("stderr")
        result = run_probe([str(executable)])
        assert result.returncode == 0, result.text("stderr")


INCONSISTENT_HISTORY = r'''
use quorvella::{AutoCommit, ActorId, ReadDoc, QuorvellaError, ROOT};
use quorvella::transaction::Transactable;
fn main() {
 let actor=ActorId::from(vec![0xbb]);
 let mut base=AutoCommit::new().with_actor(ActorId::from(vec![0xaa]));
 base.put(ROOT,"seed",7_i64).unwrap(); base.commit();
 let mut left=base.fork().with_actor(actor.clone());
 let mut right=base.fork().with_actor(actor.clone());
 left.put(ROOT,"value",17_i64).unwrap(); left.commit();
 right.put(ROOT,"value",29_i64).unwrap(); right.commit();
 assert_eq!(left.get(ROOT,"value").unwrap().unwrap().0.to_i64(),Some(17));
 assert_eq!(right.get(ROOT,"value").unwrap().unwrap().0.to_i64(),Some(29));
 let changes=right.get_changes(&base.get_heads());
 let mut valid=base.fork(); valid.apply_changes(changes.clone()).unwrap();
 assert_eq!(valid.get(ROOT,"value").unwrap().unwrap().0.to_i64(),Some(29));
 let mut receiver=left.clone();
 assert!(matches!(receiver.merge(&mut right),Err(QuorvellaError::DuplicateSeqNumber(1,a)) if a==actor));
 assert!(matches!(left.apply_changes(changes),Err(QuorvellaError::DuplicateSeqNumber(1,a)) if a==actor));
}
'''
