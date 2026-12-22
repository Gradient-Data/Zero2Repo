# feature: F02
from F00_probes import write_rust_probe, run_probe
"""Native public API probes for local changes."""
from functools import lru_cache
from pathlib import Path
import tempfile
from _helpers import run_native


@lru_cache(maxsize=1)
def _local_executable():
    dependencies = Path.cwd() / "rust/target/debug/deps"
    libraries = list(dependencies.glob("libquorvella-*.rlib"))
    assert len(libraries) == 1, f"Expected one built library: {libraries}"
    directory = Path(tempfile.mkdtemp(prefix="F02-native-"))
    source = directory / "probe.rs"
    write_rust_probe(source, LOCAL_SOURCE)
    executable = directory / "probe"
    result = run_native(["rustc", "--edition=2021", str(source), "--extern",
                         f"quorvella={libraries[0]}", "-L", f"dependency={dependencies}",
                         "-o", str(executable)], timeout=120)
    assert result.returncode == 0, result.text("stderr")
    return executable


def check_local_native(scenario):
    result = run_probe([str(_local_executable()), scenario])
    assert result.returncode == 0, result.text("stderr")


LOCAL_SOURCE = r'''
use quorvella::{AutoCommit, Quorvella, ActorId, Author, ReadDoc, ObjType, QuorvellaError, ROOT};
use quorvella::transaction::{Transactable, CommitOptions};
fn main() {
 match std::env::args().nth(1).unwrap().as_str() {
 "group" => group(), "absent" => absent(), "positions" => positions(),
 "rollback" => rollback(), "noop" => noop(), "actors" => actors(),
 "authors" => authors(), "metadata" => metadata(), "invalid" => invalid(),
 _ => panic!("unknown scenario")
 }
}
fn group() {
 let mut d = Quorvella::new();
 {
 let mut t = d.transaction();
 t.put(ROOT,"gone",1_i64).unwrap(); t.delete(ROOT,"gone").unwrap();
 t.put(ROOT,"n",7_i64).unwrap();
 let n = t.get(ROOT,"n").unwrap().unwrap().0.to_i64().unwrap();
 assert_eq!(n,7); t.put(ROOT,"n",n+6).unwrap();
 let l = t.put_object(ROOT,"list",ObjType::List).unwrap();
 t.insert(&l,0,n).unwrap(); t.insert(&l,1,20_i64).unwrap();
 let v = t.get(&l,0).unwrap().unwrap().0.to_i64().unwrap();
 t.put(&l,1,v+1).unwrap(); t.insert(&l,0,3_i64).unwrap(); t.delete(&l,1).unwrap();
 assert_eq!(t.get(&l,1).unwrap().unwrap().0.to_i64(),Some(8));
 let old = t.put_object(ROOT,"map",ObjType::Map).unwrap(); t.put(&old,"old",1_i64).unwrap();
 let new = t.put_object(ROOT,"map",ObjType::Map).unwrap(); t.put(&new,"fresh",13_i64).unwrap();
 assert!(t.get(&new,"old").unwrap().is_none());
 assert!(t.commit().0.is_some());
 }
 assert_eq!(d.get_changes(&[]).len(),1);
 assert_eq!(d.get(ROOT,"n").unwrap().unwrap().0.to_i64(),Some(13));
 assert!(d.get(ROOT,"gone").unwrap().is_none());
 let m=d.get(ROOT,"map").unwrap().unwrap().1;
 assert_eq!(d.length(&m),1); assert_eq!(d.get(&m,"fresh").unwrap().unwrap().0.to_i64(),Some(13));
 let l=d.get(ROOT,"list").unwrap().unwrap().1;
 assert_eq!(d.list_range(&l,..).map(|x| quorvella::Value::from(x.value).to_i64().unwrap()).collect::<Vec<_>>(),vec![3,8]);
 // Automatic transactions group pending edits until commit as well.
 let mut a=AutoCommit::new(); a.put(ROOT,"x",2_i64).unwrap();
 let x=a.get(ROOT,"x").unwrap().unwrap().0.to_i64().unwrap();
 a.put(ROOT,"y",x+3).unwrap(); a.commit();
 assert_eq!(a.get_changes(&[]).len(),1);
 assert_eq!(a.get(ROOT,"y").unwrap().unwrap().0.to_i64(),Some(5));
}
fn absent() {
 let mut d=AutoCommit::new(); d.put(ROOT,"keep",17_i64).unwrap(); d.commit();
 d.delete(ROOT,"missing").unwrap(); d.commit();
 assert_eq!(d.length(ROOT),1); assert_eq!(d.get(ROOT,"keep").unwrap().unwrap().0.to_i64(),Some(17));
}
fn positions() {
 let mut d=AutoCommit::new(); let l=d.put_object(ROOT,"list",ObjType::List).unwrap();
 d.insert(&l,0,10_i64).unwrap(); let child=d.insert_object(&l,1,ObjType::Map).unwrap();
 d.put(&child,"n",20_i64).unwrap(); d.insert(&l,2,30_i64).unwrap(); d.commit();
 d.delete(&l,0).unwrap(); d.commit();
 assert_eq!(d.length(&l),2); assert_eq!(d.get(&l,0).unwrap().unwrap().1,child);
 assert_eq!(d.get(&l,1).unwrap().unwrap().0.to_i64(),Some(30));
 assert_eq!(d.get(&child,"n").unwrap().unwrap().0.to_i64(),Some(20));
}
fn rollback() {
 let mut d=Quorvella::new();
 {let mut t=d.transaction(); t.put(ROOT,"n",5_i64).unwrap(); t.commit();}
 let history=d.get_changes(&[]).iter().map(|c|c.hash()).collect::<Vec<_>>();
 {let mut t=d.transaction(); t.put(ROOT,"n",90_i64).unwrap(); let l=t.put_object(ROOT,"new",ObjType::List).unwrap(); t.insert(&l,0,7_i64).unwrap(); t.rollback();}
 assert_eq!(d.get(ROOT,"n").unwrap().unwrap().0.to_i64(),Some(5)); assert_eq!(d.length(ROOT),1);
 assert_eq!(d.get_changes(&[]).iter().map(|c|c.hash()).collect::<Vec<_>>(),history);
 {let mut t=d.transaction(); t.put(ROOT,"n",6_i64).unwrap(); t.commit();}
 assert_eq!(d.get(ROOT,"n").unwrap().unwrap().0.to_i64(),Some(6));
}
fn noop() {
 let mut d=AutoCommit::new(); d.put(ROOT,"n",5_i64).unwrap(); d.commit();
 let heads=d.get_heads(); assert!(d.commit().is_none());
 d.put(ROOT,"n",5_i64).unwrap(); assert!(d.commit().is_none()); assert_eq!(d.get_heads(),heads);
 let h=d.empty_change(CommitOptions::default()); assert!(!heads.contains(&h));
 assert_eq!(d.get_changes(&[]).len(),2); assert_eq!(d.length(ROOT),1);
 assert_eq!(d.get(ROOT,"n").unwrap().unwrap().0.to_i64(),Some(5));
 let mut explicit=Quorvella::new(); assert!(explicit.transaction().commit().0.is_none()); assert!(explicit.get_changes(&[]).is_empty());
}
fn actors() {
 let a=AutoCommit::new(); let b=AutoCommit::new(); assert_ne!(a.get_actor(),b.get_actor());
 let actor=ActorId::from(vec![0xaa,0xbb]); let mut d=AutoCommit::new().with_actor(actor.clone());
 assert_eq!(d.get_actor(),&actor); d.put(ROOT,"n",1_i64).unwrap(); d.commit();
 assert_eq!(d.get_last_local_change().unwrap().actor_id(),&actor);
 assert!(d.get_author_for_actor(&actor).is_none()); assert!(d.get_authors().is_empty());
 let author=Author::from(vec![1,2,3]); d.set_author(Some(author.clone()));
 d.put(ROOT,"n",2_i64).unwrap(); d.commit(); let active=d.get_actor().clone();
 assert_eq!(d.get_author(),Some(&author)); assert_eq!(d.get_authors(),&[author.clone()]);
 assert_eq!(d.get_actors_for_author(&author),vec![active.clone()]);
 assert_eq!(d.get_author_for_actor(&active),Some(author.as_borrowed()));
 assert!(d.get_author_for_actor(&actor).is_none());
}
fn authors() {
 let mut d=AutoCommit::new();
 let one=Author::from(vec![1,1]); let two=Author::from(vec![2,2]);
 d.set_author(Some(one.clone())); d.put(ROOT,"n",1_i64).unwrap(); d.commit();
 let a=d.get_actor().clone(); let h=d.get_heads()[0];
 d.set_author(Some(one.clone())); assert_eq!(d.get_actor(),&a);
 d.put(ROOT,"n",2_i64).unwrap(); d.commit();
 assert_eq!(d.get_last_local_change().unwrap().actor_id(),&a);
 d.set_author(Some(two.clone())); let b=d.get_actor().clone(); assert_ne!(a,b);
 d.put(ROOT,"n",3_i64).unwrap(); d.commit();
 assert_eq!(d.get_last_local_change().unwrap().actor_id(),&b);
 assert_eq!(d.get_author_for_actor(&a),Some(one.as_borrowed()));
 assert_eq!(d.get_author_for_actor(&b),Some(two.as_borrowed()));
 let old=d.get_change_by_hash(&h).unwrap(); assert_eq!(old.actor_id(),&a); assert_eq!(old.author(),Some(one));
 d.set_author(Some(two)); assert_eq!(d.get_actor(),&b);
 d.set_author(None); assert_ne!(d.get_actor(),&b); d.put(ROOT,"n",4_i64).unwrap(); d.commit();
 assert!(d.get_author_for_actor(d.get_actor()).is_none());
}
fn metadata() {
 let mut d=AutoCommit::new(); d.put(ROOT,"n",1_i64).unwrap(); d.commit();
 assert_eq!(d.get_last_local_change().unwrap().timestamp(),0);
 d.put(ROOT,"n",2_i64).unwrap(); d.commit_with(CommitOptions::default().with_message("dated").with_time(1234567));
 let c=d.get_last_local_change().unwrap(); assert_eq!(c.message(),Some("dated")); assert_eq!(c.timestamp(),1234567);
 d.empty_change(CommitOptions::default().with_message("empty").with_time(-1234));
 let c=d.get_last_local_change().unwrap(); assert_eq!(c.message(),Some("empty")); assert_eq!(c.timestamp(),-1234);
 let mut e=Quorvella::new(); let mut t=e.transaction(); t.put(ROOT,"x",1_i64).unwrap();
 let h=t.commit_with(CommitOptions::default().with_message("explicit").with_time(7654321)).0.unwrap();
 let c=e.get_change_by_hash(&h).unwrap(); assert_eq!(c.timestamp(),7654321); assert_eq!(c.message(),Some("explicit"));
}
fn invalid() {
 let mut d=AutoCommit::new(); let l=d.put_object(ROOT,"list",ObjType::List).unwrap();
 d.insert(&l,0,7_i64).unwrap(); let m=d.put_object(ROOT,"map",ObjType::Map).unwrap(); d.put(&m,"x",8_i64).unwrap();
 let text=d.put_object(ROOT,"text",ObjType::Text).unwrap(); d.splice_text(&text,0,0,"abc").unwrap(); d.commit();
 assert_eq!(d.put(&l,"key",9_i64),Err(QuorvellaError::InvalidOp(ObjType::List)));
 assert_eq!(d.put(&text,"key",9_i64),Err(QuorvellaError::InvalidOp(ObjType::Text)));
 assert_eq!(d.insert(&m,0,9_i64),Err(QuorvellaError::InvalidOp(ObjType::Map)));
 let mut other=AutoCommit::new(); let missing=other.put_object(ROOT,"foreign",ObjType::Map).unwrap();
 assert!(matches!(d.put(&missing,"x",1_i64),Err(QuorvellaError::InvalidObjId(_))));
 assert_eq!(d.get(&l,0).unwrap().unwrap().0.to_i64(),Some(7));
 assert_eq!(d.get(&m,"x").unwrap().unwrap().0.to_i64(),Some(8));
}
'''
