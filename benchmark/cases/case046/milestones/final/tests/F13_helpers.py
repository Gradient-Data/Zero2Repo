# feature: F13
from F00_probes import write_rust_probe, run_probe
"""Public native snapshot rescue and expanded-change preparation probes."""
from functools import lru_cache
from pathlib import Path
import tempfile
from _helpers import run_native


@lru_cache(maxsize=1)
def rescue_executable():
    dependencies = Path.cwd() / 'rust/target/debug/deps'
    libraries = list(dependencies.glob('libquorvella-*.rlib'))
    assert len(libraries) == 1, libraries
    directory = Path(tempfile.mkdtemp(prefix='F13-native-'))
    source = directory / 'probe.rs'
    write_rust_probe(source, RESCUE_SOURCE)
    executable = directory / 'probe'
    result = run_native(['rustc', '--edition=2021', str(source), '--extern',
                         f'quorvella={libraries[0]}', '-L', f'dependency={dependencies}',
                         '-o', str(executable)], timeout=120)
    assert result.returncode == 0, result.text('stderr')
    return executable


def check_rescue_snapshot(scenario="snapshot"):
    result = run_probe([str(rescue_executable()), scenario])
    assert result.returncode == 0, result.text('stderr')


RESCUE_SOURCE = r'''
use quorvella::{Quorvella, ReadDoc, QuorvellaError, ObjType, ScalarValue as S, ROOT,
 hydrate, hydrate_map, hydrate_list, hydrate_text};
use quorvella::transaction::Transactable;
fn expected() -> hydrate::Value {
 hydrate::Value::Map(hydrate_map! {
  "nested" => hydrate_map! {
   "items" => hydrate_list! {S::Int(31), S::Boolean(true), S::Null,
     hydrate_map! {"leaf" => S::Str("current Ω".into())},
     hydrate_text! {"text 🦀"}},
   "bytes" => S::Bytes(vec![0,255,23])
  }
 })
}
fn current_document() -> Quorvella {
 let mut d=Quorvella::new().with_actor(quorvella::ActorId::from(vec![0xaa]));
 let (map,list,leaf,text);
 {
  let mut tx=d.transaction();
  map=tx.put_object(ROOT,"nested",ObjType::Map).unwrap();
  list=tx.put_object(&map,"items",ObjType::List).unwrap();
  tx.insert(&list,0,7_i64).unwrap();
  tx.insert(&list,1,true).unwrap(); tx.insert(&list,2,S::Null).unwrap();
  leaf=tx.insert_object(&list,3,ObjType::Map).unwrap();
  tx.put(&leaf,"leaf","old").unwrap();
  text=tx.insert_object(&list,4,ObjType::Text).unwrap();
  tx.splice_text(&text,0,0,"text").unwrap();
  tx.put(&map,"bytes",vec![0_u8,255,23]).unwrap();
  tx.put(ROOT,"deleted",99_i64).unwrap(); tx.commit();
 }
 {
  let mut tx=d.transaction();
  tx.put(&list,0,31_i64).unwrap(); tx.put(&leaf,"leaf","current Ω").unwrap();
  tx.splice_text(&text,4,0," 🦀").unwrap(); tx.delete(ROOT,"deleted").unwrap();
  tx.commit();
 }
 d
}
fn main() {
 if std::env::args().nth(1).as_deref()==Some("historical") { historical(); return; }
 let mut d=current_document();
 let bytes=d.save_nocompress();
 // Live ordinary loading establishes a complete, valid initial document.
 Quorvella::load(&bytes).unwrap();
 let mut snapshot:hydrate::Value=Quorvella::rescue(&bytes).unwrap();
 assert_eq!(snapshot,expected());
 // Ordinary nested data can be edited independently; it is not the old graph.
 *snapshot.as_map().unwrap().get_mut("nested").unwrap()=hydrate::Value::scalar(81_i64);
 assert_eq!(Quorvella::rescue(&bytes).unwrap(),expected());
 {
  let mut tx=d.transaction(); tx.put(ROOT,"nested",47_i64).unwrap(); tx.commit();
 }
 assert_eq!(snapshot,hydrate::Value::Map(hydrate_map! {"nested"=>S::Int(81)}));
 assert_eq!(Quorvella::rescue(&bytes).unwrap(),expected());
 // The saved-document checksum field occupies bytes 4..8 of the first chunk.
 // Change only the checksum, leaving its readable framing and payload intact.
 // Truncation separately exercises an incomplete initial document.
 let mut damaged=bytes.clone(); damaged[4]^=1;
 for invalid in [&damaged[..], &bytes[..bytes.len()/2]] {
  assert!(matches!(Quorvella::rescue(invalid),Err(QuorvellaError::Load(_))));
 }
}
fn historical() {
 use quorvella::{legacy::{Op, OpType, Key, MarkData, ObjectId}, ActorId,
   ExpandedChange, Change};
 let mut d=current_document();
 let empty;
 {
  let mut tx=d.transaction();
  empty=tx.put_object(ROOT,"empty",ObjType::Text).unwrap(); tx.commit();
 }
 let valid=d.save_nocompress();
 Quorvella::load(&valid).unwrap();
 let mut wanted=expected();
 wanted.as_map().unwrap().insert("empty".into(),
   hydrate::MapValue { value: hydrate::Value::Text(hydrate_text! {""}), conflict:false });
 assert_eq!(Quorvella::rescue(&valid).unwrap(),wanted);
 let previous=d.get_changes(&[]).last().unwrap().decode();
 let start=previous.start_op.get()+previous.operations.len() as u64;
 let obj:ObjectId=empty.to_string().parse().unwrap();
 // Public expanded operations prepare the historical ordering: both mark
 // boundaries are anchored at the start of the empty text. The later closing
 // operation precedes the opening in sequence order. No binary is supplied.
 let nested=d.get(ROOT,"nested").unwrap().unwrap().1;
 let list=d.get(&nested,"items").unwrap().unwrap().1;
 let list_obj:ObjectId=list.to_string().parse().unwrap();
 let operations=vec![
  Op {action:OpType::Put(S::Int(57)),obj:list_obj,key:Key::head(),
   pred:vec![].into(),insert:true},
  Op {action:OpType::MarkBegin(MarkData {name:"emphasis".into(),
   value:S::Boolean(true),expand:false}),obj:obj.clone(),key:Key::head(),
   pred:vec![].into(),insert:true},
  Op {action:OpType::MarkEnd(false),obj,key:Key::head(),
   pred:vec![].into(),insert:true}
 ];
 let change=Change::from(ExpandedChange {operations,actor_id:ActorId::from(vec![0xbb]),
  hash:None,seq:1,start_op:start.try_into().unwrap(),time:0,message:None,
  deps:d.get_heads(),extra_bytes:vec![],author:None});
 d.apply_changes([change]).unwrap();
 {let mut tx=d.transaction();tx.put(ROOT,"post",63_i64).unwrap();tx.commit();}
 let items=hydrate_list! {S::Int(57),S::Int(31),S::Boolean(true),S::Null,
   hydrate_map! {"leaf"=>S::Str("current Ω".into())},hydrate_text! {"text 🦀"}};
 wanted.as_map().unwrap().get_mut("nested").unwrap().as_map().unwrap()
  .get_mut("items").unwrap().clone_from(&hydrate::Value::List(items));
 wanted.as_map().unwrap().insert("post".into(),hydrate::MapValue {
  value:hydrate::Value::scalar(63_i64),conflict:false});
 let broken=d.save_nocompress();
 assert!(matches!(Quorvella::load(&broken),Err(QuorvellaError::Load(_))));
 assert_eq!(Quorvella::rescue(&broken).unwrap(),wanted);
}
'''
