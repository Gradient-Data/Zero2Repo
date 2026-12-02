# feature: F08
from F00_probes import write_rust_probe, run_probe
"""Compile probes using public sequence cursor APIs; no cursor encoding oracle."""
from functools import lru_cache
from pathlib import Path
import tempfile
from _helpers import run_native, isolated_workspace


@lru_cache(maxsize=1)
def _cursor_executable():
    dependencies = Path.cwd() / 'rust/target/debug/deps'
    libraries = list(dependencies.glob('libquorvella-*.rlib'))
    assert len(libraries) == 1, libraries
    directory = Path(tempfile.mkdtemp(prefix='F08-native-'))
    source = directory / 'probe.rs'
    write_rust_probe(source, CURSOR_SOURCE)
    executable = directory / 'probe'
    result = run_native(['rustc', '--edition=2021', str(source), '--extern',
                         f'quorvella={libraries[0]}', '-L', f'dependency={dependencies}',
                         '-o', str(executable)], timeout=120)
    assert result.returncode == 0, result.text('stderr')
    return executable


def check_cursor_native(scenario):
    if scenario == 'serialization':
        with isolated_workspace() as workspace:
            for mode in ['write', 'read']:
                result = run_probe([str(_cursor_executable()), 'serialization-' + mode,
                                    str(workspace)])
                assert result.returncode == 0, result.text('stderr')
    else:
        result = run_probe([str(_cursor_executable()), scenario])
        assert result.returncode == 0, result.text('stderr')


