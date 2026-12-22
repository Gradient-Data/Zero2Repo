# feature: F12
from F00_probes import write_rust_probe, run_probe, completed_probe
"""Native storage probes and fresh-process artifact consumption."""
from functools import lru_cache
from pathlib import Path
import tempfile
from _helpers import run_native, run_fresh_consumer, isolated_workspace


@lru_cache(maxsize=1)
def storage_executable():
    dependencies = Path.cwd() / 'rust/target/debug/deps'
    libraries = list(dependencies.glob('libquorvella-*.rlib'))
    assert len(libraries) == 1, libraries
    directory = Path(tempfile.mkdtemp(prefix='F12-native-'))
    source = directory / 'probe.rs'
    write_rust_probe(source, STORAGE_SOURCE)
    executable = directory / 'probe'
    result = run_native(['rustc', '--edition=2021', str(source), '--extern',
                         f'quorvella={libraries[0]}', '-L', f'dependency={dependencies}',
                         '-o', str(executable)], timeout=120)
    assert result.returncode == 0, result.text('stderr')
    return executable


def check_storage_native(scenario):
    executable = storage_executable()
    if scenario == 'migration':
        result = run_probe([str(executable), scenario])
        assert result.returncode == 0, result.text('stderr')
        return
    with isolated_workspace() as directory:
        result = run_probe([str(executable), scenario, str(directory)])
        assert result.returncode == 0, result.text('stderr')
        artifacts = {p.name: p.read_bytes() for p in directory.iterdir()}
    result = run_fresh_consumer(
        lambda directory: [str(executable), scenario + '-read', str(directory)], artifacts)
    result = completed_probe(result, executable)
    assert result.returncode == 0, result.text('stderr')