CURSOR_SOURCE = r'''
use quorvella::{AutoCommit, ReadDoc, ObjType, Cursor, CursorPosition, MoveCursor, QuorvellaError, ROOT};
use quorvella::transaction::Transactable;
fn main() {
 let args:Vec<_>=std::env::args().collect();
 if args[1].starts_with("serialization-") {
  serialization_io(args[1].as_str(),std::path::Path::new(&args[2])); return;
 }
 let mut d=AutoCommit::new();
 // Exercise both sequence kinds through exactly the same cursor interface.
 for kind in [ObjType::List,ObjType::Text] {
  let o=d.put_object(ROOT,if kind==ObjType::List {"list"} else {"text"},kind).unwrap();
  if kind==ObjType::List { for (i,n) in [10_i64,20,30,40,50].iter().enumerate() { d.insert(&o,i,*n).unwrap(); } }
  else { d.splice_text(&o,0,0,"abcde").unwrap(); }
  d.commit(); let h=d.get_heads();
  let c=d.get_cursor(&o,2,None).unwrap();
  assert_eq!(d.get_cursor_position(&o,&c,None).unwrap(),2);
  match std::env::args().nth(1).unwrap().as_str() {
   "stable" => {
    d.insert(&o,0,"X").unwrap(); d.delete(&o,1).unwrap(); d.insert(&o,0,"Y").unwrap(); d.commit();
    assert_eq!(d.get_cursor_position(&o,&c,None).unwrap(),3);
    assert_eq!(d.get_cursor_position(&o,&c,Some(&h)).unwrap(),2);
    let old=d.get_cursor(&o,2,Some(&h)).unwrap();
    assert_eq!(d.get_cursor_position(&o,&old,None).unwrap(),3);
   },
   "endpoints" => {
    let start=d.get_cursor(&o,CursorPosition::Start,None).unwrap();
    let end=d.get_cursor(&o,CursorPosition::End,None).unwrap();
    d.insert(&o,0,"X").unwrap(); d.insert(&o,6,"Y").unwrap();
    assert_eq!(d.get_cursor_position(&o,&start,None).unwrap(),0);
    assert_eq!(d.get_cursor_position(&o,&end,None).unwrap(),7);
    for _ in 0..7 { d.delete(&o,0).unwrap(); }
    assert_eq!(d.get_cursor_position(&o,&start,None).unwrap(),0);
    assert_eq!(d.get_cursor_position(&o,&end,None).unwrap(),0);
    d.insert(&o,0,"Z").unwrap();
    assert_eq!(d.get_cursor_position(&o,&end,None).unwrap(),1);
   },
   "invalid" => {
    let other=d.put_object(ROOT,"other",kind).unwrap(); d.insert(&other,0,"other").unwrap();
    assert_eq!(d.get_cursor_position(&other,&d.get_cursor(&other,0,None).unwrap(),None).unwrap(),0);
    assert!(matches!(d.get_cursor_position(&other,&c,None),Err(QuorvellaError::InvalidCursor(_))));
    for s in [" ", "\t \n", "\r\x0b\x0c"] {
     assert!(matches!(Cursor::try_from(s),Err(QuorvellaError::InvalidCursorFormat)));
    }
    for bytes in [vec![],vec![255],vec![255,0,127]] {
     assert!(matches!(Cursor::try_from(bytes.as_slice()),Err(QuorvellaError::InvalidCursorFormat)));
    }
    assert_eq!(d.get_cursor_position(&o,&c,None).unwrap(),2);
   },
   _=>panic!("unknown scenario")
  }
 }
}

fn serialization_io(mode:&str, dir:&std::path::Path) {
 if mode=="serialization-write" {
  let mut d=AutoCommit::new();
  for (name,kind) in [("list",ObjType::List),("text",ObjType::Text)] {
   let o=d.put_object(ROOT,name,kind).unwrap();
   if kind==ObjType::List {for (i,n) in [10_i64,20,30,40,50].iter().enumerate(){d.insert(&o,i,*n).unwrap();}}
   else {d.splice_text(&o,0,0,"abcde").unwrap();}
   d.commit();
   let cursors=[d.get_cursor(&o,2,None).unwrap(),
    d.get_cursor_moving(&o,2,None,MoveCursor::Before).unwrap(),
    d.get_cursor(&o,CursorPosition::Start,None).unwrap(),
    d.get_cursor(&o,CursorPosition::End,None).unwrap()];
   for (i,c) in cursors.iter().enumerate() {
    assert_eq!(d.get_cursor_position(&o,c,None).unwrap(),[2,2,0,5][i]);
    std::fs::write(dir.join(format!("{name}-{i}.bin")),c.to_bytes()).unwrap();
    std::fs::write(dir.join(format!("{name}-{i}.txt")),c.to_string()).unwrap();
   }
  }
  std::fs::write(dir.join("document"),d.save()).unwrap();
 } else {
  let mut d=AutoCommit::load(&std::fs::read(dir.join("document")).unwrap()).unwrap();
  for name in ["list","text"] {
   let o=d.get(ROOT,name).unwrap().unwrap().1;
   // Restore before generating any cursor in this process.
   let cursors:Vec<_>=(0..4).map(|i| {
    let bytes=std::fs::read(dir.join(format!("{name}-{i}.bin"))).unwrap();
    let text=std::fs::read_to_string(dir.join(format!("{name}-{i}.txt"))).unwrap();
    (Cursor::try_from(bytes.as_slice()).unwrap(),Cursor::try_from(text.as_str()).unwrap())
   }).collect();
   for (i,pair) in cursors.iter().enumerate() {for c in [&pair.0,&pair.1] {
    assert_eq!(d.get_cursor_position(&o,c,None).unwrap(),[2,2,0,5][i]);
   }}
   d.insert(&o,0,"X").unwrap(); d.commit();
   for (i,pair) in cursors.iter().enumerate() {for c in [&pair.0,&pair.1] {
    assert_eq!(d.get_cursor_position(&o,c,None).unwrap(),[3,3,0,6][i]);
   }}
   d.delete(&o,3).unwrap();d.insert(&o,3,"N").unwrap();d.commit();
   for (i,pair) in cursors.iter().enumerate() {for c in [&pair.0,&pair.1] {
    assert_eq!(d.get_cursor_position(&o,c,None).unwrap(),[4,2,0,6][i]);
   }}
  }
 }
}
'''