STORAGE_SOURCE = r'''
use quorvella::{AutoCommit, ActorId, Author, ReadDoc, ScalarValue as S, ObjType,
 LoadOptions, StringMigration, QuorvellaError, ROOT};
use quorvella::transaction::Transactable;
use std::{fs, path::Path};
fn scalars()->Vec<S> { vec![S::Null,S::Boolean(true),S::Boolean(false),
 S::Str("immutable Ω".into()),S::Bytes(vec![0,255,31]),S::Int(-73),
 S::Int(i64::MIN),S::Int(i64::MAX),S::Uint(u64::MAX),
 S::F64(f64::INFINITY),S::F64(f64::NEG_INFINITY),S::Uint(123),S::F64(13.625),S::Counter(19_i64.into()),S::Timestamp(-123456789)] }
fn check_values(d:&AutoCommit) {
 let list=d.get(ROOT,"list").unwrap().unwrap().1;
 assert_eq!(d.object_type(&list).unwrap(),ObjType::List);
 for (i,s) in scalars().iter().enumerate() {
  assert_eq!(d.get(ROOT,format!("v{i}")).unwrap().unwrap().0.to_scalar(),Some(s));
  assert_eq!(d.get(&list,i).unwrap().unwrap().0.to_scalar(),Some(s));
 }
 let map=d.get(ROOT,"map").unwrap().unwrap().1;
 assert_eq!(d.object_type(&map).unwrap(),ObjType::Map);
 assert_eq!(d.get(&map,"leaf").unwrap().unwrap().0.to_i64(),Some(27));
 let text=d.get(ROOT,"text").unwrap().unwrap().1;
 assert_eq!(d.object_type(&text).unwrap(),ObjType::Text);
 assert_eq!(d.text(&text).unwrap(),"editable 🦀");
 let mut alternatives=d.get_all(ROOT,"conflict").unwrap().iter()
   .map(|(v,_)|v.to_i64().unwrap()).collect::<Vec<_>>();
 alternatives.sort(); assert_eq!(alternatives,vec![17,29]);
}
// The receipt records public identities/metadata before saving, independently
// of the saved artifact; it is test data, not a required product file format.
fn receipt(d:&mut AutoCommit)->String {
 let mut heads=d.get_heads(); heads.sort();
 let mut history=d.get_changes(&[]).iter().map(|c|
   format!("{:?}", (c.hash(), c.actor_id(), c.author(), c.deps(), c.message(), c.timestamp())))
   .collect::<Vec<_>>(); history.sort();
 let ids=["map","list","text"].map(|k|d.get(ROOT,k).unwrap().unwrap().1);
 let mut conflicts=d.get_all(ROOT,"conflict").unwrap().iter()
   .map(|(v,id)| (v.to_i64().unwrap(),id.to_string())).collect::<Vec<_>>(); conflicts.sort();
 let authors=d.get_authors().iter().map(|a| {
   let mut actors=d.get_actors_for_author(a); actors.sort();
   for actor in &actors { assert_eq!(d.get_author_for_actor(actor),Some(a.as_borrowed())); }
   format!("{:?}",(a,actors))
 }).collect::<Vec<_>>();
 format!("{:?}",(heads,history,ids,conflicts,authors))
}
fn main() {
 let args=std::env::args().collect::<Vec<_>>();
 if args[1]=="migration" { migration(); return; }
 let dir=Path::new(&args[2]);
 match args[1].as_str() {
 "full"=>{
  let mut empty=AutoCommit::new(); fs::write(dir.join("empty"),empty.save()).unwrap();
  let mut d=AutoCommit::new(); d.set_author(Some(Author::from(vec![3,7,9])));
  let list=d.put_object(ROOT,"list",ObjType::List).unwrap();
  for (i,s) in scalars().into_iter().enumerate() {
   d.put(ROOT,format!("v{i}"),s.clone()).unwrap(); d.insert(&list,i,s).unwrap();
  }
  let map=d.put_object(ROOT,"map",ObjType::Map).unwrap(); d.put(&map,"leaf",27_i64).unwrap();
  let text=d.put_object(ROOT,"text",ObjType::Text).unwrap(); d.splice_text(&text,0,0,"editable 🦀").unwrap();
  d.put(ROOT,"conflict",0_i64).unwrap(); d.commit();
  let root=d.get_heads(); fs::write(dir.join("root"),root[0].to_string()).unwrap();
  let mut other=d.fork().with_actor(ActorId::from(vec![0xbb]));
  d.put(ROOT,"conflict",17_i64).unwrap(); d.commit();
  other.put(ROOT,"conflict",29_i64).unwrap(); other.commit(); d.merge(&mut other).unwrap();
  check_values(&d); assert_eq!(d.get_changes(&[]).len(),3);
  assert_eq!(d.get_authors(),&[Author::from(vec![3,7,9])]);
  fs::write(dir.join("receipt"),receipt(&mut d)).unwrap(); fs::write(dir.join("doc"),d.save()).unwrap();
 },
 "full-read"=>{
  let mut empty=AutoCommit::load(&fs::read(dir.join("empty")).unwrap()).unwrap();
  assert_eq!(empty.length(ROOT),0); assert!(empty.get_heads().is_empty());
  let mut d=AutoCommit::load(&fs::read(dir.join("doc")).unwrap()).unwrap();
  check_values(&d); assert_eq!(d.get_changes(&[]).len(),3);
  assert_eq!(receipt(&mut d),fs::read_to_string(dir.join("receipt")).unwrap());
  let root=fs::read_to_string(dir.join("root")).unwrap().parse().unwrap();
  let old=d.fork_at(&[root]).unwrap();
  assert_eq!(old.get(ROOT,"conflict").unwrap().unwrap().0.to_i64(),Some(0));
  let mut remote=d.fork(); d.put(ROOT,"local",41_i64).unwrap(); d.commit();
  remote.put(ROOT,"remote",53_i64).unwrap(); remote.commit(); d.merge(&mut remote).unwrap();
  assert_eq!(d.get(ROOT,"local").unwrap().unwrap().0.to_i64(),Some(41));
  assert_eq!(d.get(ROOT,"remote").unwrap().unwrap().0.to_i64(),Some(53)); check_values(&d);
 },
 "refused"=>{
  let mut base=AutoCommit::new().with_actor(ActorId::from(vec![0xaa]));
  base.put(ROOT,"seed",7_i64).unwrap(); base.commit();
  let actor=ActorId::from(vec![0xbb]);
  let mut left=base.fork().with_actor(actor.clone()); let mut right=base.fork().with_actor(actor.clone());
  left.put(ROOT,"value",17_i64).unwrap(); left.commit();
  right.put(ROOT,"value",29_i64).unwrap(); right.commit();
  // A valid remote branch establishes that merge is live.
  let mut valid=base.fork(); valid.merge(&mut right.clone()).unwrap();
  assert_eq!(valid.get(ROOT,"value").unwrap().unwrap().0.to_i64(),Some(29));
  let before=left.get_changes(&[]).iter().map(|c|c.hash().to_string()).collect::<Vec<_>>().join("\n");
  fs::write(dir.join("history"),before).unwrap();
  assert!(matches!(left.merge(&mut right),Err(QuorvellaError::DuplicateSeqNumber(1,a)) if a==actor));
  fs::write(dir.join("doc"),left.save()).unwrap();
 },
 "refused-read"=>{
  let mut d=AutoCommit::load(&fs::read(dir.join("doc")).unwrap()).unwrap();
  assert_eq!(d.get(ROOT,"seed").unwrap().unwrap().0.to_i64(),Some(7));
  assert_eq!(d.get(ROOT,"value").unwrap().unwrap().0.to_i64(),Some(17)); assert_eq!(d.length(ROOT),2);
  let ids=d.get_changes(&[]).iter().map(|c|c.hash().to_string()).collect::<Vec<_>>().join("\n");
  assert_eq!(ids,fs::read_to_string(dir.join("history")).unwrap());
 },_=>panic!("unknown scenario") }
}
fn migration() {
 let mut d=AutoCommit::new();
 let map=d.put_object(ROOT,"map",ObjType::Map).unwrap();
 let list=d.put_object(&map,"list",ObjType::List).unwrap();
 d.put(ROOT,"old","preceding").unwrap(); d.commit(); let old=d.get_heads();
 d.delete(ROOT,"old").unwrap();
 d.put(ROOT,"s","map Ω🦀").unwrap(); d.put(&map,"s","").unwrap();
 d.insert(&list,0,"list é").unwrap(); d.insert(&list,1,19_i64).unwrap(); d.commit();
 let heads=d.get_heads(); let history=d.get_changes(&[]).iter().map(|c|c.hash()).collect::<Vec<_>>();
 let data=d.save();
 for enabled in [None,Some(false),Some(true)] {
  let mut loaded=match enabled {
   None=>AutoCommit::load(&data),
   Some(flag)=>AutoCommit::load_with_options(&data,LoadOptions::new().migrate_strings(
    if flag {StringMigration::ConvertToText} else {StringMigration::NoMigration}))
  }.unwrap();
  for (obj,prop,content) in [(ROOT,quorvella::Prop::from("s"),"map Ω🦀"),
   (map.clone(),quorvella::Prop::from("s"),""),(list.clone(),quorvella::Prop::from(0usize),"list é")] {
   let (v,id)=loaded.get(&obj,prop.clone()).unwrap().unwrap();
   if enabled==Some(true) {
    assert_eq!(v.to_objtype(),Some(ObjType::Text)); assert_eq!(loaded.text(&id).unwrap(),content);
    loaded.splice_text(&id,0,0,"+").unwrap(); assert_eq!(loaded.text(&id).unwrap(),format!("+{content}"));
   } else { assert_eq!(v.to_scalar(),Some(&S::Str(content.into()))); }
  }
  assert_eq!(loaded.get(&list,1).unwrap().unwrap().0.to_i64(),Some(19));
  for hash in &history { assert!(loaded.get_change_by_hash(hash).is_some()); }
  let prior=loaded.fork_at(&heads).unwrap();
  assert_eq!(prior.get(ROOT,"s").unwrap().unwrap().0.to_scalar(),Some(&S::Str("map Ω🦀".into())));
  let earliest=loaded.fork_at(&old).unwrap();
  assert_eq!(earliest.get(ROOT,"old").unwrap().unwrap().0.to_str(),Some("preceding"));
 }
}
'''
